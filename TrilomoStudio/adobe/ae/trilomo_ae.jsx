/*  Trilomo Bridge for After Effects  - phase 5 (non-mascot motion)
    ScriptUI panel.  Polls %APPDATA%/Trilomo/bridge/ae for cmd_<n>.json, renames it to run_<n>.json while working,
    writes res_<n>.json.  beat.json = heartbeat for Trilomo.  The Mascot Studio panel is a separate panel and is not touched.
    ops: ping | build | open          ES3 only, keep this file ASCII.                                                        */
var TRILOMO_AE = (function () {
    var T = { ver: "0.5.1", busy: false, last: "", lastBeat: 0, ui: null };

    // ------------------------------------------------------------------ json
    function q(s) {
        s = String(s); var o = '"';
        for (var i = 0; i < s.length; i++) {
            var c = s.charAt(i), n = s.charCodeAt(i);
            if (c === '"' || c === "\\") o += "\\" + c;
            else if (n < 32 || n > 126) { var h = n.toString(16); while (h.length < 4) h = "0" + h; o += "\\u" + h; }
            else o += c;
        }
        return o + '"';
    }
    function J(v) {
        if (v === null || v === undefined) return "null";
        var t = typeof v;
        if (t === "number") return isFinite(v) ? String(v) : "null";
        if (t === "boolean") return v ? "true" : "false";
        if (t === "string") return q(v);
        if (v instanceof Array) { var a = []; for (var i = 0; i < v.length; i++) a.push(J(v[i])); return "[" + a.join(",") + "]"; }
        var p = []; for (var k in v) if (v.hasOwnProperty(k)) p.push(q(k) + ":" + J(v[k]));
        return "{" + p.join(",") + "}";
    }
    function readTxt(f) { f.encoding = "UTF-8"; if (!f.open("r")) return null; var s = f.read(); f.close(); return s; }
    function writeTxt(path, s) {
        var tmp = new File(path + ".tmp"); tmp.encoding = "UTF-8";
        if (!tmp.open("w")) return false; tmp.write(s); tmp.close();
        var dst = new File(path); if (dst.exists) dst.remove();
        return tmp.rename(dst.name);
    }

    // ------------------------------------------------------------------ bridge folder
    function bridgeDir() {
        var base = $.getenv("APPDATA") || Folder.userData.fsName;
        var f = new Folder(base + "/Trilomo/bridge/ae");
        if (!f.exists) { new Folder(base + "/Trilomo").create(); new Folder(base + "/Trilomo/bridge").create(); f.create(); }
        return f;
    }
    function canWrite() {
        try { return app.preferences.getPrefAsLong("Main Pref Section", "Pref_SCRIPTING_FILE_NETWORK_SECURITY") === 1; }
        catch (e) { return true; }
    }

    // ------------------------------------------------------------------ helpers
    function hex(c) {
        c = String(c || "#FFFFFF").replace("#", "");
        if (c.length === 3) c = c.charAt(0) + c.charAt(0) + c.charAt(1) + c.charAt(1) + c.charAt(2) + c.charAt(2);
        var n = parseInt(c, 16); if (isNaN(n)) n = 16777215;
        return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
    }
    function samePath(a, b) { return String(a || "").replace(/\\/g, "/").toLowerCase() === String(b || "").replace(/\\/g, "/").toLowerCase(); }
    function ensureProject(aep) {                          // our .aep open (never closes a different project silently)
        if (app.project && app.project.file && samePath(app.project.file.fsName, new File(aep).fsName)) return "same";
        var f = new File(aep);
        if (f.exists) { app.open(f); return "opened"; }
        if (!app.project || app.project.numItems > 0 || app.project.file) app.newProject();
        return "new";
    }
    function findFolder(name) {
        for (var i = 1; i <= app.project.numItems; i++) {
            var it = app.project.item(i);
            if (it instanceof FolderItem && it.name === name) return it;
        }
        return app.project.items.addFolder(name);
    }
    function findComp(name) {
        for (var i = 1; i <= app.project.numItems; i++) {
            var it = app.project.item(i);
            if (it instanceof CompItem && it.name === name) return it;
        }
        return null;
    }
    function freeName(name) {
        if (!findComp(name)) return name;
        for (var n = 2; n < 999; n++) if (!findComp(name + " v" + n)) return name + " v" + n;
        return name + " " + new Date().getTime();
    }
    var cache = {};
    function footage(path, folder) {
        var k = String(path).toLowerCase();
        if (cache[k]) { try { if (cache[k].name) return cache[k]; } catch (e) {} }
        var f = new File(path);
        if (!f.exists) return null;
        var io = new ImportOptions(f);
        if (io.canImportAs(ImportAsType.FOOTAGE)) io.importAs = ImportAsType.FOOTAGE;
        var it = app.project.importFile(io);
        it.parentFolder = folder;
        cache[k] = it;
        return it;
    }
    function ease(prop) {
        var e = new KeyframeEase(0, 60), dims = prop.value instanceof Array ? prop.value.length : 1, arr = [];
        for (var d = 0; d < (prop.propertyValueType === PropertyValueType.TwoD_SPATIAL || prop.propertyValueType === PropertyValueType.ThreeD_SPATIAL ? 1 : dims); d++) arr.push(e);
        for (var k = 1; k <= prop.numKeys; k++) { try { prop.setTemporalEaseAtKey(k, arr, arr); } catch (x) {} }
    }
    function cover(layer, W, H, extra) {                  // scale so the image covers the frame
        var src = layer.source, s = Math.max(W / src.width, H / src.height) * 100 * (extra || 1);
        return s;
    }
    function move(layer, kind, t0, t1, W, H, strength) {
        var tr = layer.property("ADBE Transform Group");
        var sc = tr.property("ADBE Scale"), ps = tr.property("ADBE Position");
        var base = cover(layer, W, H, 1.0), k = strength || 1;
        var z1 = 1 + 0.10 * k, dx = W * 0.05 * k;
        ps.setValue([W / 2, H / 2]);
        if (kind === "in") { sc.setValueAtTime(t0, [base, base]); sc.setValueAtTime(t1, [base * z1, base * z1]); ease(sc); }
        else if (kind === "out") { sc.setValueAtTime(t0, [base * z1, base * z1]); sc.setValueAtTime(t1, [base, base]); ease(sc); }
        else if (kind === "left" || kind === "right") {
            var zz = base * (1 + 0.12 * k), sgn = kind === "left" ? 1 : -1;
            sc.setValue([zz, zz]);
            ps.setValueAtTime(t0, [W / 2 + sgn * dx, H / 2]); ps.setValueAtTime(t1, [W / 2 - sgn * dx, H / 2]); ease(ps);
        } else sc.setValue([base, base]);
    }
    function trim(layer, t0, t1) { layer.startTime = 0; layer.inPoint = t0; layer.outPoint = t1; }
    function hold(prop) { for (var k = 1; k <= prop.numKeys; k++) { try { prop.setInterpolationTypeAtKey(k, KeyframeInterpolationType.HOLD); } catch (x) {} } }

    // 1.1: a living shot as its own precomp - plate loop, body (breathing + contact shadow), face stickers as separate layers
    function rigShot(comp, media, folder, s, st, end, W, H, fps) {
        var R = s.rig, d = Math.max(0.1, end - st), n = 0, k, t;
        var pc = app.project.items.addComp(freeName(s.key + " rig"), W, H, 1, d, fps);
        pc.parentFolder = folder;
        var pf = R.plate ? footage(R.plate, media) : null;
        if (pf) {
            var P = pc.layers.add(pf); P.name = "plate (live)";
            var z = (R.crop && R.crop.zoom) || 1, fx = R.crop && R.crop.fx != null ? R.crop.fx : 0.5, fy = R.crop && R.crop.fy != null ? R.crop.fy : 0.5;
            var sc = cover(P, W, H, z), ptr = P.property("ADBE Transform Group");
            ptr.property("ADBE Scale").setValue([sc, sc]);
            var pw = pf.width * sc / 100, ph = pf.height * sc / 100;
            ptr.property("ADBE Position").setValue([W / 2 + (0.5 - fx) * (pw - W), H / 2 + (0.5 - fy) * (ph - H)]);
            try { if (!pf.mainSource.isStill) { P.timeRemapEnabled = true; P.property("ADBE Time Remapping").expression = "loopOut('cycle')"; P.outPoint = d; } } catch (e1) {}
            n++;
        }
        if (R.puppet && R.puppet.layers) {                 // 1.5: the cut-out puppet (bones on joints + face kit states)
            if (typeof TrilomoPuppet === "undefined" && R.puppet_lib) { try { $.evalFile(new File(R.puppet_lib)); } catch (le) {} }
            if (typeof TrilomoPuppet === "undefined") throw new Error("no puppet lib");
            n += TrilomoPuppet.build(pc, R.puppet.layers, media, folder);
            var MP = comp.layers.add(pc); MP.name = s.key + " (puppet)";
            MP.startTime = st; MP.inPoint = st; MP.outPoint = end; MP.moveToEnd();
            return n;
        }
        var bf = footage(R.base, media);
        if (!bf) throw new Error("no base");
        var B = pc.layers.add(bf); B.name = "body";
        var tr = B.property("ADBE Transform Group"), S = R.scale;
        tr.property("ADBE Anchor Point").setValue([bf.width / 2, bf.height]);
        tr.property("ADBE Position").setValue([W / 2, H / 2 + bf.height * S / 200]);
        tr.property("ADBE Scale").setValue([S, S]);
        tr.property("ADBE Scale").expression = "var b = Math.sin(time * 2 * Math.PI / 3.7) * 1.1; [value[0], value[1] * (1 + b / 100)]";
        try {
            var ds = B.property("ADBE Effect Parade").addProperty("ADBE Drop Shadow");
            ds.property(2).setValue(55); ds.property(3).setValue(180); ds.property(4).setValue(H * 0.006); ds.property(5).setValue(W / 90);
        } catch (e2) {}
        n++;
        var parts = R.parts || [];
        for (var i = 0; i < parts.length; i++) {
            var q2 = parts[i], f = footage(q2.path, media);
            if (!f) continue;
            var L = pc.layers.add(f); L.name = q2.name;
            var lt = L.property("ADBE Transform Group");
            lt.property("ADBE Position").setValue([q2.x, q2.y]); lt.property("ADBE Scale").setValue([S, S]);
            L.parent = B;                                    // follows the breathing body
            var nm = q2.name, scp = lt.property("ADBE Scale"), op = lt.property("ADBE Opacity"), pos = lt.property("ADBE Position");
            if (nm.indexOf("eye_") === 0 || nm.indexOf("pupil_") === 0) {
                var s0 = scp.value;
                for (k = 0; k < (R.blinks || []).length; k++) {
                    t = R.blinks[k];
                    scp.setValueAtTime(t, s0); scp.setValueAtTime(t + 0.08, [s0[0], s0[1] * 0.08]); scp.setValueAtTime(t + 0.16, s0);
                }
            } else if (nm.indexOf("brow_") === 0) {
                var p0 = pos.value, up = 14;
                for (k = 0; k < (R.brows || []).length; k++) {
                    t = R.brows[k];
                    pos.setValueAtTime(Math.max(0, t - 0.15), p0); pos.setValueAtTime(t + 0.05, [p0[0], p0[1] - up]);
                    pos.setValueAtTime(t + 0.45, [p0[0], p0[1] - up]); pos.setValueAtTime(t + 0.9, p0);
                }
                ease(pos);
            } else if (nm === "mouth_open" || nm === "mouth") {
                var mk = R.mouth || [], open = nm === "mouth_open";
                op.setValueAtTime(0, open ? 0 : 100);
                for (k = 0; k < mk.length; k++) op.setValueAtTime(Math.max(0, mk[k][0]), (mk[k][1] ? open : !open) ? 100 : 0);
                hold(op);
            }
            n++;
        }
        var M = comp.layers.add(pc); M.name = s.key + " (live rig)";
        M.startTime = st; M.inPoint = st; M.outPoint = end; M.moveToEnd();
        return n;
    }

    // ------------------------------------------------------------------ ops
    var OPS = {};

    function scenePlanes(folder, media, shot, width, height, fps, duration) {
        var planes = app.project.items.addComp(freeName(shot.key + " - depth source"), width, height, 1, duration, fps);
        planes.parentFolder = folder;
        for (var index = 0; index < shot.scene_planes.length; index++) {
            var plane = shot.scene_planes[index];
            var source = footage(plane.path, media);
            if (!source) throw new Error(shot.key + ": " + plane.role + " missing");
            var layer = planes.layers.add(source);
            layer.name = plane.role;
            layer.property("ADBE Transform Group").property("ADBE Scale").setValue([width / source.width * 100, height / source.height * 100]);
        }
    }

    OPS.ping = function () {
        return { ok: true, app: app.version, project: app.project && app.project.file ? app.project.file.fsName : null, panel: "ae", ver: T.ver };
    };

    OPS.build = function (a) {
        app.beginUndoGroup("Trilomo build");
        try {
            var how = ensureProject(a.aep);
            cache = {};
            var folder = findFolder(a.folder || "Trilomo");
            var media = findFolder((a.folder || "Trilomo") + " media");
            media.parentFolder = folder;
            var W = a.w, H = a.h, fps = a.fps || 30, dur = Math.max(1, a.dur || 1);
            var comp = app.project.items.addComp(freeName(a.name || "Trilomo motion"), W, H, 1, dur, fps);
            comp.parentFolder = folder;
            comp.bgColor = [0, 0, 0];
            var n = 0, i, s, L;
            for (i = 0; i < a.shots.length; i++) {           // shots do not overlap in time; each goes to the bottom
                s = a.shots[i];
                var end = Math.min(s.end, dur), st = Math.max(0, s.start);
                if (end <= st) continue;
                if (s.scene_planes) scenePlanes(folder, media, s, W, H, fps, end - st);
                if (s.rig && (s.rig.base || s.rig.puppet)) {                  // 1.1: live rig precomp (falls back to parallax / still on any error)
                    try { n += rigShot(comp, media, folder, s, st, end, W, H, fps); continue; }
                    catch (re) { if (s.requires_actor) throw new Error(s.key + ": " + re.toString()); }
                }
                if (s.requires_actor && !s.rendered_scene) throw new Error(s.key + ": required rig missing");
                if (s.subject && s.plate) {                 // parallax: plate moves a little, subject a bit more
                    var pl = footage(s.plate, media), sb = footage(s.subject, media);
                    if (pl && sb) {
                        L = comp.layers.add(pl); L.name = s.key + " plate"; trim(L, st, end); move(L, s.move, st, end, W, H, 0.6); L.moveToEnd(); n++;
                        var L2 = comp.layers.add(sb); L2.name = s.key + " subject"; trim(L2, st, end); move(L2, s.move === "none" ? "none" : (s.move === "out" ? "out" : "in"), st, end, W, H, 1.4);
                        L2.moveBefore(L); n++;
                        continue;
                    }
                }
                var ft = footage(s.path, media);
                if (!ft) throw new Error(s.key + ": footage missing");
                L = comp.layers.add(ft); L.name = s.key; trim(L, st, end);
                if (!s.rendered_scene) move(L, s.move, st, end, W, H, 1);
                L.moveToEnd(); n++;
            }
            if (a.voice) {
                var vf = footage(a.voice, media);
                if (vf) { L = comp.layers.add(vf); L.name = "voice"; L.startTime = 0; L.moveToEnd(); n++; }
            }
            // 1.3.5: the Narrator's hand - the picture is already turned / scaled; position keys come from Trilomo (no animation work)
            var hands = a.hands || [], follow = null;
            for (i = 0; i < hands.length; i++) {
                var hq = hands[i], hf = footage(hq.path, media);
                if (!hf || !hq.keys || !hq.keys.length) continue;
                var HL = comp.layers.add(hf); HL.name = hq.name || ("Narrator hand " + (i + 1));
                HL.startTime = 0; HL.inPoint = Math.max(0, hq.start); HL.outPoint = Math.min(dur, hq.end + 0.04);
                var htr = HL.property("ADBE Transform Group");
                htr.property("ADBE Anchor Point").setValue([0, 0]);
                htr.property("ADBE Scale").setValue([100, 100]);
                var hp = htr.property("ADBE Position"), k;
                for (k = 0; k < hq.keys.length; k++) hp.setValueAtTime(hq.keys[k][0], [hq.keys[k][1], hq.keys[k][2]]);
                n++;
                if (hq.lumo && hq.lumo.length) {             // carry / push: a null that moves Lumo with the hand (parent Lumo's layer to it)
                    if (!follow) {
                        follow = comp.layers.addNull(dur); follow.name = "Lumo follows the hand (parent Lumo here)";
                        follow.property("ADBE Transform Group").property("ADBE Anchor Point").setValue([0, 0]);
                        follow.property("ADBE Transform Group").property("ADBE Position").setValue([0, 0]);
                    }
                    var fp = follow.property("ADBE Transform Group").property("ADBE Position");
                    fp.setValueAtTime(Math.max(0, hq.start - 0.04), [0, 0]);
                    for (k = 0; k < hq.lumo.length; k++) fp.setValueAtTime(hq.lumo[k][0], [hq.lumo[k][1], hq.lumo[k][2]]);
                    var last = hq.lumo[hq.lumo.length - 1];
                    fp.setValueAtTime(Math.min(dur, last[0] + 0.6), [last[1], last[2]]);
                    try { fp.setInterpolationTypeAtKey(fp.nearestKeyIndex(Math.min(dur, last[0] + 0.6)), KeyframeInterpolationType.HOLD, KeyframeInterpolationType.HOLD); } catch (he) {}
                    if (last[0] + 0.7 < dur) fp.setValueAtTime(last[0] + 0.7, [0, 0]);     // back home (a jump, off screen) for the next appearance
                }
            }
            var c = a.cap || {}, words = a.words || [];
            var max = Math.min(words.length, 600);
            for (i = 0; i < max; i++) {
                var w = words[i];
                if (!w.text || w.e <= w.t || w.t >= dur) continue;
                var tl = comp.layers.addText(String(w.text).toUpperCase());
                var prop = tl.property("ADBE Text Properties").property("ADBE Text Document"), td = prop.value;
                td.resetCharStyle();
                td.fontSize = c.size || 110;
                try { td.font = c.font || "Impact"; } catch (fe) {}
                td.applyFill = true; td.fillColor = hex(c.color || "#FFFFFF");
                if ((c.stroke_px || 0) > 0) { td.applyStroke = true; td.strokeColor = hex(c.stroke || "#000000"); td.strokeWidth = c.stroke_px; td.strokeOverFill = false; }
                td.justification = ParagraphJustification.CENTER_JUSTIFY;
                prop.setValue(td);
                tl.name = "cap " + (i + 1) + " " + String(w.text).substr(0, 20);
                var tr = tl.property("ADBE Transform Group");
                tr.property("ADBE Position").setValue([W / 2, H * (c.pos || 0.64)]);
                tl.startTime = 0; tl.inPoint = w.t; tl.outPoint = Math.min(w.e, dur);
                var sc = tr.property("ADBE Scale"), t1 = Math.min(w.t + 0.08, tl.outPoint);
                sc.setValueAtTime(w.t, [82, 82]); sc.setValueAtTime(t1, [100, 100]); ease(sc);
                n++;
            }
            var f = new File(a.aep);
            if (!f.parent.exists) f.parent.create();
            app.project.save(f);
            comp.openInViewer();
            return { ok: true, comp: comp.name, layers: n, how: how, aep: f.fsName };
        } finally { app.endUndoGroup(); }
    };

    OPS.open = function (a) {
        ensureProject(a.aep);
        var c = a.comp ? findComp(a.comp) : null;
        if (c) c.openInViewer();
        return { ok: true, comp: c ? c.name : null };
    };

    // ------------------------------------------------------------------ loop
    function beat() {
        var now = new Date().getTime();
        if (now - T.lastBeat < 1500) return;
        T.lastBeat = now;
        try {
            writeTxt(bridgeDir().fsName + "/beat.json", J({ t: now, ver: T.ver, app: app.version, busy: T.busy, last: T.last,
                project: app.project && app.project.file ? app.project.file.fsName : null }));
        } catch (e) {}
    }
    function setStatus(txt, ok) {
        if (!T.ui) return;
        try { T.ui.st.text = txt; T.ui.dot.text = ok ? "\u25CF connected" : "\u25CB waiting"; } catch (e) {}
    }
    T.tick = function () {
        if (T.busy) return;
        if (!canWrite()) { setStatus("Allow scripts: Edit > Preferences > Scripting & Expressions > Allow Scripts to Write Files and Access Network", false); return; }
        beat();
        var dir = bridgeDir(), list = dir.getFiles("cmd_*.json");
        if (!list || !list.length) return;
        list.sort(function (x, y) { return x.name < y.name ? -1 : 1; });
        var f = list[0], seq = f.name.replace(/^cmd_|\.json$/g, ""), run = new File(dir.fsName + "/run_" + seq + ".json");
        if (!f.rename(run.name)) return;
        var res, cmd = null;
        T.busy = true;
        try {
            var txt = readTxt(run);
            cmd = eval("(" + txt + ")");
            setStatus("working: " + cmd.op, true);
            if (!OPS.hasOwnProperty(cmd.op)) res = { ok: false, err: "nofn", msg: cmd.op };
            else res = OPS[cmd.op](cmd.args || {});
        } catch (e) {
            res = { ok: false, err: "jsx", msg: String(e.message || e) + (e.line ? " (line " + e.line + ")" : "") };
        }
        T.busy = false;
        writeTxt(dir.fsName + "/res_" + seq + ".json", J(res));
        try { run.remove(); } catch (e2) {}
        T.last = (cmd ? cmd.op : "?") + (res.ok ? " ok" : " failed");
        setStatus("last: " + T.last + (res.ok ? "" : " - " + (res.msg || res.err)), true);
        T.lastBeat = 0; beat();
    };

    function buildUI(host) {
        var w = (host instanceof Panel) ? host : new Window("palette", "Trilomo Bridge", undefined, { resizeable: true });
        w.orientation = "column"; w.alignChildren = ["fill", "top"]; w.margins = 10; w.spacing = 6;
        var hd = w.add("group"); hd.add("statictext", undefined, "Trilomo Bridge " + T.ver);
        var dot = hd.add("statictext", undefined, "\u25CB waiting"); dot.characters = 14;
        var st = w.add("statictext", undefined, "Keep this panel open (it can stay docked). Trilomo sends comps through it.", { multiline: true });
        st.preferredSize = [260, 46];
        var btn = w.add("button", undefined, "Test connection");
        btn.onClick = function () { T.lastBeat = 0; beat(); setStatus("heartbeat written to " + bridgeDir().fsName, true); };
        T.ui = { w: w, st: st, dot: dot };
        if (w instanceof Window) { w.center(); w.show(); } else { w.layout.layout(true); w.onResizing = w.onResize = function () { this.layout.resize(); }; }
    }

    T.start = function (host) {
        buildUI(host);
        if ($.global.TRILOMO_AE_TASK) { try { app.cancelTask($.global.TRILOMO_AE_TASK); } catch (e) {} }
        $.global.TRILOMO_AE_TASK = app.scheduleTask("TRILOMO_AE.tick()", 400, true);
        beat();
        setStatus("ready - waiting for Trilomo", true);
    };
    T._ops = OPS; T._json = J; T._hex = hex;
    return T;
})();
$.global.TRILOMO_AE = TRILOMO_AE;
if (!$.global.TRILOMO_AE_TEST) TRILOMO_AE.start($.global.TRILOMO_AE_HOST);
