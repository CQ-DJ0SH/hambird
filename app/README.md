# HamBird app

A phone app that stands in for the pager until the hardware is ready: it registers your call sign at the
[HamBird hub](../hub) (`svr.hambird.de`) and shows a notification when somebody calls it on the repeater.

| Start | Registered | Calls | Heard | Notification |
|---|---|---|---|---|
| <img src="screenshots/android-start.png" width="170" alt="Start picture with the logo"> | <img src="screenshots/android-registered.png" width="170" alt="Settings after the registration"> | <img src="screenshots/android-calls.png" width="170" alt="Calls for the own call sign"> | <img src="screenshots/android-heard.png" width="170" alt="Stations heard last"> | <img src="screenshots/android-notification.png" width="170" alt="Notification of a call"> |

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
- **Info:** author, what the app does with data, where the first name comes from, and an update check that
  asks GitHub for the newest release only when its button is tapped. Releases of the app carry a tag `app-v…`.
- **Language:** English by default, German on a German phone; on Android 13 and later it can be set in the app.
- **Notification:** a foreground service keeps the WebSocket to the hub open while the app is in the
  background and notifies with vibration when a call arrives. No Google services are involved. Calls older
  than two minutes (missed while offline) are listed without an alarm. Exempt the app from battery
  optimisation, otherwise some phones stop the service.

### Building

JDK 17 and the Android SDK (platform 35). Put the SDK path into `android/local.properties`
(`sdk.dir=/path/to/sdk`), then:

    cd android
    ./gradlew testDebugUnitTest assembleDebug

The APK is written to `android/app/build/outputs/apk/debug/app-debug.apk`.

## iPhone (later)

The app is split so that an iOS version in SwiftUI can follow the same structure:

| Android file | Content | iOS counterpart |
|---|---|---|
| `Model.kt` | data of the server, checks of the input, which calls are new; no Android classes, unit-tested | a Swift file with the same types and functions |
| `Link.kt` | registration, WebSocket `/ws/app`, reconnect | `URLSession`, `URLSessionWebSocketTask` |
| `Store.kt` | settings | `UserDefaults` |
| `Notifier.kt`, `LinkService.kt` | notification, background link | see below |
| `MainActivity.kt` | three screens in Compose | SwiftUI views |

The interface to the hub (`POST /api/register`, `POST /api/unregister`, WebSocket `/ws/app`) is the same for both.

One point differs: iOS does not let an app keep a connection open in the background. For calls to arrive
while the iPhone app is closed, the hub has to send push notifications through Apple (APNs), which needs
an Apple developer account and a server that can reach Apple. In the foreground the iOS app can work exactly
like the Android app.
