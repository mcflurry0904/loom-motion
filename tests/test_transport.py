from collections import deque
from pathlib import Path

import numpy as np
import pytest

from loom_motion.config import MachineConfig, SerialConfig, load_machine, load_phones, load_profile
from loom_motion.models import MoveIntent, SwipeIntent, TapIntent
from loom_motion.pipeline import MotionController
from loom_motion.safety import SafetyViolationError
from loom_motion.transport import GrblExecutionError, GrblSerialTransport, MockSerialTransport

ROOT = Path(__file__).resolve().parents[1]


class FakeSerial:
    def __init__(self, responses: list[bytes]):
        self.responses = deque(responses)
        self.written: list[bytes] = []
        self.closed = False

    def write(self, data: bytes) -> int:
        self.written.append(data)
        return len(data)

    def readline(self) -> bytes:
        return self.responses.popleft() if self.responses else b""

    def close(self) -> None:
        self.closed = True


def test_grbl_ok_and_faults() -> None:
    cfg = load_machine(ROOT / "config/machine.yaml").serial
    port = FakeSerial([b"<Idle>\n", b"ok\n"])
    assert GrblSerialTransport(cfg, port).send_line("G21") == "ok"
    assert port.written == [b"G21\n"]
    for response in (b"error:9\n", b"ALARM:1\n"):
        port = FakeSerial([response])
        with pytest.raises(GrblExecutionError):
            GrblSerialTransport(cfg, port).send_line("G0 X1")
        assert port.written[-3:] == [b"!", b"\x18", b"M5\n"]


def test_grbl_timeout() -> None:
    raw = load_machine(ROOT / "config/machine.yaml").serial.model_dump()
    raw["command_timeout_sec"] = .001
    port = FakeSerial([])
    with pytest.raises(GrblExecutionError, match="timeout"):
        GrblSerialTransport(SerialConfig.model_validate(raw), port).send_line("G1 X1")
    assert b"M5\n" in port.written


def test_grbl_injected_handshake_and_configured_estop(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = load_machine(ROOT / "config/machine.yaml").serial
    port = FakeSerial([b"Grbl 1.1h ['$' for help]\n", b"", b"ok\n"])
    sleeps: list[float] = []
    monkeypatch.setattr("loom_motion.transport.grbl.time.sleep", sleeps.append)
    transport = GrblSerialTransport(cfg, port, up_command="M9")
    transport.connect()
    transport.connect()
    assert port.written == [b"\r\n\r\n"]
    assert sleeps == []
    assert transport.send_line("G21") == "ok"
    transport.emergency_stop()
    assert port.written[-3:] == [b"!", b"\x18", b"M9\n"]
    stepper_port = FakeSerial([])
    GrblSerialTransport(cfg, stepper_port, up_command="G0 Z5").emergency_stop()
    assert stepper_port.written == [b"!", b"\x18", b"G0 Z5\n"]


def test_grbl_real_open_waits_and_clears(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = load_machine(ROOT / "config/machine.yaml").serial
    port = FakeSerial([])
    sleeps: list[float] = []
    monkeypatch.setattr("loom_motion.transport.grbl.serial.Serial", lambda *a, **kw: port)
    monkeypatch.setattr("loom_motion.transport.grbl.time.sleep", sleeps.append)
    transport = GrblSerialTransport(cfg)
    transport.connect()
    assert sleeps == [cfg.startup_delay_sec]
    assert port.written == [b"\r\n\r\n"]
    transport.disconnect()
    assert port.closed


def test_pipeline_preflight_blocks_all_send() -> None:
    machine = load_machine(ROOT / "config/machine.yaml")
    phones = load_phones(ROOT / "config/phones.yaml")
    profile = load_profile(ROOT / "config/profiles/human_default.yaml")
    transport = MockSerialTransport()
    controller = MotionController(machine, phones, profile, transport, np.random.default_rng(42))
    with pytest.raises(SafetyViolationError):
        controller.execute([TapIntent(phone_id="phone_01", pixel_xy=(540., 1200.)),
                            MoveIntent(target_mm=(500., 500.))])
    assert transport.lines == []
    with pytest.raises(SafetyViolationError):
        controller.execute([TapIntent(phone_id="phone_01", pixel_xy=(540., 1200.),
                                      dwell_ms=5000.)])
    assert transport.lines == []
    with pytest.raises(SafetyViolationError):
        controller.execute([SwipeIntent(phone_id="phone_01", start_px=(540., 1200.),
                                        end_px=(2000., 1200.))])
    assert transport.lines == []
    controller.execute([TapIntent(phone_id="phone_01", pixel_xy=(540., 1200.)),
                        TapIntent(phone_id="phone_02", pixel_xy=(540., 1200.))])
    assert transport.lines


def test_long_connection_cooldown_and_failed_state() -> None:
    machine = load_machine(ROOT / "config/machine.yaml")
    phones = load_phones(ROOT / "config/phones.yaml")
    profile = load_profile(ROOT / "config/profiles/human_default.yaml")

    class CountingTransport(MockSerialTransport):
        connects = 0
        disconnects = 0

        def connect(self) -> None:
            self.connects += 1
            super().connect()

        def disconnect(self) -> None:
            self.disconnects += 1
            super().disconnect()

    now = [100.0]
    transport = CountingTransport()
    controller = MotionController(machine, phones, profile, transport,
                                  np.random.default_rng(7), clock=lambda: now[0])
    tap = [TapIntent(phone_id="phone_01", pixel_xy=(540., 1200.))]
    with controller as active:
        assert active is controller
        controller.execute(tap)
        assert transport.connects == 1 and transport.disconnects == 0
        second = controller.execute(tap)
        assert second.source_plan.segments[0].kind == "dwell"
        assert second.source_plan.segments[0].duration_ms >= machine.z_actuator.min_cooldown_ms
        assert transport.connects == 1 and transport.disconnects == 0
        saved = controller.state
        with pytest.raises(SafetyViolationError):
            controller.execute([MoveIntent(target_mm=(500., 500.))])
        assert controller.state == saved
        now[0] += 1.0
        third = controller.execute(tap)
        assert third.source_plan.segments[0].kind == "rapid"
    assert transport.disconnects == 1
    controller.open()
    controller.open()
    assert transport.connects == 2
    controller.close()
    assert transport.disconnects == 2


def test_preconnected_transport_and_machine_up_command() -> None:
    machine = load_machine(ROOT / "config/machine.yaml")
    phones = load_phones(ROOT / "config/phones.yaml")
    profile = load_profile(ROOT / "config/profiles/human_default.yaml")
    mock = MockSerialTransport()
    mock.connect()
    controller = MotionController(machine, phones, profile, mock, np.random.default_rng(3))
    controller.execute([TapIntent(phone_id="phone_01", pixel_xy=(540., 1200.))])
    assert mock.connected
    mock.disconnect()

    raw = machine.model_dump()
    raw["z_actuator"].update(mode="coolant_m8", down_command="M8", up_command="M9")
    port = FakeSerial([b"error:9\n"])
    grbl = GrblSerialTransport(machine.serial, port)
    MotionController(MachineConfig.model_validate(raw), phones, profile, grbl,
                     np.random.default_rng(3))
    with pytest.raises(GrblExecutionError):
        grbl.send_line("G0 X1")
    assert port.written[-1] == b"M9\n"


def test_execution_failure_does_not_commit_state() -> None:
    machine = load_machine(ROOT / "config/machine.yaml")
    phones = load_phones(ROOT / "config/phones.yaml")
    profile = load_profile(ROOT / "config/profiles/human_default.yaml")

    class FailingTransport(MockSerialTransport):
        def execute_program(self, program: object) -> None:
            raise GrblExecutionError("injected failure")

    transport = FailingTransport()
    controller = MotionController(machine, phones, profile, transport, np.random.default_rng(1))
    saved = controller.state
    with pytest.raises(GrblExecutionError):
        controller.execute([TapIntent(phone_id="phone_01", pixel_xy=(540., 1200.))])
    assert controller.state == saved
    assert not transport.connected


def test_disconnect_failure_does_not_commit_state() -> None:
    machine = load_machine(ROOT / "config/machine.yaml")
    phones = load_phones(ROOT / "config/phones.yaml")
    profile = load_profile(ROOT / "config/profiles/human_default.yaml")

    class FailingDisconnect(MockSerialTransport):
        def disconnect(self) -> None:
            super().disconnect()
            raise OSError("disconnect failed")

    controller = MotionController(machine, phones, profile, FailingDisconnect(),
                                  np.random.default_rng(1))
    saved = controller.state
    with pytest.raises(OSError, match="disconnect failed"):
        controller.execute([TapIntent(phone_id="phone_01", pixel_xy=(540., 1200.))])
    assert controller.state == saved
