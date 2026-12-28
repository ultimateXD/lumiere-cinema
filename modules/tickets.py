"""Ticket code generator (0X7-XXXX) and pure-Python stdlib inline SVG QR encoder."""

from __future__ import annotations

import html
import secrets
import urllib.parse
from typing import Iterable

from modules import verification

_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

# QR Code Level L (1-block) parameters for Versions 1..5:
# (version, total_data_codewords, ec_codewords_per_block, max_byte_payload)
_QR_V_PARAMS = (
    (1, 19, 7, 17),
    (2, 34, 10, 32),
    (3, 55, 15, 53),
    (4, 80, 20, 78),
    (5, 108, 26, 106),
)

# Precompute GF(256) exp/log tables with primitive polynomial 0x11d
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator_poly(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        root = _GF_EXP[i]
        nxt = [0] * (len(poly) + 1)
        for j, coeff in enumerate(poly):
            nxt[j] ^= coeff
            nxt[j + 1] ^= _gf_mul(coeff, root)
        poly = nxt
    return poly


def _rs_remainder(data: list[int], ec_count: int) -> list[int]:
    gen = _rs_generator_poly(ec_count)
    buf = list(data) + [0] * ec_count
    for i in range(len(data)):
        factor = buf[i]
        if factor != 0:
            for j in range(1, len(gen)):
                buf[i + j] ^= _gf_mul(gen[j], factor)
    return buf[len(data) :]


def _encode_data_bits(payload_bytes: bytes, version: int, data_cw_count: int) -> list[int]:
    bits: list[int] = []

    def push(val: int, width: int) -> None:
        for shift in range(width - 1, -1, -1):
            bits.append((val >> shift) & 1)

    # Mode: Byte (0100), Character count (8 bits for versions 1..9)
    push(0b0100, 4)
    push(len(payload_bytes), 8)
    for b in payload_bytes:
        push(b, 8)

    total_bits = data_cw_count * 8
    # Terminator (up to 4 zeros)
    terminator = min(4, total_bits - len(bits))
    bits.extend([0] * terminator)

    # Pad to byte boundary
    while len(bits) % 8 != 0:
        bits.append(0)

    # Pad bytes alternating 0xEC, 0x11
    pad_bytes = (0xEC, 0x11)
    pad_idx = 0
    while len(bits) < total_bits:
        push(pad_bytes[pad_idx & 1], 8)
        pad_idx += 1

    return bits


def _bits_to_bytes(bits: list[int]) -> list[int]:
    out: list[int] = []
    for i in range(0, len(bits), 8):
        val = 0
        for b in bits[i : i + 8]:
            val = (val << 1) | b
        out.append(val)
    return out


def _place_finder(matrix: list[list[int]], is_fn: list[list[bool]], top: int, left: int, size: int) -> None:
    for dr in range(-1, 8):
        for dc in range(-1, 8):
            r, c = top + dr, left + dc
            if 0 <= r < size and 0 <= c < size:
                if 0 <= dr <= 6 and 0 <= dc <= 6:
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_center = 2 <= dr <= 4 and 2 <= dc <= 4
                    matrix[r][c] = 1 if (on_border or in_center) else 0
                else:
                    matrix[r][c] = 0
                is_fn[r][c] = True


def _place_alignment(matrix: list[list[int]], is_fn: list[list[bool]], center: int) -> None:
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            r, c = center + dr, center + dc
            dark = max(abs(dr), abs(dc)) != 1
            matrix[r][c] = 1 if dark else 0
            is_fn[r][c] = True


def _format_bits(mask_id: int) -> int:
    # Error correction level L = 0b01
    data = (0b01 << 3) | mask_id
    rem = data << 10
    gen = 0x537
    for bit in range(14, 9, -1):
        if rem & (1 << bit):
            rem ^= gen << (bit - 10)
    return ((data << 10) | rem) ^ 0x5412


def _apply_format(matrix: list[list[int]], size: int, mask_id: int) -> None:
    fmt = _format_bits(mask_id)
    for i in range(15):
        bit = (fmt >> i) & 1
        # Copy 1: around top-left finder
        if i < 6:
            matrix[8][i] = bit
        elif i < 8:
            matrix[8][i + 1] = bit
        elif i == 8:
            matrix[7][8] = bit
        else:
            matrix[14 - i][8] = bit

        # Copy 2: bottom-left and top-right
        if i < 7:
            matrix[size - 1 - i][8] = bit
        else:
            matrix[8][size - 15 + i] = bit


def _mask_condition(mask_id: int, r: int, c: int) -> bool:
    if mask_id == 0:
        return (r + c) % 2 == 0
    if mask_id == 1:
        return r % 2 == 0
    if mask_id == 2:
        return c % 3 == 0
    if mask_id == 3:
        return (r + c) % 3 == 0
    if mask_id == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask_id == 5:
        return ((r * c) % 2) + ((r * c) % 3) == 0
    if mask_id == 6:
        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def _penalty_score(matrix: list[list[int]]) -> int:
    size = len(matrix)
    score = 0

    # Rule 1: 5+ consecutive same-color modules in row or column
    for r in range(size):
        run = 1
        for c in range(1, size):
            if matrix[r][c] == matrix[r][c - 1]:
                run += 1
                if run == 5:
                    score += 3
                elif run > 5:
                    score += 1
            else:
                run = 1
    for c in range(size):
        run = 1
        for r in range(1, size):
            if matrix[r][c] == matrix[r - 1][c]:
                run += 1
                if run == 5:
                    score += 3
                elif run > 5:
                    score += 1
            else:
                run = 1

    # Rule 2: 2x2 blocks of same color
    for r in range(size - 1):
        for c in range(size - 1):
            v = matrix[r][c]
            if v == matrix[r][c + 1] == matrix[r + 1][c] == matrix[r + 1][c + 1]:
                score += 3

    # Rule 3: finder-like 1:1:3:1:1 patterns
    p1 = (1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0)
    p2 = (0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1)
    for r in range(size):
        row = matrix[r]
        for c in range(size - 10):
            seg = tuple(row[c : c + 11])
            if seg == p1 or seg == p2:
                score += 40
    for c in range(size):
        for r in range(size - 10):
            seg = tuple(matrix[r + k][c] for k in range(11))
            if seg == p1 or seg == p2:
                score += 40

    # Rule 4: dark module ratio deviation from 50%
    dark = sum(sum(row) for row in matrix)
    pct = (dark * 100) // (size * size)
    prev_mult = (pct // 5) * 5
    next_mult = prev_mult + 5
    score += min(abs(prev_mult - 50) // 5, abs(next_mult - 50) // 5) * 10
    return score


def _encode_qr_matrix(payload: str) -> list[list[int]]:
    raw = payload.encode("utf-8")
    selected = None
    for version, data_cw, ec_cw, max_bytes in _QR_V_PARAMS:
        if len(raw) <= max_bytes:
            selected = (version, data_cw, ec_cw)
            break
    if selected is None:
        raw = raw[: _QR_V_PARAMS[-1][3]]
        version, data_cw, ec_cw, _ = _QR_V_PARAMS[-1]
    else:
        version, data_cw, ec_cw = selected

    data_bits = _encode_data_bits(raw, version, data_cw)
    data_bytes = _bits_to_bytes(data_bits)
    ec_bytes = _rs_remainder(data_bytes, ec_cw)
    all_bytes = data_bytes + ec_bytes

    stream_bits: list[int] = []
    for byte in all_bytes:
        for shift in range(7, -1, -1):
            stream_bits.append((byte >> shift) & 1)

    size = 17 + 4 * version
    base = [[0] * size for _ in range(size)]
    is_fn = [[False] * size for _ in range(size)]

    # Finder patterns & separators
    _place_finder(base, is_fn, 0, 0, size)
    _place_finder(base, is_fn, 0, size - 7, size)
    _place_finder(base, is_fn, size - 7, 0, size)

    # Alignment pattern (versions 2..5 have one non-overlapping alignment pattern at (size-7, size-7))
    if version >= 2:
        _place_alignment(base, is_fn, size - 7)

    # Timing patterns
    for i in range(8, size - 8):
        bit = 1 if i % 2 == 0 else 0
        if not is_fn[6][i]:
            base[6][i] = bit
            is_fn[6][i] = True
        if not is_fn[i][6]:
            base[i][6] = bit
            is_fn[i][6] = True

    # Dark module
    base[size - 8][8] = 1
    is_fn[size - 8][8] = True

    # Reserve format info modules
    for i in range(9):
        if i != 6:
            is_fn[8][i] = True
            is_fn[i][8] = True
    for i in range(size - 8, size):
        is_fn[8][i] = True
    for i in range(size - 7, size):
        is_fn[i][8] = True

    # Zigzag bit placement (bottom-to-top, right-to-left, skipping col 6)
    bit_idx = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        row_range = range(size - 1, -1, -1) if upward else range(size)
        for r in row_range:
            for dc in (0, -1):
                c = col + dc
                if not is_fn[r][c]:
                    base[r][c] = stream_bits[bit_idx] if bit_idx < len(stream_bits) else 0
                    bit_idx += 1
        col -= 2
        upward = not upward

    # Evaluate all 8 masks and choose the lowest penalty
    best_matrix = None
    best_score = None
    for mask_id in range(8):
        candidate = [list(row) for row in base]
        for r in range(size):
            for c in range(size):
                if not is_fn[r][c] and _mask_condition(mask_id, r, c):
                    candidate[r][c] ^= 1
        _apply_format(candidate, size, mask_id)
        score = _penalty_score(candidate)
        if best_score is None or score < best_score:
            best_score = score
            best_matrix = candidate

    assert best_matrix is not None
    return best_matrix


def generate_ticket_code(existing_codes: Iterable[str] | None = None) -> str:
    """Generate a unique 0X7-XXXX alphanumeric ticket code."""
    taken = set(existing_codes or ())
    for _ in range(1000):
        suffix = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(4))
        code = f"0X7-{suffix}"
        if code not in taken:
            return code
    raise RuntimeError("Unable to generate a unique ticket code")


MAX_QR_PAYLOAD_BYTES = _QR_V_PARAMS[-1][3]


def build_verify_url(signed_payload: str) -> str:
    """Build relative offline gate verifier URL with URL-encoded signed payload."""
    encoded = urllib.parse.quote(signed_payload, safe="")
    return f"/verify?payload={encoded}"


def build_qr_payload(
    ticket_code: str,
    showtime_id: str,
    seat_ids: Iterable[str],
    secret: bytes | None = None,
) -> str:
    """Build canonical HMAC-signed offline ticket payload encoded inside the QR SVG."""
    key = verification.get_hmac_secret() if secret is None else secret
    signed_payload = verification.build_signed_payload(
        ticket_code=ticket_code,
        showtime_id=showtime_id,
        seats=list(seat_ids),
        secret=key,
    )
    payload_len = len(signed_payload.encode("utf-8"))
    if payload_len > MAX_QR_PAYLOAD_BYTES:
        raise ValueError(
            f"Signed QR payload ({payload_len} bytes) exceeds encoder capacity ({MAX_QR_PAYLOAD_BYTES} bytes)"
        )
    return signed_payload


def issue_signed_ticket(
    ticket_code: str,
    showtime_id: str,
    seat_ids: Iterable[str],
    secret: bytes | None = None,
) -> dict[str, str]:
    """Generate HMAC-signed payload, gate verify_url, and inline SVG QR code."""
    signed_payload = build_qr_payload(ticket_code, showtime_id, seat_ids, secret=secret)
    return {
        "qr_payload": signed_payload,
        "signed_payload": signed_payload,
        "verify_url": build_verify_url(signed_payload),
        "qr_svg": generate_qr_svg(signed_payload),
    }


def generate_qr_svg(payload: str, quiet_zone: int = 4) -> str:
    """Render a compact, standards-compliant inline SVG QR code with zero dependencies."""
    matrix = _encode_qr_matrix(payload)
    n = len(matrix)
    vb = n + quiet_zone * 2
    path_parts: list[str] = []
    for r, row in enumerate(matrix):
        y = r + quiet_zone
        c = 0
        while c < n:
            if row[c]:
                start = c
                while c < n and row[c]:
                    c += 1
                width = c - start
                x = start + quiet_zone
                path_parts.append(f"M{x} {y}h{width}v1h-{width}z")
            else:
                c += 1
    d = "".join(path_parts)
    escaped_label = html.escape(payload, quote=True)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vb} {vb}" '
        f'width="160" height="160" shape-rendering="crispEdges" role="img" '
        f'aria-label="QR ticket {escaped_label}">'
        f'<rect width="{vb}" height="{vb}" fill="#ffffff"/>'
        f'<path d="{d}" fill="#0b0d12"/>'
        f"</svg>"
    )
