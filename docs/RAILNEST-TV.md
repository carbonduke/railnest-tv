# Railnest TV

Railnest TV is a standalone Android TV home app based on Aerial's app catalog and wallpaper engine. The application ID is `com.carbonduke.railnesttv`. Android installs it separately from the early preview, with its own settings and wallpapers. The Aerial project history and license retain their original attribution.

Press Left from the first card in any row, or press Menu, to open the left navigation drawer. It has five destinations: Search, Home, Network settings, Desktop settings, and System settings. Press Right or Back to return to the apps.

Open **Desktop settings → Wallpaper** to select one of ten bundled images or an existing photo directly on the TV. **Set up from a phone or computer** displays a QR code and a local network address for selecting or uploading a photo.

The desktop settings page shows an explanation, current value, or wallpaper preview for the focused row. Press OK on a setting with multiple values to open its choice page.

Desktop settings also contains the home row and column layout, app name visibility, animation settings, hidden apps, and the home layout lock. The photo rotation interval appears while photo rotation is selected. The bundled image sources and licenses are in [wallpaper credits](../app/src/main/assets/figma-wallpapers/SOURCES.md).

Press Back from the first home screen or choose **Desktop settings → Start screensaver** to launch the system screensaver on supported devices. **Screensaver settings** opens the native configuration panel.

Choose **Desktop settings → Set Railnest TV as default Home** to open Android's Home app picker. The row shows whether the system resolves Home to Railnest TV. On the MiTV-AFMU1 tested here, the picker saves the selection, but the firmware still opens Google TV when pressing Home and after reboot. Standby also resumes the open app. You can choose Google TV again in the same picker.

Design reference: [Android TV design guidelines](https://developer.android.com/design/ui/tv).

The desktop page now reports system Home and Home Guard separately, including an enabled but not yet
bound service. Use the guard row to open Accessibility settings, and follow the physical Home check.
See [Home configuration and recovery](HOME-SETUP.md) for the optional ADB tool, first-install test
artifacts and the pending RockTec RT-G2 Next / Android TV 14 validation. These changes do not imply
that the MiTV-AFMU1 limitation above has been fixed on a physical TV.

## Upstream reference

The [Aerial TV source snapshot used by this fork](https://github.com/pengchujin/aerial-tv/tree/b3abf8fb7569f7678c2e60e9afea72539df2b7a1) contains the original website, Lite app, and release tooling. Use the [Railnest TV installation prompt](../prompt.md) for this fork. The technical notes under this directory record upstream firmware observations and should be read in that context.

