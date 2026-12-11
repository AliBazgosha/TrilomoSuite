/* Trilomo Bridge - After Effects panel loader (installed into ScriptUI Panels by Trilomo Studio).
   It only reads TrilomoBridge_path.txt (the Trilomo folder) and runs adobe/ae/trilomo_ae.jsx from there,
   so updating Trilomo never needs a reinstall.  Window > TrilomoBridge.jsx                          */
(function (thisObj) {
    var me = new File($.fileName);
    var pf = new File(me.parent.fsName + "/TrilomoBridge_path.txt");
    var here = "";
    if (pf.exists) { pf.encoding = "UTF-8"; pf.open("r"); here = pf.read().replace(/^\s+|\s+$/g, ""); pf.close(); }
    var lib = new File(here + "/adobe/ae/trilomo_ae.jsx");
    if (!here || !lib.exists) {
        var w = (thisObj instanceof Panel) ? thisObj : new Window("palette", "Trilomo Bridge", undefined, { resizeable: true });
        w.add("statictext", undefined, "Trilomo folder not found: " + here, { multiline: true });
        w.add("statictext", undefined, "Open Trilomo Studio > After Effects > Install panel again.", { multiline: true });
        if (w instanceof Window) { w.show(); } else { w.layout.layout(true); }
        return;
    }
    $.global.TRILOMO_AE_HOST = thisObj;
    $.global.TRILOMO_AE_HOME = here;
    $.evalFile(lib);
})(this);
