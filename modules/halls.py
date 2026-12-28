"""Auditorium seat grid, pricing tiers, and viewing comfort scoring matching js/layout.js."""

from __future__ import annotations

import math
from typing import Iterable

# Exact auditorium grid constants extracted from js/layout.js
ROW_LETTERS = "ABCDEFGHIJKL"
ROWS = len(ROW_LETTERS)
BLOCKS = (4, 14, 4)
SEATS_PER_ROW = sum(BLOCKS)  # 22
AISLE_AFTER_SEATS = (4, 18)
TOTAL_SEATS = ROWS * SEATS_PER_ROW  # 264

# Room geometry constants (metres) from js/layout.js
SCREEN_WIDTH = 12.0
SCREEN_HEIGHT = 12.0 / 2.39
SCREEN_BOTTOM = 2.4
SCREEN_RADIUS = 28.0
SCREEN_CENTER_Y = SCREEN_BOTTOM + SCREEN_HEIGHT / 2.0

ROW_FRONT = 10.4
ROW_DEPTH = 1.15
ROW_RISE = 0.42
ROW_BASE = 0.15
ARC_CENTER_Z = -20.0
SEAT_PITCH = 0.62
AISLE_WIDTH = 1.2
HINGE = 0.75
EYE_SEATED = 1.13

TIER_LABELS = {
    "front_row": "Front Row",
    "standard": "Standard",
    "best_view": "Best View / Sweet Spot",
    "vip": "VIP",
}

HALLS = {
    "hall-1": {
        "id": "hall-1",
        "name": "Screen 1 · 4DX Laser",
        "short_name": "Screen 1",
        "format": "4DX Laser",
        "supports_4d": True,
        "default_4d_enabled": True,
        "audio_system": "Spatial 4DX Surround",
        "screen_type": "12m Curved 2.39:1 Laser Scope",
        "rows": ROWS,
        "seats_per_row": SEATS_PER_ROW,
        "total_seats": TOTAL_SEATS,
    },
    "hall-2": {
        "id": "hall-2",
        "name": "Screen 2 · Dolby Atmos",
        "short_name": "Screen 2",
        "format": "Dolby Atmos",
        "supports_4d": False,
        "default_4d_enabled": False,
        "audio_system": "Dolby Atmos 64-Channel",
        "screen_type": "12m Curved 2.39:1 Dolby Vision",
        "rows": ROWS,
        "seats_per_row": SEATS_PER_ROW,
        "total_seats": TOTAL_SEATS,
    },
    "hall-3": {
        "id": "hall-3",
        "name": "Screen 3 · Standard 3D",
        "short_name": "Screen 3",
        "format": "Standard 3D",
        "supports_4d": False,
        "default_4d_enabled": False,
        "audio_system": "7.1 Digital Surround",
        "screen_type": "12m Curved 2.39:1 Digital 3D",
        "rows": ROWS,
        "seats_per_row": SEATS_PER_ROW,
        "total_seats": TOTAL_SEATS,
    },
}


def is_best_seat(row_index: int, number: int) -> bool:
    """Return True if seat matches js/layout.js isBest (rows F-H, seats 8-15)."""
    return 5 <= row_index <= 7 and 8 <= number <= 15


def _seat_tier(row_index: int, number: int) -> str:
    if is_best_seat(row_index, number):
        return "best_view"
    if row_index in (0, 1):
        return "front_row"
    if row_index in (9, 10, 11) and 5 <= number <= 18:
        return "vip"
    return "standard"


def _block_index(number: int) -> int:
    if number <= BLOCKS[0]:
        return 0
    if number <= BLOCKS[0] + BLOCKS[1]:
        return 1
    return 2


def _compute_seat_s() -> list[float]:
    total = sum(BLOCKS) * SEAT_PITCH + (len(BLOCKS) - 1) * AISLE_WIDTH
    cursor = -total / 2.0
    seat_s: list[float] = []
    for block_idx, count in enumerate(BLOCKS):
        for k in range(count):
            seat_s.append(cursor + SEAT_PITCH * (k + 0.5))
        cursor += count * SEAT_PITCH
        if block_idx < len(BLOCKS) - 1:
            cursor += AISLE_WIDTH
    return seat_s


_SEAT_S = _compute_seat_s()


def _comfort_metrics(row_index: int, number: int, s: float) -> tuple[float, float, float, float, int, str, dict[str, float]]:
    """Compute seated eye 3D coordinates, viewing angles, and comfort score."""
    row_floor = ROW_BASE + row_index * ROW_RISE
    row_front = ROW_FRONT + row_index * ROW_DEPTH
    eye_radius = (row_front + HINGE + 0.04) - ARC_CENTER_Z
    eye_angle = s / eye_radius
    eye_x = eye_radius * math.sin(eye_angle)
    eye_y = row_floor + EYE_SEATED
    eye_z = ARC_CENTER_Z + eye_radius * math.cos(eye_angle)

    distance = math.sqrt(eye_x * eye_x + (eye_y - SCREEN_CENTER_Y) ** 2 + eye_z ** 2)
    # Horizontal field of view subtended by the 12m curved screen
    fov_rad = 2.0 * math.atan((SCREEN_WIDTH / 2.0) / max(distance, 1.0))
    fov_deg = math.degrees(fov_rad)
    horiz_off_axis_deg = math.degrees(math.atan2(abs(eye_x), max(eye_z, 0.1)))
    vert_tilt_deg = math.degrees(math.atan2(SCREEN_CENTER_Y - eye_y, max(eye_z, 0.1)))

    # Ideal viewing envelope centered on ~38 deg horizontal FOV, zero off-axis, minimal neck tilt
    fov_penalty = abs(fov_deg - 38.0) * 0.9
    off_axis_penalty = horiz_off_axis_deg * 0.95
    tilt_penalty = max(0.0, abs(vert_tilt_deg) - 2.0) * 1.1
    raw_score = 96.5 - fov_penalty - off_axis_penalty - tilt_penalty
    if is_best_seat(row_index, number):
        raw_score = max(raw_score, 88.0)
    score = int(max(45, min(99, round(raw_score))))

    if is_best_seat(row_index, number) or score >= 90:
        label = "Sweet Spot"
    elif score >= 82:
        label = "Great View"
    elif score >= 72:
        label = "Good View"
    elif score >= 60:
        label = "Standard View"
    else:
        label = "Front / Side Angle"

    eye_pos = {
        "x": round(eye_x, 3),
        "y": round(eye_y, 3),
        "z": round(eye_z, 3),
    }
    return (
        round(distance, 2),
        round(fov_deg, 1),
        round(horiz_off_axis_deg, 1),
        round(vert_tilt_deg, 1),
        score,
        label,
        eye_pos,
    )


def _build_base_grid() -> list[dict]:
    seats: list[dict] = []
    for row_index, row_letter in enumerate(ROW_LETTERS):
        for k, s in enumerate(_SEAT_S):
            number = k + 1
            seat_id = f"{row_letter}{number}"
            tier = _seat_tier(row_index, number)
            distance, fov_deg, off_axis_deg, vert_tilt_deg, comfort_score, comfort_label, eye_pos = _comfort_metrics(
                row_index, number, s
            )
            seats.append(
                {
                    "index": len(seats),
                    "id": seat_id,
                    "label": seat_id,
                    "row": row_letter,
                    "row_index": row_index,
                    "number": number,
                    "block": _block_index(number),
                    "aisle_adjacent": number in (4, 5, 18, 19),
                    "is_best": is_best_seat(row_index, number),
                    "tier": tier,
                    "tier_label": TIER_LABELS[tier],
                    "distance_m": distance,
                    "fov_deg": fov_deg,
                    "off_axis_deg": off_axis_deg,
                    "vert_tilt_deg": vert_tilt_deg,
                    "comfort_score": comfort_score,
                    "comfort_label": comfort_label,
                    "eye_position": eye_pos,
                }
            )
    return seats


_BASE_SEAT_GRID: tuple[dict, ...] = tuple(_build_base_grid())
_BASE_SEAT_MAP: dict[str, dict] = {seat["id"]: seat for seat in _BASE_SEAT_GRID}
_BASE_SEAT_BY_INDEX: dict[int, dict] = {seat["index"]: seat for seat in _BASE_SEAT_GRID}


def get_layout_metadata() -> dict:
    """Return layout structural metadata matching js/layout.js."""
    return {
        "row_letters": list(ROW_LETTERS),
        "rows": ROWS,
        "blocks": list(BLOCKS),
        "seats_per_row": SEATS_PER_ROW,
        "aisle_after_seats": list(AISLE_AFTER_SEATS),
        "total_seats": TOTAL_SEATS,
        "best_rows": ["F", "G", "H"],
        "best_seat_numbers": list(range(8, 16)),
        "tiers": dict(TIER_LABELS),
    }


def list_halls() -> list[dict]:
    """Return all configured cinema halls."""
    return [dict(hall, layout=get_layout_metadata()) for hall in HALLS.values()]


def get_hall(hall_id: str) -> dict | None:
    """Return a single hall by ID, or None if not found."""
    hall = HALLS.get(hall_id)
    if hall is None:
        return None
    return dict(hall, layout=get_layout_metadata())


def get_seat_grid(hall_id: str = "hall-1") -> list[dict]:
    """Return copies of all 264 seat records for a hall."""
    if hall_id not in HALLS:
        raise ValueError(f"Unknown hall_id: {hall_id}")
    return [dict(seat, eye_position=dict(seat["eye_position"])) for seat in _BASE_SEAT_GRID]


def get_seat_map(hall_id: str = "hall-1") -> dict[str, dict]:
    """Return mapping of seat_id -> seat dict for a hall."""
    return {seat["id"]: seat for seat in get_seat_grid(hall_id)}


def get_seat(seat_id: str, hall_id: str = "hall-1") -> dict | None:
    """Lookup a single seat by ID (case-insensitive)."""
    if hall_id not in HALLS:
        raise ValueError(f"Unknown hall_id: {hall_id}")
    normalized = str(seat_id).strip().upper()
    seat = _BASE_SEAT_MAP.get(normalized)
    if seat is None:
        return None
    return dict(seat, eye_position=dict(seat["eye_position"]))


def get_seat_by_index(index: int) -> dict | None:
    """Lookup a seat by 0-based layout index."""
    seat = _BASE_SEAT_BY_INDEX.get(index)
    if seat is None:
        return None
    return dict(seat, eye_position=dict(seat["eye_position"]))


def validate_seat_ids(seat_ids: Iterable[str]) -> list[str]:
    """Normalize and validate seat IDs; raise ValueError on invalid or duplicate IDs."""
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in seat_ids:
        sid = str(raw).strip().upper()
        if sid not in _BASE_SEAT_MAP:
            raise ValueError(f"Invalid seat ID: {raw!r}")
        if sid in seen:
            raise ValueError(f"Duplicate seat ID: {sid}")
        seen.add(sid)
        normalized.append(sid)
    return normalized
