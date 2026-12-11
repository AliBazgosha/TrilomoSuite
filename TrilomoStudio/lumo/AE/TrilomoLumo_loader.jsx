/*  Trilomo Lumo - After Effects panel LOADER (1.11.0)
    Trilomo (Settings > Lumo > install the panel) copies this small file to
        <After Effects>\Support Files\Scripts\ScriptUI Panels\Trilomo Lumo.jsx
    It runs the real panel from Trilomo:  <TrilomoStudio>\lumo\AE\TrilomoLumo.jsx
    -> a Trilomo update also updates the panel (restart After Effects). No re-installing.
*/
(function (host) {
    var LOADER = "1.11.0";
    function rd(p) { try { var f = new File(p); if (!f.exists) return ""; f.encoding = "UTF-8"; if (!f.open("r")) return ""; var s = f.read(); f.close(); return s; } catch (e) { return ""; } }
    function clean(p) { return String(p || "").replace(/^\uFEFF/, "").replace(/[\r\n]+/g, "").replace(/^\s+|\s+$/g, "").replace(/[\\\/]+$/, ""); }
    var here = "", cands = [], i, tool = "", jsx = null, why = "";
    try { here = new File($.fileName).parent.fsName; } catch (e0) {}
    var txt = clean(rd(here + "\\TrilomoLumo_path.txt"));
    if (txt) cands.push(txt);
    try { if (app.settings.haveSetting("TrilomoLumo", "tool")) cands.push(clean(app.settings.getSetting("TrilomoLumo", "tool"))); } catch (e1) {}
    for (i = 0; i < cands.length; i++) {
        if (!cands[i]) continue;
        var f = new File(cands[i] + "\\AE\\TrilomoLumo.jsx");
        if (f.exists && new File(cands[i] + "\\lumo_app.py").exists) { tool = cands[i]; jsx = f; break; }
        why += "\n  not found: " + f.fsName;
    }
    function fail(msg) {
        try {
            var w = (host instanceof Panel) ? host : new Window("palette", "Trilomo Lumo", undefined, { resizeable: true });
            var t = w.add("statictext", undefined, "Trilomo Lumo (loader " + LOADER + ")\n\n" + msg, { multiline: true });
            t.preferredSize = [420, 160];
            if (w.layout) w.layout.layout(true);
            if (w instanceof Window) w.show();
        } catch (e) { alert("Trilomo Lumo\n\n" + msg); }
    }
    if (!jsx) {
        fail("The Trilomo lumo folder was not found." + why + "\n\nTrilomo > Settings > Lumo > Install the After Effects panel, then restart After Effects.");
        return;
    }
    $.global.__MS_HOST = host; $.global.__MS_TOOL = tool; $.global.__MS_LOADER = LOADER;
    try { $.evalFile(jsx); }
    catch (e2) { fail("Could not start " + jsx.fsName + ":\n" + e2.toString() + (e2.line ? " (line " + e2.line + ")" : "") + "\n\nUpdate Trilomo again (all files)."); }
    $.global.__MS_HOST = null; $.global.__MS_TOOL = null; $.global.__MS_LOADER = null;
})(this);
