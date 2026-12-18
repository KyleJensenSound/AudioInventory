"""Update checks against a fake GitHub server on this computer (no internet needed)."""
import hashlib
import http.server
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from inventory import updater  # noqa: E402

PAYLOAD = b"pretend installer " * 5000


class FakeGitHub(http.server.BaseHTTPRequestHandler):
    release: dict = {}
    payload = PAYLOAD

    def do_GET(self):
        if self.path == "/releases/latest":
            body, kind = json.dumps(self.release).encode(), "application/json"
        elif self.path.startswith("/download/"):
            body, kind = self.payload, "application/octet-stream"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class UpdaterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeGitHub)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.patches = [mock.patch.object(updater, "app_data_dir", lambda: self.dir)]
        for p in self.patches:
            p.start()
        FakeGitHub.payload = PAYLOAD
        FakeGitHub.release = self.release("9.9.9")

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def release(self, version, digest=True):
        assets = [{"name": f"AudioInventory-Setup-{version}-{a}.exe", "size": len(PAYLOAD),
                   "browser_download_url": f"{self.base}/download/{a}.exe",
                   "digest": "sha256:" + hashlib.sha256(PAYLOAD).hexdigest() if digest else None}
                  for a in ("x64", "arm64")]
        assets.append({"name": f"AudioInventory-{version}.dmg", "size": len(PAYLOAD),
                       "browser_download_url": f"{self.base}/download/mac.dmg"})
        return {"tag_name": f"v{version}", "body": "## Downloads\nnew things", "draft": False, "prerelease": False,
                "html_url": f"https://github.com/{updater.REPO}/releases/tag/v{version}", "assets": assets}

    def test_versions(self):
        self.assertTrue(updater.is_newer("v1.10.0", "1.9.9"))
        self.assertTrue(updater.is_newer("1.1.3", "1.1.2"))
        self.assertTrue(updater.is_newer("2", "1.9"))
        self.assertFalse(updater.is_newer("v1.1.2", "1.1.2"))
        self.assertFalse(updater.is_newer("1.1", "1.1.0"))
        self.assertFalse(updater.is_newer("1.0.9", "1.1.0"))
        self.assertFalse(updater.is_newer("nonsense", "1.0"))

    def test_check_frequency(self):
        now = 1_000_000_000
        self.assertTrue(updater.check_due({}, now))                           # default: every 30 days, never checked
        self.assertEqual(updater.frequency({}), "30days")
        self.assertFalse(updater.check_due({"update_check": "never"}, now))
        self.assertTrue(updater.check_due({"update_check": "launch", "update_last_check": now}, now))
        recent = {"update_check": "30days", "update_last_check": now - 29 * 86400}
        self.assertFalse(updater.check_due(recent, now))
        self.assertTrue(updater.check_due(dict(recent, update_last_check=now - 30 * 86400), now))
        self.assertTrue(updater.check_due(dict(recent, update_last_check=now + 86400), now))   # clock went back
        self.assertEqual(updater.frequency({"update_check": "weekly"}), "30days")      # unknown -> default

    def test_picks_the_installer_for_this_computer(self):
        names = ["AudioInventory-Setup-2.0.0-x64.exe", "AudioInventory-Setup-2.0.0-arm64.exe", "AudioInventory-2.0.0.dmg"]
        with mock.patch.object(updater, "IS_WIN", True), mock.patch.object(updater, "IS_MAC", False):
            with mock.patch.object(updater.sysconfig, "get_platform", lambda: "win-amd64"):
                self.assertEqual([n for n in names if updater.asset_wanted(n)], [names[0]])
            with mock.patch.object(updater.sysconfig, "get_platform", lambda: "win-arm64"):
                self.assertEqual([n for n in names if updater.asset_wanted(n)], [names[1]])
        with mock.patch.object(updater, "IS_WIN", False), mock.patch.object(updater, "IS_MAC", True):
            self.assertEqual([n for n in names if updater.asset_wanted(n)], [names[2]])

    def test_picks_the_linux_package(self):
        names = ["audioinventory_2.0.0_amd64.deb", "audioinventory_2.0.0_arm64.deb",
                 "audioinventory-2.0.0-1-x86_64.pkg.tar.zst", "AudioInventory-2.0.0.dmg"]
        with mock.patch.object(updater, "IS_WIN", False), mock.patch.object(updater, "IS_MAC", False), \
                mock.patch.object(updater.sys, "platform", "linux"):
            for kind, machine, want in (("deb", "x86_64", 0), ("deb", "aarch64", 1), ("arch", "x86_64", 2)):
                with mock.patch.object(updater, "linux_package_kind", lambda k=kind: k), \
                        mock.patch.object(updater.platform, "machine", lambda m=machine: m):
                    self.assertEqual([n for n in names if updater.asset_wanted(n)], [names[want]], (kind, machine))
            with mock.patch.object(updater, "linux_package_kind", lambda: "arch"):
                self.assertIn("pacman -U", updater.linux_install_hint(names[2]))

    def test_check_and_download(self):
        cfg = {}
        with mock.patch.object(updater, "IS_WIN", True), mock.patch.object(updater, "IS_MAC", False), \
                mock.patch.object(updater.sysconfig, "get_platform", lambda: "win-amd64"):
            rel = updater.check(cfg, self.base + "/releases/latest", now=123)
        self.assertEqual(cfg["update_last_check"], 123)
        self.assertEqual(rel["version"], "9.9.9")
        self.assertEqual(rel["asset"]["name"], "AudioInventory-Setup-9.9.9-x64.exe")
        seen = []
        path = updater.download(rel, lambda d, t: seen.append((d, t)))
        with open(path, "rb") as f:
            self.assertEqual(f.read(), PAYLOAD)
        self.assertEqual(seen[-1], (len(PAYLOAD), len(PAYLOAD)))
        # automatic updates: remembered for the next start, forgotten once it's no longer newer
        updater.set_pending(cfg, rel["version"], path)
        self.assertEqual(updater.pending(cfg)["path"], path)
        updater.set_pending(cfg, updater.__version__, path)
        self.assertIsNone(updater.pending(cfg))
        self.assertNotIn("update_pending", cfg)
        updater.clean_downloads()
        self.assertEqual(os.listdir(updater.updates_dir()), [])

    def test_release_notes_for_the_window(self):
        body = "Initial Release\r\n\r\n## Downloads\r\n\r\n| Computer | File |\r\n|---|---|\r\n| **Mac** | `x.dmg` |"
        self.assertEqual(updater.readable_notes(body), "Initial Release")
        self.assertEqual(updater.readable_notes("## What's new\n* **Faster** search\n- `CSV` fix"),
                         "What's new\n• Faster search\n• CSV fix")
        self.assertEqual(updater.readable_notes("## Downloads\n| a | b |"), "")

    def test_no_update_when_current(self):
        FakeGitHub.release = self.release(updater.__version__)
        self.assertIsNone(updater.check({}, self.base + "/releases/latest"))

    def test_corrupt_download_is_rejected(self):
        with mock.patch.object(updater, "IS_WIN", True), mock.patch.object(updater, "IS_MAC", False), \
                mock.patch.object(updater.sysconfig, "get_platform", lambda: "win-amd64"):
            rel = updater.latest_release(self.base + "/releases/latest")
        FakeGitHub.payload = b"X" + PAYLOAD[1:]                    # same size, different bytes
        with self.assertRaises(updater.UpdateError):
            updater.download(rel)
        FakeGitHub.payload = PAYLOAD[:1000]                       # cut short
        with self.assertRaises(updater.UpdateError):
            updater.download(rel)
        self.assertEqual(os.listdir(updater.updates_dir()), [])  # nothing half-downloaded left behind

    def test_unreachable(self):
        with self.assertRaises(updater.UpdateError):
            updater.latest_release("http://127.0.0.1:9/releases/latest")

    def test_backup_before_update(self):
        db = os.path.join(self.dir, "inventory.db")
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE t (x)")
        con.execute("INSERT INTO t VALUES (42)")
        con.commit()
        con.close()
        copy = updater.backup_database(db, "9.9.9")
        self.assertIn("inventory-before-9.9.9-", os.path.basename(copy))
        self.assertEqual(sqlite3.connect(copy).execute("SELECT x FROM t").fetchone(), (42,))

    def test_install_pending_at_launch(self):
        saved = []
        path = os.path.join(self.dir, "setup.exe")
        open(path, "wb").close()
        cfg = {"auto_update": True, "update_pending": {"version": "9.9.9", "path": path}}
        # from the source files (not the installed app) nothing is installed
        self.assertFalse(updater.install_pending_at_launch(dict(cfg), None, saved.append))
        with mock.patch.object(updater, "can_install", lambda: True), \
                mock.patch.object(updater, "start_install", lambda p: "installing") as _:
            self.assertFalse(updater.install_pending_at_launch(dict(cfg, auto_update=False), None, saved.append))
            c = dict(cfg)
            self.assertTrue(updater.install_pending_at_launch(c, None, saved.append))
            self.assertNotIn("update_pending", c)
            self.assertEqual(c["update_installed_from"], updater.__version__)


if __name__ == "__main__":
    unittest.main()
