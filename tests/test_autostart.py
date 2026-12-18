"""Start-at-log-in entries for Linux, Mac and Windows (each simulated in a temporary home folder)."""
import os
import plistlib
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from inventory import autostart  # noqa: E402


class AutostartTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.env = mock.patch.dict(os.environ, {"HOME": self.home, "XDG_CONFIG_HOME": os.path.join(self.home, ".config")})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.home, ignore_errors=True)

    def platform(self, win=False, mac=False):
        return mock.patch.multiple(autostart, IS_WIN=win, IS_MAC=mac)

    def test_linux_desktop_entry(self):
        with self.platform():
            self.assertEqual(autostart.status(), {"enabled": False, "minimized": False})
            autostart.enable(minimized=True)
            self.assertEqual(autostart.status(), {"enabled": True, "minimized": True})
            with open(autostart.linux_desktop_path(), encoding="utf-8") as f:
                text = f.read()
            self.assertIn("Exec=", text)
            self.assertIn("--minimized", text)
            self.assertIn("AudioInventory.py", text)          # from the source files: python + the script
            autostart.set_enabled(True, minimized=False)
            self.assertEqual(autostart.status(), {"enabled": True, "minimized": False})
            autostart.disable()
            self.assertFalse(os.path.exists(autostart.linux_desktop_path()))
            autostart.disable()                                 # already off: no error
            # an entry the user switched off in their desktop's settings counts as off
            autostart.enable()
            with open(autostart.linux_desktop_path(), "a", encoding="utf-8") as f:
                f.write("Hidden=true\n")
            self.assertFalse(autostart.status()["enabled"])

    def test_desktop_exec_quoting(self):
        self.assertEqual(autostart._desktop_quote("/usr/bin/audioinventory"), "/usr/bin/audioinventory")
        self.assertEqual(autostart._desktop_quote("/home/a b/x.py"), '"/home/a b/x.py"')
        self.assertEqual(autostart._desktop_quote("50%"), "50%%")
        self.assertEqual(autostart._desktop_quote('a"$b'), '"a\\"\\$b"')

    def test_mac_launch_agent(self):
        bundle = os.path.join(self.home, "Applications", "Audio Inventory.app")
        exe = os.path.join(bundle, "Contents", "MacOS", "AudioInventory")
        with self.platform(mac=True), mock.patch.object(autostart, "FROZEN", True), \
                mock.patch.object(autostart.sys, "executable", exe):
            autostart.enable(minimized=True)
            with open(autostart.mac_plist_path(), "rb") as f:
                plist = plistlib.load(f)
            self.assertEqual(plist["Label"], autostart.MAC_LABEL)
            self.assertTrue(plist["RunAtLoad"])
            self.assertEqual(plist["ProgramArguments"], ["/usr/bin/open", "-a", bundle, "--args", "--minimized"])
            self.assertEqual(autostart.status(), {"enabled": True, "minimized": True})
            autostart.disable()
            self.assertEqual(autostart.status()["enabled"], False)

    def test_windows_run_key(self):
        store = {}

        class Key:
            def __init__(self, path):
                self.path = path

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def open_key(root, path, *a):
            if path not in store:
                raise FileNotFoundError(path)
            return Key(path)

        def create_key(root, path):
            store.setdefault(path, {})
            return Key(path)

        def query(key, name):
            if name not in store[key.path]:
                raise FileNotFoundError(name)
            return store[key.path][name], 1

        def delete(key, name):
            if name not in store[key.path]:
                raise FileNotFoundError(name)
            del store[key.path][name]

        fake = types.SimpleNamespace(
            HKEY_CURRENT_USER="HKCU", KEY_SET_VALUE=2, REG_SZ=1, OpenKey=open_key, CreateKey=create_key,
            QueryValueEx=query, SetValueEx=lambda k, n, _r, _t, v: store[k.path].__setitem__(n, v),
            DeleteValue=delete)
        exe = r"C:\Program Files\Audio Inventory\AudioInventory.exe"
        with self.platform(win=True), mock.patch.dict(sys.modules, {"winreg": fake}), \
                mock.patch.object(autostart, "FROZEN", True), mock.patch.object(autostart.sys, "executable", exe):
            self.assertFalse(autostart.status()["enabled"])
            autostart.enable(minimized=True)
            self.assertEqual(store[autostart.RUN_KEY][autostart.VALUE_NAME], f'"{exe}" --minimized')
            self.assertEqual(autostart.status(), {"enabled": True, "minimized": True})
            autostart.disable()
            self.assertNotIn(autostart.VALUE_NAME, store[autostart.RUN_KEY])
            autostart.disable()


if __name__ == "__main__":
    unittest.main()
