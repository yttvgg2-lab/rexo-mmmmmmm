# Mobicus scheduled character interactions

## Behavior

- Admins can create daily or selected-weekday schedules bound to a character and one of that character's conversations.
- Each schedule has a local send time, IANA timezone, quiet-hours window and a short interaction instruction.
- The background worker checks schedules every 15 seconds and delivers at most one due message per tick.
- The character message is generated using the existing character persona and recent conversation context, then saved as a normal assistant message.
- If the user sent a message in the previous 15 minutes, the scheduled message is skipped for that day to avoid interrupting an active conversation.
- A unique schedule/date record prevents duplicate deliveries. Schedules can be paused or deleted in Companion Studio.
- When Web Push is configured, Mobicus also sends a push notification. Otherwise the message remains in the conversation for the next visit.

## Safety

- Schedules cannot run during configured quiet hours; the default is 22:00–08:00.
- The AI is instructed not to invent user activity, claim continuous background thought, expose hidden reasoning, or call tools during scheduled message generation.
- Each schedule is bound to a conversation whose character must match the selected role.
- The feature is private/admin-only through the existing authenticated API routes.
