"""Read-only box office analytics engine computing EUR revenue, occupancy, and ledger metrics."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from modules.halls import ROW_LETTERS, get_layout_metadata, get_seat_grid
from modules.movies import get_showtime, list_showtimes
from modules.pricing import CURRENCY, CURRENCY_SYMBOL, SNACK_COMBOS
from modules.seats import compute_taken_seat_ids
from modules.tickets import build_qr_payload, build_verify_url


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_cents(amount: Any) -> int:
    try:
        return int(round(float(amount) * 100))
    except (TypeError, ValueError):
        return 0


def _cents_to_eur(cents: int) -> float:
    return round(cents / 100.0, 2)


def _extract_booking_cents(booking: dict[str, Any]) -> tuple[int, int, int]:
    """Return (ticket_cents, extras_cents, total_cents) from stored booking pricing snapshot."""
    pricing_snap = booking.get("pricing") or {}

    if "seats_subtotal" in pricing_snap:
        ticket_cents = _to_cents(pricing_snap.get("seats_subtotal", 0.0))
    elif "seats_base_subtotal" in pricing_snap or "format_surcharge_total" in pricing_snap:
        ticket_cents = _to_cents(pricing_snap.get("seats_base_subtotal", 0.0)) + _to_cents(
            pricing_snap.get("format_surcharge_total", 0.0)
        )
    else:
        ticket_cents = sum(_to_cents(item.get("price", 0.0)) for item in booking.get("seat_items", []))

    if "snacks_subtotal" in pricing_snap:
        extras_cents = _to_cents(pricing_snap.get("snacks_subtotal", 0.0))
    else:
        extras_cents = sum(_to_cents(item.get("line_total", 0.0)) for item in booking.get("snacks", []))

    if "total" in pricing_snap:
        total_cents = _to_cents(pricing_snap.get("total", 0.0))
    else:
        total_cents = ticket_cents + extras_cents

    return ticket_cents, extras_cents, total_cents


def _safe_verify_url(booking: dict[str, Any]) -> str:
    """Reconstruct relative /verify?payload=... link without ever exposing secret material."""
    existing = str(booking.get("verify_url") or "").strip()
    if existing.startswith("/verify"):
        return existing

    signed = str(booking.get("signed_payload") or "").strip()
    if signed.startswith("v1|"):
        return build_verify_url(signed)

    qr_payload = str(booking.get("qr_payload") or "").strip()
    if qr_payload.startswith("v1|"):
        return build_verify_url(qr_payload)

    ticket_code = str(booking.get("ticket_code") or "").strip()
    showtime_id = str(booking.get("showtime_id") or "").strip()
    seats = booking.get("seats") or []
    if ticket_code and showtime_id and seats:
        try:
            rebuilt = build_qr_payload(ticket_code, showtime_id, seats)
            return build_verify_url(rebuilt)
        except ValueError:
            return "/verify"
    return "/verify"


def compute_admin_metrics(state: dict[str, Any]) -> dict[str, Any]:
    """Compute strictly read-only EUR box office KPIs, showtime stats, 264-seat heatmap, and ledger."""
    raw_bookings: list[dict[str, Any]] = list(state.get("bookings", []))
    showtimes_catalog = list_showtimes()
    base_grid = get_seat_grid("hall-1")
    seat_order = {seat["id"]: seat["index"] for seat in base_grid}

    total_revenue_cents = 0
    ticket_revenue_cents = 0
    extras_revenue_cents = 0

    confirmed_bookings = 0
    cancelled_bookings = 0
    checked_in_tickets = 0
    unused_tickets = 0
    confirmed_seats_sold = 0

    showtime_rev_cents: dict[str, int] = {st["id"]: 0 for st in showtimes_catalog}
    showtime_ticket_cents: dict[str, int] = {st["id"]: 0 for st in showtimes_catalog}
    showtime_extras_cents: dict[str, int] = {st["id"]: 0 for st in showtimes_catalog}
    showtime_confirmed_count: dict[str, int] = {st["id"]: 0 for st in showtimes_catalog}
    showtime_booked_seats: dict[str, set[str]] = {st["id"]: set() for st in showtimes_catalog}

    # Seed extras breakdown from authoritative catalog order
    extras_tracker: dict[str, dict[str, Any]] = {}
    for sid, combo in SNACK_COMBOS.items():
        extras_tracker[sid] = {
            "id": sid,
            "name": combo["name"],
            "category": combo["category"],
            "unit_price_eur": round(float(combo["price"]), 2),
            "count": 0,
            "quantity_sold": 0,
            "revenue_cents": 0,
        }

    # Process bookings chronologically
    for record in raw_bookings:
        status = str(record.get("status") or "confirmed").strip().lower()
        raw_t_status = record.get("ticket_status")
        ticket_status = str(raw_t_status).strip().lower() if raw_t_status else "unused"
        st_id = str(record.get("showtime_id") or "").strip()
        seats_list = [str(s).strip().upper() for s in (record.get("seats") or []) if str(s).strip()]

        if status == "cancelled":
            cancelled_bookings += 1
            continue

        if status != "confirmed":
            continue

        confirmed_bookings += 1
        confirmed_seats_sold += len(seats_list)
        if ticket_status == "used":
            checked_in_tickets += 1
        else:
            unused_tickets += 1

        t_cents, e_cents, tot_cents = _extract_booking_cents(record)
        ticket_revenue_cents += t_cents
        extras_revenue_cents += e_cents
        total_revenue_cents += tot_cents

        if st_id in showtime_rev_cents:
            showtime_rev_cents[st_id] += tot_cents
            showtime_ticket_cents[st_id] += t_cents
            showtime_extras_cents[st_id] += e_cents
            showtime_confirmed_count[st_id] += 1
            showtime_booked_seats[st_id].update(seats_list)

        for snack in record.get("snacks") or []:
            snack_id = str(snack.get("id") or "").strip()
            qty = int(snack.get("quantity") or 0)
            if qty <= 0:
                continue
            line_cents = (
                _to_cents(snack.get("line_total"))
                if "line_total" in snack
                else _to_cents(snack.get("unit_price", 0.0)) * qty
            )
            if snack_id not in extras_tracker:
                extras_tracker[snack_id] = {
                    "id": snack_id,
                    "name": str(snack.get("name") or snack_id),
                    "category": str(snack.get("category") or "combo"),
                    "unit_price_eur": _cents_to_eur(_to_cents(snack.get("unit_price", 0.0))),
                    "count": 0,
                    "quantity_sold": 0,
                    "revenue_cents": 0,
                }
            extras_tracker[snack_id]["count"] += qty
            extras_tracker[snack_id]["quantity_sold"] += qty
            extras_tracker[snack_id]["revenue_cents"] += line_cents

    # Per-showtime occupancy & revenue + per-seat occupancy accumulation across all 264 seats
    seat_occupied_counts: dict[str, int] = {seat["id"]: 0 for seat in base_grid}
    seat_booked_counts: dict[str, int] = {seat["id"]: 0 for seat in base_grid}
    per_showtime_seat_map: dict[str, dict[str, Any]] = {}
    showtime_stats: list[dict[str, Any]] = []

    total_occupied_all = 0
    total_capacity_all = 0

    for st in showtimes_catalog:
        st_id = st["id"]
        occupied_ids = compute_taken_seat_ids(st_id, state)
        occupied_set = set(occupied_ids)
        booked_set = showtime_booked_seats.get(st_id, set())
        booked_ids_ordered = sorted(
            (sid for sid in booked_set if sid in seat_order),
            key=lambda sid: seat_order[sid],
        )
        prebooked_set = set(state.get("prebooked_seats", {}).get(st_id, []))
        seeded_ids_ordered = [sid for sid in occupied_ids if sid in prebooked_set and sid not in booked_set]

        for sid in occupied_ids:
            if sid in seat_occupied_counts:
                seat_occupied_counts[sid] += 1
        for sid in booked_ids_ordered:
            if sid in seat_booked_counts:
                seat_booked_counts[sid] += 1

        total_seats = int(st["total_seats"])
        occupied_count = len(occupied_set)
        available_count = max(0, total_seats - occupied_count)
        occ_pct = round((occupied_count / total_seats) * 100.0, 1) if total_seats > 0 else 0.0

        total_occupied_all += occupied_count
        total_capacity_all += total_seats

        per_showtime_seat_map[st_id] = {
            "showtime_id": st_id,
            "movie_title": st["movie_title"],
            "movie_short_title": st["movie_short_title"],
            "format_label": st["format"],
            "occupied_seat_ids": occupied_ids,
            "booked_seat_ids": booked_ids_ordered,
            "seeded_seat_ids": seeded_ids_ordered,
        }

        showtime_stats.append(
            {
                "showtime_id": st_id,
                "movie_id": st["movie_id"],
                "movie_title": st["movie_title"],
                "movie_short_title": st["movie_short_title"],
                "hall_id": st["hall_id"],
                "hall_name": st["hall_name"],
                "date_label": st["date_label"],
                "start_time": st["start_time"],
                "format_label": st["format"],
                "occupied_seats": occupied_count,
                "available_seats": available_count,
                "total_seats": total_seats,
                "occupancy_pct": occ_pct,
                "confirmed_bookings": showtime_confirmed_count.get(st_id, 0),
                "revenue_eur": _cents_to_eur(showtime_rev_cents.get(st_id, 0)),
                "ticket_revenue_eur": _cents_to_eur(showtime_ticket_cents.get(st_id, 0)),
                "extras_revenue_eur": _cents_to_eur(showtime_extras_cents.get(st_id, 0)),
                "booked_seat_ids": booked_ids_ordered,
                "occupied_seat_ids": occupied_ids,
            }
        )

    overall_occupancy_pct = (
        round((total_occupied_all / total_capacity_all) * 100.0, 1) if total_capacity_all > 0 else 0.0
    )

    # 264-seat heatmap aligned 1:1 with modules/halls.py
    showtime_count = len(showtimes_catalog)
    seat_heatmap: list[dict[str, Any]] = []
    row_occupied_totals: dict[str, int] = {letter: 0 for letter in ROW_LETTERS}
    row_booked_totals: dict[str, int] = {letter: 0 for letter in ROW_LETTERS}

    for seat in base_grid:
        sid = seat["id"]
        occ_cnt = seat_occupied_counts[sid]
        bk_cnt = seat_booked_counts[sid]
        row_letter = seat["row"]
        row_occupied_totals[row_letter] += occ_cnt
        row_booked_totals[row_letter] += bk_cnt

        seat_heatmap.append(
            {
                "index": seat["index"],
                "seat_id": sid,
                "id": sid,
                "row": row_letter,
                "row_index": seat["row_index"],
                "number": seat["number"],
                "block": seat["block"],
                "aisle_adjacent": seat["aisle_adjacent"],
                "is_best": seat["is_best"],
                "tier": seat["tier"],
                "tier_label": seat["tier_label"],
                "comfort_score": seat["comfort_score"],
                "occupancy_count": occ_cnt,
                "booked_count": bk_cnt,
                "count": occ_cnt,
                "max_showtimes": showtime_count,
            }
        )

    seats_per_row = len(base_grid) // len(ROW_LETTERS) if ROW_LETTERS else 22
    row_capacity_all = seats_per_row * max(1, showtime_count)
    row_popularity: list[dict[str, Any]] = []
    for row_idx, letter in enumerate(ROW_LETTERS):
        occ_row = row_occupied_totals[letter]
        bk_row = row_booked_totals[letter]
        row_popularity.append(
            {
                "row": letter,
                "row_index": row_idx,
                "seats_per_row": seats_per_row,
                "total_capacity": row_capacity_all,
                "occupied_seats": occ_row,
                "booked_seats": bk_row,
                "occupancy_pct": round((occ_row / row_capacity_all) * 100.0, 1),
            }
        )

    extras_sales: list[dict[str, Any]] = [
        {
            "id": item["id"],
            "name": item["name"],
            "category": item["category"],
            "unit_price_eur": item["unit_price_eur"],
            "count": item["count"],
            "quantity_sold": item["quantity_sold"],
            "revenue_eur": _cents_to_eur(item["revenue_cents"]),
        }
        for item in extras_tracker.values()
    ]

    # Build recent bookings ledger sorted newest-first without exposing any secret
    recent_bookings: list[dict[str, Any]] = []
    for record in reversed(raw_bookings):
        st_id = str(record.get("showtime_id") or "").strip()
        st_meta = get_showtime(st_id)
        raw_t_status = record.get("ticket_status")
        status = str(record.get("status") or "confirmed").strip().lower()
        ticket_status = str(raw_t_status).strip().lower() if raw_t_status else "unused"
        t_cents, e_cents, tot_cents = _extract_booking_cents(record)

        recent_bookings.append(
            {
                "booking_id": record.get("booking_id"),
                "ticket_code": record.get("ticket_code"),
                "customer_name": record.get("customer_name") or "Guest",
                "showtime_id": st_id,
                "movie_title": record.get("movie_title") or (st_meta["movie_title"] if st_meta else st_id),
                "format_label": record.get("format") or (st_meta["format"] if st_meta else ""),
                "date_label": record.get("date_label") or (st_meta["date_label"] if st_meta else ""),
                "start_time": record.get("start_time") or (st_meta["start_time"] if st_meta else ""),
                "seats": list(record.get("seats") or []),
                "ticket_eur": _cents_to_eur(t_cents),
                "extras_eur": _cents_to_eur(e_cents),
                "total_eur": _cents_to_eur(tot_cents),
                "status": status,
                "ticket_status": ticket_status,
                "checked_in_at": record.get("checked_in_at"),
                "created_at": record.get("created_at"),
                "cancelled_at": record.get("cancelled_at"),
                "verify_url": _safe_verify_url(record),
            }
        )

    return {
        "currency": CURRENCY,
        "currency_symbol": CURRENCY_SYMBOL,
        "generated_at": _now_iso(),
        "total_revenue_eur": _cents_to_eur(total_revenue_cents),
        "ticket_revenue_eur": _cents_to_eur(ticket_revenue_cents),
        "extras_revenue_eur": _cents_to_eur(extras_revenue_cents),
        "confirmed_bookings": confirmed_bookings,
        "cancelled_bookings": cancelled_bookings,
        "total_bookings": confirmed_bookings + cancelled_bookings,
        "confirmed_seats_sold": confirmed_seats_sold,
        "checked_in_tickets": checked_in_tickets,
        "unused_tickets": unused_tickets,
        "overall_occupancy_pct": overall_occupancy_pct,
        "total_occupied_seats": total_occupied_all,
        "total_available_seats": max(0, total_capacity_all - total_occupied_all),
        "total_capacity_seats": total_capacity_all,
        "showtimes": showtime_stats,
        "extras_sales": extras_sales,
        "row_popularity": row_popularity,
        "seat_heatmap": seat_heatmap,
        "per_showtime_seat_map": per_showtime_seat_map,
        "recent_bookings": recent_bookings,
        "layout": get_layout_metadata(),
    }
