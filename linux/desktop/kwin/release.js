// Run once when tray positioning is turned off: unloading main.js does not undo the keep-above it gave windows.
workspace.windowList().forEach(function (window) {
    if (String(window.resourceClass) === 'io.github.RyanEwen.LittleLauncher' && window.caption.indexOf('LittleLauncher') !== 0) {
        window.keepAbove = false;
    }
});
