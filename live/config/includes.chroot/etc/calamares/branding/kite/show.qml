/* KiteOS installer slideshow (the Install page) — same structure as Debian
 * 13's own (calamares-settings-debian), which is known to render in this
 * Calamares. Each slide is a KiteOS card: white, 8 px corners, a 1 px soft
 * line, a semibold title twice the desktop's text size and words a little
 * larger than it (20 and 11 pt at 10 pt), in Inter, on the page's grey.
 * Only QtQuick is imported (that is what the ISO has). */
import QtQuick 2.0;
import calamares.slideshow 1.0;

Presentation
{
    id: presentation

    // The page's own grey behind the card (Qt's palette: the GTK theme's).
    SystemPalette { id: pal; colorGroup: SystemPalette.Active }
    Rectangle { anchors.fill: parent; color: pal.window; z: -1 }

    Timer {
        interval: 15000
        repeat: true
        onTriggered: presentation.goToNextSlide()
    }

    // The pages' text size (GTK's font with the text scale, through Qt).
    // QML's font has pointSize and pixelSize, no pointSizeF (as in
    // calamares-sidebar.qml).
    readonly property font appFont: Qt.application.font
    readonly property real base: appFont.pointSize > 0 ? appFont.pointSize
                                 : (appFont.pixelSize > 0 ? appFont.pixelSize * 0.75 : 10)

    component Card: Rectangle {
        property alias title: heading.text
        property alias body: words.text
        property bool logo: false
        anchors.centerIn: parent
        width: Math.min(parent.width - 48, 600)
        height: column.height + 48
        radius: 8
        color: "#ffffff"
        border.color: Qt.rgba(0, 0, 0, 0.08)
        border.width: 1

        Column {
            id: column
            x: 24
            y: 24
            width: parent.width - 48
            spacing: 12

            Image {
                visible: logo
                source: "kite-logo.png"
                width: 48; height: 48
                fillMode: Image.PreserveAspectFit
                smooth: true
            }
            Text {
                id: heading
                width: parent.width
                wrapMode: Text.WordWrap
                color: "#1b1b1b"
                font.family: "Inter"
                font.pointSize: presentation.base * 2
                font.weight: Font.DemiBold
            }
            Text {
                id: words
                width: parent.width
                wrapMode: Text.WordWrap
                textFormat: Text.StyledText
                lineHeight: 1.25
                color: Qt.rgba(0, 0, 0, 0.72)
                font.family: "Inter"
                font.pointSize: presentation.base * 1.1
            }
        }
    }

    Slide {
        Card {
            logo: true
            title: qsTr("Welcome to KiteOS")
            body: qsTr("A light Debian 13 desktop for laptops and desktop computers.<br/>" +
                       "The installation runs by itself and takes about 10–15 minutes.")
        }
    }
    Slide {
        Card {
            title: qsTr("Only what your computer needs")
            body: qsTr("KiteOS keeps the Wi-Fi, graphics and sound firmware this computer uses.<br/>" +
                       "New hardware later? Plug this USB stick in again and open <b>Drivers</b>.")
        }
    }
    Slide {
        Card {
            title: qsTr("Hibernation built in")
            body: qsTr("Close the lid to sleep; after an hour KiteOS hibernates, so a flat battery never loses your work.<br/>" +
                       "Use <b>App Centre</b> to keep apps and their data on a USB or SD disk.")
        }
    }
}
