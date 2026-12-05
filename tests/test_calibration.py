from pathlib import Path

import numpy as np
import pytest

from loom_motion.calibration import CalibrationError, CoordinateMapper
from loom_motion.config import PhonesConfig, load_phones


def test_corners_and_safe_zone() -> None:
    phones = load_phones(Path(__file__).resolve().parents[1] / "config/phones.yaml")
    mapper = CoordinateMapper(phones)
    phone = phones.phones["phone_01"]
    for pixel, mm in zip(phone.calibration_points.pixel,
                         phone.calibration_points.physical_mm, strict=True):
        assert np.allclose(mapper.pixel_to_mm("phone_01", pixel), mm, atol=1e-6)
        assert np.allclose(mapper.mm_to_pixel("phone_01", mm), pixel, atol=1e-6)
    assert mapper.is_inside_phone_safe_zone("phone_01", 55, 90)
    assert not mapper.is_inside_phone_safe_zone("phone_01", 21, 90)


def test_perspective_and_singular() -> None:
    pixel = [(0.0, 0.0), (100.0, 0.0), (100.0, 200.0), (0.0, 200.0)]
    physical = [(20.0, 20.0), (95.0, 25.0), (90.0, 175.0), (15.0, 180.0)]
    raw = {"phones": {"p": {"screen_resolution": (100, 200),
           "calibration_points": {"pixel": pixel, "physical_mm": physical},
           "safe_margin_mm": 1.0}}}
    mapper = CoordinateMapper(PhonesConfig.model_validate(raw))
    point = (43.0, 71.0)
    assert np.allclose(mapper.mm_to_pixel("p", mapper.pixel_to_mm("p", point)), point)
    raw["phones"]["p"]["calibration_points"]["physical_mm"] = [
        (0.0, 0.0), (1.0, 1.0), (2.0, 2.0), (3.0, 3.0)]
    with pytest.raises(CalibrationError):
        CoordinateMapper(PhonesConfig.model_validate(raw))
