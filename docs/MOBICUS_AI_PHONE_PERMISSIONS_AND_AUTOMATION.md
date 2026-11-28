# Mobicus AI Phone Permissions and Companion Automation

## Three permission choices

Each capability has its own persistent administrator setting:
- `ask`: show an approval prompt for each operation.
- `always`: permit the Mobicus adapter to request that capability without another Mobicus prompt.
- `never`: deny the request before it reaches a browser or native API.

Current allow-list:
`location`, `haptics`, `microphone`, `notifications`, `audio`, `bluetooth`, `alarm`, `app_usage`, `screen_state`.

The policy is stored in the existing SQLite `settings` table under `device_permissions`; it is administrator-only, uses the existing session and Origin checks, and defaults every capability to `ask`. Reset returns all capabilities to `ask`.

Important boundary: these are Mobicus-level preferences, not iOS system permissions. The OS permission prompt and entitlements remain mandatory. The browser adapter is not a security boundary against a compromised client. The future native iOS host MUST independently enforce the same policy, maintain a local deny/allow state, validate message schemas, and reject unknown capabilities. Never expose unrestricted native APIs to the model.

## AI operation flow

1. The model may propose a typed capability and a concise reason.
2. The Mobicus policy adapter checks the capability allow-list and the saved mode.
3. `never` rejects; `ask` requires an explicit per-operation confirmation; `always` skips only the Mobicus confirmation for that selected capability.
4. The browser/native OS still requests any required system permission.
5. The native host validates capability and arguments again, enforces its own local permission state, and returns a bounded result.
6. Log the request, decision, result, and failure reason without logging secrets or sensitive raw location by default.

MCP tool approval is intentionally separate. Choosing `always` for location or audio does not auto-approve arbitrary MCP servers, shell commands, filesystem access, or unrelated tools.

## iPhone Home Screen experience

- Install from Safari: Share → Add to Home Screen.
- iOS/iPadOS 16.4+ Home Screen web apps can request Web Push after a direct user gesture.
- Web geolocation, microphone, audio and notifications still require secure context and the appropriate user/OS permission.
- iOS Safari does not implement Web Bluetooth. Bluefy advertises Web BLE support and can be used as a limited BLE browser option; it is not the same as Safari PWA support.
- Web apps cannot promise continuous background JavaScript, system Clock alarms, unrestricted app-usage monitoring, or arbitrary Bluetooth control.
- Native app integration is required for AlarmKit, CoreBluetooth, Core Haptics, native audio/background modes, and privileged device state. Apple Screen Time / DeviceActivity access may require special entitlements and approval; do not promise app usage data until eligibility is verified.

## RikkaHub + MacroDroid Android companion design

The four macro groups described by the user map to four Mobicus services:

### 1. Monitor
MacroDroid sends coarse events such as:
- app foreground category / app package only if the user explicitly enables it
- screen on/off
- device usage duration snapshots
- battery and charging state
- optional movement/location with a separate consent

Prefer summaries and durations over continuous raw activity logs. Do not capture screen contents, notifications, or message text by default.

### 2. Mood selector
A manual mood selector writes a timestamped mood event. Usage counters can reset at local midnight or at the user's selected boundary. Changing the RikkaHub conversation/window is a local automation action, not a Mobicus server permission.

### 3. Heartbeat scheduler
Evaluate user-configured quiet hours, cooldowns, mood, last interaction, battery, weather and optional location. Use a deterministic rules engine first:
- quiet hours → no contact
- low battery / driving / sleep / focus → suppress or defer
- minimum cooldown not elapsed → no contact
- user disabled proactive care → no contact
- otherwise choose one of: send a short message, create a diary draft, or do nothing

Do not infer a mental-health diagnosis from mood or phone usage. Avoid frequent monitoring or pressure language. Every proactive feature needs a master off switch, quiet hours, per-signal toggles, retention controls, and a visible event history.

### 4. Remote pulse
Expose explicit actions such as create reminder, create calendar draft, start countdown, and send a chat message. Each action uses the same capability permission policy; destructive or external actions require fresh confirmation. Alarm scheduling must be delegated to the device OS (Android AlarmManager / iOS AlarmKit) rather than a web timer.

### Android bridge transport

Recommended transport:
- MacroDroid → HTTPS webhook to Mobicus with a per-device revocable token.
- Mobicus validates token, payload schema, timestamp, nonce/replay window, rate limit, and event size.
- Store normalized events with minimal retention.
- Mobicus AI reads only an aggregated snapshot, not raw MacroDroid credentials.
- Outbound commands are queued and acknowledged; the phone must display or enforce a user-controlled permission gate before execution.

RikkaHub may remain the Android chat/client surface while Mobicus is the central memory, role, policy, and orchestration service. An MCP bridge can expose narrowly scoped tools, but never expose an unauthenticated LAN port or arbitrary shell execution.

## BLE Toy protocol workflow

The user's screenshots show a generic BLE GATT discovery/write workflow:
1. Request Bluetooth permission and show the OS device picker.
2. Connect to the peripheral's GATT server.
3. Discover the target service UUID.
4. Discover a writable characteristic UUID.
5. Verify the device protocol and command format from vendor documentation or an authorized capture.
6. Send only allow-listed, bounded commands with user approval.

There is no universal Toy service UUID or command protocol. Do not brute-force unknown characteristics or transmit guessed control bytes. BLE device selection and connection must be explicit; disconnect and emergency stop must always be available.

## Implementation status

Implemented in this branch:
- server-side three-mode per-capability policy API
- settings UI with independent selectors for nine capability categories
- defaults and reset to `ask`
- web device adapter checks `ask/always/never` before location and haptics requests
- explicit reason in one-time confirmation prompts

Not implemented yet:
- AI planner/tool declarations that call these device capabilities
- native iOS host and local policy enforcement
- Android MacroDroid webhook pairing, event ingestion and outbound command queue
- BLE device profiles and per-device protocol definitions
- full audit/history UI

Do not describe these unfinished pieces as active functionality.
