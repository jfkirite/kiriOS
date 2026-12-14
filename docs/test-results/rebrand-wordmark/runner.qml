import QtQuick
import QtQuick.Window
Window {
    id: win
    property var args: Qt.application.arguments
    property int n: args.length
    width: parseInt(args[n - 4]); height: parseInt(args[n - 3])
    property string outdir: args[n - 2]
    visible: true
    color: "black"
    property int idx: 0
    Loader { id: l; anchors.fill: parent; source: "file://" + win.args[win.n - 1] }
    Timer { id: t; interval: 1800; running: l.status === Loader.Ready; repeat: false
        onTriggered: {
            // Not activatedInCalamares: its 15 s auto-advance would flip page 10 back to page 1 before the grab.
            if (win.idx === 0) { l.item.tick = 140; }
            l.item.grabToImage(function(r) {
                var f = win.outdir + "/slide-" + (win.idx + 1 < 10 ? "0" : "") + (win.idx + 1) + "-" + win.width + "x" + win.height + ".png";
                r.saveToFile(f); console.log("saved " + f);
                win.idx += 1;
                if (win.idx >= l.item.slides.length) { Qt.quit(); return; }
                l.item.currentSlide = win.idx; t.restart();
            });
        }
    }
}
