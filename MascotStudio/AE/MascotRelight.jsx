/*  MascotRelight.jsx  —  After Effects 2023 (v23) or newer
    -----------------------------------------------------------------
    Builds a 2D relighting rig for the mascot using only built-in AE effects:
      * reads colour / direction / intensity of the light from the background layer (sampleImage)
      * cel shadow     = Channel Mixer (N·L on the normal map) + Levels
      * highlights     = Channel Mixer (N·H) + Levels  -> moves with the light, size = intensity,
                         colour = light colour (screened -> natural), only on glossy parts (gloss pass)
      * rim light      = Channel Mixer on the smooth normal map + Levels
      * fully opaque, line art on top
      * "Relight Amount %" master slider: 0 = original drawing, 100 = full relight (animatable)
      * works with a single PNG  OR  with an animated clip (PNG sequences made by the animation
        tools: pick the layer whose source is 00_original_cutout_0001.png … — import it with
        MascotClipImport.jsx; every pass is then imported as a matching sequence automatically)
    Your animation (transform, Puppet pins, Mesh Warp, masks …) is copied to every pass layer
    with expressions, so you animate ONE layer and every pass follows.

    HOW TO USE
      1. Put the "passes" folder next to this script (or pick it when asked).
      2. Open the comp that contains your animated mascot layer AND the background video.
      3. File > Scripts > Run Script File… > MascotRelight.jsx
      4. Pick the mascot layer + the background layer -> "Build / Rebuild".
      If you change the animation later (e.g. add new Puppet pins) just run it again -> Build / Rebuild.
*/
(function MascotRelight() {
    var TAG = "MASCOT_RELIGHT";
    var CTRL = "LIGHT_CONTROL";
    var PASS_FILES = {
        original: "00_original_cutout.png",
        albedo: "01_albedo_flat.png", line: "02_lineart.png", ao: "03_ao.png",
        normal: "04_normal.png", normalSmooth: "05_normal_smooth.png", gloss: "06_gloss_alpha.png"
    };

    var comp = app.project.activeItem;
    if (!(comp instanceof CompItem)) { alert("Open (activate) the comp with your mascot and background first."); return; }
    if (comp.numLayers < 2) { alert("The comp needs your mascot layer and a background layer."); return; }
    if (typeof comp.layer(1).setTrackMatte !== "function") {
        alert("This rig needs After Effects 2023 (v23) or newer (new track-matte system)."); return;
    }

    // ---------------------------------------------------------------- UI
    var names = [], i;
    for (i = 1; i <= comp.numLayers; i++) names.push(i + ": " + comp.layer(i).name);
    var w = new Window("dialog", "Mascot Relight");
    w.alignChildren = "fill";
    w.add("statictext", undefined, "Mascot layer (the one you animate):");
    var ddM = w.add("dropdownlist", undefined, names);
    w.add("statictext", undefined, "Background video layer (light is read from it):");
    var ddB = w.add("dropdownlist", undefined, names);
    var sel = comp.selectedLayers;
    ddM.selection = sel.length > 0 ? sel[0].index - 1 : 0;
    ddB.selection = sel.length > 1 ? sel[1].index - 1 : comp.numLayers - 1;
    var g = w.add("group");
    var bBuild = g.add("button", undefined, "Build / Rebuild", { name: "ok" });
    var bRemove = g.add("button", undefined, "Remove rig");
    g.add("button", undefined, "Cancel", { name: "cancel" });
    var action = null;
    bBuild.onClick = function () { action = "build"; w.close(1); };
    bRemove.onClick = function () { action = "remove"; w.close(1); };
    w.show();
    if (!action) return;

    var master = comp.layer(ddM.selection.index + 1);
    var bg = comp.layer(ddB.selection.index + 1);

    app.beginUndoGroup("Mascot Relight");
    try {
        removeRig(master);
        if (action === "remove") { restoreSource(master); return; }
        if (master === bg) { alert("Mascot and background must be different layers."); return; }
        if (!(master.source instanceof FootageItem)) {
            alert("The mascot layer must be a footage layer (the mascot PNG), not a precomp/shape.\n" +
                  "If your rig is a precomp, see the README (section: precomp rigs).");
            return;
        }
        build(master, bg);
    } catch (err) {
        alert("Mascot Relight error (line " + err.line + "):\n" + err.toString());
    } finally {
        app.endUndoGroup();
    }

    // ================================================================ BUILD
    function build(master, bg) {
        if (app.project.bitsPerChannel < 16) app.project.bitsPerChannel = 16;   // clean highlight edges
        var items = importPasses(master);
        if (!items) return;

        // remember the original source so "Remove rig" can put it back
        if (master.source.id !== items.albedo.id) {
            if (master.comment.indexOf("MR_ORIG:") < 0) master.comment = "MR_ORIG:" + master.source.id;
            master.replaceSource(items.albedo, false);
        }
        var mName = master.name;

        var C = buildController(master, bg);

        // ---- pass layers (duplicates of the master -> same animation). Created top-first; each
        //      duplicate lands directly above the master, so the final order is correct.
        var orig   = makePass(master, items.original,     "MR original (Relight Amount)");
        var celM   = makePass(master, items.normal,       "MR matte - cel (N.L)");
        var specM  = makePass(master, items.normal,       "MR matte - highlight (N.H)");
        var rimM   = makePass(master, items.normalSmooth, "MR matte - rim");
        var line   = makePass(master, items.line,         "MR line art");
        var rim    = makePass(master, items.albedo,       "MR rim light");
        var spec   = makePass(master, items.gloss,        "MR highlights");
        var ao     = makePass(master, items.ao,           "MR ambient occlusion");
        var shadow = makePass(master, items.albedo,       "MR shadow side");

        // ---- mattes
        dotMixer(celM,  "MR N.L",  "L");
        levels(celM,  "MR cel step",
            'var C=thisComp.layer("' + CTRL + '");(C.effect("Cel Threshold %")(1)-C.effect("Cel Softness %")(1))/100;',
            'var C=thisComp.layer("' + CTRL + '");(C.effect("Cel Threshold %")(1)+Math.max(0.05,C.effect("Cel Softness %")(1)))/100;');
        dotMixer(specM, "MR N.H",  "H");
        var specSize = 'var C=thisComp.layer("' + CTRL + '");var it=C.effect("Probe [x, y, intensity]")(1)[2];' +
            'var mn=C.effect("Highlight Size Min %")(1)/100, mx=C.effect("Highlight Size Max %")(1)/100;' +
            'var t=1-(mn+(mx-mn)*Math.pow(Math.max(0,it),1.5));var s=Math.max(0.0005,C.effect("Highlight Softness %")(1)/100);';
        levels(specM, "MR highlight step", specSize + 't-s;', specSize + 't+s;');
        dotMixer(rimM,  "MR rim dot", "Lrim");
        levels(rimM,  "MR rim step",
            'thisComp.layer("' + CTRL + '").effect("Rim Width %")(1)/100;',
            'thisComp.layer("' + CTRL + '").effect("Rim Width %")(1)/100+0.05;');

        // ---- colour layers
        diagMixer(master, "MR lit side (light colour)", "Lit Mult");
        diagMixer(shadow, "MR shadow colour", "Shadow Mult");
        shadow.setTrackMatte(celM, TrackMatteType.LUMA_INVERTED);

        ao.blendingMode = BlendingMode.MULTIPLY;
        ao.opacity.expression = 'thisComp.layer("' + CTRL + '").effect("AO Strength %")(1);';

        fill(spec, "MR highlight colour", 'thisComp.layer("' + CTRL + '").effect("Highlight Color")(1);');
        spec.blendingMode = BlendingMode.SCREEN;
        spec.opacity.expression = 'var C=thisComp.layer("' + CTRL + '");' +
            'C.effect("Highlight Opacity %")(1)*Math.min(1,C.effect("Probe [x, y, intensity]")(1)[2]*1.6);';
        spec.setTrackMatte(specM, TrackMatteType.LUMA);

        fill(rim, "MR rim colour", 'thisComp.layer("' + CTRL + '").effect("Rim Color")(1);');
        rim.opacity.expression = 'var C=thisComp.layer("' + CTRL + '");' +
            'C.effect("Rim Opacity %")(1)*C.effect("Probe [x, y, intensity]")(1)[2]*0.85;';
        rim.setTrackMatte(rimM, TrackMatteType.LUMA);

        // master mix: the untouched drawing on top, faded out by "Relight Amount %"
        orig.opacity.expression = '100-clamp(thisComp.layer("' + CTRL + '").effect("Relight Amount %")(1),0,100);';

        fill(line, "MR line colour", 'thisComp.layer("' + CTRL + '").effect("Line Color")(1);');

        celM.enabled = false; specM.enabled = false; rimM.enabled = false;
        C.moveToBeginning();
        // set the background reference last (layer indices are final now)
        C.property("ADBE Effect Parade").property("Background Layer").property(1).setValue(bg.index);
        alert("Mascot Relight: done!\n\nAll look controls are on the  " + CTRL + "  layer (Effect Controls).\n" +
              "Animate ONLY the layer \"" + mName + "\". Run the script again after adding new Puppet pins/effects.");
    }

    // ---------------------------------------------------------------- passes import
    function importPasses(master) {
        // --- animated clip? (source = <clip>/00_original_cutout/00_original_cutout_0001.png sequence)
        var src = master.source, seqClip = null, origItem = null;
        if (master.comment.indexOf("MR_ORIG:") >= 0) {
            var mm = master.comment.match(/MR_ORIG:(\d+)/);
            if (mm) origItem = app.project.itemByID(parseInt(mm[1], 10));
        }
        var probe = origItem || src;
        try {
            if (probe.mainSource && probe.mainSource.file && /00_original_cutout_\d+\.png$/i.test(probe.mainSource.file.name))
                seqClip = probe.mainSource.file.parent.parent;
        } catch (e0) {}
        var bin = null, k;
        for (k = 1; k <= app.project.numItems; k++)
            if (app.project.item(k) instanceof FolderItem && app.project.item(k).name === "MascotRelight passes") bin = app.project.item(k);
        if (!bin) bin = app.project.items.addFolder("MascotRelight passes");
        var out = {}, key, f, it;
        if (seqClip) {
            var fps = probe.frameRate || 12;
            for (key in PASS_FILES) {
                if (key === "original") { out[key] = probe; continue; }
                var base = PASS_FILES[key].replace(/\.png$/, "");
                f = File(seqClip.fsName + "/" + base + "/" + base + "_0001.png");
                if (!f.exists) { alert("Missing pass sequence: " + f.fsName); return null; }
                it = null;
                for (k = 1; k <= bin.numItems; k++)
                    if (bin.item(k) instanceof FootageItem && bin.item(k).file && bin.item(k).file.fsName === f.fsName) it = bin.item(k);
                if (!it) {
                    var io = new ImportOptions(f); io.sequence = true; io.forceAlphabetical = true;
                    it = app.project.importFile(io); it.parentFolder = bin;
                }
                try { it.mainSource.conformFrameRate = fps; } catch (e1) {}
                try { it.mainSource.alphaMode = AlphaMode.STRAIGHT; } catch (e2) {}
                out[key] = it;
            }
            return out;
        }
        // --- single still PNG
        var folder = null;
        try { folder = new Folder(File($.fileName).parent.fsName + "/passes"); } catch (e) {}
        if (!folder || !folder.exists || !File(folder.fsName + "/" + PASS_FILES.albedo).exists) {
            folder = Folder.selectDialog("Select the 'passes' folder (contains 01_albedo_flat.png …)");
            if (!folder) return null;
        }
        for (key in PASS_FILES) {
            f = File(folder.fsName + "/" + PASS_FILES[key]);
            if (!f.exists) { alert("Missing pass file: " + f.fsName); return null; }
            it = null;
            for (k = 1; k <= bin.numItems; k++)
                if (bin.item(k) instanceof FootageItem && bin.item(k).file && bin.item(k).file.fsName === f.fsName) it = bin.item(k);
            if (!it) { it = app.project.importFile(new ImportOptions(f)); it.parentFolder = bin; }
            try { it.mainSource.alphaMode = AlphaMode.STRAIGHT; } catch (e2) {}
            out[key] = it;
        }
        return out;
    }

    // ---------------------------------------------------------------- pass duplicate + animation link
    function makePass(master, item, name) {
        var d = master.duplicate();
        d.replaceSource(item, false);
        d.name = name;
        d.comment = TAG;
        d.shy = true;
        linkAll(master, d);
        return d;
    }
    function esc(s) { return s.replace(/\\/g, "\\\\").replace(/"/g, '\\"'); }
    function linkAll(m, d) {
        var root = 'thisComp.layer("' + esc(m.name) + '")';
        var groups = ["ADBE Transform Group", "ADBE Mask Parade", "ADBE Effect Parade"];
        for (var gi = 0; gi < groups.length; gi++) {
            var mg = m.property(groups[gi]), dg = d.property(groups[gi]);
            if (mg && dg) linkGroup(mg, dg, root + '("' + groups[gi] + '")');
        }
        if (m.timeRemapEnabled) {
            try { d.property("ADBE Time Remapping").expression = root + '("ADBE Time Remapping")'; } catch (e) {}
        }
    }
    function linkGroup(mg, dg, path) {
        var n = Math.min(mg.numProperties, dg.numProperties);
        for (var k = 1; k <= n; k++) {
            var mp = mg.property(k), dp = dg.property(k);
            if (!mp || !dp) continue;
            if (mp.name.indexOf("MR ") === 0) continue;                       // our own lighting effects
            var seg = (mg.propertyType === PropertyType.INDEXED_GROUP) ? "(" + k + ")" : '("' + mp.matchName + '")';
            if (mp.propertyType === PropertyType.PROPERTY) {
                if (mp.matchName === "ADBE Opacity") continue;                // opacity is driven by the rig
                if (mp.canSetExpression && dp.canSetExpression) {
                    try { dp.expression = path + seg; } catch (e) {}
                }
            } else {
                linkGroup(mp, dp, path + seg);
            }
        }
    }

    // ---------------------------------------------------------------- effects helpers
    function findProp(fx, wanted, fallbackIndex) {
        var r = findRec(fx, wanted);
        if (r) return r;
        return fallbackIndex ? fx.property(fallbackIndex) : null;
    }
    function findRec(grp, wanted) {               // first match, depth-first (handles twirl groups)
        for (var k = 1; k <= grp.numProperties; k++) {
            var p = grp.property(k);
            if (p.name === wanted && p.propertyType === PropertyType.PROPERTY) return p;
            if (p.propertyType !== PropertyType.PROPERTY) { var q = findRec(p, wanted); if (q) return q; }
        }
        return null;
    }
    // Channel Mixer, Monochrome: gray = N · V   (normal map encoded 0..1 -> N = 2c-1)
    function dotMixer(layer, name, vecName) {
        var fx = layer.property("ADBE Effect Parade").addProperty("ADBE CHANNEL MIXER");
        fx.name = name;
        var V = 'var v=thisComp.layer("' + CTRL + '").effect("' + vecName + '")(1);';
        var rows = ["Red", "Green", "Blue"], cols = ["Red", "Green", "Blue"];
        for (var r = 0; r < 3; r++) {
            for (var c = 0; c < 3; c++)
                findProp(fx, rows[r] + "-" + cols[c], r * 4 + c + 1).expression = V + "200*v[" + c + "];";
            findProp(fx, rows[r] + "-Const", r * 4 + 4).expression = V + "-100*(v[0]+v[1]+v[2]);";
        }
        var mono = findProp(fx, "Monochrome", 13); if (mono) mono.setValue(1);
        return fx;
    }
    // Channel Mixer, diagonal: colour multiply by a 3D-point control
    function diagMixer(layer, name, vecName) {
        var fx = layer.property("ADBE Effect Parade").addProperty("ADBE CHANNEL MIXER");
        fx.name = name;
        var V = 'var v=thisComp.layer("' + CTRL + '").effect("' + vecName + '")(1);';
        var rows = ["Red", "Green", "Blue"], cols = ["Red", "Green", "Blue"];
        for (var r = 0; r < 3; r++) {
            for (var c = 0; c < 3; c++) {
                var p = findProp(fx, rows[r] + "-" + cols[c], r * 4 + c + 1);
                if (r === c) p.expression = V + "100*v[" + r + "];"; else p.setValue(0);
            }
            findProp(fx, rows[r] + "-Const", r * 4 + 4).setValue(0);
        }
        return fx;
    }
    function levels(layer, name, blackExpr, whiteExpr) {
        var fx = layer.property("ADBE Effect Parade").addProperty("ADBE Pro Levels2");   // Levels (Individual Controls)
        fx.name = name;
        var ib = findProp(fx, "Input Black"), iw = findProp(fx, "Input White");
        if (!ib || !iw) throw new Error("Levels (Individual Controls): 'Input Black/White' not found (non-English AE?)");
        ib.expression = blackExpr;
        iw.expression = whiteExpr;
        return fx;
    }
    function fill(layer, name, colorExpr) {
        var fx = layer.property("ADBE Effect Parade").addProperty("ADBE Fill");
        fx.name = name;
        findProp(fx, "Color", 3).expression = colorExpr;
        return fx;
    }

    // ---------------------------------------------------------------- controller
    function addCtl(layer, type, name, value, expr) {
        var fx = layer.property("ADBE Effect Parade").addProperty(type);
        fx.name = name;
        if (value !== null && value !== undefined) fx.property(1).setValue(value);
        if (expr) fx.property(1).expression = expr;
        return fx;
    }
    function buildController(master, bg) {
        var C = comp.layers.addNull(comp.duration);
        C.name = CTRL; C.comment = TAG; C.label = 9;
        C.property("ADBE Transform Group").property("ADBE Position").setValue([comp.width / 2, 80]);
        var R = 'var C=thisComp.layer("' + CTRL + '");';
        var NAT = 'function nat(c,a){var m=Math.max(c[0],c[1],c[2],0.000001);return [1-a+a*c[0]/m,1-a+a*c[1]/m,1-a+a*c[2]/m];}';

        // ---- source + mode
        addCtl(C, "ADBE Layer Control", "Background Layer", bg.index);
        addCtl(C, "ADBE Checkbox Control", "Auto (read background)", 1);
        addCtl(C, "ADBE Slider Control", "Relight Amount %", 100);       // 0 = original drawing, 100 = full relight
        addCtl(C, "ADBE Slider Control", "Smoothing Frames", 0);
        // ---- manual override (used when Auto is off)
        addCtl(C, "ADBE Point Control", "Manual Light Position", [comp.width * 0.2, comp.height * 0.15]);
        addCtl(C, "ADBE Color Control", "Manual Light Color", [1, 0.92, 0.8, 1]);
        addCtl(C, "ADBE Slider Control", "Manual Intensity %", 80);
        addCtl(C, "ADBE Color Control", "Manual Ambient Color", [0.35, 0.38, 0.45, 1]);
        // ---- look
        addCtl(C, "ADBE Slider Control", "Light Height %", 55);
        addCtl(C, "ADBE Slider Control", "Light Tint %", 50);
        addCtl(C, "ADBE Slider Control", "Shadow Tint %", 45);
        addCtl(C, "ADBE Slider Control", "Shadow Floor %", 42);
        addCtl(C, "ADBE Slider Control", "Cel Threshold %", 18);
        addCtl(C, "ADBE Slider Control", "Cel Softness %", 3.5);
        addCtl(C, "ADBE Slider Control", "AO Strength %", 100);
        addCtl(C, "ADBE Slider Control", "Highlight Size Min %", 0.6);
        addCtl(C, "ADBE Slider Control", "Highlight Size Max %", 3.2);
        addCtl(C, "ADBE Slider Control", "Highlight Softness %", 0.4);
        addCtl(C, "ADBE Slider Control", "Highlight White %", 35);
        addCtl(C, "ADBE Slider Control", "Highlight Strength %", 70);
        addCtl(C, "ADBE Slider Control", "Highlight Opacity %", 95);
        addCtl(C, "ADBE Slider Control", "Rim Width %", 22);
        addCtl(C, "ADBE Slider Control", "Rim Opacity %", 80);

        // ---- computed (do not edit) ----------------------------------------------------
        addCtl(C, "ADBE Point Control", "Mascot Center", null,
            'var m=thisComp.layer("' + esc(master.name) + '");var p=m.toComp([m.width/2,m.height/2]);[p[0],p[1]];');

        var SAMPLE_HEAD = R +
            'var bg=C.effect("Background Layer")(1);var W=thisComp.width,H=thisComp.height,NX=8,NY=5;' +
            'var sc=bg.scale.value;var kx=Math.max(0.01,Math.abs(sc[0])/100),ky=Math.max(0.01,Math.abs(sc[1])/100);' +
            'var n=Math.max(1,Math.round(C.effect("Smoothing Frames")(1).value)+1),fd=thisComp.frameDuration;' +
            'var sw=0,sx=0,sy=0,kl=0,sl=0,cnt=0,kr=0,kg=0,kb=0;' +
            'for(var k=0;k<n;k++){var t=time-k*fd;for(var j=0;j<NY;j++){for(var i=0;i<NX;i++){' +
            'var p=[(i+0.5)*W/NX,(j+0.5)*H/NY];' +
            'var c=bg.sampleImage(bg.fromComp(p,t),[W/NX/2/kx,H/NY/2/ky],true,t);' +
            'var l=0.299*c[0]+0.587*c[1]+0.114*c[2];var w=Math.pow(Math.max(0,l),6)+0.000001;' +
            'sw+=w;sx+=w*p[0];sy+=w*p[1];kl+=w*l;sl+=l;cnt++;kr+=w*c[0];kg+=w*c[1];kb+=w*c[2];}}}';

        addCtl(C, "ADBE Point3D Control", "Probe [x, y, intensity]", null, R +
            'var cen=C.effect("Mascot Center")(1);var W=thisComp.width,H=thisComp.height;' +
            'if(C.effect("Auto (read background)")(1).value<0.5){var mp=C.effect("Manual Light Position")(1);' +
            '[(mp[0]-cen[0])/(W/2),-(mp[1]-cen[1])/(H/2),C.effect("Manual Intensity %")(1)/100];}else{' +
            SAMPLE_HEAD +
            'var keyL=kl/sw,ambL=sl/cnt;var it=Math.min(1,Math.max(0.05,keyL*0.75+(keyL-ambL)*0.8));' +
            'var lx=Math.max(-1,Math.min(1,(sx/sw-cen[0])/(W/2)));var ly=Math.max(-1,Math.min(1,-(sy/sw-cen[1])/(H/2)));' +
            '[lx,ly,it];}');

        addCtl(C, "ADBE Color Control", "Light Color", null, R +
            'if(C.effect("Auto (read background)")(1).value<0.5){C.effect("Manual Light Color")(1);}else{' +
            SAMPLE_HEAD + '[kr/sw,kg/sw,kb/sw,1];}');

        addCtl(C, "ADBE Color Control", "Ambient Color", null, R +
            'if(C.effect("Auto (read background)")(1).value<0.5){C.effect("Manual Ambient Color")(1);}else{' +
            'var bg=C.effect("Background Layer")(1);var W=thisComp.width,H=thisComp.height;var sc=bg.scale.value;' +
            'var kx=Math.max(0.01,Math.abs(sc[0])/100),ky=Math.max(0.01,Math.abs(sc[1])/100);' +
            'var c=bg.sampleImage(bg.fromComp([W/2,H/2]),[W/2/kx,H/2/ky],true,time);[c[0],c[1],c[2],1];}');

        addCtl(C, "ADBE Slider Control", "Exposure", null, R +
            'var a=C.effect("Ambient Color")(1);var s=0.299*a[0]+0.587*a[1]+0.114*a[2];' +
            'var it=C.effect("Probe [x, y, intensity]")(1)[2];Math.min(1.08,Math.max(0.6,0.62+s*0.55+it*0.25));');

        addCtl(C, "ADBE Point3D Control", "L", null, R +
            'var p=C.effect("Probe [x, y, intensity]")(1);normalize([p[0],p[1],C.effect("Light Height %")(1)/100]);');
        addCtl(C, "ADBE Point3D Control", "H", null, R +
            'var L=C.effect("L")(1);normalize([L[0],L[1],L[2]+1]);');
        addCtl(C, "ADBE Point3D Control", "Lrim", null, R +
            'var L=C.effect("L")(1);normalize([L[0],L[1],-0.35]);');

        addCtl(C, "ADBE Point3D Control", "Lit Mult", null, R + NAT +
            'var k=nat(C.effect("Light Color")(1),C.effect("Light Tint %")(1)/100);var e=C.effect("Exposure")(1);[k[0]*e,k[1]*e,k[2]*e];');
        addCtl(C, "ADBE Point3D Control", "Shadow Mult", null, R + NAT +
            'var a=nat(C.effect("Ambient Color")(1),C.effect("Shadow Tint %")(1)/100);var e=C.effect("Exposure")(1);' +
            'var it=C.effect("Probe [x, y, intensity]")(1)[2];var f=(C.effect("Shadow Floor %")(1)/100+(1-it)*0.3)*e;[a[0]*f,a[1]*f,a[2]*f];');
        addCtl(C, "ADBE Color Control", "Highlight Color", null, R + NAT +
            'var k=nat(C.effect("Light Color")(1),1-C.effect("Highlight White %")(1)/100);var s=C.effect("Highlight Strength %")(1)/100;' +
            '[Math.min(1,k[0]*s),Math.min(1,k[1]*s),Math.min(1,k[2]*s),1];');
        addCtl(C, "ADBE Color Control", "Rim Color", null, R + NAT +
            'var k=nat(C.effect("Light Color")(1),0.9);var e=C.effect("Exposure")(1);[Math.min(1,k[0]*e),Math.min(1,k[1]*e),Math.min(1,k[2]*e),1];');
        addCtl(C, "ADBE Color Control", "Line Color", null, R + NAT +
            'var a=nat(C.effect("Ambient Color")(1),0.35);[0.085*a[0],0.055*a[1],0.045*a[2],1];');
        return C;
    }

    // ---------------------------------------------------------------- remove / restore
    function removeRig(master) {
        for (var k = comp.numLayers; k >= 1; k--) {
            var L = comp.layer(k);
            if (L.comment === TAG) { L.locked = false; L.remove(); }
        }
        var fxp = master.property("ADBE Effect Parade");
        for (var e = fxp.numProperties; e >= 1; e--) if (fxp.property(e).name.indexOf("MR ") === 0) fxp.property(e).remove();
    }
    function restoreSource(master) {
        var m = master.comment.match(/MR_ORIG:(\d+)/);
        if (m) {
            var it = app.project.itemByID(parseInt(m[1], 10));
            if (it) master.replaceSource(it, false);
            master.comment = master.comment.replace(/MR_ORIG:\d+/, "");
        }
    }
})();
