import QtQuick 2.15
import org.kde.kirigami 2.20 as Kirigami

Item {
    id: wallpaperFader
    property Item clock
    property Item mainStack
    property Item footer
    property Item source
    property url blurredSource: "file:///usr/share/sddm/themes/debian-breeze/lockscreen_blur_1524.png"
    property real factor: 1

    state: "on"

    Behavior on factor {
        NumberAnimation {
            target: wallpaperFader
            property: "factor"
            duration: Kirigami.Units.veryLongDuration * 2
            easing.type: Easing.InOutQuad
        }
    }

    Item {
        id: blurContainer
        anchors.fill: parent
        opacity: wallpaperFader.factor
        visible: opacity > 0

        Image {
            id: blurredImage
            anchors.fill: parent
            fillMode: Image.PreserveAspectCrop
            asynchronous: false
            cache: true
            smooth: true
            source: wallpaperFader.blurredSource
            visible: status === Image.Ready
        }

        Rectangle {
            anchors.fill: parent
            visible: blurredImage.status !== Image.Ready
            color: "#660c0e14"
        }

        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#280c0e14" }
                GradientStop { position: 0.5; color: "#1c0c0e14" }
                GradientStop { position: 1.0; color: "#36080a0e" }
            }
        }
    }

    states: [
        State {
            name: "on"
            PropertyChanges { target: mainStack; opacity: 1 }
            PropertyChanges { target: footer; opacity: 1 }
            PropertyChanges { target: wallpaperFader; factor: 1 }
        },
        State {
            name: "off"
            PropertyChanges { target: mainStack; opacity: 0 }
            PropertyChanges { target: footer; opacity: 0 }
            PropertyChanges { target: wallpaperFader; factor: 0 }
        }
    ]
    transitions: [
        Transition {
            from: "off"; to: "on"
            NumberAnimation {
                targets: [mainStack, footer, clock]
                property: "opacity"
                duration: Kirigami.Units.veryLongDuration
                easing.type: Easing.InOutQuad
            }
        },
        Transition {
            from: "on"; to: "off"
            NumberAnimation {
                targets: [mainStack, footer, clock]
                property: "opacity"
                duration: Kirigami.Units.veryLongDuration
                easing.type: Easing.InOutQuad
            }
        }
    ]
}
