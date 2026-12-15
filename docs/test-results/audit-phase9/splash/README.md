# kiriOS KSplash (start-up splash after sign-in), 2026-12-14

`pkgs/kiri-branding/splash.qml` (installed as `org.kirios.desktop/contents/splash/Splash.qml`),
rendered offscreen on the builder with `qt6-declarative` (`QT_QPA_PLATFORM=offscreen qml`). The
builder has no Kirigami, so a two-line stub `org.kde.kirigami` module (`Units.longDuration` 200,
or 0 with the `instant` argument) was put on the import path; the real Plasma session uses
Kirigami itself.

- `ksplash-stage3-1920x1080.png`, `ksplash-stage6-1920x1080.png`: stage 3 (half bar) and 6 (full).
- `ksplash-stage3-1080x1920-portrait.png`, `ksplash-stage6-1366x768.png`: other screen shapes.
- `ksplash-stage3-1366x768-instant.png`: Animation speed "Instant" (calm = true, no motion).
- `kcm-preview-640x360.png`: `contents/previews/splash.png` (System Settings > Splash Screen),
  rendered by the PKGBUILD from the Plymouth background + the still frame.

Checked by eye: no KDE logo or text; wordmark centred at 45 % height on the ocean glow; bar width
= stage/6 of the track.
