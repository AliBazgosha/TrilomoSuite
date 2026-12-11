/*  Trilomo Lumo.jsx  -  Trilomo Lumo 1.11.0 (dockable panel, After Effects 2023 or newer; part of Trilomo Studio)
    ------------------------------------------------------------------------------------
    Install:  Trilomo › Settings › Lumo › "Install the After Effects panel" (or lumo\INSTALL_AE_PANEL.bat)
              Edit > Preferences > Scripting & Expressions > "Allow Scripts to Write Files and Access Network"
    Open:     Window > Trilomo Lumo.jsx

    1. Select the voice-over layer in your comp  ->  "Build mascot".
       Python makes the lip-sync and every drawing (with relight passes), the panel builds:
         - precomp  "MASCOT <audio>"  (drawings + relight, nothing to touch inside)
         - layer    "MASCOT"  in your comp  -> ALL sliders are on this layer (Effect Controls)
    2. Light is automatic: it is read every frame from the video layers UNDER the mascot.
    3. Changes:
         - live (instant):  every light slider, position / scale / rotation, Breathing, Head Tilt, Tremble
         - "Bake light":    turns the light analysis into keyframes = fast playback / render
                            (sliders like Skin Shine, Roughness stay live; Unbake to re-read the video)
         - "Update":        Default Face / Default Hand, Face override / Hand override / Eyes lock keyframes,
                            markers on the voice layer (face=kawaii hand=wave eyes=sleepy emph=oo ...),
                            timeline .txt, script .txt
       Light: Light Mode (Auto from the video / Manual), Light Direction Offset (turns the auto light),
              Manual Light Position (drag the point in the viewer), Light Intensity % (0 - 300)
    4. Cartoon moments (rare, 1.7): Character tab > "+ Cartoon moment here" = marker face=melt (grossup, eyepop, rage,
                        melt, squash, hearts, crack, soul) - needs Update. Marker length = how long it stays.
    5. Studio app (1.8): "Studio app" button = the Lumo page in the Trilomo window, with a big
                        live preview on your own video + sound, a timeline, galleries, light and the script editor. It works
                        through this panel: keep the panel open (docked is fine).
    6. Specials (rare): marker  fx=camfix  (leans into the camera with an awkward stare) or
                        fx=wipe / fx=wipe dir=left  (glove wipes the lens = scene transition).
                        Live - no Update needed. Marker duration = length of the special.
                        Transition: put the next clip above "MASCOT wipe matte" and set its
                        Track Matte to that layer (Alpha) -> it appears right behind the glove.
*/
(function (thisObj) {
    var VERSION = "1.11.0";
    try { if ($.global.__MS_HOST && $.global.__MS_HOST instanceof Panel) thisObj = $.global.__MS_HOST; } catch (eH) {}   // 1.10.3: run by AE\TrilomoLumo_loader.jsx
    var LOADED = $.global.__MS_LOADER ? String($.global.__MS_LOADER) : "", LTOOL = $.global.__MS_TOOL ? String($.global.__MS_TOOL) : "";   // 1.10.3
    $.global.__MS_HOST = null; $.global.__MS_LOADER = null; $.global.__MS_TOOL = null;
    var HDRV = "Trilomo Lumo " + VERSION + (LOADED ? "" : " (old install)");      // panel header
    var DEF_STYLE = "photo";     // 1.6.3: new mascots get the Photo look (Classic stays in the menu)
    var SET_KEY = "TrilomoLumo", OLD_SET_KEY = "MascotStudio";
    var TAG = "MASCOT_STUDIO";
    var SOLVER = "LIGHT_SOLVER";
    var PASSES = ["C_original", "C_albedo", "C_line", "G_ao", "G_normal", "G_normal_smooth", "G_gloss"];
    // 1.5: two looks. Photo = real textures: softer light steps, a smaller shine and a thinner rim (the photo has its own).
    // Set once when the look of a mascot changes; your own slider changes after that stay.
    // 1.5.1: Photo = GLOSSY wet chitin like the approved test picture: low roughness, small sharp glints + a broad wet sheen.
    var STYLE_LOOK = { classic: [["ADV Cel Softness %", 3.5], ["Skin Shine %", 100], ["Rim Light %", 100], ["ADV Rim Width %", 22], ["Roughness %", 35], ["Wet Gloss %", 0]],
                       photo:   [["ADV Cel Softness %", 30], ["Skin Shine %", 110], ["Rim Light %", 60], ["ADV Rim Width %", 40], ["Roughness %", 12], ["Wet Gloss %", 80]] };
    var LOOK_REV = 2;      // 1.5.1: glossy Photo look (an old matte Photo look is replaced once)
    function applyStyleLook(L, style, key) {
        style = style === "photo" ? "photo" : "classic";
        var was = String(getS(key, "classic")), tag = style === "photo" ? "photo|" + LOOK_REV : style;
        if (was === tag) return false;                     // same look already applied: the user's own values stay
        if (style === "classic" && was.split("|")[0] === "classic") return false;
        var lk = STYLE_LOOK[style];
        for (var i = 0; i < lk.length; i++) { var e = eff(L, lk[i][0]); if (e) { try { e.property(1).setValue(lk[i][1]); } catch (x) {} } }
        setS(key, tag);
        return true;
    }
    var FACES = ["normal", "grumpy", "awkward", "disappointed", "flattered", "kawaii", "scared", "creepy", "sleepy",
                 "gigachad", "awkward_stare", "shocked", "excited", "smug", "angry", "crying", "thinking", "eyeroll",
                 "gigachad_meme", "grossup", "eyepop", "rage", "melt", "squash", "hearts", "crack", "soul",
                 // Trilomo 1.3.5: Lumo's ten character faces (appended: old dropdown keyframes keep their meaning)
                 "proud", "adoring", "beaming", "curious", "caught", "scheming", "ecstatic", "confused", "nervous", "cozy"];
    // 1.7: animated cartoon moments (whole drawings, Photo look): IN -> 1.2 s HOLD -> OUT, then the face before comes back
    var SPECIALS = [["grossup", "Gross-up close-up"], ["eyepop", "Eyes pop + jaw drop"], ["rage", "Rage (red + steam)"],
                    ["melt", "Melt into a puddle"], ["squash", "Squashed by an anvil"], ["hearts", "Heart eyes"],
                    ["crack", "Crack like porcelain"], ["soul", "Soul leaves the body"]];
    var SPECIAL_LEN = 1.45;
    var EYELOCK = ["off", "normal", "grumpy", "awkward", "disappointed", "flattered", "kawaii", "scared", "sleepy",
                   "awkward_stare", "shocked", "excited", "smug", "angry", "crying", "thinking", "eyeroll", "proud", "adoring", "beaming", "curious", "caught", "scheming", "ecstatic", "confused", "nervous", "cozy"];
    var DEF_FACES = ["normal", "grumpy", "awkward", "disappointed", "flattered", "kawaii", "scared", "creepy", "sleepy",
                     "gigachad", "awkward_stare", "shocked", "excited", "smug", "angry", "crying", "thinking", "eyeroll", "proud", "adoring", "beaming", "curious", "caught", "scheming", "ecstatic", "confused", "nervous", "cozy"];
    var HANDS = ["crossed", "relaxed", "wave", "point_cam", "point_side", "chin", "shrug", "thumbs_up", "facepalm",
                 "head_scratch", "both_up", "explain", "point_left", "point_up", "point_down", "think", "count", "stop",
                 "fist_pump", "hips", "come_here", "present_both", "shh", "point_self"];
    var GLOVES = ["relaxed", "open", "two", "three", "fist", "point", "pointcam", "thumb", "palmup", "palmup_in", "present", "chin",
                  "palmface", "scratch"];
    var MSETS = ["happy", "neutral", "upset"];
    var MHOLD = ["closed", "neutral:A", "neutral:B", "neutral:C", "neutral:D", "neutral:Dm", "neutral:E", "neutral:F",
                 "neutral:G", "neutral:H", "neutral:OO", "happy:C", "happy:D", "upset:B"];
    // effect names on the MASCOT layer (visual panel writes keyframes into these)
    var CTL = { pose: "Hand override", handL: "Left hand (screen)", handR: "Right hand (screen)",
                gloveL: "Left glove", gloveR: "Right glove", face: "Face override", eyes: "Eyes lock",
                mset: "Mouth set", mouth: "Mouth hold", rigL: "Rig left hand", rigR: "Rig right hand",
                elbowL: "Left elbow", wristL: "Left wrist", elbowR: "Right elbow", wristR: "Right wrist",
                str: "Expression Strength %", look: "Look Direction", trans: "Face Change Time (s)", emph: "Mouth Emphasis",
                view: "View (4 sides)" };
    // 1.5: which side of the mascot we see; a change = a quick 0.35 s turn
    var VIEWS = ["34", "mirror", "front", "back"], VIEW_NICE = ["View: auto (timeline)", "View: 3/4 (normal)", "View: other side (mirror)",
                                                               "View: front (to camera)", "View: back (cute butt)"];
    var VIEW_ITEMS = ["auto (timeline)", "3/4 (normal)", "other side (mirror)", "front (to camera)", "back (cute butt)"];
    var EMPH = ["stretch", "OO", "EE"];        // "Mouth Emphasis" dropdown: 1 = none, 2.. = these

    // ------------------------------------------------------------------ utils
    function getS(k, d) { if (app.settings.haveSetting(SET_KEY, k)) return app.settings.getSetting(SET_KEY, k); if (app.settings.haveSetting(OLD_SET_KEY, k)) { var o = app.settings.getSetting(OLD_SET_KEY, k); if (k === "tool" || k === "toolFromTxt") return d; return o; } return d; }
    function setS(k, v) { app.settings.saveSetting(SET_KEY, k, v); }
    function trFolder(sub) {           // Trilomo: %APPDATA%\Trilomo\lumo[\sub]
        var a = new Folder(Folder.userData.fsName + "\\Trilomo"); if (!a.exists) a.create();
        var b = new Folder(a.fsName + "\\lumo"); if (!b.exists) b.create();
        if (!sub) return b;
        var c = new Folder(b.fsName + "\\" + sub); if (!c.exists) c.create(); return c;
    }
    function readFile(p) { var f = new File(p); f.encoding = "UTF-8"; if (!f.exists || !f.open("r")) return null; var s = f.read(); f.close(); return s; }
    // 1.6.4: support log  C:\Users\<name>\AppData\Roaming\Trilomo\lumo\panel_log.txt  (+ errors on the Desktop)
    function msLog(m) {
        try {
            var d = trFolder("");
            var f = new File(d.fsName + "\\panel_log.txt"); f.encoding = "UTF-8";
            if (f.exists && f.length > 200000) f.remove();
            f.open("a"); f.writeln(new Date().toString().slice(0, 24) + "  " + VERSION + "  " + m); f.close();
        } catch (e) {}
    }
    function msDesk(m) {
        try {
            var f = new File(Folder.desktop.fsName + "\\TrilomoLumo_ERROR.txt"); f.encoding = "UTF-8";
            f.open("a"); f.writeln(new Date().toString().slice(0, 24) + "  Trilomo Lumo " + VERSION + "  " + m); f.close();
        } catch (e) {}
    }
    // 1.10.3: what the Studio app asked for never opens a message box in After Effects (you had to switch to AE and press
    // OK for every action). While QUIET > 0 the text goes to the app instead (state.json "msgs") + the panel's info line.
    var QUIET = 0, MSGS = [], MSGN = 0, TELL_SAY = null;
    function tell(t, kind) {
        if (QUIET > 0) {
            MSGN++;
            MSGS.push({ id: new Date().getTime() * 100 + (MSGN % 100), k: kind || "err", text: String(t).slice(0, 1800) });
            if (MSGS.length > 6) MSGS.shift();
            try { if (TELL_SAY) TELL_SAY(String(t).split("\n")[0].slice(0, 150)); } catch (e0) {}
            try { msLog("message to the Studio app: " + String(t).slice(0, 400)); } catch (e1) {}
            return;
        }
        alert(t);
    }
    function errText(e) { var t = String(e); try { if (e && e.line) t += "  (line " + e.line + ")"; } catch (x) {} return t; }
    var NOWRITE = "After Effects does not let scripts write files.\nFix (one time): Edit > Preferences > Scripting & Expressions >\ntick 'Allow Scripts to Write Files and Access Network', then close and reopen After Effects.";
    function writeFile(p, s) {                 // 1.6.4: a failed write is an error (before: silent = nothing happened)
        var f = new File(p); f.encoding = "UTF-8"; f.lineFeed = "Windows";
        if (!f.open("w")) throw new Error("cannot write " + p + "\n" + NOWRITE);
        var okw = f.write(s); f.close();
        if (okw === false || !f.exists) throw new Error("cannot write " + p + "\n" + NOWRITE);
    }
    // 1.6.4: can the panel write files? (new After Effects versions start with this switched OFF)
    function writeAllowed() {
        var pv = "";
        var secs = ["Main Pref Section v2", "Main Pref Section"];
        for (var i = 0; i < secs.length; i++) { try { pv += secs[i] + "=" + app.preferences.getPrefAsLong(secs[i], "Pref_SCRIPTING_FILE_NETWORK_SECURITY") + " "; } catch (e) {} }
        var ok = false;
        try {
            var f = new File(Folder.temp.fsName + "\\TrilomoLumo_write_test.txt");
            if (f.open("w")) { f.write("ok"); f.close(); ok = f.exists; try { f.remove(); } catch (e2) {} }
        } catch (e1) { ok = false; }
        return { ok: ok, pref: pv };
    }
    function parseJSON(s) { return (typeof JSON !== "undefined" && JSON.parse) ? JSON.parse(s) : eval("(" + s + ")"); }
    function lumoPath(toolDir, key, fallback) {      // Trilomo writes <lumo>\\paths.json at every start
        try {
            var t = readFile(toolDir + "\\paths.json");
            var m = t ? new RegExp('"' + key + '"\\s*:\\s*"((?:[^"\\\\]|\\\\.)*)"').exec(t) : null;
            if (m && m[1]) return m[1].replace(/\\(.)/g, "$1");
        } catch (e) {}
        return fallback;
    }
    function lumoPy(toolDir) {
        var p = lumoPath(toolDir, "python", "");
        if (p && new File(p).exists) return p;
        var c = [toolDir + "\\.venv\\Scripts\\python.exe", new Folder(toolDir).parent.fsName + "\\.venv\\Scripts\\python.exe"];
        for (var i = 0; i < c.length; i++) if (new File(c[i]).exists) return c[i];
        return c[1];
    }
    function resDir(toolDir) { var r = lumoPath(toolDir, "res", ""); return r && new Folder(r).exists ? r : toolDir; }
    function lumoHome(toolDir) { var r = lumoPath(toolDir, "data", ""); return r ? r : toolDir; }
    function projBase(toolDir) {      // next to the .aep: LumoData (an older MascotData folder of this project is still used)
        if (!app.project.file) return lumoHome(toolDir) + "\\projects";
        var p = app.project.file.parent.fsName, n = new Folder(p + "\\LumoData"), o = new Folder(p + "\\MascotData");
        return (!n.exists && o.exists) ? o.fsName : n.fsName;
    }
    function lumoFolder() {           // the project folder of our items (an older "Trilomo Lumo" folder is renamed)
        var root = app.project.rootFolder;
        for (var i = 1; i <= root.numItems; i++) { var it = root.item(i); if (it instanceof FolderItem && it.name == "Lumo") return it; }
        for (var j = 1; j <= root.numItems; j++) { var ot = root.item(j); if (ot instanceof FolderItem && ot.name == "Trilomo Lumo") { try { ot.name = "Lumo"; } catch (eR) {} return ot; } }
        return findFolder("Lumo");
    }
    function q(s) { return '"' + s + '"'; }
    function esc(s) { return String(s).replace(/\\/g, "\\\\").replace(/"/g, '\\"').replace(/\r?\n/g, " "); }
    function safeName(s) { return String(s).replace(/\.[^.]+$/, "").replace(/[^A-Za-z0-9_\-]+/g, "_").slice(0, 40) || "voice"; }
    function jsonStr(v) {
        if (v === null || v === undefined) return "null";
        if (typeof v === "number") return isFinite(v) ? String(v) : "null";
        if (typeof v === "boolean") return v ? "true" : "false";
        if (typeof v === "string") return '"' + esc(v) + '"';
        if (v instanceof Array) { var a = []; for (var i = 0; i < v.length; i++) a.push(jsonStr(v[i])); return "[" + a.join(",") + "]"; }
        var o = []; for (var k in v) if (v.hasOwnProperty(k)) o.push('"' + esc(k) + '":' + jsonStr(v[k])); return "{" + o.join(",") + "}";
    }
    function findComp(name) { for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it instanceof CompItem && it.name == name) return it; } return null; }
    function findFolder(name, parent) {
        var root = parent || app.project.rootFolder;
        for (var i = 1; i <= root.numItems; i++) { var it = root.item(i); if (it instanceof FolderItem && it.name == name) return it; }
        var f = app.project.items.addFolder(name); f.parentFolder = root; return f;
    }
    function fx(layer) { return layer.property("ADBE Effect Parade"); }
    function eff(layer, name) { return fx(layer).property(name); }
    function addEffect(layer, match, name) { var e = fx(layer).addProperty(match); e.name = name; return e; }
    function findProp(grp, wanted, fallbackIndex) {
        var r = findRec(grp, wanted);
        return r ? r : (fallbackIndex ? grp.property(fallbackIndex) : null);
    }
    function findRec(grp, wanted) {
        for (var k = 1; k <= grp.numProperties; k++) {
            var p = grp.property(k);
            if (p.name === wanted && p.propertyType === PropertyType.PROPERTY) return p;
            if (p.propertyType !== PropertyType.PROPERTY) { var r = findRec(p, wanted); if (r) return r; }
        }
        return null;
    }

    // ------------------------------------------------------------------ the mascot layer (+ data folder) for a voice layer
    function mascotLayerFor(comp, voice) {
        for (var i = 1; i <= comp.numLayers; i++) {
            var L = comp.layer(i);
            if (L.comment.indexOf(TAG + ":" + voice.source.id + ";") === 0) return L;
        }
        return null;
    }
    function dataDirFor(voice, toolDir) {
        var base = projBase(toolDir);
        var d = base + "\\" + safeName(voice.source.name) + "_" + voice.source.id;
        new Folder(d).create();
        return d;
    }

    // ------------------------------------------------------------------ markers + overrides -> json for Python
    function markersJSON(voice) {
        var out = [], mk = voice.property("Marker");
        for (var i = 1; i <= mk.numKeys; i++) {
            var v = mk.keyValue(i);
            if (v.comment.indexOf("=") < 0 && !/^\s*show\b/.test(v.comment)) continue;     // 1.9: a bare "show" marker too
            out.push({ time: mk.keyTime(i) - voice.startTime, duration: v.duration, comment: v.comment });
        }
        return jsonStr(out);
    }
    function dropKeys(layer, name, items, t0) {
        var e = eff(layer, name); if (!e) return [];
        var p = e.property(1), out = [], i;
        function nm(v) { v = Math.round(v); return (v <= 1 || v - 2 >= items.length) ? null : items[v - 2]; }
        if (p.numKeys === 0) { var v0 = nm(p.value); return v0 ? [[0, v0]] : []; }
        for (i = 1; i <= p.numKeys; i++) out.push([Math.max(0, p.keyTime(i) - t0), nm(p.keyValue(i))]);
        return out;
    }

    // slider / point keys -> [[t, value * scale]] (hold values; no keys and the default value = nothing to send)
    function numKeys(layer, name, t0, scale, def) {
        var e = eff(layer, name); if (!e) return [];
        var p = e.property(1), out = [], i;
        function sc(v) { if (v instanceof Array) return [Math.round(v[0] * scale * 1000) / 1000, Math.round(v[1] * scale * 1000) / 1000]; return Math.round(v * scale * 1000) / 1000; }
        if (p.numKeys === 0) return String(p.value) === String(def) ? [] : [[0, sc(p.value)]];
        for (i = 1; i <= p.numKeys; i++) out.push([Math.max(0, Math.round((p.keyTime(i) - t0) * 1000) / 1000), sc(p.keyValue(i))]);
        return out;
    }

    // manual arm rig: sampled at the drawing rate (12/s) while "Rig ... hand" is on -> [t, [ex, ey, wx, wy] | null]
    function rigKeys(L, s, t0, dur) {
        var c = eff(L, CTL["rig" + s]), e = eff(L, CTL["elbow" + s]), w = eff(L, CTL["wrist" + s]);
        if (!c || !e || !w) return [];
        var cp = c.property(1), ep = e.property(1), wp = w.property(1);
        if (cp.numKeys === 0 && cp.value < 0.5) return [];
        var out = [], last = "", n = Math.ceil(dur * 12);
        for (var i = 0; i <= n; i++) {
            var tt = i / 12, T = t0 + tt, v = null;
            if (cp.valueAtTime(T, false) > 0.5) {
                var a = ep.valueAtTime(T, false), b = wp.valueAtTime(T, false);
                v = [Math.round(a[0]), Math.round(a[1]), Math.round(b[0]), Math.round(b[1])];
            }
            var k = v ? v.join(",") : "off";
            if (k !== last) { out.push([Math.round(tt * 10000) / 10000, v]); last = k; }
        }
        return out;
    }

    // ------------------------------------------------------------------ python
    // 1.4.6: Python runs in the BACKGROUND - After Effects stays free. The panel polls status.txt / done.txt /
    // error.txt (every 0.3 s from the panel timer) and imports the result when it is ready.
    var JOB_FILES = ["done.txt", "error.txt", "status.txt", "cancel.txt", "console.txt"];
    function startPython(toolDir, voice, dataDir, comp, opts, mascot) {
        var py = lumoPy(toolDir);
        if (!new File(py).exists) { tell("The Lumo engine is not installed yet.\nTrilomo > Settings > Lumo > Install the Lumo engine."); return false; }
        writeFile(dataDir + "\\markers.json", markersJSON(voice));
        var ov = { face: [], hand: [], eyes: [], defaults: {} };
        if (mascot) {
            ov.face = dropKeys(mascot, "Face override", FACES, voice.startTime);
            ov.hand = dropKeys(mascot, "Hand override", HANDS, voice.startTime);
            ov.eyes = dropKeys(mascot, "Eyes lock", EYELOCK, voice.startTime);
            var df = eff(mascot, "Default Face"), dh = eff(mascot, "Default Hand");
            if (df) ov.defaults.face = DEF_FACES[Math.max(0, Math.round(df.property(1).value) - 1)] || "normal";
            if (dh) ov.defaults.hand = HANDS[Math.max(0, Math.round(dh.property(1).value) - 1)] || "crossed";
            var t0 = voice.startTime, vdur = voice.source.duration || comp.duration;
            ov.handl = dropKeys(mascot, CTL.handL, HANDS, t0); ov.handr = dropKeys(mascot, CTL.handR, HANDS, t0);
            ov.glovel = dropKeys(mascot, CTL.gloveL, GLOVES, t0); ov.glover = dropKeys(mascot, CTL.gloveR, GLOVES, t0);
            ov.mouthset = dropKeys(mascot, CTL.mset, MSETS, t0); ov.mouth = dropKeys(mascot, CTL.mouth, MHOLD, t0);
            ov.view = dropKeys(mascot, CTL.view, VIEWS, t0);
            ov.rigl = rigKeys(mascot, "L", t0, vdur); ov.rigr = rigKeys(mascot, "R", t0, vdur);
            ov.intensity = numKeys(mascot, CTL.str, t0, 0.01, 100);
            ov.look = numKeys(mascot, CTL.look, t0, 0.01, [0, 0]);
            ov.trans = numKeys(mascot, CTL.trans, t0, 1, 0);
            ov.emph = [];
            var ek = dropKeys(mascot, CTL.emph, ["big", "oo", "ee"], t0);
            for (var ei = 0; ei < ek.length; ei++) if (ek[ei][1] && (ek[ei][0] > 0 || eff(mascot, CTL.emph).property(1).numKeys > 0)) ov.emph.push(ek[ei]);
        }
        writeFile(dataDir + "\\overrides.json", jsonStr(ov));
        var args = q(py) + " " + q(toolDir + "\\lumo_app.py") + " --ae2 --no_png --no_preview" +
            " --audio " + q(voice.source.file.fsName) + " --out " + q(dataDir) +
            " --fps " + comp.frameRate + " --markers " + q(dataDir + "\\markers.json") +
            " --overrides " + q(dataDir + "\\overrides.json") +
            " --lip_offset " + opts.lip + " --blink_rate " + opts.blink + " --transition " + opts.trans +
            " --exaggeration " + opts.exg + " --workers " + (opts.workers || 2);
        args += " --style " + (opts.style === "classic" ? "classic" : "photo");
        if (opts.script && new File(opts.script).exists) args += " --script " + q(opts.script);
        if (opts.timeline && new File(opts.timeline).exists) args += " --timeline " + q(opts.timeline);
        if (opts.voices && new Folder(opts.voices).exists) args += " --voices " + q(opts.voices);       // 1.9: who speaks when
        args += " --presence " + (opts.presence === "auto" ? "auto" : "always");
        if (opts.lumoSpk) args += " --lumo_spk " + q(opts.lumoSpk);
        var bat = dataDir + "\\run_mascot.bat";
        writeFile(bat, "@echo off\r\n" +
            // 1.6.3: opened with File.execute (returns at once); the bat re-opens itself minimised
            "if \"%~1\"==\"min\" goto run\r\nstart \"Trilomo Lumo\" /min cmd /c \"\"%~f0\" min\"\r\nexit /b\r\n:run\r\n" +
            "chcp 65001 >nul\r\nset PYTHONIOENCODING=utf-8\r\nset PYTHONUTF8=1\r\n" +
            "title Trilomo Lumo - working in the background (you can keep using After Effects)\r\n" +
            args + " > " + q(dataDir + "\\console.txt") + " 2>&1\r\nexit\r\n");
        for (var k = 0; k < JOB_FILES.length; k++) { var jf = new File(dataDir + "\\" + JOB_FILES[k]); if (jf.exists) jf.remove(); }
        // 1.6.3: File.execute() starts the bat and returns at once. system.callSystem() waited until Python ended
        // (the new window inherits its output pipe) = After Effects "Not Responding" during the whole build.
        var launched = false;
        try { launched = new File(bat).execute(); } catch (eX) { launched = false; }
        if (!launched) system.callSystem('cmd /c start "Trilomo Lumo" /min ' + q(bat) + " <nul >nul 2>nul");
        return { dataDir: dataDir, voice: voice, comp: comp, opts: opts, toolDir: toolDir, t0: new Date().getTime(), p: 0, msg: "starting Python" };
    }
    function fileAge(path) {                  // ms since the file was last written (-1 = no file)
        var f = new File(path); if (!f.exists) return -1;
        try { return new Date().getTime() - f.modified.getTime(); } catch (e) { return 0; }
    }
    function pollPython(job) {                // "run" | "done" | "error"  (job.p 0..1, job.msg, job.err)
        var d = job.dataDir;
        var st = readFile(d + "\\status.txt");
        if (st) {
            var parts = st.split("|");
            if (parts.length >= 3) { var pc = parseFloat(parts[1]); if (!isNaN(pc)) job.p = Math.max(0, Math.min(1, pc / 100)); job.msg = parts.slice(2).join("|"); }
        }
        if (new File(d + "\\done.txt").exists) { job.p = 1; return "done"; }
        var er = readFile(d + "\\error.txt");
        if (er) { job.err = er; return "error"; }
        var age = fileAge(d + "\\status.txt"), since = new Date().getTime() - job.t0;
        // status.txt is rewritten every 2 s while Python lives: silence = it crashed / the window was closed
        if ((age < 0 && since > 240000) || age > 90000) {
            job.err = "Python stopped without a message.\n\n" + (readFile(d + "\\console.txt") || readFile(d + "\\log.txt") || "no log").slice(-1500);
            return "error";
        }
        return "run";
    }
    function stopPython(job) { writeFile(job.dataDir + "\\cancel.txt", "stop"); }
    function finishPython(job) {               // after done.txt: lip-sync sanity check
        var voice = job.voice, dataDir = job.dataDir;
        LIPREP = lipReport(dataDir);
        if (LIPREP.ph >= 0 && LIPREP.ph < 6)
            tell("Lumo: the lip-sync found (almost) no speech in '" + voice.name + "' (" + LIPREP.ph + " sounds).\n\n" +
                  "The mouth will stay closed. Check:\n" +
                  "\u2022 Is this the voice-over layer (spoken English words)?\n" +
                  "\u2022 If you gave a script (txt), does it match what is said?\n" +
                  "\u2022 Is the voice loud enough / not muted?\n\n" +
                  (LIPREP.heard ? "The tool heard: " + LIPREP.heard + "\n\n" : "") +
                  "Details: " + dataDir + "\\log.txt");
        return true;
    }
    var LIPREP = { ph: -1, mk: -1, heard: "" };
    function lipReport(dataDir) {            // what the lip-sync found (from log.txt)
        var r = { ph: -1, mk: -1, heard: "" }, lg = readFile(dataDir + "\\log.txt") || "", m;
        m = lg.match(/(\d+) phonemes aligned/g); if (m) r.ph = parseInt(m[m.length - 1], 10);
        m = lg.match(/(\d+) mouth keys/g); if (m) r.mk = parseInt(m[m.length - 1], 10);
        m = lg.match(/heard: "([^"\n]*)"/g); if (m) r.heard = m[m.length - 1].replace(/^heard: "/, "").replace(/"$/, "");
        return r;
    }

    // ------------------------------------------------------------------ footage import / refresh
    function importOrRefresh(path, folder, sequence) {
        var f = new File(path), it = null, i;
        for (i = 1; i <= folder.numItems; i++) {
            var x = folder.item(i);
            if (x instanceof FootageItem && x.file && x.file.fsName == f.fsName) { it = x; break; }
        }
        if (it) {
            if (sequence) { it.replaceWithSequence(f, true); try { it.mainSource.reload(); } catch (e0) {} }
            else { try { it.mainSource.reload(); } catch (e) { it.replace(f); } }
        } else {
            var io = new ImportOptions(f);
            if (sequence) { io.sequence = true; io.forceAlphabetical = true; }
            it = app.project.importFile(io); it.parentFolder = folder;
        }
        if (sequence) {
            try { it.mainSource.conformFrameRate = 1; } catch (e1) {}      // drawing k shown at k seconds
            try { it.mainSource.alphaMode = AlphaMode.STRAIGHT; } catch (e2) {}
        }
        return it;
    }

    // ------------------------------------------------------------------ controls on the mascot layer
    function ensureControls(L) {
        function has(n) { return !!eff(L, n); }
        function S(n, v) { if (!has(n)) addEffect(L, "ADBE Slider Control", n).property(1).setValue(v); }
        function P(n, v) { if (!has(n)) addEffect(L, "ADBE Point Control", n).property(1).setValue(v); }
        function Cc(n, v) { if (!has(n)) addEffect(L, "ADBE Color Control", n).property(1).setValue(v); }
        function B(n, v) { if (!has(n)) addEffect(L, "ADBE Checkbox Control", n).property(1).setValue(v); }
        // After Effects bug: filling a dropdown (setPropertyParameters) resets the effect name to
        // "Dropdown Menu Control" and kills the reference -> fill first, then rename it by its index
        function D(n, items) {
            if (has(n)) return;
            var e = fx(L).addProperty("ADBE Dropdown Control"), idx = e.propertyIndex;
            try { e.property(1).setPropertyParameters(items); } catch (x0) {}
            fx(L).property(idx).name = n;
        }
        // 1.6: the 3-item "View (turn)" of 1.5 becomes "View (4 sides)" (same values 1..3, plus front 4 / back 5) - keep its keys
        var oldVw = null;
        try { oldVw = fx(L).property("View (turn)"); } catch (xv) { oldVw = null; }
        if (oldVw && !has(CTL.view)) {
            var ok = [], op = oldVw.property(1), ov0 = op.value;
            for (var kq = 1; kq <= op.numKeys; kq++) ok.push([op.keyTime(kq), op.keyValue(kq)]);
            try { oldVw.remove(); } catch (xr) {}
            D(CTL.view, VIEW_ITEMS);
            try {
                var np = fx(L).property(CTL.view).property(1);
                if (ok.length === 0) np.setValue(ov0);
                for (kq = 0; kq < ok.length; kq++) { np.setValueAtTime(ok[kq][0], ok[kq][1]); }
                for (kq = 1; kq <= np.numKeys; kq++) np.setInterpolationTypeAtKey(kq, KeyframeInterpolationType.HOLD, KeyframeInterpolationType.HOLD);
            } catch (xk) {}
        }
        // 1.4.4: remove the nameless dropdowns that older versions left behind (they never worked)
        var mine = {}, dn = ["Default Face", "Default Hand", "Face override", "Hand override", "Eyes lock", CTL.handL, CTL.handR,
                             CTL.gloveL, CTL.gloveR, CTL.mset, CTL.mouth, CTL.emph, CTL.view, "Light Mode"];
        for (var q = 0; q < dn.length; q++) mine[dn[q]] = 1;
        for (var k = fx(L).numProperties; k >= 1; k--) {
            var ef = fx(L).property(k);
            try { if (ef.matchName === "ADBE Dropdown Control" && !mine[ef.name]) ef.remove(); } catch (x1) {}
        }
        var comp = L.containingComp;
        D("Default Face", DEF_FACES);
        D("Default Hand", HANDS);
        D("Face override", ["auto (timeline)"].concat(FACES));
        D("Hand override", ["auto (timeline)"].concat(HANDS));
        D("Eyes lock", ["auto (timeline)"].concat(EYELOCK));
        D(CTL.handL, ["auto (follow pose)"].concat(HANDS)); D(CTL.handR, ["auto (follow pose)"].concat(HANDS));
        D(CTL.gloveL, ["auto (pose glove)"].concat(GLOVES)); D(CTL.gloveR, ["auto (pose glove)"].concat(GLOVES));
        D(CTL.mset, ["auto (from face)"].concat(MSETS)); D(CTL.mouth, ["auto (lip-sync)"].concat(MHOLD));
        D(CTL.view, VIEW_ITEMS);
        B(CTL.rigL, 0); P(CTL.elbowL, [297, 594]); P(CTL.wristL, [256, 704]);
        B(CTL.rigR, 0); P(CTL.elbowR, [687, 593]); P(CTL.wristR, [735, 701]);
        S("Breathing %", 100); S("Head Tilt", 0); S("Tremble", 0); S("Anim fps", 12);
        S("Photo Grain %", 0); S("Depth Blur", 0);          // 1.10: photo match (effects: ensureMatchFx)
        // ---- 1.4: expression extras (sent to Python on Update)
        S(CTL.str, 100); P(CTL.look, [0, 0]); S(CTL.trans, 0); D(CTL.emph, ["none"].concat(["stretch the vowel (auto)", "OO", "EE"]));
        // ---- light: the simple ones
        D("Light Mode", ["Auto (from the background video)", "Manual (drag Manual Light Position)"]);
        if (!has("Light Direction Offset")) addEffect(L, "ADBE Angle Control", "Light Direction Offset");
        S("Relight Amount %", 100); S("Light Intensity %", 100); S("Skin Shine %", 100); S("Roughness %", 35); S("Wet Gloss %", 0);
        S("Rim Light %", 100); S("Shadow Depth %", 100); S("Light Color Strength %", 50); S("Light Smoothing (frames)", 3);
        S("Scene Match %", 100);          // 1.4.6: how strongly brightness + colour follow the video (0 = old even look)
        // ---- break out of the automatic light
        S("Auto <-> Manual %", 0);
        P("Manual Light Position", [150, 0]);          // layer space (1024 mascot canvas): up-left of the head
        Cc("Manual Light Color", [1, 0.92, 0.8, 1]); S("Manual Intensity %", 80);
        Cc("Manual Ambient Color", [0.35, 0.38, 0.45, 1]);
        B("Use chosen Background Layer", 0);
        if (!has("Background Layer")) addEffect(L, "ADBE Layer Control", "Background Layer");
        S("Light Height %", 55);
        // ---- advanced (fine tuning)
        S("ADV Cel Threshold %", 18); S("ADV Cel Softness %", 3.5); S("ADV AO Strength %", 100);
        S("ADV Highlight Size Min %", 0.6); S("ADV Highlight Size Max %", 3.2); S("ADV Highlight Softness %", 0.4);
        S("ADV Highlight White %", 35); S("ADV Shadow Tint %", 45); S("ADV Shadow Floor %", 42); S("ADV Rim Width %", 22);
    }

    // ------------------------------------------------------------------ 1.4.4: faces & hands from the script
    // A script may hold codes:  Hey guys! [face=excited hand=wave] Welcome back.
    // ST_parse -> rows (one per sentence, or where a code sits inside a sentence); ST_auto fills them from
    // the words (offline word lists, "medium" pace); ST_compose writes the coded script back.
    var ST_FACE_LEX = [
        ["angry", /\b(hate|hated|angry|furious|mad at|annoying|annoyed|ridiculous|unacceptable|worst|damn|rage|cheat|cheated|cheating|cheaters|scam|scammed)\b/g],
        ["crying", /\b(cry|crying|cried|tears|heartbroken|heartbreaking|rip|died|passed away|lost everything|tragic)\b/g],
        ["shocked", /\b(no way|oh my god|oh my gosh|omg|wait what|holy|impossible|unbelievable|whoa|shocking|shocked|what the)\b/g],
        ["scared", /\b(scary|scared|afraid|terrifying|terrified|dangerous|danger|panic|nightmare|run for)\b/g],
        ["creepy", /\b(creepy|hehe|heh heh|muahaha|mwahaha|evil|lurking|sinister|secret plan)\b/g],
        ["excited", /\b(awesome|amazing|incredible|love|exciting|excited|can't wait|cannot wait|let's go|lets go|finally|yay|best|epic|insane|fantastic|wow)\b/g],
        ["smug", /\b(of course|obviously|told you|too easy|so easy|genius|i knew it|pro tip|naturally|ez)\b/g],
        ["gigachad", /\b(gigachad|chad|legend|legendary|alpha|flex|absolute unit|sigma|beast mode)\b/g],
        ["flattered", /\b(thank you|thanks|too kind|aww|so kind|appreciate|compliment|blush)\b/g],
        ["kawaii", /\b(cute|adorable|tiny|baby|kitty|puppy|uwu|sweet)\b/g],
        ["sleepy", /\b(tired|sleepy|sleep|boring|bored|yawn|exhausted|late night)\b/g],
        ["disappointed", /\b(unfortunately|sadly|sad|disappointed|disappointing|failed|didn't work|doesn't work|broke|broken|meh|nope|not good|bad news)\b/g],
        ["awkward", /\b(awkward|oops|um|uh|embarrassing|sorry|my bad|whoops)\b/g],
        ["eyeroll", /\b(yeah right|sure sure|as if|whatever you say|totally not)\b/g],
        ["grumpy", /\b(ugh|whatever|again|mondays|come on|stop it)\b/g],
        ["thinking", /\b(think|thinking|maybe|wonder|hmm|perhaps|consider|i guess|probably|let's see|question|how come)\b/g],
        ["awkward_stare", /\b(anyway|anyways|okay then|right then|moving on)\b/g]
    ];
    var ST_HAND_LEX = [
        ["wave", /\b(hello|hi|hey|welcome|bye|goodbye|see you|see ya)\b/],
        ["shh", /\b(shh|shhh|secret|quiet|don't tell|dont tell|between us|keep it down)\b/],
        ["stop", /\b(stop|wait|hold on|hang on|not so fast|no no|nope|calm down)\b/],
        ["come_here", /\b(come here|come on in|come closer|join me|follow me|let's go see)\b/],
        ["point_self", /\b(myself|personally|about me|me personally|my own)\b/],
        ["count", /\b(three things|three reasons|number one|one, two|reasons|top three|count)\b/],
        ["fist_pump", /\b(yes!|nailed it|got it|boom|win|we won|let's gooo|heck yes)\b/],
        ["point_up", /\b(up there|above|up top|level up|important|rule number|tip)\b/],
        ["point_down", /\b(down here|down below|in the description|below this|down there)\b/],
        ["present_both", /\b(ladies and gentlemen|introducing|behold|here it is|presenting|welcome to)\b/],
        ["hips", /\b(seriously|really\?|excuse me|well well|is that so)\b/],
        ["think", /\b(let me think|i wonder|thinking about|imagine)\b/],
        ["facepalm", /\b(facepalm|stupid|dumb|idiot|why would|what was i thinking|ugh|mistake|so bad)\b/],
        ["head_scratch", /\b(confusing|confused|weird|strange|no idea|huh|puzzled|puzzling|makes no sense|how does)\b/],
        ["shrug", /\b(i don't know|i dont know|who knows|idk|whatever|i guess|somehow|not sure)\b/],
        ["point_cam", /(^\W*(and |so |now |but )?you\b)|\b(you guys|subscribe|comment|let me know|tell me|your turn)\b/],
        ["chin", /\b(hmm|think|thinking|wonder|consider|let me see|let's see)\b/],
        ["both_up", /\b(wow|yay|let's go|lets go|finally|we did it|victory|celebrate|amazing|incredible|insane)\b/],
        ["thumbs_up", /\b(great|good job|nice|awesome|perfect|recommend|like and subscribe|well done|cool)\b/],
        ["point_side", /\b(look at|look|this one|over there|over here|check this out|check it out|below|link|right here|watch this)\b/],
        ["explain", /\b(first|second|third|basically|because|means|step|here's how|the reason|for example|the trick)\b/]
    ];
    // a gesture without an emotion word gets a matching face
    var ST_PAIR = { shrug: "awkward", facepalm: "disappointed", head_scratch: "thinking", both_up: "excited", thumbs_up: "excited", chin: "thinking",
                    think: "thinking", fist_pump: "excited", hips: "grumpy", stop: "shocked", shh: "smug" };
    function ST_words(s) { var m = String(s).match(/[A-Za-z0-9']+/g); return m ? m.length : 0; }
    function ST_parseTag(body) {             // "face=x hand=y look=1,2" -> {face, hand, extra}
        var t = { face: "", hand: "", extra: "" }, re = /([A-Za-z]+)\s*=\s*([^\s\]]+)/g, m, ex = [];
        while ((m = re.exec(body)) !== null) {
            var k = m[1].toLowerCase();
            if (k === "face") t.face = m[2].toLowerCase(); else if (k === "hand") t.hand = m[2].toLowerCase(); else ex.push(m[1] + "=" + m[2]);
        }
        t.extra = ex.join(" ");
        return t;
    }
    function ST_tagText(t) { var a = []; if (t.face) a.push("face=" + t.face); if (t.hand) a.push("hand=" + t.hand); if (t.extra) a.push(t.extra); return a.length ? "[" + a.join(" ") + "]" : ""; }
    function ST_parse(src) {
        src = String(src || "").replace(/\r\n?/g, "\n");
        var rows = [], cur = null, re = /\[([^\[\]]*)\]/g, m, pos = 0;
        function newRow() { cur = { text: "", tag: { face: "", hand: "", extra: "" } }; rows.push(cur); }
        function addText(s) {                 // split into sentences: after . ! ? (and ...) + space, or a new line
            var re2 = /[.!?\u2026]+["')\]]*\s+|\n+/g, m2, p2 = 0;
            while ((m2 = re2.exec(s)) !== null) {
                if (!cur) newRow();
                cur.text += s.slice(p2, m2.index + m2[0].length); p2 = m2.index + m2[0].length;
                if (ST_words(cur.text)) newRow();
            }
            if (p2 < s.length) { if (!cur) newRow(); cur.text += s.slice(p2); }
        }
        while ((m = re.exec(src)) !== null) {
            addText(src.slice(pos, m.index)); pos = m.index + m[0].length;
            if (m[1].indexOf("=") < 0) { if (!cur) newRow(); cur.text += m[0]; continue; }      // [laughs]: kept, not spoken
            if (!cur || ST_words(cur.text)) newRow();
            var t = ST_parseTag(m[1]);
            if (t.face) cur.tag.face = t.face; if (t.hand) cur.tag.hand = t.hand;
            if (t.extra) cur.tag.extra = (cur.tag.extra ? cur.tag.extra + " " : "") + t.extra;
            while (src.charAt(pos) === " ") pos++;
        }
        addText(src.slice(pos));
        var out = [];
        for (var i = 0; i < rows.length; i++) {
            if (!ST_words(rows[i].text) && out.length && !ST_tagText(rows[i].tag)) { out[out.length - 1].text += rows[i].text; continue; }
            out.push(rows[i]);
        }
        return out;
    }
    function ST_compose(rows) {
        var s = "";
        for (var i = 0; i < rows.length; i++) {
            var tt = ST_tagText(rows[i].tag), tx = rows[i].text, lead = tx.match(/^\s*/)[0];
            s += tt ? lead + tt + " " + tx.slice(lead.length) : tx;
        }
        return s;
    }
    function ST_hasCodes(rows) { for (var i = 0; i < rows.length; i++) if (ST_tagText(rows[i].tag)) return true; return false; }
    function ST_detectFace(s) {
        var best = "", bs = 0;
        for (var i = 0; i < ST_FACE_LEX.length; i++) {
            var m = s.match(ST_FACE_LEX[i][1]), n = m ? m.length : 0;
            if (n > bs) { bs = n; best = ST_FACE_LEX[i][0]; }
        }
        if (!best && /(\.\.\.|\u2026)\s*$/.test(s)) best = "awkward_stare";
        if (!best && /\?\s*$/.test(s) && /\b(why|how|what|which|who|where|when)\b/.test(s)) best = "thinking";
        if (!best && /!\s*$/.test(s) && !/\b(no|not|never|don't|stop)\b/.test(s)) best = "excited";
        return best;
    }
    function ST_detectHand(s, face) {
        for (var i = 0; i < ST_HAND_LEX.length; i++) if (ST_HAND_LEX[i][1].test(s)) return ST_HAND_LEX[i][0];
        if (face === "thinking") return "chin";
        return "";
    }
    // medium pace: a new face per sentence when the words call for it, back to normal after;
    // a hand gesture lasts at least ~4 words (the engine also keeps every hand >= 1.5 s)
    function ST_auto(rows) {
        var face = "", hand = "", since = 99, gest = false, base = 0;
        for (var i = 0; i < rows.length; i++) {
            var s = String(rows[i].text).toLowerCase().replace(/[,;:"\u201c\u201d]+/g, " ").replace(/\s+/g, " "), nw = ST_words(s), t = rows[i].tag;
            t.face = ""; t.hand = "";
            if (!nw) continue;
            var f0 = ST_detectFace(s), h = ST_detectHand(s, f0), f = f0 || ST_PAIR[h] || "normal";
            if (f !== face) { t.face = f; face = f; }
            if (!h && gest && nw >= 4) { base++; h = (nw >= 8 && base % 2) ? "explain" : "crossed"; }
            if (!h && !hand) h = "crossed";
            if (h && h !== hand && (since >= 4 || !hand)) { t.hand = h; hand = h; since = 0; gest = !(h === "crossed" || h === "explain" || h === "relaxed"); }
            since += nw;
        }
        return rows;
    }

    // ------------------------------------------------------------------ rig (precomp contents)
    function buildRig(rig, items, mapName, mainComp, L) {
        while (rig.numLayers) { rig.layer(1).locked = false; rig.layer(1).remove(); }
        var U = 'var U=comp("' + esc(mainComp.name) + '").layer("' + esc(L.name) + '");';
        var C = 'var C=thisComp.layer("' + SOLVER + '");';
        function u(n) { return 'U.effect("' + n + '")(1).valueAtTime(time+U.startTime)'; }
        function c(n) { return 'C.effect("' + n + '")(1)'; }

        // --- solver (computed values, nothing to edit)
        var S = rig.layers.addNull(rig.duration); S.name = SOLVER; S.enabled = false; S.shy = true; S.label = 9;
        function ctl(type, name, expr) { var e = addEffect(S, type, name); e.property(1).expression = expr; return e; }
        var NAT = 'function nat(c,a){var m=Math.max(c[0],c[1],c[2],0.000001);return [1-a+a*c[0]/m,1-a+a*c[1]/m,1-a+a*c[2]/m];}';
        // 1.4.6 auto light. ONE expression samples the video under the mascot per frame ("Raw Light" +
        // "Raw Colours"); the others only read those (smoothed over a few frames, but never across a scene cut).
        //  * background = the top layer under the mascot that covers the frame (not MASCOT layers, not adjustment layers)
        //  * direction  = where the BRIGHT part of the picture is (half: seen from the frame, half: from the mascot)
        //  * strength   = how bright + how contrasty the picture is; flat picture -> soft light from above
        // 1.6.5: "containingComp" exists only in scripts, NOT in expressions (it made the whole auto light fail)
        var MCX = 'var MC=comp("' + esc(mainComp.name) + '");';
        var RAW = U + MCX + 'var W=MC.width,H=MC.height,NX=8,NY=5,t=time+U.startTime;' +
            'function cover(B){var h=0,P=[[0.5,0.5],[0.2,0.2],[0.8,0.2],[0.2,0.8],[0.8,0.8]];for(var q=0;q<5;q++){var lp=B.fromComp([W*P[q][0],H*P[q][1]],t);' +
            ' if(B.sampleImage([lp[0],lp[1]],[3,3],true,t)[3]>0.5)h++;}return h;}' +
            'function pick(){if(' + u("Use chosen Background Layer") + '>0.5){try{var Bc=U.effect("Background Layer")(1);if(Bc)return Bc;}catch(e0){}}' +
            ' for(var i=U.index+1;i<=MC.numLayers;i++){var B=MC.layer(i);try{if(!B.hasVideo||!B.enabled||t<B.inPoint||t>=B.outPoint)continue;' +
            ' if(B.name.indexOf("MASCOT")==0)continue;var adj=false;try{adj=B.source.name.indexOf("Adjustment Layer")==0;}catch(e1){}if(adj)continue;' +
            ' if(cover(B)>=3)return B;}catch(e){}}return null;}' +
            'var B=pick(),Ls=[],sl=0,n=0,ar=0,ag=0,ab=0;' +
            'if(B){var s=B.scale.valueAtTime(t);var kx=Math.max(0.01,Math.abs(s[0])/100),ky=Math.max(0.01,Math.abs(s[1])/100);' +
            ' for(var j=0;j<NY;j++){for(var i=0;i<NX;i++){var p=[(i+0.5)*W/NX,(j+0.5)*H/NY];var lp=B.fromComp(p,t);' +
            '  var c=B.sampleImage([lp[0],lp[1]],[W/NX/4/kx,H/NY/4/ky],true,t);if(c[3]<0.5)continue;' +
            '  var l=0.299*c[0]+0.587*c[1]+0.114*c[2];Ls.push([p[0],p[1],l,c[0],c[1],c[2]]);sl+=l;n++;ar+=c[0];ag+=c[1];ab+=c[2];}}}';
        var RAWCALC = 'var R1=[0,0,-1],R2=[0,0,0];function P2(a,b){return Math.round(clamp(a,0,1)*999)*1000+Math.round(clamp(b,0,1)*999);}' +
            'if(n>=8){var m=sl/n,mxl=0;ar/=n;ag/=n;ab/=n;for(var q=0;q<Ls.length;q++)mxl=Math.max(mxl,Ls[q][2]);var th=m+0.7*(mxl-m);' +
            ' var sw=0,sx=0,sy=0,kl=0,kr=0,kg=0,kb=0;' +
            ' for(var q=0;q<Ls.length;q++){var e=Ls[q];var w=Math.max(0,e[2]-th);w=w*w*w+0.000000001;sw+=w;sx+=w*e[0];sy+=w*e[1];kl+=w*e[2];kr+=w*e[3];kg+=w*e[4];kb+=w*e[5];}' +
            ' sx/=sw;sy/=sw;kl/=sw;kr/=sw;kg/=sw;kb/=sw;' +
            ' var dx=(sx-W/2)/(W/2),dy=-(sy-H/2)/(H/2);' +
            ' var con=Math.max(0,kl-m),g=clamp(con*5,0,1);' +
            ' dx=clamp(dx*1.6,-1,1)*g;dy=clamp(dy*1.6,-1,1)*g+0.4*(1-g);' +
            ' R1=[dx,dy,clamp(0.18+0.8*m+1.1*con,0.08,1)];R2=[P2(kr,kg),P2(kb,ar),P2(ag,ab)];}';
        ctl("ADBE Point3D Control", "Raw Light [x, y, strength]", RAW + RAWCALC + 'R1;');
        ctl("ADBE Point3D Control", "Raw Colours (packed)", RAW + RAWCALC + 'R2;');
        // smoothed (scene cuts are kept sharp): A = [dx, dy, it, kr, kg, kb, ar, ag, ab], ok = a background was found
        var SMOOTH = U + 'var R1=thisLayer.effect("Raw Light [x, y, strength]")(1),R2=thisLayer.effect("Raw Colours (packed)")(1);' +
            'function D2(v){var a=Math.floor(v/1000+0.0000001);return [a/999,(v-a*1000)/999];}' +
            'var nS=Math.max(1,Math.round(' + u("Light Smoothing (frames)") + ')+1),fdS=thisComp.frameDuration,A=[0,0,0,0,0,0,0,0,0],cS=0,c0=null;' +
            'var tF=Math.round(time/fdS)*fdS;for(var kS=0;kS<nS;kS++){var tS=tF-kS*fdS;var r1=R1.valueAtTime(tS);if(r1[2]<0)break;var r2=R2.valueAtTime(tS);' +
            ' var p=D2(r2[0]),q=D2(r2[1]),v=D2(r2[2]);var cc=[r1[0],r1[1],r1[2],p[0],p[1],q[0],q[1],v[0],v[1]];' +
            ' if(c0&&Math.abs(cc[6]-c0[6])+Math.abs(cc[7]-c0[7])+Math.abs(cc[8]-c0[8])>0.15)break;if(!c0)c0=cc;' +
            ' for(var z=0;z<9;z++)A[z]+=cc[z];cS++;}' +
            'var ok=cS>0;if(ok)for(var z=0;z<9;z++)A[z]/=cS;';
        var MIX = 'var mx=clamp(' + u("Auto <-> Manual %") + '/100,0,1);if(Math.round(' + u("Light Mode") + ')==2)mx=1;';
        // a direction / a position -> the mascot's own (rotated / mirrored) space, y = up
        var REL = 'function relD(dx,dy){var tm=time+U.startTime;var an=-U.rotation.valueAtTime(tm)*Math.PI/180;var yy=-dy;' +
            'var rx=dx*Math.cos(an)-yy*Math.sin(an),ry=dx*Math.sin(an)+yy*Math.cos(an);' +
            'var sc=U.scale.valueAtTime(tm);if(sc[0]<0)rx=-rx;if(sc[1]<0)ry=-ry;return [clamp(rx,-1,1),clamp(-ry,-1,1)];}' +
            'function rel(px,py){var tm=time+U.startTime;' + MCX + 'var cen=U.toComp([thisComp.width/2,thisComp.height/2],tm);' +
            'return relD((px-cen[0])/(MC.width/2),-(py-cen[1])/(MC.height/2));}';
        ctl("ADBE Point3D Control", "Probe [x, y, intensity]", SMOOTH + MIX + REL +
            'var mp=U.toComp(' + u("Manual Light Position") + ',time+U.startTime);var m=rel(mp[0],mp[1]);var mi=' + u("Manual Intensity %") + '/100;' +
            'var a=[m[0],m[1],mi];if(ok){var r=relD(A[0],A[1]);a=[r[0],r[1],A[2]];}' +
            'var o=[a[0]+(m[0]-a[0])*mx,a[1]+(m[1]-a[1])*mx,a[2]+(mi-a[2])*mx];' +
            'var an=' + u("Light Direction Offset") + '*Math.PI/180;var ca=Math.cos(an),sa=Math.sin(an);' +
            '[o[0]*ca+o[1]*sa,-o[0]*sa+o[1]*ca,o[2]];');
        ctl("ADBE Slider Control", "Intensity", C + U + 'clamp(' + c("Probe [x, y, intensity]") + '[2]*' + u("Light Intensity %") + '/100,0.02,1.6);');
        ctl("ADBE Color Control", "Light Color", SMOOTH + MIX +
            'var m=' + u("Manual Light Color") + ';var a=ok?[A[3],A[4],A[5]]:[m[0],m[1],m[2]];' +
            '[a[0]+(m[0]-a[0])*mx,a[1]+(m[1]-a[1])*mx,a[2]+(m[2]-a[2])*mx,1];');
        ctl("ADBE Color Control", "Ambient Color", SMOOTH + MIX +
            'var m=' + u("Manual Ambient Color") + ';var a=ok?[A[6],A[7],A[8]]:[m[0],m[1],m[2]];' +
            '[a[0]+(m[0]-a[0])*mx,a[1]+(m[1]-a[1])*mx,a[2]+(m[2]-a[2])*mx,1];');
        ctl("ADBE Slider Control", "Exposure", C + U +
            'var a=' + c("Ambient Color") + ';var s=0.299*a[0]+0.587*a[1]+0.114*a[2];' +
            'var it=' + c("Probe [x, y, intensity]") + '[2];var SM=clamp(' + u("Scene Match %") + '/100,0,2);' +
            'var e0=clamp(0.35+s*1.1+Math.min(it,1)*0.25,0.4,1.12);clamp(1+(e0-1)*SM,0.3,1.3);');
        ctl("ADBE Point3D Control", "L", C + U + 'var p=' + c("Probe [x, y, intensity]") + ';normalize([p[0],p[1],' + u("Light Height %") + '/100]);');
        ctl("ADBE Point3D Control", "H", C + 'var L=' + c("L") + ';normalize([L[0],L[1],L[2]+1]);');
        ctl("ADBE Point3D Control", "Lrim", C + 'var L=' + c("L") + ';normalize([L[0],L[1],-0.35]);');
        ctl("ADBE Point3D Control", "Lit Mult", C + U + NAT +
            'var k=nat(' + c("Light Color") + ',clamp(' + u("Light Color Strength %") + '/100*(0.6+0.8*clamp(' + u("Scene Match %") + '/100,0,2)),0,1));var e=' + c("Exposure") + ';' +
            'var g=clamp(' + u("Light Intensity %") + '/100,0,3);var sh=' + c("Shadow Mult") + ';' +
            '[clamp(sh[0]+(k[0]*e-sh[0])*g,0,1.9),clamp(sh[1]+(k[1]*e-sh[1])*g,0,1.9),clamp(sh[2]+(k[2]*e-sh[2])*g,0,1.9)];');
        ctl("ADBE Point3D Control", "Shadow Mult", C + U + NAT +
            'var a=nat(' + c("Ambient Color") + ',clamp(' + u("ADV Shadow Tint %") + '/100*(0.6+0.8*clamp(' + u("Scene Match %") + '/100,0,2)),0,1));var e=' + c("Exposure") + ';' +
            'var it=Math.min(1,' + c("Intensity") + ');var f=(' + u("ADV Shadow Floor %") + '/100+(1-it)*0.3);' +
            'f=1-(1-f)*clamp(' + u("Shadow Depth %") + '/100,0,2);f=clamp(f,0,1.2)*e;[a[0]*f,a[1]*f,a[2]*f];');
        ctl("ADBE Color Control", "Highlight Color", C + U + NAT +
            'var k=nat(' + c("Light Color") + ',1-' + u("ADV Highlight White %") + '/100);var s=0.7*Math.max(0,' + u("Skin Shine %") + ')/100;' +
            '[Math.min(1,k[0]*s),Math.min(1,k[1]*s),Math.min(1,k[2]*s),1];');
        ctl("ADBE Color Control", "Rim Color", C + NAT +
            'var k=nat(' + c("Light Color") + ',0.9);var e=' + c("Exposure") + ';[Math.min(1,k[0]*e),Math.min(1,k[1]*e),Math.min(1,k[2]*e),1];');
        ctl("ADBE Color Control", "Line Color", C + NAT +
            'var a=nat(' + c("Ambient Color") + ',0.35);[0.085*a[0],0.055*a[1],0.045*a[2],1];');

        // --- pass layers (bottom -> top as they are added: each add goes on top)
        var TR = 'var d=footage("' + mapName + '").sourceData;var f=Math.floor(time/thisComp.frameDuration+0.001);' +
                 'f=Math.max(0,Math.min(d.n-1,f));';
        function pass(key, name, which) {
            var l = rig.layers.add(items[key], rig.duration);
            l.name = name; l.startTime = 0;
            l.timeRemapEnabled = true;
            var tr = l.property("ADBE Time Remapping");
            tr.expression = TR + 'd.' + which + '[f]+0.5;';
            l.inPoint = 0; l.outPoint = rig.duration;
            l.property("ADBE Transform Group").property("ADBE Anchor Point").setValue([512, 512]);
            l.property("ADBE Transform Group").property("ADBE Position").setValue([512, 512]);
            return l;
        }
        function dotMixer(layer, name, vec) {
            var e = addEffect(layer, "ADBE CHANNEL MIXER", name);
            var V = C + 'var v=' + c(vec) + ';', rows = ["Red", "Green", "Blue"];
            for (var r = 0; r < 3; r++) {
                for (var k = 0; k < 3; k++) findProp(e, rows[r] + "-" + rows[k], r * 4 + k + 1).expression = V + "200*v[" + k + "];";
                findProp(e, rows[r] + "-Const", r * 4 + 4).expression = V + "-100*(v[0]+v[1]+v[2]);";
            }
            var mono = findProp(e, "Monochrome", 13); if (mono) mono.setValue(1);
        }
        function diagMixer(layer, name, vec) {
            var e = addEffect(layer, "ADBE CHANNEL MIXER", name);
            var V = C + 'var v=' + c(vec) + ';', rows = ["Red", "Green", "Blue"];
            for (var r = 0; r < 3; r++) {
                for (var k = 0; k < 3; k++) { var p = findProp(e, rows[r] + "-" + rows[k], r * 4 + k + 1); if (r === k) p.expression = V + "100*v[" + r + "];"; else p.setValue(0); }
                findProp(e, rows[r] + "-Const", r * 4 + 4).setValue(0);
            }
        }
        function levels(layer, name, bExpr, wExpr) {
            var e = addEffect(layer, "ADBE Pro Levels2", name);
            var ib = findProp(e, "Input Black"), iw = findProp(e, "Input White");
            if (!ib || !iw) throw new Error("Levels (Individual Controls) not found - is After Effects in English?");
            ib.expression = bExpr; iw.expression = wExpr;
        }
        function fill(layer, name, colExpr) { findProp(addEffect(layer, "ADBE Fill", name), "Color", 3).expression = colExpr; }

        var base = pass("C_albedo", "lit side", "c");
        var shadow = pass("C_albedo", "shadow side", "c");
        var ao = pass("G_ao", "ambient occlusion", "g");
        var spec = pass("G_gloss", "highlights", "g");
        var wet = pass("G_gloss", "wet gloss", "g");          // 1.5.1: broad wet sheen (Photo look)
        var rim = pass("C_albedo", "rim light", "c");
        var line = pass("C_line", "line art", "c");
        var orig = pass("C_original", "original drawing (Relight Amount)", "c");
        var celM = pass("G_normal", "matte cel (N.L)", "g");
        var specM = pass("G_normal", "matte highlight (N.H)", "g");
        var wetM = pass("G_normal", "matte wet gloss (N.H)", "g");
        var rimM = pass("G_normal_smooth", "matte rim", "g");

        diagMixer(base, "lit colour", "Lit Mult");
        diagMixer(shadow, "shadow colour", "Shadow Mult");
        dotMixer(celM, "N.L", "L");
        levels(celM, "cel step", U + '(' + u("ADV Cel Threshold %") + '-' + u("ADV Cel Softness %") + ')/100;',
                                 U + '(' + u("ADV Cel Threshold %") + '+Math.max(0.05,' + u("ADV Cel Softness %") + '))/100;');
        shadow.setTrackMatte(celM, TrackMatteType.LUMA_INVERTED);
        ao.blendingMode = BlendingMode.MULTIPLY;
        ao.property("ADBE Transform Group").property("ADBE Opacity").expression = U + 'clamp(' + u("ADV AO Strength %") + ',0,100);';

        dotMixer(specM, "N.H", "H");
        var SZ = C + U + 'var it=Math.min(1.3,' + c("Intensity") + ');var r=clamp(' + u("Roughness %") + '/100,0,1);' +
            'var mn=' + u("ADV Highlight Size Min %") + '/100,mx=' + u("ADV Highlight Size Max %") + '/100;' +
            'var t=1-(mn+(mx-mn)*Math.pow(Math.max(0,it),1.5))*(0.4+1.7*r);' +
            'var s=Math.max(0.0005,' + u("ADV Highlight Softness %") + '/100*(0.3+2*r));';
        levels(specM, "highlight step", SZ + 't-s;', SZ + 't+s;');
        fill(spec, "highlight colour", C + c("Highlight Color") + ';');
        spec.blendingMode = BlendingMode.SCREEN;
        spec.property("ADBE Transform Group").property("ADBE Opacity").expression = C + U +
            'var r=clamp(' + u("Roughness %") + '/100,0,1);95*Math.min(1,' + c("Intensity") + '*1.6)*clamp(' + u("Skin Shine %") + '/100,0,1)*(1.25-0.7*r);';
        spec.setTrackMatte(specM, TrackMatteType.LUMA);
        dotMixer(wetM, "N.H wet", "H");
        var WZ = U + 'var r=clamp(' + u("Roughness %") + '/100,0,1);var b=1-0.16*(0.35+r);';
        levels(wetM, "wet step", WZ + 'b;', WZ + '1.0;');
        fill(wet, "wet colour", C + c("Highlight Color") + ';');
        wet.blendingMode = BlendingMode.SCREEN;
        wet.property("ADBE Transform Group").property("ADBE Opacity").expression = C + U +
            'clamp(60*clamp(' + u("Wet Gloss %") + '/100,0,2)*Math.min(1,' + c("Intensity") + '*1.4),0,100);';
        wet.setTrackMatte(wetM, TrackMatteType.LUMA);

        dotMixer(rimM, "rim dot", "Lrim");
        levels(rimM, "rim step", U + u("ADV Rim Width %") + '/100;', U + u("ADV Rim Width %") + '/100+0.05;');
        fill(rim, "rim colour", C + c("Rim Color") + ';');
        rim.property("ADBE Transform Group").property("ADBE Opacity").expression = C + U +
            'clamp(80*Math.min(1,' + c("Intensity") + ')*0.85*' + u("Rim Light %") + '/100,0,100);';
        rim.setTrackMatte(rimM, TrackMatteType.LUMA);

        fill(line, "line colour", C + c("Line Color") + ';');
        orig.property("ADBE Transform Group").property("ADBE Opacity").expression = U + '100-clamp(' + u("Relight Amount %") + ',0,100);';

        celM.enabled = false; specM.enabled = false; rimM.enabled = false; wetM.enabled = false;
        celM.shy = specM.shy = rimM.shy = true;
        S.moveToBeginning();
        for (var i = 1; i <= rig.numLayers; i++) rig.layer(i).locked = true;
    }

    // ------------------------------------------------------------------ mascot layer transforms + specials in the main comp
    function linkMascot(L, voice, mapName, roll) {
        var tr = L.property("ADBE Transform Group");
        var M = 'var d=null;try{d=footage("' + mapName + '").sourceData;}catch(e){}' +
                'var fr=Math.floor((time-thisLayer.startTime)/thisComp.frameDuration+0.001);' +
                'var af=Math.max(1,effect("Anim fps")(1));var ts=Math.floor(time*af)/af;';
        var Z = presenceWindow(voice, mapName, roll);      // 1.9: pk (0 hidden .. 1 in), pty (in/out kind), PIN (follow the background)
        tr.property("ADBE Rotate Z").expression = M + 'var tl=0;if(d&&d.tilt&&fr>=0&&fr<d.n)tl=d.tilt[fr];value+effect("Head Tilt")(1)+tl;';
        tr.property("ADBE Scale").expression = M + Z + 'var b=effect("Breathing %")(1)/100;var f=PIN?PIN[1]:1;' +
            'if(pty=="pop"&&pk<1){var q=e-1;f*=Math.max(0,1+2.70158*q*q*q+1.70158*q*q);}' +
            'if(pty=="depth"&&pk<1)f*=0.3+0.7*e;' +
            'var qx=1,qy=1;if(pty=="drop"&&pk<1){if(pk<0.5){qx=0.9;qy=1.12;}else{var v=(pk-0.5)/0.5;var q=Math.exp(-4*v)*Math.cos(3*Math.PI*v);qx=1+0.28*q;qy=1-0.28*q;}}' +
            '[value[0]*f*qx,value[1]*f*qy*(1+0.006*b*Math.sin(2*Math.PI*ts/3.6))];';
        tr.property("ADBE Position").expression = M + Z + 'var j=[0,0];if(d&&d.jit&&fr>=0&&fr<d.n)j=d.jit[fr];' +
            'var bp=PIN?add(value,PIN[0]):value;' +
            'if(pty=="drop"&&pk<0.5){var u=pk/0.5;bp=add(bp,[0,-(bp[1]+20)*(1-u*u)]);}' +
            'if(pk<1&&pty!="pop"&&pty!="fade"&&pty!="cut"&&pty!="drop"&&pty!="roll"&&pty!="poof"){var sc=thisLayer.scale.value;var sw=Math.abs(sc[0])/100*width,sh=Math.abs(sc[1])/100*height;' +
            'var ox=bp[0]<thisComp.width/2?-(bp[0]+sw):(thisComp.width-bp[0]+sw);' +
            'if(pty=="rise")bp=add(bp,[0,(thisComp.height-bp[1]+sh)*(1-e)]);' +
            'else if(pty=="peek")bp=add(bp,[ox*(1-pkk),0]);' +
            'else if(pty=="jump")bp=add(bp,[ox*(1-pk),-Math.sin(Math.PI*clamp(pk,0,1))*thisComp.height*0.28]);' +
            'else if(pty=="depth")bp=add(bp,[0,-(1-e)*thisComp.height*0.08]);' +
            'else bp=add(bp,[ox*(1-e),0]);}' +
            'seedRandom(Math.floor(time*af),true);var a=effect("Tremble")(1);add(add(bp,j),mul([random(-1,1),random(-1,1)],a*2.5));';
        tr.property("ADBE Opacity").expression = specialWindow(voice, "camfix", 1.5, mapName) + Z +
            'u>=0?0:(pk<=0?0:(pty=="roll"&&pk<1?0:(pty=="poof"&&pk<1&&pk<=(pio==1?0.3:0.7)?0:((pty=="fade"||pty=="depth")&&pk<1?value*e:value))));';
    }
    // 1.9 presence: WHEN Lumo is on screen. Windows = 'show' markers on the voice layer (duration = how long;
    // "show in=slide out=pop pin=..."), else the pres list of the map (presence=auto). No windows = always on screen.
    // pk: 0 hidden .. 1 fully in; e: eased pk; pty: slide | peek | jump | depth | rise | pop | fade | cut | roll | drop | poof
    // (1.10: roll = ball layers in front, drop = falls in with a squash, poof = smoke cloud; pio 1 = coming in, 2 = going out); PIN: [comp offset, scale factor] when
    // Lumo is pinned to a (moving) background layer: pin=<layer name, URI-encoded>|x|y|t (a point in that layer, the time it was set)
    function presenceWindow(voice, mapName, roll) {
        return 'var ROLL=' + (roll ? 'true' : 'false') + ';var PV=thisComp.layer("' + esc(voice.name) + '");var PM=PV.marker;var W=[],pn="",pk=1,pty="cut",PIN=null,pio=0;' +
               'for(var i=1;i<=PM.numKeys;i++){var k=PM.key(i),cm=k.comment;if(!/^\\s*show\\b/.test(cm))continue;' +
               'var mi=cm.match(/\\bin=(\\w+)/),mo=cm.match(/\\bout=(\\w+)/),mp=cm.match(/\\bpin=(\\S+)/);' +
               'W.push([k.time,k.duration>0?k.duration:3,mi?mi[1]:"slide",mo?mo[1]:"slide",mp?mp[1]:""]);}' +
               'if(!W.length){try{var pr=footage("' + mapName + '").sourceData.pres;if(pr)for(var i=0;i<pr.length;i++)W.push([pr[i][0]+PV.startTime,pr[i][1],pr[i][2]||"slide",pr[i][3]||"slide",""]);}catch(e0){}}' +
               'function DU(k){return k=="peek"?0.9:(k=="roll"?1.1:(k=="drop"?0.7:(k=="poof"?0.6:((k=="jump"||k=="depth")?0.5:0.3))));}' +
               'if(W.length){pk=0;for(var i=0;i<W.length;i++){var a0=time-W[i][0],b0=W[i][0]+W[i][1]-time;if(a0<0||b0<=0)continue;' +
               'var di=DU(W[i][2]),dq=DU(W[i][3]);pn=W[i][4];if(a0<di&&a0/di<=b0/dq){pk=a0/di;pty=W[i][2];pio=1;}else if(b0<dq){pk=b0/dq;pty=W[i][3];pio=2;}else{pk=1;}}}'+'if(pty=="roll"&&!ROLL)pty="slide";' +
               'if(pty=="cut")pk=pk>0?1:0;' +
               'if(!pn){for(var i=1;i<=PM.numKeys;i++){var k=PM.key(i),m2=k.comment.match(/^\\s*pin=(\\S+)/);' +
               'if(m2&&time>=k.time&&time<k.time+(k.duration>0?k.duration:1e9))pn=m2[1];}}' +
               'if(pn){var q2=pn.split("|");if(q2.length==4){try{var BL=thisComp.layer(decodeURIComponent(q2[0]));' +
               'var pp=[parseFloat(q2[1]),parseFloat(q2[2])],tq=parseFloat(q2[3]);var c0=BL.toComp(pp,tq),c1=BL.toComp(pp);' +
               'var k0=length(BL.toComp(add(pp,[100,0]),tq),c0),k1=length(BL.toComp(add(pp,[100,0])),c1);' +
               'PIN=[sub(c1,c0),k0>0.001?k1/k0:1];}catch(e1){PIN=null;}}}' +
               'var e=1-Math.pow(1-clamp(pk,0,1),3);' +
               // peek: comes 35 % in, waits, then the rest; jump: an arc from the side; depth: from far away (small, faded, higher)
               'function EO(x){x=clamp(x,0,1);return 1-Math.pow(1-x,3);}' +
               'var pkk=pk<0.45?0.35*EO(pk/0.45):(pk<0.7?0.35:0.35+0.65*EO((pk-0.7)/0.3));';
    }
    // u = seconds into the special (-1 = not active), D = its duration, P = its text (dir=left ...)
    // sources: markers on the voice layer (live) + fx= lines of the timeline .txt (after Update)
    function specialWindow(voice, name, dflt, mapName) {
        return 'var V=thisComp.layer("' + esc(voice.name) + '");var Mk=V.marker;var u=-1,D=' + dflt + ',P="";' +
               'for(var i=1;i<=Mk.numKeys;i++){var k=Mk.key(i);if(k.comment.indexOf("fx=' + name + '")<0)continue;' +
               'var dd=k.duration>0?k.duration:' + dflt + ';if(time>=k.time&&time<k.time+dd){u=time-k.time;D=dd;P=k.comment;}}' +
               'try{var fd=footage("' + mapName + '").sourceData.fx;if(fd){for(var i=0;i<fd.length;i++){if(fd[i][2]!="' + name + '")continue;' +
               'var t0=fd[i][0]+V.startTime;if(time>=t0&&time<t0+fd[i][1]){u=time-t0;D=fd[i][1];P="dir="+fd[i][3];}}}}catch(e){}';
    }
    function ensureSpecials(comp, L, voice, toolDir, rigName, mapName, style) {
        var folder = lumoFolder();
        var lit = 'var ML=thisComp.layer("' + esc(L.name) + '");var Sv=comp("' + esc(rigName) + '").layer("' + SOLVER + '");' +
                  'var A=clamp(ML.effect("Relight Amount %")(1)/100,0,1)*0.6;';
        var specs = [["camfix", "X_camfix.png", 1.5], ["wipe", "X_wipe.png", 0.8]];
        for (var s = 0; s < specs.length; s++) {
            var nm = "MASCOT special " + specs[s][0] + " [" + voice.source.id + "]", sl = null, i;
            for (i = 1; i <= comp.numLayers; i++) if (comp.layer(i).name == nm) sl = comp.layer(i);
            var file = resDir(toolDir) + "\\assets\\specials\\" + specs[s][1];
            var pf = resDir(toolDir) + "\\assets_photo\\specials\\" + specs[s][1];        // 1.5: the Photo look has its own
            if (style === "photo" && new File(pf).exists) file = pf;
            if (!new File(file).exists) continue;
            if (sl) {          // look changed: same layer (your timing / matte stay), other picture
                var cur = ""; try { cur = sl.source.file.fsName; } catch (e1) {}
                if (cur && new File(cur).fsName !== new File(file).fsName) {
                    var it2 = importOrRefresh(file, folder, false);
                    try { it2.mainSource.alphaMode = AlphaMode.STRAIGHT; } catch (e2) {}
                    var lk2 = sl.locked; sl.locked = false; sl.replaceSource(it2, false); sl.locked = lk2;
                }
            }
            if (!sl) {
                var it = importOrRefresh(file, folder, false);
                try { it.mainSource.alphaMode = AlphaMode.STRAIGHT; } catch (e0) {}
                sl = comp.layers.add(it); sl.name = nm; sl.moveBefore(L);
                sl.startTime = 0; sl.inPoint = 0; sl.outPoint = comp.duration;
                var mixer = addEffect(sl, "ADBE CHANNEL MIXER", "light tint"), rows = ["Red", "Green", "Blue"];
                for (var r = 0; r < 3; r++) {
                    for (var k = 0; k < 3; k++) { var p = findProp(mixer, rows[r] + "-" + rows[k], r * 4 + k + 1); if (r === k) p.expression = lit + 'var v=Sv.effect("Lit Mult")(1).valueAtTime(time-ML.startTime);100*(1-A+A*v[' + r + ']);'; else p.setValue(0); }
                    findProp(mixer, rows[r] + "-Const", r * 4 + 4).setValue(0);
                }
                sl.motionBlur = true;
            }
            var w = sl.source.width, h = sl.source.height, tr = sl.property("ADBE Transform Group");
            var W = specialWindow(voice, specs[s][0], specs[s][2], mapName) + 'var p=clamp(u/D,0,1);var f12=Math.floor(time*12);';
            tr.property("ADBE Opacity").expression = W + 'u>=0?100:0;';
            if (specs[s][0] === "camfix") {
                tr.property("ADBE Anchor Point").setValue([w / 2, h]);
                // leans in from below (overshoot), "fixes" the camera with small stepped nudges, leaves downwards
                tr.property("ADBE Position").expression = W + 'seedRandom(f12,true);var j=(p>0.15&&p<0.85)?[random(-5,5),random(-3,3)]:[0,0];' +
                    'var inn=Math.min(1,u/0.25),out=Math.min(1,Math.max(0,(u-(D-0.25))/0.25));' +
                    '[thisComp.width/2,thisComp.height*1.33+(1-inn)*thisComp.height*0.8+out*thisComp.height*1.0]+j;';
                tr.property("ADBE Scale").expression = W + 'var s=thisComp.height*1.7/' + h + '*100;var inn=Math.min(1,u/0.25);' +
                    'var o=1+Math.sin(inn*Math.PI)*0.06;[s*o,s*o];';
                tr.property("ADBE Rotate Z").expression = W + 'var st=Math.floor(p*6)/6;-4+6*st;';
            } else {
                tr.property("ADBE Anchor Point").setValue([w / 2, h * 0.55]);
                tr.property("ADBE Position").expression = W + 'var e=p*p*(3-2*p);var left=P.indexOf("dir=left")>=0;var x0=-0.3,x1=1.3;if(left){x0=1.3;x1=-0.3;}' +
                    '[thisComp.width*(x0+(x1-x0)*e),thisComp.height*(0.74-0.12*Math.sin(Math.PI*e))];';
                tr.property("ADBE Scale").expression = W + 'var s=thisComp.height*1.15/' + h + '*100;var left=P.indexOf("dir=left")>=0;[left?-s:s,s];';
                tr.property("ADBE Rotate Z").expression = W + 'var left=P.indexOf("dir=left")>=0;(left?1:-1)*(-25+50*p);';
                ensureWipeMatte(comp, sl, W, voice);
            }
        }
    }

    // 1.10 photo match: grain + depth blur, always the LAST effects (after the look / light), driven by two sliders of the MASCOT.
    // Other layers (roll / poof) read the sliders of the MASCOT (src = expression prefix that defines ML0).
    function ensureMatchFx(L, src) {
        // 1.10.2: After Effects REBUILDS the effect list on every addProperty / moveTo: all effect references taken
        // before are dead ("Object is invalid"). So every step looks its effect up again by name.
        function E(n) { return L.property("ADBE Effect Parade").property(n); }
        if (!E("photo grain")) L.property("ADBE Effect Parade").addProperty("ADBE Noise").name = "photo grain";
        if (!E("depth blur")) L.property("ADBE Effect Parade").addProperty("ADBE Gaussian Blur 2").name = "depth blur";
        var ctl = src ? function (n) { return src + 'var v=0;try{v=ML0.effect("' + n + '")(1);}catch(e){}'; } : function (n) { return 'var v=0;try{v=effect("' + n + '")(1);}catch(e){}'; };
        try { E("photo grain").property(2).setValue(0); } catch (e0) {}            // mono grain
        try { E("photo grain").property(3).setValue(0); } catch (e1) {}            // no clipping
        E("photo grain").property(1).expression = ctl("Photo Grain %") + 'v*0.3;';
        E("depth blur").property(1).expression = ctl("Depth Blur") + 'v/Math.max(0.05,Math.abs(transform.scale[0])/100);';
        try { var par = L.property("ADBE Effect Parade"); E("photo grain").moveTo(par.numProperties); } catch (e2) {}
        try { var par2 = L.property("ADBE Effect Parade"); E("depth blur").moveTo(par2.numProperties); } catch (e3) {}
    }

    // 1.10 entrances / exits drawn as their own layers (no passes to render): show in=roll (rolled up as a ball,
    // rolls in - the ball really turns, so it has no painted highlight - and uncurls) and in=poof (a smoke cloud).
    // They follow the MASCOT layer through toComp (position, scale, pin) and get the same light tint as the specials.
    function rollAssets(toolDir, style) {
        return style === "photo" && new File(resDir(toolDir) + "\\assets_photo\\specials\\R_ball.png").exists;
    }
    function ensureEntrances(comp, L, voice, toolDir, rigName, mapName, style) {
        var folder = lumoFolder(), roll = rollAssets(toolDir, style), id = voice.source.id;
        var lit = 'var ML0=thisComp.layer("' + esc(L.name) + '");var Sv=comp("' + esc(rigName) + '").layer("' + SOLVER + '");' +
                  'var A=clamp(ML0.effect("Relight Amount %")(1)/100,0,1)*0.6;';
        var Z = 'var ML=thisComp.layer("' + esc(L.name) + '");' + presenceWindow(voice, mapName, roll) +
                'var K=length(ML.toComp([650,621]),ML.toComp([550,621]))/100;var SG=ML.transform.scale.value[0]<0?-1:1;';
        // name, file, anchor, kind
        var specs = [["roll shine", "R_ball_shine.png", [550, 621], "shine"], ["roll ball", "R_ball.png", [550, 621], "ball"], ["roll curl1", "R_curl1.png", [512, 950], "c1"],
                     ["roll curl2", "R_curl2.png", [512, 950], "c2"], ["poof 1", "P_poof1.png", [384, 400], "p1"],
                     ["poof 2", "P_poof2.png", [384, 400], "p2"], ["poof 3", "P_poof3.png", [384, 400], "p3"]];
        for (var s = 0; s < specs.length; s++) {
            var nm = "MASCOT " + specs[s][0] + " [" + id + "]", sl = null, i, kind = specs[s][3];
            for (i = 1; i <= comp.numLayers; i++) if (comp.layer(i).name == nm) sl = comp.layer(i);
            var file = resDir(toolDir) + "\\assets_photo\\specials\\" + specs[s][1];       // smoke: both looks; the ball: Photo only
            if ((kind.charAt(0) !== "p" && !roll) || !new File(file).exists) {
                if (sl) { try { sl.locked = false; sl.remove(); } catch (eR) {} }
                continue;
            }
            if (!sl) {
                var it = importOrRefresh(file, folder, false);
                try { it.mainSource.alphaMode = AlphaMode.STRAIGHT; } catch (e0) {}
                sl = comp.layers.add(it); sl.name = nm; sl.moveBefore(L);
                sl.startTime = 0; sl.inPoint = 0; sl.outPoint = comp.duration;
                var mixer = addEffect(sl, "ADBE CHANNEL MIXER", "light tint"), rows = ["Red", "Green", "Blue"];
                for (var r = 0; r < 3; r++) {
                    for (var k = 0; k < 3; k++) { var p = findProp(mixer, rows[r] + "-" + rows[k], r * 4 + k + 1); if (r === k) p.expression = lit + 'var v=Sv.effect("Lit Mult")(1).valueAtTime(time-ML0.startTime);100*(1-A+A*v[' + r + ']);'; else p.setValue(0); }
                    findProp(mixer, rows[r] + "-Const", r * 4 + 4).setValue(0);
                }
                sl.motionBlur = true; sl.shy = true;
            }
            ensureMatchFx(sl, lit);
            var tr = sl.property("ADBE Transform Group");
            tr.property("ADBE Anchor Point").setValue(specs[s][2]);
            if (kind === "ball" || kind === "shine") {
                // rolls without slipping: turned angle = distance / radius; eases in (and away on the exit)
                var B = Z + 'var on=pty=="roll"&&pk<0.72;var uu=clamp(pk/0.72,0,1);var eb=1-Math.pow(1-uu,3);' +
                        'var C=ML.toComp([550,621]);var sd=C[0]<thisComp.width/2?-1:1;' +
                        'var dist=sd<0?C[0]+330*K:thisComp.width-C[0]+330*K;var dx=sd*dist*(1-eb);';
                tr.property("ADBE Position").expression = B + 'add(C,[dx,-Math.abs(Math.sin(dx/(300*K)*2))*6*K]);';
                // the shine (shade + gloss, light from the upper left) moves with the ball but never turns
                if (kind === "shine") tr.property("ADBE Rotate Z").setValue(0);
                else tr.property("ADBE Rotate Z").expression = B + 'dx/(300*K)*180/Math.PI;';
                tr.property("ADBE Scale").expression = B + (kind === "shine" ? '[100*K,100*K];' : '[100*K*SG,100*K];');
                tr.property("ADBE Opacity").expression = B + 'on?100:0;';
            } else if (kind === "c1" || kind === "c2") {
                var a0 = kind === "c1" ? 0.72 : 0.86, a1 = kind === "c1" ? 0.86 : 1.0;
                var Cc = Z + 'var on=pty=="roll"&&pk>=' + a0 + '&&pk<' + a1 + ';';
                tr.property("ADBE Position").expression = Cc + 'ML.toComp([512,950]);';
                tr.property("ADBE Rotate Z").setValue(0);
                tr.property("ADBE Scale").expression = Cc + '[100*K*SG,100*K];';
                tr.property("ADBE Opacity").expression = Cc + 'on?100:0;';
            } else {
                // the cloud plays forward in time on both: in (he appears inside it) and out (he is gone inside it)
                var n = parseInt(kind.charAt(1), 10), lo = [0, 0, 0.22, 0.5][n], hi = [0, 0.22, 0.5, 1.0][n];
                var Pp = Z + 'var c=pio==1?pk:1-pk;var on=pty=="poof"&&pk<1&&c>=' + lo + '&&c<' + hi + ';';
                tr.property("ADBE Position").expression = Pp + 'add(ML.toComp([550,560]),[0,-40*K*c]);';
                tr.property("ADBE Rotate Z").expression = Pp + '(c-0.5)*12;';
                tr.property("ADBE Scale").expression = Pp + 'var z=124*K*(0.75+0.5*c);[z,z];';
                tr.property("ADBE Opacity").expression = Pp + (n === 3 ? 'on?100*Math.pow(1-clamp((c-0.5)/0.5,0,1),1.3):0;' :
                                                                  (n === 1 ? 'on?100*clamp(c/0.06,0,1):0;' : 'on?100:0;'));
                sl.moveBefore(L);
            }
        }
        // the smoke sits in front of everything of this MASCOT
        for (i = 1; i <= comp.numLayers; i++) {
            var q = comp.layer(i);
            if (q.name.indexOf("MASCOT poof ") === 0 && q.name.indexOf("[" + id + "]") > 0 && q.index > L.index) q.moveBefore(L);
        }
    }

    // matte for the scene transition: the next clip uses this layer as Track Matte (Alpha) ->
    // it is revealed exactly behind the wiping glove
    function ensureWipeMatte(comp, glove, W, voice) {
        var nm = "MASCOT wipe matte [" + voice.source.id + "]", m = null, i;
        for (i = 1; i <= comp.numLayers; i++) if (comp.layer(i).name == nm) m = comp.layer(i);
        if (!m) {
            m = comp.layers.addSolid([1, 1, 1], nm, comp.width, comp.height, comp.pixelAspect, comp.duration);
            m.moveAfter(glove); m.enabled = false; m.label = 11; m.startTime = 0;
            var mk = m.property("ADBE Mask Parade").addProperty("ADBE Mask Atom");
            mk.property("ADBE Mask Feather").setValue([60, 60]);
        }
        var mp = m.property("ADBE Mask Parade").property(1).property("ADBE Mask Shape");
        mp.expression = W + 'var w=thisComp.width,h=thisComp.height;var left=P.indexOf("dir=left")>=0;' +
            'var e=p*p*(3-2*p);var x0=-0.3,x1=1.3;if(left){x0=1.3;x1=-0.3;}var gx=w*(x0+(x1-x0)*e);' +
            'var a=0,b=w;if(u>=0){if(left){a=Math.max(-100,Math.min(w+100,gx+w*0.04));b=w+100;}else{a=-100;b=Math.max(-100,Math.min(w+100,gx-w*0.04));}}' +
            'else{a=-100;b=w+100;}createPath([[a,-100],[b,-100],[b,h+100],[a,h+100]],[],[],true);';
    }

    // ------------------------------------------------------------------ build / update
    function startBuild(comp, voice, toolDir, opts) {
        var mascot = mascotLayerFor(comp, voice);
        var dataDir = dataDirFor(voice, toolDir);
        return startPython(toolDir, voice, dataDir, comp, opts, mascot);
    }
    function rigCurrent(rig, mascot) {         // the rig was made by this version (else: build it new)
        try {
            if (!rig || !mascot || mascot.source !== rig) return false;
            var S = rig.layer(SOLVER); if (!S || !eff(S, "Raw Light [x, y, strength]")) return false;
            var n = 0;
            for (var i = 1; i <= rig.numLayers; i++) {
                var L = rig.layer(i);
                if (L.timeRemapEnabled && String(L.property("ADBE Time Remapping").expression).indexOf('footage("MSmap_') >= 0) n++;
            }
            return n >= 10;
        } catch (e) { return false; }
    }
    // 1.6.5: rigs made by 1.4.6 - 1.6.4 used "U.containingComp" inside the light expressions (not available in
    // expressions = the auto light never worked). Repair them in place (also the stored copy of a baked light).
    function fixLightRig(L) {
        var S = solverOf(L); if (!S) return 0;
        var cn = ""; try { cn = L.containingComp.name; } catch (e) { return 0; }
        var good = 'var MC=comp("' + esc(cn) + '");', n = 0;
        function fx1(t) { return String(t).split("var MC=U.containingComp;").join(good); }
        var lk = S.locked;
        try {
            var par = S.property("ADBE Effect Parade");
            for (var i = 1; i <= par.numProperties; i++) {
                var pr = par.property(i).property(1);
                try { if (pr.canSetExpression && String(pr.expression).indexOf("U.containingComp") >= 0) { S.locked = false; pr.expression = fx1(pr.expression); n++; } } catch (e1) {}
            }
            if (String(S.comment).indexOf("U.containingComp") >= 0) { S.locked = false; S.comment = fx1(S.comment); n++; }
        } finally { try { S.locked = lk; } catch (e2) {} }
        return n;
    }
    function relinkRig(rig, mapName) {         // Update: point the drawings at the new map (no rebuild, the bake stays)
        for (var i = 1; i <= rig.numLayers; i++) {
            var L = rig.layer(i);
            if (!L.timeRemapEnabled) continue;
            var tr = L.property("ADBE Time Remapping"), ex = String(tr.expression);
            if (ex.indexOf('footage("MSmap_') < 0) continue;
            var lk = L.locked; L.locked = false;
            tr.expression = ex.replace(/footage\("MSmap_[^"]*"\)/g, 'footage("' + mapName + '")');
            if (L.outPoint < rig.duration) L.outPoint = rig.duration;
            L.locked = lk;
        }
    }
    function cleanMaps(bin, dataDir, id, keep) {   // old map files / footage items of this voice
        var pre = "MSmap_" + id + "_", v145 = "MSmap_" + id + ".json", i;     // v145 = the one fixed name of 1.4.5
        function mine(n) { n = String(n); return n !== keep && (n === v145 || (n.indexOf(pre) === 0 && /\.json$/.test(n))); }
        for (i = bin.numItems; i >= 1; i--) {
            var it = bin.item(i);
            try { if (it instanceof FootageItem && mine(it.name)) it.remove(); } catch (e) {}
        }
        try {
            var fl = new Folder(dataDir).getFiles("MSmap_*.json");
            for (i = 0; i < fl.length; i++) if (mine(decodeURI(fl[i].name))) { try { fl[i].remove(); } catch (e1) {} }
        } catch (e2) {}
    }
    function importBuild(job, incremental) {
        var comp = job.comp, voice = job.voice, toolDir = job.toolDir, dataDir = job.dataDir;
        var mascot = mascotLayerFor(comp, voice);
        var map = parseJSON(readFile(dataDir + "\\mascot_map.json"));
        if (!map || !map.n) throw new Error("mascot_map.json is missing or broken in " + dataDir);
        app.beginUndoGroup("Lumo");
        try {
            if (app.project.bitsPerChannel < 16) app.project.bitsPerChannel = 16;      // clean highlight edges
            var root = lumoFolder();
            var bin = findFolder(safeName(voice.source.name) + "_" + voice.source.id, root);
            // a NEW map name every build: After Effects keeps the old data of a footage name in memory (and its
            // cached frames), so re-using one name showed the old picks after an Update. New name = new data.
            var mapName = "MSmap_" + voice.source.id + "_" + new Date().getTime().toString(36) + ".json";
            var mf = new File(dataDir + "\\mascot_map.json");
            if (!mf.copy(dataDir + "\\" + mapName) && !new File(dataDir + "\\" + mapName).exists) throw new Error("Could not copy the map file in " + dataDir);
            importOrRefresh(dataDir + "\\" + mapName, bin, false);
            var items = {};
            for (var i = 0; i < PASSES.length; i++)
                items[PASSES[i]] = importOrRefresh(dataDir + "\\passes\\" + PASSES[i] + "\\" + PASSES[i] + "_00001.png", bin, true);
            var dur = map.n / comp.frameRate;
            var rigName = "MASCOT " + safeName(voice.source.name) + " [" + voice.source.id + "]";
            var rig = findComp(rigName);
            var fresh = false;
            var quick = incremental && rigCurrent(rig, mascot) && Math.abs(rig.duration - dur) < 0.0005 && rig.frameRate == comp.frameRate;
            if (quick) {
                relinkRig(rig, mapName);
                mascot.startTime = voice.startTime;
                ensureControls(mascot);
                try { fixLightRig(mascot); } catch (eFx) {}
            } else {
                if (!rig) { rig = app.project.items.addComp(rigName, 1024, 1024, 1, dur, comp.frameRate); rig.parentFolder = root; }
                rig.duration = dur; rig.frameRate = comp.frameRate; rig.hideShyLayers = true;
                if (!mascot) {
                    fresh = true;
                    mascot = comp.layers.add(rig);
                    mascot.name = "MASCOT";
                    mascot.comment = TAG + ":" + voice.source.id + ";";
                    mascot.moveBefore(voice);
                    var s = comp.height * 0.6 / 1024 * 100;
                    var t = mascot.property("ADBE Transform Group");
                    t.property("ADBE Anchor Point").setValue([512, 950]);
                    t.property("ADBE Scale").setValue([s, s]);
                    t.property("ADBE Position").setValue([comp.width * 0.8, comp.height * 0.98]);
                } else if (mascot.source !== rig) mascot.replaceSource(rig, false);
                mascot.startTime = voice.startTime;
                ensureControls(mascot);
                buildRig(rig, items, mapName, comp, mascot);
            }
            linkMascot(mascot, voice, mapName, rollAssets(toolDir, map.style));
            if (fresh) setS("look_" + voice.source.id, "");      // a new MASCOT always gets the look of its style
            applyStyleLook(mascot, map.style, "look_" + voice.source.id);
            ensureSpecials(comp, mascot, voice, toolDir, rigName, mapName, map.style);
            ensureEntrances(comp, mascot, voice, toolDir, rigName, mapName, map.style);
            ensureMatchFx(mascot);
            cleanMaps(bin, dataDir, voice.source.id, mapName);
            setS("lastData", dataDir);
            return { map: map, dataDir: dataDir, quick: quick };
        } finally {
            app.endUndoGroup();
        }
    }

    // ------------------------------------------------------------------ bake the light (fast playback)
    // 1.4.6: only the two expensive "Raw" values (the video sampling) are baked - smoothing, Auto/Manual, Scene Match
    // and every other slider stay live. Keys are read at whole frames only (the packed colours never get blended).
    var BAKE = ["Raw Light [x, y, strength]", "Raw Colours (packed)"];
    function solverOf(L) { try { return L.source.layer(SOLVER); } catch (e) { return null; } }
    function bakeLight(L, bake) {
        var S = solverOf(L); if (!S) { tell("The light parts of the mascot were not found.\nSelect the MASCOT layer, or press Build mascot again."); return false; }
        var rig = L.source, comp = L.containingComp;
        S.locked = false;
        for (var i = 0; i < BAKE.length; i++) {
            var p = eff(S, BAKE[i]).property(1), keep = eff(S, BAKE[i]).name;
            if (bake) {
                if (!p.expression) continue;
                var times = [], vals = [], fd = rig.frameDuration, n = Math.ceil(rig.duration / fd);
                for (var f = 0; f < n; f++) { var t = f * fd; times.push(t); vals.push(p.valueAtTime(t, false)); }
                S.comment = S.comment + "\n#" + BAKE[i] + "#" + p.expression.replace(/\n/g, " ");
                p.expression = "";
                while (p.numKeys) p.removeKey(1);
                p.setValuesAtTimes(times, vals);
            } else {
                var m = S.comment.split("\n"), ex = null;
                for (var k = 0; k < m.length; k++) if (m[k].indexOf("#" + BAKE[i] + "#") === 0) ex = m[k].slice(BAKE[i].length + 2);
                if (!ex) continue;
                while (p.numKeys) p.removeKey(1);
                p.expression = ex;
            }
        }
        if (!bake) S.comment = "";
        S.locked = true;
        return true;
    }

    function addSpecialMarker(kind, dir) {
        var comp = app.project.activeItem;
        if (!(comp instanceof CompItem)) { tell("Open your comp first."); return; }
        var voice = null, i;
        for (i = 1; i <= comp.numLayers && !voice; i++) {
            var L = comp.layer(i);
            if (L.comment.indexOf(TAG + ":") === 0) {
                var id = parseInt(L.comment.split(":")[1], 10);
                for (var j = 1; j <= comp.numLayers; j++) if (comp.layer(j).source && comp.layer(j).source.id === id && comp.layer(j).hasAudio) voice = comp.layer(j);
            }
        }
        if (!voice) { tell("Build the mascot first."); return; }
        var mv;
        if (kind === "moment") { mv = new MarkerValue("face=" + dir); mv.duration = SPECIAL_LEN; }
        else {
            mv = new MarkerValue(kind === "wipe" ? ("fx=wipe" + (dir === "left" ? " dir=left" : "")) : "fx=camfix");
            mv.duration = kind === "wipe" ? 0.8 : 1.5;
        }
        voice.property("Marker").setValueAtTime(comp.time, mv);
    }

    // ------------------------------------------------------------------ panel helpers
    var AVS = 230;
    function idxOf(a, v) { for (var i = 0; i < a.length; i++) if (a[i] === v) return i; return -1; }
    function pad5(n) { var s = String(n); while (s.length < 5) s = "0" + s; return s; }
    function tagged(L) { try { return !!(L && L.comment && L.comment.indexOf(TAG + ":") === 0); } catch (e) { return false; } }
    function findMascot(comp) {
        var sel = comp.selectedLayers, i;
        for (i = 0; i < sel.length; i++) if (tagged(sel[i])) return sel[i];
        for (i = 1; i <= comp.numLayers; i++) if (tagged(comp.layer(i))) return comp.layer(i);
        return null;
    }
    function voiceForMascot(comp, L) {
        var id = parseInt(L.comment.split(":")[1], 10);
        for (var j = 1; j <= comp.numLayers; j++) {
            var x = comp.layer(j);
            if (x.source && x.source.id === id && x.hasAudio) return x;
        }
        return null;
    }
    function voiceKey(prefix, voice) {        // settings key for one voice of one project
        if (!voice || !voice.source) return "";
        var s = (app.project.file ? app.project.file.fsName : "unsaved") + "|" + voice.source.id + "|" + voice.source.name, h = 5381;
        for (var i = 0; i < s.length; i++) h = ((h * 33) + s.charCodeAt(i)) % 2147483647;
        return prefix + "_" + h;
    }
    // 1.6.5: the key above changes when the project is saved / renamed / moved ("unsaved" -> its path), and then the
    // script chosen for a voice was "forgotten" (automatic picks: "no script"). A second key by the AUDIO FILE stays.
    function voiceKeyFile(prefix, voice) {
        try { var s = String(voice.source.file.fsName).toLowerCase(), h = 5381; for (var i = 0; i < s.length; i++) h = ((h * 33) + s.charCodeAt(i)) % 2147483647; return prefix + "_f" + h; } catch (e) { return ""; }
    }
    function voiceKeyUnsaved(prefix, voice) {
        if (!voice || !voice.source) return "";
        var s = "unsaved|" + voice.source.id + "|" + voice.source.name, h = 5381;
        for (var i = 0; i < s.length; i++) h = ((h * 33) + s.charCodeAt(i)) % 2147483647;
        return prefix + "_" + h;
    }
    function vRead(k, v) {
        if (!v) return "";
        var key = voiceKey(k, v), x = getS(key, ""); if (x) return x;
        var alts = [voiceKeyFile(k, v), voiceKeyUnsaved(k, v)];
        for (var i = 0; i < alts.length; i++) {
            if (!alts[i] || alts[i] === key) continue;
            var y = getS(alts[i], "");
            if (y) { setS(key, y); return y; }
        }
        return "";
    }
    function vWrite(k, v, val) { setS(voiceKey(k, v), val); var kf = voiceKeyFile(k, v); if (kf) setS(kf, val); }
    function heardFiles(voice, toolDir) {      // every place a heard.txt of this voice can be
        var out = [], bases = [];
        try { if (app.project.file) { bases.push(app.project.file.parent.fsName + "\\LumoData"); bases.push(app.project.file.parent.fsName + "\\MascotData"); } } catch (e) {}
        bases.push(lumoHome(toolDir) + "\\projects"); bases.push(toolDir + "\\projects");
        for (var i = 0; i < bases.length; i++) out.push(bases[i] + "\\" + safeName(voice.source.name) + "_" + voice.source.id + "\\heard.txt");
        return out;
    }
    function dataPathFor(voice, toolDir) {
        var base = projBase(toolDir);
        return base + "\\" + safeName(voice.source.name) + "_" + voice.source.id;
    }
    function audioLayers(comp) {          // candidate voice-over layers (audio files, not our own layers)
        var out = [];
        for (var i = 1; i <= comp.numLayers; i++) {
            var L = comp.layer(i);
            try { if (L.hasAudio && L.source && L.source.file && !tagged(L) && String(L.name).indexOf("MASCOT") !== 0) out.push(L); } catch (e) {}
        }
        return out;
    }
    function tc(t) {                      // seconds -> mm:ss.cc
        if (t < 0) t = 0;
        var m = Math.floor(t / 60), s = t - m * 60, c = Math.floor(s * 100 + 0.0001) / 100;
        var ss = c.toFixed(2); if (c < 10) ss = "0" + ss;
        return (m < 10 ? "0" : "") + m + ":" + ss;
    }
    function bold(st, size) { try { st.graphics.font = ScriptUI.newFont("dialog", "BOLD", size || 12); } catch (e) {} return st; }
    function now() { return new Date().getTime(); }

    // what each keyframed control is, for the timeline strip and the key lists
    var KCAT = { pose: "hand", handL: "hand", handR: "hand", gloveL: "hand", gloveR: "hand", face: "face", eyes: "face",
                 mset: "mouth", mouth: "mouth", rigL: "rig", rigR: "rig", elbowL: "rig", wristL: "rig", elbowR: "rig", wristR: "rig",
                 str: "face", look: "face", trans: "face", emph: "mouth" };
    var NICE = { pose: "Pose", handL: "Left hand", handR: "Right hand", gloveL: "Left glove", gloveR: "Right glove", face: "Face",
                 eyes: "Eyes", mset: "Mouth set", mouth: "Mouth", rigL: "Rig left", rigR: "Rig right", elbowL: "Left elbow",
                 wristL: "Left wrist", elbowR: "Right elbow", wristR: "Right wrist", str: "Strength", look: "Look", trans: "Change speed",
                 emph: "Stretch" };
    var ITEMS = { pose: HANDS, handL: HANDS, handR: HANDS, gloveL: GLOVES, gloveR: GLOVES, face: FACES, eyes: EYELOCK,
                  mset: MSETS, mouth: MHOLD, emph: EMPH };
    // ready-made moods: one click = face + whole pose + mouth set ("auto" = leave automatic)
    var MOODS = [
        ["Happy explaining", "excited", "explain", "happy"], ["Friendly hello", "kawaii", "wave", "happy"],
        ["Look at this!", "excited", "point_side", "happy"], ["You! (to camera)", "smug", "point_cam", "happy"],
        ["Thinking...", "thinking", "chin", "neutral"], ["Proud / smug", "smug", "crossed", "happy"],
        ["Shocked", "shocked", "both_up", "auto"], ["Scared", "scared", "both_up", "upset"],
        ["Angry", "angry", "point_cam", "upset"], ["Sad / crying", "crying", "relaxed", "upset"],
        ["Facepalm", "disappointed", "facepalm", "upset"], ["Awkward", "awkward", "head_scratch", "neutral"],
        ["No idea", "awkward_stare", "shrug", "neutral"], ["Thumbs up", "flattered", "thumbs_up", "happy"],
        ["Proud of a wrong fact", "proud", "point_self", "happy"], ["Adores the narrator", "adoring", "relaxed", "happy"],
        ["Insult = compliment!", "beaming", "thumbs_up", "happy"], ["Curious peek", "curious", "relaxed", "neutral"],
        ["Caught sneaking in", "caught", "head_scratch", "upset"], ["Little plan", "scheming", "relaxed", "happy"],
        ["Ecstatic", "ecstatic", "both_up", "happy"], ["Took it literally", "confused", "head_scratch", "neutral"],
        ["Scared of the topic", "nervous", "relaxed", "upset"], ["Cozy at home", "cozy", "relaxed", "neutral"],
        ["Sleepy", "sleepy", "relaxed", "neutral"], ["Gigachad", "gigachad", "crossed", "auto"],
        ["Back to automatic", "auto", "auto", "auto"]];
    var SPEEDS = [["Change speed: normal", 0], ["instant (snap)", 0.01], ["fast (0.12 s)", 0.12], ["slow (0.5 s)", 0.5], ["very slow (0.9 s)", 0.9]];
    var KCOL = { hand: [0.35, 0.75, 1, 1], face: [1, 0.45, 0.75, 1], mouth: [0.45, 0.9, 0.45, 1], rig: [1, 0.6, 0.15, 1] };
    var TABKEYS = { pose: ["pose"], handL: ["handL", "gloveL", "rigL", "elbowL", "wristL"], handR: ["handR", "gloveR", "rigR", "elbowR", "wristR"],
                    face: ["face", "str", "trans"], eyes: ["eyes", "look"], mouth: ["mset", "mouth", "emph"],
                    moods: ["pose", "handL", "handR", "gloveL", "gloveR", "face", "eyes", "mset", "mouth", "str", "look"] };
    function lookText(v) {
        var h = v[0] > 15 ? "right" : (v[0] < -15 ? "left" : ""), u = v[1] > 15 ? "down" : (v[1] < -15 ? "up" : "");
        return (u + (u && h ? "-" : "") + h) || "centre";
    }
    function keyText(n, v) {
        if (ITEMS[n]) { var i = Math.round(v); return i <= 1 ? "auto" : (ITEMS[n][i - 2] || "?"); }
        if (n === "rigL" || n === "rigR") return v > 0.5 ? "on" : "off";
        if (n === "emph") { var ie = Math.round(v); return ie <= 1 ? "none" : (EMPH[ie - 2] || "?"); }
        if (n === "str") return Math.round(v) + "%";
        if (n === "trans") return v > 0.001 ? (Math.round(v * 100) / 100) + " s" : "normal";
        if (n === "look") return Math.abs(v[0]) + Math.abs(v[1]) < 1 ? "centre" : lookText(v);
        return "moved";
    }

    // live sliders: [effect, label, min, max, tip]
    var LIGHT_MAIN = [
        ["Relight Amount %", "Relight amount", 0, 100, "How much the scene light changes the character. 0 = the original drawing."],
        ["Light Intensity %", "Light strength", 0, 300, "0 = only soft ambient light, 100 = normal, 300 = very strong."],
        ["Skin Shine %", "Skin shine", 0, 200, "Size / strength of the shiny highlights on the shell."],
        ["Roughness %", "Roughness", 0, 100, "Low = glossy small highlights, high = matte wide highlights."],
        ["Wet Gloss %", "Wet gloss", 0, 200, "A broad wet shine on the shell that follows the light (Photo look: 80, Classic: 0)."],
        ["Rim Light %", "Rim light", 0, 200, "The thin coloured edge light from behind."],
        ["Shadow Depth %", "Shadow depth", 0, 200, "How dark the cel-shaded shadow side gets."],
        ["Light Color Strength %", "Light colour", 0, 100, "How much the colour of the video tints the light."],
        ["Light Height %", "Light height", 0, 100, "Low = light from the side, high = light from above."],
        ["Light Smoothing (frames)", "Smoothing", 0, 12, "Calms a flickering light from busy footage (frames). Never smooths across a scene cut."],
        ["Scene Match %", "Scene match", 0, 200, "How strongly brightness and colour follow the video. 100 = like the scene, 0 = the old even look, 200 = extra strong."]];
    var LIGHT_MAN = [
        ["Manual Intensity %", "Manual strength", 0, 300, "Strength of your own light (Manual mode)."],
        ["Auto <-> Manual %", "Blend in my light", 0, 100, "Automatic mode: 0 = only the light from the video, 50 = half and half, 100 = only your own light. (In Manual mode your own light is always used fully.)"]];
    var LIGHT_ADV = [
        ["ADV Cel Threshold %", "Cel threshold", 0, 60], ["ADV Cel Softness %", "Cel softness", 0, 20],
        ["ADV AO Strength %", "Contact shadow", 0, 200], ["ADV Highlight Size Min %", "Highlight min", 0, 5],
        ["ADV Highlight Size Max %", "Highlight max", 0, 10], ["ADV Highlight Softness %", "Highlight soft", 0, 3],
        ["ADV Highlight White %", "Highlight white", 0, 100], ["ADV Shadow Tint %", "Shadow tint", 0, 100],
        ["ADV Shadow Floor %", "Shadow floor", 0, 100], ["ADV Rim Width %", "Rim width", 0, 60]];
    var CHAR_SL = [
        ["Breathing %", "Breathing", 0, 300, "Soft up/down breathing of the body."],
        ["Head Tilt", "Head tilt", -30, 30, "Tilts the whole character (degrees)."],
        ["Tremble", "Tremble", 0, 10, "Nervous shaking (scared / angry moments). Keyframe it with 'Keyframe' on."],
        ["Photo Grain %", "Photo grain", 0, 100, "1.10: film grain / noise like the picture behind (Studio app, tab Scene: measured for you)."],
        ["Depth Blur", "Depth blur", 0, 20, "1.10: soft focus in pixels of the comp - when Lumo stands in a blurred part of the picture."]];
    var LIGHT_DEF = { "Relight Amount %": 100, "Light Intensity %": 100, "Skin Shine %": 100, "Roughness %": 35, "Rim Light %": 100,
                      "Shadow Depth %": 100, "Light Color Strength %": 50, "Light Height %": 55, "Light Smoothing (frames)": 3, "Scene Match %": 100,
                      "Wet Gloss %": 0 };
    // 1.5.1: presets / Reset follow the Look of the MASCOT (Photo = glossy: low roughness + wet gloss)
    var STYLE_REL = { "Skin Shine %": 1, "Roughness %": 1, "Rim Light %": 1, "Wet Gloss %": 0 };
    var PRESETS = [
        ["Natural", {}],
        ["Dramatic", { "Light Intensity %": 160, "Shadow Depth %": 150, "Rim Light %": 150, "Skin Shine %": 130, "Light Color Strength %": 70, "Light Height %": 40 }],
        ["Soft", { "Light Intensity %": 80, "Shadow Depth %": 60, "Rim Light %": 70, "Skin Shine %": 70, "Roughness %": 60 }],
        ["Flat", { "Relight Amount %": 0 }]];
    // body of the drawing in the 1024 canvas (anchor of the MASCOT layer = feet at 512, 950)
    var BODY = { x0: 184, x1: 830, y0: 116, y1: 921, ax: 512, ay: 950 };

    // ------------------------------------------------------------------ the panel
    function buildUI(thisObj) {
        var w = (thisObj instanceof Panel) ? thisObj : new Window("palette", "Trilomo Lumo " + VERSION, undefined, { resizeable: true });
        w.orientation = "column"; w.alignChildren = ["fill", "top"]; w.spacing = 4; w.margins = 6;

        var V = { comp: null, L: null, voice: null, data: "", map: null, ui: null, stamp: -1, img: null, imgIdx: -2,
                  lastT: -999, ptime: 0, dur: 10, pending: 0, drag: null, geo: null, tick: 0, keys: [], keySig: "",
                  scrub: false, range: null, sliding: false, lastSet: 0, atab: "pose", padDrag: false, voiceSel: null,
                  lbSig: "", tabName: "", kdrag: null, hoverX: null, lkeys: [], hover: null };
        function curStyle() {            // look of the MASCOT in this comp (its map knows it), else the default
            if (V.L && V.map && V.map.style) return V.map.style === "photo" ? "photo" : "classic";
            try { if (V.voice && V.voice.source) { var lk = String(getS("look_" + V.voice.source.id, "")).split("|")[0]; if (lk === "photo" || lk === "classic") return lk; } } catch (e) {}
            return DEF_STYLE;
        }
        function lightDef(n) {
            var lk = STYLE_LOOK[curStyle()] || STYLE_LOOK.classic;
            for (var i = 0; i < lk.length; i++) if (lk[i][0] === n) return lk[i][1];
            return LIGHT_DEF[n];
        }

        // tool folder: settings, else the file INSTALL_AE_PANEL.bat writes next to this panel
        // 1.6.3: a NEW install (INSTALL_AE_PANEL.bat wrote another folder) wins over the remembered folder
        if (LTOOL && new File(LTOOL + "\\lumo_app.py").exists) { setS("tool", LTOOL); setS("toolFromTxt", LTOOL); }   // 1.10.3: the loader knows it
        else try {
            var pf = readFile(new File($.fileName).parent.fsName + "\\TrilomoLumo_path.txt");
            if (pf) {
                pf = pf.replace(/^\uFEFF/, "").replace(/[\r\n]+/g, "").replace(/\s+$/, "").replace(/\\$/, "");
                var curT = getS("tool", ""), curOk = curT && new File(curT + "\\lumo_app.py").exists;
                if (pf && new File(pf + "\\lumo_app.py").exists && (!curOk || getS("toolFromTxt", "") !== pf)) setS("tool", pf);
                setS("toolFromTxt", pf);
            }
        } catch (eP) {}
        function toolDir() { return getS("tool", ""); }
        function uiDir() { return resDir(toolDir()) + "\\ui"; }
        function img(name) { var f = new File(uiDir() + "\\" + name); return f.exists ? f : null; }
        function avatarImg() { return (curStyle() === "photo" ? img("avatar_photo.png") : null) || img("avatar.png"); }
        // 1.6.3: repaint ONE drawn control. (The old hide/show trick made After Effects re-layout the whole panel,
        // which fired onResize -> redraw -> layout ... in new After Effects versions = frozen panel.)
        function redrawEl(el, now0) {
            try {                                            // 1.10.1: a closed panel = dead controls ("Object is invalid") -> just skip
                if (!el || el.__rd) return;
                var tn = now();                              // mouse moves: at most ~40 repaints per second
                if (!now0 && tn - (el.__rdAt || 0) < 25) { if (!el.__rdQ) { el.__rdQ = true; later(function () { try { el.__rdQ = false; } catch (eq) { return; } redrawEl(el, true); }); } return; }
                el.__rdAt = tn;
                el.__rd = true;
            } catch (eDead) { return; }
            try { el.notify("onDraw"); } catch (e) {}
            try { var s0 = el.size; if (s0 && s0[0] > 2 && s0[1] > 2) { var a0 = s0[0], b0 = s0[1]; el.size = [a0, b0 + 1]; el.size = [a0, b0]; } } catch (e2) {}
            try { el.__rd = false; } catch (e3) {}
        }
        function setT(el, t) { try { if (el.text !== t) el.text = t; } catch (e) {} }            // no repaint when nothing changed
        function setVis(el, v) { try { if (el.visible !== v) el.visible = v; } catch (e) {} }
        var T = { busy: 0, inTick: false, skip: 0, inRz: false, rzKey: "", rzT: 0, rzN: 0, rzLater: false, laterTask: 0, errAt: 0, errN: 0 };
        var LATER = [];
        function later(fn) {               // run fn a moment later, outside the current ScriptUI event
            LATER.push(fn);
            if (!T.laterTask) { try { T.laterTask = app.scheduleTask("try{$.global.__MS_later();}catch(e){}", 60, false) || 1; } catch (e) { T.laterTask = 0; } }
        }
        function flushLater() {
            T.laterTask = 0; if (!LATER.length) return;
            var q0 = LATER; LATER = [];
            for (var i = 0; i < q0.length; i++) { try { q0[i](); } catch (e) { logMsg("later: " + e); } }
        }
        function logMsg(m) { msLog(m); }
        var ERRSEEN = {};
        // 1.6.4: every error is shown (top line of the panel + one message box) and written to the log + Desktop
        function reportErr(where, e) {
            var t = where + ": " + errText(e);
            logMsg("ERROR " + t);
            try { setT(hdr, HDRV + "   ERROR - " + t.slice(0, 120)); } catch (eh) {}
            if (ERRSEEN[t]) return;
            ERRSEEN[t] = true;
            msDesk(t);
            try { alert("Trilomo Lumo " + VERSION + " - error\n\n" + t + "\n\nPlease send a screenshot of this message (it is also in TrilomoLumo_ERROR.txt on your Desktop)."); } catch (ea) {}
        }

        // 1.6.4: version + status line (shows errors / timer state)
        var hdr = w.add("statictext", undefined, HDRV + "   starting...");
        hdr.alignment = ["fill", "top"]; hdr.preferredSize.height = 16;
        hdr.helpTip = "Version of the panel. If something goes wrong, the error is shown here.";
        logMsg("panel opens: After Effects " + app.version + ", engine '" + $.engineName + "', docked=" + (thisObj instanceof Panel) + ", tool=" + getS("tool", "") + ", file=" + $.fileName);
        var WR = writeAllowed();
        logMsg("write files allowed: " + WR.ok + "  (" + WR.pref + ")");
        if (!WR.ok) {
            setT(hdr, HDRV + "   x  Edit > Preferences > Scripting & Expressions > tick 'Allow Scripts to Write Files...'");
            if (!$.global.__MS_wrWarned) {
                $.global.__MS_wrWarned = true;
                var goP = false;
                try { goP = confirm("Trilomo Lumo " + VERSION + "\n\n" + NOWRITE + "\n\nWithout it the panel cannot start Python, load the mascot or read the audio.\n\nOpen that Preferences page now?"); } catch (eC) {}
                if (goP) { try { var cid = app.findMenuCommandId("Scripting & Expressions..."); if (cid) app.executeCommand(cid); } catch (eP) {} }
            }
        }
        // 1.6.4: the panel inside After Effects is older/newer than the one in the tool folder = INSTALL_AE_PANEL.bat was not run
        try {
            var tdv = getS("tool", ""), tj = tdv ? new File(tdv + "\\AE\\TrilomoLumo.jsx") : null;
            if (tj && tj.exists && tj.open("r")) {
                var head0 = tj.read(4000); tj.close();
                var mv = /var VERSION = "([0-9.]+)"/.exec(head0);
                if (mv && mv[1] !== VERSION) {
                    logMsg("tool folder has panel " + mv[1] + ", After Effects runs " + VERSION);
                    T.verMis = true; if (WR.ok) setT(hdr, HDRV + "   x  the tool folder has panel " + mv[1] + (LOADED ? ": restart After Effects" : ": run INSTALL_AE_PANEL.bat, then restart After Effects"));
                }
            }
        } catch (eV) {}
        // ============================================================ header: timeline strip + transport
        var strip = w.add("group"); strip.alignment = ["fill", "top"]; strip.preferredSize = [420, 84];
        strip.helpTip = "Your voice-over. Click / drag = move in time.  Top marks = your picks (blue hands, orange arm rig, pink face, green mouth, yellow light): drag a mark to move that pick.  Coloured bar = the face on screen.";
        var trn = w.add("group"); trn.alignment = ["fill", "top"]; trn.spacing = 3; trn.alignChildren = ["left", "center"];
        var trL = trn.add("group"); trL.spacing = 3; trL.alignChildren = ["left", "center"];
        function tbtn(t, tip, wd) { var b = trL.add("button", undefined, t); b.preferredSize = [wd || 30, 24]; b.helpTip = tip; return b; }
        var bHome = tbtn("|<", "Start of the voice-over");
        var bPk = tbtn("<<", "Previous pick (keyframe)");
        var bPf = tbtn("<", "One frame back");
        var tLab = trL.add("edittext", undefined, "00:00.00"); tLab.preferredSize = [70, 24]; bold(tLab, 12);
        tLab.helpTip = "Current time of the voice-over (1/100 s). Type a time (12.35  or  0:12.35) and press Enter to jump there.";
        var bNf = tbtn(">", "One frame forward");
        var bNk = tbtn(">>", "Next pick (keyframe)");
        var bUndo = tbtn("Undo", "Undo the last change (same as Edit > Undo)", 46);
        var bWA = tbtn("Play 6 s here", "Smooth preview with correct audio: the Work Area becomes 6 s around the time cursor.\nThen press Space - After Effects prepares these seconds first, then plays them in real time. Click again for the whole comp.", 92);
        var zoomDD = trL.add("dropdownlist", undefined, ["Zoom: all", "Zoom: 30 s", "Zoom: 10 s", "Zoom: 4 s"]);
        zoomDD.selection = parseInt(getS("zoom", "0"), 10) || 0; zoomDD.preferredSize = [92, 24];
        zoomDD.helpTip = "How much of the voice-over the strip shows (it follows the time cursor).";
        var trR = trn.add("group"); trR.alignment = ["right", "center"]; trR.spacing = 3;
        var bStudio = trR.add("button", undefined, "Studio app"); bStudio.preferredSize = [84, 24];
        bStudio.helpTip = "1.8: opens Trilomo Lumo as a separate app window (big live preview with your video + sound, timeline, galleries, light, script).\nIt works together with this panel - keep this panel open.";
        var bSmooth = trR.add("button", undefined, "Preview: Full"); bSmooth.preferredSize = [96, 24];
        bSmooth.helpTip = "Smoother playback: lowers the PREVIEW quality (Full > Half > Quarter). The final render is always full quality.\n" +
            "Audio plays slowed down when After Effects cannot preview in real time - lower quality or tick 'Cache Before Playback' in the Preview panel.";
        var bUp = trR.add("button", undefined, "Update"); bUp.preferredSize = [92, 24];
        bUp.helpTip = "Render your new picks (only new drawings are made, usually a few seconds). Runs in the background - After Effects stays free.";
        var cbAuto = trR.add("checkbox", undefined, "Auto"); cbAuto.value = getS("autoUpd", "0") === "1";
        cbAuto.helpTip = "Update automatically after every pick. It runs in the background - you can keep working; the bar at the bottom shows the progress.";
        cbAuto.onClick = function () { setS("autoUpd", cbAuto.value ? "1" : "0"); };

        // ============================================================ tabs
        var tp = w.add("tabbedpanel"); tp.alignChildren = ["fill", "top"]; tp.alignment = ["fill", "fill"];
        // every tab scrolls: After Effects panels never scroll by themselves - content below the panel edge is simply cut off
        var SCR = [], SBW = 16;
        function tab(t) {
            var x = tp.add("tab", undefined, t); x.orientation = "row"; x.alignChildren = ["fill", "fill"]; x.spacing = 2; x.margins = [4, 6, 2, 4];
            var view = x.add("group"); view.orientation = "column"; view.alignment = ["fill", "fill"]; view.alignChildren = ["fill", "top"]; view.margins = 0;
            view.minimumSize = [120, 60];
            var c = view.add("group"); c.orientation = "column"; c.alignChildren = ["fill", "top"]; c.alignment = ["fill", "top"]; c.spacing = 6; c.margins = [4, 2, 4, 6];
            var sb = x.add("scrollbar", undefined, 0, 0, 100); sb.alignment = ["right", "fill"]; sb.preferredSize = [SBW, 60]; sb.stepdelta = 30;
            sb.helpTip = "Scroll this tab (drag, click, or turn the mouse wheel over this bar).";
            sb.onChanging = sb.onChange = function () { scrollTo(c, this.value); };
            c.__view = view; c.__sb = sb; c.__tab = x; SCR.push(c);
            return c;
        }
        function natH(g) {                 // the height the content really needs
            var m = 0;
            for (var i = 0; i < g.children.length; i++) {
                var k = g.children[i]; if (!k.visible || !k.size) continue;
                var b = k.location[1] + k.size[1]; if (b > m) m = b;
            }
            return m + 10;
        }
        function scrollTo(c, v) {
            var mx = c.__max || 0; v = Math.max(0, Math.min(mx, Math.round(v)));
            c.__sb.value = v; c.location = [0, -v];
        }
        function fitScroll() {
            for (var i = 0; i < SCR.length; i++) {
                var c = SCR[i], x = c.__tab, view = c.__view, sb = c.__sb;
                try {
                    if (!x.size || x.size[1] < 20) continue;
                    var vw = Math.max(60, x.size[0] - SBW - 10), vh = Math.max(40, x.size[1] - 12);
                    var need = natH(c), mx = Math.max(0, need - vh);
                    view.size = [vw, vh]; view.location = [4, 6];
                    c.size = [vw, Math.max(need, vh)];
                    sb.size = [SBW, vh]; sb.location = [vw + 6, 6];
                    c.__max = mx; sb.maxvalue = Math.max(1, mx); sb.enabled = mx > 0;
                    sb.jumpdelta = Math.max(40, Math.round(vh * 0.8));
                    scrollTo(c, mx > 0 ? sb.value : 0);
                } catch (e) {}
            }
        }
        function relayout() {
            if (T.inRz) return;
            T.inRz = true;
            try { w.layout.layout(true); w.layout.resize(); fitScroll(); } catch (e) {} finally { T.inRz = false; }
            try { T.rzKey = w.size[0] + "x" + w.size[1]; } catch (e2) {}
        }
        var tStart = tab("Start"), tAnim = tab("Animate"), tLight = tab("Light"), tChar = tab("Character"), tSet = tab("Settings");
        var jobG = w.add("group"); jobG.alignment = ["fill", "bottom"]; jobG.spacing = 6; jobG.alignChildren = ["left", "center"];
        var jobBar = jobG.add("progressbar", undefined, 0, 100); jobBar.preferredSize = [240, 12]; jobBar.alignment = ["fill", "center"];
        var jobLab = jobG.add("statictext", undefined, ""); jobLab.preferredSize.width = 260;
        var bStop = jobG.add("button", undefined, "Stop"); bStop.preferredSize = [60, 22];
        jobBar.helpTip = jobLab.helpTip = "Python works in the background. You can keep using After Effects; the new drawings appear by themselves when it is done.";
        bStop.helpTip = "Stop the running build / update (the drawings finished so far are kept).";
        function jobUI(on) { jobG.visible = on; jobG.maximumSize.height = on ? 40 : 0; }
        jobUI(false);
        var info = w.add("statictext", undefined, "", { multiline: true }); info.alignment = ["fill", "bottom"]; info.preferredSize.height = 34;
        function say(t) { info.text = t; }
        TELL_SAY = say;

        // ============================================================ START tab: step by step
        function step(parent, n, title) {
            var p = parent.add("panel", undefined, ""); p.alignChildren = ["fill", "top"]; p.spacing = 4; p.margins = [8, 6, 8, 6];
            var h = p.add("group"); h.spacing = 6;
            var mark = h.add("statictext", undefined, "  "); mark.preferredSize = [22, 18]; bold(mark, 13);
            bold(h.add("statictext", undefined, n + ".  " + title), 12);
            p.__mark = mark; return p;
        }
        function setMark(p, ok) { setT(p.__mark, ok ? "\u2713" : "\u2022"); }
        var s1 = step(tStart, 1, "Tool installed");
        var s1t = s1.add("statictext", undefined, "", { multiline: true }); s1t.preferredSize.height = 30;
        var s1b = s1.add("button", undefined, "Choose the Trilomo lumo folder..."); s1b.alignment = ["left", "top"];
        var hc = s1.add("statictext", undefined, "", { multiline: true }); hc.preferredSize = [420, 58];
        hc.helpTip = "Everything the tool needs. A line with x tells you how to fix it.";
        var bRecheck = s1.add("button", undefined, "Check again"); bRecheck.alignment = ["left", "top"]; bRecheck.preferredSize = [100, 22];
        bRecheck.onClick = function () { V.hcAt = 0; refresh(true); updateStart(app.project.activeItem instanceof CompItem ? app.project.activeItem : null); };
        var s2 = step(tStart, 2, "Choose the voice-over");
        var s2g = s2.add("group"); s2g.spacing = 4;
        var ddVoice = s2g.add("dropdownlist", undefined, []); ddVoice.preferredSize = [250, 24];
        ddVoice.helpTip = "The audio layer the mascot speaks. Put your voice-over (wav / mp3) into the comp first.";
        var s2t = s2.add("statictext", undefined, "Put the voice-over audio into your comp, then pick it here.", { multiline: true }); s2t.preferredSize.height = 30;
        var s2s = s2.add("group"); s2s.spacing = 4;
        s2s.add("statictext", undefined, "Script (optional):").helpTip = "The text of the voice-over (.txt). Makes the lip-sync more exact.";
        var eScript = s2s.add("edittext", undefined, ""); eScript.preferredSize = [150, 22];
        var bScript = s2s.add("button", undefined, "..."); bScript.preferredSize = [28, 22];
        var bScClr = s2s.add("button", undefined, "x"); bScClr.preferredSize = [24, 22]; bScClr.helpTip = "Remove the script: the lip-sync then listens to the voice itself.";
        var scLab = s2.add("statictext", undefined, ""); scLab.preferredSize = [380, 18];
        scLab.helpTip = "The script must be the exact text of THIS voice-over. A wrong script makes the mouth follow the wrong words.";
        // 1.9: who speaks when + when Lumo is on screen (both remembered per voice)
        var s2v = s2.add("group"); s2v.spacing = 4;
        s2v.add("statictext", undefined, "Voices folder:").helpTip = "Optional. A folder with ONE sub-folder per speaker (lumo, narrator ...) holding the VoxCPM chunk files.\nThe tool finds each chunk in the voice-over: Lumo's mouth moves only on his own lines.";
        var eVoices = s2v.add("edittext", undefined, ""); eVoices.preferredSize = [150, 22];
        var bVoices = s2v.add("button", undefined, "..."); bVoices.preferredSize = [28, 22];
        var bVoClr = s2v.add("button", undefined, "x"); bVoClr.preferredSize = [24, 22]; bVoClr.helpTip = "No voices folder (script labels LUMO: / NARRATOR: are used if the script has them).";
        var s2p = s2.add("group"); s2p.spacing = 4;
        s2p.add("statictext", undefined, "Lumo on screen:").helpTip = "Always = the whole voice-over (as before).\nAuto = he slides in a moment before his own lines and waves goodbye after them.\n'show' markers on the voice layer always win (Studio app: presence lane).";
        var ddPres = s2p.add("dropdownlist", undefined, ["Always", "Auto - only around his lines"]); ddPres.selection = 0; ddPres.preferredSize = [210, 22];

        // ---- 2b (1.4.4): faces & hands from the script, checked here before building
        var s2b = step(tStart, "2b", "Faces & hands from the script (optional)");
        var aTxt = s2b.add("statictext", undefined, "Picks a face and a hand for each sentence from its words. You check them here, then build.", { multiline: true });
        aTxt.preferredSize = [400, 30];
        var aRow = s2b.add("group"); aRow.spacing = 4;
        var bAuto = aRow.add("button", undefined, "Make automatic picks");
        bAuto.helpTip = "Reads the script of this voice (no script? then the words the tool heard in the last Build) and picks a face + hand per sentence.";
        var bAutoCodes = aRow.add("button", undefined, "Show codes in the script");
        bAutoCodes.helpTip = "The script already has codes like [face=excited hand=wave] (written by an AI with MASCOT_SKILL.md, or by you)? Show them here to check.";
        var bSkill = aRow.add("button", undefined, "AI skill file...");
        bSkill.helpTip = "Opens the tool folder. Give MASCOT_SKILL.md + your script (or voice) to ChatGPT / Gemini / Claude: it writes the codes. Save its answer as .txt and choose it as the script in step 2.";
        var lbA = s2b.add("listbox", undefined, [], { numberOfColumns: 3, showHeaders: true, columnTitles: ["Sentence", "Face", "Hand"], columnWidths: [230, 85, 85] });
        lbA.preferredSize = [410, 150];
        lbA.helpTip = "One line per sentence. Empty Face / Hand = keeps the one before. Click a line to change it below.";
        var aEd = s2b.add("group"); aEd.spacing = 4;
        aEd.add("statictext", undefined, "Face:");
        var ddAF = aEd.add("dropdownlist", undefined, ["(no change)"].concat(FACES)); ddAF.preferredSize = [125, 22];
        aEd.add("statictext", undefined, "Hand:");
        var ddAH = aEd.add("dropdownlist", undefined, ["(no change)"].concat(HANDS)); ddAH.preferredSize = [125, 22];
        var aGo = s2b.add("group"); aGo.spacing = 4;
        var bAUse = aGo.add("button", undefined, "Use these picks + Build"); bAUse.preferredSize = [200, 30];
        bAUse.helpTip = "Saves the script with the codes (a new file '..._auto.txt', your script stays as it is), makes it the script of this voice and builds the mascot.";
        var bAOpen = aGo.add("button", undefined, "Edit as text...");
        bAOpen.helpTip = "Saves the coded script and opens it in Notepad. Change it, save, then press 'Show codes in the script'.";
        var AR = { rows: [], out: "", mute: false };
        function arLabel(r) { var t = String(r.text).replace(/\s+/g, " ").replace(/^ | $/g, ""); return t.length > 70 ? t.slice(0, 68) + ".." : t; }
        function arIdx(list, v) { for (var i = 0; i < list.length; i++) if (list[i] === v) return i + 1; return 0; }
        function arItem(i) {
            var r = AR.rows[i], it = lbA.items[i]; if (!it) return;
            it.subItems[0].text = r.tag.face || ""; it.subItems[1].text = (r.tag.hand || "") + (r.tag.extra ? "  +" : "");
        }
        function arFill(keep) {
            lbA.removeAll();
            for (var i = 0; i < AR.rows.length; i++) { lbA.add("item", arLabel(AR.rows[i])); arItem(i); }
            var has = AR.rows.length > 0;
            lbA.enabled = ddAF.enabled = ddAH.enabled = bAUse.enabled = bAOpen.enabled = has;
            if (has) { lbA.selection = (keep >= 0 && keep < AR.rows.length) ? keep : 0; lbA.onChange(); }
            try { redrawEl(lbA, true); } catch (eR) {}
        }
        function arVoice() { var c = app.project.activeItem; return c instanceof CompItem ? chosenVoice(c) : null; }
        function arSource() {
            var v = arVoice();
            if (!v) { tell("Choose the voice-over first (step 2)."); return null; }
            var sc = vRead("script", v);
            if (!sc || !new File(sc).exists) { var et = String(eScript.text || ""); if (et && new File(et).exists) { sc = et; vWrite("script", v, et); } }
            logMsg("automatic picks: voice '" + v.name + "', script '" + sc + "'" + (sc ? (new File(sc).exists ? "" : " (missing)") : ""));
            if (sc && new File(sc).exists) {
                var tx = readFile(sc) || "";
                if (tx.indexOf("\u0000") >= 0) { tell("The script file is saved as 'Unicode' (UTF-16).\nOpen it in Notepad > Save As > Encoding: UTF-8, then try again.\n\n" + sc); return null; }
                return { path: sc, text: tx, heard: false };
            }
            var hl = heardFiles(v, toolDir()); if (V.data && V.voice === v) hl.unshift(V.data + "\\heard.txt");
            for (var hi = 0; hi < hl.length; hi++) if (new File(hl[hi]).exists) return { path: hl[hi], text: readFile(hl[hi]) || "", heard: true };
            tell("This voice has no script yet.\n\nChoose the script .txt in step 2 - or press 'Build mascot' once: then the tool uses the words it heard in the voice.");
            return null;
        }
        function arLoad(auto) {
            var s = arSource(); if (!s) return;
            var rows = ST_parse(s.text);
            logMsg("automatic picks: " + String(s.text).length + " characters, " + rows.length + " sentences from " + s.path);
            if (!rows.length || !ST_words(s.text)) { tell("The script is empty (no English words found):\n" + s.path); return; }
            var codes = ST_hasCodes(rows);
            if (auto) {
                if (codes && !confirm("This script already has codes [face=... hand=...].\n\nReplace them with automatic picks?")) auto = false;
                else ST_auto(rows);
            } else if (!codes) {
                say("No codes in this script yet. Press 'Make automatic picks' - or give it to an AI with MASCOT_SKILL.md.");
            }
            AR.rows = rows;
            AR.out = s.heard ? s.path.replace(/heard\.txt$/i, "script_auto.txt") : (/_auto\.txt$/i.test(s.path) ? s.path : s.path.replace(/\.txt$/i, "") + "_auto.txt");
            arFill(0);
            aTxt.text = rows.length + " sentences from " + shortName(s.path) + (s.heard ? " (the words the tool heard)" : "") +
                (auto ? " - automatic picks." : " - codes as written.") + " Click a line to change it.";
            relayout();
        }
        function arSave() {
            var v = arVoice(); if (!v || !AR.rows.length) return false;
            writeFile(AR.out, ST_compose(AR.rows));
            vWrite("script", v, AR.out); syncPaths();
            return true;
        }
        bAuto.onClick = function () { arLoad(true); };
        bAutoCodes.onClick = function () { arLoad(false); };
        bSkill.onClick = function () { var td = toolDir(); if (td && new Folder(td).exists) new Folder(td).execute(); else tell("Choose the Trilomo lumo folder first (step 1)."); };
        lbA.onChange = function () {
            if (!lbA.selection) return;
            var r = AR.rows[lbA.selection.index]; if (!r) return;
            AR.mute = true; ddAF.selection = arIdx(FACES, r.tag.face); ddAH.selection = arIdx(HANDS, r.tag.hand); AR.mute = false;
        };
        ddAF.onChange = ddAH.onChange = function () {
            if (AR.mute || !lbA.selection || !this.selection) return;
            var i = lbA.selection.index, r = AR.rows[i]; if (!r) return;
            var v = this.selection.index === 0 ? "" : this.selection.text;
            if (this === ddAF) r.tag.face = v; else r.tag.hand = v;
            arItem(i);
        };
        bAUse.onClick = function () {
            if (!arSave()) return;
            runBuild(false, function () { tp.selection = tAnim.__tab; refresh(true); });
        };
        bAOpen.onClick = function () {
            if (!arSave()) return;
            new File(AR.out).execute();
            say("Opened " + shortName(AR.out) + ". Change it, save it, then press 'Show codes in the script'.");
        };
        lbA.enabled = ddAF.enabled = ddAH.enabled = bAUse.enabled = bAOpen.enabled = false;
        var s3 = step(tStart, 3, "Build the mascot");
        var s3s = s3.add("group"); s3s.spacing = 4;
        s3s.add("statictext", undefined, "Look:").helpTip = "The art style of the mascot. Same character, same faces / hands / lip-sync.";
        var ddStyle = s3s.add("dropdownlist", undefined, ["Classic (cartoon)", "Photo (real textures)"]); ddStyle.preferredSize = [170, 24]; ddStyle.selection = DEF_STYLE === "photo" ? 1 : 0;
        ddStyle.helpTip = "Classic = the cartoon drawing. Photo = real shell / fabric / brass textures, lines only on eyes, brows, mouth and gloves.\nChanging it on a built mascot re-makes its drawings (the first time ~1-2 min, after that switching back is quick).";
        var bBuild = s3.add("button", undefined, "Build mascot"); bBuild.preferredSize = [200, 34]; bBuild.alignment = ["left", "top"];
        var s3t = s3.add("statictext", undefined, "First time: about 1-2 minutes per 20 s of voice. A console window shows the progress.", { multiline: true }); s3t.preferredSize.height = 30;
        var s4 = step(tStart, 4, "Animate: click the character");
        var bGo = s4.add("button", undefined, "Open Animate  >"); bGo.preferredSize = [200, 30]; bGo.alignment = ["left", "top"];
        var tips = tStart.add("panel", undefined, "Tips"); tips.alignChildren = ["fill", "top"]; tips.margins = [8, 12, 8, 6];
        tips.add("statictext", undefined,
            "\u2022 Dock this panel: drag its name tab (top) next to Project / Effect Controls, then Window > Workspace > Save as New Workspace.\n" +
            "\u2022 Slow audio while previewing = After Effects is not real-time: press 'Preview: Half' above, or tick 'Cache Before Playback' in the Preview panel.\n" +
            "\u2022 Fastest start: Animate > Moods (one click = face + hands + mouth).  Drag the coloured marks on the strip above to re-time a pick.\n" +
            "\u2022 Every pick can be undone (Undo button / Ctrl+Z). Nothing is lost: picks are keyframes on the MASCOT layer.", { multiline: true }).preferredSize.height = 112;

        // ============================================================ ANIMATE tab
        var aTop = tAnim.add("group"); aTop.orientation = "row"; aTop.alignChildren = ["left", "top"]; aTop.spacing = 8;
        var colA = aTop.add("group"); colA.orientation = "column"; colA.alignChildren = ["fill", "top"]; colA.spacing = 4;
        var av = colA.add("group"); av.preferredSize = [AVS, AVS];
        av.helpTip = "Click a hand, the eyes or the mouth to open its catalogue. With 'Rig' on, drag the orange dots.";
        var stat = colA.add("statictext", undefined, "", { multiline: true }); stat.preferredSize = [AVS, 64];
        var colB = aTop.add("group"); colB.orientation = "column"; colB.alignChildren = ["fill", "top"]; colB.spacing = 4;
        var tabsG = colB.add("group"); tabsG.spacing = 2;
        var ATABS = [["moods", "Moods"], ["pose", "Pose"], ["handL", "Left hand"], ["handR", "Right hand"], ["face", "Face"], ["eyes", "Eyes"], ["mouth", "Mouth"]];
        var ATK = []; for (var ai = 0; ai < ATABS.length; ai++) ATK.push(ATABS[ai][0]);
        var tabBtn = {};
        for (var i = 0; i < ATABS.length; i++) {
            var tb = tabsG.add("button", undefined, ATABS[i][1]); tb.preferredSize = [i === 2 || i === 3 ? 72 : (i === 0 ? 58 : 50), 24];
            tb.__k = ATABS[i][0]; tb.onClick = function () { show(this.__k); };
            tabBtn[ATABS[i][0]] = tb;
        }
        var nowLab = colB.add("statictext", undefined, ""); nowLab.preferredSize = [330, 18]; bold(nowLab, 11);
        var stack = colB.add("group"); stack.orientation = "stack"; stack.alignChildren = ["left", "top"];
        var pages = {};
        function header(g, t) { return g.add("statictext", undefined, t); }
        function grid(parent, items, fileOf, autoFile, onPick, cols, tip) {
            var g = parent.add("group"); g.orientation = "column"; g.alignChildren = ["left", "top"]; g.spacing = 2;
            var all = ["auto"].concat(items), row = null;
            for (var i = 0; i < all.length; i++) {
                if (i % cols === 0) { row = g.add("group"); row.spacing = 2; row.alignChildren = ["left", "top"]; }
                var f = i === 0 ? img(autoFile) : img(fileOf(all[i])), b;
                if (f) b = row.add("iconbutton", undefined, ScriptUI.newImage(f), { style: "toolbutton" });
                else { b = row.add("button", undefined, all[i]); b.preferredSize = [64, 24]; }
                b.helpTip = i === 0 ? "auto = back to automatic from here" : (tip ? tip(all[i]) : all[i].replace(/_/g, " "));
                b.__v = all[i];
                b.onClick = function () { pick(this.__v); };
            }
            return g;
        }
        function page(k) { var g = stack.add("group"); g.orientation = "column"; g.alignChildren = ["left", "top"]; g.spacing = 3; pages[k] = g; return g; }
        // ---- Moods: ready-made combinations + copy / paste + your own
        var pmo = page("moods");
        header(pmo, "One click = face + both hands + mouth mood from here:");
        var moG = pmo.add("group"); moG.orientation = "column"; moG.alignChildren = ["left", "top"]; moG.spacing = 2;
        var moRow = null;
        for (i = 0; i < MOODS.length; i++) {
            if (i % 3 === 0) { moRow = moG.add("group"); moRow.spacing = 2; }
            var mb = moRow.add("button", undefined, MOODS[i][0]); mb.preferredSize = [112, 24]; mb.__m = MOODS[i];
            mb.helpTip = MOODS[i][3] === "auto" && MOODS[i][1] === "auto" ? "Everything back to automatic from here." :
                "face: " + MOODS[i][1].replace(/_/g, " ") + "   hands: " + MOODS[i][2].replace(/_/g, " ") + "   mouth: " + MOODS[i][3];
            mb.onClick = function () { applyLook({ face: this.__m[1], pose: this.__m[2], mset: this.__m[3] }, this.__m[0]); };
        }
        var cpG = pmo.add("group"); cpG.spacing = 4;
        var bCopy = cpG.add("button", undefined, "Copy the look here"); bCopy.preferredSize = [130, 24];
        var bPaste = cpG.add("button", undefined, "Paste the look here"); bPaste.preferredSize = [130, 24];
        bCopy.helpTip = "Remembers face, eyes, hands, gloves, mouth, strength and gaze at the time cursor.";
        bPaste.helpTip = "Puts the copied look at the time cursor (as picks).";
        var myG = pmo.add("group"); myG.spacing = 4;
        var ddMy = myG.add("dropdownlist", undefined, []); ddMy.preferredSize = [150, 24]; ddMy.helpTip = "Your own saved moods.";
        var bMyApply = myG.add("button", undefined, "Use"); bMyApply.preferredSize = [44, 24];
        var bMySave = myG.add("button", undefined, "Save look as mood..."); bMySave.preferredSize = [130, 24];
        var bMyDel = myG.add("button", undefined, "x"); bMyDel.preferredSize = [24, 24]; bMyDel.helpTip = "Delete this saved mood.";
        var pg = page("pose");
        header(pg, "Whole pose (both hands) from here:");
        grid(pg, HANDS, function (v) { return "pose_" + v + ".png"; }, "auto.png", null, 5);
        header(pg, "Tip: a whole pose clears the single-hand picks, gloves and rig.");
        function handPage(s) {
            var g = page("hand" + s);
            header(g, s === "L" ? "LEFT hand on screen - its pose:" : "RIGHT hand on screen - its pose:");
            var g1 = grid(g, HANDS, function (v) { return "side" + s + "_" + v + ".png"; }, "auto.png", null, 5);
            header(g, "Glove:");
            var g2 = grid(g, GLOVES, function (v) { return "glove" + s + "_" + v + ".png"; }, "auto_g.png", null, 7);
            var r = g.add("group"); r.spacing = 4;
            var cb = r.add("checkbox", undefined, "Rig: move this arm freely");
            cb.helpTip = "Shows an elbow and a wrist dot on the avatar. Move the time, drag the dots: every drag is a keyframe.\nThe arm keeps its real length: the hand follows the wrist dot, the elbow dot only says which way the elbow bends.";
            cb.onClick = function () { rigToggle(s, cb.value); };
            var rs = r.add("button", undefined, "Reset to pose"); rs.preferredSize = [100, 22];
            rs.helpTip = "Put the elbow / wrist dots back where the pose has them (keyframe here).";
            rs.onClick = function () { rigReset(s); };
            g.__rig = cb; g.__grids = [[g1, "hand" + s], [g2, "glove" + s]];
            return g;
        }
        handPage("L"); handPage("R");
        var pf2 = page("face");
        header(pf2, "Face from here (lip-sync keeps going):");
        grid(pf2, FACES, function (v) { return "face_" + v + ".png"; }, "auto.png", null, 5);
        var fxG = pf2.add("group"); fxG.spacing = 4; fxG.alignChildren = ["left", "center"];
        fxG.add("statictext", undefined, "Strength").helpTip = "How strong the colours of this expression are from here (blush, red cheeks, tint). 100 = as drawn, 60 = softest. Lines, eyes and mouth always stay the drawing.";
        var sStr = fxG.add("slider", undefined, 100, 60, 100); sStr.preferredSize.width = 110;
        var eStr = fxG.add("edittext", undefined, "100"); eStr.preferredSize.width = 36;
        sStr.helpTip = eStr.helpTip = "Expression colour strength from the time cursor on (needs Update). 100 = as drawn, 60 = softest.";
        var ddSpd = fxG.add("dropdownlist", undefined, []); ddSpd.preferredSize = [150, 22];
        for (i = 0; i < SPEEDS.length; i++) ddSpd.add("item", SPEEDS[i][0]);
        ddSpd.selection = 0;
        ddSpd.helpTip = "How fast the face changes INTO the face picked at the time cursor. Pick the face first, then the speed.";
        var vwG = pf2.add("group"); vwG.spacing = 4; vwG.alignChildren = ["left", "center"];
        var ddView = vwG.add("dropdownlist", undefined, VIEW_NICE); ddView.preferredSize = [200, 22]; ddView.selection = 0;
        ddView.helpTip = "Turn the mascot from the time cursor on: 3/4 (normal), the other side (a true mirror view, the pocket watch stays on its own side), front (to the camera: 6 faces, 5 hands, lip-sync) or back (no face / hands). The turn is drawn: about 4-5 drawings per quarter turn (~0.4 s). Needs Update.";
        vwG.add("statictext", undefined, "(turns around in 0.35 s)");
        var pe = page("eyes");
        bold(header(pe, "Where the eyes look (from the time cursor on):"), 11);
        var lkG = pe.add("group"); lkG.spacing = 8; lkG.alignChildren = ["left", "center"];
        var lkDir = lkG.add("group"); lkDir.orientation = "column"; lkDir.spacing = 1;
        var DIRS = [[["\u2196", -70, -60], ["\u2191", 0, -85], ["\u2197", 70, -60]],
                    [["\u2190", -90, 0], ["\u2022", 0, 0], ["\u2192", 90, 0]],
                    [["\u2199", -70, 60], ["\u2193", 0, 85], ["\u2198", 70, 60]]];
        for (var dr = 0; dr < 3; dr++) {
            var dRow = lkDir.add("group"); dRow.spacing = 1;
            for (var dc = 0; dc < 3; dc++) {
                var dB = dRow.add("button", undefined, DIRS[dr][dc][0]); dB.preferredSize = [30, 24];
                dB.__v = [DIRS[dr][dc][1], DIRS[dr][dc][2]];
                dB.helpTip = dr === 1 && dc === 1 ? "Look at the camera (centre)." : "Look this way from the time cursor on (needs Update).";
            }
        }
        var lpad = lkG.add("group"); lpad.preferredSize = [150, 76];
        lpad.helpTip = "Or drag the pupils anywhere - the character looks there from the time cursor on (needs Update).";
        var lkR = lkG.add("group"); lkR.orientation = "column"; lkR.alignChildren = ["left", "top"]; lkR.spacing = 3;
        lkR.add("statictext", undefined, "Click an arrow, or drag the pupils.");
        var lkLab = lkR.add("statictext", undefined, "centre"); lkLab.preferredSize.width = 170;
        var bLkC = lkR.add("button", undefined, "Look at the camera (centre)"); bLkC.preferredSize = [170, 22];
        header(pe, "Eyes only - held while the face keeps changing:");
        var geG = grid(pe, EYELOCK, function (v) { return "eyes_" + v + ".png"; }, "auto_e.png", null, 5,
             function (v) { return v === "off" ? "off = the face's own eyes" : v.replace(/_/g, " "); });
        var pm = page("mouth");
        header(pm, "Mouth set (lip-sync keeps going):");
        var gm1 = grid(pm, MSETS, function (v) { return "mset_" + v + ".png"; }, "auto_m.png", null, 5);
        header(pm, "Hold ONE mouth (lip-sync pauses until 'auto'):");
        var gm2 = grid(pm, MHOLD, function (v) { return "mouth_" + v.replace(":", "_") + ".png"; }, "auto_m.png", null, 5);
        var emG = pm.add("group"); emG.spacing = 3; emG.alignChildren = ["left", "center"];
        emG.add("statictext", undefined, "Stretch the vowel here:").helpTip = "Put the time cursor on a word (see the strip above) and click: that vowel gets a big held mouth.";
        var EMB = [["Big", 2, "The vowel at the cursor gets its own big, held shape."], ["OO", 3, "A long rounded 'oo' (needs an o / u sound near the cursor)."], ["EE", 4, "A long wide 'ee' (needs an e / i sound near the cursor)."]];
        for (i = 0; i < EMB.length; i++) {
            var eb = emG.add("button", undefined, EMB[i][0]); eb.preferredSize = [44, 22]; eb.helpTip = EMB[i][2]; eb.__v = EMB[i][1];
            eb.onClick = function () { stretchHere(this.__v); };
        }
        // which control each catalogue button writes into
        function bindKind(g, kind) {
            for (var r = 0; r < g.children.length; r++) for (var c = 0; c < g.children[r].children.length; c++) {
                var b = g.children[r].children[c]; b.__kind = kind; b.onClick = function () { pick(this.__kind, this.__v); };
            }
        }
        bindKind(pg.children[1], "pose");
        bindKind(pages.handL.__grids[0][0], "handL"); bindKind(pages.handL.__grids[1][0], "gloveL");
        bindKind(pages.handR.__grids[0][0], "handR"); bindKind(pages.handR.__grids[1][0], "gloveR");
        bindKind(pf2.children[1], "face"); bindKind(geG, "eyes");
        bindKind(gm1, "mset"); bindKind(gm2, "mouth");

        // keys of this catalogue
        var kp = tAnim.add("panel", undefined, "Picks in this catalogue"); kp.alignChildren = ["fill", "top"]; kp.margins = [6, 12, 6, 6];
        var kTop = kp.add("group"); kTop.spacing = 4; kTop.alignChildren = ["left", "center"];
        var ddShow = kTop.add("dropdownlist", undefined, ["Show: this catalogue", "Show: all picks"]); ddShow.selection = 0; ddShow.preferredSize = [150, 22];
        ddShow.onChange = function () { V.lbSig = ""; fillList(); };
        var bNudL = kTop.add("button", undefined, "< 1 frame"); bNudL.preferredSize = [70, 22];
        var bNudR = kTop.add("button", undefined, "1 frame >"); bNudR.preferredSize = [70, 22];
        var bMvHere = kTop.add("button", undefined, "Move to cursor"); bMvHere.preferredSize = [100, 22];
        bNudL.helpTip = bNudR.helpTip = "Move the selected pick one frame earlier / later.";
        bMvHere.helpTip = "Move the selected pick to the time cursor.";
        var lb = kp.add("listbox", undefined, [], { numberOfColumns: 2, showHeaders: true, columnTitles: ["Time", "Pick"], columnWidths: [80, 280] });
        lb.preferredSize = [380, 110];
        lb.helpTip = "Click a pick to jump there.";
        var kb = kp.add("group"); kb.spacing = 4;
        var bDel = kb.add("button", undefined, "Delete selected"); bDel.preferredSize = [120, 24];
        var bDelHere = kb.add("button", undefined, "Delete picks here"); bDelHere.preferredSize = [120, 24];
        bDelHere.helpTip = "Deletes this catalogue's picks at the current time.";
        var bDelAll = kb.add("button", undefined, "Delete all"); bDelAll.preferredSize = [90, 24];

        function show(k) {
            V.atab = k;
            for (var p in pages) if (pages.hasOwnProperty(p)) pages[p].visible = (p === k);
            for (var b in tabBtn) if (tabBtn.hasOwnProperty(b)) {
                var lab = idxOf(ATK, b);
                tabBtn[b].text = (b === k ? "> " : "") + ATABS[lab][1];
            }
            kp.text = k === "moods" ? "All picks" : "Picks in '" + ATABS[idxOf(ATK, k)][1] + "'";
            if (k === "moods") { if (ddShow.selection.index !== 1) { V.autoAll = true; ddShow.selection = 1; } }
            else if (V.autoAll) { V.autoAll = false; ddShow.selection = 0; }
            if (k === "face" || k === "eyes") syncFaceExtras();
            V.lbSig = ""; syncRigBox(); updateNow(); fillList(); redrawEl(av);
        }

        // ============================================================ LIGHT tab
        var SL = [];
        function fmt(v) { return Math.abs(v) >= 10 ? String(Math.round(v)) : String(Math.round(v * 10) / 10); }
        function sliderRow(parent, def) {
            var g = parent.add("group"); g.alignment = ["fill", "top"]; g.spacing = 4; g.alignChildren = ["left", "center"];
            var l = g.add("statictext", undefined, def[1]); l.preferredSize.width = 104;
            var s = g.add("slider", undefined, def[2], def[2], def[3]); s.preferredSize.width = 170; s.alignment = ["fill", "center"];
            var e = g.add("edittext", undefined, ""); e.preferredSize.width = 44;
            l.helpTip = s.helpTip = e.helpTip = def[4] || def[1];
            s.onChanging = function () {
                V.sliding = true; e.text = fmt(s.value);
                if (now() - V.lastSet > 150) { V.lastSet = now(); setLive(def[0], s.value, false); }
            };
            s.onChange = function () { e.text = fmt(s.value); setLive(def[0], s.value, true); V.sliding = false; };
            e.onChange = function () {
                var v = parseFloat(e.text); if (isNaN(v)) return;
                s.value = Math.max(def[2], Math.min(def[3], v)); setLive(def[0], v, true);
            };
            SL.push({ eff: def[0], s: s, e: e });
            return g;
        }
        function setLive(name, v, isFinal) {
            if (!liveOk()) return false;
            var p = prop(name); if (!p) return false;
            if (isFinal) app.beginUndoGroup("Lumo: " + name);
            try {
                if (p.numKeys > 0 || cbKeyL.value) p.setValueAtTime(V.comp.time, v); else p.setValue(v);
            } catch (e) {} finally { if (isFinal) app.endUndoGroup(); }
            if (isFinal) { V.det = null; V.still = 0; }
            return true;
        }
        function liveOk() {
            refresh(false);
            if (!V.L) { say("No MASCOT in this comp yet - build it in the Start tab."); return false; }
            return true;
        }
        var lCols = tLight.add("group"); lCols.orientation = "row"; lCols.alignChildren = ["fill", "top"]; lCols.spacing = 10;
        var lc1 = lCols.add("group"); lc1.orientation = "column"; lc1.alignChildren = ["fill", "top"]; lc1.spacing = 6;
        var lc2 = lCols.add("group"); lc2.orientation = "column"; lc2.alignChildren = ["fill", "top"]; lc2.spacing = 6;
        var lTop = lc1.add("group"); lTop.spacing = 10; lTop.alignChildren = ["left", "top"];
        var pad = lTop.add("group"); pad.preferredSize = [150, 150];
        pad.helpTip = "Drag the sun. Auto mode: turns the automatic light. Manual mode: places your own light around the character.";
        var lR = lTop.add("group"); lR.orientation = "column"; lR.alignChildren = ["left", "top"]; lR.spacing = 4;
        bold(lR.add("statictext", undefined, "Where does the light come from?"), 12);
        var rbAuto = lR.add("radiobutton", undefined, "Automatic - from the video behind");
        var rbMan = lR.add("radiobutton", undefined, "Manual - I place the light (drag the sun)");
        rbAuto.helpTip = "The light direction, colour and strength are read every frame from the footage under the mascot.";
        var padLab = lR.add("statictext", undefined, "", { multiline: true }); padLab.preferredSize = [250, 32];
        var detLab = lR.add("statictext", undefined, "", { multiline: true }); detLab.preferredSize = [250, 46];
        detLab.helpTip = "The light the mascot really gets at the time cursor (shown as the coloured dot on the pad). Measured when the time cursor stops.";
        var bDet = lR.add("button", undefined, "Read light here"); bDet.alignment = ["left", "top"];
        bDet.helpTip = "Measures the light at the time cursor now (also checks that the video under the mascot is found).";
        bDet.onClick = function () { if (!liveOk()) return; refresh(true); detectLight(true); };
        var cbKeyL = lR.add("checkbox", undefined, "Keyframe my changes at the current time");
        cbKeyL.helpTip = "On: every slider / sun change sets a keyframe at the time cursor (animated light). Off: one value for the whole video.\n" +
                         "A slider that already has keyframes always gets a keyframe.";
        var pr = lR.add("group"); pr.spacing = 2; pr.add("statictext", undefined, "Presets:");
        for (i = 0; i < PRESETS.length; i++) {
            var pb = pr.add("button", undefined, PRESETS[i][0]); pb.preferredSize = [62, 22]; pb.__p = PRESETS[i];
            pb.onClick = function () { applyPreset(this.__p); };
        }
        var lMain = lc2.add("panel", undefined, "Light"); lMain.alignChildren = ["fill", "top"]; lMain.margins = [8, 12, 8, 6]; lMain.spacing = 2;
        for (i = 0; i < LIGHT_MAIN.length; i++) sliderRow(lMain, LIGHT_MAIN[i]);
        var lMan = lc2.add("panel", undefined, "My own light (Manual, or blended into Automatic)"); lMan.alignChildren = ["fill", "top"]; lMan.margins = [8, 12, 8, 6]; lMan.spacing = 2;
        for (i = 0; i < LIGHT_MAN.length; i++) sliderRow(lMan, LIGHT_MAN[i]);
        var colRow = lMan.add("group"); colRow.spacing = 6;
        function swatch(label, effName) {
            colRow.add("statictext", undefined, label);
            var b = colRow.add("button", undefined, ""); b.preferredSize = [40, 20]; b.__eff = effName; b.__col = [1, 1, 1];
            b.helpTip = "Click to choose the colour.";
            b.onDraw = function () {
                var g = this.graphics, c = this.__col;
                g.newPath(); g.rectPath(0, 0, this.size[0], this.size[1]);
                g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, [c[0], c[1], c[2], 1]));
                g.strokePath(g.newPen(g.PenType.SOLID_COLOR, [0.6, 0.6, 0.6, 1], 1));
            };
            b.onClick = function () {
                if (!liveOk()) return;
                var c = this.__col, hex = (Math.round(c[0] * 255) << 16) | (Math.round(c[1] * 255) << 8) | Math.round(c[2] * 255);
                var r = $.colorPicker(hex); if (r < 0) return;
                var nc = [((r >> 16) & 255) / 255, ((r >> 8) & 255) / 255, (r & 255) / 255, 1];
                if (setLive(this.__eff, nc, true)) { this.__col = nc; redrawEl(this); }
            };
            return b;
        }
        var swL = swatch("Light colour", "Manual Light Color"), swA = swatch("Shadow colour", "Manual Ambient Color");
        var lBg = lc1.add("panel", undefined, "Read the light from"); lBg.alignChildren = ["fill", "top"]; lBg.margins = [8, 12, 8, 6];
        var ddBg = lBg.add("dropdownlist", undefined, []); ddBg.preferredSize = [300, 24];
        ddBg.helpTip = "Normally: everything under the mascot. Pick one layer if another layer (titles, a frame...) confuses the light.";
        var lSpd = lc1.add("panel", undefined, "Speed"); lSpd.alignChildren = ["fill", "top"]; lSpd.margins = [8, 12, 8, 6];
        var spg = lSpd.add("group"); spg.spacing = 4;
        var bBake = spg.add("button", undefined, "Bake light (fast)"); bBake.preferredSize = [130, 24];
        var bUnbake = spg.add("button", undefined, "Live light again"); bUnbake.preferredSize = [120, 24];
        var bakeLab = lSpd.add("statictext", undefined, "", { multiline: true }); bakeLab.preferredSize.height = 30;
        bBake.helpTip = "Reads the light of every frame once and stores it: playback becomes much faster. All sliders stay live.\n" +
                        "Only changing the video under the mascot needs 'Live light again'.";
        var lAdvToggle = lc2.add("checkbox", undefined, "Show advanced (fine tuning)");
        var lAdv = lc2.add("panel", undefined, "Advanced"); lAdv.alignChildren = ["fill", "top"]; lAdv.margins = [8, 12, 8, 6]; lAdv.spacing = 2;
        for (i = 0; i < LIGHT_ADV.length; i++) sliderRow(lAdv, LIGHT_ADV[i]);
        lAdv.visible = false; lAdv.maximumSize.height = 0;
        lAdvToggle.onClick = function () {
            lAdv.visible = lAdvToggle.value; lAdv.maximumSize.height = lAdvToggle.value ? 1000 : 0;
            relayout();
        };
        var bResetL = lc1.add("button", undefined, "Reset all light to default"); bResetL.alignment = ["left", "top"];

        // ============================================================ CHARACTER tab
        var cPl = tChar.add("panel", undefined, "Place on screen"); cPl.alignChildren = ["fill", "top"]; cPl.margins = [8, 12, 8, 6]; cPl.spacing = 4;
        var plg = cPl.add("group"); plg.spacing = 3;
        var PLACES = [["Bottom left", "bl"], ["Bottom middle", "bc"], ["Bottom right", "br"], ["Middle", "c"]];
        for (i = 0; i < PLACES.length; i++) {
            var plb = plg.add("button", undefined, PLACES[i][0]); plb.preferredSize = [92, 24]; plb.__p = PLACES[i][1];
            plb.onClick = function () { place(this.__p); };
        }
        var szg = cPl.add("group"); szg.spacing = 4; szg.alignChildren = ["left", "center"];
        szg.add("statictext", undefined, "Size").preferredSize.width = 60;
        var sSize = szg.add("slider", undefined, 60, 10, 200); sSize.preferredSize.width = 200;
        var eSize = szg.add("edittext", undefined, ""); eSize.preferredSize.width = 44;
        var szLab = szg.add("statictext", undefined, ""); szLab.preferredSize.width = 120;
        sSize.helpTip = eSize.helpTip = "Scale of the mascot in %. The label shows its height on screen.";
        var cbFlip = cPl.add("checkbox", undefined, "Mirror (face the other way) - the light stays correct");
        var mrg = cPl.add("group"); mrg.spacing = 4; mrg.add("statictext", undefined, "Margin from the edge (px):");
        var eMargin = mrg.add("edittext", undefined, getS("margin", "40")); eMargin.preferredSize.width = 44;
        eMargin.onChange = function () { setS("margin", eMargin.text); };
        var cMo = tChar.add("panel", undefined, "Body motion (live)"); cMo.alignChildren = ["fill", "top"]; cMo.margins = [8, 12, 8, 6]; cMo.spacing = 2;
        for (i = 0; i < CHAR_SL.length; i++) sliderRow(cMo, CHAR_SL[i]);
        var cbKeyC = cMo.add("checkbox", undefined, "Keyframe my changes at the current time");
        cbKeyC.onClick = function () { cbKeyL.value = cbKeyC.value; };
        cbKeyL.onClick = function () { cbKeyC.value = cbKeyL.value; };
        var cDf = tChar.add("panel", undefined, "Mood when nothing is picked (needs Update)"); cDf.alignChildren = ["fill", "top"]; cDf.margins = [8, 12, 8, 6];
        var dfg = cDf.add("group"); dfg.spacing = 4;
        dfg.add("statictext", undefined, "Face");
        var ddDF = dfg.add("dropdownlist", undefined, DEF_FACES); ddDF.preferredSize = [120, 24];
        dfg.add("statictext", undefined, "Hands");
        var ddDH = dfg.add("dropdownlist", undefined, HANDS); ddDH.preferredSize = [120, 24];
        var cSp = tChar.add("panel", undefined, "Specials (rare, live - no Update)"); cSp.alignChildren = ["fill", "top"]; cSp.margins = [8, 12, 8, 6];
        var spg2 = cSp.add("group"); spg2.spacing = 4;
        var bCam = spg2.add("button", undefined, "+ Camera close-up here"); bCam.preferredSize = [160, 24];
        var bWr = spg2.add("button", undefined, "+ Wipe  >"); bWr.preferredSize = [80, 24];
        var bWl = spg2.add("button", undefined, "+ Wipe  <"); bWl.preferredSize = [80, 24];
        bCam.helpTip = "1.5 s: the mascot leans into the camera and 'fixes' it. A marker on the voice layer - drag it to move it.";
        bWr.helpTip = bWl.helpTip = "0.8 s: a glove wipes the lens = scene transition. Put the next clip above 'MASCOT wipe matte' with Track Matte = Alpha.";
        var spg3 = cSp.add("group"); spg3.spacing = 4;
        var spLabels = []; for (var si = 0; si < SPECIALS.length; si++) spLabels.push(SPECIALS[si][1]);
        var ddSp = spg3.add("dropdownlist", undefined, spLabels); ddSp.preferredSize = [190, 24]; ddSp.selection = 0;
        var bSp = spg3.add("button", undefined, "+ Cartoon moment here"); bSp.preferredSize = [150, 24];
        bSp.helpTip = "1.45 s funny cartoon moment (a whole drawing, best in the Photo look). A face= marker on the voice layer: " +
                      "drag it to move it, stretch it to hold longer. Press Update afterwards.";

        // ============================================================ SETTINGS tab
        function pathRow(parent, label, key, folder, tip) {
            var g = parent.add("group"); g.spacing = 4;
            g.add("statictext", undefined, label).preferredSize.width = 96;
            var e = g.add("edittext", undefined, key ? getS(key, "") : ""); e.preferredSize.width = 220; e.helpTip = tip || "";
            var b = g.add("button", undefined, "..."); b.preferredSize.width = 28;
            b.onClick = function () { var f = folder ? Folder.selectDialog(label) : File.openDialog(label); if (f) { e.text = f.fsName; setS(key, e.text); syncPaths(); } };
            e.onChange = function () { setS(key, e.text); syncPaths(); };
            return e;
        }
        var sF = tSet.add("panel", undefined, "Files"); sF.alignChildren = ["fill", "top"]; sF.margins = [8, 12, 8, 6];
        var eTool = pathRow(sF, "Tool folder", "tool", true, "The Trilomo lumo folder (TrilomoStudio\\lumo).");
        var eScript2 = pathRow(sF, "Script .txt", "", false, "Text of THIS voice-over (only for the chosen voice) - more exact lip-sync.");
        var eTl = pathRow(sF, "Timeline .txt", "", false, "Optional text timeline for THIS voice: 00:12.35 face=gigachad hand=point_cam");
        eScript2.parent.children[2].onClick = function () { var f = File.openDialog("Script .txt of THIS voice-over"); if (f && vSet("script", f.fsName)) syncPaths(); };
        eTl.parent.children[2].onClick = function () { var f = File.openDialog("Timeline .txt for THIS voice-over"); if (f && vSet("timeline", f.fsName)) syncPaths(); };
        // script / timeline are remembered PER VOICE (a new voice starts without them)
        function pathVoice() { var c = app.project.activeItem; return c instanceof CompItem ? chosenVoice(c) : null; }
        function vGet(k) { var v = pathVoice(); return v ? vRead(k, v) : ""; }
        function styleFor(v) {             // chosen look of a voice; not chosen: the look its MASCOT was built in, else Photo
            var s0 = v ? vRead("style", v) : "";
            if (s0 === "photo" || s0 === "classic") return s0;
            try { if (V.L && V.map && V.map.style && V.voice && v && V.voice.source && v.source && V.voice.source.id === v.source.id) return V.map.style === "photo" ? "photo" : "classic"; } catch (e) {}
            return DEF_STYLE;
        }
        function styleNow() { return styleFor(pathVoice()); }
        function vSet(k, val) { var v = pathVoice(); if (!v) { tell("Choose the voice-over first (Start tab, step 2)."); return false; } vWrite(k, v, val); return true; }
        function shortName(pth) { return pth ? pth.replace(/^.*[\\\/]/, "") : ""; }
        function syncPaths() {
            eTool.text = getS("tool", "");
            var sc = vGet("script"), tl = vGet("timeline");
            eScript.text = eScript2.text = sc; eTl.text = tl;
            scLab.text = sc ? "Script: " + shortName(sc) + (new File(sc).exists ? "" : "  (file missing!)") : "No script - the lip-sync listens to the voice itself.";
            bScClr.enabled = !!sc;
            var vf = vGet("voices"); eVoices.text = vf; bVoClr.enabled = !!vf;
            if (vf && !new Folder(vf).exists) eVoices.text = vf + "  (missing!)";
            ddPres.__busy = true; ddPres.selection = vGet("presence") === "auto" ? 1 : 0; ddPres.__busy = false;
            ddStyle.__busy = true; ddStyle.selection = styleNow() === "photo" ? 1 : 0; ddStyle.__busy = false;
        }
        ddStyle.onChange = function () {
            if (ddStyle.__busy || !ddStyle.selection) return;
            var st = ddStyle.selection.index === 1 ? "photo" : "classic";
            if (styleNow() === st) return;
            if (!vSet("style", st)) { syncPaths(); return; }
            refresh(true);
            if (V.L) {
                if (confirm("Switch this mascot to the " + (st === "photo" ? "Photo" : "Classic") + " look now?\n(Your picks and timing stay. It runs in the background.)")) runBuild(true);
                else say("Look saved: the next Build / Update uses " + (st === "photo" ? "Photo" : "Classic") + ".");
            } else say("Look: " + (st === "photo" ? "Photo" : "Classic") + " - press Build mascot.");
        };
        eScript.onChange = eScript2.onChange = function () { if (vSet("script", this.text)) syncPaths(); };
        eTl.onChange = function () { if (vSet("timeline", eTl.text)) syncPaths(); };
        bScript.onClick = function () { var f = File.openDialog("Script .txt of THIS voice-over"); if (f && vSet("script", f.fsName)) syncPaths(); };
        ddVoice.onChange = function () { if (V.ddMute) return; syncPaths(); if (AR.rows.length) { AR.rows = []; arFill(); aTxt.text = "Other voice: press 'Make automatic picks' again."; } refresh(true); };
        bVoices.onClick = function () { var f = Folder.selectDialog("Voices folder: one sub-folder per speaker (lumo, narrator ...)"); if (f && vSet("voices", f.fsName)) { syncPaths(); say("Voices folder set. Press 'Build mascot' (or Update) to use it."); } };
        bVoClr.onClick = function () { if (vSet("voices", "")) syncPaths(); };
        eVoices.onChange = function () { if (vSet("voices", eVoices.text)) syncPaths(); };
        ddPres.onChange = function () {
            if (ddPres.__busy || !ddPres.selection) return;
            var pm = ddPres.selection.index === 1 ? "auto" : "always";
            if (vSet("presence", pm)) say(pm === "auto" ? "Lumo will be on screen only around his own lines. Press Update to apply." : "Lumo stays on screen the whole time. Press Update to apply.");
        };
        bScClr.onClick = function () { if (vSet("script", "")) { syncPaths(); say("Script removed: the lip-sync will listen to the voice itself. Press 'Build mascot' again."); } };
        var sL = tSet.add("panel", undefined, "Lip-sync (used by Build / Update)"); sL.alignChildren = ["left", "top"]; sL.margins = [8, 12, 8, 6];
        function num(parent, label, key, d, tip) {
            var g = parent.add("group"); g.add("statictext", undefined, label).preferredSize.width = 150;
            var e = g.add("edittext", undefined, getS(key, d)); e.preferredSize.width = 50; e.helpTip = tip || "";
            e.onChange = function () { setS(key, e.text); }; return e;
        }
        var eLip = num(sL, "Lip offset (s)", "lip", "0.0", "Negative = mouth moves earlier.");
        var eBlink = num(sL, "Blink rate", "blink", "1.0", "1 = normal, 0 = never blink.");
        var eTrans = num(sL, "Face transition (s)", "trans", "0.25", "Duration of a face change.");
        var eExg = num(sL, "Mouth exaggeration", "exg", "1.0", "0.5 = calm mouth, 1.5 = big cartoon mouth.");
        var sM = tSet.add("panel", undefined, "Maintenance"); sM.alignChildren = ["left", "top"]; sM.margins = [8, 12, 8, 6];
        var smg = sM.add("group"); smg.spacing = 4;
        var bOpenD = smg.add("button", undefined, "Open data folder");
        var bReAll = smg.add("button", undefined, "Re-render everything");
        var bGuide = smg.add("button", undefined, "Open the guide");
        tSet.add("statictext", undefined, "Trilomo Lumo " + VERSION);

        // ============================================================ keyframes on the MASCOT layer
        function ok() {
            refresh(true);
            if (!V.L) { tell("There is no MASCOT layer in this comp yet.\nStart tab: choose the voice-over and press 'Build mascot'."); return false; }
            return true;
        }
        function prop(name) { if (!V.L) return null; try { var e = eff(V.L, name); return e ? e.property(1) : null; } catch (x) { return null; } }
        function setKey(name, val) {
            var p = prop(name); if (!p) { tell("Control '" + name + "' is missing - press Update once."); return false; }
            var t = V.comp.time, t0 = V.L.startTime;
            if (p.numKeys === 0 && t > t0 + 0.0005) p.setValueAtTime(t0, p.value);   // before this pick: unchanged
            p.setValueAtTime(t, val);
            return true;
        }
        function valAt(name) { var p = prop(name); try { return p ? p.valueAtTime(V.comp.time, false) : null; } catch (e) { return null; } }
        function pick(kind, v) {
            if (!ok()) return;
            var idx = v === "auto" ? 1 : idxOf(ITEMS[kind], v) + 2;
            app.beginUndoGroup("Lumo: " + NICE[kind] + " = " + v);
            try {
                if (!setKey(CTL[kind], idx)) return;
                if (kind === "pose") {                       // a whole pose clears the single-hand picks here
                    var clr = ["handL", "handR", "gloveL", "gloveR"], i;
                    for (i = 0; i < clr.length; i++) { var x = valAt(CTL[clr[i]]); if (x !== null && Math.round(x) > 1) setKey(CTL[clr[i]], 1); }
                    var rg = ["rigL", "rigR"];
                    for (i = 0; i < rg.length; i++) { var y = valAt(CTL[rg[i]]); if (y !== null && y > 0.5) setKey(CTL[rg[i]], 0); }
                }
                if ((kind === "handL" || kind === "handR") && valAt(CTL["rig" + kind.slice(4)]) > 0.5)
                    setKey(CTL["rig" + kind.slice(4)], 0);  // a picked pose replaces the manual rig of that hand
                if (kind === "face" && ddSpd.selection && ddSpd.selection.index > 0) setHoldKey(CTL.trans, SPEEDS[ddSpd.selection.index][1]);
                markPending(kind, V.ptime);
            } finally { app.endUndoGroup(); }
            say(NICE[kind] + " = " + v.replace(/_/g, " ") + " at " + tc(V.ptime) + (cbAuto.value ? "" : "  -  press Update to see it."));
            changed();
        }
        // ---- 1.4: hold keys for numeric picks, pending (not yet rendered) picks
        function holdKeyAt(p, T) { try { for (var k = 1; k <= p.numKeys; k++) if (Math.abs(p.keyTime(k) - T) < 0.0005) { p.setInterpolationTypeAtKey(k, KeyframeInterpolationType.HOLD); return; } } catch (e) {} }
        function setHoldKey(name, val) {
            if (!setKey(name, val)) return false;
            var p = prop(name); holdKeyAt(p, V.comp.time); holdKeyAt(p, V.L.startTime); return true;
        }
        function markPending(n, t) { V.pend = V.pend || []; V.pend.push({ n: n, t: t }); }
        function lookAt(t) {                 // every pick control at voice time t
            var o = {}, T = V.L.startTime + t;
            for (var n in CTL) if (CTL.hasOwnProperty(n)) {
                if (n === "emph" || n === "trans" || n === "view") continue;
                var p = prop(CTL[n]); if (!p) continue;
                try { o[n] = p.valueAtTime(T, false); } catch (e) {}
            }
            return o;
        }
        function applyLook(lk, label) {      // lk: {face, pose, mset, eyes, ...} names or raw values; "auto" = back to automatic
            if (!ok()) return;
            app.beginUndoGroup("Lumo: " + (label || "look"));
            try {
                var order = ["pose", "handL", "handR", "gloveL", "gloveR", "face", "eyes", "mset", "mouth"], i;
                for (i = 0; i < order.length; i++) {
                    var n = order[i]; if (!lk.hasOwnProperty(n)) continue;
                    var v = lk[n], idx = typeof v === "number" ? Math.round(v) : (v === "auto" ? 1 : idxOf(ITEMS[n], v) + 2);
                    if (idx < 1) continue;
                    var cur = valAt(CTL[n]);
                    if (cur !== null && Math.round(cur) === idx && !(n === "pose" || n === "face")) continue;
                    setKey(CTL[n], idx); markPending(n, V.ptime);
                    if (n === "pose" && idx > 1 && !lk.hasOwnProperty("handL")) {     // a whole pose clears single hands, gloves, rig
                        var clr = ["handL", "handR", "gloveL", "gloveR"];
                        for (var c = 0; c < clr.length; c++) { var x = valAt(CTL[clr[c]]); if (x !== null && Math.round(x) > 1) setKey(CTL[clr[c]], 1); }
                    }
                }
                var rg = ["L", "R"];
                for (i = 0; i < rg.length; i++) {
                    var rn = "rig" + rg[i];
                    if (lk.hasOwnProperty(rn)) {
                        if (lk[rn] > 0.5 && lk["elbow" + rg[i]]) { setKey(CTL["elbow" + rg[i]], lk["elbow" + rg[i]]); setKey(CTL["wrist" + rg[i]], lk["wrist" + rg[i]]); }
                        if ((valAt(CTL[rn]) > 0.5) !== (lk[rn] > 0.5)) setKey(CTL[rn], lk[rn] > 0.5 ? 1 : 0);
                    } else if (lk.pose && lk.pose !== "auto" && valAt(CTL[rn]) > 0.5) setKey(CTL[rn], 0);
                }
                if (lk.hasOwnProperty("str") && Math.abs((valAt(CTL.str) || 100) - lk.str) > 0.5) setHoldKey(CTL.str, lk.str);
                if (lk.hasOwnProperty("look")) { var cl = valAt(CTL.look) || [0, 0]; if (Math.abs(cl[0] - lk.look[0]) + Math.abs(cl[1] - lk.look[1]) > 1) setHoldKey(CTL.look, lk.look); }
            } finally { app.endUndoGroup(); }
            say((label || "Look") + " from " + tc(V.ptime) + (cbAuto.value ? "" : "  -  press Update to see it."));
            changed();
        }
        bCopy.onClick = function () {
            if (!ok()) return;
            V.clip = lookAt(V.ptime);
            say("Look copied from " + tc(V.ptime) + ". Move the time cursor and press 'Paste the look here'.");
        };
        bPaste.onClick = function () {
            if (!V.clip) { tell("First press 'Copy the look here' at the moment you like."); return; }
            applyLook(V.clip, "Pasted look");
        };
        function myMoods() { try { var m = parseJSON(getS("moods", "[]")); return m instanceof Array ? m : []; } catch (e) { return []; } }
        function fillMy() {
            var m = myMoods(); ddMy.removeAll();
            if (!m.length) { ddMy.add("item", "(no saved moods yet)"); ddMy.selection = 0; ddMy.__empty = true; return; }
            ddMy.__empty = false; for (var i = 0; i < m.length; i++) ddMy.add("item", m[i][0]); ddMy.selection = 0;
        }
        bMySave.onClick = function () {
            if (!ok()) return;
            var nm = prompt("Name of this mood (it stores the look at the time cursor):", "My mood " + (myMoods().length + 1));
            if (!nm) return;
            var m = myMoods(), lk = lookAt(V.ptime), keep = {};
            var names = ["pose", "handL", "handR", "gloveL", "gloveR", "face", "eyes", "mset", "str", "look", "rigL", "rigR", "elbowL", "wristL", "elbowR", "wristR"];
            for (var i = 0; i < names.length; i++) if (lk.hasOwnProperty(names[i])) keep[names[i]] = lk[names[i]];
            for (i = 0; i < m.length; i++) if (m[i][0] === nm) { m.splice(i, 1); break; }
            m.push([nm, keep]); setS("moods", jsonStr(m)); fillMy(); ddMy.selection = m.length - 1;
            say("Saved '" + nm + "'. Use it anywhere with 'Use'.");
        };
        bMyApply.onClick = function () {
            var m = myMoods(); if (ddMy.__empty || !ddMy.selection || !m[ddMy.selection.index]) { tell("Save a mood first: make a look you like, then 'Save look as mood...'."); return; }
            applyLook(m[ddMy.selection.index][1], m[ddMy.selection.index][0]);
        };
        bMyDel.onClick = function () {
            var m = myMoods(); if (ddMy.__empty || !ddMy.selection) return;
            if (!confirm("Delete the saved mood '" + ddMy.selection.text + "'?")) return;
            m.splice(ddMy.selection.index, 1); setS("moods", jsonStr(m)); fillMy();
        };
        fillMy();
        // expression strength (hold keys)
        sStr.onChanging = function () { eStr.text = String(Math.round(sStr.value)); };
        function setStrength(v) {
            if (!ok()) return;
            v = Math.max(60, Math.min(100, Math.round(v)));
            app.beginUndoGroup("Lumo: expression strength"); try { setHoldKey(CTL.str, v); } finally { app.endUndoGroup(); }
            markPending("str", V.ptime); say("Expression strength " + v + "% from " + tc(V.ptime) + " - press Update."); changed();
        }
        sStr.onChange = function () { eStr.text = String(Math.round(sStr.value)); setStrength(sStr.value); };
        eStr.onChange = function () { var v = parseFloat(eStr.text); if (!isNaN(v)) { sStr.value = Math.max(60, Math.min(100, v)); setStrength(v); } };
        // change speed of the face pick at the cursor
        function facePickHere() {
            var p = prop(CTL.face); if (!p) return false;
            for (var k = 1; k <= p.numKeys; k++) if (Math.abs(p.keyTime(k) - V.comp.time) <= V.comp.frameDuration / 2 && p.keyTime(k) > V.L.startTime + 0.0005) return true;
            return false;
        }
        ddSpd.onChange = function () {
            if (V.spdMute || !ddSpd.selection) return;
            var si = ddSpd.selection.index, stxt = ddSpd.selection.text;
            if (!ok()) return;
            if (!facePickHere()) { tell("Speed belongs to a face pick: move the time cursor onto a face pick (pink mark), or pick a face here first."); V.spdMute = true; ddSpd.selection = 0; V.spdMute = false; return; }
            var v = SPEEDS[si][1];
            app.beginUndoGroup("Lumo: face change speed"); try { setHoldKey(CTL.trans, v); } finally { app.endUndoGroup(); }
            markPending("trans", V.ptime); say("Face change here: " + stxt.replace("Change speed: ", "") + " - press Update."); changed();
        };
        ddView.onChange = function () {
            if (V.vwMute || !ddView.selection) return;
            if (!ok()) return;
            var vi = ddView.selection.index;
            app.beginUndoGroup("Lumo: view"); try { setHoldKey(CTL.view, vi + 1); } finally { app.endUndoGroup(); }
            markPending("view", V.ptime); say(VIEW_NICE[vi] + " from " + tc(V.ptime) + " - press Update."); changed();
        };
        function syncFaceExtras() {
            var vv = valAt(CTL.view), vsel = vv === null ? 0 : Math.max(0, Math.min(VIEW_NICE.length - 1, Math.round(vv) - 1));
            if (!ddView.selection || ddView.selection.index !== vsel) { V.vwMute = true; ddView.selection = vsel; V.vwMute = false; }
            var v = valAt(CTL.str); if (v !== null && !V.strBusy) { sStr.value = Math.max(60, Math.min(100, v)); eStr.text = String(Math.round(v)); }
            var here = V.L && facePickHere(), tv = here ? valAt(CTL.trans) : 0, si = 0;
            for (var i = 1; i < SPEEDS.length; i++) if (tv !== null && Math.abs(SPEEDS[i][1] - tv) < 0.005) si = i;
            if (!ddSpd.selection || ddSpd.selection.index !== si) { V.spdMute = true; ddSpd.selection = si; V.spdMute = false; }
            ddSpd.enabled = !!here;
            var lv = valAt(CTL.look) || [0, 0]; if (!V.lkDrag) { V.lk = lv; lkLab.text = "now: " + lookText(lv) + "  (" + Math.round(lv[0]) + ", " + Math.round(lv[1]) + ")"; redrawEl(lpad); }
        }
        // gaze pad: two eyes, drag the pupils
        lpad.onDraw = function () {
            var g = this.graphics, Wp = this.size[0], Hp = this.size[1], v = V.lk || [0, 0];
            g.newPath(); g.rectPath(0, 0, Wp, Hp); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, [0.14, 0.14, 0.15, 1]));
            var ex = [Wp * 0.3, Wp * 0.7], r = Math.min(Wp * 0.17, Hp * 0.42), cy2 = Hp / 2;
            for (var i = 0; i < 2; i++) {
                g.newPath(); g.ellipsePath(ex[i] - r, cy2 - r, 2 * r, 2 * r); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, [0.95, 0.95, 0.92, 1]));
                g.strokePath(g.newPen(g.PenType.SOLID_COLOR, [0.2, 0.2, 0.2, 1], 2));
                var px = ex[i] + v[0] / 100 * r * 0.55, py = cy2 + v[1] / 100 * r * 0.55, pr = r * 0.42;
                g.newPath(); g.ellipsePath(px - pr, py - pr, 2 * pr, 2 * pr); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, [0.08, 0.08, 0.08, 1]));
            }
        };
        function lkVal(x, y) {
            var Wp = lpad.size[0], Hp = lpad.size[1], r = Math.min(Wp * 0.17, Hp * 0.42) * 0.55;
            var cx = x < Wp / 2 ? Wp * 0.3 : Wp * 0.7;
            return [Math.max(-100, Math.min(100, Math.round((x - cx) / r * 100))), Math.max(-100, Math.min(100, Math.round((y - Hp / 2) / r * 100)))];
        }
        lpad.addEventListener("mousedown", function (ev) { if (!V.L) return; V.lkDrag = true; V.lk = lkVal(ev.clientX, ev.clientY); redrawEl(lpad); });
        lpad.addEventListener("mousemove", function (ev) { if (!V.lkDrag) return; V.lk = lkVal(ev.clientX, ev.clientY); lkLab.text = lookText(V.lk) + "  (" + V.lk[0] + ", " + V.lk[1] + ")"; redrawEl(lpad); });
        function lkEnd() {
            if (!V.lkDrag) return; V.lkDrag = false;
            setLook(V.lk);
        }
        function setLook(v) {
            if (!ok()) return;
            app.beginUndoGroup("Lumo: look direction"); try { setHoldKey(CTL.look, v); } finally { app.endUndoGroup(); }
            markPending("look", V.ptime); say("Gaze " + lookText(v) + " from " + tc(V.ptime) + " - press Update."); changed();
        }
        lpad.addEventListener("mouseup", lkEnd);
        lpad.addEventListener("mouseout", lkEnd);
        bLkC.onClick = function () { V.lk = [0, 0]; setLook([0, 0]); };
        for (var dr2 = 0; dr2 < lkDir.children.length; dr2++) for (var dc2 = 0; dc2 < lkDir.children[dr2].children.length; dc2++)
            lkDir.children[dr2].children[dc2].onClick = function () { V.lk = [this.__v[0], this.__v[1]]; redrawEl(lpad); setLook(V.lk); };
        // vowel stretch: an event (a key) + 'none' one frame later
        function stretchHere(v) {
            if (!ok()) return;
            var w = wordAt(V.ptime);
            app.beginUndoGroup("Lumo: stretch vowel");
            try {
                setKey(CTL.emph, v);
                var p = prop(CTL.emph), T = V.comp.time + V.comp.frameDuration, hasNext = false;
                for (var k = 1; k <= p.numKeys; k++) if (Math.abs(p.keyTime(k) - T) < 0.0005) hasNext = true;
                if (!hasNext) p.setValueAtTime(T, 1);
            } finally { app.endUndoGroup(); }
            markPending("emph", V.ptime);
            say("Vowel stretch (" + EMPH[v - 2] + ") at " + tc(V.ptime) + (w ? " on \"" + w + "\"" : "  (no word right here - put the cursor on a word)") + " - press Update.");
            changed();
        }
        function catalog() { try { return parseJSON(readFile(uiDir() + "\\catalog.json")); } catch (e) { return null; } }
        function geoNow(s) {     // [elbow, wrist] of a side at the current time (last Update), 1024 px
            var g = V.geo;
            if (g) return s === "L" ? [g[1], g[2]] : [g[3], g[4]];
            var c = catalog();
            if (c && c.geom && c.geom.relaxed) return [c.geom.relaxed[s][0], c.geom.relaxed[s][1]];
            return s === "L" ? [[300, 560], [262, 686]] : [[690, 560], [728, 686]];
        }
        function rigToggle(s, on) {
            if (!ok()) { syncRigBox(); return; }
            app.beginUndoGroup("Lumo: rig " + s + (on ? " on" : " off"));
            try {
                if (on) { var g = geoNow(s); setKey(CTL["elbow" + s], g[0]); setKey(CTL["wrist" + s], g[1]); }
                setKey(CTL["rig" + s], on ? 1 : 0);
            } finally { app.endUndoGroup(); }
            say(on ? "Rig on: move the time and drag the orange dots on the avatar." : "Rig off: the arm goes back to its pose.");
            changed();
        }
        function rigReset(s) {
            if (!ok()) return;
            var was = valAt(CTL["rig" + s]) > 0.5;
            app.beginUndoGroup("Lumo: rig reset " + s);
            try {
                var g = rigOffGeo(s);
                setKey(CTL["elbow" + s], g[0]); setKey(CTL["wrist" + s], g[1]);
                if (!was) setKey(CTL["rig" + s], 1);
            } finally { app.endUndoGroup(); }
            changed();
        }
        function rigOffGeo(s) {          // geometry of the pose at this time (not of the current rig)
            var c = catalog(); if (!c || !c.geom) return geoNow(s);
            var hp = Math.round(valAt(CTL["hand" + s]) || 1), wp = Math.round(valAt(CTL.pose) || 1), nm = null;
            if (hp > 1) nm = HANDS[hp - 2]; else if (wp > 1) nm = HANDS[wp - 2];
            else { var k = uiKey(V.ptime); if (k && c.geom[k[8]]) nm = k[8]; }
            if (!nm || !c.geom[nm]) nm = "crossed";
            return c.geom[nm][s];
        }
        function syncRigBox() {
            var on = { L: false, R: false };
            try { if (V.L) { on.L = valAt(CTL.rigL) > 0.5; on.R = valAt(CTL.rigR) > 0.5; } } catch (e) {}
            pages.handL.__rig.value = on.L; pages.handR.__rig.value = on.R;
            return on;
        }
        function changed() {
            V.pending++;
            bUp.text = "Update (" + V.pending + ")";
            V.lastT = -999; V.keySig = "x"; collectKeys(); refresh(true);
            if (cbAuto.value) doUpdate();
        }
        function doUpdate() { runBuild(true); }
        bUp.onClick = doUpdate;

        // all pick keyframes (strip ticks, jumping, key lists)
        function collectKeys() {
            var out = [], sig = [];
            if (V.L) for (var n in CTL) if (CTL.hasOwnProperty(n)) {
                var p = prop(CTL[n]); if (!p) continue;
                for (var k = 1; k <= p.numKeys; k++) {
                    var t = p.keyTime(k) - V.L.startTime, v = p.keyValue(k);
                    out.push({ t: t, n: n, v: v });
                    sig.push(n + Math.round(t * 1000) + "=" + (v instanceof Array ? v.join(",") : v));
                }
            }
            out.sort(function (a, b) { return a.t - b.t; });
            var lk = [], lp = V.L ? lightProps() : [];
            for (var li = 0; li < lp.length; li++) {
                var pp = prop(lp[li]); if (!pp) continue;
                for (var kk = 1; kk <= pp.numKeys; kk++) { var tt = pp.keyTime(kk) - V.L.startTime; lk.push({ t: tt, eff: lp[li] }); sig.push("L" + li + "_" + Math.round(tt * 1000)); }
            }
            V.lkeys = lk;
            var s = sig.join("|");
            var dirty = s !== V.keySig; V.keys = out; V.keySig = s;
            return dirty;
        }
        function jump(dir) {
            refresh(true); if (!V.L) return;
            collectKeys();
            var t = V.ptime, best = null, lightKeys = allLightKeyTimes();
            var ts = []; for (var i = 0; i < V.keys.length; i++) ts.push(V.keys[i].t);
            ts = ts.concat(lightKeys);
            for (i = 0; i < ts.length; i++) {
                if (dir > 0 && ts[i] > t + 0.0005 && (best === null || ts[i] < best)) best = ts[i];
                if (dir < 0 && ts[i] < t - 0.0005 && (best === null || ts[i] > best)) best = ts[i];
            }
            if (best !== null) setTime(best); else say(dir > 0 ? "No pick after this point." : "No pick before this point.");
        }
        function allLightKeyTimes() { var out = []; for (var i = 0; i < V.lkeys.length; i++) out.push(V.lkeys[i].t); return out; }
        function lightProps() {
            var out = ["Light Direction Offset", "Manual Light Position", "Manual Light Color", "Manual Ambient Color", "Light Mode"], lists = [LIGHT_MAIN, LIGHT_MAN, CHAR_SL, LIGHT_ADV];
            for (var a = 0; a < lists.length; a++) for (var i = 0; i < lists[a].length; i++) out.push(lists[a][i][0]);
            return out;
        }
        function setTime(t) {
            if (!V.L) return;
            t = Math.max(0, Math.min(V.dur, t));
            V.comp.time = V.L.startTime + t; V.ptime = t; V.lastT = -999; refresh(true);
        }
        bHome.onClick = function () { refresh(true); setTime(0); };
        bPk.onClick = function () { jump(-1); };
        bNk.onClick = function () { jump(1); };
        bPf.onClick = function () { refresh(true); if (V.L) setTime(V.ptime - V.comp.frameDuration); };
        bNf.onClick = function () { refresh(true); if (V.L) setTime(V.ptime + V.comp.frameDuration); };
        function parseTime(str) {
            var t = 0, parts = String(str).replace(/,/g, ".").replace(/[^0-9:.]/g, "").split(":");
            if (!parts.length || parts[parts.length - 1] === "") return null;
            for (var i = 0; i < parts.length; i++) { var v = parseFloat(parts[i] || "0"); if (isNaN(v)) return null; t = t * 60 + v; }
            return Math.round(t * 100) / 100;
        }
        tLab.onChanging = function () { V.typing = true; };
        tLab.onChange = function () {
            var typed = tLab.text;
            V.typing = false; refresh(true); if (!V.L) return;
            var t = parseTime(typed);
            if (t === null) { say("Type a time like 12.35 or 0:12.35"); tLab.text = tc(V.ptime); return; }
            setTime(t); say("Jumped to " + tc(V.ptime) + ".");
        };
        bUndo.onClick = function () {
            try { app.executeCommand(16); } catch (e) { say("Use Edit > Undo."); return; }
            V.keySig = "x"; V.lastT = -999; refresh(true); syncLive(true);
        };
        bWA.onClick = function () {
            refresh(true); var comp = V.comp; if (!comp) { say("Open your comp first."); return; }
            try {
                if (V.prevWA && V.prevWA.comp === comp) {
                    comp.workAreaStart = V.prevWA.s; comp.workAreaDuration = V.prevWA.d; V.prevWA = null;
                    bWA.text = "Play 6 s here"; say("Work Area: back to how it was."); return;
                }
                V.prevWA = { comp: comp, s: comp.workAreaStart, d: comp.workAreaDuration };
                var st = Math.max(0, comp.time - 2), du = Math.min(6, comp.duration - st);
                if (du < 1) { st = Math.max(0, comp.duration - 6); du = Math.min(6, comp.duration - st); }
                comp.workAreaDuration = du; comp.workAreaStart = st; comp.workAreaDuration = du;
                bWA.text = "Whole comp";
                say("Work Area = " + tc(st - (V.L ? V.L.startTime : 0)) + " .. " + tc(st + du - (V.L ? V.L.startTime : 0)) + ". Press Space: After Effects prepares these seconds (green line), then plays them smoothly with sound.");
            } catch (e2) { say("Could not set the Work Area."); }
        };
        zoomDD.onChange = function () { setS("zoom", String(zoomDD.selection ? zoomDD.selection.index : 0)); redrawEl(strip); };

        // key list of the open catalogue
        function fillList() {
            var allMode = ddShow.selection && ddShow.selection.index === 1, names = [], rows = [], i;
            if (allMode) { for (var cn in CTL) if (CTL.hasOwnProperty(cn)) names.push(cn); } else names = TABKEYS[V.atab];
            for (i = 0; i < V.keys.length; i++) {
                var k = V.keys[i];
                if (idxOf(names, k.n) < 0) continue;
                if ((k.n.indexOf("elbow") === 0 || k.n.indexOf("wrist") === 0)) {      // one row per rig drag time
                    var last = rows.length ? rows[rows.length - 1] : null;
                    if (last && Math.abs(last.t - k.t) < 0.0005 && last.rig) continue;
                    rows.push({ t: k.t, txt: "Arm moved (rig)", rig: true, n: k.n }); continue;
                }
                rows.push({ t: k.t, txt: NICE[k.n] + " = " + keyText(k.n, k.v).replace(/_/g, " "), n: k.n });
            }
            var sig = (allMode ? "*" : V.atab) + ":" + rows.length + ":" + (rows.length ? rows[rows.length - 1].t + rows[0].txt : "");
            for (i = 0; i < rows.length; i++) sig += "|" + Math.round(rows[i].t * 1000) + rows[i].txt;
            if (sig === V.lbSig) return;
            V.lbSig = sig;
            lb.removeAll(); lb.__rows = [];
            for (i = 0; i < rows.length; i++) {
                var it = lb.add("item", tc(rows[i].t));
                try { it.subItems[0].text = rows[i].txt; } catch (e) {}
                lb.__rows.push({ __t: rows[i].t, __n: rows[i].n, __rig: !!rows[i].rig });      // 1.6.4: list rows by index (list items may not keep extra fields)
                try { it.__t = rows[i].t; it.__n = rows[i].n; it.__rig = !!rows[i].rig; } catch (eI) {}
                if (V.selKey && V.selKey.n === rows[i].n && Math.abs(V.selKey.t - rows[i].t) < 0.0005) { V.lbMute = true; lb.selection = it; V.lbMute = false; }
            }
            if (!rows.length) { var e0 = lb.add("item", "-"); try { e0.subItems[0].text = "no picks yet: click a picture above"; } catch (e1) {} lb.__rows.push({ __t: null }); }
        }
        function lbSel() { var sx = lb.selection; if (!sx) return null; var r = lb.__rows ? lb.__rows[sx.index] : null; return r || sx; }
        lb.onChange = function () {
            if (V.lbMute) return;
            var ls = lbSel();
            if (ls && ls.__t !== null && ls.__t !== undefined) { V.selKey = { n: ls.__n, t: ls.__t }; setTime(ls.__t); }
        };
        function rowNames(it) { return it.__rig ? (it.__n.slice(-1) === "L" ? ["elbowL", "wristL"] : ["elbowR", "wristR"]) : [it.__n]; }
        function moveSel(toT) {
            if (!ok()) return;
            var it = lbSel(); if (!it || it.__t === null || it.__t === undefined) { tell("Click a pick in the list first."); return; }
            var fd = V.comp.frameDuration, t1 = Math.max(0, Math.round((V.L.startTime + toT) / fd) * fd - V.L.startTime);   // snap to the frame grid
            if (Math.abs(t1 - it.__t) < 0.0005) return;
            var nm = rowNames(it), props = []; for (var i = 0; i < nm.length; i++) props.push(CTL[nm[i]]);
            app.beginUndoGroup("Lumo: move pick"); try { moveKeys(props, it.__t, t1); } finally { app.endUndoGroup(); }
            V.selKey = { n: it.__n, t: t1 };
            say(NICE[it.__n] + " moved to " + tc(t1) + " - press Update."); changed();
        }
        bNudL.onClick = function () { var ls = lbSel(); if (ls) moveSel(ls.__t - V.comp.frameDuration); };
        bNudR.onClick = function () { var ls = lbSel(); if (ls) moveSel(ls.__t + V.comp.frameDuration); };
        bMvHere.onClick = function () { refresh(true); if (lb.selection) moveSel(V.ptime); };
        function removeKeysAt(names, t) {
            var n = 0;
            for (var i = 0; i < names.length; i++) {
                var p = prop(CTL[names[i]]); if (!p) continue;
                for (var k = p.numKeys; k >= 1; k--) if (Math.abs(p.keyTime(k) - V.L.startTime - t) <= V.comp.frameDuration / 2) { p.removeKey(k); n++; }
            }
            return n;
        }
        bDel.onClick = function () {
            if (!ok()) return;
            var s = lbSel(); if (!s || s.__t === null || s.__t === undefined) { tell("Click a pick in the list first."); return; }
            app.beginUndoGroup("Lumo: delete pick");
            var names = rowNames(s);
            try { removeKeysAt(names, s.__t); } finally { app.endUndoGroup(); }
            changed();
        };
        bDelHere.onClick = function () {
            if (!ok()) return;
            app.beginUndoGroup("Lumo: delete picks here");
            var n = 0; try { n = removeKeysAt(TABKEYS[V.atab], V.ptime); } finally { app.endUndoGroup(); }
            if (n) changed(); else say("No pick of this catalogue at " + tc(V.ptime) + ".");
        };
        bDelAll.onClick = function () {
            if (!ok()) return;
            if (!confirm("Delete ALL picks of this catalogue?")) return;
            app.beginUndoGroup("Lumo: delete all picks");
            try {
                var names = TABKEYS[V.atab];
                for (var i = 0; i < names.length; i++) {
                    var p = prop(CTL[names[i]]); if (!p) continue;
                    while (p.numKeys) p.removeKey(1);
                    if (ITEMS[names[i]]) p.setValue(1); else if (names[i].indexOf("rig") === 0) p.setValue(0);
                }
            } finally { app.endUndoGroup(); }
            changed();
        };

        // ============================================================ avatar (drawing at the time + hot spots + rig)
        function uiKey(t) {
            if (!V.ui || !V.ui.keys || !V.ui.keys.length) return null;
            var ks = V.ui.keys, lo = 0, hi = ks.length - 1;
            if (t < ks[0][0]) return ks[0];
            while (lo < hi) { var m = Math.ceil((lo + hi) / 2); if (ks[m][0] <= t + 1e-6) lo = m; else hi = m - 1; }
            return ks[lo];
        }
        function handles() {        // {L: {e, w, rig}, R: ...} in 1024 px
            var out = {}, k = V.geo;
            for (var j = 0; j < 2; j++) {
                var s = j ? "R" : "L", rig = false, e = null, w2 = null;
                try { rig = !!V.L && valAt(CTL["rig" + s]) > 0.5; } catch (x) {}
                if (rig) { e = valAt(CTL["elbow" + s]); w2 = valAt(CTL["wrist" + s]); }
                else if (k) { e = j ? k[3] : k[1]; w2 = j ? k[4] : k[2]; }
                if (V.drag && V.drag.s === s && V.drag.p) { if (V.drag.part === "e") e = V.drag.p; else w2 = V.drag.p; }
                out[s] = { e: e, w: w2, rig: rig };
            }
            return out;
        }
        av.onDraw = function () {
            var g = this.graphics, S = AVS, k = S / 1024;
            g.newPath(); g.rectPath(0, 0, S, S); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, [0.16, 0.16, 0.16, 1]));
            if (V.img) { try { g.drawImage(V.img, 0, 0, S, S); } catch (e) { try { g.drawImage(V.img, 0, 0); } catch (e2) {} } }
            if (!V.L) return;
            var hs = handles();
            for (var j = 0; j < 2; j++) {
                var s = j ? "R" : "L", h = hs[s]; if (!h.w) continue;
                var act = V.atab === "hand" + s, col = h.rig ? [1, 0.6, 0.15, 1] : (act ? [1, 0.72, 0.1, 1] : [0.35, 0.8, 1, 0.85]);
                var pen = g.newPen(g.PenType.SOLID_COLOR, col, act ? 3 : 2);
                if (h.rig && h.e) {
                    g.newPath(); g.moveTo(h.e[0] * k, h.e[1] * k); g.lineTo(h.w[0] * k, h.w[1] * k); g.strokePath(pen);
                    g.newPath(); g.ellipsePath(h.e[0] * k - 6, h.e[1] * k - 6, 12, 12);
                    g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, col));
                }
                var r = h.rig ? 8 : 11;
                g.newPath(); g.ellipsePath(h.w[0] * k - r, h.w[1] * k - r, 2 * r, 2 * r);
                if (h.rig) g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, col)); else g.strokePath(pen);
            }
            var hv = V.hover || "", hp = g.newPen(g.PenType.SOLID_COLOR, [1, 1, 1, 0.75], 1);
            if (hv.indexOf("hand") === 0 && hs[hv.charAt(4)] && hs[hv.charAt(4)].w) {
                var hw = hs[hv.charAt(4)].w; g.newPath(); g.ellipsePath(hw[0] * k - 22, hw[1] * k - 22, 44, 44); g.strokePath(hp);
                if (V.atab !== "hand" + hv.charAt(4)) g.drawString(hv.charAt(4) === "L" ? "left hand" : "right hand", hp, Math.max(2, Math.min(S - 70, hw[0] * k - 28)), Math.min(S - 36, hw[1] * k + 24));
            }
            if ((hv === "face" || hv === "eyes") && V.atab !== hv) { g.newPath(); g.rectPath(290 * k, 225 * k, 390 * k, 175 * k); g.strokePath(hp); g.drawString(hv, hp, 292 * k, 225 * k - 15); }
            if (hv === "mouth" && V.atab !== "mouth") { g.newPath(); g.rectPath(385 * k, 410 * k, 200 * k, 110 * k); g.strokePath(hp); g.drawString("mouth", hp, 387 * k, 520 * k + 2); }
            var hl = g.newPen(g.PenType.SOLID_COLOR, [1, 0.72, 0.1, 0.9], 2);
            if (V.atab === "face" || V.atab === "eyes") { g.newPath(); g.rectPath(290 * k, 225 * k, 390 * k, 175 * k); g.strokePath(hl); }
            if (V.atab === "mouth") { g.newPath(); g.rectPath(385 * k, 410 * k, 200 * k, 110 * k); g.strokePath(hl); }
            if (V.pending) {
                var bd = pendingBadges(), by = 4, yel = g.newPen(g.PenType.SOLID_COLOR, [1, 0.8, 0.3, 1], 1);
                if (bd.length) {
                    g.drawString("after Update:", yel, S - 92, by); by += 16;
                    for (var bi = 0; bi < bd.length && bi < 4; bi++) {
                        if (bd[bi].img) {
                            g.newPath(); g.rectPath(S - 50, by, 46, 46); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, [0.1, 0.1, 0.1, 0.85]));
                            try { g.drawImage(bd[bi].img, S - 49, by + 1, 44, 44); } catch (e7) {}
                            g.newPath(); g.rectPath(S - 50, by, 46, 46); g.strokePath(g.newPen(g.PenType.SOLID_COLOR, [1, 0.8, 0.3, 1], 2));
                            by += 50;
                        } else { g.drawString(bd[bi].txt, yel, Math.max(2, S - 8 - 6.5 * bd[bi].txt.length), by); by += 15; }
                    }
                }
                g.newPath(); g.rectPath(0, S - 20, S, 20); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, [0, 0, 0, 0.6]));
                g.drawString("new picks - press Update to see them", yel, 6, S - 17);
            }
        };
        var THUMB = { face: "face_", pose: "pose_", handL: "sideL_", handR: "sideR_", gloveL: "gloveL_", gloveR: "gloveR_", eyes: "eyes_", mset: "mset_" };
        function thumbImg(fname) {
            V.tcache = V.tcache || {};
            if (V.tcache.hasOwnProperty(fname)) return V.tcache[fname];
            var f = img(fname), im = null; try { im = f ? ScriptUI.newImage(f) : null; } catch (e) { im = null; }
            V.tcache[fname] = im; return im;
        }
        function pendingBadges() {            // picks made since the last Update that are active at the cursor
            var out = [], seen = {}, P = V.pend || [];
            for (var i = P.length - 1; i >= 0; i--) {
                var n = P[i].n; if (seen[n] || P[i].t > V.ptime + 0.0005) continue;
                var p = prop(CTL[n]); if (!p) continue;
                var last = -1; for (var k = 1; k <= p.numKeys; k++) { var kt = p.keyTime(k) - V.L.startTime; if (kt <= V.ptime + 0.0005) last = kt; }
                if (Math.abs(last - P[i].t) > 0.0005) continue;
                seen[n] = 1;
                var v = valAt(CTL[n]), txt = NICE[n] + ": " + keyText(n, v).replace(/_/g, " "), im = null;
                if (ITEMS[n] && n !== "emph") {
                    var iv = Math.round(v);
                    if (iv <= 1) im = thumbImg(n === "gloveL" || n === "gloveR" ? "auto_g.png" : (n === "eyes" ? "auto_e.png" : (n === "mset" || n === "mouth" ? "auto_m.png" : "auto.png")));
                    else if (n === "mouth") { var mv = ITEMS.mouth[iv - 2]; im = thumbImg(mv === "closed" ? "mouth_closed.png" : "mouth_" + mv.replace(":", "_") + ".png"); }
                    else if (THUMB[n]) im = thumbImg(THUMB[n] + ITEMS[n][iv - 2] + ".png");
                }
                out.push({ img: im, txt: txt });
            }
            return out;
        }
        function hit(x, y) {
            var k = AVS / 1024, bx = x / k, by = y / k, hs = handles(), best = null, bd = 1e9;
            for (var j = 0; j < 2; j++) {
                var s = j ? "R" : "L", h = hs[s];
                var cand = h.rig ? [["e", h.e], ["w", h.w]] : [["w", h.w]];
                for (var c = 0; c < cand.length; c++) {
                    if (!cand[c][1]) continue;
                    var d = Math.sqrt(Math.pow(cand[c][1][0] - bx, 2) + Math.pow(cand[c][1][1] - by, 2));
                    if (d < bd) { bd = d; best = { s: s, part: cand[c][0], rig: h.rig }; }
                }
            }
            if (best && bd < 70) return best;
            if (bx > 285 && bx < 690 && by > 205 && by < 405) return { zone: V.atab === "face" ? "eyes" : "face" };
            if (bx > 370 && bx < 600 && by >= 405 && by < 540) return { zone: "mouth" };
            if (bx < 512) return { s: "L", part: null, rig: false };
            return { s: "R", part: null, rig: false };
        }
        av.addEventListener("mousedown", function (ev) {
            refresh(true);
            var h = hit(ev.clientX, ev.clientY);
            if (h.s) {
                if (V.atab !== "hand" + h.s) show("hand" + h.s);
                if (h.rig && h.part) V.drag = { s: h.s, part: h.part, p: null, moved: false };
            } else show(h.zone);
        });
        av.addEventListener("mousemove", function (ev) {
            if (!V.drag) {        // hover: light up what a click would open
                if (!V.L) return;
                var hh = hit(ev.clientX, ev.clientY), hk = hh.s ? "hand" + hh.s + (hh.part || "") : hh.zone;
                if (hk !== V.hover) { V.hover = hk; redrawEl(av); }
                return;
            }
            var k = AVS / 1024;
            V.drag.p = [Math.max(8, Math.min(1016, Math.round(ev.clientX / k))), Math.max(8, Math.min(1016, Math.round(ev.clientY / k)))];
            V.drag.moved = true; redrawEl(av);
        });
        function dragEnd() {
            var d = V.drag; V.drag = null;
            if (!d || !d.moved || !d.p || !V.L) { redrawEl(av); return; }
            app.beginUndoGroup("Lumo: move " + (d.part === "e" ? "elbow" : "wrist"));
            try { setKey(CTL[(d.part === "e" ? "elbow" : "wrist") + d.s], d.p); } finally { app.endUndoGroup(); }
            changed();
        }
        av.addEventListener("mouseup", dragEnd);
        av.addEventListener("mouseout", function () { if (V.drag && V.drag.moved) dragEnd(); if (V.hover) { V.hover = null; redrawEl(av); } });

        // ============================================================ timeline strip
        function stripRange() {
            if ((V.scrub || V.kdrag) && V.range) return V.range;
            var D = Math.max(0.5, V.dur || 10), z = [0, 30, 10, 4][zoomDD.selection ? zoomDD.selection.index : 0];
            if (!z || z >= D) return [0, D];
            var a = Math.max(0, Math.min(D - z, V.ptime - z / 2)); return [a, a + z];
        }
        // strip rows (top -> bottom): pick ticks (4 rows) | waveform | face bar | words
        var ROWS = { hand: 0, rig: 0, face: 1, mouth: 2, light: 3 }, ROWC = ["hand", "face", "mouth", "light"];
        var FACECOL = {};
        function faceCol(f) {
            if (FACECOL[f]) return FACECOL[f];
            var i = idxOf(DEF_FACES, f); if (i < 0) i = DEF_FACES.length;
            var h = (i * 0.618034) % 1, s = f === "normal" ? 0.05 : 0.45, v = f === "normal" ? 0.42 : 0.55;
            var k = Math.floor(h * 6), fr = h * 6 - k, p = v * (1 - s), q2 = v * (1 - fr * s), t2 = v * (1 - (1 - fr) * s);
            var rgb = [[v, t2, p], [q2, v, p], [p, v, t2], [p, q2, v], [t2, p, v], [v, p, q2]][k % 6];
            FACECOL[f] = [rgb[0], rgb[1], rgb[2], 1]; return FACECOL[f];
        }
        function tickList() {           // [{t, cat}] one per category and time (what the strip draws and drags)
            var out = [], seen = {}, i;
            for (i = 0; i < V.keys.length; i++) {
                var cat = KCAT[V.keys[i].n] || "hand", id = cat + Math.round(V.keys[i].t * 1000);
                if (!seen[id]) { seen[id] = 1; out.push({ t: V.keys[i].t, cat: cat }); }
            }
            for (i = 0; i < V.lkeys.length; i++) {
                var id2 = "light" + Math.round(V.lkeys[i].t * 1000);
                if (!seen[id2]) { seen[id2] = 1; out.push({ t: V.lkeys[i].t, cat: "light" }); }
            }
            return out;
        }
        function wordAt(t) { var wd = V.ui && V.ui.words ? V.ui.words : []; for (var i = 0; i < wd.length; i++) if (t >= wd[i][0] - 0.02 && t <= wd[i][1] + 0.02) return wd[i][2]; return ""; }
        strip.onDraw = function () {
            var g = this.graphics, W = this.size[0], H = this.size[1];
            g.newPath(); g.rectPath(0, 0, W, H); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, [0.11, 0.11, 0.12, 1]));
            var txt = g.newPen(g.PenType.SOLID_COLOR, [0.75, 0.75, 0.75, 1], 1), dim = g.newPen(g.PenType.SOLID_COLOR, [0.5, 0.5, 0.52, 1], 1);
            if (!V.L) { g.drawString(V.comp ? "No MASCOT in this comp yet - Start tab: choose the voice-over, Build." : "Open your comp.", txt, 8, H / 2 - 8); return; }
            var r = stripRange(), sc = W / Math.max(0.001, r[1] - r[0]), i;
            var yT = 18, yF = H - 32, cy = (yT + yF) / 2, hh = (yF - yT) / 2 - 1;
            // tick lanes background
            g.newPath(); g.rectPath(0, 0, W, 17); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, [0.15, 0.15, 0.16, 1]));
            // waveform (50 values per second)
            var wv = V.ui && V.ui.wave ? V.ui.wave : null;
            if (wv && wv.length) {
                var wp = g.newPen(g.PenType.SOLID_COLOR, [0.32, 0.5, 0.62, 1], 1);
                g.newPath();
                for (var x = 0; x < W; x += 2) {
                    var a0 = Math.floor((r[0] + x / sc) * 50), a1 = Math.max(a0 + 1, Math.floor((r[0] + (x + 2) / sc) * 50)), m = 0;
                    for (var b = a0; b < a1 && b < wv.length; b++) if (b >= 0 && wv[b] > m) m = wv[b];
                    var hv = Math.max(0.5, m / 99 * hh);
                    g.moveTo(x, cy - hv); g.lineTo(x, cy + hv);
                }
                g.strokePath(wp);
            } else {
                g.newPath(); g.moveTo(0, cy); g.lineTo(W, cy); g.strokePath(g.newPen(g.PenType.SOLID_COLOR, [0.3, 0.3, 0.3, 1], 1));
                g.drawString("press Update once to see the voice here", dim, 8, cy - 7);
            }
            // face bar (the rendered result: which face is on screen when)
            var ks = V.ui && V.ui.keys ? V.ui.keys : [];
            for (i = 0; i < ks.length; i++) {
                var f0 = ks[i][0], f1 = i + 1 < ks.length ? ks[i + 1][0] : V.dur, fn = String(ks[i][5]);
                while (i + 1 < ks.length && String(ks[i + 1][5]) === fn) { i++; f1 = i + 1 < ks.length ? ks[i + 1][0] : V.dur; }
                if (f1 < r[0] || f0 > r[1]) continue;
                var x0 = Math.max(0, (f0 - r[0]) * sc), x1 = Math.min(W, (f1 - r[0]) * sc);
                g.newPath(); g.rectPath(x0, yF + 1, Math.max(1, x1 - x0 - 1), 13); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, faceCol(fn)));
                var lab = fn.replace(/_/g, " "), lw = 6 * lab.length; try { lw = g.measureString(lab)[0]; } catch (e0) {}
                if (x1 - x0 > lw + 6) g.drawString(lab, g.newPen(g.PenType.SOLID_COLOR, [0.95, 0.95, 0.95, 1], 1), x0 + 3, yF);
            }
            // spoken words
            var wd = V.ui && V.ui.words ? V.ui.words : [], lastX = -100;
            for (i = 0; i < wd.length; i++) {
                if (wd[i][1] < r[0] || wd[i][0] > r[1]) continue;
                var wx = (wd[i][0] - r[0]) * sc;
                g.newPath(); g.moveTo(wx, H - 16); g.lineTo(wx, H - 13); g.strokePath(dim);
                var tw = 6 * String(wd[i][2]).length; try { tw = g.measureString(String(wd[i][2]))[0]; } catch (e) {}
                if (wx > lastX + 3 && wx + tw < W + 20) { g.drawString(String(wd[i][2]), txt, wx + 1, H - 16); lastX = wx + tw; }
            }
            // picks: one tick per category and time; drag them to move
            var tl = tickList();
            for (i = 0; i < tl.length; i++) {
                var tk = tl[i]; if (tk.t < r[0] - 0.01 || tk.t > r[1] + 0.01) continue;
                if (V.kdrag && V.kdrag.cat === tk.cat && Math.abs(V.kdrag.t0 - tk.t) < 0.0005) continue;
                var kx = (tk.t - r[0]) * sc, col = tk.cat === "light" ? [1, 0.85, 0.25, 1] : (KCOL[tk.cat] || [1, 1, 1, 1]);
                g.newPath(); g.rectPath(kx - 2, 1 + ROWS[tk.cat] * 4, 5, 4); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, col));
            }
            if (V.kdrag) {                       // the tick being dragged + its exact time
                var dx = (V.kdrag.t - r[0]) * sc;
                g.newPath(); g.moveTo(dx, 0); g.lineTo(dx, H); g.strokePath(g.newPen(g.PenType.SOLID_COLOR, [1, 1, 1, 0.8], 1));
                g.newPath(); g.rectPath(dx - 3, ROWS[V.kdrag.cat] * 4, 7, 6); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, [1, 1, 1, 1]));
                g.drawString(tc(V.kdrag.t) + "  (was " + tc(V.kdrag.t0) + ")", txt, Math.min(W - 150, dx + 5), 18);
            }
            // time cursor
            var px = (V.ptime - r[0]) * sc;
            g.newPath(); g.moveTo(px, 0); g.lineTo(px, H); g.strokePath(g.newPen(g.PenType.SOLID_COLOR, [1, 0.3, 0.25, 1], 2));
            // hover readout
            if (V.hoverX !== null && V.hoverX !== undefined && !V.scrub && !V.kdrag) {
                var ht = stripTime(V.hoverX), hw = wordAt(ht), hs = tc(ht) + (hw ? "  \"" + hw + "\"" : "");
                g.newPath(); g.moveTo(V.hoverX, 17); g.lineTo(V.hoverX, H); g.strokePath(g.newPen(g.PenType.SOLID_COLOR, [1, 1, 1, 0.35], 1));
                g.drawString(hs, txt, Math.max(2, Math.min(W - 140, V.hoverX + 5)), 18);
            } else if (!V.kdrag) {
                g.drawString(tc(r[0]), dim, 3, 18); g.drawString(tc(r[1]), dim, W - 52, 18);
            }
        };
        function stripTime(x) {
            var r = stripRange(), W = strip.size[0];
            var t = r[0] + Math.max(0, Math.min(W, x)) / W * (r[1] - r[0]);
            var fps = V.comp ? 1 / V.comp.frameDuration : 30;
            return Math.max(0, Math.min(V.dur, Math.round(t * fps) / fps));
        }
        function scrubTo(x) {
            var t = stripTime(x), W = strip.size[0], r = stripRange(), tl = tickList();
            for (var i = 0; i < tl.length; i++) {        // snap onto a pick mark (within 4 px)
                if (Math.abs((tl[i].t - r[0]) / (r[1] - r[0]) * W - x) <= 4) { t = tl[i].t; break; }
            }
            V.ptime = t; showAt(t); redrawEl(strip); redrawEl(av);
        }
        function tickAt(x, y) {                          // a pick tick under the mouse (top lanes only)
            if (y > 17) return null;
            var r = stripRange(), W = strip.size[0], tl = tickList(), row = Math.max(0, Math.min(3, Math.floor((y - 1) / 4)));
            var best = null, bd = 6;
            for (var i = 0; i < tl.length; i++) {
                if (ROWS[tl[i].cat] !== row) continue;
                var d = Math.abs((tl[i].t - r[0]) / (r[1] - r[0]) * W - x);
                if (d < bd) { bd = d; best = tl[i]; }
            }
            return best;
        }
        strip.addEventListener("mousedown", function (ev) {
            refresh(true); if (!V.L) return;
            V.range = stripRange();
            var tk = tickAt(ev.clientX, ev.clientY);
            if (tk && tk.t > 0.0005) { V.kdrag = { cat: tk.cat, t0: tk.t, t: tk.t, moved: false }; redrawEl(strip); return; }
            V.scrub = true; scrubTo(ev.clientX);
        });
        strip.addEventListener("mousemove", function (ev) {
            if (V.kdrag) { var nt = stripTime(ev.clientX); if (nt !== V.kdrag.t) { V.kdrag.t = nt; V.kdrag.moved = true; redrawEl(strip); } return; }
            if (V.scrub) { scrubTo(ev.clientX); return; }
            V.hoverX = ev.clientX; if (now() - (V.hoverAt || 0) > 40) { V.hoverAt = now(); redrawEl(strip); }
        });
        function scrubEnd() {
            if (V.kdrag) {
                var d = V.kdrag; V.kdrag = null; V.range = null;
                if (d.moved && Math.abs(d.t - d.t0) > 0.0005) moveTick(d.cat, d.t0, Math.max(0, d.t));
                else say("Drag a mark left / right to move that pick in time.");
                redrawEl(strip); return;
            }
            if (!V.scrub) return; V.scrub = false; V.range = null; setTime(V.ptime);
        }
        strip.addEventListener("mouseup", scrubEnd);
        strip.addEventListener("mouseout", function () { scrubEnd(); V.hoverX = null; redrawEl(strip); });
        function propsOfCat(cat) {          // every property a tick of this category stands for
            var out = [], n;
            if (cat === "light") { var L2 = lightProps(); for (n = 0; n < L2.length; n++) out.push(L2[n]); return out; }
            for (n in CTL) if (CTL.hasOwnProperty(n) && (KCAT[n] || "hand") === cat) out.push(CTL[n]);
            return out;
        }
        function moveTick(cat, t0, t1) {
            app.beginUndoGroup("Lumo: move pick");
            try { moveKeys(propsOfCat(cat), t0, t1); } finally { app.endUndoGroup(); }
            say("Moved " + (cat === "light" ? "the light keyframe" : "the pick") + " from " + tc(t0) + " to " + tc(t1) + (cat === "light" ? "." : " - press Update."));
            if (cat === "light") { collectKeys(); redrawEl(strip); } else changed();
        }
        function moveKeys(names, t0, t1) {          // move the keys at voice time t0 (+- half a frame) to t1, keeping value + hold
            var moved = 0, half = V.comp.frameDuration / 2, T0 = V.L.startTime + t0, T1 = V.L.startTime + t1;
            {
                for (var i = 0; i < names.length; i++) {
                    var p = prop(names[i]); if (!p) continue;
                    for (var k = p.numKeys; k >= 1; k--) {
                        if (Math.abs(p.keyTime(k) - T0) > half) continue;
                        var v = p.keyValue(k), hold = false;
                        try { hold = p.keyOutInterpolationType(k) === KeyframeInterpolationType.HOLD; } catch (e) {}
                        p.removeKey(k);
                        var nk = p.addKey(T1); p.setValueAtKey(nk, v);
                        if (hold) try { p.setInterpolationTypeAtKey(nk, KeyframeInterpolationType.HOLD); } catch (e2) {}
                        moved++;
                    }
                }
            }
            return moved;
        }

        // ============================================================ light pad (sun around the character)
        var PADR = 1600;                       // the pad shows 1600 x 1600 layer px around the character
        function lightMode() { var v = valAt("Light Mode"); return v !== null && Math.round(v) === 2 ? "manual" : "auto"; }
        pad.onDraw = function () {
            var g = this.graphics, P = this.size[0], c = P / 2;
            g.newPath(); g.rectPath(0, 0, P, P); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, [0.12, 0.12, 0.13, 1]));
            var k = P / PADR, cs = 1024 * k;
            if (V.img) { try { g.drawImage(V.img, c - 512 * k, c - 520 * k, cs, cs); } catch (e) {} }
            else { g.newPath(); g.ellipsePath(c - 30, c - 40, 60, 80); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, [0.8, 0.4, 0.2, 1])); }
            if (!V.L) return;
            var sun;
            if (lightMode() === "manual") {
                var mp = valAt("Manual Light Position") || [150, 0];
                sun = [c + (mp[0] - 512) * k, c + (mp[1] - 520) * k];
            } else {
                var ring = P / 2 - 12, a = (valAt("Light Direction Offset") || 0) * Math.PI / 180;
                g.newPath(); g.ellipsePath(c - ring, c - ring, 2 * ring, 2 * ring);
                g.strokePath(g.newPen(g.PenType.SOLID_COLOR, [0.45, 0.45, 0.45, 1], 1));
                sun = [c + Math.sin(a) * ring, c - Math.cos(a) * ring];
            }
            if (V.det && Math.abs(V.det.t - V.ptime) < 0.0005) {          // the light the mascot really gets now
                var dd = V.det, dl = Math.sqrt(dd.x * dd.x + dd.y * dd.y), rr = P / 2 - 12;
                if (dl > 0.02) {
                    var gx = c + dd.x / dl * rr * Math.min(1, 0.45 + dl), gy = c - dd.y / dl * rr * Math.min(1, 0.45 + dl), gr = 4 + Math.min(8, dd.i * 7);
                    var dc = [Math.min(1, dd.col[0]), Math.min(1, dd.col[1]), Math.min(1, dd.col[2]), 1];
                    g.newPath(); g.moveTo(gx, gy); g.lineTo(c, c); g.strokePath(g.newPen(g.PenType.SOLID_COLOR, [dc[0], dc[1], dc[2], 0.5], 1));
                    g.newPath(); g.ellipsePath(gx - gr, gy - gr, 2 * gr, 2 * gr); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, dc));
                    g.strokePath(g.newPen(g.PenType.SOLID_COLOR, [1, 1, 1, 0.9], 1));
                }
            }
            if (V.padDrag && V.padP) sun = V.padP;
            g.newPath(); g.moveTo(sun[0], sun[1]); g.lineTo(c, c); g.strokePath(g.newPen(g.PenType.SOLID_COLOR, [1, 0.85, 0.3, 0.6], 1));
            g.newPath(); g.ellipsePath(sun[0] - 9, sun[1] - 9, 18, 18); g.fillPath(g.newBrush(g.BrushType.SOLID_COLOR, [1, 0.85, 0.25, 1]));
        };
        function padValue(x, y) {
            var P = pad.size[0], c = P / 2, k = P / PADR;
            if (lightMode() === "manual") return { eff: "Manual Light Position", v: [Math.round(512 + (x - c) / k), Math.round(520 + (y - c) / k)] };
            var a = Math.atan2(x - c, -(y - c)) * 180 / Math.PI;
            return { eff: "Light Direction Offset", v: Math.round(a) };
        }
        function padSnap(x, y) {             // where to draw the sun while dragging
            var P = pad.size[0], c = P / 2;
            if (lightMode() === "manual") return [Math.max(0, Math.min(P, x)), Math.max(0, Math.min(P, y))];
            var ring = P / 2 - 12, a = Math.atan2(x - c, -(y - c));
            return [c + Math.sin(a) * ring, c - Math.cos(a) * ring];
        }
        pad.addEventListener("mousedown", function (ev) {
            if (!liveOk()) return;
            V.padDrag = true; V.padP = padSnap(ev.clientX, ev.clientY); var pv = padValue(ev.clientX, ev.clientY);
            setLive(pv.eff, pv.v, false); updatePadLab(); redrawEl(pad);
        });
        pad.addEventListener("mousemove", function (ev) {
            if (!V.padDrag) return;
            V.padP = padSnap(ev.clientX, ev.clientY); redrawEl(pad);
            if (now() - V.lastSet > 150) { V.lastSet = now(); var pv = padValue(ev.clientX, ev.clientY); setLive(pv.eff, pv.v, false); updatePadLab(pv); }
        });
        function padEnd(ev) {
            if (!V.padDrag) return; V.padDrag = false;
            if (ev && ev.clientX !== undefined) { var pv = padValue(ev.clientX, ev.clientY); setLive(pv.eff, pv.v, true); }
            V.padP = null; updatePadLab(); redrawEl(pad);
        }
        pad.addEventListener("mouseup", padEnd);
        pad.addEventListener("mouseout", function () { padEnd(null); });
        function updatePadLab(pv) {
            if (!V.L) { padLab.text = ""; return; }
            if (lightMode() === "manual") {
                var mp = pv && pv.eff === "Manual Light Position" ? pv.v : (valAt("Manual Light Position") || [0, 0]);
                padLab.text = "Your light is at " + Math.round(mp[0]) + ", " + Math.round(mp[1]) + " (drag the sun).";
            } else {
                var a = pv && pv.eff === "Light Direction Offset" ? pv.v : Math.round(valAt("Light Direction Offset") || 0);
                padLab.text = a === 0 ? "Light exactly as the video says (drag the sun to turn it)." : "Automatic light turned by " + (a > 0 ? "+" : "") + a + "\u00b0 (top = no change).";
            }
        }
        rbAuto.onClick = function () { if (setLive("Light Mode", 1, true)) { updatePadLab(); redrawEl(pad); } };
        rbMan.onClick = function () { if (setLive("Light Mode", 2, true)) { updatePadLab(); redrawEl(pad); } };
        function applyPreset(p) {
            if (!liveOk()) return;
            app.beginUndoGroup("Lumo: light preset " + p[0]);
            try {
                for (var n in LIGHT_DEF) if (LIGHT_DEF.hasOwnProperty(n)) {
                    var v = p[1].hasOwnProperty(n) ? p[1][n] : lightDef(n), pr2 = prop(n); if (!pr2) continue;
                    if (p[1].hasOwnProperty(n) && curStyle() === "photo" && STYLE_REL[n]) v = Math.round(lightDef(n) * p[1][n] / LIGHT_DEF[n]);
                    if (pr2.numKeys > 0 || cbKeyL.value) pr2.setValueAtTime(V.comp.time, v); else pr2.setValue(v);
                }
            } finally { app.endUndoGroup(); }
            say("Light preset: " + p[0] + ". Fine-tune with the sliders."); syncLive(true);
        }
        bResetL.onClick = function () {
            if (!liveOk()) return;
            if (!confirm("Reset every light slider to its default (keyframes of the light are removed)?")) return;
            resetLight();
        };
        function resetLight() {              // 1.8: also used by the Studio app
            app.beginUndoGroup("Lumo: reset light");
            try {
                var all = LIGHT_MAIN.concat(LIGHT_MAN), defs = { "Manual Intensity %": 80, "Auto <-> Manual %": 0 };
                for (var i = 0; i < all.length; i++) {
                    var p = prop(all[i][0]); if (!p) continue;
                    while (p.numKeys) p.removeKey(1);
                    p.setValue(LIGHT_DEF.hasOwnProperty(all[i][0]) ? lightDef(all[i][0]) : defs[all[i][0]]);
                }
                var o = prop("Light Direction Offset"); if (o) { while (o.numKeys) o.removeKey(1); o.setValue(0); }
                var lm = prop("Light Mode"); if (lm) { while (lm.numKeys) lm.removeKey(1); lm.setValue(1); }
            } finally { app.endUndoGroup(); }
            syncLive(true);
        };
        // background layer list
        function fillBg() {
            if (!V.comp) return;
            var names = ["Everything under the mascot (normal)"], idx = [0], sel = 0, i;
            var useP = prop("Use chosen Background Layer"), bgP = prop("Background Layer");
            var cur = (useP && useP.value > 0.5 && bgP) ? bgP.value : 0;
            for (i = 1; i <= V.comp.numLayers; i++) {
                var L = V.comp.layer(i); if (tagged(L) || String(L.name).indexOf("MASCOT") === 0) continue;
                try { if (!L.hasVideo) continue; } catch (e) { continue; }
                names.push(i + ". " + L.name); idx.push(i); if (i === cur) sel = idx.length - 1;
            }
            if (now() - (ddBg.__userAt || 0) < 2000) return;   // just picked: leave the list alone (After Effects 25+ crash)
            var sig = names.join("|");
            if (sig === ddBg.__sig) {
                if (ddBg.selection && ddBg.selection.index !== sel) { ddBg.__busy = true; try { ddBg.selection = sel; } catch (eS) {} ddBg.__busy = false; }
                return;
            }
            ddBg.__sig = sig; ddBg.__busy = true; ddBg.removeAll();
            ddBg.__idx = idx;
            for (i = 0; i < names.length; i++) { var it = ddBg.add("item", names[i]); try { it.__i = idx[i]; } catch (eI) {} }
            ddBg.selection = sel; ddBg.__busy = false;
        }
        ddBg.onChange = function () {
            if (ddBg.__busy || !ddBg.selection || !liveOk()) return;
            var i = ddBg.__idx ? ddBg.__idx[ddBg.selection.index] : ddBg.selection.__i;
            ddBg.__userAt = now();
            // 1.6.5: the project is changed a moment AFTER the menu closed (changing it inside the menu event
            // could crash After Effects 25+), and the light read-out is refreshed after that
            later(function () {
                if (!V.L) return;
                var useP = prop("Use chosen Background Layer"), bgP = prop("Background Layer");
                app.beginUndoGroup("Lumo: light source layer");
                try { if (useP) useP.setValue(i ? 1 : 0); if (bgP && i) bgP.setValue(i); }
                catch (eB) { reportErr("light source layer", eB); }
                finally { app.endUndoGroup(); }
                V.det = null; V.detSlow = false;
                say(i ? "Light is read only from layer " + i + "." : "Light is read from everything under the mascot.");
            });
        };
        function detectLight() {              // reads the solver's result at the cursor (expression value, may take a moment)
            if (!V.L) return;
            var S = solverOf(V.L); if (!S) { detLab.text = ""; return; }
            if (V.detSlow && !arguments[0]) { V.det = null; setT(detLab, "Light read-out paused (slow footage) - click 'Read light here' to update it."); return; }
            var tD = now();
            try {
                var par0 = S.property("ADBE Effect Parade");
                for (var ie = 1; ie <= par0.numProperties; ie++) {
                    var xe = ""; try { xe = par0.property(ie).property(1).expressionError; } catch (eE) {}
                    if (xe) { reportErr("auto light expression '" + par0.property(ie).name + "'", new Error(xe)); break; }
                }
                var raw = par0.property("Raw Light [x, y, strength]").property(1).valueAtTime(V.ptime, false);
                var pr = S.property("ADBE Effect Parade").property("Probe [x, y, intensity]").property(1).valueAtTime(V.ptime, false);
                var it = S.property("ADBE Effect Parade").property("Intensity").property(1).valueAtTime(V.ptime, false);
                var lc = S.property("ADBE Effect Parade").property("Light Color").property(1).valueAtTime(V.ptime, false);
                V.det = { t: V.ptime, x: pr[0], y: pr[1], i: it, col: lc };
                var h = pr[0] > 0.3 ? "right" : (pr[0] < -0.3 ? "left" : ""), u = pr[1] > 0.3 ? "top" : (pr[1] < -0.3 ? "below" : "");
                var dir = (u + (u && h ? "-" : "") + h) || "the front";
                detLab.text = (raw && raw[2] < 0 && lightMode() !== "manual") ?
                    "No video found UNDER the MASCOT layer here: put the video below MASCOT in the timeline (or choose it in 'Light from')." :
                    "Light on the mascot now: from " + dir + ", strength " + Math.round(it * 100) + "% (coloured dot).";
            } catch (e) { V.det = null; detLab.text = ""; logMsg("light read-out: " + errText(e)); }
            var dD = now() - tD; if (dD > 1200 && !isBaked()) { V.detSlow = true; logMsg("light read-out slow: " + dD + " ms - auto read-out paused"); }
            redrawEl(pad);
        }
        function isBaked() { var S = V.L ? solverOf(V.L) : null; try { return !!(S && S.comment && S.comment.indexOf("#") >= 0); } catch (e) { return false; } }
        bBake.onClick = function () {
            if (!liveOk()) return;
            say("Baking the light, frame by frame... (After Effects is busy for a moment)"); relayout();
            app.beginUndoGroup("Lumo bake light"); var r = bakeLight(V.L, true); app.endUndoGroup();
            say(r ? "Light baked: playback is fast now. Sliders stay live." : ""); syncLive(true);
        };
        bUnbake.onClick = function () {
            if (!liveOk()) return;
            app.beginUndoGroup("Lumo unbake light"); bakeLight(V.L, false); app.endUndoGroup();
            say("The light follows the video live again."); syncLive(true);
        };

        // sliders <- layer values (also after Ctrl+Z / manual edits)
        function syncLive(force) {
            if (!V.L) return;
            if (!V.sliding) for (var i = 0; i < SL.length; i++) {
                var v = valAt(SL[i].eff); if (v === null || v instanceof Array) continue;
                if (force || Math.abs(v - SL[i].s.value) > 1e-4 || SL[i].e.text === "") {
                    SL[i].s.value = Math.max(SL[i].s.minvalue, Math.min(SL[i].s.maxvalue, v)); SL[i].e.text = fmt(v);
                }
            }
            var man = lightMode() === "manual"; rbMan.value = man; rbAuto.value = !man;
            var c1 = valAt("Manual Light Color"), c2 = valAt("Manual Ambient Color");
            if (c1 && String(c1) !== String(swL.__col)) { swL.__col = c1; redrawEl(swL); }
            if (c2 && String(c2) !== String(swA.__col)) { swA.__col = c2; redrawEl(swA); }
            var bk = isBaked();
            setT(bakeLab, bk ? "Baked: fast playback. (Changed the video under the mascot? press 'Live light again'.)" : "Live: the light follows the video every frame (slower preview).");
            if (!V.padDrag) { updatePadLab(); redrawEl(pad); }
            fillBg();
            syncPlace();
        }

        // ============================================================ character placement
        function tr() { return V.L.property("ADBE Transform Group"); }
        function syncPlace() {
            if (!V.L) return;
            try {
                var s = tr().property("ADBE Scale").value, sc = Math.abs(s[1]);
                if (!V.sizing) { sSize.value = Math.max(10, Math.min(200, sc)); eSize.text = fmt(sc); }
                szLab.text = "\u2248 " + Math.round((BODY.y1 - BODY.y0) * sc / 100) + " px tall";
                cbFlip.value = s[0] < 0;
                var df = prop("Default Face"), dh = prop("Default Hand");
                if (df) { var a = Math.round(df.value) - 1; if (!ddDF.selection || ddDF.selection.index !== a) { ddDF.__busy = true; ddDF.selection = a; ddDF.__busy = false; } }
                if (dh) { var b = Math.round(dh.value) - 1; if (!ddDH.selection || ddDH.selection.index !== b) { ddDH.__busy = true; ddDH.selection = b; ddDH.__busy = false; } }
            } catch (e) {}
        }
        function setScale(v, isFinal) {
            if (!liveOk()) return;
            var p = tr().property("ADBE Scale"), s = p.value, fl = s[0] < 0 ? -1 : 1;
            if (isFinal) app.beginUndoGroup("Lumo: size");
            try { if (p.numKeys > 0) p.setValueAtTime(V.comp.time, [fl * v, v]); else p.setValue([fl * v, v]); } finally { if (isFinal) app.endUndoGroup(); }
            szLab.text = "\u2248 " + Math.round((BODY.y1 - BODY.y0) * v / 100) + " px tall";
        }
        sSize.onChanging = function () { V.sizing = true; eSize.text = fmt(sSize.value); if (now() - V.lastSet > 120) { V.lastSet = now(); setScale(sSize.value, false); } };
        sSize.onChange = function () { setScale(sSize.value, true); V.sizing = false; };
        eSize.onChange = function () { var v = parseFloat(eSize.text); if (!isNaN(v) && v > 0) { sSize.value = Math.min(200, v); setScale(v, true); } };
        cbFlip.onClick = function () {
            if (!liveOk()) return;
            var p = tr().property("ADBE Scale"), s = p.value, ax = Math.abs(s[0]);
            app.beginUndoGroup("Lumo: mirror");
            try { p.setValue([cbFlip.value ? -ax : ax, s[1]]); } finally { app.endUndoGroup(); }
        };
        function place(where) {
            if (!liveOk()) return;
            var s = tr().property("ADBE Scale").value, k = Math.abs(s[1]) / 100, fl = s[0] < 0;
            var m = parseFloat(eMargin.text); if (isNaN(m)) m = 40;
            var left = (fl ? BODY.x1 - BODY.ax : BODY.ax - BODY.x0) * k, right = (fl ? BODY.ax - BODY.x0 : BODY.x1 - BODY.ax) * k;
            var Wc = V.comp.width, Hc = V.comp.height, x, y = Hc - m + (BODY.ay - BODY.y1) * k;
            if (where === "bl") x = m + left;
            else if (where === "br") x = Wc - m - right;
            else x = Wc / 2 + (left - right) / 2;
            if (where === "c") y = Hc / 2 + (BODY.ay - (BODY.y0 + BODY.y1) / 2) * k;
            var p = tr().property("ADBE Position");
            app.beginUndoGroup("Lumo: place");
            try { if (p.numKeys > 0) p.setValueAtTime(V.comp.time, [x, y]); else p.setValue([x, y]); } finally { app.endUndoGroup(); }
            say("Placed. Fine-tune by dragging the MASCOT layer in the viewer.");
        }
        ddDF.onChange = function () {
            if (ddDF.__busy || !ddDF.selection || !liveOk()) return;
            var p = prop("Default Face"); if (!p) return;
            app.beginUndoGroup("Lumo: default face"); try { p.setValue(ddDF.selection.index + 1); } finally { app.endUndoGroup(); }
            changed();
        };
        ddDH.onChange = function () {
            if (ddDH.__busy || !ddDH.selection || !liveOk()) return;
            var p = prop("Default Hand"); if (!p) return;
            app.beginUndoGroup("Lumo: default hands"); try { p.setValue(ddDH.selection.index + 1); } finally { app.endUndoGroup(); }
            changed();
        };
        function special(kind, dir) {
            refresh(true); if (!V.L) { tell("Build the mascot first."); return; }
            app.beginUndoGroup("Lumo special"); try { addSpecialMarker(kind, dir); } finally { app.endUndoGroup(); }
            say(kind === "moment" ? "Cartoon moment added at " + tc(V.ptime) + " - press Update to see it." :
                kind === "wipe" ? "Wipe added at " + tc(V.ptime) + " (a marker on the voice layer)." : "Camera close-up added at " + tc(V.ptime) + ".");
        }
        bSp.onClick = function () { var k = ddSp.selection ? ddSp.selection.index : 0; special("moment", SPECIALS[k][0]); };
        bCam.onClick = function () { special("camfix"); };
        bWr.onClick = function () { special("wipe", "right"); };
        bWl.onClick = function () { special("wipe", "left"); };

        // ============================================================ build / update
        function opts(voice) {
            return { lip: parseFloat(eLip.text) || 0, blink: isNaN(parseFloat(eBlink.text)) ? 1 : parseFloat(eBlink.text),
                     trans: parseFloat(eTrans.text) || 0.25, exg: parseFloat(eExg.text) || 1,
                     script: vRead("script", voice), timeline: vRead("timeline", voice),
                     voices: vRead("voices", voice), presence: vRead("presence", voice) || "always", lumoSpk: vRead("lumospk", voice),
                     workers: Math.max(1, Math.min(4, parseInt(getS("workers", "2"), 10) || 2)),
                     style: styleFor(voice) };
        }
        function chosenVoice(comp) {
            if (ddVoice.selection) { try { var dl = ddVoice.__layers ? ddVoice.__layers[ddVoice.selection.index] : ddVoice.selection.__L; if (dl && dl.containingComp === comp) return dl; } catch (e) {} }
            var sel = comp.selectedLayers, i;
            for (i = 0; i < sel.length; i++) if (sel[i].hasAudio && sel[i].source && sel[i].source.file && !tagged(sel[i])) return sel[i];
            var M = findMascot(comp); if (M) { var vv = voiceForMascot(comp, M); if (vv) return vv; }
            var al = audioLayers(comp); return al.length ? al[0] : null;
        }
        // Build / Update: starts Python in the background and returns at once; pollJob() (panel timer) imports the result
        var JOB = null;
        function runBuild(isUpdate, after, o2) {          // o2 (1.10.3, from the app): {quiet: no message boxes, yes: answer to the question}
            o2 = o2 || {};
            if (JOB) {
                if (isUpdate) { JOB.again = true; say("Still working - your newest picks are rendered right after this run."); }
                else tell("Trilomo Lumo is still working on the last build/update (see the bar at the bottom).\nWait a moment or press Stop.");
                return false;
            }
            var comp = app.project.activeItem;
            if (!(comp instanceof CompItem)) { tell("Open your comp first (double-click it in the Project panel)."); return false; }
            var v = (isUpdate && V.L && V.voice && V.comp === comp) ? V.voice : chosenVoice(comp);
            if (!isUpdate && v && V.L && V.comp === comp && V.voice && V.voice.source && v.source && V.voice.source.id !== v.source.id) {
                if (mascotLayerFor(comp, v)) { /* this voice has its own mascot: rebuild that one */ }
                else if (o2.quiet ? !!o2.yes : confirm("The MASCOT speaks '" + V.voice.name + "' now.\n\nSwitch it to '" + v.name + "'?\n(Your picks stay. The lip-sync is made new from this voice.)")) {
                    V.L.comment = TAG + ":" + v.source.id + ";";
                    V.voice = null; V.L = null;
                } else return false;
            }
            if (!v) { tell("There is no voice-over in this comp.\nImport the audio file and drag it into the comp, then press Build."); tp.selection = tStart.__tab; return false; }
            if (!new File(toolDir() + "\\lumo_app.py").exists) { tell("Choose the Trilomo lumo folder first (Start tab, step 1)."); tp.selection = tStart.__tab; return false; }
            var o = opts(v);
            if (o.script && !new File(o.script).exists) o.script = "";
            var job = startBuild(comp, v, toolDir(), o);
            if (!job) { say("Failed - see the message."); return false; }
            job.isUpdate = !!isUpdate; job.after = after || null; job.pendAt = V.pending; job.quiet = !!(o2.quiet || QUIET > 0);
            JOB = job;
            jobBar.value = 0; jobLab.text = "starting..."; jobUI(true);
            say((isUpdate ? "Updating" : "Building") + " '" + v.name + "'" + (o.script ? " with the script " + shortName(o.script) : (isUpdate ? "" : " (no script: listening to the voice)")) +
                " in the background - you can keep working.");
            relayout();
            return true;
        }
        function pollJob() {
            if (!JOB) return;
            var job = JOB, st = pollPython(job);
            if (st === "run") {
                var pv = Math.round(job.p * 100); if (jobBar.value !== pv) jobBar.value = pv;
                var sec = Math.round((new Date().getTime() - job.t0) / 1000);
                setT(jobLab, (job.stopping ? "stopping... " : Math.round(job.p * 100) + " %  ") + sec + " s  " + String(job.msg || "").slice(0, 60));
                return;
            }
            JOB = null; jobUI(false); relayout();
            if (job.quiet) QUIET++;                      // 1.10.3: started from the app -> its messages go to the app
            try { pollJobEnd(job, st); } finally { if (job.quiet) QUIET = Math.max(0, QUIET - 1); }
        }
        function pollJobEnd(job, st) {
            if (st === "error") {
                if (/you pressed Stop/.test(job.err)) say("Stopped. The drawings made so far are kept - press Update to continue.");
                else { say("Failed - see the message."); tell("Lumo: Python failed.\n\n" + String(job.err).slice(0, 1500)); }
                return;
            }
            var r = null;
            try {
                finishPython(job);
                r = importBuild(job, job.isUpdate);
            } catch (e) {
                say("Failed - see the message.");
                tell("Lumo: the drawings are ready, but bringing them into After Effects failed:\n\n" + e.toString() + (e.line ? " (line " + e.line + ")" : ""));
                return;
            }
            var secs = Math.round((new Date().getTime() - job.t0) / 1000);
            say("Done in " + secs + " s: " + r.map.nc + " drawings" + (LIPREP.ph >= 0 ? ", lip-sync: " + LIPREP.ph + " speech sounds, " + LIPREP.mk + " mouth changes" : "") +
                (job.isUpdate ? "." : ". Click the character in the Animate tab."));
            V.pending = Math.max(0, V.pending - job.pendAt);         // picks made while it ran stay pending
            if (!V.pending) V.pend = [];
            bUp.text = V.pending ? "Update (" + V.pending + ")" : "Update";
            V.stamp = -1; V.imgIdx = -2; V.L = null; V.map = null;
            refresh(true);
            if (job.after) { try { job.after(); } catch (e2) {} }
            if (job.again || (cbAuto.value && V.pending > 0)) runBuild(true, null, { quiet: job.quiet });
        }
        bBuild.onClick = function () { runBuild(false, function () { tp.selection = tAnim.__tab; refresh(true); }); };
        bStop.onClick = function () { if (JOB) { stopPython(JOB); JOB.again = false; JOB.stopping = true; jobLab.text = "stopping..."; } };
        bGo.onClick = function () { tp.selection = tAnim.__tab; refresh(true); };
        s1b.onClick = function () { var f = Folder.selectDialog("The Trilomo lumo folder (TrilomoStudio\\lumo)"); if (f) { setS("tool", f.fsName); syncPaths(); refresh(true); } };
        bSmooth.onClick = function () {
            var comp = app.project.activeItem; if (!(comp instanceof CompItem)) return;
            var f = comp.resolutionFactor[0], nf = f === 1 ? 2 : (f === 2 ? 4 : 1);
            comp.resolutionFactor = [nf, nf];
            bSmooth.text = "Preview: " + (nf === 1 ? "Full" : (nf === 2 ? "Half" : "Quarter"));
            say(nf === 1 ? "Preview at full quality." : "Preview at lower quality = smoother playback and normal-speed audio. Render is always full quality." +
                (isBaked() ? "" : " Even faster: Light tab > Bake light."));
        };
        bOpenD.onClick = function () { var d = V.data || getS("lastData", ""); if (d) new Folder(d).execute(); else tell("Build the mascot first."); };
        bReAll.onClick = function () {
            var d = V.data || getS("lastData", ""); if (!d) { tell("Build the mascot first."); return; }
            if (!confirm("Delete the rendered drawings of this mascot? The next Update renders everything again (a few minutes).")) return;
            var st = new File(d + "\\states.json"); if (st.exists) st.remove();
            say("Cleared. Press Update.");
        };
        bGuide.onClick = function () { var f = new File(toolDir() + "\\README_LUMO_fa.md"); if (f.exists) f.execute(); else tell("Guide not found in the tool folder."); };

        // ============================================================ refresh (follows the comp / time / layer)
        function showAt(t) {               // avatar drawing for voice-time t (from the thumbnails)
            var key = uiKey(t); V.geo = key;
            var idx = -1;
            if (V.map && V.map.c && V.map.c.length) {
                var fr = Math.floor(t * V.map.fps + 0.001);
                fr = Math.max(0, Math.min(V.map.c.length - 1, fr));
                idx = V.map.c[fr];
            }
            if (idx !== V.imgIdx) {
                V.imgIdx = idx;
                var tf = idx >= 0 ? new File(V.data + "\\thumbs\\c_" + pad5(idx + 1) + ".png") : null;
                if (!tf || !tf.exists) tf = avatarImg();
                try { V.img = tf ? ScriptUI.newImage(tf) : null; } catch (e3) { V.img = null; }
            }
            if (!V.typing) setT(tLab, tc(t));
            setT(stat, tc(t) + (key ? "   face: " + String(key[5]).replace(/_/g, " ") + (key[6] ? "  (eyes " + key[6] + ")" : "") +
                "\nhands: " + String(key[8]).replace(/^mix\|/, "").replace(/\|/g, "  ") + "\nmouth: " + key[7] : "\n(press Update to see the character here)"));
        }
        function updateNow() {
            if (!V.L) { nowLab.text = ""; return; }
            var parts = [], names = TABKEYS[V.atab];
            for (var i = 0; i < names.length; i++) {
                var n = names[i]; if (!ITEMS[n] && n.indexOf("rig") !== 0) continue;
                var v = valAt(CTL[n]); if (v === null) continue;
                parts.push(NICE[n] + ": " + keyText(n, v).replace(/_/g, " "));
            }
            setT(nowLab, "Here: " + parts.join("   "));
            if (V.atab === "face" || V.atab === "eyes") syncFaceExtras();
        }
        function healthLines(td, okT, okP) {      // ok / x checklist (cheap: file checks + one preference)
            var L = [], okM = okT && new File(td + "\\models\\torch\\hub\\checkpoints\\wav2vec2_fairseq_base_ls960_asr_ls960.pth").exists, okW = true, okS = !!app.project.file;
            okW = WR.ok;
            L.push((okP ? "\u2713 " : "x ") + (okP ? "Python tool installed" : "Python missing - run INSTALL.bat in the tool folder"));
            L.push((okM ? "\u2713 " : "x ") + (okM ? "Speech model installed" : "Speech model missing - run INSTALL.bat again (or put the 4 model parts in the 'models' folder)"));
            L.push((okW ? "\u2713 " : "x ") + (okW ? "After Effects may write files" : "Edit > Preferences > Scripting & Expressions: tick 'Allow Scripts to Write Files...'"));
            L.push((okS ? "\u2713 " : "x ") + (okS ? "Project saved (data is kept next to it)" : "Save the project (File > Save) - then the mascot data is kept next to it"));
            return { text: L.join("\n"), ok: okP && okM && okW };
        }
        function updateStart(comp) {
            var td = toolDir(), okT = td && new File(td + "\\lumo_app.py").exists, okP = okT && new File(lumoPy(td)).exists;
            if (okT && (!V.hcAt || now() - V.hcAt > 5000)) { V.hcAt = now(); var hl = healthLines(td, okT, okP); setT(hc, hl.text); V.hcOk = hl.ok; }
            if (!okT) { setT(hc, ""); V.hcOk = false; }
            setMark(s1, okT && okP && V.hcOk);
            setT(s1t, !okT ? "Choose the Trilomo lumo folder (TrilomoStudio\\lumo)." : (okP ? td : "Folder found, but the Lumo engine is not installed: Trilomo > Settings > Lumo."));
            setVis(s1b, !(okT && okP));
            var al = comp ? audioLayers(comp) : [], sig = "";
            for (var i = 0; i < al.length; i++) sig += al[i].index + al[i].name + "|";
            if (sig !== ddVoice.__sig) {
                ddVoice.__sig = sig; var keep = ddVoice.selection ? ddVoice.selection.text : (V.voice ? V.voice.index + ". " + V.voice.name : "");
                V.ddMute = true; ddVoice.removeAll(); var sel = 0;
                ddVoice.__layers = al;
                for (i = 0; i < al.length; i++) { var it = ddVoice.add("item", al[i].index + ". " + al[i].name); try { it.__L = al[i]; } catch (eI) {} if (it.text === keep) sel = i; }
                if (al.length) ddVoice.selection = sel;
                V.ddMute = false; syncPaths();
            }
            setMark(s2, al.length > 0);
            setT(s2t, !comp ? "Open your comp first." : (al.length ? "This layer will be the voice of the mascot." : "No audio in this comp: import the voice-over and drag it into the comp."));
            setMark(s3, !!V.L);
            setT(bBuild, V.L ? "Rebuild / Update" : "Build mascot");
            setT(s3t, V.L ? "MASCOT is ready in this comp." : "First time: about 1-2 minutes per 20 s of voice. A minimised window shows the progress.");
            setMark(s4, V.keys.length > 0);
        }
        function refresh(force) {
            var comp = app.project.activeItem;
            if (!(comp instanceof CompItem)) {
                if (V.comp !== null || force) { V.comp = null; V.L = null; redrawEl(strip); updateStart(null); }
                return;
            }
            var L = V.L;
            try { if (!L || L.containingComp !== comp || !tagged(L)) L = null; } catch (e) { L = null; }
            if (force || !L) L = findMascot(comp);
            if (L !== V.L || comp !== V.comp) { V.voice = null; V.data = ""; V.stamp = -1; V.imgIdx = -2; V.map = null; V.ui = null; V.keySig = ""; V.lbSig = ""; }
            V.comp = comp; V.L = L;
            V.tick++;
            // 1.4.4: MASCOT made by an older version -> its dropdowns lost their names (After Effects bug): repair once
            if (L && L !== V.lightFixed) {                  // 1.6.5: repair the auto light of mascots made by 1.4.6 - 1.6.4
                V.lightFixed = L;
                try {
                    var nf = 0; app.beginUndoGroup("Lumo: repair auto light");
                    try { nf = fixLightRig(L); } finally { app.endUndoGroup(); }
                    if (nf) { logMsg("auto light repaired (" + nf + " expressions)"); say("Repaired the automatic light of this MASCOT (it could not read the video before)."); }
                } catch (eLF) { reportErr("repair auto light", eLF); }
            }
            if (L && !eff(L, "Face override") && !V.repaired) {
                V.repaired = true;
                try { app.beginUndoGroup("Lumo: repair controls"); ensureControls(L); } catch (eR) {} finally { app.endUndoGroup(); }
                if (eff(L, "Face override")) say("Repaired the MASCOT controls (an After Effects bug had renamed them). Picks and the automatic light work again.");
            }
            if (!L) {
                if (V.imgIdx !== -1 || force) {
                    V.imgIdx = -1; var f0 = avatarImg(); V.img = f0 ? ScriptUI.newImage(f0) : null; V.geo = null; V.keys = [];
                    stat.text = "No MASCOT in this comp yet.\nStart tab: choose the voice-over, Build.";
                    nowLab.text = ""; fillList(); redrawEl(av); redrawEl(strip);
                }
                if (force || V.tick % 6 === 0) updateStart(comp);
                return;
            }
            if (!V.voice) { V.voice = voiceForMascot(comp, L); if (V.voice) V.data = dataPathFor(V.voice, toolDir()); }
            if (V.data && (force || V.stamp < 0 || V.tick % 8 === 0)) {
                var mf = new File(V.data + "\\mascot_map.json"), st = mf.exists ? mf.modified.getTime() : 0;
                if (st !== V.stamp) {
                    V.stamp = st; V.imgIdx = -2;
                    try { V.map = st ? parseJSON(readFile(mf.fsName)) : null; } catch (e1) { V.map = null; }
                    try { var us = readFile(V.data + "\\ui_state.json"); V.ui = us ? parseJSON(us) : null; } catch (e2) { V.ui = null; }
                    V.dur = (V.ui && V.ui.duration) || (V.map && V.map.n && V.map.fps ? V.map.n / V.map.fps : 0) ||
                            (V.voice && V.voice.source ? V.voice.source.duration : 10) || 10;
                }
            }
            var keysDirty = false;
            if (force || V.tick % 4 === 0) keysDirty = collectKeys();
            var tabNow = tp.selection ? tp.selection.text : "";
            if (!V.scrub) V.ptime = comp.time - L.startTime;
            var moved = comp.time !== V.lastT;
            V.still = moved ? 0 : (V.still || 0) + 1;
            if (force || moved || keysDirty || V.drag || tabNow !== V.tabName) {
                V.lastT = comp.time; V.tabName = tabNow;
                if (!V.scrub) showAt(V.ptime);
                if (tabNow === "Animate") { syncRigBox(); updateNow(); fillList(); redrawEl(av); }
                if (tabNow === "Light" || tabNow === "Character") syncLive(force);
                if (tabNow === "Start") updateStart(comp);
                redrawEl(strip);
            } else if (V.still === 2 && tabNow === "Light" && !V.padDrag && !(V.det && Math.abs(V.det.t - V.ptime) < 0.0005)) {
                detectLight();                    // only when the cursor has stopped (never while playing)
            } else if (V.tick % 6 === 0) {
                if (tabNow === "Light" || tabNow === "Character") syncLive(false);     // Ctrl+Z, edits in Effect Controls
                if (tabNow === "Start") updateStart(comp);
            }
            try { var rf = comp.resolutionFactor[0]; setT(bSmooth, "Preview: " + (rf === 1 ? "Full" : (rf === 2 ? "Half" : (rf === 3 ? "Third" : "Quarter")))); } catch (e4) {}
        }
        tp.onChange = function () { if (!tp.selection) return; V.tabName = ""; refresh(true); fitScroll(); };

        // ============================================================ 1.6.3: event safety (new After Effects versions)
        // * every handler counts as "busy": the timer never runs inside a click / alert / dialog
        // * a control that fires more than 300 events per second is stopped for a moment (event loop = frozen panel)
        // * After Effects 25.4+ bug: a dropdown (or tab) loses its selection after its onChange touched the project.
        //   The panel puts the user's pick back.
        function restoreSel(c) {
            if (c.selection || c.__lastI === undefined || c.__lastI < 0) return false;
            if (now() - (c.__lastAt || 0) > 1500 || (c.__rsN || 0) > 3) return false;
            var list = c.type === "tabbedpanel" ? c.children : c.items;
            if (!list || c.__lastI >= list.length || String(list[c.__lastI].text) !== c.__lastTx) return false;
            c.__rsN = (c.__rsN || 0) + 1; c.__mute = true;
            try { c.selection = c.type === "tabbedpanel" ? list[c.__lastI] : c.__lastI; } catch (e) {}
            c.__mute = false;
            return !!c.selection;
        }
        function selIndex(c) {
            if (!c.selection) return -1;
            if (c.type !== "tabbedpanel") return c.selection.index;
            for (var i = 0; i < c.children.length; i++) if (c.children[i] === c.selection) return i;
            return -1;
        }
        function wrapHandler(c, f) {
            var isList = c.type === "dropdownlist" || c.type === "tabbedpanel";
            var g = function () {
                var tt = now();
                if (tt - (c.__evT || 0) > 1000) { c.__evT = tt; c.__evN = 0; c.__rsN = 0; }
                if (++c.__evN > 300) { if (c.__evN === 301) logMsg("event storm stopped on a " + c.type); return; }
                if (isList) {
                    if (c.__mute) return;
                    if (!c.selection) { if (restoreSel(c)) return; }
                    else {
                        var si = selIndex(c); c.__lastI = si; c.__lastTx = si >= 0 ? String(c.selection.text) : ""; c.__lastAt = tt;
                        later(function () { restoreSel(c); });
                    }
                }
                T.busy++;
                try { return f.apply(this, arguments); }
                catch (eH) { reportErr("button/menu (" + c.type + (c.text ? " '" + String(c.text).slice(0, 30) + "'" : "") + ")", eH); }
                finally { T.busy = Math.max(0, T.busy - 1); watchTimer(); }
            };
            g.__ms = true;
            return g;
        }
        function wrapAll(c) {
            var ev = ["onClick", "onChange", "onChanging"];
            for (var i = 0; i < ev.length; i++) { var f = c[ev[i]]; if (typeof f === "function" && !f.__ms) c[ev[i]] = wrapHandler(c, f); }
            if (c.children) for (var k = 0; k < c.children.length; k++) wrapAll(c.children[k]);
        }

        // ============================================================ 1.8: bridge to the Studio app (separate window)
        // The Studio app = a small Python server on this PC + a browser window (studio\). It talks to THIS panel
        // through files in %APPDATA%\Trilomo\lumo\bridge:
        //   server.json   heartbeat of the app (written every second while it runs)
        //   cmd_<n>.json  a command from the app  ->  ack_<n>.json  the answer of the panel
        //   state.json    comp / time / picks / sliders / markers / background layers, written when something changes
        // While the app is closed the panel only checks server.json once a second (nothing else runs).
        var BR = { dir: trFolder("bridge").fsName, alive: false, chkAt: 0, last: "", lastAt: 0, task: 0,
                   slowAt: 0, slow: null, keysAt: 0, inB: false, lastT: -1, lastCmp: null, n: 0, lastRun: 0, hbAt: 0, stAt: 0, stT: -1, restarts: 0 };
        var BR_OPS = {};
        function brAlive() {
            var tn = now();
            if (tn - BR.chkAt < 1000) return BR.alive;
            BR.chkAt = tn;
            var a = false;
            try { var f = new File(BR.dir + "\\server.json"); a = f.exists && Math.abs(tn - f.modified.getTime()) < 6000; } catch (e) { a = false; }
            if (a !== BR.alive) {
                BR.alive = a; BR.last = ""; BR.slow = null;
                logMsg(a ? "Studio app connected" : "Studio app closed");
                brTask(a);
            }
            return a;
        }
        function brTask(on) {                   // (re)start / stop the fast bridge timer
            try { if (BR.task) app.cancelTask(BR.task); } catch (eC) {}
            BR.task = 0;
            if (on) { try { BR.task = app.scheduleTask("try{$.global.__MS_btick();}catch(e){}", 150, true); } catch (eT) { BR.task = 0; } BR.lastRun = now(); }
        }
        function brBeat(op) {                   // tiny heartbeat for the app: "After Effects is alive" (op = what it is busy with)
            var tn = now();
            if (!op && tn - BR.hbAt < 900) return;
            BR.hbAt = tn;
            brWrite("ae.json", '{"t":' + tn + ',"op":"' + (op || "") + '","v":"' + VERSION + '"}');
        }
        // 1.10.1: the panel was CLOSED (its tab x) but After Effects keeps running its timers: every command of the
        // Studio app then failed with "Object is invalid" (the dead controls). Now: notice it, answer the waiting
        // commands with "nopanel", tell the app (ae.json op=closed) and stop this panel's timers.
        function uiAlive() { try { var a = w.visible, b = strip.visible; return true; } catch (e) { return false; } }
        var GONE = { done: false };
        function panelGone() {
            if (GONE.done) return; GONE.done = true;
            try { logMsg("panel closed - bridge to the Studio app stopped (open Window > Trilomo Lumo.jsx again)"); } catch (eL) {}
            try {
                var fl = new Folder(BR.dir).getFiles("cmd_*.json");
                for (var i = 0; i < fl.length; i++) {
                    var sq = brSeq(fl[i]); try { fl[i].remove(); } catch (eR) {}
                    brWrite("ack_" + sq + ".json", jsonStr({ seq: sq, ok: false, err: "nopanel", msg: "nopanel" }));
                }
            } catch (eF) {}
            try { brWrite("ae.json", '{"t":' + now() + ',"op":"closed","v":"' + VERSION + '"}'); } catch (eW) {}
            try { if (BR.task) app.cancelTask(BR.task); } catch (eC) {} BR.task = 0;
            try { if ($.global.__MS_btick === BTICK) $.global.__MS_btick = function () {}; } catch (e1) {}
            try { if ($.global.__MS_tick === MTICK) { if ($.global.__MS_task) app.cancelTask($.global.__MS_task); $.global.__MS_task = 0; $.global.__MS_tick = function () {}; } } catch (e2) {}
            try { if (T.laterTask && T.laterTask !== 1) app.cancelTask(T.laterTask); } catch (e3) {}
        }
        var BTICK = $.global.__MS_btick = function () {
            if (!uiAlive()) { panelGone(); return; }
            BR.lastRun = now();
            if (T.inTick || T.busy > 0 || BR.inB) { try { if (BR.alive) brBeat(); } catch (eH) {} return; }
            BR.inB = true;
            try { brStep(); } catch (e) { logMsg("bridge: " + errText(e)); } finally { BR.inB = false; }
        };
        function brSeq(f) { var m = /cmd_(\d+)\.json/.exec(decodeURI(f.name || f.fsName)); return m ? parseInt(m[1], 10) : 0; }
        function brStep() {
            if (!brAlive()) return;
            BR.lastRun = now(); brBeat();
            var fl = [];
            try { fl = new Folder(BR.dir).getFiles("cmd_*.json"); } catch (e) { fl = []; }
            var did = false;
            if (fl.length) {
                fl.sort(function (a, b) { return brSeq(a) - brSeq(b); });
                for (var i = 0; i < fl.length && i < 30; i++) { brRun(fl[i]); did = true; }
            }
            brState(did);
        }
        function brWrite(name, txt) {        // whole file or nothing: the app never reads half a file
            var dst = new File(BR.dir + "\\" + name);
            try {
                var tmp = new File(BR.dir + "\\" + name + ".tmp"); tmp.encoding = "UTF-8";
                if (tmp.open("w")) {
                    tmp.write(txt); tmp.close();
                    if (!dst.exists || dst.remove()) { if (tmp.rename(name)) return true; }
                    try { tmp.remove(); } catch (eR) {}
                }
            } catch (e) {}
            try { dst.encoding = "UTF-8"; if (!dst.open("w")) return false; dst.write(txt); dst.close(); return true; } catch (e2) { return false; }
        }
        function brRun(f) {
            var seq = brSeq(f), txt = null, c = null, r;
            try { f.encoding = "UTF-8"; if (f.open("r")) { txt = f.read(); f.close(); } } catch (e0) {}
            try { f.remove(); } catch (e1) {}
            if (txt === null || txt === "") return;
            try { c = parseJSON(txt); } catch (e2) { brWrite("ack_" + seq + ".json", jsonStr({ seq: seq, ok: false, err: "badjson", msg: String(e2) })); return; }
            try { brBeat(String(c.op || "")); } catch (eB) {}
            T.busy++; QUIET++;
            try { r = brDo(c); }
            catch (e3) { r = uiAlive() ? { ok: false, err: "error", msg: errText(e3) } : { ok: false, err: "nopanel", msg: errText(e3) }; logMsg("bridge command " + (c && c.op) + ": " + errText(e3)); }
            finally { T.busy = Math.max(0, T.busy - 1); QUIET = Math.max(0, QUIET - 1); }
            r = r || { ok: true };
            r.seq = seq; r.op = c.op;
            BR.slow = null; BR.keysAt = 0;
            brWrite("ack_" + seq + ".json", jsonStr(r));
            BR.hbAt = 0; brBeat();
        }
        function brOk(data) { return { ok: true, data: data === undefined ? null : data }; }
        function brErr(code, msg) { return { ok: false, err: code, msg: msg || code }; }
        function brNum(v, d) { var x = Number(v); return isNaN(x) ? d : x; }
        function brKeyNames(list) {             // CTL keys from the app -> only known ones
            var out = [];
            if (!(list instanceof Array)) return out;
            for (var i = 0; i < list.length; i++) if (CTL.hasOwnProperty(list[i])) out.push(list[i]);
            return out;
        }
        function brVoiceMarkers() { return V.voice ? V.voice.property("Marker") : null; }
        function brMarkerAt(mk, T0) {
            var half = V.comp ? V.comp.frameDuration / 2 : 0.02;
            for (var i = 1; i <= mk.numKeys; i++) if (Math.abs(mk.keyTime(i) - T0) <= half + 0.0005) return i;
            return 0;
        }
        function brNeedsUpdate(comment) { return /(face|hand|eyes|emph|view|look|mouth|wave)\s*=|^\s*show\b/.test(String(comment)); }

        // ---- commands (each one = one Undo step in After Effects)
        BR_OPS.ping = function () { return brOk("pong"); };
        BR_OPS.batch = function (c) {           // 1.10.3: many commands in ONE trip (the director: dozens of picks at once)
            if (!(c.ops instanceof Array)) return brErr("badvalue");
            var out = [], nOk = 0, ug = false;
            try { app.beginUndoGroup(String(c.label || "Lumo: director")); ug = true; } catch (eU) {}
            try {
                for (var i = 0; i < c.ops.length && i < 400; i++) {
                    var o = c.ops[i], r;
                    try { r = (o && o.op && o.op !== "batch") ? brDo(o) : brErr("badvalue"); } catch (e) { r = { ok: false, err: "error", msg: errText(e) }; }
                    r = r || { ok: true }; if (r.ok) nOk++;
                    out.push({ ok: !!r.ok, err: r.err || "", data: r.data === undefined ? null : r.data });
                }
            } finally { if (ug) { try { app.endUndoGroup(); } catch (eE) {} } }
            return brOk({ n: nOk, res: out });
        };
        BR_OPS.undo = function () { try { app.executeCommand(16); } catch (e) { return brErr("undo"); } V.keySig = "x"; V.lastT = -999; refresh(true); return brOk(); };
        BR_OPS.redo = function () { try { app.executeCommand(2035); } catch (e) { return brErr("redo"); } V.keySig = "x"; V.lastT = -999; refresh(true); return brOk(); };
        BR_OPS.stop = function () { if (JOB) { stopPython(JOB); JOB.again = false; JOB.stopping = true; jobLab.text = "stopping..."; } return brOk(); };
        BR_OPS.auto = function (c) { cbAuto.value = !!c.on; setS("autoUpd", c.on ? "1" : "0"); return brOk(); };
        BR_OPS.build = function (c) {
            var comp = app.project.activeItem;
            if (!(comp instanceof CompItem)) return brErr("nocomp");
            if (!new File(toolDir() + "\\lumo_app.py").exists) return brErr("notool");
            var up = !!(c.update && V.L);
            if (!up && !chosenVoice(comp)) return brErr("novoice");
            if (JOB && !up) return brErr("busy");
            var v0 = chosenVoice(comp);                 // 1.10.3: the question "switch the voice?" is asked in the app, not in AE
            if (!up && v0 && V.L && V.comp === comp && V.voice && V.voice.source && v0.source && V.voice.source.id !== v0.source.id &&
                !mascotLayerFor(comp, v0) && !c.switchVoice) return brErr("voiceswitch", V.voice.name + "|" + v0.name);
            var m0 = MSGS.length ? MSGS[MSGS.length - 1].id : 0;
            var r = runBuild(up, null, { quiet: true, yes: !!c.switchVoice });
            if (r) return brOk("started");
            if (JOB) return brOk("queued");
            var lastM = MSGS.length ? MSGS[MSGS.length - 1] : null;
            return brErr("nostart", lastM && lastM.id !== m0 ? lastM.text : "");
        };
        BR_OPS.time = function (c) {
            if (V.L) setTime(brNum(c.t, V.ptime));
            else if (V.comp) V.comp.time = Math.max(0, Math.min(V.comp.duration, brNum(c.ct, V.comp.time)));
            return brOk();
        };
        BR_OPS.frame = function (c) {           // the comp frame as PNG (asynchronous in After Effects: the app waits for the file)
            var comp = V.comp || app.project.activeItem;
            if (!(comp instanceof CompItem)) return brErr("nocomp");
            if (typeof comp.saveFrameToPng !== "function") return brErr("noframe");
            comp.saveFrameToPng(brNum(c.ct, comp.time), new File(c.path));
            return brOk();
        };
        BR_OPS.pick = function (c) {
            if (!ITEMS[c.k] || (c.v !== "auto" && idxOf(ITEMS[c.k], c.v) < 0)) return brErr("badvalue", c.k + "=" + c.v);
            pick(c.k, c.v); return brOk();
        };
        BR_OPS.look = function (c) { if (!c.lk) return brErr("badvalue"); applyLook(c.lk, c.label || "Studio look"); return brOk(); };
        BR_OPS.lookAt = function () { return brOk(lookAt(V.ptime)); };
        BR_OPS.num = function (c) {             // strength / change speed / look direction / view: hold keys at the time cursor
            if (c.k !== "str" && c.k !== "trans" && c.k !== "look" && c.k !== "view" && c.k !== "emph") return brErr("badvalue", c.k);
            app.beginUndoGroup("Lumo: " + NICE[c.k]);
            try { setHoldKey(CTL[c.k], c.v); markPending(c.k, V.ptime); } finally { app.endUndoGroup(); }
            changed(); return brOk();
        };
        BR_OPS.move = function (c) {            // picks of one lane: keys at t0 -> t1 (value + hold kept)
            var names = brKeyNames(c.names), effs = [], i, n = 0;
            for (i = 0; i < names.length; i++) effs.push(CTL[names[i]]);
            if (c.effs instanceof Array) for (i = 0; i < c.effs.length; i++) effs.push(String(c.effs[i]));
            var t1 = Math.max(0, Math.round(brNum(c.t1, 0) * 1000) / 1000);
            app.beginUndoGroup("Lumo: move pick");
            try { n = moveKeys(effs, brNum(c.t0, 0), t1); } finally { app.endUndoGroup(); }
            if (names.length) changed(); else { collectKeys(); redrawEl(strip); }
            return brOk(n);
        };
        BR_OPS.del = function (c) {
            var names = brKeyNames(c.names), effs = [], i, k, n = 0, T0 = V.L.startTime + brNum(c.t0, 0), half = V.comp.frameDuration / 2;
            for (i = 0; i < names.length; i++) effs.push(CTL[names[i]]);
            if (c.effs instanceof Array) for (i = 0; i < c.effs.length; i++) effs.push(String(c.effs[i]));
            app.beginUndoGroup("Lumo: delete pick");
            try {
                for (i = 0; i < effs.length; i++) {
                    var p = prop(effs[i]); if (!p) continue;
                    for (k = p.numKeys; k >= 1; k--) if (Math.abs(p.keyTime(k) - T0) <= half) { p.removeKey(k); n++; }
                }
            } finally { app.endUndoGroup(); }
            if (names.length) changed(); else { collectKeys(); redrawEl(strip); }
            return brOk(n);
        };
        BR_OPS.set = function (c) {             // a live slider / colour / point / Light Mode
            if (!prop(c.eff)) return brErr("nocontrol", c.eff);
            var keep = cbKeyL.value;
            if (c.key !== undefined && c.key !== null) cbKeyL.value = !!c.key;
            try { setLive(c.eff, c.v, !!c.fin); } finally { cbKeyL.value = keep; }
            return brOk();
        };
        BR_OPS.keyMode = function (c) { cbKeyL.value = !!c.on; return brOk(); };
        BR_OPS.preset = function (c) { var p = PRESETS[brNum(c.i, -1)]; if (!p) return brErr("badvalue"); applyPreset(p); return brOk(); };
        BR_OPS.resetLight = function () { resetLight(); return brOk(); };
        BR_OPS.def = function (c) {
            var isF = c.kind === "face", list = isF ? DEF_FACES : HANDS, i = idxOf(list, c.v);
            if (i < 0) return brErr("badvalue", c.v);
            var p = prop(isF ? "Default Face" : "Default Hand"); if (!p) return brErr("nocontrol");
            app.beginUndoGroup(isF ? "Lumo: default face" : "Lumo: default hands");
            try { if (p.numKeys) { while (p.numKeys) p.removeKey(1); } p.setValue(i + 1); } finally { app.endUndoGroup(); }
            changed(); return brOk();
        };
        BR_OPS.mkAdd = function (c) {           // marker on the voice layer: face=melt (cartoon moment), fx=camfix, fx=wipe ...
            var mk = brVoiceMarkers(); if (!mk) return brErr("novoice");
            var mv = new MarkerValue(String(c.comment || "")); mv.duration = Math.max(0, brNum(c.dur, 0));
            app.beginUndoGroup("Lumo: marker " + mv.comment);
            try { mk.setValueAtTime(V.L.startTime + brNum(c.t, V.ptime), mv); } finally { app.endUndoGroup(); }
            if (brNeedsUpdate(mv.comment)) changed();
            return brOk();
        };
        BR_OPS.mkEdit = function (c) {          // move / re-time / change one marker (found by its old time)
            var mk = brVoiceMarkers(); if (!mk) return brErr("novoice");
            var i = brMarkerAt(mk, V.L.startTime + brNum(c.t0, -99)); if (!i) return brErr("nomarker");
            var old = mk.keyValue(i), mv = new MarkerValue(c.comment !== undefined ? String(c.comment) : old.comment);
            mv.duration = c.dur !== undefined ? Math.max(0, brNum(c.dur, 0)) : old.duration;
            var t1 = c.t1 !== undefined ? brNum(c.t1, 0) : brNum(c.t0, 0);
            app.beginUndoGroup("Lumo: change marker");
            try { mk.removeKey(i); mk.setValueAtTime(V.L.startTime + Math.max(0, t1), mv); } finally { app.endUndoGroup(); }
            if (brNeedsUpdate(mv.comment) || brNeedsUpdate(old.comment)) changed();
            return brOk();
        };
        BR_OPS.mkDel = function (c) {
            var mk = brVoiceMarkers(); if (!mk) return brErr("novoice");
            var i = brMarkerAt(mk, V.L.startTime + brNum(c.t0, -99)); if (!i) return brErr("nomarker");
            var cm = mk.keyValue(i).comment;
            app.beginUndoGroup("Lumo: delete marker");
            try { mk.removeKey(i); } finally { app.endUndoGroup(); }
            if (brNeedsUpdate(cm)) changed();
            return brOk();
        };
        BR_OPS.script = function (c) {          // the script .txt of this voice (the app saves the file itself)
            if (!V.voice) return brErr("novoice");
            vWrite("script", V.voice, String(c.path || "")); syncPaths(); return brOk();
        };
        BR_OPS.voices = function (c) {          // 1.9: voices folder / presence mode / Lumo's speaker name of this voice
            if (!V.voice) return brErr("novoice");
            if (c.path !== undefined) vWrite("voices", V.voice, String(c.path || ""));
            if (c.presence !== undefined) vWrite("presence", V.voice, c.presence === "auto" ? "auto" : "always");
            if (c.lumo !== undefined) vWrite("lumospk", V.voice, String(c.lumo || ""));
            syncPaths(); if (c.rebuild) runBuild(true);
            return brOk();
        };
        // 1.9: pin = Lumo follows a moving background layer (camera move on a big picture). Stored in the 'show' marker
        // around the time cursor; without one: in a 'pin=' marker as long as that background layer.
        function brBgLayer(comp, L, name, t) {
            var i, x;
            if (name) { try { x = comp.layer(String(name)); } catch (e0) { x = null; } return x; }
            for (i = L.index + 1; i <= comp.numLayers; i++) {
                x = comp.layer(i);
                if (!x.enabled || !(x instanceof AVLayer) || x.adjustmentLayer || x.guideLayer || !x.hasVideo) continue;
                if (x === V.voice || /^MASCOT /.test(x.name)) continue;
                if (t < x.inPoint || t >= x.outPoint) continue;
                return x;
            }
            return null;
        }
        BR_OPS.pin = function (c) {
            var mk = brVoiceMarkers(); if (!mk) return brErr("novoice");
            var comp = V.comp, L = V.L, t = c.t !== undefined ? V.voice.startTime + brNum(c.t, 0) : comp.time, i, kv, pinStr = "";
            if (!c.off) {
                var bg = brBgLayer(comp, L, c.layer, t); if (!bg) return brErr("nobg");
                var P = L.property("ADBE Transform Group").property("ADBE Position"), pv = P.valueAtTime(t, true);
                var fx = L.property("ADBE Effect Parade").addProperty("ADBE Point Control"), fxi = fx.propertyIndex, bp;
                try {
                    fx = L.property("ADBE Effect Parade").property(fxi);
                    fx.property(1).expression = 'thisComp.layer("' + esc(bg.name) + '").fromComp([' + pv[0] + ',' + pv[1] + '],' + t + ')';
                    bp = fx.property(1).valueAtTime(t, false);
                } finally { try { L.property("ADBE Effect Parade").property(fxi).remove(); } catch (eR) {} }
                pinStr = "pin=" + encodeURIComponent(bg.name) + "|" + (Math.round(bp[0] * 100) / 100) + "|" + (Math.round(bp[1] * 100) / 100) + "|" + (Math.round(t * 1000) / 1000);
            }
            app.beginUndoGroup(c.off ? "Lumo: unpin" : "Lumo: pin to background");
            try {
                var done = false;
                for (i = mk.numKeys; i >= 1; i--) {
                    kv = mk.keyValue(i); var kt = mk.keyTime(i), kd = kv.duration > 0 ? kv.duration : (/^\s*show\b/.test(kv.comment) ? 3 : 1e9);
                    if (t < kt || t >= kt + kd) continue;
                    if (/^\s*show\b/.test(kv.comment)) {
                        var nv = new MarkerValue(kv.comment.replace(/\s*\bpin=\S+/g, "") + (pinStr ? " " + pinStr : ""));
                        nv.duration = kv.duration; mk.removeKey(i); mk.setValueAtTime(kt, nv); done = true;
                    } else if (/^\s*pin=/.test(kv.comment)) { mk.removeKey(i); }
                }
                if (!done && pinStr) {
                    var w0 = null, pr = (V.map && V.map.pres) ? V.map.pres : null, vt = t - V.voice.startTime;
                    if (pr) for (i = 0; i < pr.length; i++) if (vt >= pr[i][0] && vt < pr[i][0] + pr[i][1]) w0 = pr[i];
                    var mv;
                    if (w0) {       // presence=auto window: becomes a real 'show' marker (you can drag it in the Studio app)
                        mv = new MarkerValue("show in=" + (w0[2] || "slide") + " out=" + (w0[3] || "slide") + " " + pinStr);
                        mv.duration = w0[1]; mk.setValueAtTime(V.voice.startTime + w0[0], mv);
                    } else {
                        var bgL = brBgLayer(comp, L, c.layer, t), a0 = Math.max(bgL.inPoint, V.voice.startTime);
                        mv = new MarkerValue(pinStr); mv.duration = Math.max(0.1, bgL.outPoint - a0); mk.setValueAtTime(a0, mv);
                    }
                }
            } finally { app.endUndoGroup(); }
            return brOk(pinStr);
        };
        // 1.10 scene (Studio app, tab Scene): stand on a spot / scene light / photo grain + depth blur - one Undo step
        BR_OPS.scene = function (c) {
            var L = V.L, comp = V.comp, T = comp.time, tg = L.property("ADBE Transform Group"), done = [];
            function setP(p, v) { if (!p) return; if (p.numKeys > 0) p.setValueAtTime(T, v); else p.setValue(v); }
            var sp = tg.property("ADBE Scale"), s0 = sp.valueAtTime(T, true), flip = s0[0] < 0;
            app.beginUndoGroup("Lumo: scene");
            try {
                if (c.foot instanceof Array && c.foot.length === 2) {
                    var sc = brNum(c.h, 0) > 0 ? Math.max(5, Math.min(400, brNum(c.h, 0) / (BODY.y1 - BODY.y0) * 100)) : Math.abs(s0[0]);
                    setP(sp, [flip ? -sc : sc, sc]);
                    var an = tg.property("ADBE Anchor Point").value;
                    setP(tg.property("ADBE Position"), [brNum(c.foot[0], 0), brNum(c.foot[1], 0) + (an[1] - BODY.y1) * sc / 100]);
                    done.push("place");
                }
                if (c.light) {
                    var ang = brNum(c.light.angle, 135) * Math.PI / 180, R = 600, dx = R * Math.cos(ang);
                    setP(prop("Manual Light Position"), [512 + (flip ? -dx : dx), 420 - R * Math.sin(ang)]);
                    var col = c.light.color;
                    if (col instanceof Array && col.length >= 3) setP(prop("Manual Light Color"), [brNum(col[0], 1), brNum(col[1], 1), brNum(col[2], 1), 1]);
                    setP(prop("Auto <-> Manual %"), Math.max(0, Math.min(100, brNum(c.light.mix, 40))));
                    done.push("light");
                }
                if (c.grain !== undefined && c.grain !== null) { setP(prop("Photo Grain %"), Math.max(0, Math.min(100, brNum(c.grain, 0)))); done.push("grain"); }
                if (c.blur !== undefined && c.blur !== null) { setP(prop("Depth Blur"), Math.max(0, Math.min(20, brNum(c.blur, 0)))); done.push("blur"); }
            } finally { app.endUndoGroup(); }
            try { syncLive(true); } catch (eS) {}
            return brOk(done);
        };
        // 1.10 passing behind things: "MASCOT front [id]" = the same background (linked time + transform) cut by the
        // mask of the Studio app (Set Matte, luminance, in source space -> follows pan / zoom / pin of that layer)
        function brFindL(comp, nm) { for (var i = 1; i <= comp.numLayers; i++) if (comp.layer(i).name == nm) return comp.layer(i); return null; }
        BR_OPS.occ = function (c) {
            if (!V.voice) return brErr("novoice");
            var comp = V.comp, L = V.L, id = V.voice.source.id, nmF = "MASCOT front [" + id + "]", nmM = "MASCOT front matte [" + id + "]";
            var F = brFindL(comp, nmF), Mt = brFindL(comp, nmM), bg = null, file = null;
            if (!c.off) {
                bg = brBgLayer(comp, L, c.layer, comp.time); if (!bg) return brErr("nobg");
                file = new File(String(c.file || "")); if (!file.exists) return brErr("nofile", String(c.file));
            }
            app.beginUndoGroup(c.off ? "Lumo: remove front objects" : "Lumo: front objects");
            try {
                if (c.off) {
                    if (F) { F.locked = false; F.remove(); }
                    if (Mt) { Mt.locked = false; Mt.remove(); }
                    return brOk(0);
                }
                var it = importOrRefresh(file.fsName, lumoFolder(), false);
                if (!Mt) { Mt = comp.layers.add(it); Mt.name = nmM; } else if (Mt.source !== it) Mt.replaceSource(it, false);
                Mt.startTime = 0; Mt.inPoint = 0; Mt.outPoint = comp.duration; Mt.enabled = false; Mt.shy = true;
                if (!F) { F = comp.layers.add(bg.source); F.name = nmF; } else if (F.source !== bg.source) F.replaceSource(bg.source, false);
                F.shy = true;
                try { F.parent = bg.parent; } catch (eP) {}
                F.startTime = bg.startTime; F.stretch = bg.stretch; F.inPoint = bg.inPoint; F.outPoint = bg.outPoint;
                var bn = 'thisComp.layer("' + esc(bg.name) + '")';
                if (bg.timeRemapEnabled) { F.timeRemapEnabled = true; F.property("ADBE Time Remapping").expression = bn + '.timeRemap;'; }
                else if (F.timeRemapEnabled) F.timeRemapEnabled = false;
                var tg = F.property("ADBE Transform Group"), lk = [["ADBE Anchor Point", "anchorPoint"], ["ADBE Position", "position"],
                         ["ADBE Scale", "scale"], ["ADBE Rotate Z", "rotation"], ["ADBE Opacity", "opacity"]];
                for (var k = 0; k < lk.length; k++) tg.property(lk[k][0]).expression = bn + '.transform.' + lk[k][1] + ';';
                // above every layer of this MASCOT (the camera-fix glove stays in front of everything)
                var top = L, i;
                for (i = 1; i <= comp.numLayers; i++) {
                    var q = comp.layer(i), qn = String(q.name);
                    if (q === F || q === Mt || q.index >= top.index) continue;
                    if (qn.indexOf("MASCOT ") === 0 && qn.indexOf("[" + id + "]") > 0 && qn.indexOf("MASCOT special") !== 0 && qn.indexOf("MASCOT wipe") !== 0) top = q;
                }
                if (F.index !== top.index - 1 || F.index > top.index) F.moveBefore(top);
                Mt.moveAfter(F);
                var par = F.property("ADBE Effect Parade"), sm = par.property("front matte");
                if (!sm) { sm = par.addProperty("ADBE Set Matte3"); sm.name = "front matte"; }
                sm = F.property("ADBE Effect Parade").property("front matte");      // fresh: adding an effect kills old references
                sm.property(1).setValue(Mt.index);          // Take Matte From Layer
                sm.property(2).setValue(5);                 // Use For Matte: Luminance (white = in front)
                try { sm.property(3).setValue(0); sm.property(4).setValue(1); sm.property(5).setValue(1); } catch (eM) {}   // no invert, stretch to fit, composite with original
            } finally { app.endUndoGroup(); }
            return brOk(F.name);
        };
        BR_OPS.style = function (c) {
            if (!V.voice) return brErr("novoice");
            var st = c.s === "classic" ? "classic" : "photo";
            vWrite("style", V.voice, st); syncPaths();
            if (c.rebuild) runBuild(true, null, { quiet: true });
            return brOk();
        };
        BR_OPS.place = function (c) { place(String(c.where || "br")); return brOk(); };
        BR_OPS.size = function (c) { setScale(Math.max(5, Math.min(400, brNum(c.v, 60))), true); return brOk(); };
        BR_OPS.flip = function (c) {
            var p = tr().property("ADBE Scale"), s = p.value, ax = Math.abs(s[0]);
            app.beginUndoGroup("Lumo: mirror");
            try { p.setValue([c.on ? -ax : ax, s[1]]); } finally { app.endUndoGroup(); }
            return brOk();
        };
        BR_OPS.bake = function (c) {
            app.beginUndoGroup(c.on ? "Lumo bake light" : "Lumo unbake light");
            var r = false; try { r = bakeLight(V.L, !!c.on); } finally { app.endUndoGroup(); }
            syncLive(true); return brOk(!!r);
        };
        BR_OPS.moods = function (c) { if (!(c.list instanceof Array)) return brErr("badvalue"); setS("moods", jsonStr(c.list)); fillMy(); return brOk(); };
        BR_OPS.opts = function (c) {            // lip-sync settings of the Settings tab
            var map = [["lip", eLip], ["blink", eBlink], ["trans", eTrans], ["exg", eExg]];
            for (var i = 0; i < map.length; i++) if (c[map[i][0]] !== undefined && !isNaN(parseFloat(c[map[i][0]]))) { map[i][1].text = String(c[map[i][0]]); setS(map[i][0], map[i][1].text); }
            return brOk();
        };
        BR_OPS.readLight = function () {        // what the automatic light really is at the time cursor (After Effects' own numbers)
            var S = solverOf(V.L); if (!S) return brErr("nosolver");
            var par0 = S.property("ADBE Effect Parade"), T1 = V.ptime;
            function g(n) { try { return par0.property(n).property(1).valueAtTime(T1, false); } catch (e) { return null; } }
            return brOk({ t: V.ptime, raw: g("Raw Light [x, y, strength]"), probe: g("Probe [x, y, intensity]"), it: g("Intensity"),
                          key: g("Light Color"), amb: g("Ambient Color"), expo: g("Exposure") });
        };
        BR_OPS.open = function (c) {
            if (c.what === "data") { var d = V.data || getS("lastData", ""); if (d) new Folder(d).execute(); else return brErr("nodata"); }
            else if (c.what === "guide") { var f = new File(toolDir() + "\\README_LUMO_fa.md"); if (f.exists) f.execute(); }
            return brOk();
        };
        BR_OPS.rerender = function () {
            var d = V.data || getS("lastData", ""); if (!d) return brErr("nodata");
            var st = new File(d + "\\states.json"); if (st.exists) st.remove();
            return brOk();
        };
        var BR_FREE = { ping: 1, undo: 1, redo: 1, stop: 1, auto: 1, build: 1, frame: 1, time: 1, keyMode: 1, open: 1, rerender: 1 };
        function brDo(c) {
            var f = BR_OPS[c && c.op];
            if (!f) return brErr("unknown", String(c && c.op));
            refresh(true);
            if (!BR_FREE[c.op]) {
                if (!V.L) return brErr("nomascot");
                if (c.t !== undefined && c.t !== null && c.op !== "mkAdd") setTime(brNum(c.t, V.ptime));
            }
            return f(c);
        }

        // ---- state for the app
        var BR_CTL = ["Light Direction Offset", "Manual Light Position", "Manual Light Color", "Manual Ambient Color", "Light Mode",
                      "Anim fps", "Default Face", "Default Hand", "Use chosen Background Layer"];
        function brVal(v) {
            if (v instanceof Array) { var o = []; for (var i = 0; i < v.length; i++) o.push(Math.round(v[i] * 10000) / 10000); return o; }
            return typeof v === "number" ? Math.round(v * 10000) / 10000 : v;
        }
        function brKeysOf(p, t0, maxN) {         // keyframes of a property -> [[voice time, value, hold]]
            var out = [];
            for (var k = 1; k <= p.numKeys && k <= (maxN || 400); k++) {
                var hold = false; try { hold = p.keyOutInterpolationType(k) === KeyframeInterpolationType.HOLD; } catch (e) {}
                out.push([Math.round((p.keyTime(k) - t0) * 10000) / 10000, brVal(p.keyValue(k)), hold ? 1 : 0]);
            }
            return out;
        }
        function brSrcKind(src) {
            try {
                if (src instanceof CompItem) return "comp";
                var ms = src.mainSource;
                if (ms && typeof SolidSource !== "undefined" && ms instanceof SolidSource) return "solid";
                if (ms && ms.isStill) return "still";
                if (src.file) return "video";
            } catch (e) {}
            return "other";
        }
        function brBg(comp, L) {                 // the layers under the mascot (top first): the app draws them as the preview background
            var out = [], tm = comp.time;
            for (var i = L.index + 1; i <= comp.numLayers && out.length < 6; i++) {
                var B = comp.layer(i);
                try {
                    if (!B.hasVideo || !B.enabled || tagged(B) || String(B.name).indexOf("MASCOT") === 0) continue;
                    var adj = false; try { adj = !!B.adjustmentLayer; } catch (eA) {}
                    if (adj) continue;
                    var src = B.source, kind = brSrcKind(src), t = B.property("ADBE Transform Group");
                    var o = { i: i, name: String(B.name), kind: kind, start: B.startTime, inp: B.inPoint, outp: B.outPoint,
                              stretch: B.stretch, remap: !!B.timeRemapEnabled, w: src ? src.width : comp.width, h: src ? src.height : comp.height,
                              a: brVal(t.property("ADBE Anchor Point").valueAtTime(tm, true)), p: brVal(t.property("ADBE Position").valueAtTime(tm, true)),
                              s: brVal(t.property("ADBE Scale").valueAtTime(tm, true)), r: brVal(t.property("ADBE Rotate Z").valueAtTime(tm, true)),
                              o: brVal(t.property("ADBE Opacity").valueAtTime(tm, true)) };
                    try { if (src && src.file) o.file = src.file.fsName; } catch (eF) {}
                    try { o.sid = src.id; o.fps = src.frameRate || 0; o.sdur = src.duration || 0; } catch (eS) {}
                    try { if (kind === "solid") o.color = brVal(src.mainSource.color); } catch (eC) {}
                    if (o.remap) { try { o.rmk = brKeysOf(B.property("ADBE Time Remapping"), 0, 200); } catch (eR) {} }
                    out.push(o);
                } catch (e) {}
            }
            return out;
        }
        function brSlow(comp, L) {               // the heavier part (sliders, keys, markers, background): after a change / every 0.6 s
            var s = {}, i, n, p, t0 = L.startTime;
            var lp = lightProps(), all = BR_CTL.concat(lp);
            for (i = 0; i < CHAR_SL.length; i++) all.push(CHAR_SL[i][0]);
            for (i = 0; i < LIGHT_ADV.length; i++) all.push(LIGHT_ADV[i][0]);
            s.ctl = {}; s.ck = {};
            for (i = 0; i < all.length; i++) {
                n = all[i]; if (s.ctl.hasOwnProperty(n)) continue;
                p = prop(n); if (!p) continue;
                try { s.ctl[n] = brVal(p.valueAtTime(comp.time, false)); if (p.numKeys) s.ck[n] = brKeysOf(p, t0, 400); } catch (e) {}
            }
            s.cur = {};                          // pick controls at the time cursor
            for (n in CTL) if (CTL.hasOwnProperty(n)) { p = prop(CTL[n]); if (p) { try { s.cur[n] = brVal(p.valueAtTime(comp.time, false)); } catch (e2) {} } }
            var tg = L.property("ADBE Transform Group"), tf = {}, tn = [["a", "ADBE Anchor Point"], ["p", "ADBE Position"], ["s", "ADBE Scale"], ["r", "ADBE Rotate Z"], ["o", "ADBE Opacity"]];
            for (i = 0; i < tn.length; i++) {
                var tp0 = tg.property(tn[i][1]);
                tf[tn[i][0]] = brVal(tp0.valueAtTime(comp.time, true));
                if (tp0.numKeys) tf[tn[i][0] + "k"] = brKeysOf(tp0, t0, 300);
            }
            s.tf = tf;
            s.mk = [];
            var mk = V.voice ? V.voice.property("Marker") : null;
            if (mk) for (i = 1; i <= mk.numKeys && i <= 500; i++) { var mv = mk.keyValue(i); s.mk.push([Math.round((mk.keyTime(i) - t0) * 10000) / 10000, Math.round(mv.duration * 10000) / 10000, String(mv.comment)]); }
            s.bg = brBg(comp, L);
            return s;
        }
        function brState(force) {            // the full state: at most every 0.4 s (at once after a command / a time change)
            var tn = now(), comp = app.project.activeItem;
            var ctime = -1; try { ctime = comp instanceof CompItem ? comp.time : -1; } catch (eT) {}
            if (!force && comp === BR.lastCmp && ctime === BR.stT && tn - BR.stAt < 400 && !JOB) return;
            BR.stAt = tn; BR.stT = ctime;
            var s = { v: VERSION, ae: String(app.version), loader: LOADED };
            try { s.proj = app.project.file ? app.project.file.fsName : ""; } catch (eP) { s.proj = ""; }
            if (comp !== BR.lastCmp) { BR.lastCmp = comp; try { refresh(false); } catch (eR) {} BR.slow = null; }
            if (comp instanceof CompItem) {
                s.comp = { name: comp.name, id: comp.id, w: comp.width, h: comp.height, fps: comp.frameRate, dur: comp.duration, time: comp.time,
                           wa: [comp.workAreaStart, comp.workAreaDuration] };
                var L = V.L && V.comp === comp ? V.L : null;
                if (L) {
                    var vc = V.voice, m = { name: L.name, start: L.startTime, inp: L.inPoint, outp: L.outPoint, data: V.data || "", style: curStyle(),
                                            w: L.source ? L.source.width : 1024, h: L.source ? L.source.height : 1024, stamp: V.stamp,
                                            pend: V.pending || 0, pendL: V.pend || [], auto: !!cbAuto.value, keyL: !!cbKeyL.value, baked: isBaked() };
                    if (vc) {
                        m.voice = { name: vc.name, start: vc.startTime, id: vc.source ? vc.source.id : 0, dur: vc.source ? vc.source.duration : 0 };
                        try { m.voice.file = vc.source.file.fsName; } catch (eV) {}
                        m.script = vRead("script", vc); m.timeline = vRead("timeline", vc);
                        m.voices = vRead("voices", vc); m.presence = vRead("presence", vc) || "always"; m.lumoSpk = vRead("lumospk", vc);
                    }
                    if (tn - BR.keysAt > 1500) { BR.keysAt = tn; collectKeys(); }
                    m.keys = []; for (var i = 0; i < V.keys.length; i++) m.keys.push([Math.round(V.keys[i].t * 10000) / 10000, V.keys[i].n, brVal(V.keys[i].v)]);
                    if (!BR.slow || force || comp.time !== BR.lastT || tn - BR.slowAt > 2000) { BR.slow = brSlow(comp, L); BR.slowAt = tn; BR.lastT = comp.time; }
                    for (var k in BR.slow) if (BR.slow.hasOwnProperty(k)) m[k] = BR.slow[k];
                    s.m = m;
                }
            }
            s.job = JOB ? { p: Math.round((JOB.p || 0) * 1000) / 1000, msg: String(JOB.msg || ""), upd: !!JOB.isUpdate, sec: Math.round((tn - JOB.t0) / 1000), stopping: !!JOB.stopping } : null;
            s.say = String(info.text || ""); s.hdr = String(hdr.text || "");
            s.msgs = MSGS;                           // 1.10.3: messages for the app (instead of message boxes in After Effects)
            s.tool = toolDir(); s.moods = getS("moods", "[]");
            s.opts = { lip: eLip.text, blink: eBlink.text, trans: eTrans.text, exg: eExg.text };
            var j = jsonStr(s);
            if (j === BR.last) return;               // unchanged: only the small heartbeat (ae.json) is written
            BR.last = j; BR.lastAt = tn;
            brWrite("state.json", '{"hb":' + tn + "," + j.slice(1));
        }
        bStudio.onClick = function () {
            brWrite("open_ui.json", '{"t":' + new Date().getTime() + ',"page":"lumo"}');      // Trilomo is open: it shows its Lumo page
            var sj = new File(BR.dir + "\\server.json"), up = false;
            try { up = sj.exists && Math.abs(new Date().getTime() - sj.modified.getTime()) < 6000; } catch (eS) { up = false; }
            if (!up) {
                var b = new File(new Folder(toolDir()).parent.fsName + "\\Trilomo.bat");
                if (!b.exists) { tell("Trilomo was not found next to the lumo folder.\n\nMissing: " + b.fsName); return; }
                b.execute();
            }
            BR.chkAt = 0;
            say("Opening the Lumo page in Trilomo. It talks to this panel - keep this panel open (docked is fine).");
        };

        // ============================================================ go
        show("pose");
        refresh(true);
        tp.selection = (V.L ? tAnim : tStart).__tab;
        syncPaths();
        wrapAll(w);
        try { if ($.global.__MS_task) app.cancelTask($.global.__MS_task); } catch (e) {}
        $.global.__MS_later = flushLater;
        // the panel timer (every 300 ms): light, never re-entered, slows itself down when After Effects is busy
        var MTICK = $.global.__MS_tick = function () {
            if (!uiAlive()) { panelGone(); return; }
            if (!T.manual) {                               // 1.6.5: the timer is alive even when this step is skipped (busy / slow)
                T.lastTick = now();
                if (T.dead) { T.dead = false; logMsg("timer runs again"); if (WR.ok && !T.verMis) setT(hdr, HDRV + "   ready"); }
            }
            if (T.inTick) return;
            flushLater();
            if (T.busy > 0) return;                        // a click / dialog of the panel is running
            try {                                          // 1.8.1 Studio app: the bridge timer stopped (After Effects drops it after a dialog / busy time) -> start it again
                if (brAlive() && (!BR.task || now() - BR.lastRun > 2500)) {
                    if (BR.task) { BR.restarts++; logMsg("bridge timer restarted (" + BR.restarts + ")"); }
                    T.inTick = true;
                    try { brTask(true); brStep(); } finally { T.inTick = false; }
                }
            } catch (eB) { logMsg("bridge: " + errText(eB)); }
            if (T.skip > 0) { T.skip--; return; }
            T.inTick = true;
            var t0 = now();
            T.ticks = (T.ticks || 0) + (T.manual ? 0 : 1);
            if (T.ticks === 1 && !T.manual && !T.said) { T.said = true; logMsg("timer runs"); if (!T.dead && WR.ok && !T.verMis) setT(hdr, HDRV + "   ready"); }
            try {
                try { pollJob(); } catch (e0) { reportErr("progress check", e0); }
                var shown = true; try { shown = w.visible !== false; } catch (eV) {}
                if (shown) { try { refresh(false); } catch (e1) { reportErr("panel update", e1); } }
            } finally { T.inTick = false; }
            var dt = now() - t0;
            if (dt > 150) { T.skip = Math.min(12, Math.ceil(dt / 150)); if (dt > 800) logMsg("slow timer step " + dt + " ms (tab " + V.tabName + ")"); }
        };
        function startTimer() {
            try { if ($.global.__MS_task) app.cancelTask($.global.__MS_task); } catch (e) {}
            try { $.global.__MS_task = app.scheduleTask("try{$.global.__MS_tick();}catch(e){}", 300, true); logMsg("timer started: " + $.global.__MS_task); }
            catch (e5) { logMsg("timer could not start: " + errText(e5)); }
        }
        startTimer();
        T.born = now();
        // 1.6.4: if the After Effects timer never reaches the panel, the panel updates itself on every click / mouse move
        function watchTimer() {
            if (T.inTick || T.busy > 0) return;
            var tn = now();
            if (tn - (T.born || tn) < 6000 || tn - (T.lastTick || 0) < 6000) return;
            if (!T.dead) {
                T.dead = true; logMsg("timer does not run - the panel follows clicks / mouse moves instead");
                setT(hdr, HDRV + "   (auto-refresh off: move the mouse over the panel to update it)");
                startTimer();
            }
            if (tn - (T.wAt || 0) < 300) return;
            T.wAt = tn;
            T.manual = true;                                // a manual step does not count as a live timer
            try { $.global.__MS_tick(); } catch (e) {}
            T.manual = false;
            try { var ac = app.project.activeItem; if (ac instanceof CompItem && !V.L) updateStart(ac); } catch (eS) {}   // audio list at once
        }
        // the voice list is filled again when it is clicked (no waiting for the timer)
        ddVoice.onActivate = function () { if (T.busy > 0 || T.inTick) return; try { var ac = app.project.activeItem; if (ac instanceof CompItem) updateStart(ac); } catch (e) { reportErr("voice list", e); } };
        try { w.addEventListener("mouseover", function () { watchTimer(); }); w.addEventListener("mousemove", function () { watchTimer(); }); } catch (eL) {}
        function orient(cur, wd, at) { return cur === "row" ? (wd >= at - 30 ? "row" : "column") : (wd >= at + 20 ? "row" : "column"); }
        w.onResizing = w.onResize = function () {
            var me = this;
            if (T.inRz) return;
            var tt = now();
            if (tt - T.rzT > 1000) { T.rzT = tt; T.rzN = 0; }
            if (++T.rzN > 40) {                            // resize storm: do it once more a moment later
                if (!T.rzLater) { T.rzLater = true; later(function () { T.rzLater = false; T.rzKey = ""; T.rzN = 0; try { w.onResize(); } catch (e) {} }); }
                return;
            }
            var key = ""; try { key = me.size[0] + "x" + me.size[1]; } catch (eK) {}
            if (key && key === T.rzKey) return;            // same size: nothing to do (this stops layout loops)
            T.inRz = true;
            try {
                var wd = me.size[0], relay = false;
                try { var o = orient(aTop.orientation, wd, 640); if (aTop.orientation !== o) { aTop.orientation = o; relay = true; } } catch (e) {}
                try { var o3 = orient(trn.orientation, wd, 820); if (trn.orientation !== o3) { trn.orientation = o3; trn.alignChildren = o3 === "row" ? ["left", "center"] : ["left", "top"]; relay = true; } } catch (e7) {}
                try { var o2 = orient(lCols.orientation, wd, 760); if (lCols.orientation !== o2) { lCols.orientation = o2; relay = true; } } catch (e6) {}
                if (relay) me.layout.layout(true);
                me.layout.resize(); fitScroll(); redrawEl(strip);
            } catch (eR) { logMsg("resize: " + eR); }
            finally { T.inRz = false; }
            try { T.rzKey = me.size[0] + "x" + me.size[1]; } catch (eK2) {}
        };
        if (w instanceof Window) { w.center(); w.show(); } else { T.inRz = true; try { w.layout.layout(true); w.layout.resize(); fitScroll(); } finally { T.inRz = false; } }
        logMsg("panel built");
        return w;
    }
    try { buildUI(thisObj); }
    catch (eB) {
        var bm = "the panel could not be built: " + errText(eB);
        msLog("BUILD ERROR " + bm); msDesk(bm);
        try { if (thisObj && thisObj.add) { var et = thisObj.add("statictext", undefined, "Trilomo Lumo " + VERSION + "\n" + bm, { multiline: true }); et.preferredSize = [420, 90]; thisObj.layout.layout(true); } } catch (e2) {}
        alert("Trilomo Lumo " + VERSION + "\n\n" + bm + "\n\nPlease send a screenshot of this message (it is also in TrilomoLumo_ERROR.txt on your Desktop).");
    }
})(this);
