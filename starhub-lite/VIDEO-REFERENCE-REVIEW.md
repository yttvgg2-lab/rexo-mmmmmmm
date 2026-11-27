# Uploaded sample video review

Source reviewed: `[DLBunny.com][xhs]StarHub｜全系统功能展示.mp4` (9m12s, portrait 720×1560, 30 fps).

This is treated as a product/UI reference, not proof that every function already exists in the uploaded StarHub Lite source.

## Sampled scenes
Approximate timestamps from sampled frames:
- 0:05 — opening/companion presentation.
- 0:35 — hand-drawn concept/companion visual.
- 1:15 — Archive view with a photo grid and category tabs.
- 2:00 — chat screen with a warm, minimal message layout and bottom composer.
- 3:00 — Training Slip / structured session record.
- 4:00 — Moments feed / social-style memory cards.
- 5:00 — document or reading page.
- 6:00 — Focus timer with a clear task label, elapsed time and simple controls.
- 7:00 — Device Hub with large, touch-friendly device/service cards.
- 8:00 — desktop/server setup shown as part of the overall system.
- 8:55 — voice/chat interaction with audio-message style controls.

## Design/function patterns worth borrowing
1. **A clear Home → feature destination structure.** Avoid exposing every advanced capability in one crowded menu.
2. **Archive as a visual memory browser.** Group photos/media by type and keep the grid scannable.
3. **Chat remains the central daily interaction.** Keep the composer anchored and make voice/file actions discoverable.
4. **Training Slip as a structured record.** A session should have task, duration, status and a compact summary.
5. **Moments as a lightweight feed.** Separate short posts and comments from the core chat history.
6. **Focus timer as a dedicated mode.** Show task, timer, active state and obvious Pause/Finish controls.
7. **Device Hub as a status dashboard.** Use cards for connected devices/services with clear state and one primary action.
8. **Consistent visual language.** Warm off-white surfaces, restrained pastel accents, rounded cards, generous spacing and portrait-first layout.

## Comparison with the uploaded StarHub Lite code
The source already documents and implements chat, memory, roles, lore, moments, voice, focus, MCP, diagnostics, file upload and a PWA manifest. The reference video suggests a more polished information architecture and richer Archive / Training Slip / Device Hub surfaces. Those should be treated as a later UI/product phase; they were not silently added in this Phase 1 reliability patch.

## Recommended next implementation order
- Phase 2A: mobile navigation and Home/Chat/Archive/Focus destinations.
- Phase 2B: Archive media grid and Training Slip session summary.
- Phase 2C: Device Hub status cards and Moments feed refinement.
- Phase 2D: visual consistency, keyboard/safe-area checks and accessibility.
