"""Skill builder: one source of truth (skill/*.md) used by the app's writer AND exported for any other AI.
STATE.md is generated from the app's episode log + Lumo canon + story phase."""
import os, re, io, json, time, zipfile
import channel as CH

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.join(HERE, 'skill')
REFS = ['01_channel.md', '02_characters.md', '03_formats.md', '04_humor.md', '05_facts.md', '06_voxcpm2.md', '07_output.md', '08_evidence.md']

FORMATS = {
    'F1': {'fa': '🪜 نردبان — «چقدر دوام می‌آوردی در هر …؟»', 'en': 'THE LADDER: How long would you last in every ___?'},
    'F2': {'fa': '⏳ سقوط در زمان — «اگر تو … در [دوره]»', 'en': 'THE TIME DROP: What if you [had X / did Y] in [era]? (day ladder)'},
    'F3': {'fa': '🔧 زنجیره‌ی درست‌کردن — «اگر [موجود] را بگذاری در …» / «X چطور Y می‌شود»', 'en': 'THE FIX-IT CHAIN: What happens if you put [creature] in [modern place]? / How X becomes Y'},
    'F4': {'fa': '📋 فهرست ۳تایی — «سه حیوان که …» (فرمول اصلی سبک Pinicore · v7)', 'en': 'THE LIST: Three [animals] that ___ (core formula of our visual style)'},
}
AUTO = ['F1', 'F2', 'F3']  # default rotation unchanged since v6; F4 only via 'auto4' or manual pick
# 1.5.11: Lumo's situational beat types (02_characters.md §Cameo rules 4). About one-third are wordless.
BEATS = ['look_cam', 'failed_plan', 'wrong_place', 'sign', 'was_there', 'backwards_fix', 'documented',
         'play_snap', 'status_reverse', 'remember_me', 'running_gag', 'archive', 'was_right', 'sigh',
         'repeat_word', 'edit_cruelty']

ARC = [
    {'id': 'P0', 'name': 'Pilot', 'fa': 'آغاز', 'subs': 0, 'min_ep': 0,
     'do': 'Establish Lumo\'s want: 2 cameos per Short, Narrator mostly cold, Lumo waves on exit. No lore events.'},
    {'id': 'P1', 'name': 'Running gag', 'fa': 'شوخی تکراری', 'subs': 1000, 'min_ep': 10,
     'do': 'Excuses escalate in creativity; allow the first soft slip (denied instantly); Lumo\'s first sign gag.'},
    {'id': 'P2', 'name': 'The Walkout', 'fa': 'قهر', 'subs': 10000, 'min_ep': 35,
     'do': 'ONE episode: the Narrator goes one step too far (a cut gag, not a shouted insult). Lumo is hurt but composed: he straightens up, gives a flat "Okay. I\'ll give you space.", and exits with his signature wave. Not sad, not broken.'},
    {'id': 'P2b', 'name': 'Empty frame', 'fa': 'قاب خالی', 'after': 'P2', 'eps_after': 1,
     'do': 'Lumo is GONE (4-6 Shorts). No other character replaces him. The Narrator is alone and pretends to enjoy it; one line per Short may hint he misses Lumo ("...it is quiet. Good. Very good."), or the camera lingers on the spot where Lumo used to appear.'},
    {'id': 'P3', 'name': 'The Return', 'fa': 'برگشت', 'after': 'P2b', 'eps_after': 4,
     'do': 'Lumo returns as if nothing happened, composed and dry. Narrator\'s tiny tell: "...welcome ba— get out of the frame." Then back to normal cameos.'},
    {'id': 'P4', 'name': "Lumo's line", 'fa': 'یک جمله برای لومو', 'subs': 25000, 'min_ep': 80,
     'do': 'Once a month the Narrator lets Lumo say one fact. It is wrong; Narrator corrects it on screen.'},
    {'id': 'P5', 'name': 'After Hours', 'fa': 'بعد از کار', 'subs': 100000, 'or_ep': 200,
     'do': 'Every 20th episode is a 30-45 s "After Hours" special: Lumo off-camera as a tired middle-aged man in the costume (sigh, microwave dinner, couch, TV). No narrator, almost no words, no smoking/alcohol.'},
]
ARC_BY = {a['id']: a for a in ARC}

BANNED = [r'imagine', r'picture this', r'spoiler alert', r'plot twist', r'buckle up', r'let that sink in', r'fun fact', r"here'?s the kicker",
          r"but wait,? there'?s more", r'it gets worse', r'it gets more \w+', r'think again', r'little did (?:they|he|she|you|we) know', r'talk about',
          r'not ideal', r'yikes', r'oops', r'game[- ]?changer', r'mind[- ]?blowing', r'jaw[- ]?dropping', r'absolutely', r'incredible', r'literally',
          r'the real mvp', r'a whole vibe', r'who knew', r'one word:', r"let'?s dive in", r'in a nutshell', r'welcome to', r'ever wondered',
          r'did you know', r"you won'?t believe", r'trust me', r'fast forward', r'enter:', r'a testament to', r'delve', r'tapestry', r'whopping',
          r'a far cry', r'needless to say', r'at the end of the day', r'that escalated quickly', r"that'?s the tea", r'bro', r'hilarious', r'terrifying, right']
_BAN_RE = [(b, re.compile(r'(?<![\w])' + b + r'(?![\w])', re.I)) for b in BANNED]
# 1.5.11: Lumo's childish vocabulary is banned (04_humor.md section 4)
LUMO_BANNED = [r'yay', r'hi mom', r'best friend', r'nickname', r'hehe', r'wow', r'baby talk']
_LUMO_RE = [(b, re.compile(r'(?<![\w])' + b + r'(?![\w])', re.I)) for b in LUMO_BANNED]
# 1.5.11: a lone two-word dismissal as the Narrator's whole reply is the weak, childish line we replaced
_LONE_DISMISS = re.compile(r'^(?:NARRATOR|NARR)\s*:\s*(?:no|leave|get out|not now|go away)\s*[.!]?\s*$', re.I)


def lint(script):
    """AI-tell detector on narration. 1.5.11: also bans Lumo's childish words, '!' in Lumo's
    lines, and a lone two-word Narrator dismissal (replaced by a precise cut or a real line)."""
    hits = []
    for ln in (script or '').splitlines():
        s = ln.strip()
        if not s:
            continue
        who = 'lumo' if re.match(r'^LUMO\s*:', s, re.I) else 'narrator'
        for b, rx in _BAN_RE:
            m = rx.search(s)
            if m:
                hits.append({'phrase': m.group(0), 'line': s[:160]})
        if who == 'lumo':
            for b, rx in _LUMO_RE:
                m = rx.search(s)
                if m:
                    hits.append({'phrase': b, 'line': s[:160]})
            if '!' in s:
                hits.append({'phrase': '! (Lumo is low-energy)', 'line': s[:160]})
        if who == 'narrator' and '!' in s:
            hits.append({'phrase': '!', 'line': s[:160]})
        if _LONE_DISMISS.match(s):
            hits.append({'phrase': 'lone two-word dismissal (use a precise cut or a real line)', 'line': s[:160]})
        if re.search(r'[\U0001F300-\U0001FAFF]', s):
            hits.append({'phrase': 'emoji', 'line': s[:160]})
    if len(re.findall(r"\bit'?s not [^.]{1,40}, it'?s\b", script or '', re.I)) > 1:
        hits.append({'phrase': "it's not X, it's Y (x2+)", 'line': ''})
    return hits


def _read(name):
    return open(os.path.join(SK, name), encoding='utf-8').read()


def cats_md():
    rows = ['| # | id | Category | Scope (what fits) | Best format | Small winners | RPM |', '|---|---|---|---|---|---|---|']
    for i, c in enumerate(CH.CATS, 1):
        rows.append(f"| {i} | `{c['id']}` | {c['emoji']} {c['fa']} | {c['scope']} | {c['best']} | {c['small_channels']} | {c['rpm']} |")
    rows.append('\nReal winning titles on small channels this year (angles only, never copy):')
    for c in CH.CATS:
        rows.append(f"- **{c['id']}**: " + ' · '.join(c['examples'][:5]))
    return '\n'.join(rows)


def ref(name):
    t = _read('references/' + name)
    if '{{EVIDENCE}}' in t:
        import improve
        t = t.replace('{{EVIDENCE}}', improve.evidence_md())
    return t.replace('{{CATEGORIES}}', cats_md()) if '{{CATEGORIES}}' in t else t


# ------------------------------------------------------------------ story state
def phase_status(st):
    """current phase + next milestone + whether it's due"""
    cur = st.get('phase') or 'P0'; n = st.get('made_n', 0); subs = st.get('subs', 0)
    ids = [a['id'] for a in ARC]; i = ids.index(cur) if cur in ids else 0
    nxt = ARC[i + 1] if i + 1 < len(ARC) else None; due = False; why = ''
    if nxt:
        if 'after' in nxt:
            since = n - (st.get('phase_since') or n)
            due = since >= nxt['eps_after']; why = f"{since}/{nxt['eps_after']} episodes since {cur} started"
        else:
            ok_subs = subs >= nxt.get('subs', 0); ok_ep = n >= nxt.get('min_ep', 0)
            due = (ok_subs and ok_ep) or (bool(nxt.get('or_ep')) and n >= nxt['or_ep'])
            why = f"subs {subs:,}/{nxt.get('subs', 0):,} · episodes {n}/{nxt.get('min_ep', nxt.get('or_ep', 0))}"
    return ARC_BY.get(cur, ARC[0]), nxt, due, why


def next_format(st, with_f4=False):
    pool = AUTO + (['F4'] if with_f4 else [])
    last = [e['format'] for e in st.get('episodes', []) if e.get('made') and e.get('format') in FORMATS][-6:]
    if not last:
        last = [e['format'] for e in st.get('episodes', []) if e.get('format') in FORMATS][-6:]
    return min(pool, key=lambda f: (last.count(f), -max([i for i, x in enumerate(last) if x == f], default=-99)))


def recent_beats(st, k=3):
    ex = []
    for e in [e for e in st.get('episodes', []) if e.get('made')]:
        ex += e.get('excuses') or e.get('beats') or []
    return ex[-k:]


def render_state(st):
    cur, nxt, due, why = phase_status(st)
    made = [e for e in st.get('episodes', []) if e.get('made')]
    n_next = st.get('made_n', 0) + 1
    L = [f"# STATE — auto-generated {time.strftime('%Y-%m-%d %H:%M')}", '',
         '> Living file. Overrides defaults in references/. Regenerate from the app (📖 tab) after each episode, or apply STATE UPDATE blocks by hand.', '',
         '## Snapshot',
         f"- Subscribers: **{st.get('subs', 0):,}**",
         f"- Episodes made: **{len(made)}** (Shorts {sum(1 for e in made if e.get('fmt') != 'long')}, long-form {sum(1 for e in made if e.get('fmt') == 'long')}) · next episode number: **{n_next}**",
         f"- Written but not made yet: {sum(1 for e in st.get('episodes', []) if not e.get('made'))}",
         f"- **Current story phase: {cur['id']} · {cur['name']}** — {cur['do']}",
         (f"- Next milestone: {nxt['id']} · {nxt['name']} — {'**DUE NOW** (needs creator approval in the app)' if due else 'not yet'} ({why})" if nxt else '- Next milestone: none (arc complete — creator defines new phases)'), '',
         '## Do next']
    nf = next_format(st)
    L.append(f"- Recommended Shorts format for episode {n_next}: **{nf} · {FORMATS[nf]['en']}** (least used in the last 6).")
    if not any(e.get('format') == 'F4' for e in made[-6:]):
        L.append("- Data suggestion (optional): for an animal/ocean/dinosaur topic, try **F4 · THE LIST**. It is the strongest pattern in our visual style (see references/08_evidence.md).")
    rx = recent_beats(st)
    L.append(f"- Lumo beats used most recently (do NOT reuse): {', '.join(rx) if rx else 'none yet'}. Available: {', '.join(e for e in BEATS if e not in rx)}.")
    tones = []
    for e in made[-6:]:
        tones += e.get('tones') or []
    L.append(f"- Narrator soft slip: {'**due** (none in the last 6 episodes)' if 'soft' not in tones and len(made) >= 5 and cur['id'] != 'P0' else 'not needed now'}.")
    if cur['id'] == 'P5' and n_next % 20 == 0:
        L.append(f"- Episode {n_next} is an **After Hours special** (every 20th episode).")
    if cur['id'] in ('P2b',):
        L.append('- Lumo does NOT appear (Empty frame phase). No replacement character; Narrator alone, at most one line hinting he misses Lumo.')
    plan = [x for x in st.get('lore', []) if x['kind'] == 'planned']
    L += ['', '## Planned story events (approved by the creator, not yet delivered)']
    L += [f"- [id {x['id']}] {x['text']}" + (f" (phase {x['phase']})" if x.get('phase') else '') for x in plan] or ['- none']
    canon = [x for x in st.get('lore', []) if x['kind'] in ('canon', 'event')]
    L += ['', '## Lumo canon (what has happened / been established — stay consistent)']
    L += [f"- {('ep ' + str(x['ep_from']) + ('–' + str(x['ep_to']) if x.get('ep_to') and x['ep_to'] != x['ep_from'] else '')) if x.get('ep_from') else 'general'}: {x['text']}" for x in canon] or ['- nothing yet (pilot)']
    les = [x for x in st.get('lore', []) if x['kind'] == 'lesson']
    L += ['', '## Lessons learned (from the creator — follow them)']
    L += [f"- {x['text']}" for x in les] or ['- none yet']
    L += ['', '## Episode log (made)', '| ep | format | category | title | Lumo beats | narrator tones |', '|---|---|---|---|---|---|']
    L += [f"| {e['n']} | {e.get('format') or e.get('fmt')} | {e.get('cat') or '-'} | {e['title']} | {', '.join(e.get('excuses') or e.get('beats') or [])} | {', '.join(e.get('tones') or [])} |" for e in made] or ['| – | – | – | none yet | – | – |']
    topics = [e['title'] for e in st.get('episodes', [])]
    L += ['', '## Topics already used or written (never repeat)', ', '.join(topics[-80:]) or 'none']
    return '\n'.join(L) + '\n'


APP_NOTE = ('IN THIS APP: answer in the JSON the task asks for (not the 07_output.md layout). VoxCPM2 chunks (06) and the STATE UPDATE '
            'are separate steps of the app, so skip workflow steps 7-8. Everything else in this skill applies in full.')


def skill_core():
    """SKILL.md without its front matter: reading order, the 8-step workflow, the self-check and the non-negotiables"""
    t = _read('SKILL.md')
    if t.startswith('---'):
        e = t.find('\n---', 3)
        if e > 0:
            t = t[e + 4:]
    return t.strip()


def prompt_pack(st, long=False):
    """1.3.12: what the in-app writer / reviewer reads = the WHOLE skill: SKILL.md (workflow, self-check, non-negotiables),
    references 01-05 and 08 (the data behind the rules), and STATE. Only 06 (VoxCPM2) and 07 (output layout) are left out:
    the app does those as their own steps. Every file keeps its name so cross-references ("04_humor section 4") resolve."""
    parts = ['<!-- FILE: SKILL.md -->\n' + skill_core() + '\n\n' + APP_NOTE]
    for r in ('01_channel.md', '02_characters.md', '03_formats.md', '04_humor.md', '05_facts.md', '08_evidence.md'):
        parts.append('<!-- FILE: references/%s -->\n%s' % (r, ref(r)))
    parts.append('<!-- FILE: STATE.md -->\n' + render_state(st))
    return '\n\n---\n'.join(parts)


GAP_BRIEF = """Pinicore channel brief: English history and nature scripts for US/UK/CA/AU. Use second person, dry understated narration and specific details; Persian only for creator notes. Return the requested JSON. The app handles voice chunks and state updates separately.
Shorts, in order: (1) impossible "you" hook under 2 seconds that states the title's promise; (2) contrast two worlds; (3) escalate a ladder of real numbers; (4) situation, worse consequence, short deadpan verdict; (5) raise stakes every 5–8 seconds; (6) one sourced fact per rung; (7) last line loops into first. Each Short stands alone. Use the length required by the task, short sentences and one bold one-word caption per beat. Titles ideally 30–45 chars, under 50, no hashtags or misleading duplicates.
Formats: F1 severity ladder from easy to extreme, time/tier verdict on every rung; F2 day/time ladder of real period details, consequences and a factual twist; F3 problem → fix → worse problem, 5–7 linked steps based on real physics/biology; F4 three escalating items, title as opening spoken line, reveal the strongest last. Auto-rotate F1–F3, with F4 only when chosen or enabled. Long: 8–12 min, 1300–1900 words, cold open, 5–8 chapters, 6–10 rungs, re-hooks every 60–90 s, Lumo B-story and callback ending.
Characters: Narrator is grumpy, never hateful; mocks Lumo's effort, never his worth. At most one harsh moment; cut insults before the bad word. No profanity, slurs, smoking, drugs or gore. Lumo is a proud, dry, washed-up last trilobite; composed and sincere, never sad, childish, smug or mean. Use 2–3 topic-specific cameos after the hook, ≤3 seconds and ≤12 spoken words each, fewer if they do not fit. About one third are silent; rotate beats and avoid the last three from STATE. Tag narrator tone harsh/cold/ignore/soft. At most one silent HAND: pose - action in a Lumo cameo, never violence; cover cuts voice and the cut gag is rare (at most every 4–5 videos). Lumo is an edit overlay, not drawn in scenes. Keep the realistic head and plain face; cartoon eyes, brows and mouth are animated separately.
Humor: specific absurd consequences, flat verdicts, literal logic, precise contradictions, edit cuts and callbacks. Never explain a joke or sacrifice a fact; no exclamation marks, emojis, puns, motivational endings, repeated rhetorical answers or generic dismissals. Extra jokes only on request.
Evidence: verify before writing; use exact supporting quotes with source IDs (≤35 words) and do not invent source text or numbers. Hypothetical framing is allowed; myths are not. Flag, hedge or remove unsupported claims. Draft, check every task requirement and revise before returning JSON. STATE overrides default cameo, phase and lore rules."""


def compact_gap_skill(pack):
    if not pack.startswith('<!-- FILE: SKILL.md -->\n# Pinicore-style channel: script writer skill'):
        return pack
    _, marker, state = pack.partition('<!-- FILE: STATE.md -->\n')
    if marker:
        state = re.sub(r'(?ms)^## Episode log \(made\)\n.*?(?=^## Topics already used|\Z)', '', state)
        state = re.sub(r'(?m)^> Living file\..*\n', '', state).strip()
    categories = ', '.join(category['id'] for category in CH.CATS)
    return '\n'.join((GAP_BRIEF, 'Category IDs: ' + categories + '.',
                      'Banned phrase patterns: ' + ' · '.join(BANNED + [r'meet [Name]']) + '.',
                      'Lumo vocabulary bans: ' + ', '.join(LUMO_BANNED) + '.',
                      'Cameo beat IDs: ' + ', '.join(BEATS) + '.', state)).strip()


def single_file(st):
    out = [_read('SKILL.md'), '\n---\n# CONTENTS\n' + '\n'.join(f'- references/{r}' for r in REFS) + '\n- STATE.md\n']
    for r in REFS:
        out.append(f'\n\n---\n<!-- FILE: references/{r} -->\n' + ref(r))
    out.append('\n\n---\n<!-- FILE: STATE.md -->\n' + render_state(st))
    return ''.join(out)


HOW_FA = """# راهنمای استفاده از اسکیل (فارسی)

این اسکیل همه‌چیز کانال را به هر هوش مصنوعی دیگری یاد می‌دهد: کانال، سبک، شخصیت‌ها، قالب‌ها، شوخی‌ها، فکت‌چک، چانک‌های VoxCPM2 و وضعیت فعلی داستان.

- **Claude / هوش‌هایی که Skill می‌فهمند:** پوشه‌ی `pinicore-shorts-skill` را به‌عنوان Skill اضافه کن.
- **ChatGPT / Gemini / بقیه:** فایل تک‌فایلی `PINICORE_SKILL_full.md` را آپلود کن و بنویس: «این اسکیل را بخوان و طبق آن یک شورت درباره‌ی … بنویس.»
- **بعد از هر قسمت:** بلوک STATE UPDATE آخر جواب را در Trilomo، بخش داستان و اسکیل، در کادر «بگو چه اتفاقی افتاد» بچسبان. یا STATE.md را دستی به‌روز کن.
- **دانلود دوباره:** هر وقت قسمت جدیدی ساختی، از تب 📖 دوباره دانلود کن تا STATE.md تازه شود. بقیه‌ی فایل‌ها پایه‌اند و عوض نمی‌شوند.
"""


def _models():
    import improve
    return improve.MODELS


def zip_bytes(st):
    b = io.BytesIO(); root = 'pinicore-shorts-skill/'
    with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(root + 'SKILL.md', _read('SKILL.md'))
        for r in REFS:
            z.writestr(root + 'references/' + r, ref(r))
        z.writestr(root + 'STATE.md', render_state(st))
        z.writestr(root + 'HOW_TO_USE_fa.md', HOW_FA)
        z.writestr(root + 'references/models.json', json.dumps(_models(), ensure_ascii=False, indent=1))
        z.writestr('PINICORE_SKILL_full.md', single_file(st))
    return b.getvalue()
