# Treemaps for Android

A small app around the Treemaps page. The page comes from your own server, so changes to it reach the app without a new build. The app adds what a
page in a WebView does not get by itself: location, photos, saving the offline guide, the Back button, and a list of servers.

- **Servers.** It opens `https://192.168.205.245:8443`. To add, change or remove others, press and hold the app's icon and choose *Servers*, or use *Change server*
  when a server does not answer. The default is `DEFAULT` in `ServerAddress.kt`. IPv4 addresses and names work, IPv6 addresses do not.
- **Certificate.** For a certificate of your own the app shows its SHA-256 fingerprint and asks once per server; it asks again, with a warning, if the certificate
  changes. Compare it with `openssl x509 -in data/https.crt -noout -fingerprint -sha256`.
- **Plain http** works for servers you add, but Android gives the location only to https pages.
- **Saved trees and field observations** belong to one address and stay on the phone. They are not in Android's cloud backup.
- **Links** to other sites open in the browser. The app itself sends nothing anywhere: it makes no requests besides those of the page.
- **Dark mode** follows the phone. When the phone switches, or Android has closed the app in the background, the page is loaded again.

Works from Android 8 (API 26); saving the guide needs an up-to-date Android System WebView. English and Italian.

## Build

On Linux, with JDK 17, Gradle 9.6 and the Android SDK (platform 35):

```sh
cd android
gradle :app:testDebugUnitTest :app:lintDebug :app:assembleDebug     # app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

On FreeBSD the tools run in the Linux layer. With the toolchain in `TC=~/devel/android-toolchain`:

```sh
JAVA_HOME=$TC/jdk-17.0.20.1+1 ANDROID_HOME=$TC/sdk REPO_OS_OVERRIDE=linux \
  $TC/gradle-9.6.0/bin/gradle :app:testDebugUnitTest :app:lintDebug :app:assembleDebug --no-daemon
sudo adb -P 5038 install -r app/build/outputs/apk/debug/app-debug.apk    # USB devices belong to root
```

Debug builds are signed with the key in `~/.android/debug.keystore` of the computer that built them. Android installs an update only if it has the same key.

The target is Android 15 (API 35). From API 37 on, apps must ask before reaching devices on the local network: raising `targetSdk` that far needs that question too.

## Icon

A globe with a larch twig: rosettes of short needles on small knobs, and an upright cone. `icon/make_icon.py` draws it and writes the SVGs in `icon/`
and the three layers in `res/drawable`: background, foreground, and a one-colour layer for Android's themed icons.
