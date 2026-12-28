"""Atomic multi-seat booking creation (1-6 seats), conflict rejection, listing, and cancellation."""

from __future__ import annotations

import copy
import secrets
from datetime import datetime, timezone
from typing import Any

from modules.halls import validate_seat_ids
from modules.movies import get_showtime
from modules.pricing import calculate_quote
from modules.seats import compute_taken_seat_ids
from modules.storage import read_state, transaction
from modules.tickets import generate_ticket_code, issue_signed_ticket

MIN_SEATS_PER_BOOKING = 1
MAX_SEATS_PER_BOOKING = 6


class BookingError(Exception):
    """Base error for booking operations."""

    status_code = 400
    error_code = "booking_error"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "error": self.error_code,
            "message": self.message,
        }
        payload.update(self.details)
        return payload


class BookingValidationError(BookingError):
    """Invalid booking payload or seat count."""

    status_code = 400
    error_code = "validation_error"


class BookingNotFoundError(BookingError):
    """Booking, ticket, or showtime not found."""

    status_code = 404
    error_code = "not_found"


class SeatConflictError(BookingError):
    """One or more requested seats are already booked (HTTP 409)."""

    status_code = 409
    error_code = "seat_conflict"

    def __init__(self, conflicts: list[str], showtime_id: str) -> None:
        self.conflicts = conflicts
        seat_list = ", ".join(conflicts)
        super().__init__(
            f"Seat(s) already taken for {showtime_id}: {seat_list}",
            details={
                "showtime_id": showtime_id,
                "conflicts": conflicts,
            },
        )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_booking_seats(seat_ids: Any) -> list[str]:
    if not isinstance(seat_ids, list):
        raise BookingValidationError("seat_ids must be a non-empty list of seat IDs")
    if len(seat_ids) < MIN_SEATS_PER_BOOKING or len(seat_ids) > MAX_SEATS_PER_BOOKING:
        raise BookingValidationError(
            f"You can book between {MIN_SEATS_PER_BOOKING} and {MAX_SEATS_PER_BOOKING} seats per booking"
        )
    try:
        return validate_seat_ids(seat_ids)
    except ValueError as exc:
        raise BookingValidationError(str(exc)) from exc


def create_booking(
    showtime_id: str,
    seat_ids: list[str],
    customer_name: str = "Guest",
    customer_email: str = "",
    snacks: Any = None,
) -> dict[str, Any]:
    """Atomically reserve 1-6 seats for a showtime, rejecting conflicts with HTTP 409."""
    if not showtime_id or not isinstance(showtime_id, str):
        raise BookingValidationError("showtime_id is required")

    showtime = get_showtime(showtime_id)
    if showtime is None:
        raise BookingNotFoundError(f"Unknown showtime_id: {showtime_id}")

    normalized_seats = _normalize_booking_seats(seat_ids)
    clean_name = (customer_name or "Guest").strip()[:80] or "Guest"
    clean_email = (customer_email or "").strip()[:120]

    try:
        quote = calculate_quote(showtime_id, normalized_seats, snacks=snacks)
    except ValueError as exc:
        raise BookingValidationError(str(exc)) from exc

    with transaction() as state:
        taken = set(compute_taken_seat_ids(showtime_id, state))
        conflicts = [sid for sid in normalized_seats if sid in taken]
        if conflicts:
            raise SeatConflictError(conflicts, showtime_id)

        existing_codes = {b.get("ticket_code", "") for b in state.get("bookings", [])}
        ticket_code = generate_ticket_code(existing_codes)
        booking_id = f"bk_{secrets.token_hex(6)}"
        ticket_bundle = issue_signed_ticket(ticket_code, showtime_id, normalized_seats)

        booking_record: dict[str, Any] = {
            "booking_id": booking_id,
            "ticket_code": ticket_code,
            "status": "confirmed",
            "ticket_status": "unused",
            "checked_in_at": None,
            "created_at": _now_iso(),
            "cancelled_at": None,
            "showtime_id": showtime_id,
            "movie_id": showtime["movie_id"],
            "movie_title": showtime["movie_title"],
            "hall_id": showtime["hall_id"],
            "hall_name": showtime["hall_name"],
            "format": showtime["format"],
            "date_label": showtime["date_label"],
            "start_time": showtime["start_time"],
            "effects_4d_default": showtime["effects_4d_default"],
            "customer_name": clean_name,
            "customer_email": clean_email,
            "seats": normalized_seats,
            "seat_items": quote["seat_items"],
            "snacks": quote["snack_items"],
            "pricing": {
                "currency": quote["currency"],
                "currency_symbol": quote["currency_symbol"],
                "seats_base_subtotal": quote["seats_base_subtotal"],
                "format_surcharge_total": quote["format_surcharge_total"],
                "seats_subtotal": quote["seats_subtotal"],
                "snacks_subtotal": quote["snacks_subtotal"],
                "subtotal": quote["subtotal"],
                "total": quote["total"],
            },
            "qr_payload": ticket_bundle["qr_payload"],
            "signed_payload": ticket_bundle["signed_payload"],
            "verify_url": ticket_bundle["verify_url"],
            "qr_svg": ticket_bundle["qr_svg"],
        }

        state.setdefault("bookings", []).append(booking_record)
        return copy.deepcopy(booking_record)


def list_bookings(showtime_id: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
    """List bookings, newest first, optionally filtered by showtime_id and/or status."""
    snapshot = read_state()
    bookings = list(snapshot.get("bookings", []))
    if showtime_id:
        bookings = [b for b in bookings if b.get("showtime_id") == showtime_id]
    if status:
        target_status = status.strip().lower()
        bookings = [b for b in bookings if str(b.get("status", "")).lower() == target_status]
    bookings.reverse()
    return bookings


def get_booking(booking_ref: str) -> dict[str, Any]:
    """Lookup a booking by booking_id or ticket_code (case-insensitive for ticket_code)."""
    ref = (booking_ref or "").strip()
    ref_upper = ref.upper()
    snapshot = read_state()
    for booking in snapshot.get("bookings", []):
        if booking.get("booking_id") == ref or booking.get("ticket_code", "").upper() == ref_upper:
            return booking
    raise BookingNotFoundError(f"Booking not found: {booking_ref}")


def cancel_booking(booking_ref: str) -> dict[str, Any]:
    """Cancel a confirmed booking atomically, freeing its seats immediately."""
    ref = (booking_ref or "").strip()
    ref_upper = ref.upper()

    with transaction() as state:
        for booking in state.get("bookings", []):
            if booking.get("booking_id") == ref or booking.get("ticket_code", "").upper() == ref_upper:
                if booking.get("status") == "cancelled":
                    raise BookingError(
                        f"Booking {booking['booking_id']} is already cancelled"
                    )
                booking["status"] = "cancelled"
                booking["cancelled_at"] = _now_iso()
                return copy.deepcopy(booking)

    raise BookingNotFoundError(f"Booking not found: {booking_ref}")
