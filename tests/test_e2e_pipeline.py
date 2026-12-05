from pathlib import Path

import numpy as np

from loom_motion.config import load_machine, load_phones, load_profile
from loom_motion.models import ActionIntent, SwipeIntent, TapIntent
from loom_motion.pipeline import MotionController
from loom_motion.simulator.visualizer import render_trajectory
from loom_motion.transport import MockSerialTransport

ROOT = Path(__file__).resolve().parents[1]


def test_mixed_pipeline_and_png(tmp_path: Path) -> None:
    machine = load_machine(ROOT / "config/machine.yaml")
    phones = load_phones(ROOT / "config/phones.yaml")
    profile = load_profile(ROOT / "config/profiles/human_default.yaml")
    transport = MockSerialTransport()
    controller = MotionController(machine, phones, profile, transport, np.random.default_rng(0))
    intents: list[ActionIntent] = [
        TapIntent(phone_id="phone_01", pixel_xy=(540., 800.)),
        SwipeIntent(phone_id="phone_02", start_px=(350., 1000.),
                    end_px=(750., 1700.)),
    ]
    plan = controller.execute(intents).source_plan
    assert transport.lines and transport.trajectory
    output = render_trajectory(plan, machine, phones, tmp_path / "demo.png")
    assert output.stat().st_size > 1000
