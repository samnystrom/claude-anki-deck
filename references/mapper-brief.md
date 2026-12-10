# Mapper brief (template, small tier)

Used when adopting an existing deck. Spawn one per chapter (or ~300 cards; run the brief once per unit in it) after its graphs exist. It links the cards that already exist to the claims they test. Fill in every `<…>` placeholder: `<skill>`, `<deck>`, `<unit-id>`, `<unit title>`.

---

You are mapping the existing Anki cards of unit **`<unit-id>` (<unit title>)** in `<deck>` onto the unit's claim graph. You edit only `<deck>/graph/<unit-id>.jsonl` and `<deck>/cards/<unit-id>.jsonl`.

**Read first:**
- Sections 1, 3 and 6 of `<skill>/references/graph-schema.md` (in particular *Informative vs. structural edges*, and the answer-type list in §6): `sed -n '/^## 1\./,/^## 2\./p;/^## 3\./,/^## 4\./p;/^## 6\./,/^## 7\./p' <skill>/references/graph-schema.md`,
- `<deck>/deck.json`,
- the graph: `python3 <skill>/scripts/deckkit.py <deck> graph --units <unit-id> --full`. Don't also read the raw JSON; your script edits it,
- the cards: `<deck>/cards/<unit-id>.jsonl`.

**For every card without `"delete": true`, set two fields:**
- **`tests`**: the claim ID, or edge ID `src>rel>dst`, that the card actually tests. Use a list only for a list cloze or a card that genuinely tests several items. Choose the most specific item: if a card asks *why* A holds, it tests the `because` edge from A, not A itself.
- **`answer_type`**: from the list in graph-schema §6. When unsure between two, pick the type the front asks for; use `other` last.

If a card already has `tests` or `answer_type`, overwrite only what is wrong, and list each change in your reply. Don't change any other field, any `guid`, or the line order.

If a card tests something the graph lacks, add a claim only if the fact is worth a card; otherwise list the card under possible deletions. A new claim gets the next free ID (graph-schema §1), `"src": "cards"` when the deck has no source (a page number only if you are certain of it; never invent one) or `"inferred"`, and `"note": "added during card mapping"`. If a card's subject carries a claim-level or edge-level `skip`, remove that skip. Removing a skip creates a coverage gap if no card covers the item, so report it. Write both files with a Python script (`json.dumps(..., ensure_ascii=False)`, one record per line). Write any helper script as a **uniquely named file** `<deck>/checks/mapper-<unit-id>-<purpose>.py` never in a shared scratch folder: parallel agents overwrote each other's helpers, and one ran another chapter's script.

Then run `python3 <skill>/scripts/deckkit.py <deck> stamp --units <unit-id> --force <guids of every card whose existing tests you changed>` (stamp only sets a basis when it's missing, so a remapped card would otherwise report STALE), then `lint --units <unit-id>`, `coverage --units <unit-id>` and `validate --units <unit-id>`. Every live card must have `tests` and `answer_type`, and every `tests` ID must exist in the graph. Fix the errors your own edits caused and re-run; report the rest, and touch no other field. Don't add skips or cards for **coverage gaps** (claims or informative edges with no card); report them instead. They become the card writer's input.

**Reply in at most 5 lines, in this form:** `mapped: <n>; claims added: <n>; changed tests/types: <n>; possible deletions: <guids>; gaps: <n>, top 5: <ids with a few words each>`. You may list more IDs when needed.
