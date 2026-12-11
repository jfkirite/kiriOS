# kiri shared brand: previews (2026-12-10)

Rendered on the builder from the built test packages (repo/test: kiri-branding 2026.12.08-9,
kiri-calamares-config 2026.12.08-9, kiri-welcome 2026.12.09-7, kiri-update 2026.12.09-21).
Script: unpack the packages, then Python/PIL composites; app windows from the packages' own
offscreen GUI tests (`KIRI_WELCOME_SHOTS`, `KIRI_GUI_PNG_DIR`, with `KIRI_LOCKUP_PNG` pointing at
the packaged lockup); slides with `docs/test-results/slides/runner.qml`.

| File | What |
|---|---|
| plymouth-boot-1920x1080.png | Boot splash: background.png scaled + throbber frame 1 at two-step's position |
| plymouth-frames-1-13-25-37.png | Four animation frames: vaka rocking, waves drifting, teal dots in turn |
| plymouth-password-mock.png | **Mock** of the LUKS prompt (positions from kirios.plymouth; the text is drawn by PIL, not plymouth) |
| wallpapers-all.png, wallpaper-kiriOS-1920x1080.png | The six wallpapers (the default is also the login and lock screen) |
| icons-light-dark.png | `kirios`, `org.kirios.Welcome`, `org.kirios.Update` at 16-256 px on light and dark panels |
| calamares-sidebar-mock.png | **Mock** of the installer window with the real branding.desc colours, sidebar logo and welcome banner |
| slide-01/05-1366x768.png | Installer slideshow pages (software renderer: hard edges on the scaled pictures) |
| welcome-*.png, update-*.png | kiri-welcome and kiri-update windows (offscreen, Fusion style, no icon theme) |

Not seen yet on a real boot: Plymouth on real hardware, Plasma Login Manager and the lock
screen with the new wallpaper, the Calamares sidebar in Calamares itself, GRUB/syslinux colours.
These need the next ISO build.
