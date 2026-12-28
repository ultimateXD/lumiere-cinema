"""Live seat availability merging hall grid with pre-booked and confirmed bookings."""

from __future__ import annotations

from typing import Any

from modules.halls import get_hall, get_layout_metadata, get_seat_grid
from modules.movies import get_showtime
from modules.pricing import get_seat_price_breakdown
from modules.storage import read_state


def compute_taken_seat_ids(showtime_id: str, state: dict[str, Any]) -> list[str]:
    """Compute sorted taken seat IDs for a showtime from a state snapshot."""
    showtime = get_showtime(showtime_id)
    if showtime is None:
        raise ValueError(f"Unknown showtime_id: {showtime_id!r}")

    prebooked = set(state.get("prebooked_seats", {}).get(showtime_id, []))
    booked: set[str] = set()
    for booking in state.get("bookings", []):
        if booking.get("showtime_id") == showtime_id and booking.get("status") == "confirmed":
            booked.update(booking.get("seats", []))

    combined = prebooked | booked
    grid = get_seat_grid(showtime["hall_id"])
    return [seat["id"] for seat in grid if seat["id"] in combined]


def get_taken_seat_ids(showtime_id: str, state: dict[str, Any] | None = None) -> list[str]:
    """Return exact list of taken seat IDs (ordered by seat index) for a showtime."""
    snapshot = state if state is not None else read_state()
    return compute_taken_seat_ids(showtime_id, snapshot)


def get_showtime_availability_summary(showtime_id: str, state: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return compact availability metrics for showtime listings."""
    showtime = get_showtime(showtime_id)
    if showtime is None:
        raise ValueError(f"Unknown showtime_id: {showtime_id!r}")
    snapshot = state if state is not None else read_state()
    taken_set = set(compute_taken_seat_ids(showtime_id, snapshot))
    grid = get_seat_grid(showtime["hall_id"])
    total = len(grid)
    taken_count = len(taken_set)
    best_available = sum(1 for s in grid if s["is_best"] and s["id"] not in taken_set)
    return {
        "total_seats": total,
        "taken_seats_count": taken_count,
        "available_seats_count": total - taken_count,
        "available_seats": total - taken_count,
        "occupancy_pct": round((taken_count / total) * 100.0, 1),
        "best_available_count": best_available,
    }


def get_showtime_seats(showtime_id: str) -> dict[str, Any]:
    """Return full 264-seat auditorium state + taken_seats list for frontend 3D sync."""
    showtime = get_showtime(showtime_id)
    if showtime is None:
        raise ValueError(f"Unknown showtime_id: {showtime_id!r}")

    hall = get_hall(showtime["hall_id"])
    assert hall is not None

    snapshot = read_state()
    prebooked_set = set(snapshot.get("prebooked_seats", {}).get(showtime_id, []))
    booked_set: set[str] = set()
    for booking in snapshot.get("bookings", []):
        if booking.get("showtime_id") == showtime_id and booking.get("status") == "confirmed":
            booked_set.update(booking.get("seats", []))
    taken_set = prebooked_set | booked_set

    grid = get_seat_grid(showtime["hall_id"])
    hall_format = showtime["format"]

    enriched_seats: list[dict[str, Any]] = []
    taken_seats: list[str] = []
    taken_indices: list[int] = []
    best_available = 0

    for seat in grid:
        is_taken = seat["id"] in taken_set
        if is_taken:
            taken_seats.append(seat["id"])
            taken_indices.append(seat["index"])
        elif seat["is_best"]:
            best_available += 1

        pricing = get_seat_price_breakdown(seat, hall_format)
        enriched_seats.append(
            {
                **seat,
                "taken": is_taken,
                "status": "taken" if is_taken else "available",
                "source": (
                    "booked"
                    if seat["id"] in booked_set
                    else ("seeded" if seat["id"] in prebooked_set else None)
                ),
                "base_price": pricing["base_price"],
                "format_surcharge": pricing["format_surcharge"],
                "price": pricing["price"],
            }
        )

    total = len(enriched_seats)
    taken_count = len(taken_seats)

    return {
        "showtime_id": showtime_id,
        "movie_id": showtime["movie_id"],
        "movie_title": showtime["movie_title"],
        "movie_short_title": showtime["movie_short_title"],
        "video_url": showtime["video_url"],
        "poster_url": showtime["poster_url"],
        "hall_id": showtime["hall_id"],
        "hall_name": hall["name"],
        "format": hall_format,
        "supports_4d": showtime["supports_4d"],
        "effects_4d_default": showtime["effects_4d_default"],
        "cue_track": showtime["cue_track"],
        "has_4d_cues": showtime["has_4d_cues"],
        "layout": get_layout_metadata(),
        "summary": {
            "total": total,
            "taken": taken_count,
            "available": total - taken_count,
            "occupancy_pct": round((taken_count / total) * 100.0, 1),
            "best_available": best_available,
        },
        "taken_seats": taken_seats,
        "taken_indices": taken_indices,
        "seats": enriched_seats,
    }
