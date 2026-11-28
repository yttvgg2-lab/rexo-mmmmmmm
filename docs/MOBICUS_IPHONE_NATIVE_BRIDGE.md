# Mobicus iPhone / PWA / Native Bridge Plan

## Current web app route: install Mobicus as an iPhone PWA

1. Open `https://rexokian.duckdns.org` in Safari on iPhone.
2. Sign in with the existing administrator account.
3. Tap Share → Add to Home Screen → Add.
4. Launch Mobicus from the Home Screen icon.
5. Open Settings → iPhone integration. Check device capabilities. Grant location only when needed and from the explicit test button.
6. For push reminders, use the app's notification opt-in button while launched from the Home Screen app. iOS/iPadOS 16.4+ supports Web Push for Home Screen web apps; the user must grant permission.

PWA is the quickest installation path and retains the existing web backend. It does not grant native iOS privileges.

## Capability matrix

| Capability | iPhone PWA / Safari | Native iOS bridge |
|---|---|---|
| Location | Geolocation API, explicit OS permission | Core Location, explicit OS permission |
| Vibration / haptics | `navigator.vibrate` is not reliably available on iOS Safari; do not depend on it | Core Haptics / UIKit haptics |
| Notifications | Web Push for Home Screen web apps on iOS 16.4+ | UserNotifications |
| Timed reminders | Web Push is a reminder, not a guaranteed alarm clock | AlarmKit on supported iOS versions, with authorization |
| Background execution | Service Worker push events only; no arbitrary persistent JS | BGTaskScheduler within Apple's scheduling rules; audio/Bluetooth background modes only for eligible use cases |
| Local music | User-selected audio and foreground browser playback | AVAudioPlayer / AVPlayer + document picker / media library permission as applicable |
| Bluetooth | Web Bluetooth is not supported by iOS Safari in normal web-app contexts | CoreBluetooth with user permission and appropriate background modes |
| Microphone / camera | Browser permission prompt in secure context | AVAudioSession / AVCaptureSession with Info.plist usage strings |

Do not promise an iOS PWA can create native Clock alarms, keep JavaScript alive indefinitely, or control arbitrary Bluetooth devices.

## AI capability authorization model

The model can only propose a typed capability request. It must not receive raw device APIs, native bridge message handlers, API keys, or an unrestricted command channel.

Each request contains:
- capability: one of `location`, `haptics`, `alarm.create`, `alarm.cancel`, `audio.play_local`, `bluetooth.scan`, `bluetooth.connect`
- a short user-facing reason
- validated, schema-limited arguments
- requested duration / target device where applicable

Approval rules:
1. Show the capability, exact action, arguments and risk in the existing approval sheet.
2. Ask for approval per operation by default. A separate settings toggle may later allow a narrow low-risk capability for a limited period.
3. OS permission is separate: the native app must still request Core Location, AlarmKit, microphone, media, or Bluetooth authorization from iOS.
4. Denial, timeout, revocation or missing OS authorization means no operation.
5. Never silently grant all device permissions because the user approved one MCP tool.
6. High-risk actions (location sharing, Bluetooth pairing, alarm cancellation, local file access) always require a fresh confirmation.

## Web/native bridge contract

The web app now loads `/mobicus-device.js`. It exposes:
- `MobicusDevice.capabilities()`
- `MobicusDevice.request('location', {})`
- `MobicusDevice.request('haptics', {pattern:[70]})`

The web fallback is deliberately limited to location and best-effort vibration. Other capabilities fail closed until a native host is installed.

The native iOS app should:
1. Host the same Mobicus URL in a locked-down `WKWebView`.
2. Register a `WKScriptMessageHandlerWithReply` named `mobicusBridge`.
3. Accept only the allow-listed `mobicus.device.request` envelope and validate every capability and argument again in Swift.
4. Return through `window.MobicusNativeReply(id, {ok:true, value:{...}})` or `{ok:false, error:'...' }`.
5. Restrict navigation to the Mobicus HTTPS origin; never expose a general-purpose native method or shell.
6. Keep API keys and server sessions out of JavaScript messages.

Suggested native implementation:
- Location: CoreLocation.
- Haptics: UIKit / CoreHaptics.
- Alarm/timer: AlarmKit where supported; request AlarmKit authorization and include `NSAlarmKitUsageDescription`.
- Local audio: AVFoundation plus an explicit user file/media picker. Start playback only after user permission/gesture.
- Bluetooth: CoreBluetooth with clear device selection and pairing confirmation.
- Background work: BGTaskScheduler and only the background modes Apple approves for the app's actual use case.

The iOS shell requires an Xcode project, app identifier, signing, capabilities, privacy usage descriptions, and device testing. The current repository does not yet contain a signed iOS app target.

## MiniMax Chinese speech integration

The web backend uses MiniMax's mainland China native endpoint:
- `POST https://api.minimaxi.com/v1/t2a_v2`
- `Authorization: Bearer <server-side key>`
- default model `speech-2.8-hd`
- `voice_setting.voice_id` is supplied by the administrator in Mobicus Settings.
- audio is requested as MP3 hex and returned to the browser as `audio/mpeg`.

The browser never receives the API key. The server stores it in the existing SQLite settings table, consistent with current provider-key storage. This is server-side storage, not encrypted-at-rest secret management; protect VPS access and database backups accordingly.

## Validation before production deployment

- Test saving and reloading the MiniMax configuration without returning the API key.
- Test a valid voice ID, invalid voice ID, invalid key, provider timeout and empty text.
- Confirm voice call uses MiniMax when configured and the existing browser fallback when not configured.
- Confirm PWA install and push on a real iPhone Home Screen installation.
- Test every native capability on a physical iPhone after the native shell exists.
- Do not deploy this branch until Python syntax, database migration, API tests, iPhone Safari checks and rollback are verified.
