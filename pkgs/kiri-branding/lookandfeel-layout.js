// kiriOS default desktop layout (look-and-feel org.kirios.desktop), used once
// when a user's Plasma starts for the first time (also the live session).
// It is Plasma's own default panel (template org.kde.plasma.desktop.defaultPanel,
// plasma-desktop 6.8; GPL-2.0-or-later) plus one widget: the weather for
// Rarotonga, next to the clock.
//
// Weather (checked 2026-12-10 against kdeplasma-addons 6.8.4): no weather
// provider's search finds Rarotonga or anywhere in the Cook Islands (BBC knows
// only the country, and the widget hides results without a region; the DWD
// list skips stations whose number starts with 9, such as Rarotonga 91843;
// NOAA and Environment Canada cover only their own countries). The BBC
// forecast for the BBC place "Cook Islands" (id 1899402, on Rarotonga) works,
// so we set it here directly. USER-GUIDE §2: how to change it.

var panel = new Panel
var panelScreen = panel.screen

panel.height = 2 * Math.ceil(gridUnit * 2.5 / 2)

const maximumAspectRatio = 21/9;
if (panel.formFactor === "horizontal") {
    const geo = screenGeometry(panelScreen);
    const maximumWidth = Math.ceil(geo.height * maximumAspectRatio);
    if (geo.width > maximumWidth) {
        panel.alignment = "center";
        panel.minimumLength = maximumWidth;
        panel.maximumLength = maximumWidth;
    }
}

panel.addWidget("org.kde.plasma.kickoff")
panel.addWidget("org.kde.plasma.pager")
panel.addWidget("org.kde.plasma.icontasks")
panel.addWidget("org.kde.plasma.marginsseparator")

// Input Method Panel for the languages Plasma's own template lists.
var langIds = ["as", "bn", "bo", "brx", "doi", "gu", "hi", "ja", "kn", "ko", "kok", "ks",
               "lep", "mai", "ml", "mni", "mr", "ne", "or", "pa", "sa", "sat", "sd", "si",
               "ta", "te", "th", "ur", "vi", "zh_CN", "zh_TW"]
if (langIds.indexOf(languageId) != -1) {
    panel.addWidget("org.kde.plasma.kimpanel");
}

var weather = panel.addWidget("org.kde.plasma.weather")
weather.currentConfigGroup = ["WeatherStation"]
weather.writeConfig("provider", "bbcukmet")
weather.writeConfig("placeInfo", "Rarotonga, Cook Islands|1899402")
weather.writeConfig("placeDisplayName", "Rarotonga")
weather.writeConfig("updateInterval", 60)
weather.currentConfigGroup = ["Appearance"]
weather.writeConfig("showTemperatureInCompactMode", true)

panel.addWidget("org.kde.plasma.systemtray")
panel.addWidget("org.kde.plasma.digitalclock")
panel.addWidget("org.kde.plasma.showdesktop")

var desktopsArray = desktopsForActivity(currentActivity());
for (var j = 0; j < desktopsArray.length; j++) {
    desktopsArray[j].wallpaperPlugin = 'org.kde.image';
}
