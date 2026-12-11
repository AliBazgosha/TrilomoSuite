"""1.4.8: voice quality pipeline (core/voxpipe.py) + VoxCPM2 inside Trilomo (voxlocal / vox_worker) + 📋 copy log.
No GPU, no network: the TTS is a fake that makes word-shaped tones (fast / slow / babbling takes by seed), Whisper is a fake that
"hears" the expected words at the measured speed, Gemini is a fake that checks it really gets audio/wav parts.
Checks: text pass (numbers, parentheses -> em dashes, no shouting), punctuation-only AI guard, plan (8-15 s chunks, mild harsh line,
hard cut, pauses, sparse breaths, cfg/steps/takes), scoring (slow / rushed / flat / exaggerated / drift / missing words), best take,
max 2 regenerations, prompt chaining, room tone instead of digital zero, quiet breaths, crossfades, master at -16 LUFS 48 kHz 24-bit,
cache reuse, picking another take re-masters, profile building from a recording, the worker protocol, the engine glue and the UI."""
import os, sys, json, math, wave, tempfile, shutil, threading, urllib.request
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix='tvox2_')
os.environ['TRILOMO_CORE_HOME'] = TMP
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
import numpy as np
n = bad = 0


def ok(c, m):
    global n, bad
    n += 1
    if not c:
        bad += 1
    print(('PASS ' if c else 'FAIL ') + m)


import voxpipe as VP
import voxchunk as VC
try:
    import imageio_ffmpeg
    FF = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FF = shutil.which('ffmpeg')
SR = VP.SR

# ---- 1. bases + reference: calm natural narrator, no slow / exaggerated wording
ok('low energy' not in VC.NARR and 'measured pace' not in VC.NARR and 'natural pace' in VC.NARR, 'narrator base: natural pace, not "low energy, measured pace"')
ok('breathless' not in VC.LUMO and 'natural pace' in VC.LUMO, 'Lumo base: not breathless / exaggerated')
ref = open(os.path.join(HERE, 'core', 'skill', 'references', '06_voxcpm2.md'), encoding='utf-8').read()
ok('low energy' not in ref and '160–170' in ref and 'ultimate cloning' in ref.lower() and '2.4' not in ref, '06_voxcpm2.md: new delivery rules (160-170 wpm, ultimate clone, no cfg 2.4 snaps)')
rc = VC.rule_chunks('NARRATOR: Nobody asked. Out of the frame, you dumb —\nNARRATOR: As we were saying. The rats did not care!\nLUMO: Is it Tuesday!')
ok(any('irritated' in c['instruction'] and 'not shouting' in c['instruction'] for c in rc), 'rule chunks: the harsh line is mild')
ok(not any('snapping' in c['instruction'] or 'excited' in c['instruction'] or 'flat, understated' in c['instruction'] for c in rc), 'rule chunks: no theatrical deltas')

# ---- 2. text pass
P = VP.prep_text
ok(P('They have eyes made of rock (calcite, like chalk).') == 'They have eyes made of rock — calcite, like chalk.', 'parentheses -> em dashes, no dash before the stop')
ok(P('(dry deadpan narrator) Hello there') == 'Hello there.', 'an old (style) prefix never reaches the text')
ok(P('In 1347 about 25 million died') == 'In thirteen forty-seven about twenty-five million died.', 'numbers as words')
ok(P('WAAAIT!!! Really?!') == 'Waaait! Really?', 'no shouting caps, single ! ?')
ok(P('NASA and DNA agree.') == 'NASA and DNA agree.', 'short acronyms stay')
ok(P('Out of the frame, you dumb', cut=True) == 'Out of the frame, you dumb', 'hard cut: no final stop added')
ok(P('**Bold** [laugh] text') == 'Bold laugh text.', 'markup and brackets removed')
ok(VP.punct_guard('so the rats did not care', 'So — the rats did not care.') == 'So — the rats did not care.', 'AI may move punctuation')
ok(VP.punct_guard('so the rats did not care', 'So the mice did not care.') == 'so the rats did not care', 'AI changing a word is rejected')

# ---- 3. plan
CH = [{'speaker': 'narrator', 'text': 'How long would you last in every prehistoric ocean?', 'pause_after_ms': 200},
      {'speaker': 'narrator', 'text': 'Five hundred million years ago, the water is warm.', 'pause_after_ms': 200},
      {'speaker': 'narrator', 'text': 'Trilobites crawl everywhere and nobody has a backbone.', 'pause_after_ms': 300},
      {'speaker': 'narrator', 'text': 'Their eyes are made of rock.', 'pause_after_ms': 200},
      {'speaker': 'narrator', 'text': 'Actual rock, like chalk.', 'pause_after_ms': 500},
      {'speaker': 'lumo', 'text': 'I have the best eyes in the ocean!', 'pause_after_ms': 200},
      {'speaker': 'narrator', 'instruction': '(dry deadpan documentary narrator, low energy, measured pace, snapping, last word cut short)',
       'text': 'Nobody asked. Out of the frame, you dumb', 'pause_after_ms': 0, 'note': 'hard cut at clip end'},
      {'speaker': 'narrator', 'text': 'As we were saying.', 'pause_after_ms': 200},
      {'speaker': 'narrator', 'text': 'Something with teeth is coming, and it is very hungry.', 'pause_after_ms': 200},
      {'speaker': 'narrator', 'text': 'You will not like it.', 'pause_after_ms': 200}]
PL = VP.plan(CH, {})
ok(len(PL) < len(CH) and PL[0]['text'].startswith('How long') and 'warm.' in PL[0]['text'] and 'backbone.' in PL[0]['text'], 'same-paragraph lines merge into one chunk')
ok(all(c['est_s'] <= 15.5 for c in PL), 'no chunk longer than ~15 s')
H = [c for c in PL if c['mode'] == 'control']
ok(len(H) == 1 and H[0]['instruction'] == '(a little irritated, quick, not shouting)' and H[0]['hard_cut'] and H[0]['pause_after_ms'] == 0 and H[0]['cfg'] == 2.2,
   'old "snapping" chunk -> mild instruction, controllable clone, hard cut, cfg 2.2')
ok(all(c['instruction'] == '' and c['mode'] == 'clone' for c in PL if c['mode'] != 'control'), 'every other chunk: ultimate clone, no instruction')
ok(all(c['steps'] == 22 and c['takes'] == (6 if c['role'] else 3) and 1.8 <= c['cfg'] <= 2.2 for c in PL), '22 steps, 3 takes (6 on key lines), cfg 1.8-2.2')
ok(PL[0]['role'] == 'hook' and PL[-1]['role'] == 'last' and any(c['role'] == 'punch' for c in PL[1:-1]) and sum(1 for c in PL if c['role']) <= max(3, len(PL) // 2),
   '1.5.0 smart takes: hook, punchline (after the deadpan beat) and last line marked, not every line (%s)' % [c['role'] for c in PL])
lum = [c for c in PL if c['speaker'] == 'lumo'][0]
before = PL[PL.index(lum) - 1]
ok(before['pause_after_ms'] == 300 and lum['pause_after_ms'] == 300, 'speaker change: 300 ms')
ok(PL[0]['pause_after_ms'] in (350, 600, 650) and PL[-1]['pause_after_ms'] == 0, 'paragraph / beat pauses, nothing after the last chunk')
br = [k for k, c in enumerate(PL) if c['breath_before']]
ok(len(br) <= max(1, len(PL) // 2) and not any(PL[k - 1]['hard_cut'] for k in br), 'breaths are sparse and never right after a hard cut')
long_cfg = VP.plan([{'speaker': 'narrator', 'text': ' '.join(['word'] * 38) + '.', 'pause_after_ms': 200}], {})[0]
ok(long_cfg['cfg'] == 1.8, 'a long chunk gets the more natural cfg 1.8')
ok(next(c for c in VP.plan(CH, {'vox_takes': 2}) if not c['role'])['takes'] == 2, 'takes follow the setting')
ok(all(c['takes'] == 2 for c in VP.plan(CH, {'vox_takes': 2, 'vox_smart': False})), 'smart takes off: every line gets the same number')
ok(VP.plan(CH, {'vox_takes_key': 99})[0]['takes'] == 8, 'key-line takes are capped at 8')

# ---- 4. fake TTS + fake Whisper
WPS = {'ok': 165, 'slow': 112, 'fast': 230}


def tone_words(nw, wpm, f0=140, wobble=2.5, seed=0):
    rng = np.random.default_rng(seed)
    per = 60.0 / wpm
    out = []
    for k in range(nw):
        L = int(SR * per * 0.78)
        t = np.arange(L) / SR
        f = f0 * 2 ** ((wobble * math.sin(k * 1.7) + rng.normal(0, 0.3)) / 12)
        w = 0.25 * np.sin(2 * np.pi * f * t) * np.hanning(L)
        w += 0.08 * np.sin(2 * np.pi * 2 * f * t) * np.hanning(L)
        out += [w.astype(np.float32), np.zeros(int(SR * per * 0.22), np.float32)]
    return np.concatenate(out)


CALLS = []


def gen(req):
    CALLS.append(req)
    k = (req['seed'] // 31) % 5           # take number
    nw = len(VP.words_only(req['text']))
    if 'teeth' in req['text']:
        speed = 'slow'                    # every take of this chunk is slow -> regenerations, then the least bad one
    else:
        speed = {1: 'slow', 2: 'ok', 3: 'fast'}.get(k, 'ok')
    x = tone_words(nw, WPS[speed], seed=req['seed'])
    x = np.concatenate([np.zeros(int(SR * 0.3), np.float32), x, np.zeros(int(SR * 0.4), np.float32)])
    HEARD[round(len(VP.trim(x, SR)) / SR, 3)] = (req['text'], WPS[speed], 'drop' if ('ocean?' in req['text'] and k == 2) else '')
    return x


HEARD = {}


class Seg:
    def __init__(self, words):
        self.words = words


class Wd:
    def __init__(self, w, s, e):
        self.word, self.start, self.end = w, s, e


class FakeWhisper:
    def transcribe(self, x16, **kw):
        d = round(len(x16) / 16000, 3)
        key = min(HEARD, key=lambda k: abs(k - d)) if HEARD else None
        text, wpm, mode = HEARD.get(key, ('', 165, ''))
        ws = VP.words_only(text)
        if mode == 'drop':
            ws = ws[:len(ws) // 2]
        per = 60.0 / wpm
        out = [Wd(' ' + w, 0.01 + i * per, 0.01 + i * per + per * 0.78) for i, w in enumerate(ws)]
        return [Seg(out)], None


class FakeWeb:
    def __init__(self):
        self.calls = []

    def _gemini_only(self, parts, json_mode=True, temperature=0.4, models=None):
        au = [p for p in parts if 'inline_data' in p]
        self.calls.append(len(au))
        assert all(p['inline_data']['mime_type'] == 'audio/wav' and p['inline_data']['data'] for p in au)
        if len(au) == 1:
            return {'score': 8, 'summary_fa': 'روان و طبیعی', 'issues': [{'t': 1.0, 'what': 'tiny click'}, {'t': 'x', 'what': 'bad'}]}
        return {'scores': [7] * len(au), 'best': 1, 'notes': 'natural'}


# ---- 5. scoring
prof = {'wpm': 165, 'st_std': 2.6, 'self_sim': 0.97}
c0 = {'speaker': 'narrator', 'text': 'x', 'short': False}
ok(VP.score({'acc': 1.0, 'wpm': 112, 'st_std': 2.5, 'voiced': .5}, c0, prof)[1][0].startswith('too slow'), 'slow read is flagged')
ok(VP.score({'acc': 1.0, 'wpm': 230, 'st_std': 2.5, 'voiced': .5}, c0, prof)[1][0].startswith('rushed'), 'rushed read is flagged')
ok('flat' in ' '.join(VP.score({'acc': 1.0, 'wpm': 165, 'st_std': 0.5, 'voiced': .5}, c0, prof)[1]), 'flat pitch (robotic) is flagged')
ok('exaggerated' in ' '.join(VP.score({'acc': 1.0, 'wpm': 165, 'st_std': 6.5, 'voiced': .5}, c0, prof)[1]), 'exaggerated pitch is flagged')
ok('drifted' in ' '.join(VP.score({'acc': 1.0, 'wpm': 165, 'st_std': 2.5, 'voiced': .5, 'sim': 0.8}, c0, prof)[1]), 'voice drift is flagged')
good = VP.score({'acc': 1.0, 'wpm': 166, 'st_std': 2.4, 'voiced': .5, 'sim': 0.96}, c0, prof)
ok(good[1] == [] and good[0] >= 0.99, 'a natural take passes clean')
ok(VP.score({'acc': 1.0, 'wpm': 300, 'st_std': 2.4, 'voiced': .5}, {**c0, 'short': True}, prof)[1] == [], 'very short chunks are not judged on speed')
x = tone_words(20, 165, wobble=0.0); pr0 = VP.prosody(VP.resample(x, SR, 16000))
x2 = tone_words(20, 165, wobble=5.0); pr2 = VP.prosody(VP.resample(x2, SR, 16000))
ok(pr0['f0'] and abs(pr0['f0'] - 140) < 12 and pr2['st_std'] > pr0['st_std'] + 1, 'pitch tracker: f0 ~140 Hz, more movement measured on the lively read (%.1f vs %.1f st)' % (pr2['st_std'], pr0['st_std']))
e1 = VP.embed(VP.resample(tone_words(30, 165, f0=140), SR, 16000)); e2 = VP.embed(VP.resample(tone_words(30, 165, f0=140, seed=5), SR, 16000))
e3 = VP.embed(VP.resample(tone_words(30, 165, f0=260), SR, 16000))
ok(VP.cosine(e1, e2) > VP.cosine(e1, e3), 'voice fingerprint: same voice closer than a different voice')

# ---- 6. a profile from a "recording" (10 s room tone + speech + breaths)
rng = np.random.default_rng(3)
room = (rng.standard_normal(SR * 10) * 0.002).astype(np.float32)
parts, words, t = [room], [], 10.0
sents = VP.sentences(VP.RECORD_SCRIPT.split('\n\n', 1)[1])[:26]
for k, s in enumerate(sents):
    ws = VP.words_only(s)
    for w in ws:
        per = 60.0 / 168
        words.append((w + ('.' if w == ws[-1] else ''), t, t + per * 0.78)); t += per
    parts.append(tone_words(len(ws), 168, seed=k))
    gap = 0.5 if k % 3 == 2 else 0.3
    g = (rng.standard_normal(int(SR * gap)) * 0.002).astype(np.float32)
    if k % 3 == 2:
        b = (rng.standard_normal(int(SR * 0.35)) * 0.012 * np.hanning(int(SR * 0.35))).astype(np.float32)
        g[int(SR * 0.06):int(SR * 0.06) + b.size] += b
    parts.append(g); t += gap
rec = np.concatenate(parts)
rec += (rng.standard_normal(rec.size) * 0.002).astype(np.float32)
VP.write_wav(os.path.join(TMP, 'rec.wav'), rec)


class RecWhisper:
    def transcribe(self, x16, **kw):
        return [Seg([Wd(' ' + w, s, e) for w, s, e in words])], None


pdir = os.path.join(TMP, 'voice', 'narrator')
pf = VP.build_profile(FF, os.path.join(TMP, 'rec.wav'), pdir, RecWhisper(), VP.RECORD_SCRIPT, progress=lambda m: None)
pf['dir'] = pdir
ok(7 <= pf['clip_s'] <= 14.5 and os.path.isfile(os.path.join(pdir, 'ref.wav')), 'reference clip 7-14 s cut from the recording (%.1f s)' % pf['clip_s'])
ok(pf['ref_text'] and VP.words_only(pf['ref_text'])[0] in VP.words_only(VP.RECORD_SCRIPT), 'exact transcript of the clip (from the script) for ultimate cloning')
ok(155 <= pf['wpm'] <= 175 and abs(pf['wpm_natural'] - 168) < 20, 'natural pace measured (%.0f wpm), target clamped to 155-175' % pf['wpm_natural'])
ok(os.path.isfile(os.path.join(pdir, 'room.wav')) and pf['room_db'] < -40, 'room tone kept (%.0f dB)' % pf['room_db'])
ok(pf['breaths'] >= 1 and os.path.isfile(os.path.join(pdir, 'breath_01.wav')), 'breaths found in the recording (%d)' % pf['breaths'])
ok(pf['embed'] and pf['self_sim'] and pf['self_sim'] > 0.8, 'voice fingerprint + self-similarity stored')
ok(VP.load_profile(pdir)['id'] == pf['id'], 'profile.json loads back')
try:
    VP.build_profile(FF, os.path.join(TMP, 'rec.wav'), os.path.join(TMP, 'x'), type('E', (), {'transcribe': lambda s, x, **k: ([Seg([])], None)})(), '', progress=lambda m: None)
    ok(False, 'no speech -> error')
except RuntimeError as e:
    ok(str(e) == 'NO_SPEECH', 'no speech -> NO_SPEECH')

# ---- 7. the whole render
EP = os.path.join(TMP, 'ep'); os.makedirs(EP)
W = FakeWeb()
msgs = []
rep = VP.render(PL, gen, EP, {'narrator': pf, 'lumo': None}, {}, FakeWhisper(), W, FF, progress=msgs.append)
chs = {c['i']: c for c in rep['chunks']}
first = chs[1]
ok(first['best'] != '001_narrator_t1.wav' and first['best'] != '001_narrator_t3.wav', 'slow take 1 / rushed take 3 lose; the natural take wins (%s)' % first['best'])
ok(not any('missing' in ' '.join(t['issues']) for t in first['takes'] if t['file'] == first['best']), 'the take with dropped words is not chosen')
teeth = next(c for c in rep['chunks'] if 'teeth' in c['text'])
ok(len(teeth['takes']) == next(c for c in PL if 'teeth' in c['text'])['takes'] + 2 and teeth['issues'], 'all takes slow -> exactly 2 regenerations, then flagged for your ear')
ok(teeth['i'] in rep['check'], 'flagged chunk is in the check list')
chained = [r for r in CALLS if r.get('chained')]
ok(chained and all(r['prompt_wav'].endswith('.wav') and r['prompt_text'] and r['mode'] == 'clone' for r in chained), 'inside a paragraph the previous take\'s tail is the prompt (%d chained)' % len(chained))
ok(any(r['prompt_wav'] == r['ref_wav'] and r['prompt_text'] == pf['ref_text'] for r in CALLS), 'otherwise your reference clip + its exact text is the prompt')
hc = [r for r in CALLS if r['mode'] == 'control']
ok(hc and all(r['instruction'] == '(a little irritated, quick, not shouting)' and not r['prompt_wav'] for r in hc), 'harsh line: controllable clone, mild instruction, no prompt audio')
ok(all(r['steps'] == 22 for r in CALLS), 'all generations with 22 steps')
ok(W.calls and all(k in (2, 3) for k in W.calls[:-1]) and W.calls[-1] == 1, 'Gemini hears 2-3 takes per chunk and the whole voice at the end')
fj = rep.get('final_judge') or {}
ok(fj.get('score') == 8 and fj['issues'] and fj['issues'][0]['chunk'] == 1 and len(fj['issues']) == 1, 'final judge: score, Persian summary, issues mapped to chunks')
lo = rep.get('loud') or {}
ok(rep.get('master') and abs(lo.get('lufs', 0) + 16) <= 1.0 and lo.get('tp', 0) <= -1.0, 'master: %.1f LUFS, true peak %.1f dB' % (lo.get('lufs', 0), lo.get('tp', 0)))
with wave.open(rep['master'], 'rb') as w:
    ok(w.getframerate() == 48000 and w.getsampwidth() == 3, 'master is 48 kHz / 24-bit')
raw, _ = VP.read_wav(rep['raw'])
tl = rep['timeline']
gaps = [(tl[k][2], tl[k + 1][1]) for k in range(len(tl) - 1) if tl[k + 1][1] - tl[k][2] > 0.1]
quiet = [raw[int(a * SR) + 600:int(b * SR) - 600] for a, b in gaps]
ok(gaps and all(q.size and float(np.abs(q).max()) > 0 and float(np.sqrt((q ** 2).mean())) < 0.02 for q in quiet), 'pauses are room tone: never digital zero, still quiet')
ok(all(tl[k + 1][1] >= tl[k][2] for k in range(len(tl) - 1)), 'timeline in order')
hk = [k for k, c in enumerate(rep['chunks']) if c.get('hard_cut')][0]
ok(abs(tl[hk + 1][1] - tl[hk][2]) < 0.002, 'hard cut: the next chunk starts right away')
vdb = float(np.percentile(VP.frame_db(raw, SR), 95))
bk = [k for k, c in enumerate(rep['chunks']) if c.get('breath_before')]
if bk:
    a, b = tl[bk[0] - 1][2], tl[bk[0]][1]
    seg = raw[int(a * SR):int(b * SR)]
    ok(float(np.percentile(VP.frame_db(seg, SR), 98)) < vdb - 15, 'breaths are very quiet (>15 dB under the voice)')
else:
    ok(True, 'no breath needed in this short script')
ok(os.path.isfile(os.path.join(EP, 'voice', 'report.json')) and json.load(open(os.path.join(EP, 'voice', 'report.json'), encoding='utf-8'))['chunks'][0].get('x') is None, 'report.json saved (without audio)')
ok(any('برداشت' in m for m in msgs) and any('LUFS' in m for m in msgs), 'Persian progress messages')

# cache: second run reuses everything
CALLS.clear(); W.calls.clear()
rep2 = VP.render(PL, gen, EP, {'narrator': pf, 'lumo': None}, {'vox_judge_final': False}, FakeWhisper(), W, FF, progress=lambda m: None)
ok(rep2['reused'] == len(PL) and not CALLS, 'second run: all chunks reused, nothing generated')
rep3 = VP.render(PL, gen, EP, {'narrator': pf, 'lumo': None}, {'vox_judge_final': False}, FakeWhisper(), None, FF, progress=lambda m: None, only={teeth['i']})
ok(rep3['made'] == 1 and rep3['reused'] == len(PL) - 1, '"only the flagged chunks" re-renders just those')
# pick another take
alt = [t['file'] for t in first['takes'] if t['file'] != first['best']][0]
rep4 = VP.choose(os.path.join(EP, 'voice'), 1, alt, {'narrator': pf}, {}, FF, progress=lambda m: None)
c1 = [c for c in rep4['chunks'] if c['i'] == 1][0]
ok(c1['best'] == alt and c1['picked_by_user'] and rep4.get('master'), 'review page: another take -> assembled + mastered again')
try:
    VP.choose(os.path.join(EP, 'voice'), 1, 'nope.wav', {'narrator': pf}, {}, FF)
    ok(False, 'unknown take -> error')
except RuntimeError as e:
    ok(str(e) == 'NO_TAKE', 'unknown take -> NO_TAKE')

# judge off after errors, Lumo pitch shift without a Lumo profile
class BadWeb:
    def __init__(self):
        self.n = 0

    def _gemini_only(self, *a, **k):
        self.n += 1
        raise RuntimeError('NO_GEMINI_KEY')


bw = BadWeb()
EP2 = os.path.join(TMP, 'ep2'); os.makedirs(EP2)
CALLS.clear()
VP.render(PL[:3], gen, EP2, {'narrator': pf, 'lumo': None}, {'vox_takes': 2}, FakeWhisper(), bw, FF, progress=lambda m: None)
ok(bw.n == 1, 'no Gemini key: the judge is asked once, then the local judge alone')
ok(VP.pitch_shift(FF, tone_words(4, 165), 3.5).size > 0, 'Lumo pitch shift (+3.5 semitones) works')
sh = VP.pitch_shift(FF, tone_words(8, 165, wobble=0), 3.5)
ok(abs(VP.prosody(VP.resample(sh, SR, 16000))['f0'] - 140 * 2 ** (3.5 / 12)) < 14, 'pitch really moved up ~3.5 semitones')

# ---- 8. worker protocol (fake model) + GPU lock
import voxlocal as VL
import upscale as UP
w = VL.Worker(sys.executable, log=lambda m: None, env={'TRILOMO_VOX_FAKE': '1'}, idle=30)
out = os.path.join(TMP, 'w.wav')
r = w.gen({'text': 'one two three four', 'cfg': 2.0, 'steps': 22, 'seed': 3}, out)
ok(r['ok'] and r['sr'] == 48000 and os.path.isfile(out) and r['dur'] > 1, 'worker: one generation (%.2f s)' % r['dur'])
held = []
UP.GPU_LOCK.acquire()
th = threading.Thread(target=lambda: held.append(w.gen({'text': 'five six', 'seed': 4}, out)))
th.start(); th.join(1.5)
ok(not held, 'a generation waits while the GPU lock is held (2K upscaler)')
UP.GPU_LOCK.release(); th.join(30)
ok(held and held[0]['ok'], '…and runs right after')
w.p.stdin.write('{"cmd": "quit"}\n'); w.p.stdin.flush(); w.p.wait(10)
r = w.gen({'text': 'back again', 'seed': 5}, out)
ok(r['ok'], 'worker exited (idle) -> started again on the next chunk')
w.stop()
chk = VL.check(sys.executable, force=True)
ok(set(chk) >= {'ok', 'voxcpm', 'torch', 'cuda'}, 'install check reports voxcpm / torch / cuda')

# ---- 9. engine glue
import engine as E
E.CFG['vox_fake'] = True
VL.ST['check'] = {'py': E.vox_py(), 'ok': True, 'voxcpm': True, 'torch': '2.5', 'cuda': True, 'gpu': 'Fake GPU'}; VL.ST['check_t'] = 9e12
os.makedirs(os.path.join(E.DATA, 'voice'), exist_ok=True)
shutil.copytree(pdir, E.vox_dir('narrator'), dirs_exist_ok=True)
ok(E.vox_engine() == ('local', ''), 'VoxCPM2 installed + my voice -> renders locally')
st = E.vox_status()
ok(st['engine'] == 'local' and st['profile']['clip_s'] == pf['clip_s'] and 'embed' not in st['profile'], 'status: engine + profile summary (no fingerprint)')
E.CFG['vox_engine'] = 'voicestudio'
ok(E.vox_engine()[0] in ('', 'voicestudio'), 'engine setting is respected')
E.CFG['vox_engine'] = 'auto'
S = "NARRATOR: How long would you last in every prehistoric ocean? Five hundred million years ago, the water is warm.\nLUMO: I have the best eyes!\nNARRATOR: As we were saying."
sid = E.save_script('storyboard', 'sb', S, {}, {'shots': [], 'vox': VC.rule_chunks(S), 'title_fa': 'تست'})
E.VS.qa_model = lambda cfg: FakeWhisper()
orig_gen = E._vox_gen


def fake_gen(kind, tmp):
    ok(kind == 'local', 'engine picks the local worker')
    return gen


E._vox_gen = fake_gen
E.CFG['vox_judge'] = False
E.vs_render(sid, {})
J = E.VSJ[sid]
ok(not J.get('error') and J['msg'].startswith('✅') and 'LUFS' in J['msg'], 'storyboard voice: done (%s)' % (J.get('error') or J['msg'])[:80])
d = E.ep_dir(sid, 'تست')
ok(os.path.isfile(os.path.join(d, 'voice_src.wav')) and json.load(open(os.path.join(d, 'voice_src.json'), encoding='utf-8'))['source'] == 'voxpipe', 'mastered voice becomes the episode voice')
sm = E.ep_state(sid).get('vox') or {}
ok(sm.get('chunks') and sm['master'] and sm['engine'] == 'local' and all('file' in t for c in sm['chunks'] for t in c['takes']), 'ep_state carries the review summary')
srv = E._Srv(('127.0.0.1', 0), E.H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]


def get(path, raw=False):
    b = urllib.request.urlopen('http://127.0.0.1:%d%s' % (port, path), timeout=20).read()
    return b if raw else json.loads(b)


def post(path, body):
    rq = urllib.request.Request('http://127.0.0.1:%d%s' % (port, path), json.dumps(body).encode(), {'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(rq, timeout=60).read())


ok(get('/api/vox/status')['engine'] == 'local', '/api/vox/status')
ok('ten seconds of silence' in get('/api/vox/script')['text'], '/api/vox/script: the text to read')
tk = sm['chunks'][0]['takes'][-1]['file']
ok(get('/api/vox/file?id=%d&f=%s' % (sid, tk), True)[:4] == b'RIFF', '/api/vox/file serves a take')
ok(get('/api/vox/file?id=%d&f=voice_master.wav' % sid, True)[:4] == b'RIFF', '/api/vox/file serves the master (A/B)')
try:
    get('/api/vox/file?id=%d&f=..%%2F..%%2Fsecret.wav' % sid, True); ok(False, 'path escape blocked')
except urllib.error.HTTPError as e:
    ok(e.code == 404, 'path escape blocked')
o = post('/api/vox/choose', {'id': sid, 'i': sm['chunks'][0]['i'], 'file': sm['chunks'][0]['takes'][0]['file']})
ok(o.get('vox') and o['vox']['chunks'][0]['picked'], '/api/vox/choose')
# ---- 1.5.6 takes desk: many ticks at once, a direction per line (sound / pause = no GPU; manner = new takes for that line only)
import time as _t
vd = os.path.join(d, 'voice')
sm = E.ep_state(sid)['vox']
pk = [{'i': c['i'], 'file': c['takes'][-1]['file']} for c in sm['chunks'][:2]]
o = post('/api/vox/choose_many', {'id': sid, 'picks': pk})
ok(not o.get('error') and all(c['picked'] and c['best'] == p['file'] for c, p in zip(o['vox']['chunks'], pk)), 'desk: two ticks applied in one call')
ok(post('/api/vox/choose_many', {'id': sid, 'picks': [{'i': 1, 'file': 'nope.wav'}]}).get('error') == 'NO_TAKE', 'desk: an unknown take is refused')
dr = post('/api/vox/direct', {'id': sid, 'i': 1, 'note': 'پوف از خستگی', 'dry': 1})
ok(dr['ok'] and dr['plan']['fx'] == {'post': 'puff'} and not dr['plan']['regen'], 'desk dry: «پوف از خستگی» = a puff after the line, no new takes')
ok(post('/api/vox/direct', {'id': sid, 'i': 1, 'note': 'سلام', 'dry': 1}).get('error') == 'NOT_UNDERSTOOD', 'desk: a note it does not understand says so')
L0 = VP.read_wav(os.path.join(vd, '_ASSEMBLED_raw.wav'))[0].size
o = post('/api/vox/direct', {'id': sid, 'i': 1, 'note': 'آخر این دیالوگ یه نفس بکش'})
c1 = o['vox']['chunks'][0]
L1 = VP.read_wav(os.path.join(vd, '_ASSEMBLED_raw.wav'))[0].size
ok(not o.get('error') and c1['fx'] == {'post': 'breath'} and L1 > L0 + SR * 0.2, 'desk: «نفس آخر» adds a breath after line 1 (+%.2f s), no GPU' % ((L1 - L0) / SR))
o = post('/api/vox/direct', {'id': sid, 'i': 1, 'note': 'مکث ۱ ثانیه بعدش'})
ok(o['vox']['chunks'][0]['fx'] == {'post': 'breath', 'pause_add': 1000}, 'desk: a pause note keeps the breath (both stay)')
dirs = VP.load_directions(vd)
ok(len(dirs) == 1 and list(dirs.values())[0]['fx'].get('pause_add') == 1000, 'desk: directions saved by line text (directions.json)')
CALLS.clear()
ci = sm['chunks'][1]['i']; n_old = len(sm['chunks'][1]['takes'])
o = post('/api/vox/direct', {'id': sid, 'i': ci, 'note': 'آهسته‌تر و مرموز بخوان'})
ok(not o.get('error') and o['plan']['regen'] and 'slightly slower' in o['plan']['instruction'], 'desk: a manner note starts new takes (%s)' % o['plan'].get('instruction'))
for _ in range(300):
    if not E.VSJ[sid].get('running'):
        break
    _t.sleep(0.2)
ok(not E.VSJ[sid].get('error'), 'desk: the regeneration job finished (%s)' % (E.VSJ[sid].get('error') or E.VSJ[sid].get('msg', ''))[:60])
sm2 = E.ep_state(sid)['vox']
c2x = next(c for c in sm2['chunks'] if c['i'] == ci)
ok(CALLS and all(r['text'] == c2x['text'] for r in CALLS), 'desk: only that line was rendered again (%d takes)' % len(CALLS))
ok(all(r['mode'] == 'control' and r['instruction'].startswith('(') and 'mysterious' in r['instruction'] for r in CALLS), 'desk: VoxCPM2 gets the control instruction with your voice')
ok(any('_d' in t['file'] and not t['old'] for t in c2x['takes']) and sum(1 for t in c2x['takes'] if t['old']) == n_old, 'desk: new takes beside the old ones (%d new + %d old)' % (sum(1 for t in c2x['takes'] if not t['old']), n_old))
ok(next(c for c in sm2['chunks'] if c['i'] == 1)['fx'].get('post') == 'breath', 'desk: the breath of line 1 survives the re-render')
o = post('/api/vox/direct', {'id': sid, 'i': 1, 'clear': 1})
ok(o['vox']['chunks'][0]['fx'] == {} and len(VP.load_directions(vd)) == 1, 'desk: ✕ clears the note of one line')
CALLS.clear()
o = post('/api/vox/direct', {'id': sid, 'i': ci, 'note': 'دوباره بساز'})
for _ in range(300):
    if not E.VSJ[sid].get('running'):
        break
    _t.sleep(0.2)
ok(CALLS and all('mysterious' in r['instruction'] for r in CALLS) and all(r['seed'] % 1009 != 31 or r['seed'] > 7919 for r in CALLS), 'desk: «دوباره» = fresh seeds, the manner stays')
cj2 = open(os.path.join(HERE, 'web', 'content.js'), encoding='utf-8').read()
ok(all(("defineProperty(window, '%s'" % f) in cj2 for f in ('vxTick', 'vxApply', 'vxDirect', 'vxDry', 'vxClearDir', 'vxPick')), 'desk: every inline handler is exported from the IIFE')
ok('/cx/api/vox/choose_many' in cj2 and 'class="vxck"' in cj2 and 'id="vxn_' in cj2, 'desk UI: checkboxes per take + a note box per line')
for k in ('breath', 'sigh', 'puff'):
    x = VP.nonverbal(k, -20.0, [])
    ok(0.3 < x.size / SR < 1.3 and np.isfinite(x).all() and np.abs(x).max() < 0.6, 'nonverbal %s: %.2f s, quiet next to the voice' % (k, x.size / SR))
o = post('/api/vox/settings', {'vox_takes': 9, 'vox_judge': True, 'vox_lufs': -30})
ok(E.CFG['vox_takes'] == 4 and E.CFG['vox_judge'] is True and E.CFG['vox_lufs'] == -24.0, '/api/vox/settings clamps values')
data = open(os.path.join(TMP, 'rec.wav'), 'rb').read()
E.VS.qa_model = lambda cfg: RecWhisper()
rq = urllib.request.Request('http://127.0.0.1:%d/api/vox/upload?kind=rec&who=narrator&name=me.wav' % port, data, {'Content-Type': 'application/octet-stream'})
o = json.loads(urllib.request.urlopen(rq, timeout=30).read())
ok(o.get('ok'), '/api/vox/upload accepts a recording')
for _ in range(120):
    if not E.VOXP['running']:
        break
    import time; time.sleep(0.25)
ok(not E.VOXP['err'] and E.VOXP['msg'].startswith('✅') and os.path.isfile(os.path.join(E.vox_dir('narrator'), 'recording.wav')), 'profile job finished (%s)' % (E.VOXP['err'] or E.VOXP['msg'])[:70])
rq = urllib.request.Request('http://127.0.0.1:%d/api/vox/upload?kind=rec&name=x.exe' % port, b'xx', {})
ok(json.loads(urllib.request.urlopen(rq, timeout=10).read()).get('error') == 'BAD_TYPE', 'upload: other file types refused')
srv.shutdown()
E._vox_gen = orig_gen
# batch (overnight) uses the same engine choice
src = open(os.path.join(HERE, 'core', 'engine.py'), encoding='utf-8').read()
ok("kind, why = vox_engine() if CFG.get('vox_pipeline') != 'legacy'" in src, 'overnight batch uses the new voice engine choice')

# ---- 10. standalone template + UI + copy log
tpl = open(os.path.join(HERE, 'core', 'vox_render_tpl.py'), encoding='utf-8').read()
ok('--narrator-text' in tpl and 'prompt_wav_path=ref' in tpl and 'else 22' in tpl and 'np.zeros(int(sr * (c.get' not in tpl and '_MASTER.wav' in tpl, 'manual VoxCPM2 script: ultimate clone, 22 steps, soft floor, mastered copy')
cj = open(os.path.join(HERE, 'web', 'content.js'), encoding='utf-8').read()
ok('function vxHtml' in cj and "/cx/api/vox/choose" in cj and "_ASSEMBLED_raw.wav" in cj and 'voice_master.wav' in cj, 'storyboard card: A/B raw vs master + take picker')
ok('NO_MY_VOICE' in cj and 'X.engine' in cj, 'storyboard card: works with the local engine, explains what is missing')
aj = open(os.path.join(HERE, 'web', 'app.js'), encoding='utf-8').read()
ok('id="logCopy"' in aj and "/api/log/bundle" in aj and 'execCommand' in aj and 'saveText(' in aj, 'Settings: 📋 copy log (clipboard + fallback + save as file)')
ok('id="voxCard"' in aj and '/cx/api/vox/upload' in aj and 'MediaRecorder' in aj and '/cx/api/vox/install' in aj, 'Settings: 🎙 my voice (record here / pick a file / install VoxCPM2)')
tp = open(os.path.join(HERE, 'trilomo.py'), encoding='utf-8').read()
ok("if p == '/api/log/bundle':" in tp and 'def log_bundle' in tp and 'mask_secrets(C.cfg)' in tp, 'trilomo.py: /api/log/bundle with hidden secrets')
start = tp.index('_SECRET_K = '); end = tp.index('def _tail_file')
ns = {'re': __import__('re')}
exec(tp[start:end], ns)
m = ns['mask_secrets']({'keys': {'gemini': 'AIzaSyD123456789012345678901234', 'gap': {'t': 'abcdefghijklmnopq'}}, 'gap_token': 'zzzzzzzzzzzzzzzz1', 'keep_engines': True,
                        'ports': {'hub': 8700}, 'gem_account': 'me@example.com', 'note': 'x?key=SECRET1&y=2'})
flat = json.dumps(m)
ok('AIzaSyD1234' not in flat and 'abcdefghijk' not in flat and 'zzzzzzzz' not in flat and 'me@example.com' not in flat and 'SECRET1' not in flat, 'keys, tokens, emails, url keys hidden')
ok(m['keep_engines'] is True and m['ports']['hub'] == 8700, 'normal settings stay readable')
ok(ns['mask_text']('Bearer abcdefghijklmnopqrstu sk-abcdefghijklmnop') == 'Bearer *** sk-***', 'log text: bearer / sk- keys hidden')

# ---- 11. 1.5.0: no new recording - find the real voice, clean it, smart takes, DNSMOS, final cleanup
import voxclean as VCL, voxmos as VM, voxsource as VSRC


def rich_voice(sec=10, f0=130, seed=0):
    """harmonics + two formants + 's' noise bursts + pauses: enough like speech for the measurements"""
    rng = np.random.default_rng(seed); out = []
    while sum(len(o) for o in out) < sec * SR:
        L = int(SR * rng.uniform(0.18, 0.35)); t = np.arange(L) / SR
        f = f0 * 2 ** (rng.normal(0, 2.5) / 12) * (1 + 0.03 * np.sin(2 * np.pi * 3 * t))
        ph = 2 * np.pi * np.cumsum(f) / SR; w = np.zeros(L)
        F1, F2 = rng.uniform(400, 800), rng.uniform(1000, 2200)
        for h in range(1, 120):
            fh = f.mean() * h
            if fh > 20000:
                break
            w += (1 / h ** 0.9 * (1 + 2.5 * np.exp(-((fh - F1) / 150) ** 2) + 1.8 * np.exp(-((fh - F2) / 250) ** 2))) * np.sin(h * ph)
        out.append(w * np.hanning(L) * 0.05)
        if rng.random() < 0.35:
            m = int(SR * 0.09); z = rng.standard_normal(m); Z = np.fft.rfft(z); fr = np.fft.rfftfreq(m, 1 / SR)
            out.append(np.fft.irfft(Z * ((fr > 4500) & (fr < 12000)), m) * np.hanning(m) * 0.08)
        out.append(np.zeros(int(SR * rng.uniform(0.03, 0.12))))
        if rng.random() < 0.12:
            out.append(np.zeros(int(SR * 0.4)))
    x = np.concatenate(out)[:sec * SR].astype(np.float32)
    return x / np.abs(x).max() * 0.6


def degrade(x, noise=0.0, t60=0.0, lp=0, seed=1):
    rng = np.random.default_rng(seed); y = x.astype(np.float64).copy()
    if t60:
        m = int(SR * t60); ir = rng.standard_normal(m) * np.exp(-6.9 * np.arange(m) / m); ir[:int(SR * 0.002)] = 0; ir[0] = 6
        y = np.fft.irfft(np.fft.rfft(y, len(y) + m) * np.fft.rfft(ir, len(y) + m))[:len(y)]; y = 0.5 * y / np.abs(y).max()
    y = y + rng.standard_normal(len(y)) * noise
    if lp:
        Y = np.fft.rfft(y); Y[np.fft.rfftfreq(len(y), 1 / SR) > lp] = 0; y = np.fft.irfft(Y, len(y))
    return y.astype(np.float32)


xv = rich_voice(10)
noisy, rvb, phone = degrade(xv, 0.01), degrade(xv, 0.001, 0.7), degrade(xv, 0.002, 0, 4000)
a0, an, ar, ap = VCL.analyze(xv, SR), VCL.analyze(noisy, SR), VCL.analyze(rvb, SR), VCL.analyze(phone, SR)
ok(a0['snr_db'] > 50 and an['snr_db'] < 32, 'clean: noise measured (clean snr %.0f dB, hissy %.0f dB)' % (a0['snr_db'], an['snr_db']))
ok(3500 < ap['bw_hz'] < 4700 and a0['bw_hz'] > 15000 and an['bw_hz'] > 15000,
   'clean: a phone / codec cut is found (%d Hz); full-band and hissy recordings are not mistaken for one' % ap['bw_hz'])
ok(ar['t60'] >= 0.35 and a0['t60'] < 0.3, 'clean: room reverb time measured (%.2f s vs dry %.2f s)' % (ar['t60'], a0['t60']))
ok(VCL._stationary(noisy, SR) >= 0.5 and VCL._stationary(rvb, SR) < 0.5, 'clean: steady hiss vs room tails told apart')
y0, r0 = VCL.clean_ref(xv, SR)
ok(r0['steps'] == [] and float(np.corrcoef(y0, xv)[0, 1]) > 0.995, 'a clean recording is left alone (nothing to fix = nothing done)')
yn, rn = VCL.clean_ref(noisy, SR)
ok(any(s_.startswith('denoise') for s_ in rn['steps']) and rn['after']['snr_db'] >= an['snr_db'] + 5,
   'hiss: removed (%.0f -> %.0f dB snr)' % (an['snr_db'], rn['after']['snr_db']))
yp, rp_ = VCL.clean_ref(phone, SR)
ok(any(s_.startswith('hf fill') for s_ in rp_['steps']) and VCL.bandwidth(yp, SR) > 6000, 'dull phone sound: the missing highs are rebuilt (%d Hz now)' % VCL.bandwidth(yp, SR))
calls = []
_, rj = VCL.clean_ref(phone, SR, judge=lambda y_, sr_: calls.append(1) or (3.0 if len(calls) == 1 else 2.0))
ok(rj['steps'] == [] and len(calls) >= 2, 'with a judge: a step that makes the voice sound worse is dropped')
_, rk = VCL.clean_ref(noisy, SR, judge=lambda y_, sr_: 2.0 + 0.5 * len(calls.append(1) or calls) / 10)
ok(any(s_.startswith('denoise') for s_ in rk['steps']), 'with a judge: a step that helps is kept')
hum = (xv + 0.2 * np.sin(2 * np.pi * 30 * np.arange(xv.size) / SR)).astype(np.float32)
fc, fs_ = VCL.final_clean(hum, SR)
lv = lambda z: float(np.abs(np.fft.rfft(z)[int(30 * z.size / SR)]))
ok('highpass 70 Hz' in fs_ and 'de-ess' in fs_ and lv(fc) < lv(hum) / 10, 'final cleanup: rumble / hum below the voice removed')
ok(VCL.final_clean(hum, SR, {'vox_clean': False})[1] == [], 'final cleanup can be switched off')
sib = xv.copy(); m_ = int(SR * 0.1); zz = np.random.default_rng(2).standard_normal(m_); ZZ = np.fft.rfft(zz)
ZZ[(np.fft.rfftfreq(m_, 1 / SR) < 5500) | (np.fft.rfftfreq(m_, 1 / SR) > 9000)] = 0
sib[SR:SR + m_] += (np.fft.irfft(ZZ, m_) * 0.9).astype(np.float32)
ds = VCL.deess(sib, SR)
ok(np.abs(ds[SR:SR + m_]).max() < np.abs(sib[SR:SR + m_]).max() * 0.8 and abs(float(np.abs(ds[3 * SR:4 * SR]).max()) - float(np.abs(sib[3 * SR:4 * SR]).max())) < 0.05,
   'de-ess: a piercing s is tamed, the rest of the voice untouched')

# DNSMOS: the stand-in without the model, the real model when it is there (dev machines: TRILOMO_DNSMOS=<dir with tools/dnsmos>)
VM.ST.update(path=os.path.join(TMP, 'nomodel', 'x.onnx'), sess=None)
pc, pn, pr_ = VM.score(xv, SR), VM.score(noisy, SR), VM.score(rvb, SR)
ok(pc['how'] == 'proxy' and pc['ovr'] > pn['ovr'] and pc['ovr'] > pr_['ovr'], 'MOS stand-in (no model yet): clean > hissy, clean > echoey')
ok(VM.score(xv[:SR // 2], SR) is None, 'MOS: under a second -> no score')
ok(VM.URL.endswith('sig_bak_ovr.onnx') and len(VM.MD5) == 32, 'DNSMOS model file is checked by md5 after download')
dn = os.environ.get('TRILOMO_DNSMOS') or '/tmp/dnsdata'
if os.path.isfile(os.path.join(dn, 'tools', 'dnsmos', 'sig_bak_ovr.onnx')):
    VM.setup(dn, fetch=False); VM.ST['sess'] = None
    dc, dnn, drr = VM.score(xv, SR), VM.score(noisy, SR), VM.score(rvb, SR)
    ok(dc['how'] == 'dnsmos' and dc['ovr'] > dnn['ovr'] and dc['ovr'] > drr['ovr'] and dc['bak'] > dnn['bak'],
       'DNSMOS: clean %.2f > hissy %.2f, echoey %.2f' % (dc['ovr'], dnn['ovr'], drr['ovr']))
    ok(VM._md5(VM.ST['path']) == VM.MD5, 'DNSMOS model md5 matches')
    VM.ST.update(path=os.path.join(TMP, 'nomodel', 'x.onnx'), sess=None)
else:
    print('.. DNSMOS model not cached here: real-model checks skipped')
base_m = {'acc': 1.0, 'wpm': 166, 'st_std': 2.4, 'voiced': .5, 'sim': 0.96}
profm = {**prof, 'mos': {'ovr': 3.3, 'how': 'dnsmos'}}
lo_s, lo_i = VP.score({**base_m, 'mos': {'ovr': 2.2, 'how': 'dnsmos'}}, c0, profm)
hi_s, hi_i = VP.score({**base_m, 'mos': {'ovr': 3.2, 'how': 'dnsmos'}}, c0, profm)
ok(any('artefacts' in i for i in lo_i) and not hi_i and hi_s > lo_s + 0.1, 'scoring: a take that sounds buzzy / noisy to DNSMOS loses and is flagged')
ok(VP.score({**base_m, 'mos': {'ovr': 1.5, 'how': 'proxy'}}, c0, profm)[1] == [], 'scoring: the rough stand-in never flags a take')

# finding the voice by itself
FAKE = os.path.join(TMP, 'fake'); APPD = os.path.join(FAKE, 'AppData', 'Roaming')
os.makedirs(os.path.join(APPD, 'VoiceStudio', 'profiles', 'me')); os.makedirs(os.path.join(APPD, 'VoiceStudio', 'outputs'))
os.makedirs(os.path.join(APPD, 'VoiceStudio', 'profiles', 'cache'))
short_src = degrade(np.concatenate([np.zeros(SR // 2, np.float32), tone_words(36, 168, seed=4)]), 0.004)
VP.write_wav(os.path.join(APPD, 'VoiceStudio', 'profiles', 'me', 'ref.wav'), short_src)
open(os.path.join(APPD, 'VoiceStudio', 'profiles', 'me', 'ref.txt'), 'w').write('exact words')
VP.write_wav(os.path.join(APPD, 'VoiceStudio', 'outputs', 'speech_001.wav'), short_src)
VP.write_wav(os.path.join(APPD, 'VoiceStudio', 'profiles', 'cache', 'tmp.wav'), short_src)
EPS_ = os.path.join(FAKE, 'episodes')
for nm, meta in (('1_mine', {'name': 'my dub.m4a', 'dur': 50}), ('2_tts', {'name': 'VoxCPM2 · x', 'source': 'voxpipe'}), ('3_vs', {'name': 'VoiceStudio · _ASSEMBLED_best.wav'})):
    os.makedirs(os.path.join(EPS_, nm)); VP.write_wav(os.path.join(EPS_, nm, 'voice_src.wav'), short_src)
    json.dump(meta, open(os.path.join(EPS_, nm, 'voice_src.json'), 'w'))
DAT = os.path.join(FAKE, 'data'); os.makedirs(os.path.join(DAT, 'voice', 'narrator'))
VP.write_wav(os.path.join(DAT, 'voice', 'narrator', 'recording.wav'), short_src)
envf = {'APPDATA': APPD, 'USERPROFILE': FAKE, 'HOME': FAKE}
VSRC._CACHE['t'] = 0
cs = VSRC.find({}, DAT, EPS_, os.path.join(FAKE, 'found'), env=envf, use_api=False)
kinds = [c['kind'] for c in cs]; names = ' '.join(c['path'] for c in cs)
ok(kinds == ['recording', 'voicestudio_dir', 'episode'] and cs[1]['text'] == 'exact words',
   'voice sources found best-first: older recording, VoiceStudio profile reference (+ its text), an episode you dubbed yourself (%s)' % kinds)
ok('outputs' not in names and 'cache' not in names and '2_tts' not in names and '3_vs' not in names, 'never a TTS output / cache / generated episode voice (cloning a clone loses the voice)')


class _VS(__import__('http.server').server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == '/profiles':
            b = json.dumps([{'id': 'p1', 'name': 'Me', 'kind': 'clone', 'ref_text': 'hello there my friend'},
                            {'id': 'p2', 'name': 'Calm lady', 'kind': 'design'}]).encode(); ct = 'application/json'
        elif self.path == '/profiles/p1/audio':
            b = open(os.path.join(APPD, 'VoiceStudio', 'profiles', 'me', 'ref.wav'), 'rb').read(); ct = 'audio/wav'
        else:
            self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header('Content-Type', ct); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)


vsrv = __import__('http.server').server.HTTPServer(('127.0.0.1', 0), _VS)
threading.Thread(target=vsrv.serve_forever, daemon=True).start()
vcfg = {'vs_url': 'http://127.0.0.1:%d' % vsrv.server_address[1], 'vs_voice_narrator': 'Me'}
fv = VSRC.from_voicestudio(vcfg, os.path.join(FAKE, 'found'))
ok(len(fv) == 1 and fv[0]['text'] == 'hello there my friend' and fv[0]['prio'] == 1 and open(fv[0]['path'], 'rb').read(4) == b'RIFF',
   'VoiceStudio open: your clone profile\'s reference audio + exact text fetched (designed voices skipped)')
vsrv.shutdown()


class ShortWhisper:
    """hears 36 words, a sentence every 6, at the tone positions"""
    def transcribe(self, x16, **kw):
        per = 60.0 / 168; t0 = 0.5; ws = []
        for k in range(36):
            ws.append(Wd(' w%d%s' % (k, '.' if k % 6 == 5 else ''), t0 + k * per, t0 + k * per + per * 0.78))
        return [Seg(ws)], None


sp = VP.build_profile(FF, os.path.join(APPD, 'VoiceStudio', 'profiles', 'me', 'ref.wav'), os.path.join(TMP, 'shortp'), ShortWhisper(), 'exact words',
                      progress=lambda m: None, clean=True, min_s=6, min_words=10, kind='voicestudio_dir')
ok(sp['ver'] == 2 and 4.5 <= sp['clip_s'] <= 14.5 and sp['kind'] == 'voicestudio_dir' and sp.get('mos'),
   'a short found reference (13 s) is enough: cleaned, clip %.1f s, quality stored' % sp['clip_s'])
ok(any(s_.startswith('denoise') for s_ in sp['clean']), 'the found reference was cleaned first (%s)' % sp['clean'])
try:
    VP.build_profile(FF, os.path.join(APPD, 'VoiceStudio', 'profiles', 'me', 'ref.wav'), os.path.join(TMP, 'shortq'), ShortWhisper(), '', progress=lambda m: None)
    ok(False, 'a fresh recording still needs 20 s')
except RuntimeError as e:
    ok(str(e) == 'RECORDING_TOO_SHORT', 'a fresh recording still needs 20 s')

# engine: a 1.4.8 profile is remade (cleaned) from its own recording; with no profile at all the found voice is used
E.VS.qa_model = lambda cfg: RecWhisper()
E.VS.status = lambda cfg: {'online': False}
pj = os.path.join(E.vox_dir('narrator'), 'profile.json'); po = json.load(open(pj, encoding='utf-8')); po.pop('ver', None); po.pop('clean', None)
json.dump(po, open(pj, 'w', encoding='utf-8'))
VSRC._CACHE['t'] = 0
up = E.vox_auto_profile('narrator', progress=lambda m: None)
ok(up and up.get('ver') == 2 and up.get('kind') == 'recording' and 'clean' in up and os.path.isfile(os.path.join(E.vox_dir('narrator'), 'recording.wav')),
   '1.4.8 profile -> remade from its own recording with the cleanup (%s)' % (up or {}).get('found'))
ok(E.vox_auto_profile('narrator', progress=lambda m: None)['id'] == up['id'], 'an up-to-date profile is not remade')
shutil.rmtree(E.vox_dir('narrator'))
os.environ['APPDATA'] = APPD
E.VS.qa_model = lambda cfg: ShortWhisper()
VSRC._CACHE['t'] = 0
ok(E.vox_engine() == ('local', ''), 'no profile, but a real recording can be found -> still the local engine')
E.VOXP.update(running=False, err='', msg='')
E.vox_auto_job('narrator')
P2 = E.vox_profiles()['narrator']
ok(not E.VOXP['err'] and E.VOXP['msg'].startswith('✅') and P2 and P2['found'].startswith('VoiceStudio'),
   'no recording at all: your VoiceStudio reference is found, cleaned and used (%s)' % (E.VOXP['err'] or E.VOXP['msg'])[:90])
stt = E.vox_status()
ok(stt['profile']['found'] and 'sources' in stt and 'mos_ready' in stt and stt['smart'] and stt['clean'], 'status shows where the voice came from, sources, smart takes, cleanup')
shutil.rmtree(E.vox_dir('narrator')); os.environ.pop('APPDATA', None); VSRC._CACHE['t'] = 0
E.vox_auto_job('narrator')                               # (the only episode voice here was made by the TTS)
ok(E.VOXP['err'] == 'NO_VOICE_SOURCE' and not E.vox_profiles()['narrator'], 'nothing real found -> NO_VOICE_SOURCE (only then the app asks for a file)')
src2 = open(os.path.join(HERE, 'core', 'engine.py'), encoding='utf-8').read()
ok("if u.path == '/api/vox/auto':" in src2 and "vox_auto_profile('narrator'" in src2 and 'VMOS.ensure' in src2, 'engine: /api/vox/auto, auto profile on the way to a render, DNSMOS fetched at start')
aj2 = open(os.path.join(HERE, 'web', 'app.js'), encoding='utf-8').read()
ok('id="voxAuto"' in aj2 and 'NO_VOICE_SOURCE' in aj2 and 'id="voxSmart"' in aj2 and 'id="voxClean"' in aj2 and 'NO_ENV' in aj2,
   'Settings: find my voice, smart takes, final cleanup, clear errors')

# ---- 12. 1.5.2: no more time-outs in the middle of the takes (quality settings unchanged)
import time as _t
wq = VL.Worker(sys.executable, log=lambda m: None, env={'TRILOMO_VOX_FAKE': '1', 'TRILOMO_VOX_FAKE_SLOW': '3', 'TRILOMO_VOX_HB': '0.4'}, idle=30)
lr = wq.load()
ok(lr['ok'] and lr.get('device') == 'fake', 'model loaded up front (device reported: %s)' % lr.get('device'))
t0 = _t.time()
r = wq.call({'cmd': 'gen', 'text': 'a slow card', 'seed': 1, 'out': os.path.join(TMP, 'slow.wav')}, timeout=60, quiet=1.5)
ok(r['ok'] and _t.time() - t0 > 2.5, 'a take slower than the silence limit still finishes: the heartbeat shows it is working (%.1f s)' % (_t.time() - t0))
ok(wq.keep(1800)['idle'] == 1800 and wq.idle == 1800, 'during a voice job the model stays loaded (no reload between chunks)')
wq.stop()
ws = VL.Worker(sys.executable, log=lambda m: None, env={'TRILOMO_VOX_FAKE': '1', 'TRILOMO_VOX_FAKE_SLOW': '6', 'TRILOMO_VOX_HB': '100'}, idle=30)
try:
    ws.call({'cmd': 'gen', 'text': 'stuck', 'seed': 1, 'out': os.path.join(TMP, 'st.wav')}, timeout=60, quiet=1.5); e1 = ''
except RuntimeError as e:
    e1 = str(e)
ok(e1 == 'VOX_STUCK' and ws.p is None, 'a really stuck worker (no sign of life) is cut and restarted (%s)' % e1)
r = ws.call({'cmd': 'ping'}, timeout=20)
ok(r['ok'], '... and the next call starts a fresh worker')
ws.stop()
FAILS = {'n': 0}


def flaky(req):                     # take 1 of chunk 2 times out once (then works); chunk 3 take 2 fails twice -> skipped
    i = req['seed'] // 1009; k = (req['seed'] % 1009) // 31
    if i == 2 and k == 1 and FAILS['n'] == 0:
        FAILS['n'] += 1; raise RuntimeError('VOX_TIMEOUT')
    if i == 3 and k == 2:
        raise RuntimeError('VOX_STUCK')
    return gen(req)


EP3 = os.path.join(TMP, 'ep3'); os.makedirs(EP3)
m3 = []
rp3 = VP.render(PL[:4], flaky, EP3, {'narrator': pf, 'lumo': None}, {'vox_judge_final': False}, FakeWhisper(), None, FF, progress=m3.append)
c3 = {c['i']: c for c in rp3['chunks']}
ok(len(c3) == 4 and rp3.get('raw') and os.path.isfile(rp3['raw']), 'a timed-out take does not end the job: all chunks made')
ok(len(c3[2]['takes']) >= PL[1]['takes'] and any(t['file'].endswith('_t1.wav') for t in c3[2]['takes']) and any('یک بار دیگر' in m for m in m3), '... the take that timed out was tried again (%d takes)' % len(c3[2]['takes']))
ok(len(c3[3]['takes']) == PL[2]['takes'] - 1 and c3[3]['best'], '... a take that keeps failing is skipped, the others are used')
ok(PL[0]['takes'] == 6 and PL[0]['steps'] == 22, 'quality unchanged: 6 takes for the hook, 22 steps')


def dead_on_3(req):
    if req['seed'] // 1009 == 3:
        raise RuntimeError('VOX_STUCK')
    return gen(req)


EP4 = os.path.join(TMP, 'ep4'); os.makedirs(EP4)
try:
    VP.render(PL[:4], dead_on_3, EP4, {'narrator': pf, 'lumo': None}, {'vox_judge_final': False}, FakeWhisper(), None, FF, progress=lambda m: None); e4 = ''
except RuntimeError as e:
    e4 = str(e)
part = json.load(open(os.path.join(EP4, 'voice', 'report.json'), encoding='utf-8'))
ok(e4.startswith('VOX_TAKE_FAILED') and [c['i'] for c in part['chunks']] == [1, 2] and part.get('partial'),
   'a broken engine stops the job, but the finished chunks are saved (%s)' % e4[:40])
CALLS.clear()
rp4 = VP.render(PL[:4], gen, EP4, {'narrator': pf, 'lumo': None}, {'vox_judge_final': False}, FakeWhisper(), None, FF, progress=lambda m: None)
ok(rp4['reused'] == 2 and rp4['made'] == 2 and not any(c['seed'] // 1009 in (1, 2) for c in CALLS), 'pressing again goes on from chunk 3 (chunks 1-2 not made again)')
c2 = open(os.path.join(HERE, 'web', 'content.js'), encoding='utf-8').read()
ok('VOX_STUCK' in c2 and 'VOX_TAKE_FAILED' in c2 and 'vsErr(J.error)' in c2 and 'J.warn' in c2, 'clear Persian messages + the CPU warning on the voice card')
e2 = open(os.path.join(HERE, 'core', 'engine.py'), encoding='utf-8').read()
ok('w.load()' in e2 and "w.keep(int(CFG.get('vox_job_idle') or 1800))" in e2 and 'timeout=max(900, 300 + 60 * words)' in e2, 'engine: model loaded first, kept for the job, cap grows with the text')
wk = open(os.path.join(HERE, 'core', 'vox_worker.py'), encoding='utf-8').read()
ok('local_files_only=True' in wk, 'a downloaded model loads from disk without asking huggingface.co (filtering)')

shutil.rmtree(TMP, ignore_errors=True)
print('\n%d checks, %d failed' % (n, bad))
sys.exit(1 if bad else 0)
