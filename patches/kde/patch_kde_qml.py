#!/usr/bin/env python3
"""Patch SDDM Main.qml, Plasma LockScreenUi.qml, and PAM kde-fingerprint for sheng."""

import pathlib
import re
import sys

ROOTFS = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/")


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if new in text:
        return text
    if old not in text:
        raise RuntimeError(f"Pattern not found for {label}")
    return text.replace(old, new, 1)


def patch_sddm_main_qml() -> None:
    path = ROOTFS / "usr/share/sddm/themes/debian-breeze/Main.qml"
    if not path.is_file():
        print(f"Skip missing {path}")
        return
    txt = path.read_text(encoding="utf-8")

    txt = replace_once(
        txt,
        'import "../breeze"\n',
        'import "../breeze"\nimport org.kde.plasma.plasma5support as Plasma5Support\n',
        "SDDM Plasma5Support import",
    )
    txt = replace_once(
        txt,
        "    property string notificationMessage\n",
        """    Plasma5Support.DataSource {
        id: executable
        engine: "executable"
        connectedSources: []
        onNewData: function(sourceName, data) {
            disconnectSource(sourceName);
        }
    }

    property string notificationMessage\n""",
        "SDDM executable DataSource",
    )
    txt = re.sub(
        r"\bWallpaperFader\s*\{",
        'FrostedWallpaperFader {\n            blurredSource: "file:///usr/share/sddm/themes/debian-breeze/lockscreen_blur_1524.png"',
        txt,
        count=1,
    )
    suspend_block = """                    ActionButton {
                        icon.name: "system-suspend"
                        text: i18ndc("plasma-desktop-sddm-theme", "Suspend to RAM", "Sleep")
                        onClicked: sddm.suspend()
                        enabled: sddm.canSuspend
                    },"""
    screenoff_block = """                    ActionButton {
                        icon.name: "/usr/share/sddm/themes/debian-breeze/display-brightness-off-symbolic.svg"
                        text: "熄屏"
                        onClicked: executable.connectSource("kscreen-doctor --dpms off")
                        enabled: true
                    },"""
    if suspend_block in txt:
        txt = txt.replace(suspend_block, screenoff_block)
    path.write_text(txt, encoding="utf-8")
    print(f"Patched {path}")


def patch_lockscreen_ui() -> None:
    path = ROOTFS / "usr/share/plasma/shells/org.kde.plasma.desktop/contents/lockscreen/LockScreenUi.qml"
    if not path.is_file():
        print(f"Skip missing {path}")
        return
    txt = path.read_text(encoding="utf-8")

    txt = replace_once(
        txt,
        "import org.kde.breeze.components\n",
        "import org.kde.breeze.components\nimport org.kde.plasma.plasma5support as Plasma5Support\n",
        "LockScreenUi Plasma5Support import",
    )
    txt = replace_once(
        txt,
        """    property bool needFingerprintRestart: false
    property int fingerprintRetryCount: 0\n""",
        """    property bool needFingerprintRestart: false
    property int fingerprintRetryCount: 0
    property bool cancellingForFingerprintRestart: false
    property string activeWakeWaitSource: ""
    readonly property string screenStateCmd: "sh -c 'grep -qx On /sys/class/drm/card0-DSI-1/dpms && grep -qx 0 /sys/class/backlight/ktz8866-backlight/bl_power && echo ON || echo OFF'"
    readonly property string wakeWaitCmd: "/usr/bin/python3 /usr/local/bin/wait-screen-wake.py"

    function startWakeWaiter(signalOnly) {
        if (authenticator.unlocked) {
            return;
        }
        const cmd = signalOnly ? (wakeWaitCmd + " --signal-only") : wakeWaitCmd;
        if (activeWakeWaitSource === cmd) {
            return;
        }
        if (activeWakeWaitSource !== "") {
            wakeWaiter.disconnectSource(activeWakeWaitSource);
        }
        activeWakeWaitSource = cmd;
        wakeWaiter.connectSource(cmd);
    }

    function stopWakeWaiter() {
        if (activeWakeWaitSource !== "") {
            wakeWaiter.disconnectSource(activeWakeWaitSource);
            activeWakeWaitSource = "";
        }
    }

    function restartFingerprintAuth() {
        if (authenticator.unlocked || graceLockTimer.running || lockScreenUi.cancellingForFingerprintRestart) {
            return;
        }
        if (mainBlock.mainPasswordBox.text.length > 0) {
            lockScreenUi.needFingerprintRestart = true;
            return;
        }
        lockScreenUi.stopWakeWaiter();
        lockScreenUi.needFingerprintRestart = false;
        lockScreenUi.cancellingForFingerprintRestart = true;
        cancelFallbackTimer.restart();
        authenticator.stopAuthenticating();
    }

    Component.onDestruction: {
        lockScreenUi.stopWakeWaiter();
    }

    Plasma5Support.DataSource {
        id: executable
        engine: "executable"
        connectedSources: []
        onNewData: function(sourceName, data) {
            disconnectSource(sourceName);
        }
    }

    Plasma5Support.DataSource {
        id: screenStateChecker
        engine: "executable"
        connectedSources: []
        onNewData: function(sourceName, data) {
            const stdout = (data["stdout"] || "").trim();
            disconnectSource(sourceName);
            if (!lockScreenUi.needFingerprintRestart || authenticator.unlocked || graceLockTimer.running) {
                return;
            }
            if (stdout === "ON" && lockScreenUi.fingerprintRetryCount < 2) {
                lockScreenUi.fingerprintRetryCount += 1;
                fingerprintRetryTimer.restart();
            } else {
                lockScreenUi.startWakeWaiter(stdout === "ON");
            }
        }
    }

    Plasma5Support.DataSource {
        id: wakeWaiter
        engine: "executable"
        connectedSources: []
        onNewData: function(sourceName, data) {
            disconnectSource(sourceName);
            if (lockScreenUi.activeWakeWaitSource === sourceName) {
                lockScreenUi.activeWakeWaitSource = "";
            }
            if (lockScreenUi.needFingerprintRestart && !authenticator.unlocked && !graceLockTimer.running) {
                lockScreenUi.fingerprintRetryCount = 0;
                lockScreenUi.restartFingerprintAuth();
            }
        }
    }\n""",
        "LockScreenUi wake waiter helpers",
    )
    txt = replace_once(
        txt,
        """        function onFailed(kind) {
            if (kind != 0) { // if this is coming from the noninteractive authenticators
                if ((kind & ScreenLocker.Authenticator.Fingerprint) && !authenticator.unlocked && !graceLockTimer.running && lockScreenUi.fingerprintRetryCount < 3) {
                    lockScreenUi.needFingerprintRestart = true;
                    lockScreenUi.fingerprintRetryCount += 1;
                    fingerprintRetryTimer.restart();
                }
                return;
            }""",
        """        function onFailed(kind) {
            if (kind != 0) { // if this is coming from the noninteractive authenticators
                if ((kind & ScreenLocker.Authenticator.Fingerprint)
                        && !lockScreenUi.cancellingForFingerprintRestart
                        && !authenticator.unlocked
                        && !graceLockTimer.running) {
                    lockScreenUi.needFingerprintRestart = true;
                    screenStateChecker.connectSource(lockScreenUi.screenStateCmd);
                }
                return;
            }
            if (lockScreenUi.cancellingForFingerprintRestart) {
                lockScreenUi.cancellingForFingerprintRestart = false;
                cancelFallbackTimer.stop();
                if (!authenticator.unlocked && !graceLockTimer.running) {
                    authenticator.startAuthenticating();
                }
                return;
            }""",
        "LockScreenUi onFailed fingerprint restart",
    )
    txt = replace_once(
        txt,
        """        function onSucceeded() {
            fingerprintRetryTimer.stop();
            lockScreenUi.needFingerprintRestart = false;""",
        """        function onSucceeded() {
            fingerprintRetryTimer.stop();
            cancelFallbackTimer.stop();
            lockScreenUi.cancellingForFingerprintRestart = false;
            lockScreenUi.needFingerprintRestart = false;
            lockScreenUi.stopWakeWaiter();""",
        "LockScreenUi onSucceeded cleanup",
    )
    txt = replace_once(
        txt,
        "        onPressed: uiVisible = true;\n",
        """        onPressed: {
            uiVisible = true;
            if (lockScreenUi.needFingerprintRestart && !authenticator.unlocked && !graceLockTimer.running) {
                lockScreenUi.fingerprintRetryCount = 0;
                lockScreenUi.restartFingerprintAuth();
            }
        }\n""",
        "LockScreenUi onPressed",
    )
    txt = replace_once(
        txt,
        """        Keys.onPressed: event => {
            uiVisible = true;
            event.accepted = false;
        }""",
        """        Keys.onPressed: event => {
            uiVisible = true;
            if (lockScreenUi.needFingerprintRestart && !authenticator.unlocked && !graceLockTimer.running && mainBlock.mainPasswordBox.text.length === 0) {
                lockScreenUi.fingerprintRetryCount = 0;
                lockScreenUi.restartFingerprintAuth();
            }
            event.accepted = false;
        }""",
        "LockScreenUi Keys.onPressed",
    )
    txt = replace_once(
        txt,
        """                if (lockScreenUi.needFingerprintRestart && !graceLockTimer.running && !authenticator.unlocked) {
                    lockScreenUi.needFingerprintRestart = false;
                    authenticator.stopAuthenticating();
                    authenticator.startAuthenticating();
                }
            }
        }""",
        """                if (lockScreenUi.needFingerprintRestart && !graceLockTimer.running && !authenticator.unlocked) {
                    lockScreenUi.restartFingerprintAuth();
                }
            }
        }
        Timer {
            id: cancelFallbackTimer
            interval: 150
            onTriggered: {
                if (lockScreenUi.cancellingForFingerprintRestart) {
                    lockScreenUi.cancellingForFingerprintRestart = false;
                    if (!authenticator.unlocked && !graceLockTimer.running) {
                        authenticator.startAuthenticating();
                    }
                }
            }
        }""",
        "LockScreenUi cancelFallbackTimer",
    )
    txt = replace_once(
        txt,
        """                    if (lockScreenUi.needFingerprintRestart) {
                        lockScreenUi.needFingerprintRestart = false;
                        fingerprintRetryTimer.stop();
                        if (!graceLockTimer.running && !authenticator.unlocked) {
                            authenticator.stopAuthenticating();
                            authenticator.startAuthenticating();
                        }
                    }""",
        """                    if (lockScreenUi.needFingerprintRestart) {
                        fingerprintRetryTimer.stop();
                        lockScreenUi.restartFingerprintAuth();
                    }""",
        "LockScreenUi onViewVisibleChanged",
    )
    txt = re.sub(r"\bWallpaperFader\s*\{", "FrostedWallpaperFader {", txt, count=1)
    txt = replace_once(
        txt,
        """                    ActionButton {
                        text: i18nd("plasma_shell_org.kde.plasma.desktop", "Slee&p")
                        icon.name: "system-suspend"
                        onClicked: root.suspendToRam()
                        visible: root.suspendToRamSupported
                    },
                    ActionButton {
                        text: i18nd("plasma_shell_org.kde.plasma.desktop", "&Hibernate")
                        icon.name: "system-suspend-hibernate"
                        onClicked: root.suspendToDisk()
                        visible: root.suspendToDiskSupported
                    },""",
        """                    ActionButton {
                        text: "熄屏"
                        icon.name: "display-brightness-off-symbolic"
                        onClicked: {
                            lockScreenRoot.uiVisible = false;
                            executable.connectSource("qdbus6 org.kde.kglobalaccel /component/org_kde_powerdevil invokeShortcut \\"Turn Off Screen\\"");
                        }
                        visible: true
                    },
                    ActionButton {
                        text: i18nd("plasma_shell_org.kde.plasma.desktop", "&Hibernate")
                        icon.name: "system-suspend-hibernate"
                        onClicked: root.suspendToDisk()
                        visible: false
                    },""",
        "LockScreenUi ScreenOff action button",
    )

    path.write_text(txt, encoding="utf-8")
    print(f"Patched {path}")


def patch_pam_kde_fingerprint() -> None:
    path = ROOTFS / "etc/pam.d/kde-fingerprint"
    if not path.is_file():
        print(f"Skip missing {path}")
        return
    txt = path.read_text(encoding="utf-8")
    if "timeout=45" in txt:
        return
    new_txt, n = re.subn(
        r"^auth\s+requisite\s+pam_fprintd\.so[^\n]*$",
        "auth\t[success=done default=ignore]\tpam_fprintd.so timeout=45 max-tries=-1\nauth\trequisite\tpam_deny.so",
        txt,
        count=1,
        flags=re.MULTILINE,
    )
    if n == 0:
        raise RuntimeError(f"pam_fprintd line not found in {path}")
    path.write_text(new_txt, encoding="utf-8")
    print(f"Patched {path}")


def main() -> None:
    patch_sddm_main_qml()
    patch_lockscreen_ui()
    patch_pam_kde_fingerprint()


if __name__ == "__main__":
    main()
