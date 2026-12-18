import json
import os
import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import exodus


class ExodusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.src = exodus.make_demo(self.root / "input")
        self.out = self.root / "out"

    def tearDown(self):
        self.tmp.cleanup()

    def test_demo_scan_counts(self):
        r = exodus.scan(self.src, self.out)
        self.assertEqual(r["counts"]["contacts"], 2)
        self.assertEqual(r["counts"]["calendar"], 1)
        self.assertEqual(r["counts"]["messages"], 2)
        self.assertEqual(r["counts"]["health"], 2)
        self.assertEqual(r["counts"]["bookmarks"], 1)
        self.assertEqual(r["counts"]["passwords"], 1)
        self.assertEqual(r["counts"]["photos"], 2)
        self.assertEqual(r["heic_photos_needing_conversion"], 1)
        self.assertGreaterEqual(r["escape_readiness_percent"], 80)

    def test_outputs_and_no_secret_in_report(self):
        exodus.scan(self.src, self.out)
        for name in ("report.html", "report.json", "contacts.json",
                     "contacts.csv", "events.csv", "messages.jsonl",
                     "bookmarks.json", "health-summary.json",
                     "inventory.json", "MIGRATION-CHECKLIST.md",
                     "passwords-bitwarden.csv"):
            self.assertTrue((self.out / name).exists(), name)
        report = (self.out / "report.json").read_text()
        self.assertNotIn("correct-horse-battery", report)
        self.assertNotIn("correct-horse-battery",
                         (self.out / "report.html").read_text())
        bw = (self.out / "passwords-bitwarden.csv").read_text()
        self.assertIn("correct-horse-battery", bw)
        mode = stat.S_IMODE(os.stat(self.out / "passwords-bitwarden.csv").st_mode)
        self.assertEqual(mode, 0o600)
        msgs = [json.loads(l) for l in
                (self.out / "messages.jsonl").read_text().splitlines()]
        self.assertEqual(msgs[0]["text"], "Leaving the walled garden")
        self.assertTrue(msgs[0]["from_me"])
        self.assertTrue(msgs[0]["date"].startswith("2026-"))

    def test_zip_input_and_traversal_guard(self):
        zpath = self.root / "export.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("contacts.vcf",
                        "BEGIN:VCARD\nFN:Zip Person\n"
                        "EMAIL:zip@example.com\nEND:VCARD\n")
            zf.writestr("../evil.txt", "must never be written outside")
        r = exodus.scan(zpath, self.out)
        self.assertEqual(r["counts"]["contacts"], 1)
        self.assertFalse((self.root / "evil.txt").exists())

    def test_no_network_code(self):
        src = Path(exodus.__file__).read_text()
        for banned in ("urllib", "socket", "requests", "http.client"):
            self.assertNotIn(banned, src)

    def test_apple_date_nanoseconds(self):
        # 788918400 s after 2001-01-01 == 2025-12-31ish; ns form must match
        self.assertEqual(exodus._apple_date(788918400),
                         exodus._apple_date(788918400 * 10**9))


if __name__ == "__main__":
    unittest.main()
