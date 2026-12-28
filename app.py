"""Thin Flask application for 0x7 Cinema (100% offline API + Range-capable static serving)."""

from __future__ import annotations

import hmac
import html
import os
from pathlib import Path

from flask import Flask, Response, jsonify, redirect, request, send_from_directory, session

from modules import (
    analytics,
    bookings,
    halls,
    movies,
    pricing,
    race_demo,
    seats,
    storage,
    tickets,
    verification,
)

ROOT_DIR = Path(__file__).resolve().parent

app = Flask(__name__, static_folder=None)
app.secret_key = (
    os.environ.get("CINEMA_SESSION_SECRET")
    or os.environ.get("CINEMA_HMAC_SECRET")
    # Offline classroom/demo fallback only; override via CINEMA_SESSION_SECRET in production.
    or "0x7-cinema-offline-demo-session-secret-change-in-prod"
)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
storage.ensure_initialized()


def _admin_credentials() -> tuple[str, str]:
    username = os.environ.get("CINEMA_ADMIN_USER", "1234")
    password = os.environ.get("CINEMA_ADMIN_PASS", "1234")
    return username, password


def _is_admin_authenticated() -> bool:
    return session.get("admin_authenticated") is True


def _render_admin_login_page(error_message: str = "") -> str:
    error_html = (
        f'<div class="ops-alert ops-login__alert" role="alert">{html.escape(error_message)}</div>'
        if error_message
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Ops Sign In · Lumière Cinema</title>
    <link rel="icon" type="image/png" href="/assets/lumiere-mark.png" />
    <link rel="stylesheet" href="/css/ops.css" />
  </head>
  <body>
    <div class="ops-topbar-wrap">
      <header class="ops-topbar">
        <a class="ops-brand" href="/" aria-label="Lumière Cinema Movies">
          <img class="ops-brand__logo" src="/assets/lumiere-mark.png" alt="" width="36" height="36" />
          <span class="ops-brand__text">
            <span class="ops-brand__name">Lumière Cinema</span>
            <span class="ops-brand__sub">Box Office Ops Console</span>
          </span>
        </a>
        <nav class="ops-nav" aria-label="Operations navigation">
          <a class="ops-nav__link" href="/">← Movies (/)</a>
          <a class="ops-nav__link" href="/auditorium">3D Hall</a>
          <a class="ops-nav__link" href="/verify">Gate Verifier</a>
        </nav>
      </header>
    </div>

    <main class="ops-login-wrap">
      <section class="ops-panel ops-login-card" aria-labelledby="admin-login-heading">
        <img class="ops-login-logo" src="/assets/lumiere-logo.png" alt="Lumière Cinema" />
        <p class="ops-kicker">
          <span class="ops-kicker__dot" aria-hidden="true"></span>
          <span>Restricted Ops Access</span>
        </p>
        <h1 class="ops-login-title" id="admin-login-heading">Box Office Ops Sign In</h1>
        <p class="ops-login-sub">
          Authenticate to inspect live EUR revenue accounting, 264-seat occupancy telemetry, and the gate check-in ledger.
        </p>
        {error_html}
        <form class="ops-login-form" method="post" action="/admin/login">
          <div class="ops-login-field">
            <label class="ops-login-label" for="admin-username">Username</label>
            <input
              id="admin-username"
              class="ops-login-input"
              type="text"
              name="username"
              autocomplete="username"
              required
              autofocus
            />
          </div>
          <div class="ops-login-field">
            <label class="ops-login-label" for="admin-password">Password</label>
            <input
              id="admin-password"
              class="ops-login-input"
              type="password"
              name="password"
              autocomplete="current-password"
              required
            />
          </div>
          <div class="ops-login-actions">
            <button class="ops-nav__btn ops-nav__btn--refresh ops-login-submit" type="submit">Sign In to Ops Console</button>
            <a class="ops-nav__link" href="/">← Movies (/)</a>
          </div>
        </form>
      </section>
    </main>
  </body>
</html>"""


def _json_body() -> dict:
    data = request.get_json(silent=True)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise bookings.BookingValidationError("Request JSON body must be an object")
    return data


# ---- Explicit Static Routes (conditional=True enables HTTP 206 Range streaming) ----


@app.get("/")
def serve_landing():
    return send_from_directory(ROOT_DIR, "landing.html", conditional=True)


@app.get("/auditorium")
def serve_auditorium():
    return send_from_directory(ROOT_DIR, "index.html", conditional=True)


@app.get("/cinema")
def redirect_cinema():
    qs = request.query_string.decode("utf-8", errors="ignore")
    target = f"/auditorium?{qs}" if qs else "/auditorium"
    return redirect(target, code=302)


@app.get("/css/<path:filename>")
def serve_css(filename: str):
    return send_from_directory(ROOT_DIR / "css", filename, conditional=True)


@app.get("/js/<path:filename>")
def serve_js(filename: str):
    return send_from_directory(ROOT_DIR / "js", filename, conditional=True)


@app.get("/assets/<path:filename>")
def serve_assets(filename: str):
    return send_from_directory(ROOT_DIR / "assets", filename, conditional=True)


# ---- API Routes ----


@app.get("/api/health")
def api_health():
    state = storage.read_state()
    return jsonify(
        {
            "status": "ok",
            "service": "0x7-cinema",
            "offline": True,
            "halls": len(halls.HALLS),
            "showtimes": len(movies.SHOWTIMES),
            "bookings_count": len(state.get("bookings", [])),
            "layout": halls.get_layout_metadata(),
        }
    )


@app.get("/api/halls")
def api_list_halls():
    return jsonify({"halls": halls.list_halls()})


@app.get("/api/halls/<hall_id>")
def api_get_hall(hall_id: str):
    hall = halls.get_hall(hall_id)
    if hall is None:
        return jsonify({"error": "not_found", "message": f"Unknown hall: {hall_id}"}), 404
    include_seats = request.args.get("include_seats", "true").lower() != "false"
    payload = dict(hall)
    if include_seats:
        payload["seats"] = halls.get_seat_grid(hall_id)
    return jsonify(payload)


@app.get("/api/movies")
def api_list_movies():
    state = storage.read_state()
    catalog = movies.list_movies()
    for movie in catalog:
        for st in movie["showtimes"]:
            summary = seats.get_showtime_availability_summary(st["id"], state=state)
            st["availability"] = summary
            st["available_seats"] = summary["available_seats_count"]
            st["total_seats"] = summary["total_seats"]
            st["starting_price"] = pricing.get_starting_price(st["format"])
        if movie["showtimes"]:
            movie["starting_price"] = min(st["starting_price"] for st in movie["showtimes"])
    return jsonify(
        {
            "currency": pricing.CURRENCY,
            "currency_symbol": pricing.CURRENCY_SYMBOL,
            "default_showtime_id": movies.get_default_showtime_id(),
            "movies": catalog,
        }
    )


@app.get("/api/showtimes")
def api_list_showtimes():
    hall_format = request.args.get("format")
    state = storage.read_state()
    items = movies.list_showtimes(hall_format=hall_format)
    for st in items:
        summary = seats.get_showtime_availability_summary(st["id"], state=state)
        st["availability"] = summary
        st["available_seats"] = summary["available_seats_count"]
        st["total_seats"] = summary["total_seats"]
        st["starting_price"] = pricing.get_starting_price(st["format"])
    return jsonify(
        {
            "default_showtime_id": movies.get_default_showtime_id(),
            "showtimes": items,
        }
    )


@app.get("/api/showtimes/<showtime_id>")
def api_get_showtime(showtime_id: str):
    st = movies.get_showtime(showtime_id)
    if st is None:
        return jsonify({"error": "not_found", "message": f"Unknown showtime: {showtime_id}"}), 404
    summary = seats.get_showtime_availability_summary(showtime_id)
    st["availability"] = summary
    st["available_seats"] = summary["available_seats_count"]
    st["total_seats"] = summary["total_seats"]
    st["starting_price"] = pricing.get_starting_price(st["format"])
    return jsonify(st)


@app.get("/api/showtimes/<showtime_id>/seats")
def api_get_showtime_seats(showtime_id: str):
    try:
        data = seats.get_showtime_seats(showtime_id)
    except ValueError as exc:
        return jsonify({"error": "not_found", "message": str(exc)}), 404
    return jsonify(data)


@app.get("/api/pricing")
def api_get_pricing():
    return jsonify(pricing.get_pricing_catalog())


@app.post("/api/quote")
@app.post("/api/pricing/quote")
@app.post("/api/price-preview")
def api_pricing_quote():
    body = _json_body()
    showtime_id = body.get("showtime_id") or movies.get_default_showtime_id()
    seat_ids = body.get("seat_ids")
    if not isinstance(seat_ids, list) or not seat_ids:
        raise bookings.BookingValidationError("seat_ids must be a non-empty list")
    if len(seat_ids) > bookings.MAX_SEATS_PER_BOOKING:
        raise bookings.BookingValidationError(
            f"Up to {bookings.MAX_SEATS_PER_BOOKING} seats may be quoted per booking"
        )
    snacks = body.get("snacks")
    try:
        quote = pricing.calculate_quote(showtime_id, seat_ids, snacks=snacks)
    except ValueError as exc:
        raise bookings.BookingValidationError(str(exc)) from exc
    return jsonify(quote)


@app.get("/api/bookings")
def api_list_bookings():
    showtime_id = request.args.get("showtime_id")
    status = request.args.get("status")
    items = bookings.list_bookings(showtime_id=showtime_id, status=status)
    return jsonify({"count": len(items), "bookings": items})


@app.post("/api/bookings")
def api_create_booking():
    body = _json_body()
    showtime_id = body.get("showtime_id")
    seat_ids = body.get("seat_ids")
    customer_name = body.get("customer_name", "Guest")
    customer_email = body.get("customer_email", "")
    snacks = body.get("snacks")
    booking = bookings.create_booking(
        showtime_id=showtime_id,
        seat_ids=seat_ids,
        customer_name=customer_name,
        customer_email=customer_email,
        snacks=snacks,
    )
    return jsonify({"booking": booking}), 201


@app.get("/api/bookings/<booking_ref>")
def api_get_booking(booking_ref: str):
    booking = bookings.get_booking(booking_ref)
    return jsonify({"booking": booking})


@app.delete("/api/bookings/<booking_ref>")
@app.post("/api/bookings/<booking_ref>/cancel")
def api_cancel_booking(booking_ref: str):
    booking = bookings.cancel_booking(booking_ref)
    return jsonify({"booking": booking})


@app.get("/api/tickets/<ticket_code>")
def api_get_ticket(ticket_code: str):
    booking = bookings.get_booking(ticket_code)
    signed_payload = booking.get("signed_payload") or tickets.build_qr_payload(
        booking["ticket_code"], booking["showtime_id"], booking["seats"]
    )
    verify_url = booking.get("verify_url") or tickets.build_verify_url(signed_payload)
    raw_ticket_status = booking.get("ticket_status")
    ticket_status = str(raw_ticket_status).strip().lower() if raw_ticket_status else "unused"
    return jsonify(
        {
            "ticket_code": booking["ticket_code"],
            "booking_id": booking["booking_id"],
            "status": booking["status"],
            "ticket_status": ticket_status,
            "checked_in_at": booking.get("checked_in_at"),
            "showtime_id": booking["showtime_id"],
            "movie_title": booking["movie_title"],
            "hall_name": booking["hall_name"],
            "format": booking["format"],
            "date_label": booking["date_label"],
            "start_time": booking["start_time"],
            "seats": booking["seats"],
            "pricing": booking["pricing"],
            "qr_payload": booking["qr_payload"],
            "signed_payload": signed_payload,
            "verify_url": verify_url,
            "qr_svg": booking["qr_svg"],
        }
    )


@app.get("/api/tickets/<ticket_code>/qr.svg")
def api_get_ticket_qr_svg(ticket_code: str):
    booking = bookings.get_booking(ticket_code)
    return Response(booking["qr_svg"], mimetype="image/svg+xml")


# ---- Offline Gate Check-In Verifier (GET /verify + POST /api/verify-ticket) ----


def _render_verify_page(prefilled_payload: str) -> str:
    escaped_payload = html.escape(prefilled_payload or "", quote=True)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Gate Check-In Verifier · Lumière Cinema</title>
  <link rel="icon" type="image/png" href="/assets/lumiere-mark.png">
  <style>
    *, *::before, *::after {{ box-sizing: border-box; }}
    :root {{
      --bg: #050404;
      --card: #120f0c;
      --border: rgba(226, 184, 92, 0.35);
      --gold: #e2b85c;
      --amber: #f6a84c;
      --text: #f3ede6;
      --dim: rgba(243, 237, 230, 0.62);
      --faint: rgba(243, 237, 230, 0.4);
    }}
    body {{
      margin: 0;
      min-height: 100vh;
      padding: 2rem 1rem 3rem;
      background: radial-gradient(circle at 50% 0%, #1c150d 0%, var(--bg) 62%);
      color: var(--text);
      font-family: system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
      -webkit-font-smoothing: antialiased;
    }}
    .wrap {{
      width: min(49rem, 100%);
      margin: 0 auto;
    }}
    .topbar {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: nowrap;
      gap: 1rem;
      margin-bottom: 1.25rem;
    }}
    .brand {{
      display: inline-flex;
      align-items: center;
      gap: 0.6rem;
      text-decoration: none;
      font-size: 0.78rem;
      font-weight: 700;
      letter-spacing: 0.16em;
      text-transform: uppercase;
      color: var(--gold);
      white-space: nowrap;
    }}
    .brand__logo {{
      width: 34px;
      height: 34px;
      object-fit: contain;
      display: block;
      flex-shrink: 0;
    }}
    .back {{
      color: var(--text);
      text-decoration: none;
      font-size: 0.85rem;
      padding: 0.42rem 0.85rem;
      border-radius: 999px;
      background: rgba(255, 240, 225, 0.08);
      border: 1px solid rgba(255, 240, 225, 0.12);
      white-space: nowrap;
    }}
    .back:hover {{
      border-color: var(--gold);
      color: var(--gold);
    }}
    .panel {{
      padding: 1.5rem;
      border-radius: 18px;
      background: linear-gradient(165deg, #1a140c, #0b0907 68%);
      border: 1px solid var(--border);
      box-shadow: 0 1.5rem 3.5rem rgba(0, 0, 0, 0.6);
    }}
    h1 {{
      margin: 0 0 0.35rem;
      font-size: 1.45rem;
      font-weight: 650;
    }}
    .sub {{
      margin: 0 0 1.25rem;
      color: var(--dim);
      font-size: 0.92rem;
      line-height: 1.45;
    }}
    label {{
      display: block;
      margin-bottom: 0.45rem;
      font-size: 0.78rem;
      font-weight: 600;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      color: var(--gold);
    }}
    textarea {{
      width: 100%;
      min-height: 5.25rem;
      padding: 0.75rem 0.85rem;
      border-radius: 12px;
      border: 1px solid rgba(255, 240, 225, 0.16);
      background: rgba(0, 0, 0, 0.45);
      color: var(--text);
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 0.92rem;
      line-height: 1.45;
      resize: vertical;
      outline: none;
    }}
    textarea:focus {{
      border-color: var(--amber);
    }}
    .hint {{
      margin: 0.45rem 0 1rem;
      font-size: 0.8rem;
      color: var(--faint);
    }}
    .actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.6rem;
    }}
    .btn {{
      padding: 0.72rem 1.35rem;
      border: 0;
      border-radius: 999px;
      font: inherit;
      font-weight: 650;
      cursor: pointer;
    }}
    .btn--primary {{
      background: var(--gold);
      color: #1a1209;
    }}
    .btn--primary:hover:not(:disabled) {{
      background: #f0cc7a;
    }}
    .btn--primary:disabled {{
      opacity: 0.6;
      cursor: default;
    }}
    .btn--ghost {{
      background: rgba(255, 240, 225, 0.08);
      color: var(--text);
    }}
    .btn--ghost:hover {{
      background: rgba(255, 240, 225, 0.15);
    }}
    .result {{
      margin-top: 1.35rem;
      padding: 1.25rem;
      border-radius: 14px;
      border: 1px solid rgba(255, 240, 225, 0.14);
      background: rgba(0, 0, 0, 0.35);
    }}
    .result[hidden] {{ display: none !important; }}
    .result__badge {{
      display: inline-block;
      padding: 0.3rem 0.75rem;
      border-radius: 999px;
      font-size: 0.82rem;
      font-weight: 700;
      letter-spacing: 0.08em;
    }}
    .result__headline {{
      margin: 0.65rem 0 0.25rem;
      font-size: 1.3rem;
      font-weight: 700;
    }}
    .result__msg {{
      margin: 0 0 1rem;
      color: var(--dim);
      font-size: 0.92rem;
    }}
    .result[data-code="VALID"] {{
      border-color: rgba(74, 201, 126, 0.65);
      background: rgba(32, 110, 66, 0.2);
    }}
    .result[data-code="VALID"] .result__badge {{
      background: rgba(74, 201, 126, 0.22);
      color: #8bf0b5;
    }}
    .result[data-code="ALREADY_USED"] {{
      border-color: rgba(246, 168, 76, 0.7);
      background: rgba(145, 90, 20, 0.22);
    }}
    .result[data-code="ALREADY_USED"] .result__badge {{
      background: rgba(246, 168, 76, 0.24);
      color: #ffd089;
    }}
    .result[data-code="FORGED"] {{
      border-color: rgba(235, 87, 87, 0.75);
      background: rgba(135, 28, 28, 0.26);
    }}
    .result[data-code="FORGED"] .result__badge {{
      background: rgba(235, 87, 87, 0.26);
      color: #ffb0b0;
    }}
    .result[data-code="CANCELLED"] {{
      border-color: rgba(196, 140, 245, 0.65);
      background: rgba(88, 48, 125, 0.22);
    }}
    .result[data-code="CANCELLED"] .result__badge {{
      background: rgba(196, 140, 245, 0.24);
      color: #e0c3fc;
    }}
    .result[data-code="UNKNOWN"] {{
      border-color: rgba(160, 174, 192, 0.55);
      background: rgba(65, 75, 90, 0.24);
    }}
    .result[data-code="UNKNOWN"] .result__badge {{
      background: rgba(160, 174, 192, 0.24);
      color: #d5dde7;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.9rem;
    }}
    th, td {{
      padding: 0.5rem 0.4rem;
      text-align: left;
      border-top: 1px solid rgba(255, 240, 225, 0.1);
    }}
    th {{
      width: 38%;
      color: var(--faint);
      font-weight: 500;
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.06em;
    }}
    td {{
      font-weight: 500;
      word-break: break-word;
    }}
  </style>
</head>
<body>
  <main class="wrap">
    <div class="topbar">
      <a class="brand" href="/">
        <img class="brand__logo" src="/assets/lumiere-mark.png" alt="" width="34" height="34">
        <span>Lumière Cinema · Offline Gate Scanner</span>
      </a>
      <div style="display:flex;flex-wrap:nowrap;gap:0.45rem">
        <a class="back" href="/">← Movies</a>
        <a class="back" href="/admin">Ops Dashboard</a>
        <a class="back" href="/demo/race">Race Test</a>
      </div>
    </div>
    <section class="panel" aria-labelledby="verify-heading">
      <h1 id="verify-heading">HMAC Ticket Verification &amp; Check-In</h1>
      <p class="sub">
        Opening this page never mutates ticket state. Inspect or edit the signed QR payload below, then click
        <strong>Verify &amp; Check-In</strong> to validate the HMAC-SHA256 signature and atomically consume the ticket.
      </p>
      <form id="verify-form">
        <label for="payload-input">Signed QR Payload</label>
        <textarea id="payload-input" name="payload" rows="3" spellcheck="false" autocomplete="off"
          placeholder="v1|0X7-AB12|charge-4dx-2030|F11,F12|9f3a...">{escaped_payload}</textarea>
        <p class="hint">Format: v1|&lt;ticket_code&gt;|&lt;showtime_id&gt;|&lt;sorted_seats&gt;|&lt;hmac_sha256_16&gt;</p>
        <div class="actions">
          <button id="verify-btn" class="btn btn--primary" type="submit">Verify &amp; Check-In</button>
          <button id="clear-btn" class="btn btn--ghost" type="button">Clear</button>
        </div>
      </form>

      <div id="result-card" class="result" hidden aria-live="polite">
        <span id="result-badge" class="result__badge"></span>
        <h2 id="result-headline" class="result__headline"></h2>
        <p id="result-msg" class="result__msg"></p>
        <table>
          <tbody>
            <tr><th>Ticket Code</th><td id="detail-code">—</td></tr>
            <tr><th>Showtime</th><td id="detail-showtime">—</td></tr>
            <tr><th>Seats</th><td id="detail-seats">—</td></tr>
            <tr><th>Ticket Status</th><td id="detail-status">—</td></tr>
            <tr><th>Checked-In Timestamp</th><td id="detail-timestamp">—</td></tr>
          </tbody>
        </table>
      </div>
    </section>
  </main>
  <script>
    (() => {{
      const form = document.getElementById('verify-form');
      const input = document.getElementById('payload-input');
      const verifyBtn = document.getElementById('verify-btn');
      const clearBtn = document.getElementById('clear-btn');
      const card = document.getElementById('result-card');
      const badge = document.getElementById('result-badge');
      const headline = document.getElementById('result-headline');
      const msg = document.getElementById('result-msg');
      const detailCode = document.getElementById('detail-code');
      const detailShowtime = document.getElementById('detail-showtime');
      const detailSeats = document.getElementById('detail-seats');
      const detailStatus = document.getElementById('detail-status');
      const detailTimestamp = document.getElementById('detail-timestamp');

      const HEADLINES = {{
        VALID: 'Admit Viewer — Authentic Unused Ticket',
        ALREADY_USED: 'Stop — Ticket Already Checked In',
        FORGED: 'Reject — Forged or Tampered Payload',
        CANCELLED: 'Reject — Cancelled Booking',
        UNKNOWN: 'Reject — Unknown Ticket Code',
      }};

      clearBtn.addEventListener('click', () => {{
        input.value = '';
        card.hidden = true;
        input.focus();
      }});

      form.addEventListener('submit', async (event) => {{
        event.preventDefault();
        verifyBtn.disabled = true;
        verifyBtn.textContent = 'Verifying…';
        try {{
          const response = await fetch('/api/verify-ticket', {{
            method: 'POST',
            headers: {{ 'Content-Type': 'application/json' }},
            body: JSON.stringify({{ payload: input.value.trim() }}),
            cache: 'no-store',
          }});
          const data = await response.json();
          const code = data.code || 'FORGED';
          const booking = data.booking || null;
          card.dataset.code = code;
          badge.textContent = `${{response.status}} ${{code}}`;
          headline.textContent = HEADLINES[code] || code;
          msg.textContent = data.message || '';
          detailCode.textContent = data.ticket_code || '—';
          detailShowtime.textContent = booking
            ? `${{booking.movie_title || ''}} (${{booking.showtime_id}} · ${{booking.date_label || ''}} ${{booking.start_time || ''}})`
            : (data.showtime_id || '—');
          detailSeats.textContent = Array.isArray(data.seats) && data.seats.length
            ? data.seats.join(', ')
            : '—';
          detailStatus.textContent = booking
            ? `${{booking.status}} / ${{booking.ticket_status}}`
            : (data.ticket_status || '—');
          detailTimestamp.textContent = data.checked_in_at || '—';
          card.hidden = false;
        }} catch (err) {{
          card.dataset.code = 'FORGED';
          badge.textContent = 'ERROR';
          headline.textContent = 'Verification Request Failed';
          msg.textContent = err.message || 'Unable to reach offline verifier endpoint.';
          card.hidden = false;
        }} finally {{
          verifyBtn.disabled = false;
          verifyBtn.textContent = 'Verify & Check-In';
        }}
      }});
    }})();
  </script>
</body>
</html>"""


@app.get("/verify")
def serve_verify_page():
    # Strictly non-mutating: pre-fill input box only if ?payload=... is provided.
    prefilled = request.args.get("payload", "")
    return Response(_render_verify_page(prefilled), mimetype="text/html; charset=utf-8")


@app.post("/api/verify-ticket")
def api_verify_ticket():
    raw_body = request.get_json(silent=True)
    if not isinstance(raw_body, dict):
        result = verification.build_verification_response(
            400, "FORGED", False, "Request body must be a JSON object containing 'payload'."
        )
        return jsonify(result), 400

    payload = raw_body.get("payload")
    if not isinstance(payload, str):
        result = verification.build_verification_response(
            400, "FORGED", False, "Field 'payload' must be a signed QR payload string."
        )
        return jsonify(result), 400

    secret = verification.get_hmac_secret()
    try:
        parsed = verification.parse_and_verify_signature(payload, secret)
    except verification.TicketForgeryError as exc:
        result = verification.build_verification_response(400, "FORGED", False, str(exc))
        return jsonify(result), 400

    with storage.transaction() as state:
        http_status, result = verification.verify_and_consume_ticket(
            state=state,
            parsed=parsed,
            now_iso=verification.now_utc_iso(),
        )
    return jsonify(result), http_status


# ---- Read-Only Box Office Ops Dashboard (Protected by Flask Signed Session Cookie) ----


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "GET":
        if _is_admin_authenticated():
            return redirect("/admin", code=302)
        return Response(_render_admin_login_page(), mimetype="text/html; charset=utf-8")

    is_json = request.is_json
    if is_json:
        body = _json_body()
        submitted_user = str(body.get("username", ""))
        submitted_pass = str(body.get("password", ""))
    else:
        submitted_user = request.form.get("username", "")
        submitted_pass = request.form.get("password", "")

    expected_user, expected_pass = _admin_credentials()
    user_ok = hmac.compare_digest(submitted_user.encode("utf-8"), expected_user.encode("utf-8"))
    pass_ok = hmac.compare_digest(submitted_pass.encode("utf-8"), expected_pass.encode("utf-8"))

    if user_ok and pass_ok:
        session["admin_authenticated"] = True
        if is_json:
            return jsonify({"authenticated": True, "redirect": "/admin"}), 200
        return redirect("/admin", code=302)

    session.pop("admin_authenticated", None)
    error_msg = "Invalid username or password."
    if is_json:
        return jsonify({"error": error_msg, "authenticated": False}), 401
    return Response(_render_admin_login_page(error_msg), status=401, mimetype="text/html; charset=utf-8")


@app.post("/admin/logout")
def admin_logout():
    session.pop("admin_authenticated", None)
    if request.is_json:
        return jsonify({"authenticated": False, "redirect": "/admin/login"}), 200
    return redirect("/admin/login", code=302)


@app.get("/admin")
def serve_admin_dashboard():
    if not _is_admin_authenticated():
        return redirect("/admin/login", code=302)
    return send_from_directory(ROOT_DIR, "admin.html", conditional=True)


@app.get("/api/admin/metrics")
def api_admin_metrics():
    if not _is_admin_authenticated():
        return jsonify({"error": "Admin authentication required"}), 401
    state = storage.read_state()
    return jsonify(analytics.compute_admin_metrics(state)), 200


# ---- Sandboxed 8-Client Concurrency Race Demo (GET /demo/race + POST /api/race-test) ----


@app.get("/demo/race")
def serve_race_demo():
    return send_from_directory(ROOT_DIR, "race.html", conditional=True)


@app.post("/api/race-test")
def api_race_test():
    # Hardcoded F11 / charge-4dx-2030 target inside a disposable temp directory; ignores request body.
    report = race_demo.run_eight_client_race()
    return jsonify(report), 200


# ---- Error Handlers ----


@app.errorhandler(bookings.BookingError)
def handle_booking_error(err: bookings.BookingError):
    return jsonify(err.to_dict()), err.status_code


@app.errorhandler(404)
def handle_not_found(err):
    if request.path.startswith("/api/"):
        return jsonify({"error": "not_found", "message": "API endpoint not found"}), 404
    return ("Not Found", 404)


@app.errorhandler(405)
def handle_method_not_allowed(err):
    if request.path.startswith("/api/"):
        return jsonify({"error": "method_not_allowed", "message": "Method not allowed"}), 405
    return ("Method Not Allowed", 405)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
