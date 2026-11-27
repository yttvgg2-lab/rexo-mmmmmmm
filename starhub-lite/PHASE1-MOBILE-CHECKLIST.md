# Phase 1 mobile acceptance checklist

Test on the actual target phone/browser. Automated API tests cannot prove camera, microphone, keyboard, or install behaviour.

## Connection
- [ ] Open the app over HTTPS on the phone.
- [ ] Reload after switching Wi-Fi/mobile network.
- [ ] Confirm the network warning appears when the server is stopped and clears after reconnect.
- [ ] Restart the server while the app is open; confirm the page can reconnect.

## Chat
- [ ] Send one message; confirm one user bubble and one assistant response.
- [ ] Tap Send repeatedly while a response is streaming; confirm no duplicate turn.
- [ ] Press Enter to send and Shift+Enter for a newline.
- [ ] Test a long response and a tool call.
- [ ] Stop Wi-Fi during streaming; confirm a visible error and that the input becomes usable again.

## Phone interaction
- [ ] Open and close the keyboard; confirm the composer remains visible.
- [ ] Rotate the phone; confirm the layout remains usable.
- [ ] Add to Home Screen and launch standalone.
- [ ] Grant and deny camera/microphone permissions; confirm clear recovery guidance.

## Privacy and safety
- [ ] Confirm Focus mode is visibly active only while the camera is running.
- [ ] Stop Focus mode and verify the camera indicator turns off.
- [ ] Do not expose the app publicly until authentication and CSRF protection are implemented.
