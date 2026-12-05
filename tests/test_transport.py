from collections import deque
from pathlib import Path

import numpy as np
import pytest

from loom_motion.config import load_machine, load_phones, load_profile
from loom_motion.models import MoveIntent, SwipeIntent, TapIntent
from loom_motion.pipeline import MotionController
from loom_motion.safety import SafetyViolationError
from loom_motion.transport import GrblExecutionError, GrblSerialTransport, MockSerialTransport

ROOT = Path(__file__).resolve().parents[1]


class FakeSerial:
    def __init__(self, responses: list[bytes]):
        self.responses = deque(responses)
        self.written: list[bytes] = []

    def write(self, data: bytes) -> int:
        self.written.append(data)
        return len(data)

    def readline(self) -> bytes:
        return self.responses.popleft() if self.responses else b""

    def close(self) -> None:
        pass


def test_grbl_ok_and_faults() -> None:
    cfg = load_machine(ROOT / "config/machine.yaml").serial
    port = FakeSerial([b"<Idle>\n", b"ok\n"])
    assert GrblSerialTransport(cfg, port).send_line("G21") == "ok"
    assert port.written == [b"G21\n"]
    for response in (b"error:9\n", b"ALARM:1\n"):
        port = FakeSerial([response])
        with pytest.raises(GrblExecutionError):
            GrblSerialTransport(cfg, port).send_line("G0 X1")
        assert b"M5\n" in port.written
        assert port.written[-1] == b"\x18"


def test_grbl_timeout() -> None:
    raw = load_machine(ROOT / "config/machine.yaml").serial.model_dump()
    raw["command_timeout_sec"] = .001
    from loom_motion.config import SerialConfig
    port = FakeSerial([])
    with pytest.raises(GrblExecutionError, match="timeout"):
        GrblSerialTransport(SerialConfig.model_validate(raw), port).send_line("G1 X1")
    assert b"M5\n" in port.written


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
