"""Sandboxed 8-client concurrency race test against seat F11 (100% isolated from live state)."""

from __future__ import annotations

import json
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from modules import bookings, movies, seats, storage

TARGET_SHOWTIME_ID = "charge-4dx-2030"
TARGET_SEAT_ID = "F11"
RACE_CLIENT_COUNT = 8


def run_eight_client_race() -> dict[str, Any]:
    """Run 8 synchronized threads racing to book seat F11 inside a disposable temp directory."""
    showtime = movies.get_showtime(TARGET_SHOWTIME_ID)
    movie_title = showtime["movie_title"] if showtime else "Charge (4D Special Screening)"

    suite_t0 = time.perf_counter()
    tmp_dir_obj = tempfile.TemporaryDirectory(prefix="0x7_race_sandbox_")
    tmp_path = Path(tmp_dir_obj.name)

    try:
        sandbox = storage.StorageSandbox(tmp_path)
        with sandbox.activate():
            storage.reset_demo_state()
            with storage.transaction() as seeded_state:
                prebooked = seeded_state.setdefault("prebooked_seats", {})
                current_list = list(prebooked.get(TARGET_SHOWTIME_ID, []))
                prebooked[TARGET_SHOWTIME_ID] = [sid for sid in current_list if sid != TARGET_SEAT_ID]
                seeded_state["bookings"] = []

            initial_taken = set(seats.get_taken_seat_ids(TARGET_SHOWTIME_ID))
            if TARGET_SEAT_ID in initial_taken:
                raise RuntimeError(f"Sandbox initialization failed to free seat {TARGET_SEAT_ID}")

        barrier = threading.Barrier(RACE_CLIENT_COUNT, timeout=10.0)

        def _client_worker(client_id: int) -> dict[str, Any]:
            with sandbox.activate():
                barrier.wait()
                req_t0 = time.perf_counter()
                try:
                    record = bookings.create_booking(
                        showtime_id=TARGET_SHOWTIME_ID,
                        seat_ids=[TARGET_SEAT_ID],
                        customer_name=f"Concurrent Client #{client_id}",
                        customer_email=f"client{client_id}@race.local",
                    )
                    elapsed_ms = round((time.perf_counter() - req_t0) * 1000.0, 2)
                    return {
                        "client_id": client_id,
                        "client_label": f"Client {client_id}",
                        "http_status": 201,
                        "outcome": "CREATED",
                        "ticket_code": record["ticket_code"],
                        "booking_id": record["booking_id"],
                        "message": f"Seat {TARGET_SEAT_ID} reserved · Ticket {record['ticket_code']}",
                        "elapsed_ms": elapsed_ms,
                    }
                except bookings.BookingError as exc:
                    elapsed_ms = round((time.perf_counter() - req_t0) * 1000.0, 2)
                    outcome = "CONFLICT" if exc.status_code == 409 else "ERROR"
                    return {
                        "client_id": client_id,
                        "client_label": f"Client {client_id}",
                        "http_status": exc.status_code,
                        "outcome": outcome,
                        "ticket_code": None,
                        "booking_id": None,
                        "message": exc.message,
                        "elapsed_ms": elapsed_ms,
                    }
                except Exception as exc:  # pragma: no cover - defensive catch
                    elapsed_ms = round((time.perf_counter() - req_t0) * 1000.0, 2)
                    return {
                        "client_id": client_id,
                        "client_label": f"Client {client_id}",
                        "http_status": 500,
                        "outcome": "ERROR",
                        "ticket_code": None,
                        "booking_id": None,
                        "message": str(exc),
                        "elapsed_ms": elapsed_ms,
                    }

        with ThreadPoolExecutor(max_workers=RACE_CLIENT_COUNT) as executor:
            futures = [executor.submit(_client_worker, idx) for idx in range(1, RACE_CLIENT_COUNT + 1)]
            client_results = [fut.result() for fut in futures]

        # Re-read the final persisted sandbox JSON directly from disk to verify authoritative record count
        persisted_raw = sandbox.state_file.read_text(encoding="utf-8")
        persisted_state = json.loads(persisted_raw)
        persisted_bookings = [
            record
            for record in persisted_state.get("bookings", [])
            if record.get("showtime_id") == TARGET_SHOWTIME_ID
            and record.get("status") == "confirmed"
            and TARGET_SEAT_ID in (record.get("seats") or [])
        ]
        unique_booking_records = len(persisted_bookings)
    finally:
        tmp_dir_obj.cleanup()

    total_elapsed_ms = round((time.perf_counter() - suite_t0) * 1000.0, 2)
    ordered_results = sorted(client_results, key=lambda item: item["client_id"])
    created = sum(1 for item in ordered_results if item["http_status"] == 201)
    conflicts = sum(1 for item in ordered_results if item["http_status"] == 409)
    other = len(ordered_results) - created - conflicts
    double_booking = unique_booking_records != 1
    passed = (
        len(ordered_results) == RACE_CLIENT_COUNT
        and created == 1
        and conflicts == RACE_CLIENT_COUNT - 1
        and other == 0
        and unique_booking_records == 1
        and not double_booking
    )
    winner = next((item for item in ordered_results if item["http_status"] == 201), None)

    return {
        "passed": passed,
        "invariant": "PASS" if passed else "FAIL",
        "target_showtime_id": TARGET_SHOWTIME_ID,
        "target_movie_title": movie_title,
        "target_seat": TARGET_SEAT_ID,
        "attempts": len(ordered_results),
        "created": created,
        "conflicts": conflicts,
        "other": other,
        "unique_booking_records": unique_booking_records,
        "double_booking": double_booking,
        "winner_client": winner["client_id"] if winner else None,
        "winner_ticket_code": winner["ticket_code"] if winner else None,
        "total_elapsed_ms": total_elapsed_ms,
        "sandbox_isolated": True,
        "sandbox_cleaned_up": not tmp_path.exists(),
        "results": ordered_results,
    }
