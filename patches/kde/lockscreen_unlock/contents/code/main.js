"use strict";

var lockscreenUnlockEffect = {
    closed: function (window) {
        if (!window.lockScreen || !window.visible) {
            return;
        }
        animate({
            window: window,
            duration: animationTime(450),
            curve: QEasingCurve.OutCubic,
            animations: [
                {
                    type: Effect.Opacity,
                    from: 1.0,
                    to: 0.0
                },
                {
                    type: Effect.Scale,
                    from: 1.0,
                    to: 1.06
                }
            ]
        });
    },
    init: function () {
        effects.windowClosed.connect(lockscreenUnlockEffect.closed);
    }
};
lockscreenUnlockEffect.init();
