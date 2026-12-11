# Installer slideshow renders (2026-12-10)

`slide-NN-WxH.png`: every page of `pkgs/kiri-calamares-config/show.qml` at 800x450 and 1366x768,
rendered offscreen on the builder (needs `qt6-declarative`; Calamares' slideshow QML extracted from
the calamares package into `CAL`):

    bsdtar -xf repo/test/calamares-*.pkg.tar.zst -C CAL usr/share/calamares/qml
    QT_QPA_PLATFORM=offscreen /usr/lib/qt6/bin/qml -I CAL/usr/share/calamares/qml \
        docs/test-results/slides/runner.qml -- 800 450 OUTDIR $PWD/pkgs/kiri-calamares-config/show.qml

The offscreen renderer is Qt's software one, so the scaled rectangles in the pictures show hard
edges here; with OpenGL (also llvmpipe in a VM) they should be smooth (not checked). Checked by eye: no cut-off or
overlapping text, white text on every background (contrast >= 5:1).
