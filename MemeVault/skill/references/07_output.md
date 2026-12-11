# 07: Output format

When asked for a script, output these sections in this order.
The app's JSON uses the same field names, shown in brackets.

1. **TITLE OPTIONS** [`title_options`]: 3 titles, each under 50 characters (aim for 30–45, no hashtags, no clones of existing titles).
2. **FORMAT** [`format_id`]: F1, F2, F3 or F4 (or LONG), and the category.
3. **SCRIPT** [`script`]: the full narration. Non-narrator lines are prefixed `LUMO:`. No stage directions, no citations.
4. **BEATS** [`beats`]: a table of `line | speaker | caption (ONE bold word) | visual (realistic scene; real face, only cartoon eyes/brows/mouth)`.
5. **LUMO CAMEOS** [`lumo_cameos`]: for each cameo, `beat no. | excuse id | narrator tone (harsh/cold/ignore/soft) | what happens`.
6. **VOXCPM2 CHUNKS** [`vox`]: `i | speaker | instruction | text | takes | cfg | pause_after_ms | note`.
7. **FACT CHECK** [`claims`]: for each claim, the source id and the verbatim quote. Then **UNVERIFIED** [`unverified`].
8. **SOURCES** [`sources`]: id, title, URL.
9. **YOUTUBE**:
   - description [`description`]: 2 hook lines, a "Sources:" list, and "Some scenes are AI-generated.";
   - tags [`tags`];
   - pinned comment in the Narrator's voice [`pinned_comment`].
10. **PRONUNCIATION** [`pronunciations`]: word → respelling.
11. **NOTES FOR THE CREATOR** [`notes_fa`], in Persian: rhythm and where the punchline is.
12. **STATE UPDATE** [`lumo_canon`, `planned_done`]: paste-back block:
```
STATE UPDATE
episode: <next number from STATE.md>
format: F1|F2|F3|LONG · category: <id> · topic: <one line>
lumo_excuses: <ids used>
lumo_canon: <new facts about Lumo/Narrator established in this episode, or "none">
planned_done: <ids of planned events this episode delivered, or "none">
```
