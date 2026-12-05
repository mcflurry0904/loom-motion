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
    def __init__(self, config: SerialConfig, serial_port: SerialPort | None = None,
                 up_command: str = "M5"):
        self.config = config
        self.port = serial_port
        self.up_command = up_command
        self._injected = serial_port is not None
        self._ready = False

    @property
    def is_connected(self) -> bool:
        return self.port is not None

    def connect(self) -> None:
        if self.port is None:
            try:
                self.port = serial.Serial(self.config.port, self.config.baudrate,
                                          timeout=self.config.timeout_sec)
            except (OSError, serial.SerialException) as exc:
                raise GrblExecutionError(f"serial connection failed: {exc}") from exc
            self._injected = False
            self._ready = False
        if not self._ready:
            try:
                self.port.write(b"\r\n\r\n")
                if self.config.startup_delay_sec and not self._injected:
                    time.sleep(self.config.startup_delay_sec)
                reset = getattr(self.port, "reset_input_buffer", None)
                if callable(reset):
                    reset()
                else:
                    for _ in range(32):
                        if not self.port.readline():
                            break
            except OSError as exc:
                self.disconnect()
                raise GrblExecutionError(f"GRBL startup failed: {exc}") from exc
            self._ready = True

    def disconnect(self) -> None:
        if self.port is not None:
            self.port.close()
            self.port = None
            self._ready = False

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
        for command in (b"!", b"\x18", (self.up_command + "\n").encode("ascii")):
            try:
                self.port.write(command)
            except OSError:
                pass
