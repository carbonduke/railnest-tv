#!/usr/bin/env python3
"""Configure Railnest Home over an explicitly selected ADB connection; no package disabling."""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

APP = "com.carbonduke.railnesttv"
ACTIVITY = APP + "/app.orchard.tv.MainActivity"
GUARD = APP + "/app.orchard.tv.guard.HomeGuardService"
HOME_INTENT = ["-a", "android.intent.action.MAIN", "-c", "android.intent.category.HOME"]
SERVICE_LIST = "enabled_accessibility_services"
COMPONENT = re.compile(r"^[A-Za-z0-9_.$]+/[A-Za-z0-9_.$]+$")


class HomeError(RuntimeError):
    pass


def normalized(component):
    package, activity = component.split("/", 1)
    return package + "/" + (package + activity if activity.startswith(".") else activity)


def entries(raw):
    return [s for s in raw.split(":") if s and s != "null"]


def is_guard(value):
    return bool(COMPONENT.fullmatch(value)) and normalized(value) == GUARD


def has_guard(raw):
    return any(is_guard(s) for s in entries(raw))


def component_from(output):
    # Never mistake the resolver, setup wizard or Settings fallback for a restorable Home.
    found = [s.strip() for s in output.splitlines() if COMPONENT.fullmatch(s.strip())]
    return normalized(found[-1]) if found else None


def restorable(component):
    return component and component.split("/")[0] not in {
        "android", "com.google.android.tungsten.setupwraith",
    } and not any(s in component for s in ("FallbackHome", "ResolverActivity", "RecoveryActivity"))


class Adb:
    def __init__(self, serial, binary="adb"):
        self.serial, self.binary = serial, binary

    def shell(self, *args):
        # adb shell joins its arguments before sending them to the remote shell.
        # Quote each value for that shell; never interpolate a device-supplied component as code.
        try:
            result = subprocess.run(
                [self.binary, "-s", self.serial, "shell", shlex.join(args)],
                text=True, capture_output=True, timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise HomeError(str(exc)) from exc
        output = (result.stdout + result.stderr).strip()
        if result.returncode or re.search(r"(?im)^(?:error|failure|exception|securityexception)\b", output):
            raise HomeError(output or "ADB command failed")
        return output

    def get(self, key):
        return self.shell("settings", "--user", "0", "get", "secure", key)

    def put(self, key, value):
        if value == "null":
            self.shell("settings", "--user", "0", "delete", "secure", key)
        else:
            self.shell("settings", "--user", "0", "put", "secure", key, value)

    def home(self):
        return component_from(self.shell("cmd", "package", "resolve-activity", "--brief", "--user", "0", *HOME_INTENT))

    def set_home(self, component):
        if not COMPONENT.fullmatch(component):
            raise HomeError("Invalid Home component")
        result = self.shell("cmd", "package", "set-home-activity", "--user", "0", component)
        if not re.search(r"(?m)^Success\s*$", result):
            raise HomeError("set-home-activity did not report Success: " + result)
        if self.home() != normalized(component):
            raise HomeError("The firmware did not make the requested activity Home")

    def check(self):
        if self.shell("am", "get-current-user") != "0":
            raise HomeError("Only the primary TV user (0) is supported; no settings changed")
        sdk = self.shell("getprop", "ro.build.version.sdk")
        if not sdk.isdigit() or int(sdk) < 26:
            raise HomeError("Railnest requires Android SDK 26 or later")
        fingerprint = self.shell("getprop", "ro.build.fingerprint")
        if not fingerprint:
            raise HomeError("Cannot identify this firmware")
        return fingerprint

    def start(self):
        if not self.shell("pm", "path", "--user", "0", APP).startswith("package:"):
            raise HomeError("Install Railnest TV before configuring Home")
        result = self.shell("am", "start", "--user", "0", "-W", "-n", ACTIVITY)
        if not re.search(r"(?m)^Status:\s*ok\s*$", result):
            raise HomeError("Railnest did not start; no Home settings changed: " + result)


def save(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    with temp.open("w", encoding="utf-8") as out:
        json.dump(state, out, ensure_ascii=False, indent=2)
        out.write("\n")
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, path)


def restore(adb, path, state):
    if state.get("version") != 1 or state.get("app") != APP:
        raise HomeError("Unsupported recovery record")
    if state.get("serial") != adb.serial or state.get("fingerprint") != adb.check():
        raise HomeError("Recovery record belongs to another connection or firmware; no changes made")
    if state.get("phase") == "restored":
        return
    if state["mode"] == "default":
        current = adb.home()
        previous = state["previous_home"]
        if not restorable(previous):
            raise HomeError("Recovery record has no restorable Home")
        if current == ACTIVITY and previous != ACTIVITY:
            adb.set_home(previous)
        elif not restorable(current):
            # A rejected preference can fall through to the chooser or setup wizard. It is not
            # a newer usable Home choice, and leaving it there would defeat this recovery.
            adb.set_home(previous)
        elif current != previous:
            raise HomeError("Home changed since setup; refusing to overwrite a newer choice")
    elif state["mode"] == "guard":
        current = adb.get(SERVICE_LIST)
        if not state["guard_before"]:
            # Remove only the service this tool added, keeping services enabled afterwards.
            remaining = [s for s in entries(current) if not is_guard(s)]
            if has_guard(current):
                restored_list = ":".join(remaining)
                if not remaining and not entries(state["services_before"]):
                    restored_list = state["services_before"]
                adb.put(SERVICE_LIST, restored_list)
            # Do not turn accessibility off while another service is enabled.
            if not remaining and adb.get("accessibility_enabled") == "1":
                adb.put("accessibility_enabled", state["accessibility_before"])
            if has_guard(adb.get(SERVICE_LIST)):
                raise HomeError("The guard was re-enabled; recovery is incomplete")
    else:
        raise HomeError("Unsupported recovery mode")
    state["phase"] = "restored"
    save(path, state)


def configure(adb, mode, path):
    if path.exists():
        raise HomeError("Recovery file already exists; restore it or use a new file")
    fingerprint = adb.check()
    previous = adb.home()
    if mode == "default" and not restorable(previous):
        raise HomeError("Choose a working original Home first so it can be restored")
    if mode == "default":
        claimants = adb.shell("cmd", "package", "query-activities", "--brief", "--user", "0", *HOME_INTENT)
        if ACTIVITY not in [normalized(s.strip()) for s in claimants.splitlines() if COMPONENT.fullmatch(s.strip())]:
            raise HomeError("Railnest is not a HOME candidate; use a standard build or guard mode")
    services = adb.get(SERVICE_LIST)
    accessibility = adb.get("accessibility_enabled")
    if mode == "guard":
        # The new tool deliberately does not grant the old installer's automatic-revival permission.
        # If it is already present, an older install can undo a restore by re-enabling itself.
        package = adb.shell("dumpsys", "package", APP)
        if re.search(r"android\.permission\.WRITE_SECURE_SETTINGS:\s*granted=true", package):
            raise HomeError("Existing automatic recovery permission detected. Use the original setup's recovery procedure before using this tool")
    adb.start()
    state = dict(version=1, app=APP, serial=adb.serial, fingerprint=fingerprint,
                 mode=mode, phase="prepared", previous_home=previous,
                 services_before=services, guard_before=has_guard(services), accessibility_before=accessibility)
    save(path, state)  # Must survive interruption before any settings write.
    try:
        if mode == "default":
            adb.set_home(ACTIVITY)
        else:
            latest = adb.get(SERVICE_LIST)
            if not has_guard(latest):
                adb.put(SERVICE_LIST, ":".join(entries(latest) + [GUARD]))
            adb.put("accessibility_enabled", "1")
            if not has_guard(adb.get(SERVICE_LIST)) or adb.get("accessibility_enabled") != "1":
                raise HomeError("The firmware did not keep the accessibility setting")
        state["phase"] = "configured"
        save(path, state)
    except (HomeError, OSError) as exc:
        try:
            restore(adb, path, state)
        except (HomeError, OSError) as rollback:
            raise HomeError(f"{exc}\nRecovery incomplete: {rollback}\nKeep {path} and reconnect to run restore") from exc
        raise HomeError(f"{exc}\nPrevious settings restored") from exc
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True, help="Exact adb devices serial (including the wireless connection port)")
    parser.add_argument("--adb", default="adb", help="ADB binary path")
    parser.add_argument("action", choices=["status", "default", "guard", "restore"])
    parser.add_argument("--state", type=Path, help="Private recovery JSON, e.g. local/rocktec-home.json")
    args = parser.parse_args()
    if args.action != "status" and args.state is None:
        parser.error("--state is required for changes and recovery")
    adb = Adb(args.serial, args.adb)
    try:
        if args.action == "status":
            adb.check()
            print(json.dumps({"home": adb.home(), "guard_listed": has_guard(adb.get(SERVICE_LIST)),
                              "accessibility_enabled": adb.get("accessibility_enabled"),
                              "note": "Settings only: listed does not mean bound. Check the app's Home Guard status and physical remote."}, indent=2))
        elif args.action == "restore":
            restore(adb, args.state, json.loads(args.state.read_text(encoding="utf-8")))
            print("Recorded changes restored. Verify the physical Home button.")
        else:
            configure(adb, args.action, args.state)
            print("Settings saved. No system packages were disabled. Recovery record: " + str(args.state))
            print("Verify Home on the physical remote, restart, and wake separately; this command does not certify those behaviours.")
        return 0
    except (HomeError, OSError, ValueError, KeyError, TypeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
