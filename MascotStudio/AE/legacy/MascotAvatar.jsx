/*  MascotAvatar.jsx  —  dockable panel for After Effects (CC 2018+)
    Install: copy to  ...\Adobe After Effects <ver>\Support Files\Scripts\ScriptUI Panels\
             Edit > Preferences > Scripting & Expressions > "Allow Scripts to Write Files and Access Network"
    Open:    Window > MascotAvatar.jsx

    Workflow
      1. Put your voice-over in a comp, select the audio layer.
      2. (optional) add layer markers on it:  face=kawaii hand=wave   /  emph=oo
      3. Press  "Lip-sync + build rig".  Python does alignment, then the panel builds
         comp MASCOT_RIG (drawn layers + MASCOT_CONTROL with all sliders) and adds it to your comp.
      4. Tweak by hand: Face / Mouth keys on MASCOT_CONTROL are plain hold keyframes.
         Hands are a cut-out puppet rendered by Python (with real in-betweens):
         change them with markers (hand=wave) and press the button again, or use
         "Hand override" for a static pose.
*/
(function (thisObj) {
    var VERSION = "1.0";
    var SET_KEY = "MascotAvatar";
    var CTRL = "MASCOT_CONTROL", RIG = "MASCOT_RIG";

    // ------------------------------------------------------------------ utils
    function getS(k, d) { return app.settings.haveSetting(SET_KEY, k) ? app.settings.getSetting(SET_KEY, k) : d; }
    function setS(k, v) { app.settings.saveSetting(SET_KEY, k, v); }
    function readFile(p) { var f = new File(p); f.encoding = "UTF-8"; if (!f.open("r")) return null; var s = f.read(); f.close(); return s; }
    function writeFile(p, s) { var f = new File(p); f.encoding = "UTF-8"; f.open("w"); f.write(s); f.close(); }
    function parseJSON(s) { return eval("(" + s + ")"); }
    function q(s) { return '"' + s + '"'; }
    function esc(s) { return String(s).replace(/\\/g, "\\\\").replace(/"/g, '\\"').replace(/\r?\n/g, " "); }

    function findLayer(comp, name) { for (var i = 1; i <= comp.numLayers; i++) if (comp.layer(i).name == name) return comp.layer(i); return null; }
    function findComp(name) { for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it instanceof CompItem && it.name == name) return it; } return null; }
    function findFolder(name) { for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it instanceof FolderItem && it.name == name) return it; } return app.project.items.addFolder(name); }

    // ------------------------------------------------------------------ markers -> json
    function markersOf(layer) {
        var out = [], mk = layer.property("Marker");
        for (var i = 1; i <= mk.numKeys; i++) {
            var v = mk.keyValue(i);
            out.push('{"time":' + (mk.keyTime(i) - layer.startTime) + ',"duration":' + v.duration + ',"comment":"' + esc(v.comment) + '"}');
        }
        return "[" + out.join(",") + "]";
    }

    // ------------------------------------------------------------------ python
    function runPython(toolDir, audio, script, timeline, markersPath, outDir, extra) {
        var py = toolDir + "\\.venv\\Scripts\\python.exe";
        if (!new File(py).exists) { alert("Python tool not installed.\nRun INSTALL.bat in:\n" + toolDir); return false; }
        var cmd = q(py) + " " + q(toolDir + "\\mascot_app.py") + " --ae --no_preview --no_png --audio " + q(audio) + " --out " + q(outDir);
        if (script) cmd += " --script " + q(script);
        if (timeline) cmd += " --timeline " + q(timeline);
        if (markersPath) cmd += " --markers " + q(markersPath);
        cmd += " " + extra;
        var log = outDir + "\\log.txt";
        var res = system.callSystem('cmd /c "' + cmd + ' > ' + q(log) + ' 2>&1"');
        if (!new File(outDir + "\\mascot_lipsync.json").exists) { alert("Lip-sync failed:\n" + (readFile(log) || res).slice(-1500)); return false; }
        return true;
    }

    // ------------------------------------------------------------------ rig building
    function addEffect(layer, match, name) { var e = layer.property("ADBE Effect Parade").addProperty(match); e.name = name; return e; }

    function addChoice(ctrl, name, items) {
        // Dropdown (AE 17.0.1+) with item names; falls back to a slider
        try {
            var e = addEffect(ctrl, "ADBE Dropdown Control", name);
            e.property(1).setPropertyParameters(items);
            return { prop: ctrl.property("ADBE Effect Parade").property(name).property(1), off: 1 };
        } catch (err) {
            var s = addEffect(ctrl, "ADBE Slider Control", name);
            return { prop: s.property(1), off: 0 };
        }
    }

    function setHoldKeys(prop, keys, off, fps) {
        while (prop.numKeys > 0) prop.removeKey(1);
        var t = [], v = [];
        for (var i = 0; i < keys.length; i++) { t.push(keys[i][0]); v.push(keys[i][1] + off); }
        if (!t.length) return;
        prop.setValuesAtTimes(t, v);
        for (var k = 1; k <= prop.numKeys; k++) prop.setInterpolationTypeAtKey(k, KeyframeInterpolationType.HOLD, KeyframeInterpolationType.HOLD);
    }

    function importSeq(firstPath, folder, cache) {
        if (cache[firstPath]) return cache[firstPath];
        var io = new ImportOptions(new File(firstPath)); io.sequence = true; io.forceAlphabetical = true;
        var it = app.project.importFile(io); it.parentFolder = folder;
        it.mainSource.alphaMode = AlphaMode.STRAIGHT; it.mainSource.conformFrameRate = 1;   // drawing i at i seconds
        cache[firstPath] = it; return it;
    }

    function importPNG(path, folder, cache) {
        if (cache[path]) return cache[path];
        var io = new ImportOptions(new File(path));
        var it = app.project.importFile(io); it.parentFolder = folder;
        it.mainSource.alphaMode = AlphaMode.STRAIGHT;
        cache[path] = it; return it;
    }

    function C(name) { return 'var c=thisComp.layer("' + CTRL + '");'; }

    function buildRig(data, fps, dur) {
        var ae = data.ae, P = ae.parts, dir = ae.parts_dir;
        var size = P.size;
        var rig = findComp(RIG);
        if (rig) { rig.duration = dur; rig.frameRate = fps; while (rig.numLayers) rig.layer(1).remove(); }
        else rig = app.project.items.addComp(RIG, size, size, 1, dur, fps);
        var folder = findFolder("Mascot Parts"), cache = {};
        // existing project items reuse
        for (var i = 1; i <= folder.numItems; i++) { var it = folder.item(i); if (it.file) cache[it.file.fsName] = it; }
        function L(file, name) {
            var it = importPNG(dir + "\\" + file, folder, cache);
            var l = rig.layers.add(it, dur); l.name = name; l.startTime = 0; return l;
        }
        function vis(layer, expr) { layer.property("ADBE Transform Group").property("ADBE Opacity").expression = expr; }

        // ---- control layer + sliders
        var ctrl = rig.layers.addNull(dur); ctrl.name = CTRL; ctrl.enabled = false;
        var H = addChoice(ctrl, "Hand", ae.hands), F = addChoice(ctrl, "Face", ae.faces), M = addChoice(ctrl, "Mouth", ae.mouths);
        var HO = addChoice(ctrl, "Hand override", ["auto (timeline)"].concat(ae.hands));
        var AR = addEffect(ctrl, "ADBE Slider Control", "Arms drawing");
        var BD = addEffect(ctrl, "ADBE Checkbox Control", "Body without arms");
        var B = addEffect(ctrl, "ADBE Checkbox Control", "Blink");
        var S = function (n, v) { var e = addEffect(ctrl, "ADBE Slider Control", n); e.property(1).setValue(v); return e; };
        S("Look X (-1..1)", 0); S("Look Y (-1..1)", 0);
        S("Lip-sync offset (frames)", 0); S("Mouth exaggeration %", 100);
        S("Emotion intensity %", 100); S("Head tilt", 0); S("Breathing", 1); S("Tremble", 0);
        S("Cheek blush %", 0); S("Anim fps", data.anim_fps || 12);
        setHoldKeys(H.prop, ae.keys.hand, H.off); setHoldKeys(F.prop, ae.keys.face, F.off);
        setHoldKeys(M.prop, ae.keys.mouth, M.off); setHoldKeys(B.property(1), ae.keys.blink, 0);
        setHoldKeys(AR.property(1), ae.keys.arms, 0); setHoldKeys(BD.property(1), ae.keys.body, 0);

        var hx = C() + 'var v=Math.round(c.effect("Hand")(1).value)-' + H.off + ';';
        var fx = C() + 'var v=Math.round(c.effect("Face")(1).value)-' + F.off + ';';
        var mx = C() + 'var o=c.effect("Lip-sync offset (frames)")(1).value*thisComp.frameDuration;' +
                 'var m=Math.round(c.effect("Mouth")(1).valueAtTime(time-o))-' + M.off + ';';
        var nf = P.faces.length;

        // stack is built bottom -> top (each add goes on top)
        var i, l;
        // puppet arms: override (static pose) or the timeline's drawing index
        var hn = []; for (i = 0; i < ae.hands.length; i++) hn.push('"' + ae.hands[i] + '"');
        var ox = C() + 'var hn=[' + hn.join(",") + '];var ov=Math.round(c.effect("Hand override")(1).value)-' + HO.off + ';' +
                 'var cr=(ov>0&&hn[ov-1]=="crossed");' +
                 'var ai=(ov>0)?(cr?0:ov):Math.round(c.effect("Arms drawing")(1).value);' +
                 'var nb=(ov>0)?(!cr):(c.effect("Body without arms")(1).value>0);';
        var A = ae.arms;
        function armsLayer(first, name) {
            var it = importSeq(A.dir + "\\" + first, folder, cache);
            var l = rig.layers.add(it, dur); l.name = name; l.startTime = 0;
            l.timeRemapEnabled = true;
            var tr = l.property("ADBE Time Remapping");
            while (tr.numKeys > 1) tr.removeKey(tr.numKeys);
            tr.expression = ox + 'ai+0.5';
            l.outPoint = dur;
            return l;
        }
        l = armsLayer(A.back_first, "arms (behind body)"); vis(l, fx + 'var f=v;' + ox + '(f<' + nf + '&&nb)?100:0');
        l = L(P.bodies[0], "body (original, crossed arms)"); vis(l, fx + 'var f=v;' + ox + '(f<' + nf + '&&!nb)?100:0');
        l = L(P.bodies[1], "body (arms removed)"); vis(l, fx + 'var f=v;' + ox + '(f<' + nf + '&&nb)?100:0');
        // neutral face under everything (emotion intensity fades to it)
        var ni = 0; for (i = 0; i < nf; i++) if (P.faces[i].name == "normal") ni = i;
        l = L(P.faces[ni].face, "face base (normal)"); vis(l, fx + 'v<' + nf + '?100:0');
        for (i = 0; i < nf; i++) {
            var fa = P.faces[i];
            l = L(fa.face, "face " + fa.name);
            vis(l, fx + 'v==' + i + '?c.effect("Emotion intensity %")(1).value:0');
            if (fa.pupils) {
                var pu = L(fa.pupils, "pupils " + fa.name);
                vis(pu, fx + 'v==' + i + '?100:0');
                pu.property("ADBE Transform Group").property("ADBE Position").expression =
                    C() + 'value+[c.effect("Look X (-1..1)")(1)*18, c.effect("Look Y (-1..1)")(1)*12]';
                var mt = L(fa.eyematte, "eyematte " + fa.name);
                vis(mt, fx + 'v==' + i + '?100:0');
                mt.moveBefore(pu); pu.trackMatteType = TrackMatteType.ALPHA;
            }
        }
        // blush (cheeks)
        var bl = rig.layers.addShape(); bl.name = "blush";
        var cg = bl.property("ADBE Root Vectors Group");
        var cheeks = [[340, 370], [618, 366]];
        for (i = 0; i < 2; i++) {
            var g = cg.addProperty("ADBE Vector Group"); g.name = "cheek" + i;
            var el = g.property("ADBE Vectors Group").addProperty("ADBE Vector Shape - Ellipse");
            el.property("ADBE Vector Ellipse Size").setValue([62, 30]);
            el.property("ADBE Vector Ellipse Position").setValue(cheeks[i]);
            var fl = g.property("ADBE Vectors Group").addProperty("ADBE Vector Graphic - Fill");
            fl.property("ADBE Vector Fill Color").setValue([0.96, 0.55, 0.6]);
        }
        bl.property("ADBE Transform Group").property("ADBE Anchor Point").setValue([0, 0]);
        bl.property("ADBE Transform Group").property("ADBE Position").setValue([0, 0]);
        addEffect(bl, "ADBE Gaussian Blur 2", "soft").property(1).setValue(6);
        vis(bl, C() + 'c.effect("Cheek blush %")(1).value*0.8');
        // mouth erasers + mouths
        for (i = 0; i < nf; i++) { l = L(P.faces[i].erase, "mouthErase " + P.faces[i].name); vis(l, fx + mx + '(v==' + i + '&&m>0)?100:0'); }
        for (i = 1; i < P.mouths.length; i++) {
            l = L(P.mouths[i].file, "mouth " + P.mouths[i].name);
            vis(l, fx + mx + '(m==' + i + '&&v<' + nf + ')?100:0');
            var tr = l.property("ADBE Transform Group");
            tr.property("ADBE Anchor Point").setValue([482, 400]); tr.property("ADBE Position").setValue([482, 400]);
            tr.property("ADBE Scale").expression = C() + 'var s=c.effect("Mouth exaggeration %")(1).value; [s,s]';
        }
        // blink (only for faces that allow it)
        var allow = []; for (i = 0; i < nf; i++) allow.push(P.faces[i].blink ? 1 : 0);
        l = L(P.blink, "blink"); vis(l, fx + 'var a=[' + allow.join(",") + '];(c.effect("Blink")(1).value&&a[v])?100:0');
        // puppet arms in front of body + face
        l = armsLayer(A.front_first, "arms (front)"); vis(l, fx + 'var f=v;' + ox + '(f<' + nf + '&&nb)?100:0');
        // special full drawings (e.g. gigachad meme)
        for (i = 0; i < P.specials.length; i++) { l = L(P.specials[i].file, "special " + P.specials[i].name); vis(l, fx + 'v==' + (nf + i) + '?100:0'); }
        ctrl.moveToBeginning();
        return rig;
    }

    function placeRig(target, rig, audioLayer) {
        var l = findLayer(target, RIG);
        if (!l) {
            l = target.layers.add(rig); l.name = RIG;
            if (audioLayer) l.moveBefore(audioLayer);
            var s = Math.min(target.width, target.height) / rig.height * 0.6;
            l.property("ADBE Transform Group").property("ADBE Scale").setValue([s * 100, s * 100]);
            l.property("ADBE Transform Group").property("ADBE Position").setValue([target.width * 0.82, target.height * 0.62]);
        }
        l.startTime = audioLayer ? audioLayer.startTime : 0;
        var tr = l.property("ADBE Transform Group");
        var cc = 'var c=comp("' + RIG + '").layer("' + CTRL + '");var f=c.effect("Anim fps")(1).value;var t=Math.floor(time*f)/f;';
        tr.property("ADBE Anchor Point").setValue([rig.width / 2, rig.height * 0.92]);
        tr.property("ADBE Rotate Z").expression = cc + 'value+c.effect("Head tilt")(1).valueAtTime(t)';
        tr.property("ADBE Scale").expression = cc + 'var b=c.effect("Breathing")(1).value;[value[0], value[1]*(1+0.006*b*Math.sin(2*Math.PI*t/3.6))]';
        tr.property("ADBE Position").expression = cc + 'var a=c.effect("Tremble")(1).value; seedRandom(Math.floor(time*f),true); value+[random(-1,1),random(-1,1)]*a*2.5';
    }

    // ------------------------------------------------------------------ UI
    function buildUI(thisObj) {
        var w = (thisObj instanceof Panel) ? thisObj : new Window("palette", "Mascot Avatar " + VERSION, undefined, { resizeable: true });
        w.orientation = "column"; w.alignChildren = ["fill", "top"];
        function pathRow(label, key, folder) {
            var g = w.add("group"); g.add("statictext", undefined, label).preferredSize.width = 90;
            var e = g.add("edittext", undefined, getS(key, "")); e.preferredSize.width = 220;
            var b = g.add("button", undefined, "..."); b.preferredSize.width = 26;
            b.onClick = function () { var f = folder ? Folder.selectDialog(label) : File.openDialog(label); if (f) { e.text = f.fsName; setS(key, e.text); } };
            e.onChange = function () { setS(key, e.text); };
            return e;
        }
        var tool = pathRow("Tool folder", "tool", true);
        var script = pathRow("Script .txt", "script", false);
        var tl = pathRow("Timeline .txt", "timeline", false);
        var g2 = w.add("group");
        g2.add("statictext", undefined, "Timing");
        var timing = g2.add("dropdownlist", undefined, ["mixed 12/18", "12", "18", "6"]); timing.selection = 0;
        g2.add("statictext", undefined, "Transition s");
        var trans = g2.add("edittext", undefined, getS("trans", "0.25")); trans.preferredSize.width = 40;
        var g3 = w.add("group");
        g3.add("statictext", undefined, "Exaggeration");
        var exg = g3.add("edittext", undefined, getS("exg", "1.0")); exg.preferredSize.width = 40;
        g3.add("statictext", undefined, "Blink rate");
        var blr = g3.add("edittext", undefined, getS("blr", "1.0")); blr.preferredSize.width = 40;
        var useMk = w.add("checkbox", undefined, "Use layer markers of the audio layer"); useMk.value = true;
        var go = w.add("button", undefined, "Lip-sync + build rig");
        var rebuild = w.add("button", undefined, "Rebuild rig from last JSON");
        var relight = w.add("button", undefined, "Add relight (MascotRelight.jsx)");
        var info = w.add("statictext", undefined, "Select the voice layer, then press the button.", { multiline: true });
        info.preferredSize.height = 40;

        function opts() {
            var t = timing.selection.text, a = 12, l = 18;
            if (t != "mixed 12/18") { a = parseInt(t, 10); l = a; }
            setS("trans", trans.text); setS("exg", exg.text); setS("blr", blr.text);
            return "--anim_fps " + a + " --lip_fps " + l + " --transition " + trans.text + " --exaggeration " + exg.text + " --blink_rate " + blr.text;
        }

        go.onClick = function () {
            var comp = app.project.activeItem;
            if (!(comp instanceof CompItem)) { alert("Open your comp first."); return; }
            var al = comp.selectedLayers.length ? comp.selectedLayers[0] : null;
            if (!al || !al.hasAudio || !al.source || !al.source.file) { alert("Select the voice-over (audio) layer."); return; }
            var outDir = Folder.temp.fsName + "\\mascot_" + al.source.id;
            new Folder(outDir).create();
            var mkPath = null;
            if (useMk.value && al.property("Marker").numKeys) { mkPath = outDir + "\\markers.json"; writeFile(mkPath, markersOf(al)); }
            info.text = "Running lip-sync... (AE waits until Python is done)"; w.layout.layout(true);
            fps = comp.frameRate;
            var ok = runPython(tool.text, al.source.file.fsName, script.text, tl.text, mkPath, outDir, opts() + " --fps " + Math.round(comp.frameRate));
            if (!ok) { info.text = "Failed (see message)."; return; }
            setS("last", outDir + "\\mascot_lipsync.json");
            build(comp, al);
        };
        function build(comp, al) {
            var data = parseJSON(readFile(getS("last", "")));
            app.beginUndoGroup("Mascot rig");
            var rig = buildRig(data, comp.frameRate, Math.max(data.duration + 0.5, 1));
            placeRig(comp, rig, al);
            app.endUndoGroup();
            info.text = "Done. Edit Face / Mouth keys (or Hand override) on " + CTRL + " inside " + RIG + ".";
        }
        rebuild.onClick = function () {
            var comp = app.project.activeItem;
            if (!(comp instanceof CompItem) || !getS("last", "")) { alert("Open the comp / run lip-sync once first."); return; }
            build(comp, comp.selectedLayers.length ? comp.selectedLayers[0] : null);
        };
        relight.onClick = function () {
            var f = new File(tool.text + "\\AE\\MascotRelight.jsx");
            if (!f.exists) { alert("MascotRelight.jsx not found in " + f.fsName); return; }
            var rig = findComp(RIG); if (rig) rig.openInViewer();
            $.evalFile(f);
        };
        w.onResizing = w.onResize = function () { this.layout.resize(); };
        if (w instanceof Window) { w.center(); w.show(); } else w.layout.layout(true);
        return w;
    }
    var fps = 30;
    buildUI(thisObj);
})(this);
