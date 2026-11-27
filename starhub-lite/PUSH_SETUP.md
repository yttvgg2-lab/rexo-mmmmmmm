# Mobicus Web Push setup

Web Push is optional. Chat, read receipts, and the in-app 30-minute follow-up continue to work without it.

## Server requirements

1. Install the optional dependency into the same virtual environment used by the Mobicus service:

   `/opt/starhub-lite/venv/bin/pip install -r /opt/starhub-lite/repo/starhub-lite/requirements.txt`

2. Generate a VAPID key pair on the VPS. Keep the private key outside the Git repository and restrict its permissions:

   `sudo install -d -o starhub -g starhub -m 700 /opt/starhub-lite/push`

   `sudo -u starhub sh -c 'cd /opt/starhub-lite/push && /opt/starhub-lite/venv/bin/vapid --gen'`

   Generate this key pair only once. Do not regenerate it after devices subscribe, or every device will need to subscribe again.

   `sudo chmod 600 /opt/starhub-lite/push/private_key.pem`

3. Obtain the public application-server key:

   `sudo -u starhub sh -c 'cd /opt/starhub-lite/push && /opt/starhub-lite/venv/bin/vapid --applicationServerKey'`

4. Add these variables to the existing `/etc/starhub-lite.env` file. Do not commit either key to Git:

   - `MOBICUS_VAPID_PRIVATE_KEY=/opt/starhub-lite/push/private_key.pem`
   - `MOBICUS_VAPID_PUBLIC_KEY=<the applicationServerKey output>`
   - `MOBICUS_VAPID_SUBJECT=mailto:<your administrator contact email>`

5. Restart the `starhub-lite` service. The Mobicus Layout settings page will then enable the push-subscription button.

## iPhone setup

- Use iOS/iPadOS 16.4 or later.
- Open Mobicus in Safari, tap Share, then Add to Home Screen.
- Open Mobicus from the new Home Screen icon.
- Sign in, open Layout settings, and tap Enable push.
- Approve the iOS notification permission prompt.

The user must explicitly enable push on each device. Removing a subscription in Layout settings unregisters that device.

## What sends push notifications

- New assistant replies.
- Due Knock reminders.
- Due alarms and countdown timers, processed by the server background worker even when the Mobicus page is closed.
- The scheduled 30-minute no-reply follow-up.

The app always displays a visible notification for each received push. Push delivery depends on the browser's push service and is not guaranteed by the platform. Alarm/timer scheduling is server-side, but a notification can only be delivered after VAPID is configured and that device has an active push subscription.
