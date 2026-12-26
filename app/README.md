# HamBird app

A phone app that stands in for the pager without the hardware: it registers your call sign at the
[HamBird hub](../hub) (`svr.hambird.de`) and tells you when somebody calls it on the repeater.

| Android: calls | Android: heard | Android: stations | Android: info | iPhone: calls | iPhone: stations | iPhone: info |
|---|---|---|---|---|---|---|
| <img src="screenshots/android-calls.png" width="130" alt="Android app: calls for the own call sign, by day"> | <img src="screenshots/android-heard.png" width="130" alt="Android app: call signs heard, with counts"> | <img src="screenshots/android-stations.png" width="130" alt="Android app: the lists notify when heard and silent"> | <img src="screenshots/android-info.png" width="130" alt="Android app: info page"> | <img src="screenshots/ios-calls.png" width="130" alt="iPhone app: calls for the own call sign, by day"> | <img src="screenshots/ios-stations.png" width="130" alt="iPhone app: the lists notify when heard and silent"> | <img src="screenshots/ios-info.png" width="130" alt="iPhone app: info page"> |

> **Your own app needs its own certificate.** The `app_cert.p12` in this repository belongs to the HamBird app
> and to `svr.hambird.de`. If you publish an app of your own from this code, or run a hub of your own, do not
> ship this file: make your own authority and certificate as described in [the hub's README](../hub/README.md#the-certificate-of-the-app)
> and put your `app_cert.p12` in its place.

## Android ([android](android))

Kotlin with Jetpack Compose, Android 8.0 or later. German and English, light and dark theme following the system.

- **Registration:** enter your call sign; the hub confirms it and issues a token that identifies the phone.
  No account, no password. The server field is preset to `svr.hambird.de` and only matters for a hub of your own.
- **Top bar:** your call sign with the first name from the register, the state of the link, and what the
  radio does: listening on a repeater and frequency, offline, or unknown because the app has no link.
- **Calls:** the calls for your call sign, kept on the phone, split by day with the weekday. Repeated calls of
  one caller on a day are one row with a count. Each row shows how sure the recognition was. Swipe removes
  a row, a button the whole list.
- **Heard:** the call signs the station recognised, kept the same way: per day, counted, removable.
- **Stations:** two lists kept on the phone only. Call signs under "Notify when heard" alert as soon as the
  station hears them on the repeater, at most once per station in a quarter of an hour; call signs under
  "Silent" never alert, not even when they call you (the call is still listed). When a call sign is added the
  first name is filled in: from the stations heard, else by asking the hub once. In the list of stations
  heard every row has a bell: faint (off) or orange (notify when heard); a tap switches between the two. A
  station entered under "Silent" shows a crossed-out bell.
- **Info:** author, what the app does with data, where the first name comes from, and an update check that
  asks GitHub for the newest release only when its button is tapped. Releases of the app carry a tag `app-v…`.
- **Language:** English by default, German on a German phone; on Android 13 and later it can be set in the app.
- **Notification:** a foreground service keeps the WebSocket to the hub open while the app is in the
  background and notifies with vibration when a call arrives. No Google services are involved. Calls older
  than two minutes (missed while offline) are listed without an alarm. Exempt the app from battery
  optimisation, otherwise some phones stop the service.
- **Start after a restart:** once the phone has restarted and is unlocked, the service starts by itself, so
  calls arrive without the app being opened first. A switch in the settings turns this off; it has no effect
  while notifications are off or no call sign is registered.

### Building

JDK 17 and the Android SDK (platform 35). Put the SDK path into `android/local.properties`
(`sdk.dir=/path/to/sdk`), then:

    cd android
    ./gradlew testDebugUnitTest assembleDebug

The APK is written to `android/app/build/outputs/apk/debug/app-debug.apk`.

### F-Droid

The texts, the icon and the screenshots for F-Droid are in [`fastlane/metadata/android`](../fastlane/metadata/android)
at the root of the repository, the build recipe for `fdroiddata` in [`fdroid/de.hambird.app.yml`](fdroid/de.hambird.app.yml).
F-Droid builds with `-Pfdroid`, which leaves the update check out of the info page: F-Droid delivers the
updates itself and signs with its own key, so an APK from GitHub would not install over its build.

    ./gradlew -Pfdroid assembleRelease

Until the app is in the catalogue of F-Droid it comes from a repository of its own. In the F-Droid app,
under Settings → Repositories, add

    https://hambird.de/fdroid/repo?fingerprint=E817B194F4B3808E41DA99A7349DB475045C1BE65FEA31FB72DD1E341D40B653

HamBird then shows up in F-Droid and is updated from there. The APK in this repository is signed with the
same key as the one on GitHub, so either installs over the other. [`fdroid/publish.sh`](fdroid/publish.sh)
builds, signs and publishes a new version; it needs `fdroidserver` and the folder `fdroid-repo/` with the key
of the repository, which is kept out of git.

## iPhone ([ios](ios))

Swift with SwiftUI, iOS 17 or later, German and English, light and dark. Prepared: it builds and runs in the
simulator, it has not run on an iPhone and is not in the App Store. It follows the Android app file by file:

| Android file | Content | iOS file |
|---|---|---|
| `Model.kt` | data of the hub, checks of the input, the rules of the lists; unit-tested | `Core/Sources/HamBirdCore/Model.swift`, tests beside it |
| `Link.kt` | registration, WebSocket `/ws/app`, reconnect, certificate of the app | `HubLink.swift` (`URLSession`) |
| `Store.kt` | settings and the lists kept on the phone | `Store.swift` (`UserDefaults`) |
| `Notifier.kt`, `LinkService.kt` | notification, background link | `Notifier.swift`; push through Apple instead of a background link, see below |
| `MainActivity.kt` | the screens | `HamBirdApp.swift`, `Lists.swift`, `Pages.swift` |
| `strings.xml` | texts | `Localizable.xcstrings` |

The interface to the hub is the same for both. What differs:

- **Background:** iOS does not let an app keep a connection open in the background. While the app is open,
  calls arrive over its own connection, as on Android. While it is closed, the hub asks Apple to send a push
  notification with a fixed text and no call sign; the app shows who called once it is opened. This can be
  switched off in the app, then calls only arrive while it is open. Push needs an Apple developer account:
  a team for signing the app and a key for the hub, see [the hub](../hub/README.md#push-for-iphones).
- **Stations:** the two lists work while the app is open. The hub does not know them, so a station heard does
  not alert a closed app, and the push for a call also arrives when the caller is on the silent list.
- **Update:** no update check in the app; iOS installs updates itself.
- **Language:** follows the iPhone; iOS can set a language for the app alone in its settings.
- **Certificate:** the same `app_cert.p12` as in the Android app, in `ios/HamBird/`. The one for
  `svr.hambird.de` is in the repository; see [the hub](../hub/README.md) for what it is and is not.
  Without the file the app builds, but `svr.hambird.de` turns it away.

### Building

Xcode 16 or later. The core is checked on the Mac without a simulator:

    cd ios/Core
    swift test

The app, for the simulator:

    cd ios
    xcodebuild -project HamBird.xcodeproj -scheme HamBird -sdk iphonesimulator -derivedDataPath build CODE_SIGNING_ALLOWED=NO build

For an iPhone open `ios/HamBird.xcodeproj` in Xcode and choose your team under Signing.

## License

[MIT License](LICENSE).
