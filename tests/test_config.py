from pathlib import Path

import pytest
from pydantic import ValidationError

from loom_motion.config import load_machine, load_phones, load_profile
from loom_motion.models import TapIntent

ROOT = Path(__file__).resolve().parents[1]


def test_load_configs() -> None:
    assert load_machine(ROOT / "config/machine.yaml").machine.name == "loom-gantry-01"
    assert len(load_phones(ROOT / "config/phones.yaml").phones) == 2
    assert load_profile(ROOT / "config/profiles/human_default.yaml").profile.tap.dwell_mean_ms == 85


def test_strict_contract() -> None:
    with pytest.raises(ValidationError):
        TapIntent(phone_id="p", pixel_xy=("1", 2.0))  # type: ignore[arg-type]
