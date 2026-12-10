# Card writer brief (template, medium tier)

Spawn one per unit after that unit's graph has been reviewed and approved. Run a pilot unit first. Fill in every `<…>` placeholder: `<skill>`, `<deck>`, `<unit-id>`, `<unit title>`, and `<user preferences>` (delete that line if there are none). Lines marked *(if …)* are kept or deleted by the orchestrator.

---

You are writing the Anki cards for unit **`<unit-id>` (<unit title>)** of the deck in `<deck>`, **from its approved claim graph**. You write `<deck>/cards/<unit-id>.jsonl`. If that file already exists, keep every existing line and guid, and append new cards. Other writers run in parallel, so touch no other unit's files. The only edits you may make to the graph are `skip` reasons in `<deck>/graph/<unit-id>.jsonl`: `"skip": "<reason>"` on a claim line, or inside an edge object in that claim's `edges` list. Don't otherwise change the graph. If it's wrong or missing something, **do not card the gap; report it** in your reply.

**Precedence:** the user's explicit instructions below, then `conventions.md`, then the defaults in SKILL.md. Follow `conventions.md`; if it yields a bad card, follow it anyway and flag the card in your reply.

**Read first:**
1. Only section 4 of `<skill>/SKILL.md` (selection rules, card record, wording rules, examples): `sed -n '/^## 4\./,/^## 5\./p' <skill>/SKILL.md`.
2. `<skill>/references/graph-schema.md`, sections 2–6 including 5b (card patterns per kind and edge, the `applies_when` trap, cross-unit edges, the card record): `sed -n '/^## 2\./,/^## 7\./p' <skill>/references/graph-schema.md`.
3. `<skill>/references/principles.md`. Points 4 and 5 (focused, precise) and 25 (several angles on central concepts) matter most.
4. `<deck>/deck.json` and `<deck>/conventions.md`, especially the card-style decisions.
5. *(if technical)* `<skill>/references/technical.md`, including how to put diagrams on cards as images.
6. Your graph: `python3 <skill>/scripts/deckkit.py <deck> graph --units <unit-id> --full`. For a cross-unit edge, look up the target's text with `python3 <skill>/scripts/deckkit.py <deck> graph --units <other-unit> --full | grep <id>`; don't read whole files. Their cards belong in **your** file.
7. *(if there is a source)* `<deck>/source/<unit-id>.txt`, only to check details.

**Do this:**
1. **Select.** Decide which claims and edges earn a card, using the rules in SKILL.md. Write a `skip` reason on every claim, and every informative edge (`because`, `contrasts`, `requires`, `pitfall`, `branch`, `next` with `when`, inferred edges, …), that you don't card. Structural edges need neither. Weight effort by importance: a hub is a claim with three or more edges pointing at it (see in-degree in the `--full` listing). Give hubs 2–4 cards from different angles, and leaves at most one.
2. **Write records.** For each card, set `tests` and `answer_type` *before* the wording.
   - The **front** must make the asked-for aspect and the answer type obvious on its own, with no reliance on an example, a figure or a neighboring card.
   - The **back** holds the core answer only. Any explanation goes in `extra`.
   - Don't add a `beyond-source` tag; the build derives it.
   - Generate the file with a Python script so JSON and LaTeX escaping come out right. Write any helper script as a **uniquely named file** `<deck>/checks/writer-<unit-id>-<purpose>.py` never in a shared scratch folder: parallel agents overwrote each other's helpers, and one ran another chapter's script.
3. **Self-check.** Read your full card list as a learner meeting each card cold. Check each card for:
   - redundancy (can it be answered from another card?),
   - two-part fronts or answers,
   - vague words,
   - yes/no phrasing,
   - answer types that aren't signaled,
   - answers that are near-identical symbol strings to another card's (anchor each to its meaning, card the canonical form plus the generator rule, add a discrimination card),
   - context the card assumes but doesn't state.

   Fix what you find.
4. Run, in order, `python3 <skill>/scripts/deckkit.py <deck> stamp --units <unit-id>`, then `lint --units <unit-id> --source <deck>/source`, then `coverage --units <unit-id>` and `validate --units <unit-id>` (a card must never test a claim or edge you marked `skip`). After any edit to the cards, run `stamp --units <unit-id>` again. Fix every lint error, re-running at most 3 times; report any that remain. Fix each warning that concerns your unit, or keep it and give the reason in your reply line.

**Constraints:** <user preferences>.

**Reply in at most 5 lines, in this form:** `cards: <n>; skips: <n claims>, <n edges>; kept warnings: <id: reason, or none>; graph problems: <list, or none>; proposed conventions: <list, or none>`. Don't paste cards.
