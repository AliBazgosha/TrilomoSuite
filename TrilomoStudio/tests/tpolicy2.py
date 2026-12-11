"""1.3.0: swap test (policy.py, inauthentic-content "template" check), loop + first-frame checks (qc.py),
the disclosure wording, and the improve_run / _annotate guard (core/engine.py) when evidence hints are off."""
import os, sys, tempfile
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)
import policy as PO
import qc as QC
n = bad = 0


def ok(c, m):
    global n, bad
    n += 1
    if not c:
        bad += 1
    print(('PASS ' if c else 'FAIL ') + m)


A = """Did you know ants have police? In some colonies, worker ants that try to lay their own eggs get caught by other workers. The guards bite them and destroy the eggs. But here's the crazy part: scientists found the guards can smell the illegal eggs. And that's why the colony stays loyal to one queen. Nature has rules, and breaking them costs everything."""
B = A.replace('ants', 'wasps').replace('colonies', 'nests').replace('colony', 'nest').replace('bite', 'sting').replace('destroy', 'eat').replace('smell', 'taste')
C = """This tiny fish cleans the mouths of sharks for a living. Every morning, groupers and eels line up at its reef station like customers at a barber shop. The cleaner wrasse nibbles dead skin and parasites while the predator holds perfectly still. Cheaters exist too: some fish bite healthy tissue instead, and the clients remember who did it."""
D = """A parasite can turn a cricket into a diving board. The hairworm grows inside the insect until it fills almost the whole body. Then it releases chemicals that make the cricket crave water. The cricket jumps into a pond and drowns, and the worm swims out to find a mate."""
E = """Did you know crows hold funerals? When one crow dies, dozens gather around the body and scream. They are not grieving in the human way. But here's the crazy part: they are studying what killed it. And that's why crows avoid places where a friend died for years. Nature remembers danger, and forgetting it costs everything."""
F = """چرا مورچه‌ها پلیس دارند؟ در بعضی کلونی‌ها کارگرهایی که خودشان تخم بگذارند گیر می‌افتند. نگهبان‌ها تخم‌ها را از بین می‌برند. و برای همین کلونی به یک ملکه وفادار می‌ماند."""
G = F.replace('مورچه‌ها', 'زنبورها').replace('کلونی', 'لانه')

t = PO.swap_test(A, [{'script': B, 'title': 'Wasps'}])
ok(t and t['score'] >= 0.9 and PO.swap_verdict(t) == 'bad', 'nouns swapped only = template (%.2f)' % t['score'])
for nm, x in (('C', C), ('D', D)):
    t = PO.swap_test(A, [{'script': x, 'title': nm}])
    ok(t['score'] < 0.3 and PO.swap_verdict(t) == 'ok', 'a different story is not a template (%s %.2f)' % (nm, t['score']))
t = PO.swap_test(A, [{'script': E, 'title': 'Crows'}])
ok(0.3 <= t['score'] < 0.9 and PO.swap_verdict(t) in ('warn', 'bad'), 'same frame, other story = warning (%.2f)' % t['score'])
t = PO.swap_test(A, [{'script': C, 'title': 'C'}, {'script': B, 'title': 'Wasps'}, {'script': D, 'title': 'D'}])
ok(t['title'] == 'Wasps', 'the closest earlier script is reported')
t = PO.swap_test(F, [{'script': G, 'title': 'fa'}])
ok(t and t['score'] >= 0.6, 'Persian template is caught too (%.2f)' % t['score'])
ok(PO.swap_test('', [{'script': A}]) is None and PO.swap_test(A, []) is None and PO.swap_verdict(None) == 'ok', 'empty input: no crash, no warning')
ok(PO.frame_score('a b', 'a b') == 0.0, 'too short texts are not compared')
src = open(os.path.join(R, 'policy.py'), encoding='utf-8').read()
ok("add('swap'" in src and 'قالبی/تکراری' in src, 'swap check is part of the policy run')
ok('کلون صدای خودت' in src and 'موسیقی را با AI' in src, 'disclosure text: own voice clone no label, AI music needs it')

# ---------------- qc: loop + first frame
from PIL import Image, ImageDraw
d = tempfile.mkdtemp()


def img(name, col, mark=None):
    im = Image.new('RGB', (180, 320), col)
    if mark:
        ImageDraw.Draw(im).ellipse(mark, fill=(250, 240, 60))
    p = os.path.join(d, name)
    im.save(p)
    return p


p1 = img('a.png', (40, 120, 200), (40, 80, 140, 180))
p2 = img('b.png', (40, 122, 198), (42, 82, 142, 182))
p3 = img('c.png', (200, 40, 40), (10, 10, 60, 60))
dark = img('d.png', (5, 6, 5))
ok(QC.img_similarity(p1, p2) > 0.95 and QC.img_similarity(p1, p3) < 0.8, 'image similarity')
ok(QC.img_similarity(p1, '/nope.png') is None, 'unreadable image -> None')
lp = QC.loop_check({'shots': [{'src': p1}, {'src': p3}, {'src': p2}]}, 'Ants have police. They bite. Nobody escapes.')
ok(lp[0] is True and lp[2]['img'] > 0.95, 'last frame like the first = loop')
lp = QC.loop_check({'shots': [{'src': p1}, {'src': p3}]}, 'Ants have police. They bite. Nobody escapes.')
ok(lp[0] is False, 'different ends, closed sentence = no loop')
lp = QC.loop_check({'shots': [{'src': p1}, {'src': p3}]}, 'Ants have police. They bite. And that is why ants...')
ok(lp[0] is True and lp[2]['text'], 'an open last line hands back to the start = loop')
ok(QC.loop_check({}, '')[0] is False, 'empty edit: no crash')
cap = {'mode': 'word', 'words': [{'t': 0.1, 'e': 0.4}]}
ok(QC.first_frame({'shots': [{'src': p1}], 'cap': cap})[0] is True, 'bright first frame + caption at 0.1 s = ok')
ok(QC.first_frame({'shots': [{'src': dark}], 'cap': cap})[0] is False, 'dark first frame = warn')
ok(QC.first_frame({'shots': [{'src': p1}], 'cap': {'mode': 'word', 'words': [{'t': 0.9, 'e': 1.2}]}})[0] is False, 'first word at 0.9 s = warn')
ok(QC.first_frame({'shots': [{'src': p1}], 'cap': {'mode': 'off', 'words': []}, 'ov': [{'kind': 'text', 't': 0}]})[0] is True, 'a text overlay at 0 counts')
ok(QC.first_frame({'shots': []})[0] is False and QC.first_frame({})[0] is False, 'no shot: warn, no crash')
qs = open(os.path.join(R, 'qc.py'), encoding='utf-8').read()
ok("add('first_frame'" in qs and "add('loop'" in qs, 'both checks are part of the QC run')

# ---------------- engine guard (source level: the engine needs the full core to import)
es = open(os.path.join(R, 'core', 'engine.py'), encoding='utf-8').read()
ok("cur['title_scores'] = tmp.get('title_scores') or []" in es, 'improve_run never KeyErrors when evidence hints are off')
ok("res['title_scores'] = res.get('title_scores') if isinstance(res.get('title_scores'), list) else []" in es, '_annotate keeps a list on advisor errors')
print('\n%d checks, %d failed' % (n, bad))
sys.exit(1 if bad else 0)
