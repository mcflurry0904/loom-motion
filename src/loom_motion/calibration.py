"""Four point projective calibration without a vision library."""

import numpy as np
from numpy.typing import NDArray

from loom_motion.config import PhoneConfig, PhonesConfig


class CalibrationError(ValueError):
    """Invalid or singular calibration."""


def _homography(source: list[tuple[float, float]],
                target: list[tuple[float, float]]) -> NDArray[np.float64]:
    rows: list[list[float]] = []
    values: list[float] = []
    for (u, v), (x, y) in zip(source, target, strict=True):
        rows.extend(([u, v, 1, 0, 0, 0, -u * x, -v * x],
                     [0, 0, 0, u, v, 1, -u * y, -v * y]))
        values.extend((x, y))
    matrix = np.asarray(rows, dtype=np.float64)
    if np.linalg.cond(matrix) > 1e8:
        raise CalibrationError("singular or ill-conditioned calibration")
    try:
        vector = np.linalg.solve(matrix, np.asarray(values, dtype=np.float64))
    except np.linalg.LinAlgError as exc:
        raise CalibrationError("singular calibration") from exc
    return np.append(vector, 1.0).reshape(3, 3)


def _project(matrix: NDArray[np.float64], point: tuple[float, float]) -> tuple[float, float]:
    result = matrix @ np.asarray([*point, 1.0], dtype=np.float64)
    if abs(result[2]) < 1e-12:
        raise CalibrationError("point projects to infinity")
    return float(result[0] / result[2]), float(result[1] / result[2])


class CoordinateMapper:
    def __init__(self, phones: PhonesConfig):
        self.phones = phones.phones
        self.matrices: dict[str, NDArray[np.float64]] = {}
        self.inverses: dict[str, NDArray[np.float64]] = {}
        for phone_id, phone in self.phones.items():
            points = phone.calibration_points
            matrix = _homography(points.pixel, points.physical_mm)
            self.matrices[phone_id] = matrix
            self.inverses[phone_id] = np.asarray(np.linalg.inv(matrix), dtype=np.float64)

    def pixel_to_mm(self, phone_id: str, pixel: tuple[float, float]) -> tuple[float, float]:
        return _project(self.matrices[phone_id], pixel)

    def mm_to_pixel(self, phone_id: str, mm: tuple[float, float]) -> tuple[float, float]:
        return _project(self.inverses[phone_id], mm)

    def is_inside_phone_safe_zone(self, phone_id: str, x_mm: float, y_mm: float) -> bool:
        phone: PhoneConfig = self.phones[phone_id]
        u, v = self.mm_to_pixel(phone_id, (x_mm, y_mm))
        width, height = phone.screen_resolution
        if not (0 <= u <= width and 0 <= v <= height):
            return False
        margin = phone.safe_margin_mm
        if margin == 0:
            return True
        point = np.asarray([x_mm, y_mm], dtype=np.float64)
        corners = [np.asarray(p, dtype=np.float64) for p in
                   phone.calibration_points.physical_mm]
        for start, end in zip(corners, corners[1:] + corners[:1], strict=True):
            edge = end - start
            offset = point - start
            distance = abs(float(edge[0] * offset[1] - edge[1] * offset[0])) / float(
                np.linalg.norm(edge))
            if distance < margin - 1e-9:
                return False
        return True
