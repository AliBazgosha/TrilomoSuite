# 06: VoxCPM2 voice chunks (1.4.8)

The creator voices everything with **VoxCPM2** (OpenBMB; 2B parameters, 48 kHz, tokenizer-free diffusion-autoregressive TTS).
Since 1.4.8 Trilomo renders with **ultimate cloning**: the creator's own 7–14 s clip plus its exact transcript is the prompt, so the
model copies the creator's real rhythm, micro pauses and breathing. Inside a paragraph the **tail of the previous chunk** becomes the
prompt, so the read flows like one take. **The delivery comes from the recording, not from instructions.**

## Target delivery
- **Calm, conversational documentary narrator talking to one friend.** Natural human pace, **160–170 words per minute**.
- **Not slow, not dragged, not theatrical, not robotic.** Humour comes from the words and the timing (pauses), never from acting.
- Lumo: small, bright, curious, gentle. **Never exaggerated.** Natural pace.
- The single harsh line (at most one per script) is played **very mildly**: `a little irritated, quick, not shouting`.

## What we know about the model
- **Ultimate cloning** (`prompt_wav_path` + exact `prompt_text`, plus the same clip as `reference_wav_path`) keeps timbre, rhythm and
  breaths best. It **ignores parenthesis instructions**, which is what we want for normal lines.
- **Controllable cloning** (reference only + `(instruction)` at the start of the text) is used **only for the harsh line**.
- **Parentheses are special** (they mean "instruction"). Never put parentheses in spoken text. Use an em dash — like this — instead.
- **Punctuation is the only prosody control:** period = clear stop, comma = short pause, em dash = a beat, ellipsis = trailing off,
  question mark = rising end. No bracket sound tags like [laugh]. No ALL CAPS shouting.
- **Very short inputs (under ~1 s) sound weak**; long inputs (over ~45 s) drift. → **8–15 s chunks** of one speaker.
- `cfg_value`: 2.0 normal, **1.8** for long chunks (more natural), 2.2 for the harsh line. Higher = stiffer and more artifacts.
- `inference_timesteps`: **22** for finals (cleaner sibilants). 10 only for quick drafts.
- `retry_badcase=True` stays on. `normalize=False`: Trilomo writes numbers as words itself.

## Chunking rules (what the script → chunks step must output)
1. **One chunk = one speaker.** Group consecutive sentences of the same speaker that belong together (same paragraph), about
   **8–15 seconds** (20–40 words). The old "one emotion per chunk, ≤180 characters" rule is gone — longer context sounds more human.
2. **Instruction:** leave it **empty** for normal narrator and Lumo lines. Only the harsh line gets
   `(a little irritated, quick, not shouting)`.
3. **Cut-off insults:**
   - End the chunk text **before** the bad word, on a clean consonant: `"Get out of the frame, you dumb"`.
   - `note: "hard cut"`, `pause_after_ms: 0`. The calm pivot ("…as we were saying.") is a **separate** chunk with no instruction.
4. **Pauses** (`pause_after_ms`; Trilomo fills them with the creator's room tone, never digital silence):

   | where | pause |
   |---|---|
   | between sentences inside one chunk | (the model does it) |
   | next sentence of the same paragraph, new chunk | 150–250 ms |
   | new paragraph / new idea | 300–400 ms |
   | the beat before a punchline | 450–600 ms |
   | interruptions, hard cuts | 0 ms |
   | speaker change | 200–300 ms |
5. **Numbers and names:** numbers as spoken words in `text` ("fifty-five feet", "zero point three seconds"). Pronunciation hints for
   hard names go in `say`; keep the real spelling in `text` unless the model gets it wrong twice.
6. **Takes:** Trilomo makes **3 takes** of every chunk and picks the best automatically (Whisper word check, speaking rate, pitch
   movement, voice similarity, Gemini listening). The `takes` field is only a minimum.
7. **Never** put emotion words or stage directions into the spoken text.

## Example
```json
[
 {"i":1,"speaker":"narrator","instruction":"","text":"How long would you last in every prehistoric ocean? Let's find out, starting five hundred million years ago.","takes":3,"cfg":2.0,"pause_after_ms":300},
 {"i":2,"speaker":"lumo","instruction":"","text":"I've been in four extinctions.","takes":3,"cfg":2.0,"pause_after_ms":250},
 {"i":3,"speaker":"narrator","instruction":"(a little irritated, quick, not shouting)","text":"Nobody asked. Out of the frame, you dumb","takes":3,"cfg":2.2,"pause_after_ms":0,"note":"hard cut"},
 {"i":4,"speaker":"narrator","instruction":"","text":"As we were saying. The water is warm, the air is thin, and something with teeth is coming.","takes":3,"cfg":2.0,"pause_after_ms":500}
]
```

## Recording the voice (once; Settings → 🎙 صدای من)
- **2–3 minutes** of relaxed, conversational reading (Trilomo shows a text to read), **plus 10 s of silence at the start** = room tone.
- Read like you talk to a friend — the clip Trilomo cuts from it decides how every Short will sound.
- Phone mic in a quiet, soft room (a closet full of clothes works). No music, no reverb, no fan.
- Trilomo cuts the best 7–14 s clip, writes its exact transcript, keeps the room tone and a few of your quiet breaths, and measures
  your natural pace.
- Post (automatic): HPF 80 Hz, de-ess, light EQ, compressor, voice at **−16 LUFS**, true peak −1.5 dB, 48 kHz / 24-bit.
