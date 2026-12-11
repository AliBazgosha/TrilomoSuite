# 06: VoxCPM2 voice chunks

The creator voices everything with **VoxCPM2** (OpenBMB; 2B parameters, 48 kHz, tokenizer-free diffusion-autoregressive TTS) in **controllable cloning** mode:
- `reference_wav_path` sets **who** speaks (the timbre);
- a **control instruction in parentheses at the very start of the text** sets **how** they speak.

## What we know about the model (official docs and user reports)
- **Instruction syntax:** `"(dry, deadpan, slow) You are a sardine."`. English instructions work. Describe tone, pace, energy, pitch and texture in natural words.
- **Hi-Fi / Ultimate cloning** (prompt audio plus its transcript) **ignores the instruction**. So we use reference-only cloning, which keeps style control.
- **Punctuation is prosody:** a period gives a clear stop, a comma a short pause, an ellipsis "…" hesitation or a trailing effect, and a question mark a rising end.
- **Long or highly expressive inputs can get unstable** (ringing, drift). The timbre can vary slightly between runs. → **Short chunks, one emotion each, and 1–3 takes for expressive lines.**
- **`cfg_value`** (default 2.0, range 1.0–3.0):
  - higher follows the instruction and text more strictly, but risks artifacts;
  - **1.5–1.6** if the output gets noisy or buzzy.
- **`inference_timesteps`:** 10 is the default; 4–30 is the useful range. Use **10 for drafts and 16–20 for finals**.
- **`retry_badcase=True`** (default) auto-retries outputs that are abnormally short or long.
- **`normalize=True`** expands numbers and dates, but can fail on odd names and model numbers. We pre-write tricky numbers as words.
- **No bracket sound tags** like [laugh] are documented. Don't use them. Put the emotion in the instruction, and add non-verbal sounds as SFX in the edit.
- **Consistency:** always reuse the **same reference clip** per character.

## Chunking rules
1. **One chunk = one speaker + one emotion.** Usually 1–2 sentences, **at most about 180 characters** (about 12 s).
2. **Narrator base instruction** (start every Narrator chunk with it, then add at most 3 delta words):
   `(dry deadpan documentary narrator, low energy, measured pace` + delta + `)`
   Deltas:
   - `slightly faster` / `slower`;
   - `irritated`, `snapping`, `through gritted teeth` (harsh moments);
   - `quietly, almost kind` (soft slips);
   - `flat, understated` (punchlines);
   - `ominous, low`.
3. **Lumo base instruction:** `(small eager creature voice, bright, innocent, slightly breathless` + delta + `)`.
   Deltas: `excited`, `proud`, `whispering`, `cheerful`, `confused`.
   - If Lumo uses the creator's own voice as reference: add `higher pitch`, and pitch-shift +3 to +4 semitones in post for a clear difference.
4. **Cut-off insults:**
   - End the chunk text **before** the bad word, on a clean consonant: `"Get out of the frame, you dumb"`.
   - Instruction: `snapping, last word cut short`.
   - Edit note: **hard cut at the end of the clip**, with 0 ms gap before the next chunk.
   - The calm pivot ("…as we were saying.") is a **separate** chunk with the narrator base instruction.
6. **Pauses** (`pause_after_ms`, for the editor or the assembly script):

   | where | pause |
   |---|---|
   | normal | 150–250 ms |
   | before a punchline (the deadpan beat) | 450–700 ms |
   | interruptions | 0 ms |
   | after the hook | 200 ms |
7. **Numbers and names:**
   - Write numbers as spoken words in `text` ("fifty-five feet", "three thousand BC", "zero point three seconds").
   - Put a pronunciation hint for hard names in `say` (for example `an-OM-uh-lo-CARE-iss`). Keep the real spelling in `text` unless the model mispronounces it twice; then use the respelling.
8. **Takes:**
   - `1` for neutral narration;
   - `2` for punchlines and Lumo;
   - `3` for harsh, cut-off or soft moments. VoxCPM varies between runs; pick the best take.
9. **`cfg`:**
   - 2.0 by default;
   - 2.3–2.5 for strong-style short lines (snapping, whispering);
   - 1.6 for any chunk longer than about 150 characters.
10. **Never** put the emotion words into the spoken text itself.

## Example
```json
[
 {"i":1,"speaker":"narrator","instruction":"(dry deadpan documentary narrator, low energy, measured pace)","text":"How long would you last in every prehistoric ocean?","takes":1,"cfg":2.0,"pause_after_ms":200},
 {"i":7,"speaker":"lumo","instruction":"(small eager creature voice, bright, innocent, slightly breathless, proud)","text":"I've been in four extinctions.","takes":2,"cfg":2.0,"pause_after_ms":150},
 {"i":8,"speaker":"narrator","instruction":"(dry deadpan documentary narrator, low energy, measured pace, snapping, last word cut short)","text":"Nobody asked. Out of the frame, you dumb","takes":3,"cfg":2.4,"pause_after_ms":0,"note":"hard cut at clip end"},
 {"i":9,"speaker":"narrator","instruction":"(dry deadpan documentary narrator, low energy, measured pace, flat, understated)","text":"As we were saying.","takes":2,"cfg":2.0,"pause_after_ms":250}
]
```

## Recording the references (once per character)
- **Clip:** 10–20 s, clean, one consistent emotion that matches the base instruction (deadpan for the Narrator, bright for Lumo).
- **Room:** phone mic in a quiet, soft room (a closet full of clothes works). No music, no reverb.
- **Denoiser:** use `load_denoiser=True` only if the reference is noisy.
- **Post:** loudness-normalize the final mix to about −14 LUFS for YouTube.
