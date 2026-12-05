"""Intent to validated G-code orchestration."""

import numpy as np

from loom_motion.calibration import CoordinateMapper
from loom_motion.compiler import GCodeCompiler
from loom_motion.config import MachineConfig, PhonesConfig, ProfileConfig
from loom_motion.kinematics import KinematicsEngine
from loom_motion.models import (
    ActionIntent,
    GCodeProgram,
    MotionPlan,
    MotionSegment,
    SwipeIntent,
    TapIntent,
)
from loom_motion.safety import SafetyGuard
from loom_motion.transport.base import Transport


class MotionController:
    def __init__(self, machine: MachineConfig, phones: PhonesConfig, profile: ProfileConfig,
                 transport: Transport, rng: np.random.Generator):
        self.mapper = CoordinateMapper(phones)
        self.machine = machine
        self.transport = transport
        self.guard = SafetyGuard(machine, self.mapper)
        self.engine = KinematicsEngine(self.mapper, profile.profile,
                                       machine.machine.feedrate_mm_per_min, rng)
        self.compiler = GCodeCompiler(machine, self.guard)

    def plan(self, intents: list[ActionIntent]) -> MotionPlan:
        segments: list[MotionSegment] = []
        for index, intent in enumerate(intents):
            if index:
                segments.append(MotionSegment(kind="dwell", duration_ms=
                    self.machine.z_actuator.min_cooldown_ms))
            if isinstance(intent, TapIntent):
                segments.extend(self.engine.tap(intent).segments)
            elif isinstance(intent, SwipeIntent):
                segments.extend(self.engine.swipe(intent).segments)
            else:
                segments.append(MotionSegment(kind="rapid", target_xy_mm=intent.target_mm,
                                              duration_ms=0))
        return MotionPlan(segments=segments,
                          estimated_total_ms=sum(s.duration_ms for s in segments))

    def compile(self, intents: list[ActionIntent]) -> GCodeProgram:
        return self.compiler.compile(self.plan(intents))

    def execute(self, intents: list[ActionIntent]) -> GCodeProgram:
        program = self.compile(intents)
        self.transport.connect()
        try:
            self.transport.execute_program(program)
        finally:
            self.transport.disconnect()
        return program
