/*  Trilomo 1.5 - the cut-out puppet in After Effects.
    TrilomoPuppet.build(comp, L, mediaFolder, folder)  : adds the puppet of one shot into comp (used by the Trilomo bridge, rigShot)
    TrilomoPuppet.standalone(data)                      : File > Scripts > Run Script File (build_in_ae.jsx of a shot)
    L = data.layers (puppet.ae_layers):
      root null at the feet (position / scale keys)                       -> "PUPPET root"
      parts: one layer per bone, DUIK names, anchor = the joint, parented on the parent bone, rotation keys (the same keys as the preview)
      face: each slot (eyes, brows, mouth) is a precomp with one state per frame, switched by Time Remap HOLD keys
            (change a key's value = another state), pupils are masked by the eye white and move with the gaze.
    ES3 only, keep this file ASCII.                                                                                     */
var TrilomoPuppet = (function () {
    var P = {};
    var cache = {};

    function freeName(name) {
        var n = name, i = 2, ok = false;
        while (!ok) {
            ok = true;
            for (var k = 1; k <= app.project.numItems; k++) { if (app.project.item(k).name === n) { ok = false; break; } }
            if (!ok) n = name + " " + (i++);
        }
        return n;
    }
    function footage(path, folder) {
        if (!path) return null;
        var k = String(path).toLowerCase();
        if (cache[k]) { try { if (cache[k].name) return cache[k]; } catch (e) {} }
        var f = new File(path);
        if (!f.exists) return null;
        var io = new ImportOptions(f);
        if (io.canImportAs(ImportAsType.FOOTAGE)) io.importAs = ImportAsType.FOOTAGE;
        var it = app.project.importFile(io);
        if (folder) it.parentFolder = folder;
        cache[k] = it;
        return it;
    }
    function tr(L) { return L.property("ADBE Transform Group"); }
    function interp(prop, k, how) {
        try {
            if (how === "hold") prop.setInterpolationTypeAtKey(k, KeyframeInterpolationType.HOLD);
            else if (how === "lin") prop.setInterpolationTypeAtKey(k, KeyframeInterpolationType.LINEAR);
            else {
                var dims = 1;
                if (prop.propertyValueType === PropertyValueType.TwoD) dims = 2;
                if (prop.propertyValueType === PropertyValueType.ThreeD) dims = 3;
                var e = new KeyframeEase(0, 50), a = [];
                for (var d = 0; d < dims; d++) a.push(e);
                prop.setTemporalEaseAtKey(k, a, a);
            }
        } catch (x) {}
    }
    function keys(prop, list, mapFn, holdAll) {      // list: [[t, v, how?]]
        if (!list || !list.length) return;
        for (var i = 0; i < list.length; i++) {
            var v = mapFn ? mapFn(list[i][1]) : list[i][1];
            prop.setValueAtTime(list[i][0], v);
        }
        for (var k = 1; k <= prop.numKeys; k++) interp(prop, k, holdAll ? "hold" : (list[k - 1] && list[k - 1][2]) || "ease");
    }
    function sameSize(frames, fn) {
        var w = 4, h = 4;
        for (var i = 0; i < frames.length; i++) {
            var f = fn(frames[i]);
            if (f) { w = Math.max(w, f.width); h = Math.max(h, f.height); }
        }
        return [w, h];
    }
    // a state-switching precomp: frame i = state i (each state centred)
    function stateComp(name, frames, pick, media, folder, fps) {
        var srcs = [], i;
        for (i = 0; i < frames.length; i++) srcs.push(footage(pick(frames[i]), media));
        var wh = sameSize(srcs, function (f) { return f; });
        var n = Math.max(1, frames.length);
        var c = app.project.items.addComp(freeName(name), wh[0], wh[1], 1, n / fps, fps);
        c.parentFolder = folder;
        for (i = 0; i < frames.length; i++) {
            if (!srcs[i]) continue;
            var L = c.layers.add(srcs[i]);
            L.name = frames[i].state;
            L.startTime = 0; L.inPoint = i / fps; L.outPoint = (i + 1) / fps;
            tr(L).property("ADBE Position").setValue([wh[0] / 2, wh[1] / 2]);
        }
        return c;
    }
    function remapLayer(comp, pc, name, idxKeys, dur, fps) {
        var L = comp.layers.add(pc);
        L.name = name;
        L.timeRemapEnabled = true;
        var R = L.property("ADBE Time Remapping");
        while (R.numKeys > 0) R.removeKey(1);
        var list = idxKeys && idxKeys.length ? idxKeys : [[0, 0]];
        for (var i = 0; i < list.length; i++) R.setValueAtTime(list[i][0], list[i][1] / fps);
        for (var k = 1; k <= R.numKeys; k++) interp(R, k, "hold");
        L.startTime = 0; L.inPoint = 0; L.outPoint = dur;
        return L;
    }
    function place(L, parent, pos, scale, posK, scK, holdPos) {
        L.parent = parent;
        var t = tr(L);
        t.property("ADBE Position").setValue(pos);
        t.property("ADBE Scale").setValue(scale);
        if (posK && posK.length > 1) keys(t.property("ADBE Position"), posK, null, holdPos);
        if (scK && scK.length > 1) keys(t.property("ADBE Scale"), scK, null, false);
    }

    P.build = function (comp, L, media, folder, onTop) {
        cache = {};
        var fps = L.fps || comp.frameRate || 30, dur = Math.min(comp.duration, L.dur || comp.duration), n = 0, i, k;
        var root = comp.layers.addNull(dur);
        root.name = "PUPPET root";
        var rt = tr(root);
        rt.property("ADBE Anchor Point").setValue([50, 50]);  // a null is 100 x 100: its centre sits on the feet
        rt.property("ADBE Position").setValue(L.root.pos);
        keys(rt.property("ADBE Position"), L.root.pos_k);
        keys(rt.property("ADBE Scale"), L.root.scale_k);
        var off = [-50, -50];                                 // children of the null: null space = its 100 x 100 box, origin at its corner
        var byName = {}, order = L.parts.slice(0);
        // layers are created bottom -> top (z order); face layers go right above their host bone
        var created = [];
        for (i = 0; i < order.length; i++) {
            var p = order[i], f = footage(p.file, media), lay;
            if (!f) continue;
            if (p.seq && p.seq.frames && p.seq.frames.length) {   // 1.5.1: the head with its moving mouth = a time-remapped sequence
                var jc = stateComp(p.name + " mouth", p.seq.frames, function (fr) { return fr.file; }, media, folder, fps);
                lay = remapLayer(comp, jc, p.name, p.seq.idx_k, dur, fps);
            } else {
                lay = comp.layers.add(f, dur);
            }
            lay.name = p.name;
            lay.startTime = 0; lay.inPoint = 0; lay.outPoint = dur;
            tr(lay).property("ADBE Anchor Point").setValue(p.anchor);
            byName[p.name] = lay;
            created.push([p, lay]);
            n++;
        }
        // parenting needs the parent layer to exist: second pass, parents first (they are all created now)
        for (i = 0; i < created.length; i++) {
            var q = created[i][0], ly = created[i][1];
            var par = q.parent && byName[q.parent] ? byName[q.parent] : root;
            var pos = q.parent && byName[q.parent] ? q.pos : [q.pos[0] - off[0], q.pos[1] - off[1]];
            ly.parent = par;
            var t = tr(ly);
            t.property("ADBE Position").setValue(pos);
            t.property("ADBE Scale").setValue([q.scale, q.scale]);
            if (q.pos_k && q.pos_k.length) {
                var pk = [];
                for (k = 0; k < q.pos_k.length; k++) {
                    var v = q.pos_k[k][1];
                    pk.push([q.pos_k[k][0], par === root ? [v[0] - off[0], v[1] - off[1]] : v, q.pos_k[k][2]]);
                }
                keys(t.property("ADBE Position"), pk);
            }
            var rot = t.property("ADBE Rotate Z");
            keys(rot, q.rot_k);
            try {                                              // the joint limit, as an expression you can switch off
                rot.expression = "clamp(value, " + q.limit[0] + ", " + q.limit[1] + ")";
            } catch (e1) {}
        }
        // stacking: the created order is bottom -> top; AE puts each new layer on top, so move every layer in turn to the top
        for (i = 0; i < created.length; i++) created[i][1].moveToBeginning();
        root.moveToBeginning();
        var F = L.face;
        if (F && byName[F.host]) {
            var host = byName[F.host], above = host, s, pc, fl;
            var fd = app.project.items.addFolder(freeName((comp.name || "puppet") + " face kit"));
            fd.parentFolder = folder;
            var put = function (lay) { lay.moveBefore(above); above = lay; n++; };
            for (i = 0; i < F.slots.length; i++) {
                s = F.slots[i];
                if (s.kind === "eye") {
                    var pu = null;
                    for (k = 0; k < F.pupils.length; k++) if ("eye_" + F.pupils[k].side === s.slot) pu = F.pupils[k];
                    var cFill = stateComp(s.slot + " white", s.frames, function (x) { return x.fill; }, media, fd, fps);
                    var cLine = stateComp(s.slot + " line", s.frames, function (x) { return x.line; }, media, fd, fps);
                    var white = remapLayer(comp, cFill, s.slot + " white", s.idx_k, dur, fps);
                    place(white, host, s.pos, s.scale, s.pos_k, s.scale_k, false); put(white);
                    if (pu) {
                        var cPu = stateComp("pupil_" + pu.side, pu.frames, function (x) { return x.file; }, media, fd, fps);
                        var pl = remapLayer(comp, cPu, "pupil_" + pu.side, pu.idx_k, dur, fps);
                        place(pl, host, pu.pos, pu.scale, pu.pos_k, pu.scale_k, false); put(pl);
                        var matte = remapLayer(comp, cFill, s.slot + " white (matte)", s.idx_k, dur, fps);
                        place(matte, host, s.pos, s.scale, s.pos_k, s.scale_k, false); put(matte);
                        try { pl.trackMatteType = TrackMatteType.ALPHA; } catch (e2) {}   // the pupil only shows inside the eye white
                    }
                    var line = remapLayer(comp, cLine, s.slot, s.idx_k, dur, fps);
                    place(line, host, s.pos, s.scale, s.pos_k, s.scale_k, false); put(line);
                } else {
                    pc = stateComp(s.slot, s.frames, function (x) { return x.file; }, media, fd, fps);
                    fl = remapLayer(comp, pc, s.slot, s.idx_k, dur, fps);
                    place(fl, host, s.pos, s.scale, s.pos_k, s.scale_k, !!s.hold_pos); put(fl);
                }
            }
        }
        return n;
    };

    P.standalone = function (data) {
        app.beginUndoGroup("Trilomo puppet");
        try {
            if (!app.project) app.newProject();
            var L = data.layers, W = data.w || L.w, H = data.h || L.h, fps = L.fps || 30, dur = Math.max(0.5, L.dur || 3);
            var folder = app.project.items.addFolder(freeName("Trilomo puppet " + (data.name || "")));
            var media = app.project.items.addFolder(freeName("Trilomo puppet media"));
            media.parentFolder = folder;
            var comp = app.project.items.addComp(freeName((data.name || "shot") + " puppet"), W, H, 1, dur, fps);
            comp.parentFolder = folder;
            if (data.duik_id) comp.comment = data.duik_id;
            if (data.plate) {
                var pf = footage(data.plate, media);
                if (pf) {
                    var B = comp.layers.add(pf); B.name = "background";
                    var sc = Math.max(W / pf.width, H / pf.height) * 100;
                    tr(B).property("ADBE Scale").setValue([sc, sc]);
                    tr(B).property("ADBE Position").setValue([W / 2, H / 2]);
                    try { if (!pf.mainSource.isStill) { B.timeRemapEnabled = true; B.property("ADBE Time Remapping").expression = "loopOut('cycle')"; B.outPoint = dur; } } catch (e) {}
                }
            }
            var n = P.build(comp, L, media, folder);
            comp.openInViewer();
            alert("Trilomo: puppet ready (" + n + " layers). Rotate the bones, or change a face key's value to switch the state.");
        } catch (err) {
            alert("Trilomo puppet: " + err.toString());
        } finally {
            app.endUndoGroup();
        }
    };
    return P;
})();
