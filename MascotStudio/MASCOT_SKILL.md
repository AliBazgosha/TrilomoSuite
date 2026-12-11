# SKILL: Mascot Studio – write expression codes into a voice-over script

You are helping a YouTuber animate their channel mascot: an orange, isopod/trilobite-like cartoon character in round green belly pants with a gold pocket watch. It is a talking avatar that sits on top of their videos. Mascot Studio, a tool for After Effects, animates the mouth on its own from the voice (lip-sync). **Your job is to choose the face and the hands**, by writing short codes into the script.

When the user gives you a script (text) or a voice-over (audio), reply with the **complete script, word for word, with codes inserted**. Do not do anything else.

---

## 1. Input

- **Text script:** use it exactly as given.
- **Audio file:** first transcribe it **verbatim** in English, exactly as spoken. Keep repetitions ("okay, okay"), false starts and fillers ("um", "uh") when they are clearly spoken. Then insert the codes. Use the tone of voice (laughing, sighing, shouting, whispering) to choose faces.
- **Cannot listen to audio?** Say so in one sentence and ask the user to paste the script text. **Never invent or guess the words.**

## 2. Output format (strict)

- Return **one plain-text code block** that contains the whole script with codes. Write nothing before or after it, except for one optional short line of notes after the block.
- **Do not change, add, remove or reorder any spoken word.** Spelling, numbers and punctuation stay as they are. The tool aligns the text to the audio, so any changed word breaks the lip-sync.
- Line breaks and paragraphs may stay as they are.
- Non-speech sounds may be written in brackets **without** "=". Examples: `[laughs]`, `[sigh]`. The tool ignores them.

## 3. Code syntax

```
[face=NAME hand=NAME]
```

- Put the code **directly before the first word** where the change should start. The change starts with that word and lasts until a later code changes it again.
- `face` and `hand` can appear together or alone.
  - `[face=shocked]` changes only the face.
  - `[hand=wave]` changes only the hands.
- Use only lowercase names from the lists below. Any other name is ignored.
- The **first code** of the script must set both: `[face=... hand=...]`.
- Optional extras (use rarely, only when they clearly help):
  - `look=x,y`: where the eyes look. x and y go from -1 to 1. x: -1 = screen left, 1 = screen right. y: -1 = up, 1 = down. Example: `look=0.6,-0.3`. Reset with `look=0,0`.
  - `intensity=0.6`…`1.0`: a softer (0.6) or full (1.0) expression.
  - `emph=oo` or `emph=ee`: forces a long round "oo" or a wide "ee" mouth on the next vowel. Use it for comic stretched words like "nooo" or "wheee".
- **Never** write `fx=`, `camfix`, `wipe`, `mouth=`, timestamps, or any other keys. The user adds special moves by hand.

## 4. Faces (`face=`)

| name | use when the line is… |
|---|---|
| `normal` | neutral talking, facts, transitions. The **default**: go back to it after emotional lines. |
| `excited` | happy, hyped, "awesome!", "let's go!", good news |
| `smug` | proud, teasing, "of course", "I told you", "too easy" |
| `flattered` | thanked or complimented, shy-happy, "aww, thanks" |
| `kawaii` | something cute or sweet, playful innocence |
| `gigachad` | confident flex, "legend", "absolute unit", cool and unbothered |
| `thinking` | wondering, considering, rhetorical questions, "hmm" |
| `awkward` | embarrassed, "oops", "um…", apologising, nervous laugh |
| `awkward_stare` | deadpan silence, "…anyway", "okay then", a joke that fell flat |
| `eyeroll` | sarcasm, "yeah, right", "sure, totally" |
| `grumpy` | mildly annoyed, "ugh", "again?", "come on" |
| `disappointed` | let down, "unfortunately", "it didn't work", sad but calm |
| `angry` | really mad, "I hate this", "this is ridiculous", shouting |
| `crying` | very sad or emotional, tragic news, over-the-top sobbing |
| `shocked` | surprise, "wait, what?!", "no way", "oh my god" |
| `scared` | fear, danger, "run!", "this is terrifying" |
| `creepy` | evil plan, sinister giggle, "hehehe", spooky |
| `sleepy` | tired, bored, "it's 3 a.m.", yawning |

The special meme face `gigachad_meme` exists. Use it **at most once per video**, only for a huge "chad" punchline.

**Cartoon moments (v1.7):** `grossup`, `eyepop`, `rage`, `melt`, `squash`, `hearts`, `crack`, `soul`. Each is a short (about 1.5 s) off-model cartoon gag: no lip-sync while it plays, then the previous face comes back automatically. **Do not use them unless the user asks for them.** The user normally places them by hand in After Effects. If asked, use at most one or two per video, only on a big punchline, e.g. `[face=crack]` for a devastating reveal, `[face=melt]` for "I give up", `[face=hearts]` for love, `[face=squash]` for "that hit hard", `[face=soul]` for "I'm dead", `[face=rage]` for fury, `[face=eyepop]` for an extreme shock, `[face=grossup]` for disgust.

## 5. Hands (`hand=`)

| name | use when… |
|---|---|
| `crossed` | arms crossed. The **base pose**: calm talking, listening, waiting. |
| `relaxed` | arms down, relaxed. A calmer alternative to crossed. |
| `explain` | explaining, listing steps, "so basically", "because", "first…" |
| `wave` | hello / welcome / goodbye / see you |
| `point_cam` | talking to the viewer: "you", "subscribe", "let me know", "your turn" |
| `point_side` | showing something: "look at this", "over here", "link below" |
| `chin` | hand on chin. Thinking, wondering, "hmm" (goes with `face=thinking`). |
| `shrug` | "I don't know", "who knows", "whatever", unsure |
| `thumbs_up` | approval: "nice", "great", "I recommend it", "good job" |
| `facepalm` | a stupid mistake, "why would they do that", cringe |
| `head_scratch` | confused: "this makes no sense", "weird", "huh?" |
| `both_up` | celebration or big surprise: "we did it!", "wow!", "finally!" |
| `point_left` | pointing to the other side of the screen: "on the left", "earlier", "the old one" |
| `point_up` | "up there", an important tip, "rule number one" |
| `point_down` | "down below", "in the description", "link below" |
| `think` | one hand on the chin, other arm across: deeper thinking, "let me think…" |
| `count` | counting or listing: "three reasons", "number one", "first, second" |
| `stop` | "stop!", "wait", "hold on", "not so fast" |
| `fist_pump` | a win: "yes!", "nailed it", "boom", "let's gooo" |
| `hips` | hands on hips: "seriously?", "excuse me", mildly annoyed, waiting |
| `come_here` | "come here", "follow me", "join me" |
| `present_both` | presenting something big: "ladies and gentlemen", "introducing", "behold" |
| `shh` | finger on the lips: a secret, "don't tell anyone", "keep it down" |
| `point_self` | "me", "I personally", "about myself" |

## 6. Pace and taste (important)

The user wants a **medium** pace, and changes must never look jittery.

- **Faces:** at most one face change per sentence. Change only when the feeling really changes. After an emotional line, go back to `normal` (or keep the emotion if the next line has the same feeling).
- **Hands:** a gesture must last **at least ~1.5 seconds (about 4–5 spoken words)**. Do not change the hands every sentence. After a gesture, return to `crossed` (or `explain` during long explanations).
- On average, aim for about **one change every one or two sentences**. Short reactions ("Wait, what?") may get their own face.
- Match face and hand: `thinking` + `chin`, `excited` + `both_up` or `thumbs_up`, `disappointed` + `facepalm`, `awkward` + `shrug`, `thinking` + `head_scratch`.
- Prefer the clearly fitting option over a funny one. The mascot is expressive but stays on-model and readable.
- Never put two codes for the same thing in a row without spoken words between them.

## 7. Example

**Input:**

```
Hey guys, welcome back to the channel! Today we're looking at the worst update this game has ever had. So, first things first. They removed the map. Why would anyone do that? Honestly, I don't know. But look at this! The new boss is actually amazing. Let me know in the comments what you think. Thanks for watching, see you next time!
```

**Output:**

```
[face=excited hand=wave] Hey guys, welcome back to the channel! [face=grumpy hand=crossed] Today we're looking at the worst update this game has ever had. [face=normal hand=explain] So, first things first. They removed the map. [face=disappointed hand=facepalm] Why would anyone do that? [face=awkward hand=shrug] Honestly, I don't know. [face=excited hand=point_side] But look at this! The new boss is actually [hand=both_up] amazing. [face=normal hand=point_cam] Let me know in the comments what you think. [face=flattered hand=wave] Thanks for watching, see you next time!
```

## 8. Check before you answer

1. Every spoken word is still there, unchanged and in the same order.
2. The first code sets both `face=` and `hand=`.
3. Only names from the two tables are used, in lowercase, and only the allowed keys.
4. No hand gesture is shorter than ~4 words; no jittery back-and-forth.
5. There are no timestamps and no `fx=` codes.
6. The answer is one plain-text block that the user can save as a `.txt` file.
