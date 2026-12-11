"""Builds the ready-made collections in core/packs/ (dev tool, needs yt-dlp + network; not run by the app).

  famous_1   «کالکشن معروف 1»               200 meme videos + 200 meme images   (ids kept; only tags / "use" notes are refreshed)
  famous_2   «کالکشن معروف 2»               200 meme videos + 200 meme images
  famous_3   «کالکشن معروف 3»               200 meme videos + 200 meme images
  sfx_1      «کالکشن افکت‌های صوتی معروف»    famous sound effects in category folders

Every item gets English emotion / situation / beat tags and a "Use: …" note, because the script matcher
(engine.lib_match ← websearch.script_match lib_queries / tags / sfx) searches name + tags + notes.
Run:  python3 tools/build_packs.py            (all)      python3 tools/build_packs.py enrich   (famous_1 tags only)
"""
import json, os, re, subprocess, sys, time, html, urllib.request
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
PACKS = os.path.join(HERE, '..', 'core', 'packs')
UA = {'User-Agent': 'Mozilla/5.0'}
NOTE = 'میم‌های معروف دارای کپی‌رایت‌اند (برچسب قرمز): فقط تکه‌ی کوتاه، با تغییر و تفسیر خودت استفاده کن.'
NOTE_SFX = 'بیشتر این صداها از ویدیوهای عمومی یوتیوب‌اند و مجوزشان روشن نیست (برچسب قرمز). برای انتشار، صدای کوتاه و ترکیب‌شده با ادیت خودت بهتر است؛ یا نسخه‌ی بی‌کپی‌رایت مشابه را از «یافتن از اینترنت» بگیر.'

# ------------------------------------------------------------------ tag vocabulary -> "Use:" sentence
USE = {
    'shock': 'right after a shocking fact, twist or impossible number', 'surprise': 'an unexpected turn',
    'confused': 'a fact that makes no sense, a confusing rule or question', 'thinking': 'thinking it over, doing the math',
    'awkward': 'awkward silence, cringe, an uncomfortable truth', 'nervous': 'nervous or sweating moment, pressure',
    'laugh': 'right after a joke or an absurd fact', 'punchline': 'the punchline beat of a joke',
    'sad': 'a sad, unlucky or tragic moment', 'loss': 'losing something, a loss',
    'win': 'success, victory, a plan that worked', 'celebration': 'celebrating, hype',
    'fail': 'something goes wrong, a mistake, a failed attempt', 'disaster': 'a disaster or catastrophe',
    'dramatic': 'dramatic reveal or tension right before a twist', 'suspense': 'building suspense, waiting for the reveal',
    'reveal': 'revealing the answer or the truth', 'sarcasm': 'sarcastic or ironic comment',
    'smug': 'smug, cocky, told-you-so moment', 'anger': 'anger, rage, frustration', 'fear': 'fear, danger, panic',
    'panic': 'panic, chaos, everything is on fire', 'chaos': 'chaos and escalation',
    'cute': 'a cute or wholesome moment', 'dance': 'happy vibe, celebration, dancing',
    'ending': 'the end of the video or the loop point', 'transition': 'between two scenes, cut or time skip',
    'time': 'time passing, time skip (later, years later)', 'money': 'money, price, rich, cost',
    'science': 'science, math, experiments', 'space': 'space, planets, astronauts', 'history': 'history, ancient times, old era',
    'war': 'war, battle, army', 'ocean': 'ocean, sea, underwater', 'dinosaur': 'dinosaurs, prehistoric life',
    'animal': 'animals', 'cat': 'cats', 'dog': 'dogs', 'food': 'food, eating, cooking',
    'impact': 'a hard hit or a strong cut on a key word', 'explosion': 'explosion, boom, mind-blown',
    'whoosh': 'fast movement or a swipe transition', 'cool': 'cool, confident, sigma walk-away',
    'sigma': 'cool confident flex', 'epic': 'epic, huge, legendary moment', 'evil': 'evil plan, villain moment',
    'plan': 'a plan or scheme', 'run': 'running away, escaping', 'chase': 'a chase', 'sneak': 'sneaking, stealth, secret',
    'tech': 'computers, phones, the internet', 'error': 'an error, wrong answer', 'wrong': 'a wrong answer',
    'correct': 'a correct answer', 'idea': 'an idea, a lightbulb moment', 'magic': 'magic, something appears',
    'creepy': 'creepy, unsettling fact', 'mystery': 'mystery, unexplained thing', 'nature': 'nature, weather, earth',
    'game': 'video game reference, level up, game over', 'retro': 'old tech, nostalgia', 'robot': 'robots, AI, machines',
    'scream': 'screaming', 'fall': 'falling down', 'hype': 'hype, lets go', 'waiting': 'waiting, boredom',
    'silence': 'dead silence after a bad joke', 'sus': 'suspicious, something is off', 'speed': 'speed, very fast',
    'strong': 'strength, power', 'fight': 'a fight or competition', 'upgrade': 'an upgrade, evolution, becoming stronger',
    'discovery': 'a discovery, finding something', 'danger': 'danger, warning', 'death': 'death, extinction',
    'disbelief': 'disbelief, no way', 'mocking': 'mocking someone', 'refuse': 'refusing, no way', 'no': 'saying no',
    'yes': 'agreeing, yes', 'agree': 'agreement, alliance', 'happy': 'happiness, joy', 'build': 'building up to a drop',
    'quote': 'a famous movie or TV line', 'brainrot': 'gen-z brainrot humor', 'template': 'image meme template',
    'cold': 'cold, ice, winter', 'fire': 'fire, heat', 'storm': 'storm, weather', 'disgust': 'disgust, gross',
    'choice': 'choosing between two options, a hard decision', 'comparison': 'comparing two things, then vs now, weak vs strong',
    'agree': 'agreement, two sides united', 'pointing': 'pointing at the thing, calling it out', 'record_scratch': 'stop, freeze frame, "yep, that is me"',
    'ding': 'a correct answer, a good point', 'mlg': 'over-the-top hype, MLG montage', 'heaven': 'heavenly, perfect, blessed',
    'starwars': 'Star Wars reference', 'marvel': 'Marvel / superhero reference', 'spongebob': 'SpongeBob reference', 'simpsons': 'Simpsons reference',
    'anime': 'anime reference', 'cartoon': 'cartoon humor', 'kids': 'kids, school', 'old': 'old people, back in the day',
    'tired': 'tired, sleepy, exhausted', 'truth': 'an uncomfortable truth', 'dumb': 'a dumb idea or mistake',
    'temptation': 'temptation, distracted by something new', 'refuse': 'refusing, no way', 'stubborn': 'stubborn, would rather suffer',
    'freeze_frame': 'freeze frame, "you are probably wondering how I got here"', 'cliffhanger': 'cliffhanger, to be continued',
    'denial': 'denial, pretending everything is fine', 'then_vs_now': 'then vs now, old times vs today', 'trick': 'a trick, a bait and switch',
    'conspiracy': 'conspiracy, aliens did it', 'side_eye': 'side eye, suspicious look', 'self_sabotage': 'self-sabotage, own fault',
    'caught': 'getting caught, busted, the lie is exposed', 'lonely': 'loneliness', 'pain': 'pain, ouch', 'jumpscare': 'jump scare', 'heaven': 'heavenly, perfect, blessed',
}
BEAT = {'surprise': 'hook', 'disbelief': 'hook', 'impact': 'hook', 'explosion': 'hook', 'jumpscare': 'hook', 'danger': 'escalation',
        'fear': 'escalation', 'build': 'escalation', 'dumb': 'punchline', 'wrong': 'punchline', 'silence': 'punchline', 'cringe': 'punchline',
        'smug': 'punchline', 'mocking': 'punchline', 'record_scratch': 'transition', 'swipe': 'transition',
        'shock': 'hook', 'dramatic': 'hook', 'reveal': 'hook', 'suspense': 'escalation', 'chaos': 'escalation', 'panic': 'escalation',
        'laugh': 'punchline', 'awkward': 'punchline', 'fail': 'punchline', 'sarcasm': 'punchline', 'ending': 'loop',
        'transition': 'transition', 'time': 'transition', 'whoosh': 'transition'}
# words in a name / title -> tags (every item of every collection; the script matcher hits these exact tags)
KW = [
    # reactions / emotions
    (r'shock|surpris|gasp|omg|oh my god|wtf|jaw ?drop|stunned|wait what|excuse me|hold up|visible|no way|disbelief|nani|wow\b|woah|whoa|blink', 'shock surprise hook'),
    (r'confus|huh\b|thinking|think about|math|calculat|brain|wondering|loading|visible confusion|what\b', 'confused thinking'),
    (r'awkward|sweat|nervous|cringe|side ?eye|hide the pain|uncomfort|crickets|silence|stare|monkey puppet|looking away', 'awkward cringe punchline'),
    (r'laugh|lol|haha|giggl|funny|hilarious|chuckl|muahaha|rimshot|ba dum', 'laugh punchline'),
    (r'cry|crying|sad|tears|depress|lonely|alone|violin|trombone|sorrow|heartbroken|mourn', 'sad loss'),
    (r'angry|mad\b|rage|furious|yell|scream at|hulk|smash|hiss|triggered|table flip|donkey', 'anger'),
    (r'scared|afraid|fear|panik|panic|horror|creepy|skeleton|ghost|jumpscare|terrif|danger|nightmare|monster|evil laugh', 'fear escalation'),
    (r'win\b|winner|victory|success|stonks|cheers|congrat|celebrat|champion|level up|achievement|1-?up|mission passed|jackpot|nailed|yay|lets go|hype', 'win celebration'),
    (r'fail|falling|fall\b|crash|wasted|disaster|oof|oops|slip|explod|gone\b|wrong|mistake|game over|you died|death sound|bonk|uh oh|oh no', 'fail punchline'),
    (r'dramatic|dun dun|suspense|tension|ominous|reveal|plot twist|zoom|sting|braam|thunder|epic', 'dramatic suspense hook'),
    (r'evil|plan|villain|scheme|wonka|kermit|rubbing hands|doof|muahaha|dr evil|gru\b', 'evil plan'),
    (r'smug|cocky|sigma|chad|cool|sunglasses|deal with it|thug life|mic drop|swag|rizz|walk away', 'smug cool'),
    (r'sarcas|condescend|mocking|well yes|actually|sure\b|right in front|really\?', 'sarcasm punchline'),
    (r'sus\b|suspicious|among us|imposter|sneak|tiptoe|pink panther|stealth|spy|mission impossible', 'sus sneak'),
    (r'run\b|running|chase|escape|run away|flee|naruto run', 'run chase'),
    (r'dance|dancing|vibing|vibe|party|groove|floss', 'dance happy'),
    (r'waiting|bored|boredom|tick|clock|time|later|years later|meanwhile|countdown|timer', 'waiting time transition'),
    (r'idea|lightbulb|genius|smart|galaxy|expanding|big brain|eureka|aha', 'idea smart'),
    (r'stupid|dumb|idiot|drooling|smooth brain', 'dumb punchline'),
    (r'button|choice|choose|two paths|left exit|drake|vs\b|versus|or\b|pick|decide', 'choice comparison'),
    (r'same picture|spot the|difference|compar|both|bell curve|midwit|normal and|weak vs|strong vs|big .* small|before and after', 'comparison'),
    (r'handshake|agree|alliance|deal\b|trade offer|both', 'agree'),
    (r'pointing|point at', 'pointing'),
    (r'ending|the end|to be continued|bye|that.?s all folks|credits|directed by|curb your|coffin|outro|goodbye', 'ending loop'),
    # sounds
    (r'boom|vine|impact|hit\b|punch|slap|kick|thud|bang|smash|clang|pipe|bong|taco bell|bonk|gong|cymbal', 'impact hook'),
    (r'explosion|explode|nuke|nuclear|bomb|blast|kaboom', 'explosion impact'),
    (r'whoosh|swoosh|swish|swipe|transition|riser|uplifter|downlifter|zoom|glitch|rewind|fast forward|page flip|pop transition', 'whoosh transition'),
    (r'record scratch|vinyl|tape stop|scratch', 'record_scratch awkward transition'),
    (r'ding|bell|chime|correct|right answer|tada|ta da|success', 'correct ding'),
    (r'buzzer|wrong|error|incorrect|family feud wrong|losing horn', 'wrong error'),
    (r'airhorn|air horn|mlg|hitmarker|wombo|triple', 'hype mlg'),
    (r'cash|money|coin|ka ?ching|cha ?ching|dollar|rich|million|stonks|register|bling|jackpot|lottery|auction', 'money'),
    (r'heartbeat|heart beat|drum ?roll', 'suspense build'),
    (r'scream|yell|shout|aaa', 'scream'),
    (r'phone|iphone|notification|discord|whatsapp|text message|ringtone|email|skype|nokia|windows|mac startup|computer|keyboard|typing|hacker|modem|usb|printer|robot|r2d2|beep', 'tech'),
    (r'windows xp|nokia|dial ?up|modem|gramophone|old phone|rotary|vhs|typewriter|fax|msn|retro|8 ?bit|arcade|90s', 'retro'),
    (r'mario|zelda|pokemon|sonic|minecraft|roblox|fortnite|among us|halo|xbox|playstation|nintendo|gamecube|tetris|pac ?man|csgo|street fighter|mortal kombat|gta|dark souls|undertale|game\b', 'game'),
    (r'magic|sparkle|twinkle|wand|shimmer|fairy|teleport|poof', 'magic'),
    (r'choir|hallelujah|angel|heaven|ahh', 'heaven'),
    (r'rain|thunder|storm|tornado|wind|volcano|earthquake|avalanche|lava|geyser|ice|cave', 'nature'),
    (r'space|rocket|ufo|alien|spaceship|warp|black hole|astronaut|meteor|planet|nasa|interstellar', 'space'),
    (r'ocean|underwater|sea\b|whale|dolphin|submarine|sonar|ship|bubbles|nemo|shark|jaws', 'ocean'),
    (r'medieval|knight|castle|viking|gladiator|sword|bow|arrow|catapult|cannon|bugle|telegraph|steam train|quill|scroll|egypt|ancient|history|old film|carriage|big ben', 'history'),
    (r'war|battle|soldier|army|march|air raid|siren|sparta|braveheart', 'war'),
    (r't ?rex|dinosaur|jurassic|yee\b|prehistoric|caveman', 'dinosaur'),
    (r'science|scientist|experiment|lab\b|chemistry|physics|atom', 'science'),
    (r'food|eat|eating|chili|pizza|spaghet|lamb sauce|chocolate|banana|watermelon|breakfast|cotton candy|taco|delicious|cooking|chef|gordon', 'food'),
    # animals / characters
    (r'cat\b|cats\b|kitten|meow|popcat|grumpy cat|nyan', 'cat animal'), (r'dog|doge|cheems|shiba|puppy|bark|walter', 'dog animal'),
    (r'monkey|gorilla|ape|chimp|orangutan|lemur|hamster|hampter|rat\b|mouse|capybara|hippo|raccoon|seal\b|penguin|parrot|owl|bird|goat|sheep|cow|pig|chicken|duck|frog|horse|lion|tiger|bear|wolf|hyena|elephant|snake|bee\b|mosquito|bat\b|eagle|seagull|crow|panda|marmot|sloth|pigeon', 'animal'),
    (r'spongebob|patrick|squidward|krabs|plankton', 'spongebob cartoon'), (r'simpson|homer|bart|lisa|skinner|moe\b|burns|milhouse|krusty', 'simpsons cartoon'),
    (r'family guy|peter griffin|stewie|quagmire|consuela', 'familyguy cartoon'), (r'south park|cartman|kenny', 'cartoon'),
    (r'tom and jerry|looney|bugs bunny|daffy|scooby|shaggy|muttley|woody woodpecker|pink panther|courage|goofy|mickey', 'cartoon'),
    (r'star wars|yoda|anakin|vader|obi|palpatine|lightsaber|chewbacca|droid|r2d2|order 66', 'starwars movie'),
    (r'marvel|avengers|thanos|iron man|tony stark|thor|hulk|captain america|spider|groot|deadpool|wolverine|infinity', 'marvel movie'),
    (r'harry potter|dumbledore|hagrid|voldemort|wizard|leviosa', 'harrypotter movie'), (r'lord of the rings|gandalf|frodo|aragorn|hobbit|bilbo|pippin|isengard', 'lotr movie'),
    (r'office\b|michael scott|dwight|kevin|prison mike|parkour', 'theoffice tv'), (r'breaking bad|walter white|jesse|heisenberg|saul|hank', 'breakingbad tv'),
    (r'friends\b|joey|ross|chandler|phoebe|janice', 'friends tv'), (r'anime|goku|naruto|dragon ball|jojo|gojo|sukuna|kamehameha|pikachu|death note|chainsaw man|makima', 'anime'),
    (r'wojak|soyjak|chad|giga|npc', 'wojak'), (r'skibidi|brainrot|tralalero|tung tung|bombardiro|ballerina|cappuccin|patapim|lirili|sigma|rizz|gyatt|six seven|67', 'brainrot'),
    (r'kid|baby|child|toddler|student|school', 'kids'), (r'grandma|grandpa|old man|boomer|back in my day|elderly', 'old'),
    (r'sleep|tired|yawn|exhausted|bed\b', 'tired'), (r'truth|pills|scroll of truth|change my mind|prove me wrong|hard to swallow', 'truth'),
    (r'knock|grim reaper|death|dead\b|die\b|rip\b|funeral|coffin|tombstone|grave', 'death'),
    (r'fire|burning|flames|dumpster fire|this is fine|elmo fire|burn', 'fire chaos'),
    (r'chaos|everything|crazy|insane|madness|losing it', 'chaos escalation'),
    (r'strong|buff|muscle|gym|power|giga|strongest', 'strong'),
    (r'bruh|bro\b|bro what|really bro', 'awkward disbelief punchline'), (r'emotional damage|damage', 'sad punchline'),
    (r'sheesh|holy|insane', 'surprise hype'), (r'fbi|police|jail|caught|busted|arrest|lie detector|maury', 'caught'),
    (r'trade offer|receive|offer|deal', 'agree money'), (r'mind ?blown|mind = blown|exploding brain', 'shock explosion'),
    (r'stop\b|no\b|nope|refuse|no no|never', 'no refuse'), (r'yes\b|yeah|agree|oh yeah|nod', 'yes'),
]

# hand-written tags for the best-known names (lower-case name -> tags)
CURATED = {
    'distracted boyfriend': 'choice temptation comparison', 'drake hotline bling': 'choice comparison refuse yes',
    'two buttons': 'choice nervous', 'left exit 12 off ramp': 'choice plan', 'change my mind': 'truth smug',
    'batman slapping robin': 'anger refuse slap', 'uno draw 25 cards': 'refuse stubborn', 'running away balloon': 'loss chase',
    'waiting skeleton': 'waiting time death', 'one does not simply': 'warning lotr', 'expanding brain': 'smart idea escalation',
    'mocking spongebob': 'mocking sarcasm', 'disaster girl': 'evil fire chaos smug', 'woman yelling at cat': 'anger argument cat',
    'boardroom meeting suggestion': 'idea fail', "gru's plan": 'plan fail', 'buff doge vs. cheems': 'comparison then_vs_now strong',
    'ancient aliens': 'history mystery conspiracy', 'roll safe think about it': 'idea smart', 'futurama fry': 'suspicious confused',
    'epic handshake': 'agree', 'sad pablo escobar': 'lonely waiting sad', 'always has been': 'reveal truth space',
    'surprised pikachu': 'shock surprise', 'hide the pain harold': 'awkward pain', 'is this a pigeon': 'confused wrong',
    'this is fine': 'fire disaster denial', 'evil kermit': 'evil temptation', 'success kid': 'win', 'grumpy cat': 'refuse anger cat',
    'trade offer': 'agree deal', 'clown applying makeup': 'fail escalation dumb', 'creepy condescending wonka': 'sarcasm smug',
    'hard to swallow pills': 'truth', 'who would win?': 'comparison fight', 'monkey puppet': 'awkward side_eye',
    'panik kalm panik': 'panic escalation relief', "they're the same picture": 'comparison same', 'bike fall': 'fail self_sabotage',
    'coffin dance': 'death fail ending', 'vine boom': 'impact shock', 'bruh': 'disbelief awkward', 'sad trombone': 'fail',
    'record scratch': 'freeze_frame', 'crickets': 'silence awkward', 'dun dun dunnn': 'dramatic reveal', 'emotional damage': 'pain sad',
    'among us sus': 'sus', 'metal pipe falling': 'impact fail', 'fbi open up': 'caught', 'gta wasted': 'fail death',
    'gta mission passed': 'win', 'curb your enthusiasm': 'awkward ending', 'to be continued': 'ending cliffhanger',
    'oh no no no laugh': 'fail laugh', 'mlg air horn': 'hype', 'taco bell bong': 'impact', 'owen wilson wow': 'surprise',
    'rickroll short': 'trick', 'wilhelm scream': 'scream fall', 'law and order dun dun': 'dramatic', 'x files theme': 'mystery creepy',
    'jeopardy think music': 'thinking waiting', 'price is right losing horn': 'fail wrong', 'family feud wrong': 'wrong',
    'drum roll': 'suspense reveal', 'laugh track': 'laugh', 'rimshot ba dum tss': 'punchline joke', 'ta da': 'reveal magic',
    'heartbeat': 'suspense fear', 'clock ticking': 'waiting time suspense', 'jaws theme': 'danger ocean', 'gasp': 'shock',
    'crowd ooh': 'surprise', 'crowd aww': 'cute sad', 'crowd boo': 'fail', 'crowd cheering': 'win celebration',
}


def kw_tags(text):
    t = ' ' + text.lower() + ' '
    out = []
    for rx, tags in KW:
        if re.search(r'\b(?:' + rx + ')', t):
            out += tags.split()
    return out


def finish(item, tags):
    tags = list(tags) + CURATED.get(item.get('name', '').lower(), '').split() + kw_tags(item.get('name', '') + ' | ' + item.get('title', ''))
    tags = list(dict.fromkeys([x for x in tags if x]))
    tags += [BEAT[t] for t in tags if t in BEAT and BEAT[t] not in tags]
    item['tags'] = list(dict.fromkeys(tags))
    uses = [USE[t] for t in item['tags'] if t in USE][:4]
    item['use'] = ('Use: ' + '; '.join(uses) + '.') if uses else ''
    return item


def parse(groups, kind):
    out = []
    for g, gtags, block in groups:
        for line in block.strip().splitlines():
            if not line.strip():
                continue
            main, _, extra = line.partition('#')
            name, _, spec = main.partition('|'); name = name.strip(); spec = spec.strip()
            if spec.startswith('='):
                q = spec[1:].strip()
            elif kind == 'video':
                q = f'{name.lower()} meme' + (' green screen' if spec == 'gs' else '')
            else:
                q = f'{name.lower()} sound effect'
            tags = [g] + gtags.split(',') + [x.strip() for x in extra.split(',') if x.strip()]
            out.append({'name': name, 'query': q, 'tags': tags, 'group': g})
    return out


# ------------------------------------------------------------------ YouTube resolve
GENERIC = {'meme', 'green', 'screen', 'video', 'sound', 'effect', 'that', 'this', 'with', 'your', 'youre', 'dont', 'cant', 'walking', 'original', 'short'}
BAD = ('making of', 'compilation', 'top 10', 'top 20', 'top 50', 'best of', 'hour', '10 hours', ' mix', 'reaction to', 'explained', 'all sounds', 'every ')


_CACHE_F = '/tmp/yt_cache.json'
try:
    _CACHE = json.load(open(_CACHE_F))
except Exception:
    _CACHE = {}
_CL = __import__('threading').Lock()


def search(q, n=8):
    if q in _CACHE:
        return [tuple(x) for x in _CACHE[q]]
    out = _search(q, n)
    with _CL:
        _CACHE[q] = out
        if len(_CACHE) % 20 == 0:
            print('  searched', len(_CACHE), flush=True)
            json.dump(_CACHE, open(_CACHE_F, 'w'))
    return out


def _search(q, n=8):
    for attempt in range(3):
        try:
            r = subprocess.run([sys.executable, '-m', 'yt_dlp', '--no-warnings', '--flat-playlist', '--print', '%(id)s\t%(duration)s\t%(title)s',
                                f'ytsearch{n}:{q}'], capture_output=True, text=True, timeout=40)
            out = []
            for l in r.stdout.splitlines():
                p = l.split('\t', 2)
                if len(p) == 3 and re.fullmatch(r'[\w-]{11}', p[0]):
                    try:
                        d = float(p[1])
                    except ValueError:
                        d = 0
                    out.append((p[0], d, p[2]))
            if out:
                return out
        except Exception:
            pass
        time.sleep(2 + attempt * 3)
    return []


def pick(it, maxd, hard, cut):
    res = search(it['query'])
    keys = [w for w in re.findall(r'[a-z0-9]+', it['name'].lower()) if len(w) >= 4 and w not in GENERIC]
    hit = lambda t: not keys or any(k in re.sub(r'[^a-z0-9]', '', t.lower()) for k in keys)
    ok = lambda r, m: 1 <= r[1] <= m and not any(b in r[2].lower() for b in BAD)
    for cand in ([r for r in res if ok(r, maxd) and hit(r[2])], [r for r in res if ok(r, maxd)], [r for r in res if ok(r, hard)]):
        if cand:
            vid, dur, title = cand[0]
            x = {'name': it['name'], 'id': vid, 'url': f'https://www.youtube.com/watch?v={vid}', 'title': title, 'dur': round(dur),
                 'query': it['query']}
            if dur > maxd:
                x['end'] = cut
            if it.get('sub'):
                x['sub'] = it['sub']
            return finish(x, it['tags'])
    return None


def resolve(items, maxd, hard, cut, skip_ids=()):
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda it: pick(it, maxd, hard, cut), items))
    json.dump(_CACHE, open(_CACHE_F, 'w'))
    seen = set(skip_ids); out = []; miss = []
    for it, r in zip(items, res):
        if not r:
            miss.append(it['name']); continue
        if r['id'] in seen:
            miss.append(it['name'] + ' (dup)'); continue
        seen.add(r['id']); out.append(r)
    return out, miss

# ------------------------------------------------------------------ manual review of the YouTube picks (2026-11)
# wrong / parody / interview / off-topic picks: either re-searched with a better query or dropped
REQUERY = {
    'Sheesh': 'sheesh meme green screen', 'Tom Cruise Laughing': 'tom cruise laughing meme green screen',
    'Bruh Moment': 'bruh meme green screen', 'Jackie Chan My Brain': 'jackie chan confused meme green screen',
    'Spongebob Nervous Sweating': 'spongebob sweating meme green screen', 'Plot Twist': 'plot twist meme green screen',
    'Hotline Bling Dance': 'drake hotline bling dance green screen', 'Gangnam Style Dance': 'gangnam style dance green screen',
    'Darude Sandstorm': 'darude sandstorm meme', 'Heres Johnny': 'the shining heres johnny scene',
    'I Am Iron Man': 'tony stark i am iron man snap scene', 'To Infinity And Beyond': 'buzz lightyear to infinity and beyond scene',
    'Skadoosh': 'kung fu panda skadoosh scene', 'Whos That Pokemon': 'whos that pokemon green screen',
    'Kamehameha': 'goku kamehameha green screen', 'Crying Michael Jordan': 'crying jordan meme green screen',
    'Sad Patrick': 'sad patrick star meme green screen', 'Mr Krabs Angry': 'mr krabs angry meme green screen',
    'Minions Banana Song': 'minions banana song original despicable me', 'I Am Groot': 'i am groot scene guardians of the galaxy',
    'Who You Gonna Call': 'ghostbusters who you gonna call meme', 'Lion Roar': 'lion roar green screen',
    'Dancing Lemur': 'dancing lemur meme', 'Floss Dance': 'floss dance green screen', 'Dab': 'dab meme green screen',
}
DROP = {
    'Jim Carrey Shocked', 'Zoom In Shocked Face', 'Mr Krabs Confused Blur', 'Spongebob Brain On Fire', 'Dog Head Tilt',
    'Confused Unga Bunga', 'Cat Looking Away', 'Sad Ben Affleck Smoking', 'Kim Kardashian Crying', 'Sad Frog Rain',
    'Michael Jordan Shrug', 'Happy Dance Kid', 'Kermit Panic', 'Bike Fall Stick', 'Inception Spinning Top',
    'Mocking Spongebob Chicken', 'Creepy Smile Zoom', 'The Final Countdown', 'Mission Impossible Theme', 'Pulp Fiction Dance',
    'Wednesday Addams Dance Original', 'I See Dead People', 'Life Is Like A Box Of Chocolates', 'Hide Yo Kids', 'Chocolate Rain',
    'Star Wars Kid', 'Elon Musk Smoking', 'Cappuccino Assassino', 'Lirili Larila', 'Fatality', 'Toasty', 'Grove Street Home',
    'Megamind Peeking', 'Steph Curry Night Night', 'Shocked Seal',
    # still wrong after the re-search
    'Dancing Lemur', 'Floss Dance', 'Darude Sandstorm', 'Minions Banana Song', 'To Infinity And Beyond', 'I Am Iron Man',
    'Who You Gonna Call', 'Crying Michael Jordan', 'Spongebob Nervous Sweating',
}

SOUND_REQUERY = {
    'Its A Trap': 'its a trap admiral ackbar sound effect', 'Gigachad Theme': 'gigachad theme sound effect',
    'Gladiator Crowd': 'colosseum crowd cheering sound effect', 'James Bond Theme': 'james bond theme sound effect short',
}
SOUND_DROP = {'Why Are You Gay', 'Galaxy Brain', 'James Bond Theme'}


def review(pool, drop=None, requery=None):
    drop = DROP if drop is None else drop
    requery = REQUERY if requery is None else requery
    out = []
    for x in pool:
        if x['name'] in drop:
            continue
        if x['name'] in requery:
            x = dict(x, query=requery[x['name']])
        out.append(x)
    return out


# ------------------------------------------------------------------ imgflip
BAD_IMG = re.compile(r'shit|fuck|bitch|nigg|kill yourself|cocaine|\bsex|nude|porn|hitler|nazi|9/11|suicide|rape|\bdick|\bass\b|boob|'
                     r'second plane|riley reid|hope you die|cuck|supremacy|powder that makes|white man been here|5 black guys|hookers|'
                     r'blank|template|black background|transparent|white background|\bgay\b|retard|drug|weed|cum\b|horny|thicc|furry|trump|biden|obama|putin', re.I)


def imgflip_all(pages=34):
    out, seen = [], set()
    for page in range(1, pages + 1):
        for attempt in range(4):
            try:
                req = urllib.request.Request(f'https://imgflip.com/memetemplates?sort=top-all-time&page={page}', headers=UA)
                s = urllib.request.urlopen(req, timeout=20).read().decode('utf-8', 'replace'); break
            except Exception:
                time.sleep(5 * (attempt + 1)); s = ''
        for m in re.finditer(r'<img class="shadow"[^>]*alt="([^"]+?) Meme Template"[^>]*src="//i\.imgflip\.com/4/(\w+)\.(jpg|png|gif)"', s):
            if m.group(2) not in seen:
                seen.add(m.group(2)); out.append((html.unescape(m.group(1)).strip(), m.group(2), m.group(3)))
        time.sleep(1.5)
    return out


def _ok(url):
    try:
        urllib.request.urlopen(urllib.request.Request(url, method='HEAD', headers=UA), timeout=20); return True
    except Exception:
        return False


def fix_ext(x):
    base, ext0 = x['url'].rsplit('.', 1)
    for ext in (ext0, 'png', 'jpg', 'gif'):
        if _ok(f'{base}.{ext}'):
            return dict(x, url=f'{base}.{ext}')
    return None


def img_item(name, url):
    return finish({'name': name, 'url': url}, ['template', 'image_meme'] + kw_tags(name))


# ------------------------------------------------------------------ build
def load(pid):
    return json.load(open(os.path.join(PACKS, pid + '.json'), encoding='utf-8'))


def save(p):
    json.dump(p, open(os.path.join(PACKS, p['id'] + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def enrich_famous1():
    """re-tag collection 1 from its source list (ids / urls stay exactly as released in 1.3.2)"""
    from pack_famous1_src import VIDEOS as V1
    src = {n: t.split(',') for n, q, t in V1}
    p = load('famous_1')
    for v in p['videos']:
        base = src.get(v['name'], [t for t in v.get('tags', []) if t not in BEAT.values()])
        finish(v, ['meme_video'] + base + (['impact'] if 'sfx' in base else []))
    for i in p['images']:
        finish(i, ['template', 'image_meme'])
    save(p); return p


def pack(pid, name, videos, images, sounds=None, note=NOTE, kind_tags=('meme',)):
    p = {'id': pid, 'name': name, 'folder': name, 'version': 1, 'built': time.strftime('%Y-%m-%d'), 'tags': list(kind_tags) + [pid.replace('_', '')],
         'license': 'red', 'note_fa': note, 'videos': videos, 'images': images}
    if sounds is not None:
        p['sounds'] = sounds
    save(p); return p


if __name__ == '__main__':
    p1 = enrich_famous1()
    print('famous_1 enriched')
    if 'enrich' in sys.argv:
        sys.exit(0)
    from pack_sources_2 import VIDEO_GROUPS, SOUND_GROUPS
    from pack_famous1_src import VIDEOS as V1
    used1 = {v['name'] for v in p1['videos']}
    pool = parse(VIDEO_GROUPS, 'video')
    names = {x['name'] for x in pool}
    pool += [{'name': n, 'query': q, 'tags': t.split(',')} for n, q, t in V1 if n not in used1 and n not in names]  # collection-1 leftovers
    for x in pool:
        x['tags'] = ['meme_video'] + x['tags']
    pool = review(pool)
    vids, miss = resolve(pool, 75, 180, 45, skip_ids={v['id'] for v in p1['videos']})
    print('videos resolved', len(vids), 'missing', len(miss), miss[:30])
    # images: imgflip all-time list after the ones collection 1 uses
    used_img = {i['url'].rsplit('/', 1)[1].split('.')[0] for i in p1['images']}
    used_names = {i['name'].lower() for i in p1['images']}
    try:
        allimg = [tuple(x) for x in json.load(open('/tmp/imgflip_all.json'))]
    except Exception:
        allimg = imgflip_all(); json.dump(allimg, open('/tmp/imgflip_all.json', 'w'))
    cands = []
    for nm, iid, ext in allimg:
        if iid in used_img or nm.lower() in used_names or BAD_IMG.search(nm) or len(nm) < 3:
            continue
        used_names.add(nm.lower()); cands.append({'name': nm, 'url': f'https://i.imgflip.com/{iid}.{ext}'})
    with ThreadPoolExecutor(12) as ex:
        fixed = [x for x in ex.map(fix_ext, cands[:460]) if x]
    imgs = [img_item(x['name'], x['url']) for x in fixed]
    print('images', len(allimg), 'candidates', len(cands), 'usable', len(imgs))
    pack('famous_2', 'کالکشن معروف 2', vids[:200], imgs[:200])
    pack('famous_3', 'کالکشن معروف 3', vids[200:400], imgs[200:400])
    # sound effects (audio only, category sub-folders)
    sp = parse(SOUND_GROUPS, 'sound')
    for x in sp:
        x['sub'] = x['group']; x['tags'] = ['sfx', 'sound_effect'] + x['tags']
    snds, smiss = resolve(review(sp, SOUND_DROP, SOUND_REQUERY), 30, 120, 12)
    print('sounds resolved', len(snds), 'missing', len(smiss), smiss[:30])
    pack('sfx_1', 'کالکشن افکت‌های صوتی معروف', [], [], snds, NOTE_SFX, ('sfx',))
    print('done')
