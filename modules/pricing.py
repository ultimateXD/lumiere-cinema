"""Ticket tier pricing, format surcharges, optional snack combos, and quote breakdown."""

from __future__ import annotations

from typing import Any

from modules.halls import TIER_LABELS, get_seat, validate_seat_ids
from modules.movies import get_showtime

CURRENCY = "EUR"
CURRENCY_SYMBOL = "€"

TIER_BASE_PRICES: dict[str, float] = {
    "front_row": 11.00,
    "standard": 13.00,
    "best_view": 15.00,
    "vip": 18.00,
}

FORMAT_SURCHARGES: dict[str, float] = {
    "4DX Laser": 4.00,
    "Dolby Atmos": 2.50,
    "Standard 3D": 1.50,
}

SNACK_COMBOS: dict[str, dict[str, Any]] = {
    "popcorn_drink": {
        "id": "popcorn_drink",
        "name": "Popcorn & Drink",
        "description": "Large buttered popcorn + 500ml craft soda",
        "price": 7.50,
        "category": "combo",
        "image_url": "/assets/extras/popcorn.jpg",
    },
    "nachos_deluxe": {
        "id": "nachos_deluxe",
        "name": "Nachos Deluxe",
        "description": "Warm tortilla chips with aged cheddar, salsa & jalapeños",
        "price": 8.50,
        "category": "combo",
        "image_url": "/assets/extras/nachos.jpg",
    },
    "couple_combo": {
        "id": "couple_combo",
        "name": "Couple Combo",
        "description": "Jumbo shared popcorn + 2 large drinks + chocolate bites",
        "price": 14.00,
        "category": "combo",
        "image_url": "/assets/extras/couple.jpg",
    },
    "cola_large": {
        "id": "cola_large",
        "name": "Large Soft Drink",
        "description": "Ice-cold 750ml dark cola served over crystal ice",
        "price": 4.00,
        "category": "drink",
        "image_url": "/assets/extras/cola.jpg",
    },
    "slush_berry": {
        "id": "slush_berry",
        "name": "Frozen Berry Slush",
        "description": "Sub-zero wild berry & blackcurrant crushed ice slush",
        "price": 5.00,
        "category": "drink",
        "image_url": "/assets/extras/slush.jpg",
    },
    "mineral_water": {
        "id": "mineral_water",
        "name": "Chilled Mineral Water",
        "description": "500ml still alpine spring water served chilled",
        "price": 2.50,
        "category": "drink",
        "image_url": "/assets/extras/water.jpg",
    },
}


def get_starting_price(hall_format: str) -> float:
    """Compute the lowest seat price (front_row + format surcharge) in EUR."""
    lowest_base = min(TIER_BASE_PRICES.values())
    surcharge = FORMAT_SURCHARGES.get(hall_format, 0.0)
    return round(lowest_base + surcharge, 2)


def get_pricing_catalog() -> dict[str, Any]:
    """Return all ticket tiers, format surcharges, and snack combos."""
    tiers = [
        {
            "tier": tier_key,
            "label": TIER_LABELS[tier_key],
            "base_price": price,
        }
        for tier_key, price in TIER_BASE_PRICES.items()
    ]
    formats = [
        {"format": fmt, "surcharge": surcharge}
        for fmt, surcharge in FORMAT_SURCHARGES.items()
    ]
    return {
        "currency": CURRENCY,
        "currency_symbol": CURRENCY_SYMBOL,
        "tiers": tiers,
        "format_surcharges": formats,
        "snacks": [dict(item) for item in SNACK_COMBOS.values()],
    }


def get_seat_price_breakdown(seat: dict[str, Any], hall_format: str) -> dict[str, Any]:
    """Compute base price, format surcharge, and total price for a single seat."""
    tier = seat["tier"]
    base_price = TIER_BASE_PRICES[tier]
    surcharge = FORMAT_SURCHARGES.get(hall_format, 0.0)
    total = round(base_price + surcharge, 2)
    return {
        "base_price": round(base_price, 2),
        "format_surcharge": round(surcharge, 2),
        "price": total,
    }


def normalize_snacks(snacks: Any) -> list[dict[str, Any]]:
    """Normalize snack input (None, list of IDs, list of {id, quantity}, or {id: qty})."""
    if snacks is None:
        return []

    counts: dict[str, int] = {}

    if isinstance(snacks, dict):
        for snack_id, qty in snacks.items():
            sid = str(snack_id).strip()
            if sid not in SNACK_COMBOS:
                raise ValueError(f"Unknown snack combo: {snack_id!r}")
            if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
                raise ValueError(f"Invalid quantity for snack {sid!r}: {qty!r}")
            counts[sid] = counts.get(sid, 0) + qty
    elif isinstance(snacks, list):
        for entry in snacks:
            if isinstance(entry, str):
                sid = entry.strip()
                qty = 1
            elif isinstance(entry, dict):
                sid = str(entry.get("id", "")).strip()
                qty = entry.get("quantity", 1)
            else:
                raise ValueError(f"Invalid snack entry: {entry!r}")

            if sid not in SNACK_COMBOS:
                raise ValueError(f"Unknown snack combo: {sid!r}")
            if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
                raise ValueError(f"Invalid quantity for snack {sid!r}: {qty!r}")
            counts[sid] = counts.get(sid, 0) + qty
    else:
        raise ValueError("snacks must be a list or mapping")

    items: list[dict[str, Any]] = []
    for sid, qty in counts.items():
        combo = SNACK_COMBOS[sid]
        unit_price = round(combo["price"], 2)
        line_total = round(unit_price * qty, 2)
        items.append(
            {
                "id": sid,
                "name": combo["name"],
                "category": combo["category"],
                "image_url": combo["image_url"],
                "quantity": qty,
                "unit_price": unit_price,
                "line_total": line_total,
            }
        )
    return items


def calculate_quote(
    showtime_id: str,
    seat_ids: list[str],
    snacks: Any = None,
) -> dict[str, Any]:
    """Calculate itemized seat + surcharge + snack breakdown for a showtime."""
    showtime = get_showtime(showtime_id)
    if showtime is None:
        raise ValueError(f"Unknown showtime_id: {showtime_id!r}")

    normalized_seats = validate_seat_ids(seat_ids)
    hall_id = showtime["hall_id"]
    hall_format = showtime["format"]

    seat_items: list[dict[str, Any]] = []
    seats_base_subtotal = 0.0
    format_surcharge_total = 0.0

    for sid in normalized_seats:
        seat = get_seat(sid, hall_id=hall_id)
        assert seat is not None
        price_info = get_seat_price_breakdown(seat, hall_format)
        seats_base_subtotal += price_info["base_price"]
        format_surcharge_total += price_info["format_surcharge"]
        seat_items.append(
            {
                "seat_id": seat["id"],
                "row": seat["row"],
                "number": seat["number"],
                "tier": seat["tier"],
                "tier_label": seat["tier_label"],
                "comfort_score": seat["comfort_score"],
                "comfort_label": seat["comfort_label"],
                "base_price": price_info["base_price"],
                "format_surcharge": price_info["format_surcharge"],
                "price": price_info["price"],
            }
        )

    snack_items = normalize_snacks(snacks)
    snacks_subtotal = round(sum(item["line_total"] for item in snack_items), 2)
    seats_base_subtotal = round(seats_base_subtotal, 2)
    format_surcharge_total = round(format_surcharge_total, 2)
    seats_subtotal = round(seats_base_subtotal + format_surcharge_total, 2)
    subtotal = round(seats_subtotal + snacks_subtotal, 2)
    total = subtotal

    return {
        "showtime_id": showtime_id,
        "movie_title": showtime["movie_title"],
        "format": hall_format,
        "currency": CURRENCY,
        "currency_symbol": CURRENCY_SYMBOL,
        "seat_count": len(seat_items),
        "seat_items": seat_items,
        "snack_items": snack_items,
        "seats_base_subtotal": seats_base_subtotal,
        "format_surcharge_total": format_surcharge_total,
        "seats_subtotal": seats_subtotal,
        "snacks_subtotal": snacks_subtotal,
        "subtotal": subtotal,
        "total": total,
    }
