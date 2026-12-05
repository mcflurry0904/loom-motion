"""Simple send-response GRBL serial transport."""

import time
from typing import Protocol

import serial

from loom_motion.config import SerialConfig
from loom_motion.models import ExecutionReport, GCodeProgram
from loom_motion.transport.base import GrblExecutionError


class SerialPort(Protocol):
    def write(self, data: bytes) -> int | None: ...
    def readline(self) -> bytes: ...
    def close(self) -> None: ...


class GrblSerialTransport:
    def __init__(self, config: SerialConfig, serial_port: SerialPort | None = None):
        self.config = config
        self.port = serial_port

    def connect(self) -> None:
        if self.port is None:
            self.port = serial.Serial(self.config.port, self.config.baudrate,
                                      timeout=self.config.timeout_sec)

    def disconnect(self) -> None:
        if self.port is not None:
            self.port.close()
            self.port = None

    def send_line(self, line: str) -> str:
        if self.port is None:
            raise GrblExecutionError("serial port is not connected")
        try:
            self.port.write((line + "\n").encode("ascii"))
            deadline = time.monotonic() + self.config.command_timeout_sec
            while time.monotonic() < deadline:
                response = self.port.readline().decode("ascii", errors="replace").strip()
                if response.lower() == "ok":
                    return response
                if response.lower().startswith(("error:", "alarm:")):
                    raise GrblExecutionError(response)
            raise GrblExecutionError(f"timeout waiting for response to {line}")
        except (OSError, UnicodeError, GrblExecutionError) as exc:
            self.emergency_stop()
            raise GrblExecutionError(str(exc)) from exc

    def execute_program(self, program: GCodeProgram) -> ExecutionReport:
        responses = [self.send_line(line) for line in program.lines]
        responses.append(self.send_line("G4 P0"))
        return ExecutionReport(lines_sent=len(responses), responses=responses)

    def emergency_stop(self) -> None:
        if self.port is None:
            return
        for command in (b"!", b"M5\n", b"\x18"):
            try:
                self.port.write(command)
            except OSError:
                pass
