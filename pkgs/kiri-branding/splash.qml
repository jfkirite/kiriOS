/* kiriOS start-up splash (KSplash), shown while Plasma starts after sign-in.
 *
 *   SPDX-License-Identifier: GPL-3.0-or-later
 *
 * Installed as contents/splash/Splash.qml of the "kiriOS" global theme
 * (org.kirios.desktop, kiri-branding) and made the default splash by
 * /etc/xdg/ksplashrc (Theme=org.kirios.desktop). It follows the kiriOS Plymouth
 * boot splash, so start-up looks like one screen: night with the ocean glow
 * (images/background.png, rendered from plymouth-background.svg), the kiriOS
 * wordmark ("kiri" sand + "OS" coral, images/kirios-wordmark.svg) in the
 * middle and under it a thin straight rounded bar (kiri brand status bar: grey
 * track, teal = loading) that fills as Plasma starts. No KDE logo, no text.
 *
 * ksplashqml sets "stage" (1, 2, ... 6) as each part of Plasma is ready; the
 * teal fill is stage/6 of the bar. Normally the fill glides to the next step
 * (the only motion on this screen). Calm (no motion): when the session was
 * started calm (boot entry "calm, no motion" = kiri.calm=1, or speech =
 * accessibility=on; kiri-calm.service then writes /run/kiri/calm.qml, the flag
 * show.qml uses) or when System Settings > Animation speed is "Instant"
 * (Kirigami's durations are 0), the bar jumps from step to step: nothing moves
 * or fades. On an installed PC kiri-calm-flag.service (this package) writes
 * the same flag when the install was calm (still boot splash "kirios-calm") or
 * the kernel command line asks for calm.
 *
 * Colours: only kiri brand palette.json (night, line, lagoon); checked by
 * scripts/test-brand-gate.sh. Sizes follow the shorter side of the screen, so
 * it fits phones, tablets and PCs in portrait and landscape.
 */
import QtQuick
import org.kde.kirigami as Kirigami

Rectangle {
    id: root
    color: "#0A0C12"   // night (also shown for a moment before the picture loads)

    property int stage
    readonly property int stages: 6

    // Calm flag: the file exists only on a calm boot. A missing file just
    // leaves the Loader in the Error state (calm stays false).
    Loader {
        id: calmFlag
        visible: false
        source: "file:///run/kiri/calm.qml"
    }
    readonly property bool calm: calmFlag.status === Loader.Ready
                                 || Kirigami.Units.longDuration <= 1

    // Size unit: the shorter side of the screen.
    readonly property real side: Math.min(width, height)

    Image {
        id: background
        anchors.fill: parent
        source: "images/background.png"
        fillMode: Image.PreserveAspectCrop
        smooth: true
        asynchronous: false
    }

    // Wordmark and bar as one group, centred where the Plymouth splash has
    // them (45 % down, the middle of the ocean glow).
    Item {
        id: group
        width: wordmark.width
        height: wordmark.height + gap + track.height
        x: Math.round((root.width - width) / 2)
        y: Math.round(root.height * 0.45 - height / 2)
        readonly property real gap: Math.round(wordmark.width * 0.10)

        Image {
            id: wordmark
            // viewBox of kirios-wordmark.svg: 288.73 x 88.9
            width: Math.round(root.side * 0.30)
            height: Math.round(width * 88.9 / 288.73)
            anchors.horizontalCenter: parent.horizontalCenter
            source: "images/kirios-wordmark.svg"
            sourceSize.width: width
            sourceSize.height: height
            smooth: true
        }

        Rectangle {
            id: track
            width: Math.round(wordmark.width * 0.75)
            height: Math.max(4, Math.round(wordmark.width * 0.025))
            radius: height / 2
            anchors.horizontalCenter: parent.horizontalCenter
            y: wordmark.height + group.gap
            color: "#262B38"   // line: the grey track

            Rectangle {
                id: fill
                readonly property real progress: Math.max(0, Math.min(1, root.stage / root.stages))
                height: parent.height
                radius: parent.radius
                width: progress > 0 ? Math.max(height, Math.round(parent.width * progress)) : 0
                visible: width > 0
                color: "#3CC8C4"   // lagoon: loading
                Behavior on width {
                    enabled: !root.calm
                    NumberAnimation {
                        duration: Kirigami.Units.longDuration * 2
                        easing.type: Easing.OutCubic
                    }
                }
            }
        }
    }
}
