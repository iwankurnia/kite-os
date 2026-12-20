/* KiteOS installer side bar (branding.desc: sidebar: qml), drawn like the
 * side bar of KiteOS Settings (docs/DESKTOP2.md): the logo and the
 * installer's name small at the top, then one 36 px row per step with a
 * 16 px icon and its name, left-aligned. The step on screen has the
 * accent's soft fill (14 % of it, 5 px corners, no marker bar); steps not
 * reached yet are muted. Colours come from the application palette, which
 * Qt fills from the desktop's GTK theme (the wallpaper's accent), so the
 * row matches the accent of the Next button.
 *
 * Only QtQuick itself is imported (qml6-module-qtquick is on the ISO,
 * QtQuick.Layouts is not). The icons are PNG files beside this one (no
 * SVG image plug-in needed), rendered from the KiteOS icon theme.
 */
import io.calamares.ui 1.0
import io.calamares.core 1.0

import QtQuick 2.15

Rectangle {
    id: sideBar
    anchors.fill: parent
    color: pal.window

    SystemPalette { id: pal; colorGroup: SystemPalette.Active }

    // Icons by the step's English name; any other name (another language)
    // by its place in settings.conf's sequence, which is this order.
    readonly property var byName: ({
        "Welcome": "step-welcome.png", "Location": "step-location.png",
        "Keyboard": "step-keyboard.png", "Partitions": "step-partitions.png",
        "Users": "step-users.png", "Summary": "step-summary.png",
        "Install": "step-install.png", "Finish": "step-finish.png"
    })
    readonly property var icons: [
        "step-welcome.png", "step-location.png", "step-keyboard.png", "step-partitions.png",
        "step-users.png", "step-summary.png", "step-install.png", "step-finish.png"
    ]
    function iconFor(name, index) {
        if (byName[name] !== undefined)
            return byName[name]
        return index < icons.length ? icons[index] : ""
    }
    readonly property color ink: pal.windowText
    // The desktop's text size: the font the pages' widgets and the style
    // sheet use (GTK's, through Qt's GTK platform theme, so the text scale
    // chosen in Settings is in it). QML's font has pointSize (a real) and
    // pixelSize, no pointSizeF: reading that gave "undefined", so the side
    // bar stayed at 10 pt while the pages grew. A font given in pixels is
    // turned into points at 96 dpi.
    readonly property font appFont: Qt.application.font
    readonly property real base: appFont.pointSize > 0 ? appFont.pointSize
                                 : (appFont.pixelSize > 0 ? appFont.pixelSize * 0.75 : 10)
    readonly property color soft: Qt.rgba(pal.highlight.r, pal.highlight.g, pal.highlight.b, 0.14)

    Row {
        id: header
        x: 16
        y: 16
        height: 32
        spacing: 10

        Image {
            width: 28
            height: 28
            anchors.verticalCenter: parent.verticalCenter
            source: "file:" + Branding.imagePath(Branding.ProductLogo)
            sourceSize.width: 56
            sourceSize.height: 56
            fillMode: Image.PreserveAspectFit
            smooth: true
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: Branding.string(Branding.ProductName)
            color: sideBar.ink
            font.pointSize: sideBar.base * 1.1
            font.weight: Font.DemiBold
        }
    }

    Column {
        id: steps
        anchors.top: header.bottom
        anchors.topMargin: 16
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: 8
        anchors.rightMargin: 8
        spacing: 2

        Repeater {
            model: ViewManager

            Rectangle {
                readonly property bool current: index === ViewManager.currentStepIndex
                readonly property bool ahead: index > ViewManager.currentStepIndex
                width: steps.width
                height: Math.max(36, Math.round(sideBar.base * 3.6))
                radius: 5
                color: current ? sideBar.soft : "transparent"

                Image {
                    id: icon
                    x: 12
                    width: 16
                    height: 16
                    anchors.verticalCenter: parent.verticalCenter
                    source: sideBar.iconFor(display, index)
                    sourceSize.width: 32
                    sourceSize.height: 32
                    smooth: true
                    opacity: parent.ahead ? 0.45 : 0.85
                }
                Text {
                    anchors.left: icon.right
                    anchors.leftMargin: 12
                    anchors.right: parent.right
                    anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    text: display
                    elide: Text.ElideRight
                    color: sideBar.ink
                    opacity: parent.ahead ? 0.55 : 1.0
                    font.pointSize: sideBar.base
                    font.weight: parent.current ? Font.DemiBold : Font.Normal
                }
            }
        }
    }

    /* About (and Debug, when Calamares runs with -d): small flat rows at
     * the bottom, as the side bar's own links. */
    Column {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 8
        spacing: 2

        Repeater {
            model: (typeof debug !== "undefined" && debug.enabled) ? 2 : 1

            Rectangle {
                width: parent.width
                height: 32
                radius: 4
                color: area.containsMouse ? Qt.rgba(sideBar.ink.r, sideBar.ink.g, sideBar.ink.b, 0.06) : "transparent"

                Text {
                    x: 12
                    anchors.verticalCenter: parent.verticalCenter
                    text: index === 0 ? qsTr("About") : qsTr("Debug")
                    color: sideBar.ink
                    opacity: 0.62
                    font.pointSize: sideBar.base * 0.9
                }
                MouseArea {
                    id: area
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: index === 0 ? debug.about() : debug.toggle()
                }
            }
        }
    }
}
