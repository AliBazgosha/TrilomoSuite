function TrilomoDuikSelect(data) {
    var comp = app.project ? app.project.activeItem : null;
    if (!(comp instanceof CompItem) || comp.comment !== data.id) {
        alert("Open the matching Trilomo Duik setup composition first.");
        return;
    }
    var dialog = new Window("dialog", "Trilomo limb for Duik Auto-rig");
    var names = [];
    for (var index = 0; index < data.chains.length; index++) names.push(data.chains[index].slice().reverse().join(" > "));
    var choices = dialog.add("dropdownlist", undefined, names);
    choices.selection = 0;
    dialog.add("button", undefined, "Select limb", {name: "ok"});
    dialog.add("button", undefined, "Cancel", {name: "cancel"});
    if (dialog.show() !== 1 || !choices.selection) return;
    var chain = data.chains[choices.selection.index];
    var layers = [];
    for (var item = 0; item < chain.length; item++) {
        var layer = comp.layer(chain[item]);
        if (!layer) {
            alert("Missing cutout layer: " + chain[item]);
            return;
        }
        layers.push(layer);
    }
    for (var layerIndex = 1; layerIndex <= comp.numLayers; layerIndex++) comp.layer(layerIndex).selected = false;
    for (var selected = 0; selected < layers.length; selected++) layers[selected].selected = true;
    alert("Selected. In Duik Angela, run Auto-rig for this limb.");
}
