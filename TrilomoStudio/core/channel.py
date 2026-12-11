"""Channel brain: everything we decided for the channel, used by the AI script writer.
Topic categories come from the data-driven scan of 2026-11-28 (niche_research/topics/topic_categories_2026-11.md):
22 sub-topics x 4 queries, Shorts + long-form, success on channels < 100K subs, RPM bands."""

CHANNEL = """Faceless English YouTube channel (audience US/UK/CA/AU) in the Pinicore visual style.
UMBRELLA NICHE: "humans and Earth through time" - the OCEAN (prehistoric seas to the deep sea today) is the audience floor,
HUMAN HISTORY (daily life & survival) is the high-RPM ceiling, and "how long would YOU survive?" is the bridge.
VOICE: deadpan, dry, smart, slightly grumpy humour; second person ("You are..."), the viewer IS the protagonist.
Each video has its own protagonist (an animal or a historical person type); the image protagonist is never the mascot.
Lumo (a dry, washed-up last trilobite — a former apex predator who refuses to accept that his era is over) is the recurring
mascot: 2-3 short cameos per Short, added as a 2D overlay in the edit. He is hurt but never broken, and the Narrator's
cruelest weapon is control of the edit (the cut gag), not volume.
Works as both Shorts and long-form."""

RULES_SHORT = """THE 7 SCRIPT RULES:
1. Hook in under 2 seconds with an impossible 'you' situation (e.g. "You are a sardine. Your whole family is lunch.").
2. Two-worlds contrast (ancient vs modern, tiny vs huge, animal vs human).
3. Numeric ladder: escalating real numbers that keep the viewer counting.
4. Situation -> it gets worse -> deadpan joke (understatement).
5. Escalating stakes every few seconds.
6. One real, verifiable fact on every rung of the ladder.
7. Looping end: the last line flows back into the first line.
FORMAT: 45-60 seconds, 180-240 words, short punchy sentences, one bold single-word caption per beat."""

RULES_LONG = """LONG-FORM RULES (8-12 minutes, 1300-1900 words at ~155 words/min):
- Cold open (first 15 s): the impossible 'you' situation + a clear promise of what the viewer will survive/see.
- 5-8 chapters that climb a numeric or time ladder; every chapter ends with an open loop ("but that is not the worst part").
- Re-hook every 60-90 seconds; never more than 3 sentences of pure exposition in a row.
- One real, verifiable fact per rung; deadpan jokes between facts; two-worlds contrasts.
- Recurring 'you' protagonist with small personal stakes the viewer cares about.
- Ending: callback to the opening line (loop) + one soft line inviting the next video. No 'like and subscribe' begging.
- Still ONE bold single-word caption per beat for the editor."""

PATTERNS = """PROVEN PATTERNS (from our outlier hunts, Sept-Nov 2026):
- "How X Becomes Y" - hottest format of the last 3 months, millions on 4 separate channels, nobody does it in our style.
- "What happens if you [everyday act] in [empire/era]" - 20x channel median on a 672-sub channel.
- "How long would you last in every [era/ocean/depth]" - 13.6M on a 61K-sub channel (Fossil).
- "What if [modern person/thing] ended up in [ancient era]" - top Rome/Egypt Shorts on small channels.
- "Your life as every level of [job/rank]" and "Could [animal] beat every [era] predator?".
- Ladders (depth, size, time) work - but transfer the STRUCTURE to a new subject.
SATURATED - do NOT copy directly: digging a hole to the centre of the Earth, "dinosaurs never went extinct",
"never put a [creature] in your pool" (series decayed 1.8M -> 67K)."""

CATS = [
 {
  "id": "survive",
  "emoji": "⏳",
  "fa": "چقدر دوام می‌آوردی؟",
  "scope": "How long would YOU survive / last in [era, place, ocean, extreme situation] — survival ladders across eras or depths",
  "best": "both",
  "why": "RPM بالا · شورت + لانگ",
  "score": 87,
  "rpm": "$12.4 (Survival)",
  "small_channels": 29,
  "examples": [
   "Which place would you choose to survive in?",
   "How Long Would Socrates Survive in Every Era of History?",
   "Would You Survive a Zombie Outbreak Part 8",
   "Would You Survive in This Nuclear Bunker?",
   "How Long You’d Last in Every Prehistoric Era",
   "How Fast You'd Die in Every Prehistoric Ocean",
   "Which Human Species Could You Beat in a Fight?"
  ]
 },
 {
  "id": "animals",
  "emoji": "🐾",
  "fa": "حیوانات عجیب",
  "scope": "Weird, extreme or surprising real animals (abilities, records, behaviours) told from the animal's point of view",
  "best": "both",
  "why": "بیشترین موفقیت کانال کوچک",
  "score": 85,
  "rpm": "$3.5–8.7 (Animals)",
  "small_channels": 35,
  "examples": [
   "Terrifying animals caught on camera… PART 2. 🐾😨",
   "5 Weird Things About Horses🐴",
   "If Every KATSEYE Member Was an Animal 🐆🐰🦊",
   "What If You Woke Up With These INSANE Animal Powers? 🦐🐱😱",
   "The Only Animals That Make Orcas Run Away",
   "7 EXTINCT Animals That Might Still Be ALIVE",
   "7 Extinct Animals That Might Still Be Alive in the Amazon"
  ]
 },
 {
  "id": "prehocean",
  "emoji": "🦈",
  "fa": "هیولاهای اقیانوس ماقبل تاریخ",
  "scope": "Prehistoric ocean creatures: megalodon, mosasaurus, dunkleosteus, ancient seas and their eras",
  "best": "both",
  "why": "بهترین بازدید شورت",
  "score": 82,
  "rpm": "$5–9 CPM → ~$4–8 (Nature/Science)",
  "small_channels": 29,
  "examples": [
   "Old Mosasaurus outsmarts young rival",
   "𝙁𝙞𝙣𝙖𝙡𝙡𝙮, 𝙨𝙝𝙚'𝙨 𝙛𝙧𝙚𝙚🥹",
   "Never Put a Mosasaurus in Your Pool 😱",
   "The LEGO Mosasaurus Has One Huge Flaw",
   "I Got a Pet Sea Monster",
   "Would Orcas Dominate Every Prehistoric Ocean?",
   "12 Ancient Monsters That Ruled the Earth"
  ]
 },
 {
  "id": "deepsea",
  "emoji": "🌊",
  "fa": "اعماق دریا",
  "scope": "The deep sea today: trenches, pressure, deep-sea creatures, depth ladders, ocean exploration",
  "best": "both",
  "why": "قوی در هر دو قالب",
  "score": 77,
  "rpm": "~$4–8 (Nature/Science)",
  "small_channels": 26,
  "examples": [
   "Ranking The Best Deep Sea Hunting Moments😭",
   "How Did They Measure the Mariana Trench? It Started With a Rope",
   "MEGLADON vs SEA SERPENT,WORM, UNIDENTIFIED DEEP SEA CREATURE",
   "The Five Scariest Deep-Sea Creatures Ever Discovered",
   "Scientists Dropped Alligators Into the Deep Sea. Here’s What Ate Them",
   "Mariana Trench: What Really Exists 11 KM Below the Ocean?",
   "Mariana Trench: What They Found In The Deepest Place On Earth"
  ]
 },
 {
  "id": "dinos",
  "emoji": "🦖",
  "fa": "دایناسور و جانوران ماقبل تاریخ",
  "scope": "Dinosaurs, prehistoric land animals and Ice Age megafauna (accurate modern science, no myths)",
  "best": "both",
  "why": "لانگ‌فرم قوی",
  "score": 75,
  "rpm": "~$4–8 (Nature/Science)",
  "small_channels": 25,
  "examples": [
   "Sounds that prehistoric animals used to make…",
   "Top 5 ancient animals found frozen in ice",
   "Science Ruined These Dinosaurs",
   "Top 5 ice age animals scientists want to bring back",
   "Prehistoric Animals vs Dinosaurs Animals Size Animal Epic Battle Animal Revolt Battle Simu",
   "12 Ancient Monsters That Ruled the Earth",
   "Could a Polar Bear Beat Every Ice Age Predator?"
  ]
 },
 {
  "id": "disaster",
  "emoji": "🌋",
  "fa": "فاجعه‌های تاریخ",
  "scope": "Historical disasters and the people inside them: Pompeii, the Black Death, the year 536, famous eruptions/plagues",
  "best": "shorts",
  "why": "RPM بالا (dark history)",
  "score": 62,
  "rpm": "$5–12 (Dark/plague)",
  "small_channels": 12,
  "examples": [
   "The Truth Behind Pompeii’s “Unluckiest Man”",
   "The Volcano That Cooled the Whole Planet",
   "He Tried to Fight The Black Death ☠️",
   "How did the Black Death affect Africa and Asia?",
   "Top 5 Worst Years to Be Alive in Human History (536, 1348, 1918)",
   "Scientists Were WRONG About Pompeii | Here's What The DNA Shows",
   "The Worst Radiation Deaths Ever"
  ]
 },
 {
  "id": "rome",
  "emoji": "🏛️",
  "fa": "روم باستان",
  "scope": "Daily life in ancient Rome: soldiers, gladiators, food, jobs, laws, weird customs",
  "best": "shorts",
  "why": "شورت برای کانال کوچک عالی",
  "score": 61,
  "rpm": "$5–12 (History)",
  "small_channels": 21,
  "examples": [
   "GLADIATORS were FAT - why and what that meant",
   "What If Nikola Tesla Went To Ancient Rome? 🤔",
   "How Romans Solved The Women Problem 💃",
   "What If You Played VR in Ancient Rome?",
   "Your \"Busy\" Life Would Disgust an Ancient Roman",
   "What If 10 Space Marines Landed in Ancient Rome?",
   "The Secret Behind the Roman Soldier's Incredible Endurance"
  ]
 },
 {
  "id": "timetravel",
  "emoji": "🕰️",
  "fa": "سفر در زمان / اگر در زمان X بودی",
  "scope": "What if YOU lived in / time-travelled to a specific era — daily-life consequences, modern person in the past",
  "best": "both",
  "why": "لانگ برای کانال کوچک خوب",
  "score": 56,
  "rpm": "$5–12 (History/what-if)",
  "small_channels": 19,
  "examples": [
   "Tim Changes the Past and Comes Home to a Different Child | About Time (movie)",
   "What If You Went Back in Time to Save the Titanic? 🚢",
   "What If Queen Elizabeth Woke up in 2026",
   "What If You Traveled Back to Ancient Rome With an AK-47?",
   "What If You Traveled One Billion Years Into the Future?",
   "What ACTUALLY happens if you travel back in time",
   "What If You Were Frozen for 1,000 Years?"
  ]
 },
 {
  "id": "war",
  "emoji": "⚔️",
  "fa": "جنگ و سربازی در تاریخ",
  "scope": "Soldier life and weird military history across eras (trenches, legions, sieges, strange weapons) — no gore, no politics",
  "best": "shorts",
  "why": "RPM بالا (military)",
  "score": 55,
  "rpm": "$7–13 (Military)",
  "small_channels": 13,
  "examples": [
   "That Moment When He Saw True Hell 💀 | WW1",
   "Could You Survive Being a WW1 Soldier?😨🪖",
   "Bizarre melee weapons",
   "What Life Inside a WWI Trench Was Like | Minecraft Animation",
   "Every Genius Roman Battle Tactic Explained",
   "Weirdest Weapons Ever Made Explained",
   "Every Genius War Strategy Explained in 13 Minutes"
  ]
 },
 {
  "id": "stoneage",
  "emoji": "🪨",
  "fa": "عصر سنگ و انسان‌های اولیه",
  "scope": "Stone Age / Ice Age humans: daily life, survival, other human species, first inventions",
  "best": "long",
  "why": "لانگ برای کانال کوچک خوب",
  "score": 55,
  "rpm": "$5–12 (History)",
  "small_channels": 18,
  "examples": [
   "Caveman's Discovery Changed his life",
   "100,000 Years Ago: A Day in Human Survival 🦴🔥",
   "What Did Ancient Humans Do all Day Before Jobs Existed?",
   "What If You Woke Up 20,000 Years Ago?",
   "What If Humans Lived for 1,000 Years?"
  ]
 },
 {
  "id": "medieval",
  "emoji": "🏰",
  "fa": "قرون وسطی",
  "scope": "Medieval life: peasants, knights, castles, hygiene, food, jobs, laws",
  "best": "shorts",
  "why": "شورت خوب",
  "score": 55,
  "rpm": "$5–12 (History)",
  "small_channels": 17,
  "examples": [
   "The Secret Behind Medieval Castle Windows 🏰",
   "What if modern nutritionist woke up in medieval Europe?",
   "What If a Medieval Knight Woke Up Today?",
   "What If You Brought Electricity to the Medieval Ages?",
   "See behind the scenes of an unusual family home, Brancepeth Castle",
   "1348: No Showers, No Toilet Paper – Life in the Middle Ages",
   "Your Life as Every Level of Medieval Knight"
  ]
 },
 {
  "id": "egypt",
  "emoji": "𓂀",
  "fa": "مصر باستان",
  "scope": "Ancient Egypt daily life: pharaohs, pyramid builders, mummies, the Nile, weird customs",
  "best": "shorts",
  "why": "شورت برای کانال کوچک خوب",
  "score": 54,
  "rpm": "$5–12 (History)",
  "small_channels": 17,
  "examples": [
   "What If You Spent One Week As A Cat In Ancient Egypt?",
   "Life As Pharaoh In Ancient Egypt",
   "What If a Modern Engineer Got Trapped in Ancient Egypt?",
   "Mummy of Thutmose IV Recreated by AI | Face of an Egyptian Pharaoh",
   "How Did Ancient Egyptians Survive the Desert Heat?",
   "The ENTIRE History of Egypt in 17 Minutes",
   "Experience Life Along The Nile 3,300 Years Ago | 24 Hours In Ancient Egypt"
  ]
 }
]
