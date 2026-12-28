"""Stdlib unittest suite for Feature A2: HMAC-Signed QR Ticket & Offline Check-In Verification."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import app  # noqa: E402
from modules import storage, tickets, verification  # noqa: E402


class TicketVerificationTestSuite(unittest.TestCase):
    """Isolated verification tests using a temporary directory so data/cinema_state.json is untouched."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._real_state_path = storage.STATE_FILE
        cls._real_state_bytes = (
            cls._real_state_path.read_bytes() if cls._real_state_path.exists() else None
        )

    @classmethod
    def tearDownClass(cls) -> None:
        current_bytes = (
            cls._real_state_path.read_bytes() if cls._real_state_path.exists() else None
        )
        assert current_bytes == cls._real_state_bytes, (
            "Real data/cinema_state.json was modified during unit tests!"
        )

    def setUp(self) -> None:
        self._orig_data_dir = storage.DATA_DIR
        self._orig_state_file = storage.STATE_FILE
        self._orig_env_secret = os.environ.get(verification.HMAC_SECRET_ENV)

        self._tmpdir = tempfile.TemporaryDirectory(prefix="0x7_verify_test_")
        tmp_path = Path(self._tmpdir.name)
        storage.DATA_DIR = tmp_path
        storage.STATE_FILE = tmp_path / "cinema_state.json"

        self.test_secret_str = "unit-test-hmac-secret-0x7-do-not-expose"
        os.environ[verification.HMAC_SECRET_ENV] = self.test_secret_str
        storage.reset_demo_state()
        self.client = app.test_client()

    def tearDown(self) -> None:
        if self._orig_env_secret is None:
            os.environ.pop(verification.HMAC_SECRET_ENV, None)
        else:
            os.environ[verification.HMAC_SECRET_ENV] = self._orig_env_secret
        storage.DATA_DIR = self._orig_data_dir
        storage.STATE_FILE = self._orig_state_file
        self._tmpdir.cleanup()

    def _free_seats(self, showtime_id: str = "charge-4dx-2030", count: int = 2) -> list[str]:
        resp = self.client.get(f"/api/showtimes/{showtime_id}/seats")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        free = [s["id"] for s in data["seats"] if not s["taken"]]
        self.assertGreaterEqual(len(free), count)
        return free[:count]

    def _book_ticket(
        self,
        showtime_id: str = "charge-4dx-2030",
        seat_ids: list[str] | None = None,
    ) -> dict:
        chosen = seat_ids if seat_ids is not None else self._free_seats(showtime_id, 2)
        resp = self.client.post(
            "/api/bookings",
            json={
                "showtime_id": showtime_id,
                "seat_ids": chosen,
                "customer_name": "Grace Hopper",
                "customer_email": "grace@example.local",
            },
        )
        self.assertEqual(resp.status_code, 201)
        booking = resp.get_json()["booking"]
        self.assertEqual(booking["ticket_status"], "unused")
        self.assertIsNone(booking["checked_in_at"])
        self.assertIn("signed_payload", booking)
        self.assertIn("verify_url", booking)
        self.assertTrue(booking["verify_url"].startswith("/verify?payload="))
        return booking

    def test_01_fresh_ticket_checkin_and_non_mutating_get_verify(self) -> None:
        booking = self._book_ticket()
        payload = booking["signed_payload"]

        # GET /verify?payload=... must pre-fill textarea ONLY and never consume the ticket
        page_resp = self.client.get(booking["verify_url"])
        self.assertEqual(page_resp.status_code, 200)
        html_text = page_resp.get_data(as_text=True)
        self.assertIn("Signed QR Payload", html_text)
        self.assertIn("Verify &amp; Check-In", html_text)
        self.assertIn(payload, html_text)
        self.assertNotIn(self.test_secret_str, html_text)

        state_before = storage.read_state()
        persisted_before = state_before["bookings"][0]
        self.assertEqual(persisted_before["ticket_status"], "unused")
        self.assertIsNone(persisted_before["checked_in_at"])

        # POST /api/verify-ticket consumes atomically -> 200 VALID
        verify_resp = self.client.post("/api/verify-ticket", json={"payload": payload})
        self.assertEqual(verify_resp.status_code, 200)
        body = verify_resp.get_json()
        self.assertTrue(body["valid"])
        self.assertEqual(body["code"], "VALID")
        self.assertEqual(body["ticket_code"], booking["ticket_code"])
        self.assertEqual(body["ticket_status"], "used")
        self.assertIsNotNone(body["checked_in_at"])
        self.assertNotIn(self.test_secret_str, verify_resp.get_data(as_text=True))

        # Confirm persisted state on disk has ticket_status == "used" and no leaked secret
        raw_disk_json = storage.STATE_FILE.read_text(encoding="utf-8")
        self.assertNotIn(self.test_secret_str, raw_disk_json)
        state_after = storage.read_state()
        persisted_after = state_after["bookings"][0]
        self.assertEqual(persisted_after["ticket_status"], "used")
        self.assertEqual(persisted_after["checked_in_at"], body["checked_in_at"])

    def test_02_duplicate_checkin_returns_409_already_used(self) -> None:
        booking = self._book_ticket()
        payload = booking["signed_payload"]

        first = self.client.post("/api/verify-ticket", json={"payload": payload})
        self.assertEqual(first.status_code, 200)
        first_ts = first.get_json()["checked_in_at"]

        second = self.client.post("/api/verify-ticket", json={"payload": payload})
        self.assertEqual(second.status_code, 409)
        body = second.get_json()
        self.assertFalse(body["valid"])
        self.assertEqual(body["code"], "ALREADY_USED")
        self.assertEqual(body["checked_in_at"], first_ts)

    def test_03_eight_concurrent_checkins_allow_single_200_and_seven_409(self) -> None:
        booking = self._book_ticket()
        payload = booking["signed_payload"]

        def worker(_idx: int) -> tuple[int, str]:
            local_client = app.test_client()
            resp = local_client.post("/api/verify-ticket", json={"payload": payload})
            return resp.status_code, resp.get_json()["code"]

        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(worker, range(8)))

        statuses = [code for code, _ in results]
        labels = [label for _, label in results]
        self.assertEqual(statuses.count(200), 1, f"Expected 1x 200, got {results}")
        self.assertEqual(statuses.count(409), 7, f"Expected 7x 409, got {results}")
        self.assertEqual(labels.count("VALID"), 1)
        self.assertEqual(labels.count("ALREADY_USED"), 7)

        persisted = storage.read_state()["bookings"][0]
        self.assertEqual(persisted["ticket_status"], "used")
        self.assertIsNotNone(persisted["checked_in_at"])

    def test_04_edited_seat_id_in_payload_returns_400_forged(self) -> None:
        seats = self._free_seats("charge-4dx-2030", 3)
        booking = self._book_ticket("charge-4dx-2030", [seats[0], seats[1]])
        payload = booking["signed_payload"]

        # Replace one booked seat ID with a different seat ID without re-signing
        parts = payload.split("|")
        tampered_seats = sorted([seats[1], seats[2]])
        parts[3] = ",".join(tampered_seats)
        tampered_payload = "|".join(parts)

        resp = self.client.post("/api/verify-ticket", json={"payload": tampered_payload})
        self.assertEqual(resp.status_code, 400)
        body = resp.get_json()
        self.assertFalse(body["valid"])
        self.assertEqual(body["code"], "FORGED")
        # Must not leak expected signature
        self.assertNotIn(payload.split("|")[-1], body["message"])

    def test_05_edited_single_signature_char_returns_400_forged(self) -> None:
        booking = self._book_ticket()
        payload = booking["signed_payload"]
        last_char = payload[-1]
        replacement = "0" if last_char != "0" else "1"
        tampered_payload = payload[:-1] + replacement

        resp = self.client.post("/api/verify-ticket", json={"payload": tampered_payload})
        self.assertEqual(resp.status_code, 400)
        body = resp.get_json()
        self.assertFalse(body["valid"])
        self.assertEqual(body["code"], "FORGED")
        self.assertNotIn(payload[-16:], body["message"])

    def test_06_unknown_version_missing_segments_and_oversized_payload_return_400_forged(self) -> None:
        booking = self._book_ticket()
        valid_parts = booking["signed_payload"].split("|")
        v2_unsigned = "|".join(["v2"] + valid_parts[1:4])
        # Even with HMAC computed over v2, unknown version must be rejected as 400 FORGED
        import hashlib
        import hmac

        v2_sig = hmac.new(
            verification.get_hmac_secret(),
            v2_unsigned.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:16]
        unknown_version_payload = f"{v2_unsigned}|{v2_sig}"

        malformed_cases = [
            unknown_version_payload,
            "v1|0X7-AB12|charge-4dx-2030",
            "v1|0X7-AB12|charge-4dx-2030|F11",
            "v1||charge-4dx-2030|F11|0123456789abcdef",
            "",
            "v1|0X7-AB12|charge-4dx-2030|" + ("A1," * 100) + "A2|0123456789abcdef",
            "x" * 257,
        ]
        for bad in malformed_cases:
            with self.subTest(payload=bad[:48]):
                resp = self.client.post("/api/verify-ticket", json={"payload": bad})
                self.assertEqual(resp.status_code, 400)
                body = resp.get_json()
                self.assertFalse(body["valid"])
                self.assertEqual(body["code"], "FORGED")

    def test_07_valid_signature_for_unknown_ticket_returns_404_unknown(self) -> None:
        ghost_payload = verification.build_signed_payload(
            ticket_code="0X7-9999",
            showtime_id="charge-4dx-2030",
            seats=["F11", "F12"],
            secret=verification.get_hmac_secret(),
        )
        resp = self.client.post("/api/verify-ticket", json={"payload": ghost_payload})
        self.assertEqual(resp.status_code, 404)
        body = resp.get_json()
        self.assertFalse(body["valid"])
        self.assertEqual(body["code"], "UNKNOWN")
        self.assertEqual(body["ticket_code"], "0X7-9999")

    def test_08_valid_signature_disagreeing_with_server_state_returns_400_forged(self) -> None:
        seats = self._free_seats("charge-4dx-2030", 3)
        booking = self._book_ticket("charge-4dx-2030", [seats[0], seats[1]])

        # Valid HMAC signature, existing ticket_code, but seats disagree with authoritative state
        mismatched_seats_payload = verification.build_signed_payload(
            ticket_code=booking["ticket_code"],
            showtime_id="charge-4dx-2030",
            seats=[seats[0], seats[2]],
            secret=verification.get_hmac_secret(),
        )
        r1 = self.client.post("/api/verify-ticket", json={"payload": mismatched_seats_payload})
        self.assertEqual(r1.status_code, 400)
        self.assertEqual(r1.get_json()["code"], "FORGED")

        # Valid HMAC signature, existing ticket_code, but showtime_id disagrees with authoritative state
        mismatched_showtime_payload = verification.build_signed_payload(
            ticket_code=booking["ticket_code"],
            showtime_id="dune3-atmos-1915",
            seats=[seats[0], seats[1]],
            secret=verification.get_hmac_secret(),
        )
        r2 = self.client.post("/api/verify-ticket", json={"payload": mismatched_showtime_payload})
        self.assertEqual(r2.status_code, 400)
        self.assertEqual(r2.get_json()["code"], "FORGED")

    def test_09_cancelled_booking_returns_410_cancelled(self) -> None:
        booking = self._book_ticket()
        payload = booking["signed_payload"]

        cancel_resp = self.client.delete(f"/api/bookings/{booking['booking_id']}")
        self.assertEqual(cancel_resp.status_code, 200)

        verify_resp = self.client.post("/api/verify-ticket", json={"payload": payload})
        self.assertEqual(verify_resp.status_code, 410)
        body = verify_resp.get_json()
        self.assertFalse(body["valid"])
        self.assertEqual(body["code"], "CANCELLED")
        self.assertEqual(body["ticket_code"], booking["ticket_code"])

    def test_10_legacy_active_booking_missing_ticket_status_checks_in_cleanly(self) -> None:
        booking = self._book_ticket()
        payload = booking["signed_payload"]

        # Simulate a legacy booking record created prior to Feature A2 (no ticket_status / checked_in_at)
        with storage.transaction() as state:
            record = state["bookings"][0]
            record.pop("ticket_status", None)
            record.pop("checked_in_at", None)
            record.pop("signed_payload", None)
            record.pop("verify_url", None)

        # GET /api/tickets/<code> works cleanly on legacy booking
        ticket_resp = self.client.get(f"/api/tickets/{booking['ticket_code']}")
        self.assertEqual(ticket_resp.status_code, 200)
        self.assertEqual(ticket_resp.get_json()["ticket_status"], "unused")

        # First check-in succeeds with 200 VALID and upgrades record to ticket_status == "used"
        first = self.client.post("/api/verify-ticket", json={"payload": payload})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.get_json()["code"], "VALID")

        persisted = storage.read_state()["bookings"][0]
        self.assertEqual(persisted["ticket_status"], "used")
        self.assertIsNotNone(persisted["checked_in_at"])

        # Second check-in returns 409 ALREADY_USED
        second = self.client.post("/api/verify-ticket", json={"payload": payload})
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.get_json()["code"], "ALREADY_USED")

    def test_11_worst_case_qr_svg_capacity_6_seats_longest_showtime(self) -> None:
        # Worst-case 2-digit seat IDs (6 seats) on the longest showtime ID ('godzilla-atmos-2245')
        worst_seats = ["L17", "L18", "L19", "L20", "L21", "L22"]
        bundle = tickets.issue_signed_ticket(
            ticket_code="0X7-ZZZZ",
            showtime_id="godzilla-atmos-2245",
            seat_ids=worst_seats,
            secret=verification.get_hmac_secret(),
        )
        signed_payload = bundle["signed_payload"]
        raw_bytes = signed_payload.encode("utf-8")

        # Must fit strictly within QR Version 1-5 max byte capacity (106 bytes; actual = 72 bytes, Version 4)
        self.assertEqual(len(raw_bytes), 72)
        self.assertLessEqual(len(raw_bytes), tickets.MAX_QR_PAYLOAD_BYTES)

        # Parse generated SVG XML and confirm valid matrix dimensions & untruncated aria-label
        svg_root = ET.fromstring(bundle["qr_svg"])
        self.assertTrue(svg_root.tag.endswith("svg"))
        self.assertEqual(svg_root.attrib.get("aria-label"), f"QR ticket {signed_payload}")

        # Verify cryptographic round-trip on worst-case payload
        parsed = verification.parse_and_verify_signature(
            signed_payload, verification.get_hmac_secret()
        )
        self.assertEqual(parsed["ticket_code"], "0X7-ZZZZ")
        self.assertEqual(parsed["showtime_id"], "godzilla-atmos-2245")
        self.assertEqual(parsed["seats"], worst_seats)

    def test_12_admin_dashboard_and_metrics_eur_revenue_checkin_and_cancellation(self) -> None:
        # 1. Unauthenticated access to /admin redirects (302) and /api/admin/metrics returns 401
        unauth_page = self.client.get("/admin")
        self.assertEqual(unauth_page.status_code, 302)
        self.assertTrue(unauth_page.headers.get("Location", "").endswith("/admin/login"))
        unauth_page.close()

        unauth_api = self.client.get("/api/admin/metrics")
        self.assertEqual(unauth_api.status_code, 401)
        self.assertEqual(unauth_api.get_json(), {"error": "Admin authentication required"})

        # 2. GET /admin/login renders 200 form without leaking demo credentials
        login_page = self.client.get("/admin/login")
        self.assertEqual(login_page.status_code, 200)
        login_html = login_page.get_data(as_text=True)
        login_page.close()
        self.assertIn("Box Office Ops Sign In", login_html)
        self.assertIn('name="username"', login_html)
        self.assertIn('name="password"', login_html)
        self.assertNotIn("1234", login_html)

        # 3. Bad credentials return 401 and do NOT grant access to /api/admin/metrics
        bad_login = self.client.post(
            "/admin/login",
            data={"username": "1234", "password": "wrong-password"},
        )
        self.assertEqual(bad_login.status_code, 401)
        self.assertIn("Invalid username or password.", bad_login.get_data(as_text=True))
        bad_login.close()
        self.assertEqual(self.client.get("/api/admin/metrics").status_code, 401)

        # 4. Valid login (1234 / 1234) unlocks GET /admin (200) and GET /api/admin/metrics (200)
        good_login = self.client.post(
            "/admin/login",
            data={"username": "1234", "password": "1234"},
        )
        self.assertEqual(good_login.status_code, 302)
        self.assertTrue(good_login.headers.get("Location", "").endswith("/admin"))
        good_login.close()

        admin_page = self.client.get("/admin")
        self.assertEqual(admin_page.status_code, 200)
        admin_html = admin_page.get_data(as_text=True)
        admin_page.close()
        self.assertIn("0x7 Cinema — Box Office Ops Dashboard", admin_html)
        self.assertIn("/auditorium", admin_html)
        self.assertIn("/verify", admin_html)
        self.assertIn("/demo/race", admin_html)
        self.assertIn("/admin/logout", admin_html)
        self.assertIn("storage.py", admin_html)
        self.assertNotIn(self.test_secret_str, admin_html)
        self.assertNotIn("1234", admin_html)

        # 5. Initial GET /api/admin/metrics has €0.00 revenue and 264-seat heatmap parity
        m0_resp = self.client.get("/api/admin/metrics")
        self.assertEqual(m0_resp.status_code, 200)
        m0 = m0_resp.get_json()
        self.assertEqual(m0["currency"], "EUR")
        self.assertEqual(m0["currency_symbol"], "€")
        self.assertEqual(m0["total_revenue_eur"], 0.0)
        self.assertEqual(m0["ticket_revenue_eur"], 0.0)
        self.assertEqual(m0["extras_revenue_eur"], 0.0)
        self.assertEqual(m0["confirmed_bookings"], 0)
        self.assertEqual(m0["cancelled_bookings"], 0)
        self.assertEqual(m0["checked_in_tickets"], 0)
        self.assertEqual(m0["unused_tickets"], 0)
        self.assertEqual(len(m0["showtimes"]), 5)
        self.assertEqual(len(m0["seat_heatmap"]), 264)
        self.assertEqual(len(m0["row_popularity"]), 12)
        self.assertEqual(len(m0["extras_sales"]), 6)

        # 3. Create two bookings with seats + drinks/combos across two showtimes
        charge_seats_resp = self.client.get("/api/showtimes/charge-4dx-2030/seats").get_json()
        charge_best = [s["id"] for s in charge_seats_resp["seats"] if not s["taken"] and s["is_best"]][:2]
        self.assertEqual(len(charge_best), 2)

        # Booking 1: 2 best_view seats in 4DX Laser = 2 * (15 + 4) = €38.00
        # Extras: popcorn_drink (€7.50) + 2x cola_large (€8.00) = €15.50 -> Total €53.50
        b1_resp = self.client.post(
            "/api/bookings",
            json={
                "showtime_id": "charge-4dx-2030",
                "seat_ids": charge_best,
                "customer_name": "Katherine Johnson",
                "snacks": [
                    {"id": "popcorn_drink", "quantity": 1},
                    {"id": "cola_large", "quantity": 2},
                ],
            },
        )
        self.assertEqual(b1_resp.status_code, 201)
        b1 = b1_resp.get_json()["booking"]

        dune_seats_resp = self.client.get("/api/showtimes/dune3-atmos-1915/seats").get_json()
        dune_best = [s["id"] for s in dune_seats_resp["seats"] if not s["taken"] and s["is_best"]][:1]
        self.assertEqual(len(dune_best), 1)

        # Booking 2: 1 best_view seat in Dolby Atmos = 15 + 2.50 = €17.50
        # Extras: slush_berry (€5.00) -> Total €22.50
        b2_resp = self.client.post(
            "/api/bookings",
            json={
                "showtime_id": "dune3-atmos-1915",
                "seat_ids": dune_best,
                "customer_name": "Margaret Hamilton",
                "snacks": [{"id": "slush_berry", "quantity": 1}],
            },
        )
        self.assertEqual(b2_resp.status_code, 201)
        b2 = b2_resp.get_json()["booking"]

        m1 = self.client.get("/api/admin/metrics").get_json()
        self.assertEqual(m1["confirmed_bookings"], 2)
        self.assertEqual(m1["cancelled_bookings"], 0)
        self.assertEqual(m1["checked_in_tickets"], 0)
        self.assertEqual(m1["unused_tickets"], 2)
        self.assertEqual(m1["ticket_revenue_eur"], 55.50)
        self.assertEqual(m1["extras_revenue_eur"], 20.50)
        self.assertEqual(m1["total_revenue_eur"], 76.00)

        # 4. Gate check-in Booking 1 -> checked_in_tickets == 1, unused_tickets == 1
        checkin_resp = self.client.post("/api/verify-ticket", json={"payload": b1["signed_payload"]})
        self.assertEqual(checkin_resp.status_code, 200)

        m2_resp = self.client.get("/api/admin/metrics")
        self.assertNotIn(self.test_secret_str, m2_resp.get_data(as_text=True))
        m2 = m2_resp.get_json()
        self.assertEqual(m2["checked_in_tickets"], 1)
        self.assertEqual(m2["unused_tickets"], 1)

        # 5. Cancel Booking 2 -> immediately excluded from net revenue & extras sales, counted in cancelled_bookings
        cancel_resp = self.client.delete(f"/api/bookings/{b2['booking_id']}")
        self.assertEqual(cancel_resp.status_code, 200)

        m3 = self.client.get("/api/admin/metrics").get_json()
        self.assertEqual(m3["confirmed_bookings"], 1)
        self.assertEqual(m3["cancelled_bookings"], 1)
        self.assertEqual(m3["checked_in_tickets"], 1)
        self.assertEqual(m3["unused_tickets"], 0)
        self.assertEqual(m3["ticket_revenue_eur"], 38.00)
        self.assertEqual(m3["extras_revenue_eur"], 15.50)
        self.assertEqual(m3["total_revenue_eur"], 53.50)

        extras_by_id = {item["id"]: item for item in m3["extras_sales"]}
        self.assertEqual(extras_by_id["popcorn_drink"]["count"], 1)
        self.assertEqual(extras_by_id["popcorn_drink"]["revenue_eur"], 7.50)
        self.assertEqual(extras_by_id["cola_large"]["count"], 2)
        self.assertEqual(extras_by_id["cola_large"]["revenue_eur"], 8.00)
        self.assertEqual(extras_by_id["slush_berry"]["count"], 0)
        self.assertEqual(extras_by_id["slush_berry"]["revenue_eur"], 0.0)

        self.assertEqual(len(m3["recent_bookings"]), 2)
        self.assertEqual(m3["recent_bookings"][0]["ticket_code"], b2["ticket_code"])
        self.assertEqual(m3["recent_bookings"][0]["status"], "cancelled")
        self.assertEqual(m3["recent_bookings"][1]["ticket_code"], b1["ticket_code"])
        self.assertEqual(m3["recent_bookings"][1]["ticket_status"], "used")
        self.assertTrue(m3["recent_bookings"][1]["verify_url"].startswith("/verify?payload="))

        # 6. POST /admin/logout clears session and revokes /admin and /api/admin/metrics access
        logout_resp = self.client.post("/admin/logout")
        self.assertEqual(logout_resp.status_code, 302)
        self.assertTrue(logout_resp.headers.get("Location", "").endswith("/admin/login"))
        logout_resp.close()

        self.assertEqual(self.client.get("/api/admin/metrics").status_code, 401)
        after_logout_admin = self.client.get("/admin")
        self.assertEqual(after_logout_admin.status_code, 302)
        self.assertTrue(after_logout_admin.headers.get("Location", "").endswith("/admin/login"))
        after_logout_admin.close()

    def test_13_sandboxed_eight_client_race_back_to_back_and_real_state_untouched(self) -> None:
        # GET /demo/race renders 200 HTML
        race_page = self.client.get("/demo/race")
        self.assertEqual(race_page.status_code, 200)
        race_html = race_page.get_data(as_text=True)
        race_page.close()
        self.assertIn("One Seat. Eight Clients. One Winner.", race_html)
        self.assertIn("Simulate 8 Concurrent Clients", race_html)

        # Snapshot both the active test state file AND real data/cinema_state.json before running
        active_state_before = storage.STATE_FILE.read_bytes()
        real_state_before = (
            self._real_state_path.read_bytes() if self._real_state_path.exists() else None
        )

        # Run two back-to-back 8-client race simulations (second with adversarial body that must be ignored)
        for run_idx, payload in enumerate(
            [{}, {"showtime_id": "dune3-atmos-1915", "seat_ids": ["A1"]}],
            start=1,
        ):
            with self.subTest(run=run_idx):
                resp = self.client.post("/api/race-test", json=payload)
                self.assertEqual(resp.status_code, 200)
                report = resp.get_json()
                self.assertEqual(report["target_showtime_id"], "charge-4dx-2030")
                self.assertEqual(report["target_seat"], "F11")
                self.assertEqual(report["attempts"], 8)
                self.assertEqual(report["created"], 1)
                self.assertEqual(report["conflicts"], 7)
                self.assertEqual(report["other"], 0)
                self.assertEqual(report["unique_booking_records"], 1)
                self.assertIs(report["double_booking"], False)
                self.assertIs(report["passed"], True)
                self.assertTrue(report["sandbox_cleaned_up"])
                self.assertEqual(len(report["results"]), 8)

        # Also exercise authenticated /api/admin/metrics against the real data/cinema_state.json path directly
        storage.DATA_DIR = self._orig_data_dir
        storage.STATE_FILE = self._orig_state_file
        if self._real_state_path.exists():
            exact_before = self._real_state_path.read_bytes()
            login_resp = self.client.post(
                "/admin/login",
                json={"username": "1234", "password": "1234"},
            )
            self.assertEqual(login_resp.status_code, 200)
            metrics_resp = self.client.get("/api/admin/metrics")
            self.assertEqual(metrics_resp.status_code, 200)
            race_resp = self.client.post("/api/race-test", json={})
            self.assertEqual(race_resp.status_code, 200)
            self.assertIs(race_resp.get_json()["passed"], True)
            exact_after = self._real_state_path.read_bytes()
            self.assertEqual(
                exact_after,
                exact_before,
                "data/cinema_state.json was mutated by /api/admin/metrics or /api/race-test!",
            )

        # Restore tmp test storage pointers before tearDown and verify tmp state was also untouched
        storage.DATA_DIR = Path(self._tmpdir.name)
        storage.STATE_FILE = Path(self._tmpdir.name) / "cinema_state.json"
        self.assertEqual(storage.STATE_FILE.read_bytes(), active_state_before)
        current_real = (
            self._real_state_path.read_bytes() if self._real_state_path.exists() else None
        )
        self.assertEqual(current_real, real_state_before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
