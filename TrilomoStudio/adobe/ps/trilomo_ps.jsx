/*  Trilomo Studio -> Photoshop bridge library  (phase 3)
    Loaded by every call:   var ARGS = {...}; $.evalFile(<this file>); TRILOMO.call("fn", ARGS);
    Every call writes its JSON result to ARGS.__out (UTF-8) and never throws, so Photoshop never shows the debugger.
    Nothing here changes Photoshop preferences permanently: dialogs / ruler / type units are restored after each call.
    ES3 / ExtendScript only. Keep this file ASCII.                                                                        */
var TRILOMO = (function () {
    var T = {};
    function cTID(s) { return charIDToTypeID(s); }
    function sTID(s) { return stringIDToTypeID(s); }

    /* ---------------------------------------------------------------- tiny JSON writer (ExtendScript has no JSON) */
    function q(s) {
        s = String(s);
        var o = '"';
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
        var p = [];
        for (var k in v) if (v.hasOwnProperty(k)) p.push(q(k) + ':' + J(v[k]));
        return '{' + p.join(',') + '}';
    }
    function writeOut(path, obj) {
        var f = new File(path);
        f.encoding = 'UTF-8';
        f.lineFeed = 'Unix';
        if (f.open('w')) { f.write(J(obj)); f.close(); }
    }

    /* ---------------------------------------------------------------- documents */
    function norm(p) { return String(p).replace(/\\/g, '/').toLowerCase(); }
    function findDoc(path) {
        var n = norm(new File(path).fsName);
        for (var i = 0; i < app.documents.length; i++) {
            var d = app.documents[i];
            try { if (norm(d.fullName.fsName) === n) return d; } catch (e) { /* unsaved document */ }
        }
        return null;
    }
    function openOrGet(path) {
        var d = findDoc(path);
        if (d) { app.activeDocument = d; return d; }
        var f = new File(path);
        if (!f.exists) throw new Error('file not found: ' + path);
        return app.open(f);
    }
    function prep(d) {
        if (d.mode !== DocumentMode.RGB) d.changeMode(ChangeMode.RGB);
        if (d.bitsPerChannel !== BitsPerChannelType.EIGHT) d.bitsPerChannel = BitsPerChannelType.EIGHT;
    }
    function ensureFolder(path) { var f = new File(path).parent; if (f && !f.exists) f.create(); }
    function savePSD(d, path) {
        ensureFolder(path);
        var o = new PhotoshopSaveOptions();
        o.embedColorProfile = true; o.layers = true; o.alphaChannels = true;
        d.saveAs(new File(path), o, false, Extension.LOWERCASE);
    }
    function exportPNG(d, path) {
        ensureFolder(path);
        var o = new PNGSaveOptions();
        o.compression = 6; o.interlaced = false;
        d.saveAs(new File(path), o, true, Extension.LOWERCASE);       // as a copy: the PSD stays the open document
    }
    function exportJPG(d, path, quality) {
        ensureFolder(path);
        var o = new JPEGSaveOptions();
        o.quality = quality || 10; o.embedColorProfile = true; o.formatOptions = FormatOptions.STANDARDBASELINE;
        d.saveAs(new File(path), o, true, Extension.LOWERCASE);
    }
    function saveDoc(d) { try { d.save(); } catch (e) { /* never saved yet: caller saves as */ throw e; } }
    // open the shot: the project PSD if it exists, otherwise the source image -> saved as the project PSD (source untouched)
    function shotDoc(a) {
        if (a.psd && new File(a.psd).exists) return openOrGet(a.psd);
        var d = openOrGet(a.src);
        prep(d);
        savePSD(d, a.psd);
        return d;
    }
    function bottomLayer(d) { return d.layers[d.layers.length - 1]; }
    function layerByName(d, re) {
        for (var i = 0; i < d.layers.length; i++) if (re.test(d.layers[i].name)) return d.layers[i];
        return null;
    }
    function hasSelection(d) { try { var b = d.selection.bounds; return b && b[2] > b[0]; } catch (e) { return false; } }
    function info(d) {
        return { name: d.name, w: Math.round(d.width.as('px')), h: Math.round(d.height.as('px')), layers: d.layers.length };
    }

    /* ---------------------------------------------------------------- action manager helpers */
    function selectSubject() {
        var ds = new ActionDescriptor();
        ds.putBoolean(sTID('sampleAllLayers'), false);
        executeAction(sTID('autoCutout'), ds, DialogModes.NO);
    }
    function maskFromSelection() {
        var d = new ActionDescriptor();
        d.putClass(cTID('Nw  '), cTID('Chnl'));
        var r = new ActionReference();
        r.putEnumerated(cTID('Chnl'), cTID('Chnl'), cTID('Msk '));
        d.putReference(cTID('At  '), r);
        d.putEnumerated(cTID('Usng'), cTID('UsrM'), cTID('RvlS'));
        executeAction(cTID('Mk  '), d, DialogModes.NO);
    }
    function contentAwareFill() {
        var d = new ActionDescriptor();
        d.putEnumerated(cTID('Usng'), cTID('FlCn'), sTID('contentAware'));
        d.putUnitDouble(cTID('Opct'), cTID('#Prc'), 100);
        d.putEnumerated(cTID('Md  '), cTID('BlnM'), cTID('Nrml'));
        executeAction(cTID('Fl  '), d, DialogModes.NO);
    }
    function placeEmbedded(path) {
        var d = new ActionDescriptor();
        d.putPath(cTID('null'), new File(path));
        d.putEnumerated(cTID('FTcs'), cTID('QCSt'), cTID('Qcsa'));
        executeAction(cTID('Plc '), d, DialogModes.NO);
    }
    function replaceContents(path) {
        var d = new ActionDescriptor();
        d.putPath(cTID('null'), new File(path));
        executeAction(sTID('placedLayerReplaceContents'), d, DialogModes.NO);
    }
    function rgb(hex) {
        hex = String(hex || '#ffffff').replace('#', '');
        if (hex.length === 3) hex = hex.charAt(0) + hex.charAt(0) + hex.charAt(1) + hex.charAt(1) + hex.charAt(2) + hex.charAt(2);
        return [parseInt(hex.substr(0, 2), 16) || 0, parseInt(hex.substr(2, 2), 16) || 0, parseInt(hex.substr(4, 2), 16) || 0];
    }
    function solid(hex) { var c = rgb(hex), s = new SolidColor(); s.rgb.red = c[0]; s.rgb.green = c[1]; s.rgb.blue = c[2]; return s; }
    function addStroke(px, hex) {                       // layer style "Stroke" (outside) on the active layer
        var c = rgb(hex);
        var d = new ActionDescriptor(), r = new ActionReference();
        r.putProperty(cTID('Prpr'), cTID('Lefx'));
        r.putEnumerated(cTID('Lyr '), cTID('Ordn'), cTID('Trgt'));
        d.putReference(cTID('null'), r);
        var fx = new ActionDescriptor();
        fx.putUnitDouble(cTID('Scl '), cTID('#Prc'), 100);
        var st = new ActionDescriptor();
        st.putBoolean(cTID('enab'), true);
        st.putEnumerated(cTID('Styl'), cTID('FStl'), cTID('OutF'));
        st.putEnumerated(cTID('PntT'), cTID('FrFl'), cTID('SClr'));
        st.putEnumerated(cTID('Md  '), cTID('BlnM'), cTID('Nrml'));
        st.putUnitDouble(cTID('Opct'), cTID('#Prc'), 100);
        st.putUnitDouble(cTID('Sz  '), cTID('#Pxl'), px);
        var col = new ActionDescriptor();
        col.putDouble(cTID('Rd  '), c[0]); col.putDouble(cTID('Grn '), c[1]); col.putDouble(cTID('Bl  '), c[2]);
        st.putObject(cTID('Clr '), cTID('RGBC'), col);
        fx.putObject(cTID('FrFX'), cTID('FrFX'), st);
        d.putObject(cTID('T   '), cTID('Lefx'), fx);
        executeAction(cTID('setd'), d, DialogModes.NO);
    }
    function coverLayer(d, L) {                         // scale + center a layer so it covers the whole canvas
        var b = L.bounds, lw = b[2].as('px') - b[0].as('px'), lh = b[3].as('px') - b[1].as('px');
        var W = d.width.as('px'), H = d.height.as('px');
        if (lw <= 0 || lh <= 0) return;
        var s = Math.max(W / lw, H / lh) * 100;
        L.resize(s, s, AnchorPosition.MIDDLECENTER);
        b = L.bounds;
        L.translate(W / 2 - (b[0].as('px') + b[2].as('px')) / 2, H / 2 - (b[1].as('px') + b[3].as('px')) / 2);
    }

    /* ---------------------------------------------------------------- commands */
    T.ping = function (a) {
        var act = null;
        try { if (app.documents.length) act = app.activeDocument.name; } catch (e) {}
        return { ok: true, version: app.version, docs: app.documents.length, active: act };
    };

    T.open = function (a) {                             // a: src, psd, png, front
        var made = !(a.psd && new File(a.psd).exists);
        var d = shotDoc(a);
        if (made && a.png) exportPNG(d, a.png);
        if (a.front) app.bringToFront();
        return { ok: true, made: made, doc: info(d) };
    };

    T.cutout = function (a) {                           // a: src, psd, png, subject, plate(bool+path), remove(bool)
        var d = shotDoc(a);
        var base = bottomLayer(d);
        if (base.isBackgroundLayer) base.isBackgroundLayer = false;
        if (/^(Background|Layer 0)$/.test(base.name)) base.name = 'Shot';
        // remove an older Trilomo cut so the command can be repeated
        var old = layerByName(d, /^Subject \(Trilomo\)$/); if (old) old.remove();
        old = layerByName(d, /^Clean plate \(Trilomo\)$/); if (old) old.remove();
        d.activeLayer = base;
        base.visible = true;
        selectSubject();
        if (!hasSelection(d)) return { ok: false, err: 'nosubject', msg: 'Select Subject found nothing' };
        var ch = d.channels.add(); ch.name = 'Trilomo subject';
        d.selection.store(ch);
        d.activeChannels = d.componentChannels;
        var plateL = null;
        if (a.plate) {                                  // clean background for parallax: subject area filled by content-aware fill
            plateL = base.duplicate();
            plateL.name = 'Clean plate (Trilomo)';
            d.activeLayer = plateL;
            d.selection.load(ch);
            d.selection.expand(new UnitValue(a.grow || 8, 'px'));
            contentAwareFill();
            d.selection.deselect();
        }
        var sub = base.duplicate();
        sub.move(d.layers[0], ElementPlacement.PLACEBEFORE);
        sub.name = 'Subject (Trilomo)';
        d.activeLayer = sub;
        d.selection.load(ch);
        maskFromSelection();
        d.selection.deselect();
        ch.remove();
        if (a.remove) { base.visible = false; if (plateL) plateL.visible = false; }
        // subject alone -> cutouts/<shot>_subject.png ; clean plate alone -> <shot>_plate.png
        var vis = [];
        for (var i = 0; i < d.layers.length; i++) vis.push(d.layers[i].visible);
        function only(L, path) {
            for (var i = 0; i < d.layers.length; i++) d.layers[i].visible = (d.layers[i] === L);
            exportPNG(d, path);
        }
        if (a.subject) only(sub, a.subject);
        if (plateL && a.plate_png) only(plateL, a.plate_png);
        for (var j = 0; j < d.layers.length; j++) d.layers[j].visible = vis[j];
        d.activeLayer = sub;
        saveDoc(d);
        if (a.png) exportPNG(d, a.png);
        if (a.front) app.bringToFront();
        return { ok: true, doc: info(d), plate: !!plateL };
    };

    T.actions = function (a) {                          // every action set + action loaded in the Actions panel
        var out = [], i = 1;
        while (i < 200) {
            var r = new ActionReference(), d;
            r.putIndex(cTID('ASet'), i);
            try { d = executeActionGet(r); } catch (e) { break; }
            var set = d.getString(cTID('Nm  '));
            var n = d.hasKey(cTID('NmbC')) ? d.getInteger(cTID('NmbC')) : 0;
            var acts = [];
            for (var j = 1; j <= n; j++) {
                var r2 = new ActionReference();
                r2.putIndex(cTID('Actn'), j);
                r2.putIndex(cTID('ASet'), i);
                try { acts.push(executeActionGet(r2).getString(cTID('Nm  '))); } catch (e2) {}
            }
            out.push({ set: set, actions: acts });
            i++;
        }
        return { ok: true, sets: out };
    };

    T.action = function (a) {                           // a: set, action, (src, psd, png) - no shot = the active document
        var d;
        if (a.psd || a.src) d = shotDoc(a);
        else { if (!app.documents.length) return { ok: false, err: 'nodoc', msg: 'no open document' }; d = app.activeDocument; }
        app.doAction(a.action, a.set);
        d = app.activeDocument;
        if (a.psd) { saveDoc(d); if (a.png) exportPNG(d, a.png); }
        if (a.front) app.bringToFront();
        return { ok: true, doc: info(d) };
    };

    T['export'] = function (a) {                        // a: psd, png | jpg, only_open
        var d = findDoc(a.psd), opened = false;
        if (!d) {
            if (a.only_open) return { ok: false, err: 'not_open' };
            d = app.open(new File(a.psd)); opened = true;
        }
        var keep = app.activeDocument;
        app.activeDocument = d;
        if (a.save && !opened) saveDoc(d);
        if (a.png) exportPNG(d, a.png);
        if (a.jpg) exportJPG(d, a.jpg, 10);
        if (opened) d.close(SaveOptions.DONOTSAVECHANGES);
        else try { app.activeDocument = keep; } catch (e) {}
        return { ok: true };
    };

    T.thumb = function (a) {                            // a: w, h, img, text, font, color, stroke, stroke_px, template, psd, jpg
        var d, txt = null;
        if (a.template && new File(a.template).exists) {
            d = app.open(new File(a.template));
            savePSD(d, a.psd);                          // the template file itself is never changed
            var so = null;
            for (var i = 0; i < d.layers.length; i++) {
                var L = d.layers[i];
                if (L.kind === LayerKind.TEXT && !txt && /title|text|matn/i.test(L.name)) txt = L;
                if (L.kind === LayerKind.SMARTOBJECT && !so && /image|photo|shot|img/i.test(L.name)) so = L;
            }
            if (!txt) for (var t2 = 0; t2 < d.layers.length; t2++) if (d.layers[t2].kind === LayerKind.TEXT) { txt = d.layers[t2]; break; }
            if (!so) for (var k = 0; k < d.layers.length; k++) if (d.layers[k].kind === LayerKind.SMARTOBJECT) { so = d.layers[k]; break; }
            if (so && a.img) { d.activeLayer = so; replaceContents(a.img); }
            if (txt && a.text) txt.textItem.contents = a.text;
        } else {
            d = app.documents.add(new UnitValue(a.w, 'px'), new UnitValue(a.h, 'px'), 72, 'thumbnail', NewDocumentMode.RGB, DocumentFill.BLACK);
            if (a.img) {
                placeEmbedded(a.img);
                var P = d.activeLayer; P.name = 'Image';
                coverLayer(d, P);
            }
            if (a.text) {
                txt = d.artLayers.add();
                txt.kind = LayerKind.TEXT;
                txt.name = 'TITLE';
                var ti = txt.textItem;
                ti.contents = a.text;
                try { ti.font = a.font || 'Impact'; } catch (e) { ti.font = 'ArialMT'; }
                ti.size = new UnitValue(Math.round(a.h * (a.w > a.h ? 0.2 : 0.09)), 'px');
                ti.color = solid(a.color || '#ffffff');
                ti.justification = Justification.CENTER;
                ti.capitalization = TextCase.ALLCAPS;
                ti.position = [new UnitValue(a.w / 2, 'px'), new UnitValue(a.h * (a.w > a.h ? 0.86 : 0.72), 'px')];
                var b = txt.bounds, tw = b[2].as('px') - b[0].as('px');
                if (tw > a.w * 0.9) { ti.size = new UnitValue(ti.size.as('px') * a.w * 0.9 / tw, 'px'); }
                d.activeLayer = txt;
                if (a.stroke_px) addStroke(a.stroke_px, a.stroke || '#000000');
            }
            savePSD(d, a.psd);
        }
        exportJPG(d, a.jpg, 10);
        if (a.front) app.bringToFront();
        return { ok: true, doc: info(d), text_layer: !!txt };
    };

    /* ---------------------------------------------------------------- entry point */
    T.call = function (name, a) {
        var res;
        var od = app.displayDialogs, ru = app.preferences.rulerUnits, tu = app.preferences.typeUnits;
        try {
            app.displayDialogs = DialogModes.NO;
            app.preferences.rulerUnits = Units.PIXELS;
            app.preferences.typeUnits = TypeUnits.PIXELS;
            if (!T.hasOwnProperty(name) || name === 'call') res = { ok: false, err: 'nofn', msg: name };
            else res = T[name](a || {});
        } catch (e) {
            res = { ok: false, err: 'jsx', msg: String(e.message || e) + (e.line ? ' (line ' + e.line + ')' : '') };
        }
        try { app.preferences.rulerUnits = ru; app.preferences.typeUnits = tu; app.displayDialogs = od; } catch (e2) {}
        if (a && a.__out) writeOut(a.__out, res);
        return 'done';
    };
    return T;
})();
