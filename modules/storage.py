"""Thread-safe local JSON persistence with atomic temp-file writes and auto-seeded demo data."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import random
import tempfile
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from modules.halls import ROWS, SEATS_PER_ROW, TOTAL_SEATS, get_seat_grid, is_best_seat
from modules.movies import list_showtimes

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
STATE_FILE = DATA_DIR / "cinema_state.json"

_LOCK = threading.RLock()
_SANDBOX_CTX: ContextVar[tuple[Path, Path, threading.RLock] | None] = ContextVar(
    "0x7_cinema_storage_sandbox",
    default=None,
)


class StorageSandbox:
    """Thread/context-propagated isolated JSON storage target for sandboxed simulations."""

    def __init__(self, directory: Path | str) -> None:
        self.data_dir = Path(directory)
        self.state_file = self.data_dir / "cinema_state.json"
        self.lock = threading.RLock()

    @contextmanager
    def activate(self) -> Iterator[StorageSandbox]:
        token = _SANDBOX_CTX.set((self.data_dir, self.state_file, self.lock))
        try:
            yield self
        finally:
            _SANDBOX_CTX.reset(token)


def _resolve_target() -> tuple[Path, Path, threading.RLock]:
    sandbox = _SANDBOX_CTX.get()
    if sandbox is not None:
        return sandbox
    return DATA_DIR, STATE_FILE, _LOCK

# Occupancy target: 20% - 30% of 264 seats (~54 to ~78 seats) per showtime
_MIN_PREBOOKED = 54
_MAX_PREBOOKED = 78


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _seed_showtime_seats(showtime_id: str, hall_id: str) -> list[str]:
    """Generate deterministic realistic 1-3 seat pre-booked clusters (~22%-27% occupancy)."""
    digest = hashlib.sha256(showtime_id.encode("utf-8")).digest()
    seed_int = int.from_bytes(digest[:8], "big")
    rng = random.Random(seed_int)

    grid = get_seat_grid(hall_id)
    by_rc = {(s["row_index"], s["number"]): s for s in grid}

    # Pick a target between 58 and 72 seats (~22% - 27%)
    target_count = rng.randint(58, 72)
    taken_indices: set[int] = set()

    # Pass 1: organic row-by-row clusters (similar to js/layout.js TAKEN generator)
    for row_idx in range(ROWS):
        num = 1 + rng.randint(0, 2)
        while num <= SEATS_PER_ROW:
            seat = by_rc[(row_idx, num)]
            busy = 0.36 if is_best_seat(row_idx, num) else 0.21
            if rng.random() < busy:
                group_size = 1 + rng.randint(0, 2)
                for k in range(group_size):
                    if num + k <= SEATS_PER_ROW:
                        taken_indices.add(by_rc[(row_idx, num + k)]["index"])
                num += group_size + 2 + rng.randint(0, 2)
            else:
                num += 2 + rng.randint(0, 2)

    # Trim if above target_count
    if len(taken_indices) > _MAX_PREBOOKED:
        sorted_taken = list(taken_indices)
        rng.shuffle(sorted_taken)
        taken_indices = set(sorted_taken[:target_count])

    # Top up if below _MIN_PREBOOKED
    if len(taken_indices) < _MIN_PREBOOKED:
        candidates = [s["index"] for s in grid if s["index"] not in taken_indices]
        rng.shuffle(candidates)
        needed = max(_MIN_PREBOOKED, target_count) - len(taken_indices)
        taken_indices.update(candidates[:needed])

    # Ensure at least half of the 24 best_view seats remain available for demo booking
    best_taken = [s["index"] for s in grid if s["is_best"] and s["index"] in taken_indices]
    if len(best_taken) > 12:
        rng.shuffle(best_taken)
        for idx in best_taken[12:]:
            taken_indices.remove(idx)

    # Re-check floor after best-seat adjustment
    if len(taken_indices) < _MIN_PREBOOKED:
        non_best_free = [s["index"] for s in grid if not s["is_best"] and s["index"] not in taken_indices]
        rng.shuffle(non_best_free)
        taken_indices.update(non_best_free[: _MIN_PREBOOKED - len(taken_indices)])

    ordered = sorted(taken_indices)
    return [grid[idx]["id"] for idx in ordered]


def build_initial_state() -> dict[str, Any]:
    """Build fresh seeded state covering all configured showtimes."""
    prebooked: dict[str, list[str]] = {}
    for st in list_showtimes():
        prebooked[st["id"]] = _seed_showtime_seats(st["id"], st["hall_id"])

    return {
        "version": 1,
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
        "total_seats_per_hall": TOTAL_SEATS,
        "prebooked_seats": prebooked,
        "bookings": [],
    }


def _atomic_write_json(state: dict[str, Any]) -> None:
    data_dir, state_file, _ = _resolve_target()
    data_dir.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(state, indent=2, ensure_ascii=False)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(data_dir),
            prefix=".cinema_state_",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = tmp.name
            tmp.write(payload)
            tmp.flush()
            os.fsync(tmp.fileno())
        # Closed before os.replace (required on Windows)
        os.replace(tmp_path, state_file)
        tmp_path = None
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def _load_or_seed_unlocked() -> dict[str, Any]:
    _, state_file, _ = _resolve_target()
    if not state_file.exists():
        state = build_initial_state()
        _atomic_write_json(state)
        return state

    with state_file.open("r", encoding="utf-8") as fh:
        state = json.load(fh)

    # Ensure any newly added showtime gets seeded if missing
    changed = False
    prebooked = state.setdefault("prebooked_seats", {})
    for st in list_showtimes():
        if st["id"] not in prebooked:
            prebooked[st["id"]] = _seed_showtime_seats(st["id"], st["hall_id"])
            changed = True
    if "bookings" not in state:
        state["bookings"] = []
        changed = True
    if changed:
        state["updated_at"] = _now_iso()
        _atomic_write_json(state)
    return state


def ensure_initialized() -> dict[str, Any]:
    """Ensure cinema_state.json exists and is valid, returning a copy."""
    _, _, lock = _resolve_target()
    with lock:
        return copy.deepcopy(_load_or_seed_unlocked())


def read_state() -> dict[str, Any]:
    """Thread-safe snapshot copy of persisted cinema state."""
    _, _, lock = _resolve_target()
    with lock:
        return copy.deepcopy(_load_or_seed_unlocked())


@contextmanager
def transaction() -> Iterator[dict[str, Any]]:
    """Acquire storage lock, yield mutable state, and atomically persist on clean exit."""
    _, _, lock = _resolve_target()
    with lock:
        state = _load_or_seed_unlocked()
        yield state
        state["updated_at"] = _now_iso()
        _atomic_write_json(state)


def reset_demo_state() -> dict[str, Any]:
    """Reset persisted state back to fresh seeded demo data."""
    _, _, lock = _resolve_target()
    with lock:
        state = build_initial_state()
        _atomic_write_json(state)
        return copy.deepcopy(state)
