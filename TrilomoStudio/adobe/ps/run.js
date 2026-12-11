// Trilomo Studio: runs one .jsx file inside Photoshop through Windows COM (no plugin needed).
// Photoshop is single-instance: if it is open, COM attaches to it; Trilomo only calls this when Photoshop may be started.
// usage: cscript //nologo //E:jscript run.js <file.jsx>
try {
    var ps = new ActiveXObject("Photoshop.Application");
    ps.DoJavaScriptFile(WScript.Arguments(0));
    WScript.StdOut.Write("OK");
} catch (e) {
    WScript.StdOut.Write("ERR " + (e.number & 0xFFFF) + " " + e.message);
    WScript.Quit(2);
}
