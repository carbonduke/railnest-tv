# Default Home and Home Guard

Railnest has two independent mechanisms: Android can resolve HOME to the standard build, or its
existing accessibility service can redirect the original launcher's home screen. A saved Home role,
a resolved HOME activity, a listed accessibility service and a bound service are different states.
None alone certifies the physical remote, reboot or standby behaviour.

Desktop settings now shows system Home status and Home Guard status separately. Home Guard's
`Enabled; waiting for service` means it is in Android's list but has not bound. Open the guard row
to enable it in Accessibility. The app does not silently grant permissions or disable system apps.
To undo manual setup, turn the guard off first, then select the original Home through system settings.

## Target device for this change

- Owner-reported device: **RockTec RT-G2 Next**, Google TV / Android TV 14 (expected SDK 34).
- Firmware fingerprint, ABI, actual remote key codes and network connection: **not yet collected**.
- Installation, physical Home, reboot and wake: **not yet verified on this device**.
- No RockTec-specific model matching or key remapping is introduced. Do not infer key codes from
  Xiaomi stick reports or treat historical Aerial device notes as tests of this hardware.

## First installation

Use a signed Railnest release for ordinary use. The `Home setup checks` CI artifact is a release-mode
**test build signed with the runner's debug key**, not the project's release key. It is suitable for a
fresh test installation; it cannot be assumed to update a published release, or be updated by a future
runner's build. Do not uninstall an existing installation to work around a signature error without
backing up its settings and getting the owner's agreement.

1. Enable debugging on the specified TV and accept its authorization prompt. Use Android's wireless
   pairing and connection ports if provided; do not assume port 5555. Run `adb devices -l`.
2. Check `adb -s SERIAL shell getprop ro.build.version.sdk` and
   `adb -s SERIAL shell getprop ro.product.cpu.abilist`. Railnest requires SDK 26+ and ARM v7a/v8a.
3. For the Android TV 14 test artifact, select the `standard` folder. Install its matching APK and
   dex metadata together: `adb -s SERIAL install-multiple -r railnest-tv.apk railnest-tv.dm`.
   The artifact's `.dm` is for Android 12+ only. Do not mix it with another APK or version.
4. Open Railnest from the original app list. Confirm apps, network/settings entry points and screensaver.
5. Try Desktop settings → Set Railnest TV as default Home. Test the actual remote before enabling a guard.

`SERIAL` means the exact identifier from `adb devices -l`, including the connection port if wireless.

## Optional computer configuration (Python 3, stock adb)

All commands explicitly select one connection and operate on Android user 0 only. `status` reads
settings; it never installs, disables packages or changes the TV. Store recovery files under ignored
`local/`; they contain the connection identifier and firmware fingerprint and should not be published.

```bash
python3 tools/home.py --serial SERIAL status
python3 tools/home.py --serial SERIAL default --state local/rocktec-default.json
```

`default` requires an installed standard build and a restorable current Home. It starts Railnest,
writes a recovery record **before** changing settings, calls `set-home-activity`, checks its response
and resolves HOME again. The Google TV launcher and setup wizard are left enabled. If the firmware
rejects the switch, it attempts to restore the previous Home and reports any incomplete recovery.

If the physical Home button still opens Google TV, first restore the default experiment, then either
enable Home Guard from the TV's Accessibility settings or explicitly choose the tool's `guard` mode:

```bash
python3 tools/home.py --serial SERIAL restore --state local/rocktec-default.json
python3 tools/home.py --serial SERIAL guard --state local/rocktec-guard.json
```

`guard` preserves other accessibility services and adds only
`com.carbonduke.railnesttv/app.orchard.tv.guard.HomeGuardService`. It does not set the system Home,
grant WRITE_SECURE_SETTINGS, enable notification access, change auto-start app-ops, change screensavers,
or force every wake to Home. Check **Running** in the app: an ADB settings write is not proof of binding.
If the guard dies on standby, collect evidence before adding any device-specific recovery grants.

Older installations holding WRITE_SECURE_SETTINGS are refused by `guard`: the inherited automatic
recovery can undo a manual disable. Restore those through their original setup procedure first.

## Recovery

```bash
python3 tools/home.py --serial SERIAL restore --state local/rocktec-guard.json
```

The tool removes only the guard it added, preserving services enabled later. It leaves accessibility
globally on while other services remain. A pre-existing guard is retained. Default recovery will not
overwrite a different Home chosen since setup. The connection identifier and firmware must match
the record; after a port or firmware change, inspect the old record and device before adapting it.

Do not overwrite a recovery record with a second setup. Restore experiments in reverse order and
use a new filename for the next attempt. If ADB drops mid-change, retain the record, reconnect and
run restore. A recovery error must be resolved before declaring the TV restored.

The app identity is `com.carbonduke.railnesttv`, but classes remain in `app.orchard.tv`:
the Activity is `com.carbonduke.railnesttv/app.orchard.tv.MainActivity`, **not**
`com.carbonduke.railnesttv/.MainActivity`.

## Physical-device acceptance checks

Record firmware fingerprint, app version/signature and configuration mode with results:

| Check | Expected / record |
| --- | --- |
| Home from an app | Railnest appears; record flash/delay or Google TV returning |
| Short and long Home | Short Home works; document the firmware's long-press panel |
| Restart | Record whether Home and guard recover and how long it takes |
| Standby from Railnest | Wake and record the front app and guard state |
| Standby from another app | Preserve normal resume; do not assume every wake must show Railnest |
| YouTube/Netflix, Settings, voice | Existing remote functions remain usable |
| Screensaver, casting, HDMI-CEC | No takeover of content/input screens |
| Restore | Original Home works, other accessibility services remain usable |

Run local tool tests with `python3 -m unittest discover -s tools/tests -v`. With JDK 17 / SDK 36,
run the repository's release build and unit checks. CI also builds the guard variant; passing CI is
separate from passing this hardware checklist.
