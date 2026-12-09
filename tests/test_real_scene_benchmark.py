import http.server
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


class _RealSceneHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/scene-ad-bleed":
            body = (
                "<html><head><meta name='viewport' content='width=device-width'>"
                "<script src='/wp-content/themes/roofer/main.js'></script>"
                "<script>gtag('config', 'AW-987654321'); fbq('init', '123456');</script></head>"
                "<body><h1>Apex Roof Craft</h1>"
                "<a href='/contact'>Contact Us</a>"
                "</body></html>"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/contact":
            body = (
                "<html><body>"
                "<a href='mailto:estimates@apexroof-craft.com'>Email Us</a>"
                "<a href='tel:+15125550199'>Call Now</a>"
                "<a href='https://instagram.com/apexroofcraft'>IG</a>"
                "</body></html>"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/scene-placeholder":
            body = (
                "<html><head><meta name='viewport' content='width=device-width'></head>"
                "<body><form><input placeholder='alex@company.com' /></form>"
                "<span>Demo: user@example.com</span>"
                "<a href='https://calendly.com/oakland-plumbing'>Book</a>"
                "<a href='https://wa.me/15125550177'>WhatsApp</a>"
                "<a href='/about'>About</a>"
                "</body></html>"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/about":
            body = (
                "<html><body>"
                "<a href='mailto:hello@oakland-plumbing.org'>Real Email</a>"
                "<a href='https://linkedin.com/company/oakland-plumbing'>LinkedIn</a>"
                "</body></html>"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        return


class TestRealSceneBenchmark(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _RealSceneHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_deep_crawl_filters_placeholders_and_detects_ads_socials(self):
        import audit_sites

        res1 = audit_sites.audit_url(f"http://127.0.0.1:{self.port}/scene-ad-bleed", timeout=5, deep=True)
        self.assertEqual(res1["cms"], "WordPress")
        self.assertTrue(res1["has_paid_ads"])
        self.assertIn("Google Ads", res1["ads_pixels"])
        self.assertIn("Meta Pixel", res1["ads_pixels"])
        self.assertIn("estimates@apexroof-craft.com", res1["emails"])
        self.assertIn("+15125550199", res1["phones"])
        self.assertEqual(res1["socials"].get("instagram"), "https://instagram.com/apexroofcraft")
        self.assertFalse(res1["has_form"])
        self.assertFalse(res1["has_whatsapp"])

        res2 = audit_sites.audit_url(f"http://127.0.0.1:{self.port}/scene-placeholder", timeout=5, deep=True)
        self.assertNotIn("alex@company.com", res2["emails"])
        self.assertNotIn("user@example.com", res2["emails"])
        self.assertIn("hello@oakland-plumbing.org", res2["emails"])
        self.assertTrue(res2["has_whatsapp"])
        self.assertIn("Calendly", res2["booking_tools"])
        self.assertEqual(res2["socials"].get("linkedin"), "https://linkedin.com/company/oakland-plumbing")

    def test_deterministic_scorer_and_profile_filtering(self):
        import audit_sites
        import scorer

        res1 = audit_sites.audit_url(f"http://127.0.0.1:{self.port}/scene-ad-bleed", timeout=5, deep=True)
        candidate = {
            "company": "Apex Roof Craft",
            "industry": "Roofing",
            "country": "United States",
            "state": "Texas",
            "city": "Austin",
            "address": "100 Main St, Austin, TX",
            "rating": 4.9,
            "review_count": "210 (Google)",
            "review_source_url": "https://maps.google.com/?q=apex-roof",
            "website": f"http://127.0.0.1:{self.port}/scene-ad-bleed",
            "phone": "+1 512-555-0199",
            "email": res1["emails"][0],
            "owner": "Chris Taylor",
            "role": "Owner",
            "profile_url": "https://instagram.com/apexroofcraft",
            "activity_evidence": "4.9 stars (210 reviews); active Google & Meta ads",
        }
        enriched = scorer.enrich_candidate(candidate, res1)
        self.assertGreaterEqual(enriched["score"], 85)
        self.assertIn("Google Ads", enriched["recommended_service"] + enriched["commercial_opportunity"])
        self.assertTrue(scorer.passes_profile(enriched, "ad-bleed")[0])
        self.assertTrue(scorer.passes_profile(enriched, "no-whatsapp")[0])
        self.assertFalse(scorer.passes_profile(enriched, "no-website")[0])

    def test_unified_cli_status_and_end_to_end_run(self):
        status_proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "leadforge.py"), "status", "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(status_proc.returncode, 0, status_proc.stderr)
        status_data = json.loads(status_proc.stdout)
        self.assertTrue(status_data["ok"])
        self.assertTrue(status_data["schema_valid"])

        candidates = [
            {
                "company": "Apex Roof Craft",
                "industry": "Roofing",
                "country": "United States",
                "state": "Texas",
                "city": "Austin",
                "address": "100 Main St, Austin, TX",
                "rating": 4.9,
                "review_count": "210 (Google)",
                "review_source_url": "https://maps.google.com/?q=apex-roof",
                "website": f"http://127.0.0.1:{self.port}/scene-ad-bleed",
                "phone": "+1 512-555-0199",
                "owner": "Chris Taylor",
                "role": "Owner",
                "activity_evidence": "4.9 stars (210 reviews)",
            },
            {
                "company": "Oakland WhatsApp Plumbing",
                "industry": "Plumbing",
                "country": "United States",
                "state": "Texas",
                "city": "Austin",
                "address": "200 Oak Ave, Austin, TX",
                "rating": 4.8,
                "review_count": "120 (Google)",
                "review_source_url": "https://maps.google.com/?q=oakland-plumbing",
                "website": f"http://127.0.0.1:{self.port}/scene-placeholder",
                "phone": "+1 512-555-0177",
                "owner": "Dana Reed",
                "role": "Founder",
                "activity_evidence": "4.8 stars (120 reviews)",
            },
            {
                "company": "Hill Country Electric Co",
                "industry": "Electrical",
                "country": "United States",
                "state": "Texas",
                "city": "Austin",
                "address": "300 Cedar Rd, Austin, TX",
                "rating": 4.8,
                "review_count": "95 (Google)",
                "review_source_url": "https://maps.google.com/?q=hill-country",
                "website": "https://www.facebook.com/hillcountry-electric",
                "phone": "+1 512-555-0166",
                "email": "dispatch@hillcountryelectric-acme.com",
                "owner": "Morgan Lee",
                "role": "Managing Director",
                "profile_url": "https://www.facebook.com/hillcountry-electric",
                "activity_evidence": "4.8 stars (95 reviews); Facebook-only presence",
            },
        ]

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            target = tmp_path / "LeadForge_Pipeline.csv"
            cand_file = tmp_path / "candidates.json"
            cand_file.write_text(json.dumps(candidates), encoding="utf-8")

            init_proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "leadforge.py"), "init", "--out", str(target)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(init_proc.returncode, 0, init_proc.stderr)

            run_proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "leadforge.py"),
                    "run",
                    "--target",
                    str(target),
                    "--candidates",
                    str(cand_file),
                    "--audit",
                    "--profile",
                    "no-whatsapp",
                    "--rep",
                    "Sam",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(run_proc.returncode, 0, f"STDOUT:\n{run_proc.stdout}\nSTDERR:\n{run_proc.stderr}")

            import source_connector

            meta = source_connector.inspect_csv(str(target))
            # Scene 2 (Oakland WhatsApp Plumbing) must be filtered out because wa=True!
            self.assertEqual(meta["row_count"], 2)
            self.assertIn("apexroofcraft", meta["existing_names"])
            self.assertIn("hillcountryelectricco", meta["existing_names"])
            self.assertNotIn("oaklandwhatsappplumbing", meta["existing_names"])

    def test_cli_demo_showcase(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "leadforge.py"), "demo"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("LEADFORGE", proc.stdout.upper())
        self.assertIn("Google Ads", proc.stdout)
        self.assertIn("VERIFY PASSED", proc.stdout)


if __name__ == "__main__":
    unittest.main()
