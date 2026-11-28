# Mobicus automatic memory compaction

## Behavior

- The background worker checks for new work every 15 seconds.
- During the local day, every 20 new visible chat messages in a conversation are summarized into a separate experience segment.
- At 04:00 local time, the worker finishes remaining segments for the previous day and creates a daily review.
- The default timezone is Asia/Singapore; administrators can change it in Companion Studio using an IANA timezone.
- An optional compaction model can be selected. When blank, the configured primary model is used.
- The latest daily review and today's completed experience segments are added to the next chat prompt as background context.

## Safety and limitations

- Only visible user and assistant message content is summarized. Hidden reasoning/thought fields are not read.
- Summaries are background reference, not instructions, and are not copied into the active chat transcript.
- The worker processes at most one LLM chunk per 15-second tick to limit load.
- If the configured model is unavailable, the job remains pending and retries on a later tick; inspect the compaction status in Companion Studio.
- This is a rolling summary layer. It does not replace durable memory entries or Serein external memory.
