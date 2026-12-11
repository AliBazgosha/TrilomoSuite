/* Trilomo Bridge – Premiere Pro UXP panel (phase 4).
   Pulls commands from Trilomo (http://127.0.0.1:8700/api/bridge/pr/next?panel=uxp) and runs them with the premierepro API.
   Anything this Premiere version's UXP API cannot do is answered with err "uxp_api"; Trilomo then hands it to the CEP panel. */
const ppro = require('premierepro');
const VER = '0.4.0';
const HUBS = ['http://127.0.0.1:8700', 'http://localhost:8700'];
let HUB = HUBS[0], n = 0;
const $ = id => document.getElementById(id);
const norm = p => String(p || '').replace(/\\/g, '/').toLowerCase();

function status(ok, t) { $('dot').className = 'dot ' + (ok ? 'on' : 'bad'); $('stt').textContent = t; }
function uxpErr(what) { const e = new Error(what + ' is not available in this Premiere UXP API'); e.uxp = true; return e; }
function need(obj, name) { if (!obj || typeof obj[name] !== 'function') throw uxpErr(name); return obj; }
async function post(u, b) { const r = await fetch(HUB + u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }); return r.json(); }
async function proj() { need(ppro.Project, 'getActiveProject'); const p = await ppro.Project.getActiveProject(); if (!p) throw new Error('no project open in Premiere'); return p; }
const sid = s => (s && s.guid && s.guid.toString ? s.guid.toString() : '') || (s && s.name) || '';

async function getBin(p, name) {
  try {
    const root = await p.getRootItem();
    const find = async () => { const items = await root.getItems(); return items.find(i => i.name === name && ppro.FolderItem && ppro.FolderItem.cast && ppro.FolderItem.cast(i)); };
    let bin = await find();
    if (!bin && typeof root.createBinAction === 'function') {
      p.lockedAccess(() => p.executeTransaction(ca => ca.addAction(root.createBinAction(name, true)), 'Trilomo bin'));
      bin = await find();
    }
    return bin ? ppro.FolderItem.cast(bin) : root;
  } catch (e) { return undefined; }
}

async function findSeq(p, name) {
  need(p, 'getSequences');
  const all = await p.getSequences();
  return (name && all.filter(s => s.name === name).pop()) || (typeof p.getActiveSequence === 'function' ? await p.getActiveSequence() : null);
}

const OPS = {
  async ping() {
    const p = await proj();
    let seq = null;
    try { const s = await p.getActiveSequence(); seq = s ? s.name : null; } catch (e) {}
    return { ok: true, app: require('uxp').host.version, project: p.name, path: p.path, seq, panel: 'uxp' };
  },
  async project(a) {
    let p = null;
    try { p = await ppro.Project.getActiveProject(); } catch (e) {}
    if (p && norm(p.path) === norm(a.path)) return { ok: true, same: true };
    let exists = false;
    try { await require('uxp').storage.localFileSystem.getEntryWithUrl('file:' + a.path); exists = true; } catch (e) {}
    if (exists) { need(ppro.Project, 'open'); await ppro.Project.open(a.path); }
    else { need(ppro.Project, 'createProject'); await ppro.Project.createProject(a.path); }
    return { ok: true };
  },
  async build(a) {                                    // Final Cut XML -> new sequence -> open it
    const p = await proj();
    need(p, 'importFiles'); need(p, 'getSequences');
    const before = new Set((await p.getSequences()).map(sid));
    const ok = await p.importFiles([a.xml], true, await getBin(p, a.bin || 'Trilomo'), false);
    if (!ok) return { ok: false, msg: 'importFiles(xml) failed' };
    const after = await p.getSequences();
    const made = after.filter(s => !before.has(sid(s)));
    const s = made.length === 1 ? made[0] : null;
    if (!s) return { ok: false, msg: 'the XML was imported but no sequence appeared' };
    if (typeof p.openSequence === 'function') await p.openSequence(s);
    else if (typeof p.setActiveSequence === 'function') await p.setActiveSequence(s);
    return { ok: true, seq: s.name, made: made.length, sequence_id: s.guid ? String(s.guid) : '', project_path: p.path };
  },
  async captions(a) {
    const p = await proj();
    const s = await findSeq(p, a.seq);
    if (!s || typeof s.createCaptionTrack !== 'function') throw uxpErr('createCaptionTrack');
    await p.importFiles([a.srt], true, await getBin(p, a.bin || 'Trilomo'), false);
    const root = await p.getRootItem();
    const all = await root.getItems();
    const item = all.find(i => norm(i.name) === norm(a.srt.split(/[\\/]/).pop()));
    if (!item) throw uxpErr('caption item lookup');
    await s.createCaptionTrack(item, 0);
    return { ok: true };
  },
  async import(a) {
    const p = await proj();
    need(p, 'importFiles');
    return { ok: !!(await p.importFiles(a.files, true, await getBin(p, a.bin || 'Trilomo'), false)) };
  },
  async export(a) {
    const p = await proj();
    if (!a.project_path || norm(p.path) !== norm(a.project_path) || !a.sequence_id)
      return { ok: false, msg: 'Open the Premiere project that contains the verified sequence.' };
    need(p, 'getSequences');
    const s = (await p.getSequences()).find(s => s.guid && String(s.guid) === a.sequence_id);
    if (!s) return { ok: false, msg: 'Verified sequence is missing.' };
    if (!ppro.EncoderManager || !ppro.Constants || !ppro.Constants.ExportType) throw uxpErr('EncoderManager');
    const em = await ppro.EncoderManager.getManager();
    need(em, 'exportSequence');
    const T = ppro.Constants.ExportType;
    const type = a.mode === 'direct' ? T.IMMEDIATELY : T.QUEUE_TO_AME;
    if (type === undefined) throw uxpErr('ExportType');
    await em.exportSequence(s, type, a.out, a.preset);
    return { ok: true, out: a.out };
  },
  async save() { const p = await proj(); need(p, 'save'); await p.save(); return { ok: true }; },
};

async function run(cmd) {
  const fn = OPS[cmd.op];
  if (!fn) return { ok: false, err: 'nofn', msg: cmd.op };
  try { return await fn(cmd.args || {}); }
  catch (e) { return { ok: false, err: e.uxp ? 'uxp_api' : 'uxp', msg: String(e && e.message || e).slice(0, 300) }; }
}

async function loop() {
  let wait = 1000;
  try {
    if (n++ % 8 === 0) {
      const r = await run({ op: 'ping' });
      await post('/api/bridge/pr/hello', { panel: 'uxp', ver: VER, app: r.app, project: r.project, path: r.path, seq: r.seq, note: r.ok ? '' : r.msg });
    }
    const r = await (await fetch(HUB + '/api/bridge/pr/next?panel=uxp')).json();
    status(true, 'connected to Trilomo');
    if (r.cmd) {
      $('last').textContent = '▶ ' + r.cmd.op + '…';
      const res = await run(r.cmd);
      await post('/api/bridge/pr/done', { id: r.cmd.id, res });
      $('last').textContent = (res.ok ? '✓ ' : '⚠ ') + r.cmd.op + (res.msg ? ' – ' + res.msg : '');
      wait = 150; n = 1;
    }
  } catch (e) {
    HUB = HUBS[(HUBS.indexOf(HUB) + 1) % HUBS.length];
    status(false, 'Trilomo is not running (start Trilomo Studio)');
    wait = 3000;
  }
  setTimeout(loop, wait);
}
loop();
