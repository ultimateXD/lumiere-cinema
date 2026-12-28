"""HMAC-SHA256 QR ticket signing and offline check-in verification (100% Python stdlib)."""

from __future__ import annotations

import hashlib
import hmac
import os
import sys
from datetime import datetime, timezone
from typing import Any, Iterable

HMAC_SECRET_ENV = "CINEMA_HMAC_SECRET"
PAYLOAD_VERSION = "v1"
MAX_PAYLOAD_LENGTH = 256
SIGNATURE_HEX_LEN = 16

_HEX_CHARS = frozenset("0123456789abcdef")

# Offline-demo fallback secret used ONLY when CINEMA_HMAC_SECRET is unset.
# Never expose this constant in HTML, JS, API JSON, QR payloads, or cinema_state.json.
_OFFLINE_DEMO_FALLBACK_HMAC_SECRET = b"0x7-cinema-offline-demo-fallback-hmac-secret-key-v1"
_FALLBACK_WARNING_EMITTED = False


class TicketForgeryError(ValueError):
    """Raised when a QR ticket payload is malformed, tampered, or fails HMAC verification."""


def now_utc_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def get_hmac_secret() -> bytes:
    """Load HMAC secret bytes from CINEMA_HMAC_SECRET with a single startup fallback warning."""
    global _FALLBACK_WARNING_EMITTED
    env_secret = os.environ.get(HMAC_SECRET_ENV, "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    if not _FALLBACK_WARNING_EMITTED:
        _FALLBACK_WARNING_EMITTED = True
        sys.stderr.write(
            f"[0x7-cinema] WARNING: {HMAC_SECRET_ENV} not set; "
            "using offline-demo fallback HMAC secret.\n"
        )
    return _OFFLINE_DEMO_FALLBACK_HMAC_SECRET


# Trigger startup secret check once on import so the fallback warning is emitted at startup if active.
get_hmac_secret()


def _compute_signature_hex(unsigned_body: str, secret: bytes) -> str:
    if not isinstance(secret, (bytes, bytearray)) or len(secret) == 0:
        raise ValueError("HMAC secret must be non-empty bytes")
    digest = hmac.new(bytes(secret), unsigned_body.encode("utf-8"), hashlib.sha256).hexdigest()
    return digest[:SIGNATURE_HEX_LEN]


def build_signed_payload(
    ticket_code: str,
    showtime_id: str,
    seats: list[str] | Iterable[str],
    secret: bytes,
) -> str:
    """Build canonical v1 HMAC-signed QR ticket payload.

    Canonical unsigned body: v1|<ticket_code>|<showtime_id>|<comma_separated_sorted_seats>
    Signed payload:          <unsigned_body>|<hmac_sha256_hex[:16]>
    """
    if not isinstance(secret, (bytes, bytearray)) or len(secret) == 0:
        raise ValueError("secret must be non-empty bytes")

    clean_code = str(ticket_code or "").strip().upper()
    if not clean_code or "|" in clean_code or any(ch.isspace() for ch in clean_code):
        raise ValueError("Invalid ticket_code for signed payload")

    clean_showtime = str(showtime_id or "").strip()
    if not clean_showtime or "|" in clean_showtime or any(ch.isspace() for ch in clean_showtime):
        raise ValueError("Invalid showtime_id for signed payload")

    if seats is None or isinstance(seats, (str, bytes)):
        raise ValueError("seats must be an iterable of seat IDs")

    normalized_seats: list[str] = []
    for raw_seat in seats:
        seat_id = str(raw_seat or "").strip().upper()
        if not seat_id or "|" in seat_id or "," in seat_id or any(ch.isspace() for ch in seat_id):
            raise ValueError(f"Invalid seat ID for signed payload: {raw_seat!r}")
        normalized_seats.append(seat_id)

    if not normalized_seats:
        raise ValueError("seats must contain at least one seat ID")
    if len(set(normalized_seats)) != len(normalized_seats):
        raise ValueError("seats must not contain duplicates")

    sorted_seats = sorted(normalized_seats)
    unsigned_body = f"{PAYLOAD_VERSION}|{clean_code}|{clean_showtime}|{','.join(sorted_seats)}"
    sig_hex = _compute_signature_hex(unsigned_body, bytes(secret))
    return f"{unsigned_body}|{sig_hex}"


def parse_and_verify_signature(payload: str, secret: bytes) -> dict[str, Any]:
    """Parse and cryptographically verify a canonical v1 signed QR payload.

    Raises TicketForgeryError on any length, structure, version, or HMAC mismatch
    without leaking expected signatures or secret material.
    """
    if not isinstance(secret, (bytes, bytearray)) or len(secret) == 0:
        raise ValueError("secret must be non-empty bytes")

    if not isinstance(payload, str) or not payload or len(payload) > MAX_PAYLOAD_LENGTH:
        raise TicketForgeryError("Invalid or oversized QR ticket payload.")

    if any(ord(ch) < 32 or ord(ch) > 126 for ch in payload):
        raise TicketForgeryError("QR ticket payload contains invalid characters.")

    segments = payload.split("|")
    if len(segments) != 5:
        raise TicketForgeryError("Malformed QR ticket payload structure.")

    version, ticket_code, showtime_id, seats_segment, sig_hex = segments

    if version != PAYLOAD_VERSION:
        raise TicketForgeryError("Unsupported QR ticket payload version.")

    if not ticket_code or ticket_code != ticket_code.strip().upper() or any(ch.isspace() for ch in ticket_code):
        raise TicketForgeryError("Malformed ticket code in QR payload.")

    if not showtime_id or showtime_id != showtime_id.strip() or any(ch.isspace() for ch in showtime_id):
        raise TicketForgeryError("Malformed showtime ID in QR payload.")

    if not seats_segment:
        raise TicketForgeryError("Missing seat list in QR payload.")

    seats = seats_segment.split(",")
    for seat_id in seats:
        if not seat_id or seat_id != seat_id.strip().upper() or any(ch.isspace() for ch in seat_id):
            raise TicketForgeryError("Malformed seat ID in QR payload.")

    if len(set(seats)) != len(seats) or seats != sorted(seats):
        raise TicketForgeryError("Non-canonical seat list in QR payload.")

    if len(sig_hex) != SIGNATURE_HEX_LEN or any(ch not in _HEX_CHARS for ch in sig_hex):
        raise TicketForgeryError("Malformed signature segment in QR payload.")

    unsigned_body = f"{PAYLOAD_VERSION}|{ticket_code}|{showtime_id}|{','.join(seats)}"
    expected_sig = _compute_signature_hex(unsigned_body, bytes(secret))

    if not hmac.compare_digest(sig_hex.encode("ascii"), expected_sig.encode("ascii")):
        raise TicketForgeryError("QR ticket signature verification failed.")

    return {
        "version": version,
        "ticket_code": ticket_code,
        "showtime_id": showtime_id,
        "seats": seats,
        "unsigned_body": unsigned_body,
        "signature": sig_hex,
    }


def _booking_public_view(booking: dict[str, Any]) -> dict[str, Any]:
    """Build a safe public booking summary (never includes secrets or internal state)."""
    raw_ticket_status = booking.get("ticket_status")
    ticket_status = str(raw_ticket_status).strip().lower() if raw_ticket_status else "unused"
    return {
        "booking_id": booking.get("booking_id"),
        "ticket_code": booking.get("ticket_code"),
        "status": booking.get("status"),
        "ticket_status": ticket_status,
        "checked_in_at": booking.get("checked_in_at"),
        "cancelled_at": booking.get("cancelled_at"),
        "showtime_id": booking.get("showtime_id"),
        "movie_title": booking.get("movie_title"),
        "hall_name": booking.get("hall_name"),
        "format": booking.get("format"),
        "date_label": booking.get("date_label"),
        "start_time": booking.get("start_time"),
        "customer_name": booking.get("customer_name"),
        "seats": list(booking.get("seats", [])),
    }


def build_verification_response(
    http_status: int,
    code: str,
    valid: bool,
    message: str,
    *,
    ticket_code: str | None = None,
    booking: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build standardized verification JSON response body."""
    summary = _booking_public_view(booking) if booking is not None else None
    return {
        "valid": valid,
        "code": code,
        "status": code,
        "http_status": http_status,
        "message": message,
        "ticket_code": summary["ticket_code"] if summary else ticket_code,
        "showtime_id": summary["showtime_id"] if summary else None,
        "seats": summary["seats"] if summary else None,
        "ticket_status": summary["ticket_status"] if summary else None,
        "checked_in_at": summary["checked_in_at"] if summary else None,
        "booking": summary,
    }


def verify_and_consume_ticket(
    state: dict[str, Any],
    parsed: dict[str, Any],
    now_iso: str,
) -> tuple[int, dict[str, Any]]:
    """Verify parsed ticket claims against authoritative state and consume if unused.

    Must be executed inside modules.storage's lock transaction for atomic single-use check-in.
    """
    target_code = str(parsed.get("ticket_code", "")).strip().upper()
    claim_showtime = str(parsed.get("showtime_id", "")).strip()
    claim_seats = sorted(str(s).strip().upper() for s in parsed.get("seats", []) if str(s).strip())

    matched_booking: dict[str, Any] | None = None
    for record in state.get("bookings", []):
        if str(record.get("ticket_code", "")).strip().upper() == target_code:
            matched_booking = record
            break

    if matched_booking is None:
        return (
            404,
            build_verification_response(
                404,
                "UNKNOWN",
                False,
                f"Ticket {target_code} was not found in cinema bookings.",
                ticket_code=target_code,
            ),
        )

    server_showtime = str(matched_booking.get("showtime_id", "")).strip()
    server_seats = sorted(
        str(s).strip().upper() for s in matched_booking.get("seats", []) if str(s).strip()
    )
    if claim_showtime != server_showtime or claim_seats != server_seats:
        return (
            400,
            build_verification_response(
                400,
                "FORGED",
                False,
                "Signed ticket claims do not match authoritative booking state.",
                ticket_code=target_code,
            ),
        )

    booking_status = str(matched_booking.get("status", "")).strip().lower()
    if booking_status == "cancelled":
        return (
            410,
            build_verification_response(
                410,
                "CANCELLED",
                False,
                f"Booking {matched_booking.get('ticket_code')} was cancelled and cannot be admitted.",
                booking=matched_booking,
            ),
        )

    # Legacy active bookings created before Feature A2 may omit ticket_status -> treat as "unused".
    raw_ticket_status = matched_booking.get("ticket_status")
    current_ticket_status = str(raw_ticket_status).strip().lower() if raw_ticket_status else "unused"

    if current_ticket_status == "used":
        return (
            409,
            build_verification_response(
                409,
                "ALREADY_USED",
                False,
                f"Ticket {matched_booking.get('ticket_code')} has already been checked in.",
                booking=matched_booking,
            ),
        )

    matched_booking["ticket_status"] = "used"
    matched_booking["checked_in_at"] = now_iso
    return (
        200,
        build_verification_response(
            200,
            "VALID",
            True,
            f"Ticket {matched_booking.get('ticket_code')} verified and checked in.",
            booking=matched_booking,
        ),
    )
