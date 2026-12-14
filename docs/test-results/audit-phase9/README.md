# Audit Phase 9 (2026-12-14): kiriOS pictures for the owner

Made on the builder (no downloads, nothing built). See HANDOFF.md and the PLAN decision log rows of 2026-12-14.

| File | What |
|---|---|
| `sunset-before-after.png` | Sunset wallpaper, left before, right after the kit's on-light coral `#B4441E` replaced `#B9472A` (K-005, owner: "show me before and after first"). Only the upper sky changes, at most 12/255 per channel. |
| `sunset-before-1280.png`, `sunset-after-1280.png` | The two halves at 1280x720. |
| `syslinux-splash-before-after.png` | BIOS boot-menu picture: the coral bar at the bottom is now grey `#262B38` (K-013). `syslinux-splash-after.png` = the new `iso/kiri-desktop/syslinux/splash.png`. |
| `slides/slide-NN-WxH.png` | The installer slideshow after the fixes (darker patch behind the wordmark on 02, 08, 10; slide 8 says "Māori keyboard (macrons)"). Rendered like `docs/test-results/slides/README.md`, with the runner's step at 900 ms (at 1800 ms the slideshow's own 15 s page timer moved past page 10 before it was grabbed). |
| `slides/calm-1-*.png`, `slides/calm-2-*.png` | Calm mode: two grabs 1 s apart with `calm` on and the slideshow active; identical (K-031 check). Runner: `slides/calm-runner.qml`. |

Coral "OS" against the page colour just behind it (pixel left of the wordmark): slide 02 4.63:1, 08 5.20:1, 10 5.00:1 (were 2.40, 2.54, 2.21). Not changed (owner named only 02/08/10): 04 3.07-3.34, 07 2.70-2.96, 09 2.82-3.09.
