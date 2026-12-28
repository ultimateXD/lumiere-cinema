# Lumière Cinema

**Immersive WebGPU 3D auditorium seat selection, synchronized 4DX screening preview, cryptographic QR ticketing, and real-time box-office telemetry — 100% offline with zero build step.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.x-000000?style=flat-square&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![Three.js](https://img.shields.io/badge/Three.js-r186%20WebGPU%20%2F%20TSL-049EF4?style=flat-square&logo=threedotjs&logoColor=white)](https://threejs.org/)
[![GSAP](https://img.shields.io/badge/GSAP-3.15-88CE02?style=flat-square&logo=greensock&logoColor=white)](https://gsap.com/)
[![Offline-First](https://img.shields.io/badge/Architecture-100%25%20Offline%20%7C%20Zero--CDN-D4AF37?style=flat-square)](#overview)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)

---

## Overview

**Lumière Cinema** is a full-stack cinema ticketing and operations platform built around an interactive, true-to-scale 3D auditorium. Rather than picking seats on a flat grid alone, moviegoers can explore showtimes, step inside a 264-seat WebGPU/TSL theater, fly directly to any seat to inspect exact screen sightlines and acoustics, customize refreshments with live server-authoritative pricing, and receive an HMAC-SHA256 signed QR e-ticket verifiable at an offline gate scanner.

Everything runs self-contained from a single Python Flask server with vendored frontend libraries (`Three.js` r186 WebGPU/TSL with automatic WebGL 2 fallback and `GSAP` 3.15), HTTP Range (`206 Partial Content`) video streaming, and thread-safe atomic JSON persistence — requiring **no external CDNs, no database server, and no frontend bundler**.

---

## Key Features

### Moviegoer Experience
- **Showtime Discovery & Offline Trailer Carousel (`/`)**: Browse 5 screenings across 3 premium auditorium formats (`4DX Laser`, `Dolby Atmos`, `Standard 3D`) with live seat counts, format filters, starting EUR pricing, and smooth hero trailer previews.
- **True-Scale WebGPU 3D Auditorium (`/auditorium`)**: A 12 m curved 2.39:1 widescreen and 264 stadium-raked seats across 12 rows (`A–L`, `[4, 14, 4]` block layout). Every video frame is sampled into an 8×3 array of area-light patches that dynamically illuminate the walls, floor, seats, and audience silhouettes.
- **Hover-to-Preview & Fly-to-Seat Camera**: Point at any seat on the interactive SVG seat map for a live picture-in-picture preview from that chair, inspect its pricing tier and ergonomic viewing comfort score, or click to fly smoothly into the seat via cubic camera choreography.
- **4D Environmental Track & Spatial Audio**: Synchronized GPU particle and lighting cues (fog, smoke, drizzle, embers, spark bursts, strobes, and seat rumble/sway) paired with 3D spatialized Web Audio speakers, keyboard navigation, and mobile gyroscope head-tracking.
- **3-Step Booking & Concessions Checkout**: Select 1–6 seats per booking, add chilled drinks and cinema snack combos with real-time server-computed EUR quotes (seat tier base price + format surcharge + extras), and confirm atomically with instant `409 Conflict` double-booking protection.
- **Cryptographic QR E-Tickets & Self-Service Drawer**: Issues standards-compliant inline SVG QR passes generated in pure Python with zero third-party QR libraries. View active passes or cancel bookings anytime from the **My Bookings** drawer to immediately release seats back to the 3D hall.

### Box Office Operations, Security & Concurrency
- **Authenticated Box Office Ops Console (`/admin`)**: Session-protected, read-only telemetry console displaying confirmed EUR revenue splits (tickets vs. concessions), overall and per-showtime occupancy bars, an inline SVG revenue bar chart, an interactive 264-seat occupancy heatmap filterable by showtime, concessions sales breakdowns, and a live booking & gate check-in ledger.
- **Offline Gate Check-In Verifier (`/verify`)**: Non-mutating inspection portal backed by `POST /api/verify-ticket` that validates canonical HMAC-SHA256 signatures (`v1|<ticket_code>|<showtime_id>|<sorted_seats>|<hmac16>`) using constant-time comparison and atomically consumes tickets on admission — classifying every scan as `VALID` (`200`), `FORGED` (`400`), `UNKNOWN` (`404`), `ALREADY_USED` (`409`), or `CANCELLED` (`410`).
- **8-Client Concurrency Race Sandbox (`/demo/race`)**: Interactive proof that releases 8 barrier-synchronized threads (`threading.Barrier(8)`) targeting the same seat (`F11`) inside an isolated `tempfile.TemporaryDirectory()`, proving atomic `RLock` + `os.replace()` serialization yields exactly 1 winner (`201 Created`), 7 rejections (`409 Conflict`), and zero double bookings without modifying live state.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **3D Graphics & Animation** | Three.js r186 (`WebGPU` + `TSL` shader nodes, automatic `WebGL 2` fallback), GSAP 3.15 (vendored locally) |
| **Frontend UI & Audio** | Vanilla HTML5, CSS3, ES Modules (zero build step), inline SVG seat map & charts, Web Audio API (`PannerNode`), DeviceOrientation gyro |
| **Backend API** | Python 3.10+, Flask 3 (thin routing layer + HTTP Range-capable static asset serving) |
| **Security & QR Encoding** | Python stdlib `hmac` / `hashlib` (HMAC-SHA256), Flask `HttpOnly` / `SameSite=Lax` signed session cookies, pure-Python Reed–Solomon inline SVG QR generator |
| **Persistence & Concurrency** | Local JSON store (`data/cinema_state.json`, auto-seeded on first run), `threading.RLock`, `contextvars` sandbox isolation, atomic `tempfile` + `os.replace()` writes |

---

## Project Structure

```text
lumiere-cinema/
├── app.py                  # Flask entry point, static Range routes, REST API & auth routes
├── requirements.txt        # Python backend dependencies
├── landing.html            # Movie catalog, hero trailer carousel & My Bookings drawer (/)
├── index.html              # WebGPU 3D auditorium, seat map, concessions & e-ticket UI (/auditorium)
├── admin.html              # Box Office Ops telemetry dashboard (/admin)
├── race.html               # Sandboxed 8-client concurrency race test UI (/demo/race)
├── modules/                # Decoupled offline backend domain modules
│   ├── halls.py            # 264-seat geometry parity, tiers & ergonomic viewing scores
│   ├── movies.py           # 5-film catalog & showtime schedule across 3 hall formats
│   ├── seats.py            # Live seat availability & occupancy summaries
│   ├── pricing.py          # EUR tier pricing, format surcharges, concessions & quotes
│   ├── bookings.py         # Atomic 1–6 seat booking creation, listing & cancellation
│   ├── tickets.py          # Unique ticket codes & pure-Python inline SVG QR encoder
│   ├── verification.py     # HMAC-SHA256 signing & atomic single-use gate check-in
│   ├── analytics.py        # Read-only revenue, occupancy, 264-seat heatmap & ledger engine
│   ├── race_demo.py        # Barrier-synchronized 8-thread concurrency sandbox
│   └── storage.py          # Thread-safe RLock JSON persistence & deterministic demo seeding
├── js/                     # Buildless ES modules for 3D scene, audio, booking & ops UI
│   ├── app.js              # 3D render loop, input controls, live occupancy sync & booking flow
│   ├── layout.js           # Auditorium dimensions, arc seat coordinates & pricing metadata
│   ├── light.js            # 8×3 screen light patches, house lights & 4D strobes (TSL)
│   ├── room.js             # Stadium steps, aisle LEDs, sconces, curved screen & booth beam
│   ├── seats.js            # Instanced seats, folding cushions & hover/taken/selected states
│   ├── film.js             # Video texture playback & frame-to-patch light sampling
│   ├── rig.js              # Smooth fly-to-seat camera curves, look-around & 4D motion
│   ├── effects.js          # GPU-driven 4D particles (fog, smoke, drizzle, embers, sparks)
│   ├── cues.js             # Timestamped 4D cue tracks per screening
│   ├── preview.js          # Picture-in-picture render-to-texture seat sightline preview
│   ├── audience.js         # Lit audience silhouettes in occupied seats
│   ├── audio.js            # 3D spatialized dual-speaker screen audio + room echo
│   ├── map.js              # Interactive SVG seat map
│   ├── gyro.js             # Mobile tilt-to-look support
│   ├── landing.js          # Catalog filtering, trailer switcher & landing bookings drawer
│   ├── booking.js          # 3-step checkout modal, live quote engine & e-ticket modal
│   ├── admin.js            # Ops KPI rendering, SVG revenue chart & 264-seat heatmap
│   ├── race.js             # 8-client concurrency test runner & telemetry table
│   ├── api.js              # Same-origin Fetch API client
│   └── lib/                # Vendored Three.js r186 (WebGPU/TSL/addons) & GSAP 3.15
├── css/                    # Stylesheets (landing.css, base.css, ops.css)
├── assets/                 # Offline MP4 clips, movie posters, concessions imagery & branding
└── scripts/                # Automated backend & cryptographic verification suites
    ├── verify_backend.py   # End-to-end API, static asset, booking & concurrency verification
    └── test_verification.py # Unittest suite for HMAC signing & gate check-in edge cases
```

---

## Getting Started

### Prerequisites
- **Python 3.10+** (tested on Python 3.12) and `pip`
- A modern browser supporting **WebGPU** or **WebGL 2** (Chrome, Edge, Safari, or Firefox)

### Installation

```bash
git clone https://github.com/ultimateXD/lumiere-cinema.git
cd lumiere-cinema

# Optional: create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell): .\.venv\Scripts\Activate.ps1
# macOS / Linux:        source .venv/bin/activate

# Install Python dependencies
pip install -r requirements.txt
```

### Environment Variables (Optional)

Lumière Cinema runs out of the box with zero configuration using local demo defaults. For custom credentials or production-grade signing keys, set any of the following environment variables before starting the server:

| Variable | Description | Local Demo Default |
| :--- | :--- | :--- |
| `CINEMA_HMAC_SECRET` | Secret key used for HMAC-SHA256 QR ticket signing and verification | Built-in offline fallback (logs startup warning) |
| `CINEMA_SESSION_SECRET` | Flask session cookie secret for `/admin` authentication | Falls back to `CINEMA_HMAC_SECRET` or demo secret |
| `CINEMA_ADMIN_USER` | Username for the Box Office Ops Console (`/admin/login`) | `1234` |
| `CINEMA_ADMIN_PASS` | Password for the Box Office Ops Console (`/admin/login`) | `1234` |

### Run Locally

```bash
python app.py
```

The server starts on **`http://127.0.0.1:5000`** and automatically seeds `data/cinema_state.json` on first launch.

| Route | Description |
| :--- | :--- |
| `/` | Movie catalog, trailer carousel & My Bookings drawer |
| `/auditorium` | WebGPU 3D auditorium, live seat map & 3-step booking flow |
| `/verify` | Offline HMAC-SHA256 QR ticket gate verifier |
| `/admin` | Box Office Ops Console (sign in at `/admin/login`) |
| `/demo/race` | Sandboxed 8-client concurrency race test |
| `/api/health` | JSON health & layout metadata endpoint |

### Verification Tests

Run the offline backend integration and cryptographic verification suites:

```bash
python scripts/verify_backend.py
python -m unittest scripts/test_verification.py
```

### 3D Auditorium Controls

- **Click a seat** (in 3D or on the SVG seat map) to fly there; **drag** to look around.
- **Arrow keys**: jump into a seat and move seat-by-seat or row-by-row.
- **`A`** / **Shift-click**: add or remove a seat from your selection without moving.
- **`Space`**: play or pause the screening · **`S`**: stop and bring the house lights back up · **`Esc`**: return to auditorium overview or close dialogs.

---

## Screenshots / Demo

> Add your screenshots or screen recordings to a `docs/` folder (or upload them via GitHub issues/assets) and update the image paths below.

| Landing & Showtime Catalog | WebGPU 3D Auditorium & Sightline Preview |
| :---: | :---: |
| ![Landing Page Placeholder](docs/screenshots/01-landing.png) | ![3D Auditorium Placeholder](docs/screenshots/02-auditorium.png) |

| Concessions & HMAC QR E-Ticket | Box Office Ops Console & 264-Seat Heatmap |
| :---: | :---: |
| ![Checkout & E-Ticket Placeholder](docs/screenshots/03-checkout-eticket.png) | ![Ops Dashboard Placeholder](docs/screenshots/04-ops-dashboard.png) |

| Offline Gate Check-In Verifier | 8-Client Concurrency Race Sandbox |
| :---: | :---: |
| ![Gate Verifier Placeholder](docs/screenshots/05-gate-verifier.png) | ![Concurrency Race Placeholder](docs/screenshots/06-race-test.png) |

---

## Acknowledgments

- Built on top of [**codrops/CinemaSeatPreview**](https://github.com/codrops/CinemaSeatPreview) as the original Three.js WebGPU/TSL 3D seat-preview base, extended with a full-stack offline Flask API, multi-screening catalog, 3-step concessions checkout, HMAC-SHA256 QR ticketing, Box Office Ops telemetry, and concurrency verification.
- *Charge* (2022) short film excerpt © Blender Foundation ([studio.blender.org/charge](https://studio.blender.org/charge)), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Powered by [Three.js](https://threejs.org/) and [GSAP](https://gsap.com/).

## License

Source code is licensed under the [MIT License](LICENSE). Media assets in `assets/` remain subject to their respective licenses.
