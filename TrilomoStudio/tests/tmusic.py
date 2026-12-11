"""1.2 background music (YouTube Audio Library only) + YouTube policy check.
  1. analysis: tempo, key + mode (Camelot), quiet intro, sections, mood from the sound - on synthetic tracks with known answers
  2. library: inbox / robot folders, robot metadata (licence, attribution), known artists, used-tracks memory
  3. planner: story mood map -> segments (Shorts 1-3, >= 8 s), borders on narration pauses, tracks that fit + don't clash
     (key / tempo), never the tracks of the last videos, crossfade vs dip vs hit, back-timed ending, entry points
  4. outputs: edit (normalize), native mix (timed segments, ducked), Premiere A3/A4 + markers + level keyframes, cue sheet,
     credits ("edited for length"), licence-proof folder, replace / lock
  5. robot: Studio row parsing, catalogue picks (benchmark artists, no duplicates)
  6. policy: template repetition, AI persona on sensitive topics, disclosure from the picture style, music outside the library,
     shock words, reused content, YPP rules; wiring (stations, QC, pack, UI)
Run: python3 tests/tmusic.py"""
import os, sys, json, shutil, tempfile, types, subprocess, wave
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
TMP = tempfile.mkdtemp(prefix='tmusic_')
import numpy as np
import music as M
import musicbot as MB
import policy as PO

fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


def ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which('ffmpeg')


SR = 22050
PCS = {'C': 0, 'C#': 1, 'D': 2, 'D#': 3, 'E': 4, 'F': 5, 'F#': 6, 'G': 7, 'G#': 8, 'A': 9, 'A#': 10, 'B': 11}


def synth(path, key, minor, bpm, dur, quiet_intro=0.0, seed=1):
    rng = np.random.default_rng(seed)

    def tone(f, d):
        t = np.arange(int(d * SR)) / SR
        env = np.minimum(1, t * 20) * np.exp(-t * 1.2)
        return (np.sin(2 * np.pi * f * t) + 0.4 * np.sin(4 * np.pi * f * t) + 0.2 * np.sin(6 * np.pi * f * t)) * env

    def chord(r, m, d):
        return sum(tone(130.81 * 2 ** ((r + i) / 12.0), d) for i in (0, 3 if m else 4, 7)) + 0.6 * tone(65.41 * 2 ** (r / 12.0), d)
    pc = PCS[key]
    prog = [(0, True), (5, True), (7, True), (0, True)] if minor else [(0, False), (7, False), (9, True), (5, False)]
    beat = 60.0 / bpm
    bar = 4 * beat
    N_ = int(dur * SR)
    out = np.zeros(N_)
    t, k = 0.0, 0
    while t < dur:
        r, m = prog[k % 4]
        c = chord((pc + r) % 12, m, bar)
        i0 = int(t * SR)
        s = c[:max(0, min(len(c), N_ - i0))]
        out[i0:i0 + len(s)] += s * 0.25
        t += bar
        k += 1
    kick = np.sin(2 * np.pi * 55 * np.arange(int(0.15 * SR)) / SR) * np.exp(-np.arange(int(0.15 * SR)) / SR * 30)
    hat = rng.standard_normal(int(0.03 * SR)) * np.exp(-np.arange(int(0.03 * SR)) / SR * 150) * 0.2
    b = 0
    while b * beat < dur:
        i0 = int(b * beat * SR)
        if b * beat >= quiet_intro:
            s = kick[:max(0, min(len(kick), N_ - i0))]
            out[i0:i0 + len(s)] += s * 0.9
        j0 = int((b + 0.5) * beat * SR)
        s = hat[:max(0, min(len(hat), N_ - j0))]
        out[j0:j0 + len(s)] += s
        b += 1
    if quiet_intro:
        out[:int(quiet_intro * SR)] *= 0.15
    out = out / np.abs(out).max() * 0.8
    subprocess.run([ffmpeg(), '-y', '-v', 'error', '-f', 's16le', '-ar', str(SR), '-ac', '1', '-i', '-', '-b:a', '128k', path],
                   input=(out * 32767).astype(np.int16).tobytes(), check=True)


# ================================================================ 1. analysis
DATA = os.path.join(TMP, 'data')
CFG = {}
M.init(log=lambda *a: None, cfg=lambda: CFG, save_cfg=lambda u: CFG.update(u), data_home=lambda: DATA)
lib = M.lib_dir()
ok(all(os.path.isdir(os.path.join(lib, d)) for d in ('audiolibrary', 'inbox', '_proof')), 'music folders: audiolibrary (robot), inbox (yours), _proof')
inbox, robot = os.path.join(lib, 'inbox'), os.path.join(lib, 'audiolibrary')
TR = [('Night Archive - Density & Time.mp3', inbox, 'A', True, 96, 75, 8.0), ('Bright Steps - Jeremy Blake.mp3', inbox, 'C', False, 120, 60, 0),
      ('Cold Signal - The Grey Room.mp3', robot, 'E', True, 84, 90, 0), ('Paper Boats - Aakash Gandhi.mp3', inbox, 'G', False, 100, 70, 0),
      ('Wobble Walk - Bad Snacks.mp3', inbox, 'F', False, 108, 50, 0), ('Last Light - Kevin MacLeod.mp3', robot, 'D', True, 72, 80, 0),
      ('Low Tide - Unknown Band.mp3', inbox, 'A', True, 95, 64, 0)]
for i, (fn, d, key, mi, bpm, dur, qi) in enumerate(TR):
    synth(os.path.join(d, fn), key, mi, bpm, dur, qi, seed=i)
res = {}
for fn, d, key, mi, bpm, dur, qi in TR:
    res[fn] = M.analyse(os.path.join(d, fn))
good_bpm = all(abs(res[fn]['bpm'] - bpm) / bpm < 0.02 for fn, d, key, mi, bpm, dur, qi in TR)
ok(good_bpm, 'tempo within 2%% on every track (%s)' % [res[t[0]]['bpm'] for t in TR])
good_key = all(res[fn]['key'] == key + ('m' if mi else '') for fn, d, key, mi, bpm, dur, qi in TR)
ok(good_key, 'key + major/minor right on every track (%s)' % [res[t[0]]['key'] for t in TR])
ok(M.camelot(0, 'major') == '8B' and M.camelot(9, 'minor') == '8A' and M.camelot(7, 'major') == '9B' and M.camelot(4, 'minor') == '9A', 'Camelot wheel (C=8B, Am=8A, G=9B, Em=9A)')
ok(M.cam_dist('8A', '8B') == 1 and M.cam_dist('8A', '9A') == 1 and M.cam_dist('12B', '1B') == 1 and M.cam_dist('8A', '3B') >= 4, 'key distance: relative / neighbour = 1, far = clash')
ok(M.tempo_clash(120, 60) == 0 and M.tempo_clash(96, 100) < 0.4 and M.tempo_clash(72, 120) > 0.9, 'tempo feel: double / half time is the same feel; 72 vs 120 clashes')
na = res['Night Archive - Density & Time.mp3']
ok(7 <= na['intro'] <= 11, 'quiet intro found (%.1f s, real 8 s)' % na['intro'])
ok(len(na['curve']) >= 140 and 0 < na['energy'] < 1 and na['rms_db'] < 0, 'energy curve per 0.5 s + loudness')
mm_ = {fn: max(r['mood_est'], key=r['mood_est'].get) for fn, r in res.items()}
ok(mm_['Last Light - Kevin MacLeod.mp3'] in ('dark', 'sad', 'dramatic') and mm_['Bright Steps - Jeremy Blake.mp3'] in ('happy', 'bright', 'funky', 'inspirational'),
   'mood from the sound: minor + slow = dark/sad, major + fast = happy/bright (%s)' % mm_)

# ================================================================ 2. library
json.dump({'title': 'Cold Signal', 'artist': 'The Grey Room', 'genre': 'cinematic', 'moods': ['dark'], 'license': 'yal', 'downloaded': '2026-11-25 10:00',
           'proof': ''}, open(os.path.join(robot, 'Cold Signal - The Grey Room.mp3.json'), 'w'))
json.dump({'title': 'Last Light', 'artist': 'Kevin MacLeod', 'genre': 'cinematic', 'moods': ['sad'], 'license': 'cc-by',
           'attribution': 'Last Light by Kevin MacLeod is licensed under a Creative Commons Attribution 4.0 licence. https://creativecommons.org/licenses/by/4.0/',
           'downloaded': '2026-11-25 10:01'}, open(os.path.join(robot, 'Last Light - Kevin MacLeod.mp3.json'), 'w'))
r = M.scan()
ix = M.load_index()
T = {t['title']: t for t in ix['tracks'].values()}
ok(r['tracks'] == 7 and r['new'] == 7 and all(t.get('a') for t in T.values()), 'scan: 7 tracks indexed + analysed (%s)' % r)
ok(T['Cold Signal']['how'] == 'robot' and T['Cold Signal']['genre'] == 'cinematic' and T['Night Archive']['how'] == 'inbox' and T['Night Archive']['artist'] == 'Density & Time',
   'robot metadata (genre / mood) + "Title - Artist.mp3" names')
ok(M.needs_credit(T['Last Light']) and not M.needs_credit(T['Cold Signal']), 'Creative Commons track needs a credit, Audio Library licence does not')
ok(T['Night Archive']['known_artist'] and not T['Low Tide']['known_artist'], 'known Audio Library artists vs an unknown one (a hint only)')
r2 = M.scan()
ok(r2['new'] == 0, 'second scan: nothing analysed again')
pub = M.lib_public()
ok(len(pub) == 7 and all('camelot' in p for p in pub), 'library list for the page')
M.set_meta(T['Low Tide']['id'], {'moods': ['dark', 'nonsense']})
ok(M.load_index()['tracks'][T['Low Tide']['id']]['moods'] == ['dark'], 'your mood tag is kept (only Audio Library moods)')
b = M.benchmark()
ok(b['videos'] >= 156 and any(a.startswith('density & time') for a in b['artists']) and b['tracks'][0]['n'] >= 2, 'benchmark seed: 156 storytelling / documentary videos, Density & Time on top')

# ================================================================ 3. planner on a fake project
P = os.path.join(TMP, 'proj')
for d in ('09_audio', '10_export', '08_premiere/native', '03_voice'):
    os.makedirs(os.path.join(P, d), exist_ok=True)
vw = os.path.join(P, '03_voice', 'voice.wav')
with wave.open(vw, 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
    t = np.arange(48000 * 48) / 48000.0
    sig = (np.sin(2 * np.pi * 220 * t) * 0.3 * (np.sin(2 * np.pi * 0.7 * t) > 0)).astype(np.float32)
    w.writeframes((sig * 32767).astype(np.int16).tobytes())
words = []
tt = 0.3
for i in range(80):
    words.append({'t': round(tt, 2), 'e': round(tt + 0.35, 2), 'w': 'w%d.' % i if i in (30, 52) else 'w%d' % i})
    tt += 0.45 if i not in (30, 52) else 1.0                 # two real pauses (end of sentences) at ~14 s and ~25 s
DUR = 48.0
shots = []
lines = ['The town of Hollow Creek vanished in one night.', 'Nobody knows where the 300 people went.', 'The houses were still warm, the dinners still on the tables.',
         'A secret letter was found in the church.', 'It was a mystery for 80 years.', 'Then a farmer found a strange door.', 'Behind it: a tunnel.',
         'And the people? They were having a party.', 'A ridiculous, silly, crazy party that lasted 80 years.', 'Lumo still does not believe it.', 'Funny world.', 'The end.']
for i, ln in enumerate(lines):
    shots.append({'start': i * 4.0, 'end': (i + 1) * 4.0, 'line': ln, 'note': '', 'n': i + 1, 'move': 'in', 'key': 'shot_%02d' % (i + 1)})
EDL = {'pid': 'E901_Music', 'dur': DUR, 'rev': 3, 'shots': shots, 'cap': {'words': words}, 'voice': {'path': vw, 'gain': 0},
       'music': {'path': '', 'gain': -20, 'duck': True}, 'sfx': [], 'ov': [], 'lumo': {'on': True, 'cues': []}}
SCRIPT = '\n'.join(lines)
CTX = {'pj': {}, 'p': P, 'sid': None, 'res': {'shots': [{'line': ln, 'image_prompt': 'flat 2D cartoon illustration, storybook style'} for ln in lines]},
       'epd': '', 'script': SCRIPT, 'board': [{'line': ln, 'image_prompt': 'flat 2D cartoon'} for ln in lines], 'beats': [], 'fmt': 'short', 'title': 'The town that vanished'}
import cut as CUTm
SAVED = {}


def _save(pid, edl, note=''):
    SAVED['edl'] = CUTm.normalize(json.loads(json.dumps(edl)))
    SAVED['note'] = note
    json.dump(SAVED['edl'], open(os.path.join(P, '08_premiere', 'native', 'cut.json'), 'w'))


CUTf = types.SimpleNamespace(load=lambda pid, seed_if_missing=True: (json.loads(json.dumps(SAVED.get('edl') or EDL)), P), ctx_of=lambda pid: CTX, save=_save,
                             lib_item=lambda i: None)
PJf = types.SimpleNamespace(_load=lambda pid: ({'created': 1}, P), note=lambda *a: None, list_ids=lambda: [])
M.X.update(CUT=CUTf, PJ=PJf, AI=types.SimpleNamespace(has_ai=lambda: False))
mm = M.mood_map(EDL, CTX)
ok(len(mm) == 12 and max(mm[0]['v'], key=mm[0]['v'].get) == 'dark' and max(mm[8]['v'], key=mm[8]['v'].get) == 'funky',
   'mood map: "vanished" = dark, "ridiculous silly crazy party" = funky')
segs = M.segment(mm, DUR, 'short')
ok(1 <= len(segs) <= 3 and all(s['end'] - s['t'] >= 8 for s in segs) and segs[0]['t'] == 0 and segs[-1]['end'] == DUR,
   'Shorts: 1-3 segments, each >= 8 s, covering the whole video (%s)' % [(s['t'], s['end'], s['mood']) for s in segs])
ok(segs[0]['mood'] == 'dark' and segs[-1]['mood'] in ('funky', 'happy', 'bright'), 'story arc: dark mystery -> funny twist')
long_segs = M.segment(mm * 1, DUR, 'long')
ok(len(long_segs) == 1, 'long-form rules: no change inside 48 s (min 40 s per segment)')
pts = M.safe_points(EDL)
ok(any(abs(p - 14.0) < 0.6 for p, w in pts) and max(w for p, w in pts) > 1.0, 'safe points: the sentence pauses are the strongest')
ok(abs(M.snap(13.0, pts, 2.0) - next(p for p, w in sorted(pts, key=lambda x: -x[1]) if abs(p - 13) <= 2)) < 0.01, 'a border moves to the best pause within 2 s')
# used in an earlier video -> avoided
ix = M.load_index()
ix['used'] = [{'pid': 'E800_Old', 'item': T['Night Archive']['id'], 'at': 1}]
M.save_index(ix)
pl = M.plan('E901_Music', use_ai=False)
S_ = [s for s in pl['segs'] if s.get('item')]
ok(len(S_) == len(pl['segs']) >= 2, 'every segment got a track (%s)' % [(s['t'], s['end'], s.get('title'), s['mood']) for s in pl['segs']])
ok(all(s['item'] != T['Night Archive']['id'] for s in S_), 'the track of the last video is not used again (template rule)')
ok(len({s['item'] for s in S_}) == len(S_), 'no track twice in one video')
ok(all(abs(s['t'] - p) < 0.01 for s in S_[1:] for p in [min((p for p, w in pts), key=lambda p: abs(p - s['t']))]), 'segment borders sit on a pause / cut')
ok(S_[0]['entry'] in ('start', 'skip_intro') and S_[0]['a'] == 0 and S_[0]['fi'] == 0, 'first track starts with the video (no fade-in under the hook)')
last = S_[-1]
ok(last['entry'] == 'backtime' and abs(last['src_in'] + (last['end'] - last['t']) - T[last['title']]['a']['dur']) < 0.05, 'last track back-timed: its real ending lands on the video end')
for k in range(1, len(S_)):
    A, B_ = S_[k - 1], S_[k]
    if B_['trans'] == 'crossfade':
        ok(A['b'] > B_['t'] > B_['a'] and abs((A['b'] - A['end']) - B_['fi'] / 2) < 0.01, 'crossfade M%d->M%d overlaps around the border (%.2f s)' % (k, k + 1, B_['fi']))
    else:
        ok(B_['a'] >= A['b'] - 0.01, '%s M%d->M%d: no overlap' % (B_['trans'], k, k + 1))
ok(all(s.get('alts') for s in S_) and all('why_fa' in s and s['bpm'] and s['camelot'] for s in S_), 'each cue: alternatives, why, BPM, Camelot key')
ok(os.path.isfile(os.path.join(P, '09_audio', 'music', 'plan.json')), 'plan saved in 09_audio/music/plan.json')
# transitions: compatible keys -> crossfade, clash + same energy -> dip, clash + big mood change -> hit
fake = [{'t': 0, 'end': 10, 'item': 'a', 'mood': 'dark', 'camelot': '8A', 'bpm': 96, 'src_in': 0, 'entry': 'start', 'artist': 'x'},
        {'t': 10, 'end': 20, 'item': 'b', 'mood': 'dark', 'camelot': '9A', 'bpm': 96, 'src_in': 0, 'entry': 'section', 'artist': 'y'},
        {'t': 20, 'end': 30, 'item': 'c', 'mood': 'dark', 'camelot': '3B', 'bpm': 140, 'src_in': 0, 'entry': 'section', 'artist': 'z'},
        {'t': 30, 'end': 40, 'item': 'd', 'mood': 'funky', 'camelot': '10B', 'bpm': 70, 'src_in': 0, 'entry': 'section', 'artist': 'w'}]
M._transitions(fake, 40, True)
ok([s['trans'] for s in fake] == ['start', 'crossfade', 'dip', 'hit'], 'transition kinds: neighbour key = crossfade, clash = dip, clash + big mood change = hit (%s)' % [s['trans'] for s in fake])
ok(abs(fake[1]['fi'] - 1.25) < 0.01, 'crossfade length = whole beats of the track (2 beats at 96 BPM = 1.25 s)')
ok(fake[2]['a'] == 20.25 and fake[1]['b'] == 20, 'dip: out on the border, a breath, then in')
# chain search prefers neighbours that don't clash
tA = {'id': 'A', 'artist': 'p', 'a': {'camelot': '8A', 'bpm': 96, 'key_conf': 1}}
tB = {'id': 'B', 'artist': 'q', 'a': {'camelot': '9A', 'bpm': 96, 'key_conf': 1}}
tC = {'id': 'C', 'artist': 'r', 'a': {'camelot': '2B', 'bpm': 150, 'key_conf': 1}}
ok(M.trans_cost(tA, tB) < 0.1 < 0.5 < M.trans_cost(tA, tC), 'transition cost: 8A->9A tiny, 8A->2B + 96/150 BPM big')

# ================================================================ 4. outputs
r = M.apply('E901_Music', pl)
e = SAVED['edl']
ok(r['ok'] and len(e['music']['segs']) == len(S_) and e['music']['path'] == S_[0]['path'] and SAVED['note'].startswith('🎵'), 'apply: the segments are on the edit (normalize keeps them)')
ok(all(set(('a', 'b', 'fi', 'fo', 'src_at_a', 'gain')) <= set(s) for s in e['music']['segs']), 'normalized segments keep the play windows')
ok(len([u for u in M.load_index()['used'] if u['pid'] == 'E901_Music']) == len(S_), 'used tracks remembered for the next videos')
ok(M.is_current('E901_Music'), 'station «music» done while the timing is unchanged')
import native as N
N.init(log=lambda *a: None, win=False, cfg=lambda: {}, LIVE=None, CUT=None)
N.X['MUSIC'] = M
M.X['NATIVE'] = N
ed = dict(e, voice={'path': '', 'gain': 0})
work = os.path.join(TMP, 'work'); os.makedirs(work)
try:
    mix, meas = N.audio_mix(ed, work, DUR)
    a = M.decode(mix, 8000)
    seg_db = lambda t0, t1: 20 * np.log10(np.sqrt(np.mean(a[int(t0 * 8000):int(t1 * 8000)] ** 2)) + 1e-9)
    ok(abs(len(a) / 8000.0 - DUR) < 0.1, 'native mix: %.1f s' % (len(a) / 8000.0))
    lv = [seg_db(s['t'] + 2, s['end'] - 2) for s in S_]
    ok(all(-45 < x < -10 for x in lv), 'every music segment is heard at bed level (%s dB)' % [round(x, 1) for x in lv])
    ok(seg_db(DUR - 0.15, DUR) < max(lv) - 6 or last['entry'] == 'backtime', 'music ends with the video (fade / real ending)')
except Exception as ex_:
    ok(False, 'native mix with music segments: %r' % ex_)
e_d = dict(ed, voice={'path': vw, 'gain': 0})
try:
    mix2, _ = N.audio_mix(e_d, work, DUR)
    ok(os.path.isfile(mix2), 'native mix with voice: music ducked under it (sidechain)')
except Exception as ex_:
    ok(False, 'native mix with voice: %r' % ex_)
old = {'music': {'path': S_[0]['path'], 'gain': -20, 'duck': True}, 'dur': 20}
ok(len(M.segs_of(old)) == 1 and M.segs_of(old)[0]['loop'], 'old edits (one bed track) still work as one looping segment')
import adobe as AD
tl = {'fps': 30, 'w': 1080, 'h': 1920, 'dur': DUR, 'voice': vw, 'sfx': [], 'markers': [], 'ae_render': None,
      'shots': [{'start': 0, 'end': DUR, 'path': vw.replace('.wav', '.png'), 'live_clip': ''}], 'music': M.edl_segs_for(P)}
from PIL import Image
Image.new('RGB', (1080, 1920)).save(tl['shots'][0]['path'])
xml = AD.pr_xml(tl, 'test')
ok(xml.count('<clipitem id="music-') == len(S_) and xml.count('<track>') >= 4, 'Premiere XML: one clip per music segment on A3/A4')
ok(xml.count('🎵 M') == len(S_) and 'from ' in xml, 'Premiere markers: "🎵 M1 0:00 → 0:14" + title, mood, transition, entry point')
ok('<keyframe><when>' in xml.split('music-0')[1][:4000], 'level keyframes = the fades')
import xml.etree.ElementTree as ET
try:
    ET.fromstring(xml.split('\n', 2)[2])
    ok(True, 'the XML parses')
except ET.ParseError as ex_:
    ok(False, 'XML parse: %s' % ex_)
seg_ls = M.edl_segs_for(P)
ok(seg_ls and seg_ls[0]['path'] == S_[0]['path'], 'adobe.timeline reads the music of the native edit')
txt = open(os.path.join(P, '10_export', 'E901_music.txt'), encoding='utf-8').read()
ok('Music cue sheet' in txt and all(s['title'] in txt for s in S_) and '→' in txt, 'cue sheet: every track with from/to times')
proofs = os.listdir(os.path.join(P, '10_export', 'music_proof'))
ok(len([f for f in proofs if f.endswith('.json')]) == len(S_), 'licence proof: one record per track (%s)' % proofs)
pr = json.load(open(os.path.join(P, '10_export', 'music_proof', [f for f in proofs if f.endswith('.json')][0]), encoding='utf-8'))
ok(pr['source'] == 'YouTube Studio Audio Library' and pr['sha1'] and pr['used_in'] == 'E901_Music', 'proof record: source, file hash, video, times')
cc = [{'item': T['Last Light']['id']}, {'item': T['Cold Signal']['id']}]
ct = M.credits_text(cc)
ok('Creative Commons Attribution 4.0' in ct and 'edited for length' in ct and 'Cold Signal' not in ct, 'credits: the full CC text + "edited for length"; Audio Library licence tracks need none')
ok('Cold Signal' in M.credits_text(cc, all_tracks=True), 'optional: credit every track')
alt = S_[0]['alts'][0]['item']
rr = M.replace('E901_Music', 0, alt)
ok(rr['ok'] and rr['plan']['segs'][0]['item'] == alt and rr['plan']['segs'][0]['lock'], 'replace: another track in M1 (locked, transitions recomputed)')
pl2 = M.plan('E901_Music', use_ai=False)
ok(pl2['segs'][0]['item'] == alt, 'a locked track stays in the next suggestion')
ok(M._tc(75.25) == '1:15.2', 'time format m:ss.s')

# ================================================================ 5. robot (no browser)
row = {'cells': ['Twin Lynches', 'Cinematic', 'Dark', 'Density & Time', '3:12', 'YouTube Audio Library License', 'Download'], 'cc': False, 'i': 0}
pr_ = MB.parse_row(row)
ok(pr_['title'] == 'Twin Lynches' and pr_['artist'] == 'Density & Time' and pr_['genre'] == 'cinematic' and pr_['moods'] == ['dark'] and pr_['dur'] == 192 and pr_['license'] == 'yal',
   'Studio row -> title, artist, genre, mood, duration, licence (%s)' % pr_)
pr2 = MB.parse_row({'cells': ['Day of Chaos', 'Cinematic', 'Dramatic', 'Kevin MacLeod', '2:45', 'Creative Commons Attribution 4.0'], 'cc': True, 'i': 1})
ok(pr2['license'] == 'cc-by' and pr2['artist'] == 'Kevin MacLeod', 'Creative Commons row recognised')
cat = {'tracks': [{'title': 'Twin Lynches', 'artist': 'Density & Time', 'genre': 'cinematic', 'moods': ['dark'], 'dur': 192, 'license': 'yal'},
                  {'title': 'Foggy', 'artist': 'Nobody', 'genre': 'cinematic', 'moods': ['dark'], 'dur': 190, 'license': 'yal'},
                  {'title': 'Cold Signal', 'artist': 'The Grey Room', 'genre': 'cinematic', 'moods': ['dark'], 'dur': 200, 'license': 'yal'},
                  {'title': 'Banana Walk', 'artist': 'Bad Snacks', 'genre': 'jazz & blues', 'moods': ['funky'], 'dur': 120, 'license': 'yal'},
                  {'title': 'Short One', 'artist': 'Density & Time', 'genre': 'cinematic', 'moods': ['dark'], 'dur': 20, 'license': 'cc-by'}]}
picks = MB.pick_from_catalog(cat, [{'mood': 'dark', 'genre': 'cinematic', 'min_dur': 60, 'n': 1}, {'mood': 'funky', 'genre': 'jazz & blues', 'min_dur': 30, 'n': 1}],
                             {('cold signal', 'the grey room')}, M.benchmark()['artists'], 5)
ok([p['title'] for p in picks] == ['Twin Lynches', 'Banana Walk'], 'robot picks: benchmark artist first, never one you have, mood + genre + length (%s)' % [p['title'] for p in picks])
bsrc = open(os.path.join(HERE, 'musicbot.py'), encoding='utf-8').read()
ok('expect_download' in bsrc and "Download" in bsrc and 'user-data-dir' in bsrc and '_debug' in bsrc, 'robot uses Studio\'s own Download button, its own Chrome profile, a debug snapshot on page changes')

# ================================================================ 6. policy
PO.init(log=lambda *a: None, PJ=PJf, CUT=CUTf, AI=types.SimpleNamespace(has_ai=lambda: False), MUSIC=M)
q = PO.run('E901_Music')
K = {i['k']: i for i in q['items']}
ok(q['ok'] and K['music_src']['s'] == 'ok' and K['persona']['s'] == 'ok', 'clean story: no red, music all from the Audio Library')
ok(q['disclosure'] == 'no' and K['disclosure']['s'] == 'ok', 'cartoon prompts -> AI label not needed')
CTX['res']['shots'][0]['image_prompt'] = 'photorealistic 35mm photo of the real town in 1944, documentary photo'
ok(PO.disclosure(CTX)[0] == 'yes', 'realistic prompts -> «Altered or synthetic content = Yes»')
CTX['res']['shots'][0]['image_prompt'] = 'flat 2D cartoon'
old_script = CTX['script']
CTX['script'] = old_script + '\nLUMO: you should buy bitcoin now, invest everything in crypto stock!\nThe crypto market and bitcoin investing.'
q2 = PO.run('E901_Music')
K2 = {i['k']: i for i in q2['items']}
ok(K2['persona']['s'] == 'bad' and not q2['ok'], 'Lumo giving money advice = AI persona on a sensitive topic (red)')
CTX['script'] = old_script + '\nBlood, gore, a corpse, torture, blood everywhere.'
ok({i['k']: i for i in PO.run('E901_Music')['items']}['shock']['s'] == 'warn', 'shock / disgust words -> warning')
CTX['script'] = old_script + '\nI found this story on Reddit, r/nosleep.'
ok({i['k']: i for i in PO.run('E901_Music')['items']}['reused']['s'] == 'warn', 'Reddit story -> reused-content warning (add your commentary)')
CTX['script'] = old_script
olds = {'E800_Old': {'title': 'The village that vanished', 'script': SCRIPT}}
PJf.list_ids = lambda: ['E901_Music', 'E800_Old']
_ctx0 = CUTf.ctx_of
CUTf.ctx_of = lambda pid: CTX if pid == 'E901_Music' else dict(CTX, title=olds[pid]['title'], script=olds[pid]['script'])
q3 = PO.run('E901_Music')
K3 = {i['k']: i for i in q3['items']}
ok(K3['hook_rep']['s'] == 'bad', 'same hook as an earlier video -> red (template content)')
CUTf.ctx_of = _ctx0
PJf.list_ids = lambda: []
bad_edl = json.loads(json.dumps(SAVED['edl']))
bad_edl['music']['segs'][0]['item'] = 'not-in-library'
SAVED['edl'] = bad_edl
ok({i['k']: i for i in PO.run('E901_Music')['items']}['music_src']['s'] == 'bad', 'music outside the Audio Library library -> red')
ok(any(i['k'] == 'ypp' and '8000' in i['v'].replace('۸۰۰۰', '8000') or '۸۰۰۰' in i['v'] for i in q['items']), 'YPP rule shown (8,000 hours / 20M Shorts views from 1 Feb 2027)')
ok(PO.last('E901_Music') and os.path.isfile(os.path.join(P, '10_export', 'E901_policy.json')), 'report saved in 10_export')
asrc = open(os.path.join(HERE, 'auto.py'), encoding='utf-8').read()
ok("('music', 'موسیقی زمینه (Audio Library)', '')" in asrc and "('policy', 'بررسی سیاست یوتیوب', '')" in asrc and 'def do_music' in asrc, 'autopilot: stations «music» after directing and «policy» before the pack')
ok(asrc.index("('music'") < asrc.index("('lumo'") and asrc.index("('policy'") < asrc.index("('pack'"), 'station order right')
qsrc = open(os.path.join(HERE, 'qc.py'), encoding='utf-8').read()
ok("MU.credits_text" in qsrc and "PO.disclosure(c)" in qsrc and "'music_lic'" in qsrc, 'QC + pack: music licence item, CC credits in the description, AI label from the picture style')
w = open(os.path.join(HERE, 'web', 'app.js'), encoding='utf-8').read()
ok("page: 'music'" in w and "page: 'policy'" in w and os.path.isfile(os.path.join(HERE, 'web', 'music.js')), 'UI: «موسیقی زمینه» (edit stage + tools) and «سیاست یوتیوب» (QC stage)')
psrc = open(os.path.join(HERE, 'phase6.py'), encoding='utf-8').read()
ok("'/api/music/do'" in psrc and "'/api/policy'" in psrc and 'def music_do' in psrc, 'routes /api/music, /api/music/do, /api/policy')

shutil.rmtree(TMP, ignore_errors=True)
print('%d/%d passed' % (n[0] - len(fails), n[0]))
sys.exit(1 if fails else 0)
