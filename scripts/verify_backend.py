"""End-to-end offline verification suite for 0x7 Cinema Flask backend."""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import app  # noqa: E402
from modules import storage  # noqa: E402


def main() -> None:
    storage.reset_demo_state()
    client = app.test_client()

    # 1. Static serving routes (Landing at /, 3D Auditorium at /auditorium, redirect at /cinema)
    for path, expected_sub in [
        ("/", b"Now Showing"),
        ("/auditorium", b"Continue to Drinks"),
        ("/auditorium?showtime=dune3-atmos-1915", "← Movies".encode("utf-8")),
        ("/css/landing.css", b"movies-grid"),
        ("/css/base.css", b"box-sizing"),
        ("/js/landing.js", b"movies-grid"),
        ("/js/layout.js", b"ROW_LETTERS"),
        ("/assets/charge-poster.jpg", b"\xff\xd8\xff"),
    ]:
        resp = client.get(path)
        assert resp.status_code == 200, f"Expected 200 for {path}, got {resp.status_code}"
        assert expected_sub in resp.data, f"Missing expected content in {path}"
        resp.close()

    redir = client.get("/cinema?showtime=dune3-atmos-1915")
    assert redir.status_code in (301, 302), f"Expected redirect for /cinema, got {redir.status_code}"
    assert "/auditorium?showtime=dune3-atmos-1915" in redir.headers.get("Location", "")
    redir.close()
    print("[PASS] Static routes (/, /auditorium, /cinema redirect, /css/, /js/, /assets/) verified")

    # 1b. Local poster & extras image routes + magic bytes & size validation
    poster_files = ["charge.jpg", "doomsday.jpg", "dune3.jpg", "godzilla.jpg", "reaping.jpg"]
    extra_files = ["popcorn.jpg", "nachos.jpg", "couple.jpg", "cola.jpg", "slush.jpg", "water.jpg"]
    for rel_url in (
        [f"/assets/posters/{f}" for f in poster_files]
        + [f"/assets/extras/{f}" for f in extra_files]
    ):
        img_resp = client.get(rel_url)
        assert img_resp.status_code == 200, f"Expected 200 for {rel_url}, got {img_resp.status_code}"
        raw = img_resp.data
        img_resp.close()
        is_valid_magic = (
            raw.startswith(b"\xff\xd8\xff")
            or raw.startswith(b"\x89PNG\r\n\x1a\n")
            or (raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")
        )
        assert is_valid_magic, f"Invalid image magic bytes on {rel_url}"
        assert len(raw) > 15_000, f"Image too small (<15KB) on {rel_url}: {len(raw)} bytes"
    print(f"[PASS] All {len(poster_files)} posters & {len(extra_files)} extras served locally (HTTP 200, valid magic bytes, >15 KB)")

    # 1c. Zero external URLs across runtime HTML, CSS, JS, and Python files
    runtime_files = [
        ROOT_DIR / "landing.html",
        ROOT_DIR / "index.html",
        ROOT_DIR / "admin.html",
        ROOT_DIR / "race.html",
        ROOT_DIR / "app.py",
        *(ROOT_DIR / "css").glob("*.css"),
        *(ROOT_DIR / "js").glob("*.js"),
        *(ROOT_DIR / "modules").glob("*.py"),
    ]
    url_pattern = re.compile(r"https?://[^\s\"'<>)]+")
    for rf in runtime_files:
        content = rf.read_text(encoding="utf-8")
        for match in url_pattern.findall(content):
            cleaned = match.rstrip(".,;:")
            if cleaned.startswith("http://www.w3.org/2000/svg"):
                continue
            raise AssertionError(f"External URL forbidden in offline runtime file {rf.name}: {match}")
    print(f"[PASS] Offline audit: zero external URLs across {len(runtime_files)} runtime HTML/CSS/JS/Python files")

    # 2. HTTP 206 Partial Content (Range request) for all 5 offline MP4 trailers
    expected_videos = [
        "charge.mp4",
        "doomsday.mp4",
        "dune3.mp4",
        "godzilla.mp4",
        "reaping.mp4",
    ]
    for filename in expected_videos:
        video_path = ROOT_DIR / "assets" / filename
        assert video_path.exists(), f"Missing video asset: {video_path}"
        video_size = video_path.stat().st_size
        assert video_size > 1024, f"Video asset too small: {filename} ({video_size} bytes)"

        url_path = f"/assets/{filename}"
        r1 = client.get(url_path, headers={"Range": "bytes=0-1023"})
        assert r1.status_code == 206, f"Expected 206 for Range start on {url_path}, got {r1.status_code}"
        assert r1.headers.get("Accept-Ranges") == "bytes", f"Unexpected Accept-Ranges on {url_path}: {r1.headers.get('Accept-Ranges')}"
        assert r1.headers.get("Content-Range") == f"bytes 0-1023/{video_size}", f"Unexpected Content-Range on {url_path}: {r1.headers.get('Content-Range')}"
        assert len(r1.data) == 1024, f"Expected 1024 bytes on {url_path}, got {len(r1.data)}"
        r1.close()

        tail_start = video_size - 1024
        tail_end = video_size - 1
        r2 = client.get(url_path, headers={"Range": f"bytes={tail_start}-{tail_end}"})
        assert r2.status_code == 206, f"Expected 206 for Range tail on {url_path}, got {r2.status_code}"
        assert r2.headers.get("Content-Range") == f"bytes {tail_start}-{tail_end}/{video_size}"
        assert len(r2.data) == 1024
        r2.close()
    print(f"[PASS] Video Range requests across all {len(expected_videos)} /assets/*.mp4 trailers return HTTP 206 Partial Content")

    # 3. Private files & traversal must NOT be exposed
    for private_path in [
        "/app.py",
        "/modules/storage.py",
        "/data/cinema_state.json",
        "/assets/../app.py",
        "/assets/posters/../../app.py",
        "/assets/extras/../../app.py",
        "/js/../app.py",
    ]:
        resp = client.get(private_path)
        assert resp.status_code == 404, f"Private path {private_path} returned {resp.status_code}, expected 404"
        resp.close()
    print("[PASS] Private backend files and traversal paths blocked with HTTP 404")

    # 4. Health & Hall layout exact match with js/layout.js
    health = client.get("/api/health").get_json()
    assert health["status"] == "ok" and health["offline"] is True
    assert health["layout"]["rows"] == 12
    assert health["layout"]["seats_per_row"] == 22
    assert health["layout"]["total_seats"] == 264
    assert health["layout"]["blocks"] == [4, 14, 4]
    assert health["layout"]["aisle_after_seats"] == [4, 18]

    halls_data = client.get("/api/halls").get_json()
    assert len(halls_data["halls"]) == 3

    hall1 = client.get("/api/halls/hall-1").get_json()
    seats_grid = hall1["seats"]
    assert len(seats_grid) == 264
    assert seats_grid[0]["id"] == "A1" and seats_grid[0]["tier"] == "front_row"
    assert seats_grid[-1]["id"] == "L22" and seats_grid[-1]["tier"] == "standard"
    best_ids = [s["id"] for s in seats_grid if s["is_best"]]
    expected_best = [f"{r}{n}" for r in ("F", "G", "H") for n in range(8, 16)]
    assert best_ids == expected_best, f"Best seats mismatch: {best_ids}"
    by_id = {s["id"]: s for s in seats_grid}
    assert by_id["G11"]["comfort_score"] > by_id["A1"]["comfort_score"]
    assert by_id["K10"]["tier"] == "vip"
    print("[PASS] Auditorium layout matches js/layout.js (12x22=264 seats, [4,14,4], 24 best seats F8..H15)")

    # 5. Movies (5), showtimes (5), video_url + has_4d_cues, and 20-30% seeded occupancy
    movies_resp = client.get("/api/movies").get_json()
    assert movies_resp["default_showtime_id"] == "charge-4dx-2030"
    catalog_movies = movies_resp["movies"]
    assert len(catalog_movies) == 5, f"Expected 5 movies, got {len(catalog_movies)}"

    expected_catalog = [
        ("charge-4dx-2030", "charge", "Charge (4D Special Screening)", "Charge", "20:30", "4DX Laser", True, True, "/assets/charge.mp4"),
        ("doomsday-4dx-2130", "doomsday", "Avengers: Doomsday", "Avengers: Doomsday", "21:30", "4DX Laser", True, True, "/assets/doomsday.mp4"),
        ("dune3-atmos-1915", "dune3", "Dune: Part Three", "Dune: Part Three", "19:15", "Dolby Atmos", False, True, "/assets/dune3.mp4"),
        ("godzilla-atmos-2245", "godzilla", "Godzilla Minus Zero", "Godzilla Minus Zero", "22:45", "Dolby Atmos", False, True, "/assets/godzilla.mp4"),
        ("reaping-3d-1830", "reaping", "The Hunger Games: Sunrise on the Reaping", "Sunrise on the Reaping", "18:30", "Standard 3D", False, True, "/assets/reaping.mp4"),
    ]
    for movie_entry, (_, cue_track, title, short_title, _, _, _, has_cues, video_url) in zip(catalog_movies, expected_catalog):
        assert movie_entry["title"] == title, f"Expected title {title!r}, got {movie_entry['title']!r}"
        assert movie_entry["short_title"] == short_title
        assert movie_entry["video_url"] == video_url
        assert movie_entry["poster_url"] == f"/assets/posters/{cue_track}.jpg"
        assert movie_entry["cue_track"] == cue_track
        assert movie_entry["has_4d_cues"] is has_cues
        for mst in movie_entry["showtimes"]:
            assert mst["total_seats"] == 264
            assert 184 <= mst["available_seats"] <= 212
            assert mst["available_seats"] == mst["availability"]["available_seats_count"]

    showtimes_resp = client.get("/api/showtimes").get_json()
    showtimes = showtimes_resp["showtimes"]
    assert len(showtimes) == 5

    lead_seats_data = None
    for st, (st_id, cue_track, title, short_title, start_time, fmt, fx_default, has_cues, video_url) in zip(showtimes, expected_catalog):
        assert st["id"] == st_id
        assert st["movie_title"] == title
        assert st["movie_short_title"] == short_title
        assert st["start_time"] == start_time
        assert st["format"] == fmt
        assert st["effects_4d_default"] is fx_default
        assert st["cue_track"] == cue_track
        assert st["has_4d_cues"] is has_cues
        assert st["video_url"] == video_url

        st_detail = client.get(f"/api/showtimes/{st['id']}").get_json()
        assert st_detail["id"] == st["id"] and st_detail["video_url"] == video_url
        st_seats = client.get(f"/api/showtimes/{st['id']}/seats").get_json()
        assert st_seats["video_url"] == video_url
        assert st_seats["cue_track"] == cue_track
        assert st_seats["has_4d_cues"] is has_cues
        taken_count = len(st_seats["taken_seats"])
        assert taken_count == st_seats["summary"]["taken"]
        assert len(st_seats["taken_indices"]) == taken_count
        assert 52 <= taken_count <= 80, f"Unexpected seeded count {taken_count} for {st['id']}"
        assert 19.5 <= st_seats["summary"]["occupancy_pct"] <= 30.5
        if st["id"] == "charge-4dx-2030":
            lead_seats_data = st_seats
    assert lead_seats_data is not None
    print("[PASS] 5 movies & 5 showtimes verified (with video_url + has_4d_cues); seeded occupancy is ~20%-30% per showtime")

    # 6. Pricing & quote breakdown (combos + cold drinks)
    catalog = client.get("/api/pricing").get_json()
    assert catalog["currency"] == "EUR"
    assert len(catalog["snacks"]) == 6
    by_snack_id = {item["id"]: item for item in catalog["snacks"]}
    assert by_snack_id["cola_large"]["price"] == 4.0 and by_snack_id["cola_large"]["category"] == "drink"
    assert by_snack_id["slush_berry"]["price"] == 5.0 and by_snack_id["slush_berry"]["category"] == "drink"
    assert by_snack_id["mineral_water"]["price"] == 2.5 and by_snack_id["mineral_water"]["category"] == "drink"
    assert by_snack_id["popcorn_drink"]["price"] == 7.5 and by_snack_id["popcorn_drink"]["category"] == "combo"
    for item in catalog["snacks"]:
        assert item["image_url"].startswith("/assets/extras/")

    free_seats = [s["id"] for s in lead_seats_data["seats"] if not s["taken"]]
    free_best = [s["id"] for s in lead_seats_data["seats"] if not s["taken"] and s["is_best"]]
    assert len(free_best) >= 4, "Need at least 4 free best seats for testing"
    q_seats = free_best[:2]
    quote = client.post(
        "/api/quote",
        json={
            "showtime_id": "charge-4dx-2030",
            "seat_ids": q_seats,
            "snacks": [
                "popcorn_drink",
                {"id": "nachos_deluxe", "quantity": 2},
                {"id": "cola_large", "quantity": 2},
                {"id": "slush_berry", "quantity": 1},
                {"id": "mineral_water", "quantity": 1},
            ],
        },
    ).get_json()
    # Seats: 2 * (15.00 + 4.00) = 38.00
    # Extras: 7.50 + 2*8.50 (17.00) + 2*4.00 (8.00) + 5.00 + 2.50 = 40.00 -> Total = 78.00
    assert quote["seats_base_subtotal"] == 30.0
    assert quote["format_surcharge_total"] == 8.0
    assert quote["seats_subtotal"] == 38.0
    assert quote["snacks_subtotal"] == 40.0
    assert quote["total"] == 78.0
    print("[PASS] Pricing catalog (3 combos + 3 cold drinks) and POST /api/quote breakdown verified (EUR 78.00)")

    # 7. Create booking + ticket code 0X7-XXXX + valid SVG QR
    b_resp = client.post(
        "/api/bookings",
        json={
            "showtime_id": "charge-4dx-2030",
            "seat_ids": q_seats,
            "customer_name": "Ada Lovelace",
            "customer_email": "ada@example.local",
            "snacks": ["couple_combo"],
        },
    )
    assert b_resp.status_code == 201, f"Expected 201, got {b_resp.status_code}: {b_resp.data}"
    booking = b_resp.get_json()["booking"]
    booking_id = booking["booking_id"]
    ticket_code = booking["ticket_code"]
    assert re.fullmatch(r"0X7-[A-Z2-9]{4}", ticket_code), f"Bad ticket code: {ticket_code}"
    assert booking["status"] == "confirmed"
    assert booking["seats"] == q_seats
    assert booking["pricing"]["total"] == 52.0  # 38.00 + 14.00
    svg_root = ET.fromstring(booking["qr_svg"])
    assert svg_root.tag.endswith("svg")

    t_resp = client.get(f"/api/tickets/{ticket_code}")
    assert t_resp.status_code == 200
    assert t_resp.get_json()["seats"] == q_seats

    qr_resp = client.get(f"/api/tickets/{ticket_code}/qr.svg")
    assert qr_resp.status_code == 200
    assert "image/svg+xml" in qr_resp.content_type
    ET.fromstring(qr_resp.data.decode("utf-8"))

    updated_seats = client.get("/api/showtimes/charge-4dx-2030/seats").get_json()
    for sid in q_seats:
        assert sid in updated_seats["taken_seats"]
    print(f"[PASS] Booking created ({booking_id} / {ticket_code}) with valid inline SVG QR")

    # 8. Double-booking rejection (HTTP 409) - newly booked AND pre-booked
    extra_free = [sid for sid in free_seats if sid not in q_seats][0]
    conflict1 = client.post(
        "/api/bookings",
        json={"showtime_id": "charge-4dx-2030", "seat_ids": [q_seats[0], extra_free]},
    )
    assert conflict1.status_code == 409, f"Expected 409, got {conflict1.status_code}"
    assert conflict1.get_json()["conflicts"] == [q_seats[0]]
    # Ensure atomic rejection did NOT book extra_free
    after_conflict = client.get("/api/showtimes/charge-4dx-2030/seats").get_json()
    assert extra_free not in after_conflict["taken_seats"]

    seeded_taken = lead_seats_data["taken_seats"][0]
    conflict2 = client.post(
        "/api/bookings",
        json={"showtime_id": "charge-4dx-2030", "seat_ids": [seeded_taken]},
    )
    assert conflict2.status_code == 409
    assert conflict2.get_json()["conflicts"] == [seeded_taken]
    print("[PASS] Double-booking (newly booked and seeded seats) returns HTTP 409 atomically")

    # 9. Input validation (0 seats, 7 seats, invalid ID, duplicate ID)
    for bad_payload in [
        {"showtime_id": "charge-4dx-2030", "seat_ids": []},
        {"showtime_id": "charge-4dx-2030", "seat_ids": free_seats[:7]},
        {"showtime_id": "charge-4dx-2030", "seat_ids": ["Z99"]},
        {"showtime_id": "charge-4dx-2030", "seat_ids": [extra_free, extra_free]},
    ]:
        bad_resp = client.post("/api/bookings", json=bad_payload)
        assert bad_resp.status_code == 400, f"Expected 400 for {bad_payload}, got {bad_resp.status_code}"
    print("[PASS] Booking validation rejects 0 seats, 7 seats, invalid IDs, and duplicates (HTTP 400)")

    # 10. Multi-threaded race test: 8 threads booking the same free seat
    race_seat = [sid for sid in free_seats if sid not in q_seats and sid != extra_free][0]

    def attempt_race(_i: int) -> int:
        c = app.test_client()
        r = c.post(
            "/api/bookings",
            json={"showtime_id": "charge-4dx-2030", "seat_ids": [race_seat]},
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(attempt_race, range(8)))
    assert statuses.count(201) == 1, f"Expected exactly 1 winner, got {statuses}"
    assert statuses.count(409) == 7, f"Expected 7 conflicts, got {statuses}"
    print(f"[PASS] 8-thread concurrent booking on {race_seat}: 1x 201, 7x 409")

    # 11. Cancellation frees seats and allows re-booking
    del_resp = client.delete(f"/api/bookings/{booking_id}")
    assert del_resp.status_code == 200
    assert del_resp.get_json()["booking"]["status"] == "cancelled"

    post_cancel = client.get("/api/showtimes/charge-4dx-2030/seats").get_json()
    for sid in q_seats:
        assert sid not in post_cancel["taken_seats"], f"Seat {sid} still taken after cancel"

    rebook_resp = client.post(
        "/api/bookings",
        json={"showtime_id": "charge-4dx-2030", "seat_ids": q_seats},
    )
    assert rebook_resp.status_code == 201, f"Expected 201 on rebook after cancel, got {rebook_resp.status_code}"
    print("[PASS] Booking cancellation frees seats immediately and allows re-booking")

    # 12. Reset clean seeded demo state
    storage.reset_demo_state()
    final_list = client.get("/api/bookings").get_json()
    assert final_list["count"] == 0
    print("[PASS] Reset data/cinema_state.json to clean seeded demo state")
    print("\nALL VERIFICATION CHECKS PASSED.")


if __name__ == "__main__":
    main()
