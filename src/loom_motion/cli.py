"""Command-line dry-run and trajectory simulation."""

from pathlib import Path
from typing import Annotated

import numpy as np
import typer

from loom_motion.config import load_machine, load_phones, load_profile
from loom_motion.models import ActionIntent, SwipeIntent, TapIntent
from loom_motion.pipeline import MotionController
from loom_motion.simulator.visualizer import render_trajectory
from loom_motion.transport.mock import MockSerialTransport

app = typer.Typer()


def _demo_intents() -> list[ActionIntent]:
    intents: list[ActionIntent] = []
    for phone_id in ("phone_01", "phone_02"):
        for _ in range(12):
            intents.append(TapIntent(phone_id=phone_id, pixel_xy=(540.0, 800.0),
                bbox_px=(470.0, 720.0, 610.0, 880.0)))
        intents.append(SwipeIntent(phone_id=phone_id, start_px=(350.0, 1000.0),
                                   end_px=(750.0, 1700.0)))
    return intents


def _controller(machine: Path, phones: Path, profile: Path, seed: int) -> MotionController:
    return MotionController(load_machine(machine), load_phones(phones), load_profile(profile),
                            MockSerialTransport(), np.random.default_rng(seed))


@app.command("dry-run")
def dry_run(machine: Annotated[Path, typer.Option()],
            phones: Annotated[Path, typer.Option()],
            profile: Annotated[Path, typer.Option()] = Path("config/profiles/human_default.yaml"),
            seed: Annotated[int, typer.Option()] = 42) -> None:
    controller = _controller(machine, phones, profile, seed)
    for line in controller.compile(_demo_intents()).lines:
        typer.echo(line)


@app.command()
def simulate(machine: Annotated[Path, typer.Option()],
             phones: Annotated[Path, typer.Option()],
             output: Annotated[Path, typer.Option()],
             profile: Annotated[Path, typer.Option()] = Path("config/profiles/human_default.yaml"),
             seed: Annotated[int, typer.Option()] = 42) -> None:
    controller = _controller(machine, phones, profile, seed)
    plan = controller.plan(_demo_intents())
    controller.guard.validate(plan)
    render_trajectory(plan, controller.machine, load_phones(phones), output)
    typer.echo(str(output))
