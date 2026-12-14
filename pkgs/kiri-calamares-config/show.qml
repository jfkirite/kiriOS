/* kiriOS installer slideshow, shown while kiriOS is being installed.
 *
 *   SPDX-License-Identifier: GPL-3.0-or-later
 *
 * Calamares 3.4 QML slideshow, slideshowAPI 2 (branding.desc): Calamares
 * sets activatedInCalamares and calls onActivate() when the install starts,
 * onLeave() when it ends. Presentation and Slide come from Calamares' own
 * "calamares.slideshow" module (/usr/share/calamares/qml/calamares/slideshow).
 * QtQuick and QtQuick.Shapes are both part of qt6-declarative (a Calamares
 * dependency), so nothing extra is needed on the ISO.
 *
 * Plain English for people who have never installed an operating system.
 * Every text is in qsTr() so it can be translated (Cook Islands Maori later,
 * by a native speaker; never machine-translated).
 *
 * Look: each page has its own dark Pacific colour gradient (white text on it
 * passes WCAG AA, contrast >= 5:1), a small picture drawn here in QML (our
 * own artwork, no image files), a calm moving sea at the bottom and the
 * kiriOS wordmark in the top right corner.
 * Old PCs: one 20-per-second timer drives all movement (the sea, the
 * gentle float of the picture) and it stops whenever the slideshow is not
 * showing. Nothing flashes or blinks.
 * Calm (no motion; owner 2026-12-13: the sea is allowed scenery, plus a calm
 * option): when the live session was started with the boot entry "calm, no
 * motion" (kiri.calm=1) or with speech (accessibility=on), kiri-calm.service
 * writes /run/kiri/calm.qml. Then the timer never runs (the sea and the
 * picture stand still) and a page only fades in (150 ms, no slide or pop).
 * On pages whose colour is close to coral (02, 08, 10) a darker patch of the
 * page colour sits behind the wordmark, so "OS" stays readable (>= 4.5:1).
 * kiri brand (docs/branding/kiri-brand, 2026-12-10): every page gradient ends in
 * night #0A0C12; text is sand #F6EFE3; accents coral #F2784B (kiriOS) and
 * lagoon #3CC8C4; sea layers lagoon, deep lagoon #0A6E70 and ocean #0B3954.
 * 2026-12-13 "Wordmark only": no vaka, no k; the logo is the kiriOS wordmark
 * ("kiri" sand + "OS" coral, path data from the kit, block written by
 * docs/branding/kiri-brand/tools/kirios-art.py between its markers). Extra
 * picture colours: sun #F9C74F, hibiscus #E0457B, leaf #5DBB63.
 */

import QtQuick
import QtQuick.Shapes
import calamares.slideshow 1.0

Presentation {
    id: presentation

    // Size unit: 1 at 800x450, grows with the window.
    readonly property real u: Math.max(0.6, Math.min(width / 800, height / 450))
    // Animation clock (steps of 50 ms), only while the slideshow is shown.
    property real tick: 0
    readonly property real waveTop: height - 50 * u
    // Calm (no motion): the flag file exists only when the live session was
    // started calm (see the top of this file). A missing file just leaves the
    // Loader in the Error state.
    Loader {
        id: calmFlag
        visible: false
        source: "file:///run/kiri/calm.qml"
    }
    property bool calm: calmFlag.status === Loader.Ready

    Timer {
        interval: 50
        repeat: true
        running: presentation.activatedInCalamares && presentation.visible && !presentation.calm
        onTriggered: presentation.tick += 1
    }

    // Show each page long enough to read it slowly.
    Timer {
        interval: 15000
        repeat: true
        running: presentation.activatedInCalamares
        onTriggered: presentation.goToNextSlide()
    }

    // Behind everything (seen for a moment while a page fades in).
    Rectangle {
        anchors.fill: parent
        color: "#0A0C12"
        z: -1
    }

    // A filled or stroked shape from SVG path data, in the 100x100 picture box.
    component Pth: Shape {
        id: pth
        property string d
        property color fill: "transparent"
        property color stroke: "transparent"
        property real sw: -1
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            fillColor: pth.fill
            strokeColor: pth.stroke
            strokeWidth: pth.sw
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: pth.d }
        }
    }

    // A rounded block in the picture box.
    component Blk: Rectangle {
        property real bx
        property real by
        x: bx
        y: by
        radius: 3
        antialiasing: true
    }

    // One page: gradient background, heading, a few short points, a picture.
    component KiriSlide: Slide {
        id: kslide
        property string heading
        property var points: []
        property color c1: "#0B3954"
        property color c2: "#0A0C12"
        property color accent: "#F2784B"
        // A darker shade of c1 behind the wordmark (pages close to coral only).
        property color logoShade: "transparent"
        property Component art
        property real shift: 0
        property real pop: 1

        x: 0
        y: 0
        width: presentation.width
        height: presentation.height

        onVisibleChanged: if (visible) (presentation.calm ? calmIntro : intro).restart()
        ParallelAnimation {
            id: intro
            NumberAnimation { target: kslide; property: "opacity"; from: 0; to: 1; duration: 450 }
            NumberAnimation { target: kslide; property: "shift"; from: 36; to: 0; duration: 800; easing.type: Easing.OutCubic }
            NumberAnimation { target: kslide; property: "pop"; from: 0.82; to: 1; duration: 900; easing.type: Easing.OutBack }
        }
        // Calm: a short fade only, nothing slides or grows.
        NumberAnimation { id: calmIntro; target: kslide; property: "opacity"; from: 0; to: 1; duration: 150 }

        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0.0; color: kslide.c1 }
                GradientStop { position: 1.0; color: kslide.c2 }
            }
        }
        // Soft glow behind the picture.
        Rectangle {
            width: 300 * presentation.u
            height: width
            radius: width / 2
            x: kslide.width * 0.80 - width / 2
            y: kslide.height * 0.40 - height / 2
            color: "#FFFFFF"
            opacity: 0.07
        }
        // Behind the wordmark (which is 104 u wide, 29 u high, 22 u from the
        // right and 18 u from the top): a soft edge, then the darker page colour.
        Rectangle {
            visible: kslide.logoShade.a > 0
            width: 148 * presentation.u
            height: 61 * presentation.u
            radius: height / 2
            x: kslide.width - 22 * presentation.u - 104 * presentation.u - 22 * presentation.u
            y: 2 * presentation.u
            color: kslide.logoShade
            opacity: 0.5
        }
        Rectangle {
            visible: kslide.logoShade.a > 0
            width: 132 * presentation.u
            height: 49 * presentation.u
            radius: height / 2
            x: kslide.width - 22 * presentation.u - 104 * presentation.u - 14 * presentation.u
            y: 8 * presentation.u
            color: kslide.logoShade
        }

        Column {
            id: textColumn
            x: kslide.width * 0.06 + kslide.shift * presentation.u
            y: kslide.height * 0.07
            width: kslide.width * 0.58
            spacing: 9 * presentation.u
            opacity: kslide.opacity
            // Long text (or a longer translation) shrinks to stay above the sea.
            transformOrigin: Item.TopLeft
            scale: Math.min(1, (presentation.waveTop - 46 * presentation.u - y) / Math.max(1, height))

            Text {
                width: parent.width
                text: kslide.heading
                color: "#F6EFE3"
                font.pixelSize: 33 * presentation.u
                font.bold: true
                wrapMode: Text.WordWrap
                maximumLineCount: 2
            }
            Rectangle {
                width: 64 * presentation.u
                height: 5 * presentation.u
                radius: height / 2
                color: kslide.accent
            }
            Item { width: 1; height: 2 * presentation.u }
            Repeater {
                model: kslide.points
                Item {
                    width: textColumn.width
                    height: line.height
                    Rectangle {
                        width: 9 * presentation.u
                        height: width
                        radius: width / 2
                        y: 8 * presentation.u
                        color: kslide.accent
                    }
                    Text {
                        id: line
                        x: 22 * presentation.u
                        width: parent.width - x
                        text: modelData
                        color: "#F6EFE3"
                        font.pixelSize: 20 * presentation.u
                        lineHeight: 1.15
                        wrapMode: Text.WordWrap
                    }
                }
            }
        }

        // The picture, drawn in a 100x100 box, floating gently.
        Item {
            width: 100
            height: 100
            scale: 2.1 * presentation.u * kslide.pop
            transformOrigin: Item.Center
            x: kslide.width * 0.80 - 50
            y: kslide.height * 0.40 - 50 + 3 * presentation.u * Math.sin(presentation.tick / 16)
            Loader {
                anchors.fill: parent
                sourceComponent: kslide.art
                active: kslide.visible
            }
        }
    }

    // ---------------------------------------------------------------- pages

    KiriSlide {
        heading: qsTr("Welcome to kiriOS")
        c1: "#0B3954"; c2: "#0A0C12"; accent: "#F2784B"
        points: [
            qsTr("kiriOS is now being copied onto this computer. No internet is needed."),
            qsTr("This takes a while. Keep the computer switched on, and plug a laptop in to power."),
            qsTr("These pages show what kiriOS can do. Click a page to see the next one.")
        ]
        art: Component { Item {
            Rectangle { x: 50; y: 2; width: 44; height: 44; radius: 22; color: "#F9C74F"; opacity: 0.3 }
            Rectangle { x: 56; y: 8; width: 32; height: 32; radius: 16; color: "#F9C74F" }
            Pth { d: "M4 92 Q50 60 96 92 Z"; fill: "#F6EFE3" }
            Pth { d: "M44 80 Q42 60 50 40"; stroke: "#8B5A2B"; sw: 4 }
            Pth { d: "M50 40 Q36 30 22 42 Q38 36 50 43 Z"; fill: "#5DBB63" }
            Pth { d: "M50 40 Q62 25 78 32 Q62 34 50 43 Z"; fill: "#5DBB63" }
            Pth { d: "M50 40 Q46 23 36 17 Q50 25 51 42 Z"; fill: "#4CA552" }
            Pth { d: "M50 40 Q70 39 74 56 Q64 45 50 43 Z"; fill: "#4CA552" }
        } }
    }

    KiriSlide {
        heading: qsTr("Office documents")
        c1: "#0A6E70"; c2: "#0A0C12"; accent: "#3CC8C4"; logoShade: "#05383A"
        points: [
            qsTr("LibreOffice opens and saves Word, Excel and PowerPoint files."),
            qsTr("Sending a file to someone with Microsoft Office? Use File > Save As and choose the Word, Excel or PowerPoint format (.docx, .xlsx, .pptx)."),
            qsTr("Matching fonts keep your documents looking the same.")
        ]
        art: Component { Item {
            Blk { bx: 46; by: 6; width: 40; height: 52; color: "#F2784B"; rotation: 10
                Rectangle { x: 6; y: 8; width: 28; height: 18; radius: 2; color: "#FFFFFF"; opacity: 0.85 } }
            Blk { bx: 30; by: 16; width: 40; height: 52; color: "#5DBB63"; rotation: -6
                Grid { x: 5; y: 8; columns: 3; spacing: 2
                    Repeater { model: 12; Rectangle { width: 8.6; height: 6; color: "#FFFFFF"; opacity: 0.85 } } } }
            Blk { bx: 14; by: 32; width: 44; height: 58; color: "#FFFFFF"
                Rectangle { width: parent.width; height: 9; radius: 3; color: "#0A6E70" }
                Column { x: 6; y: 16; spacing: 6
                    Repeater { model: [30, 32, 24, 32, 18]
                        Rectangle { width: modelData; height: 3; radius: 1.5; color: "#9AA5B1" } } } }
        } }
    }

    KiriSlide {
        heading: qsTr("PDFs and printing")
        c1: "#3B2366"; c2: "#0A0C12"; accent: "#F2784B"
        points: [
            qsTr("Okular opens PDF files. It can also fill in PDF forms and sign them."),
            qsTr("Most printers and scanners are found by themselves."),
            qsTr("Paper size is A4."),
            qsTr("Open Welcome to kiriOS, Printer or scanner, for help with printing and scanning.")
        ]
        art: Component { Item {
            Blk { bx: 26; by: 8; width: 48; height: 36; color: "#FFFFFF" }
            Blk { bx: 8; by: 38; width: 84; height: 34; radius: 7; color: "#F6EFE3" }
            Blk { bx: 20; by: 62; width: 60; height: 5; radius: 2; color: "#0B3954" }
            Rectangle { x: 78; y: 45; width: 7; height: 7; radius: 3.5; color: "#5DBB63" }
            Blk { bx: 26; by: 64; width: 48; height: 32; color: "#FFFFFF" }
            Pth { d: "M32 86 Q36 76 40 86 T48 86 T56 85 T66 80"; stroke: "#3B2366"; sw: 2.5 }
            Pth { d: "M30 74 H70"; stroke: "#9AA5B1"; sw: 2 }
        } }
    }

    KiriSlide {
        heading: qsTr("More apps from Discover")
        c1: "#8A2449"; c2: "#0A0C12"; accent: "#3CC8C4"
        points: [
            qsTr("Discover is the app store. You find it in the start menu."),
            qsTr("Add programs such as Zoom, OnlyOffice or WhatsApp."),
            qsTr("Discover shows how big each download is before it starts, so you stay in control of your data.")
        ]
        art: Component { Item {
            Blk { bx: 10; by: 10; width: 36; height: 36; radius: 9; color: "#F2784B" }
            Blk { bx: 54; by: 10; width: 36; height: 36; radius: 9; color: "#3CC8C4" }
            Blk { bx: 10; by: 54; width: 36; height: 36; radius: 9; color: "#F9C74F" }
            Blk { bx: 54; by: 54; width: 36; height: 36; radius: 9; color: "#E0457B" }
            // A hibiscus flower on the first tile.
            Repeater { model: 5
                Rectangle { x: 22; y: 15; width: 12; height: 14; radius: 6; color: "#FFFFFF"
                    transformOrigin: Item.Bottom; rotation: index * 72 } }
            Rectangle { x: 25.5; y: 25.5; width: 5; height: 5; radius: 2.5; color: "#F9C74F" }
            Rectangle { x: 62; y: 62; width: 34; height: 34; radius: 17; color: "#FFFFFF" }
            Pth { d: "M79 69 V87 M71 80 L79 88 L87 80"; stroke: "#8A2449"; sw: 4.5 }
        } }
    }

    KiriSlide {
        heading: qsTr("Games with Steam")
        c1: "#1B1446"; c2: "#0A0C12"; accent: "#3CC8C4"
        points: [
            qsTr("Steam is in the start menu under Games."),
            qsTr("The first time it opens, Steam downloads about 300 MB and asks you to sign in."),
            qsTr("GameMode is built in: games that use it get the full speed of your computer."),
            qsTr("Game controllers work when you plug them in.")
        ]
        art: Component { Item {
            Repeater { model: [[6, 8], [30, 2], [88, 14], [70, 4], [14, 26]]
                Rectangle { x: modelData[0]; y: modelData[1]; width: 2.5; height: 2.5; radius: 1.25; color: "#FFFFFF"; opacity: 0.7 } }
            Pth { d: "M24 34 H76 Q94 34 96 58 Q98 82 84 82 Q76 82 70 70 H30 Q24 82 16 82 Q2 82 4 58 Q6 34 24 34 Z"; fill: "#F6EFE3" }
            Blk { bx: 17; by: 50; width: 20; height: 7; radius: 2; color: "#1B1446" }
            Blk { bx: 23.5; by: 43.5; width: 7; height: 20; radius: 2; color: "#1B1446" }
            Rectangle { x: 68; y: 40; width: 9; height: 9; radius: 4.5; color: "#F2784B" }
            Rectangle { x: 78; y: 49; width: 9; height: 9; radius: 4.5; color: "#3CC8C4" }
            Rectangle { x: 68; y: 58; width: 9; height: 9; radius: 4.5; color: "#F9C74F" }
            Rectangle { x: 58; y: 49; width: 9; height: 9; radius: 4.5; color: "#E0457B" }
        } }
    }

    KiriSlide {
        heading: qsTr("Steam tips")
        c1: "#23305E"; c2: "#0A0C12"; accent: "#F2784B"
        points: [
            qsTr("Games are big (10 to 100 GB). Download them on an unlimited connection, not on mobile data."),
            qsTr("Store videos not smooth? Open Steam > Settings > Interface."),
            qsTr("Turn on GPU accelerated rendering in web views and hardware video decoding. Restart Steam.")
        ]
        art: Component { Item {
            Blk { bx: 6; by: 12; width: 88; height: 58; radius: 6; color: "#F6EFE3" }
            Blk { bx: 11; by: 17; width: 78; height: 48; radius: 3
                gradient: Gradient {
                    GradientStop { position: 0; color: "#3CC8C4" }
                    GradientStop { position: 1; color: "#0A6E70" } } }
            Pth { d: "M43 29 L61 41 L43 53 Z"; fill: "#FFFFFF" }
            Blk { bx: 42; by: 70; width: 16; height: 10; radius: 0; color: "#F6EFE3" }
            Blk { bx: 28; by: 79; width: 44; height: 6; radius: 3; color: "#F6EFE3" }
        } }
    }

    KiriSlide {
        heading: qsTr("USB sticks, phones and drives")
        c1: "#0B5E52"; c2: "#0A0C12"; accent: "#F2784B"
        points: [
            qsTr("Plug in a USB stick, SD card or phone and it opens by itself."),
            qsTr("Your drives show in the Dolphin file manager."),
            qsTr("Before you pull a stick out, click Safely remove next to it in Dolphin."),
            qsTr("Phones: unlock the phone and choose File transfer on it.")
        ]
        art: Component { Item {
            Blk { bx: 24; by: 10; width: 20; height: 22; radius: 2; color: "#D9DEE3"
                Rectangle { x: 4; y: 6; width: 4; height: 4; color: "#0B3954" }
                Rectangle { x: 12; y: 6; width: 4; height: 4; color: "#0B3954" } }
            Blk { bx: 18; by: 30; width: 32; height: 58; radius: 7; color: "#F2784B"
                Rectangle { x: 10; y: 36; width: 12; height: 12; radius: 6; color: "#FFFFFF"; opacity: 0.8 } }
            Blk { bx: 58; by: 22; width: 32; height: 64; radius: 7; color: "#F6EFE3"
                Rectangle { x: 3; y: 7; width: 26; height: 46; radius: 2; color: "#3CC8C4" }
                Rectangle { x: 12; y: 56; width: 8; height: 4; radius: 2; color: "#9AA5B1" } }
        } }
    }

    KiriSlide {
        heading: qsTr("Typing ā ē ī ō ū")
        c1: "#A63D1C"; c2: "#0A0C12"; accent: "#3CC8C4"; logoShade: "#4A1B0C"
        points: [
            qsTr("Switch to the Māori keyboard (macrons): press Win+Space, or click \"us\" at the bottom right of the screen."),
            qsTr("Then hold the right Alt key (next to the space bar) and press the vowel."),
            qsTr("For example: right Alt and a types ā."),
            qsTr("Press Win+Space again to go back.")
        ]
        art: Component { Item {
            Blk { bx: 2; by: 8; width: 44; height: 32; radius: 6; color: "#F6EFE3"
                Text { anchors.centerIn: parent; text: "Alt"; color: "#0B3954"; font.pixelSize: 15; font.bold: true } }
            Text { x: 49; y: 10; text: "+"; color: "#FFFFFF"; font.pixelSize: 22; font.bold: true }
            Blk { bx: 64; by: 8; width: 32; height: 32; radius: 6; color: "#F6EFE3"
                Text { anchors.centerIn: parent; text: "a"; color: "#0B3954"; font.pixelSize: 18; font.bold: true } }
            Pth { d: "M50 46 V58 M44 53 L50 59 L56 53"; stroke: "#FFFFFF"; sw: 3.5 }
            Rectangle { x: 28; y: 62; width: 44; height: 36; radius: 18; color: "#F9C74F"
                Text { anchors.centerIn: parent; text: "ā"; color: "#0B3954"; font.pixelSize: 28; font.bold: true } }
        } }
    }

    KiriSlide {
        heading: qsTr("Updates ask first")
        c1: "#1F5B3A"; c2: "#0A0C12"; accent: "#F2784B"
        points: [
            qsTr("kiriOS never downloads updates without asking you."),
            qsTr("It shows how much data an update needs before it starts."),
            qsTr("On mobile data or a hotspot it waits until you say yes.")
        ]
        art: Component { Item {
            Pth { d: "M28 60 Q12 60 12 47 Q12 33 28 34 Q32 16 50 16 Q68 16 72 32 Q88 32 88 47 Q88 60 72 60 Z"; fill: "#F6EFE3" }
            Pth { d: "M50 30 V52 M40 43 L50 53 L60 43"; stroke: "#1F5B3A"; sw: 6 }
            Rectangle { x: 20; y: 68; width: 60; height: 22; radius: 11; color: "#F9C74F"
                Text { anchors.centerIn: parent; text: "450 MB"; color: "#0B3954"; font.pixelSize: 12; font.bold: true } }
        } }
    }

    KiriSlide {
        heading: qsTr("Safety copies")
        c1: "#B4441E"; c2: "#0A0C12"; accent: "#3CC8C4"; logoShade: "#4F1D0D"
        points: [
            qsTr("Before every update, kiriOS makes a safety copy of the system."),
            qsTr("If the power goes off during an update, the computer starts from the safety copy by itself."),
            qsTr("Changed your mind about an update? Use Undo in the Updates window.")
        ]
        art: Component { Item {
            Pth { d: "M50 6 L86 19 Q86 62 50 94 Q14 62 14 19 Z"; fill: "#F6EFE3" }
            Pth { d: "M33 50 L46 63 L68 36"; stroke: "#2E8B57"; sw: 8 }
        } }
    }

    // ------------------------------------------------- the sea

    // One wave layer, twice as wide as needed, slid left in a loop.
    component Wave: Shape {
        id: wave
        property real len: 200 * presentation.u
        property real amp: 8 * presentation.u
        property real speed: 1
        property color fill
        width: presentation.width + len
        height: presentation.height - y
        x: -((presentation.tick * speed * presentation.u) % len)
        preferredRendererType: Shape.CurveRenderer
        function wavePath(w, h, a, l) {
            var s = "M0 " + a;
            var px = 0;
            for (; px < w; px += l) {
                s += " Q" + (px + l / 4) + " 0 " + (px + l / 2) + " " + a
                   + " Q" + (px + 3 * l / 4) + " " + (2 * a) + " " + (px + l) + " " + a;
            }
            return s + " L" + px + " " + h + " L0 " + h + " Z";
        }
        ShapePath {
            fillColor: wave.fill
            strokeWidth: -1
            PathSvg { path: wave.wavePath(wave.width, wave.height, wave.amp, wave.len) }
        }
    }

    Wave { y: presentation.waveTop; fill: "#663CC8C4"; speed: 0.6; len: 260 * presentation.u }

    Wave { y: presentation.waveTop + 14 * presentation.u; fill: "#990A6E70"; speed: 1.1; len: 200 * presentation.u }
    Wave { y: presentation.waveTop + 30 * presentation.u; fill: "#CC0B3954"; speed: 1.6; len: 150 * presentation.u; amp: 6 * presentation.u }

    // The kiriOS wordmark, top right on every page (kiri brand: the logo is the word only).
    // @kiri-wordmark-begin (written by docs/branding/kiri-brand/tools/kirios-art.py from wordmark-paths.json; do not edit)
    Item {
        id: wordmark
        width: 276.73
        height: 76.90
        scale: 104 * presentation.u / width
        transformOrigin: Item.TopRight
        x: presentation.width - width - 22 * presentation.u
        y: 18 * presentation.u
        Shape {
            x: -5.5
            y: 75.7
            preferredRendererType: Shape.CurveRenderer
            ShapePath { fillColor: "#F6EFE3"; fillRule: ShapePath.WindingFill; strokeWidth: -1; PathSvg { path: "M5.5 0V-75.7H20.5V-27.2L14.9 -29L39 -54.6H57.5L37.7 -32.6L57.4 0H40.4L23.9 -27.7L32.6 -29.9L15.9 -11.7L20.5 -20.4V0ZM59.6 0V-54.6H74.6V0ZM59.6 -59.5V-74.5H74.6V-59.5ZM81.1 0V-54.6H95.1V-41.5L94.1 -43.4Q95.9 -50.3 100.05 -52.75Q104.2 -55.2 109.9 -55.2H113.1V-42.2H108.4Q102.9 -42.2 99.5 -38.85Q96.1 -35.5 96.1 -29.4V0ZM115.2 0V-54.6H130.2V0ZM115.2 -59.5V-74.5H130.2V-59.5Z" } }
            ShapePath { fillColor: "#F2784B"; fillRule: ShapePath.WindingFill; strokeWidth: -1; PathSvg { path: "M180.6 1.2Q172.35 1.2 165.26 -1.69Q158.17 -4.58 152.89 -9.8Q147.6 -15.03 144.62 -22.04Q141.65 -29.05 141.65 -37.3Q141.65 -45.55 144.59 -52.56Q147.52 -59.58 152.81 -64.76Q158.1 -69.95 165.19 -72.83Q172.27 -75.7 180.6 -75.7Q188.92 -75.7 196.01 -72.81Q203.1 -69.92 208.39 -64.74Q213.68 -59.55 216.61 -52.55Q219.55 -45.55 219.55 -37.3Q219.55 -29.05 216.57 -22.04Q213.6 -15.03 208.31 -9.8Q203.02 -4.58 195.94 -1.69Q188.85 1.2 180.6 1.2ZM180.6 -11.18Q186.05 -11.18 190.65 -13.12Q195.25 -15.08 198.7 -18.59Q202.15 -22.1 204.04 -26.88Q205.93 -31.65 205.93 -37.3Q205.93 -42.93 204.04 -47.66Q202.15 -52.4 198.7 -55.95Q195.25 -59.5 190.65 -61.41Q186.05 -63.33 180.6 -63.33Q175.15 -63.33 170.55 -61.41Q165.95 -59.5 162.5 -55.95Q159.05 -52.4 157.16 -47.66Q155.27 -42.93 155.27 -37.3Q155.27 -31.65 157.16 -26.88Q159.05 -22.1 162.5 -18.59Q165.95 -15.08 170.56 -13.12Q175.17 -11.18 180.6 -11.18ZM256.25 1.2Q249.22 1.2 243.16 -1.39Q237.1 -3.98 232.76 -8.64Q228.43 -13.3 226.35 -19.48L237.68 -24.43Q240.43 -17.95 245.51 -14.34Q250.6 -10.73 257 -10.73Q260.6 -10.73 263.24 -11.86Q265.88 -13 267.35 -15.01Q268.82 -17.03 268.82 -19.75Q268.82 -23.08 266.88 -25.21Q264.93 -27.35 260.98 -28.58L246.68 -33.18Q238.03 -35.93 233.59 -41.29Q229.15 -46.65 229.15 -54Q229.15 -60.43 232.31 -65.31Q235.47 -70.2 241.12 -72.95Q246.78 -75.7 254.07 -75.7Q260.77 -75.7 266.39 -73.36Q272 -71.03 276.04 -66.88Q280.07 -62.73 282.05 -57.08L270.85 -52.1Q268.68 -57.65 264.26 -60.71Q259.85 -63.78 254.1 -63.78Q250.7 -63.78 248.09 -62.65Q245.47 -61.53 244.05 -59.44Q242.62 -57.35 242.62 -54.6Q242.62 -51.5 244.62 -49.12Q246.62 -46.75 250.68 -45.48L264.35 -41.15Q273.3 -38.33 277.76 -33.2Q282.23 -28.08 282.23 -20.6Q282.23 -14.23 278.91 -9.3Q275.6 -4.38 269.77 -1.59Q263.95 1.2 256.25 1.2Z" } }
        }
    }
    // @kiri-wordmark-end

    // Page dots: which page is showing.
    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 10 * presentation.u
        spacing: 8 * presentation.u
        Repeater {
            model: presentation.slides.length
            Rectangle {
                width: 9 * presentation.u
                height: width
                radius: width / 2
                color: index === presentation.currentSlide ? "#F2784B" : "#F6EFE3"
                opacity: index === presentation.currentSlide ? 1 : 0.4
            }
        }
    }

    // slideshowAPI 2: start from the first page whenever the install begins.
    function onActivate() {
        presentation.currentSlide = 0;
    }

    function onLeave() {
    }
}
