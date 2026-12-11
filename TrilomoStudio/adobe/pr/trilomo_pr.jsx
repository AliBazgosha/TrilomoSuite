/*  Trilomo Studio -> Premiere Pro (ExtendScript side of the CEP panel)  - phase 4
    Loaded by the CEP panel with $.evalFile; every call:  TRILOMO_PR.call("op", "<json args>")  -> JSON string.
    Never throws.  ES3 only.  Keep ASCII.                                                                        */
var TRILOMO_PR = (function () {
    var T = {};
    function q(s) {
        s = String(s); var o = '"';
        for (var i = 0; i < s.length; i++) {
            var c = s.charAt(i), n = s.charCodeAt(i);
            if (c === '"' || c === '\\') o += '\\' + c;
            else if (n < 32 || n > 126) { var h = n.toString(16); while (h.length < 4) h = '0' + h; o += '\\u' + h; }
            else o += c;
        }
        return o + '"';
    }
    function J(v) {
        if (v === null || v === undefined) return 'null';
        var t = typeof v;
        if (t === 'number') return isFinite(v) ? String(v) : 'null';
        if (t === 'boolean') return v ? 'true' : 'false';
        if (t === 'string') return q(v);
        if (v instanceof Array) { var a = []; for (var i = 0; i < v.length; i++) a.push(J(v[i])); return '[' + a.join(',') + ']'; }
        var p = []; for (var k in v) if (v.hasOwnProperty(k)) p.push(q(k) + ':' + J(v[k]));
        return '{' + p.join(',') + '}';
    }
    function norm(p) { return String(p || '').replace(/\\/g, '/').toLowerCase(); }
    function seqs() {
        var o = [], s = app.project.sequences;
        for (var i = 0; i < s.numSequences; i++) o.push(s[i]);
        return o;
    }
    function seqByName(name) {
        var all = seqs(), hit = null;
        for (var i = 0; i < all.length; i++) if (all[i].name === name) hit = all[i];
        return hit;
    }
    function findBin(name) {
        var r = app.project.rootItem;
        for (var i = 0; i < r.children.numItems; i++) {
            var c = r.children[i];
            if (c && c.type === ProjectItemType.BIN && c.name === name) return c;
        }
        r.createBin(name);
        for (var j = 0; j < r.children.numItems; j++) {
            var d = r.children[j];
            if (d && d.type === ProjectItemType.BIN && d.name === name) return d;
        }
        return r;
    }
    function findByPath(item, path) {
        var n = norm(path);
        for (var i = 0; i < item.children.numItems; i++) {
            var c = item.children[i];
            if (!c) continue;
            if (c.type === ProjectItemType.BIN) { var h = findByPath(c, path); if (h) return h; }
            else { try { if (norm(c.getMediaPath()) === n) return c; } catch (e) {} }
        }
        return null;
    }

    T.ping = function () {
        var s = app.project ? app.project.activeSequence : null;
        return { ok: true, app: app.version, project: app.project ? app.project.name : null, path: app.project ? app.project.path : null,
                 seq: s ? s.name : null, panel: 'cep' };
    };

    T.project = function (a) {
        if (app.project && norm(app.project.path) === norm(a.path)) return { ok: true, same: true };
        var f = new File(a.path);
        if (f.exists) { app.openDocument(f.fsName, true, true, true); }
        else {
            if (!f.parent.exists) f.parent.create();
            if (!app.newProject(f.fsName)) return { ok: false, msg: 'newProject failed' };
        }
        return { ok: true, path: app.project.path };
    };

    T.build = function (a) {                            // import the Final Cut XML -> a new sequence, open it
        var bin = findBin(a.bin || 'Trilomo');
        var before = {}, all = seqs(), i;
        for (i = 0; i < all.length; i++) before[all[i].sequenceID] = 1;
        if (!app.project.importFiles([a.xml], true, bin, false)) return { ok: false, msg: 'importFiles(xml) failed' };
        var made = [];
        all = seqs();
        for (i = 0; i < all.length; i++) if (!before[all[i].sequenceID]) made.push(all[i]);
        var s = made.length === 1 ? made[0] : null;
        if (!s) return { ok: false, msg: 'the XML was imported but no sequence appeared' };
        try { if (a.name && s.name !== a.name) s.name = a.name; } catch (e) {}
        app.project.openSequence(s.sequenceID);
        return { ok: true, seq: s.name, made: made.length, sequence_id: String(s.sequenceID), project_path: app.project.path };
    };

    T.captions = function (a) {                         // SRT -> caption track of the sequence
        var s = (a.seq && seqByName(a.seq)) || app.project.activeSequence;
        if (!s) return { ok: false, msg: 'no sequence' };
        var bin = findBin(a.bin || 'Trilomo');
        var it = findByPath(app.project.rootItem, a.srt);
        if (!it) {
            app.project.importFiles([a.srt], true, bin, false);
            it = findByPath(app.project.rootItem, a.srt);
        }
        if (!it) return { ok: false, msg: 'SRT import failed' };
        if (typeof s.createCaptionTrack !== 'function') return { ok: false, msg: 'createCaptionTrack missing: drag the SRT from the bin onto the timeline' };
        var fmt = (typeof Sequence !== 'undefined' && Sequence.CAPTION_FORMAT_SUBTITLE !== undefined) ? Sequence.CAPTION_FORMAT_SUBTITLE : 'Subtitle';
        s.createCaptionTrack(it, 0, fmt);
        return { ok: true };
    };

    T['import'] = function (a) {
        var ok = app.project.importFiles(a.files, true, findBin(a.bin || 'Trilomo'), false);
        return { ok: !!ok };
    };

    T['export'] = function (a) {
        if (!app.project || !a.project_path || norm(app.project.path) !== norm(a.project_path) || !a.sequence_id)
            return { ok: false, msg: 'Open the Premiere project that contains the verified sequence.' };
        var all = seqs(), s = null;
        for (var i = 0; i < all.length; i++) {
            if (String(all[i].sequenceID) === a.sequence_id) { s = all[i]; break; }
        }
        if (!s) return { ok: false, msg: 'Verified sequence is missing.' };
        var f = new File(a.out); if (!f.parent.exists) f.parent.create();
        if (a.mode === 'direct') {
            var r = s.exportAsMediaDirect(f.fsName, a.preset, app.encoder.ENCODE_ENTIRE);
            return { ok: true, out: f.fsName, direct: true, r: String(r) };
        }
        app.encoder.launchEncoder();
        var id = app.encoder.encodeSequence(s, f.fsName, a.preset, app.encoder.ENCODE_ENTIRE, 1);
        app.encoder.startBatch();
        return { ok: true, out: f.fsName, job: String(id) };
    };

    T.save = function () { app.project.save(); return { ok: true }; };

    T.call = function (op, argsJson) {
        var res;
        try {
            var a = argsJson ? eval('(' + argsJson + ')') : {};
            if (!T.hasOwnProperty(op) || op === 'call') res = { ok: false, err: 'nofn', msg: op };
            else res = T[op](a || {});
        } catch (e) {
            res = { ok: false, err: 'jsx', msg: String(e.message || e) + (e.line ? ' (line ' + e.line + ')' : '') };
        }
        return J(res);
    };
    return T;
})();
'TRILOMO_PR loaded';
