import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("home", Path(__file__).resolve().parents[1] / "home.py")
home = importlib.util.module_from_spec(spec)
spec.loader.exec_module(home)


class FakeAdb:
    serial = "test-tv:5555"

    def __init__(self):
        self.owner = "com.google.android.apps.tv.launcherx/com.google.android.apps.tv.launcherx.MainActivity"
        self.settings = {home.SERVICE_LIST: "reader.app/.Reader", "accessibility_enabled": "1"}
        self.started = False
        self.started_ok = True
        self.permission = False
        self.candidate = True
        self.fail_set = False
        self.fingerprint = "test-firmware"
        self.commands = []

    def check(self):
        return self.fingerprint

    def home(self):
        return self.owner

    def set_home(self, component):
        self.owner = component
        if self.fail_set:
            self.fail_set = False
            raise home.HomeError("Connection failed after writing Home")

    def get(self, key):
        return self.settings[key]

    def put(self, key, value):
        self.commands.append((key, value))
        self.settings[key] = value

    def start(self):
        if not self.started_ok:
            raise home.HomeError("Cannot start")
        self.started = True

    def shell(self, *args):
        self.commands.append(args)
        if args[:3] == ("cmd", "package", "query-activities"):
            return home.ACTIVITY if self.candidate else ""
        if args[:2] == ("dumpsys", "package"):
            return "android.permission.WRITE_SECURE_SETTINGS: granted=" + str(self.permission).lower()
        raise AssertionError(args)


class HomeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "state.json"
        self.adb = FakeAdb()

    def test_default_and_restore(self):
        previous = self.adb.owner
        state = home.configure(self.adb, "default", self.path)
        self.assertTrue(self.adb.started)
        self.assertEqual(home.ACTIVITY, self.adb.owner)
        home.restore(self.adb, self.path, state)
        self.assertEqual(previous, self.adb.owner)
        self.assertEqual("restored", json.loads(self.path.read_text())["phase"])

    def test_failed_handover_rolls_back(self):
        previous = self.adb.owner
        self.adb.fail_set = True
        with self.assertRaisesRegex(home.HomeError, "Previous settings restored"):
            home.configure(self.adb, "default", self.path)
        self.assertEqual(previous, self.adb.owner)

    def test_recovery_rescues_setup_wizard_fallback(self):
        previous = self.adb.owner
        state = home.configure(self.adb, "default", self.path)
        self.adb.owner = "com.google.android.tungsten.setupwraith/a.RecoveryActivity"
        home.restore(self.adb, self.path, state)
        self.assertEqual(previous, self.adb.owner)

    def test_record_is_on_disk_before_home_is_changed(self):
        set_home = self.adb.set_home
        def checked(component):
            state = json.loads(self.path.read_text())
            self.assertEqual("prepared", state["phase"])
            self.assertEqual(self.adb.owner, state["previous_home"])
            set_home(component)
        self.adb.set_home = checked
        home.configure(self.adb, "default", self.path)

    def test_failure_after_guard_write_recovers_only_our_entry(self):
        put = self.adb.put
        failed = False
        def interrupted(key, value):
            nonlocal failed
            put(key, value)
            if key == home.SERVICE_LIST and not failed:
                failed = True
                raise home.HomeError("Lost acknowledgement")
        self.adb.put = interrupted
        with self.assertRaisesRegex(home.HomeError, "Previous settings restored"):
            home.configure(self.adb, "guard", self.path)
        self.assertEqual("reader.app/.Reader", self.adb.get(home.SERVICE_LIST))

    def test_start_failure_never_writes_settings(self):
        self.adb.started_ok = False
        previous = self.adb.owner
        with self.assertRaises(home.HomeError):
            home.configure(self.adb, "default", self.path)
        self.assertEqual(previous, self.adb.owner)
        self.assertFalse(self.path.exists())

    def test_guard_preserves_existing_and_new_services(self):
        state = home.configure(self.adb, "guard", self.path)
        self.assertTrue(home.has_guard(self.adb.get(home.SERVICE_LIST)))
        self.adb.settings[home.SERVICE_LIST] += ":another.app/.Service"
        home.restore(self.adb, self.path, state)
        self.assertEqual("reader.app/.Reader:another.app/.Service", self.adb.get(home.SERVICE_LIST))
        self.assertEqual("1", self.adb.get("accessibility_enabled"))

    def test_restore_null_settings(self):
        self.adb.settings = {home.SERVICE_LIST: "null", "accessibility_enabled": "null"}
        state = home.configure(self.adb, "guard", self.path)
        home.restore(self.adb, self.path, state)
        self.assertEqual({home.SERVICE_LIST: "null", "accessibility_enabled": "null"}, self.adb.settings)

    def test_preexisting_guard_is_kept(self):
        self.adb.settings[home.SERVICE_LIST] += ":" + home.GUARD
        before = dict(self.adb.settings)
        state = home.configure(self.adb, "guard", self.path)
        home.restore(self.adb, self.path, state)
        self.assertEqual(before, self.adb.settings)

    def test_never_overwrites_a_new_default(self):
        state = home.configure(self.adb, "default", self.path)
        self.adb.owner = "third.party/third.party.Home"
        with self.assertRaisesRegex(home.HomeError, "newer choice"):
            home.restore(self.adb, self.path, state)
        self.assertEqual("third.party/third.party.Home", self.adb.owner)

    def test_wrong_device_or_updated_firmware_refuses_restore(self):
        state = home.configure(self.adb, "default", self.path)
        self.adb.fingerprint = "other-firmware"
        with self.assertRaisesRegex(home.HomeError, "another connection or firmware"):
            home.restore(self.adb, self.path, state)
        self.assertEqual(home.ACTIVITY, self.adb.owner)

    def test_existing_record_cannot_be_overwritten(self):
        self.path.write_text("existing recovery record")
        with self.assertRaisesRegex(home.HomeError, "already exists"):
            home.configure(self.adb, "guard", self.path)
        self.assertEqual("existing recovery record", self.path.read_text())

    def test_guard_build_cannot_be_set_as_home(self):
        self.adb.candidate = False
        with self.assertRaisesRegex(home.HomeError, "not a HOME candidate"):
            home.configure(self.adb, "default", self.path)
        self.assertFalse(self.path.exists())

    def test_chooser_and_setup_wizard_are_not_recovery_targets(self):
        for component in ["android/android.ResolverActivity", "com.google.android.tungsten.setupwraith/a.Home", "settings/settings.FallbackHome", None]:
            self.adb.owner = component
            with self.assertRaises(home.HomeError):
                home.configure(self.adb, "default", self.path)

    def test_legacy_auto_reenable_permission_needs_its_own_restore(self):
        self.adb.permission = True
        with self.assertRaisesRegex(home.HomeError, "automatic recovery permission"):
            home.configure(self.adb, "guard", self.path)
        self.assertFalse(self.path.exists())

    def test_serial_is_always_explicit_and_shell_values_are_quoted(self):
        with patch.object(home.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = "ok"
            run.return_value.stderr = ""
            home.Adb("specific-device").shell("settings", "put", "secure", "key", "a; echo injected")
            command = run.call_args.args[0]
            self.assertEqual(["adb", "-s", "specific-device", "shell"], command[:4])
            self.assertIn("'a; echo injected'", command[4])

    def test_shell_failure_text_is_not_success(self):
        with patch.object(home.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = "SecurityException: denied"
            run.return_value.stderr = ""
            with self.assertRaises(home.HomeError):
                home.Adb("specific-device").shell("cmd", "package", "set-home-activity")

    def test_guard_component_uses_application_id_and_full_class_name(self):
        self.assertFalse(home.has_guard(home.APP + "/.guard.HomeGuardService"))
        self.assertTrue(home.has_guard(home.GUARD))


if __name__ == "__main__":
    unittest.main()
