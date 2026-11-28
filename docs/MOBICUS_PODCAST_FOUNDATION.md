# Mobicus Podcast foundation

## Implemented in the development branch

- Admin-protected Podcast API and additive SQLite tables for channels, episodes and local-day playback records.
- Browser-native audio player with play/pause, progress persistence and resume after reopening.
- A daily episode may be changed while still in progress. Once marked completed, the local date is locked against another episode.
- The player does not autoplay and does not advance to another episode.
- Media Session metadata and play/pause/seek handlers are registered where the browser supports them.
- Channel and episode entries can be created manually. Episode audio and external links must be public HTTPS URLs.
- User-supplied URLs are never fetched by the server, avoiding an RSS-fetch SSRF path in this first version.

## Important platform limits

- Lock-screen controls and continued playback on iPhone depend on iOS Safari/PWA behavior and must be verified on a real iPhone. Media Session support alone is not a guarantee of background playback.
- Apple Podcasts URLs are external links. Playback performed in Apple Podcasts cannot reliably report completion to Mobicus, so it cannot satisfy the one-episode-per-day lock.
- The first version accepts direct audio URLs; RSS feed parsing, podcast recommendations and Apple Podcasts catalog integration are not yet implemented.
- The IELTS Speaking 15-minute practice remains a separate daily task and is not counted as podcast completion.

## API

- GET /api/mobicus/podcast?date=YYYY-MM-DD
- POST /api/mobicus/podcast with action=add_channel
- POST /api/mobicus/podcast with action=add_episode
- POST /api/mobicus/podcast with action=start|progress|complete

All routes are behind the existing administrator session and same-origin POST protection.
