import QtQuick
import QtQuick.Window
// Calm check (audit K-031): two grabs 1 s apart with calm on must be identical.
Window {
    id: win
    property var args: Qt.application.arguments
    property int n: args.length
    width: parseInt(args[n - 4]); height: parseInt(args[n - 3])
    property string outdir: args[n - 2]
    visible: true
    color: "black"
    property int step: 0
    Loader { id: l; anchors.fill: parent; source: "file://" + win.args[win.n - 1] }
    Timer { id: t; interval: 1200; running: l.status === Loader.Ready; repeat: false
        onTriggered: {
            if (win.step === 0) { l.item.calm = true; l.item.activatedInCalamares = true; win.step = 1; t.restart(); return; }
            l.item.grabToImage(function(r) {
                var f = win.outdir + "/calm-" + win.step + "-" + win.width + "x" + win.height + ".png";
                r.saveToFile(f); console.log("saved " + f + " tick=" + l.item.tick);
                win.step += 1;
                if (win.step > 2) { Qt.quit(); return; }
                t.interval = 1000; t.restart();
            });
        }
    }
}
