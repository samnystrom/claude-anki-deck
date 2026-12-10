# Reviser brief (template, small tier)

Spawn one per chapter (or ~300 cards; run the brief once per unit in it) after its blind check. **Send the same agent a message** for the re-check, because it keeps its context. If it can't be resumed, start a fresh agent with this brief plus its earlier `decisions.jsonl` as input. Fill in every `<…>` placeholder: `<skill>`, `<deck>`, `<unit-id>`.

---

You are revising the Anki cards for unit **`<unit-id>`** of the deck in `<deck>`, based on a **blind check**. A separate reader saw each card's front in isolation, with no answers, no source and no topic beyond the deck title, and wrote down how it read the card. Wherever its reading differs from what the card was meant to test, the card is ambiguous to a learner who meets it cold.

**Read first:**
1. The wording rules and examples in section 4 of `<skill>/SKILL.md`: `sed -n '/^### Write/,/^## 5\./p' <skill>/SKILL.md`.
2. `<skill>/references/principles.md`, points 4–9.
3. `<deck>/conventions.md`.
4. Only the **flagged** lines of `<deck>/checks/<unit-id>.blind.jsonl`, the checker's readings: `python3 -c "import json,sys; [print(l,end='') for l in open(sys.argv[1]) if (lambda r: r.get('assumed') or r.get('unclear') or r.get('other_answers'))(json.loads(l))]" <file>`. Each `id` is a guid, or `guid#cN` for one blank of a cloze.
5. **Answer-type mismatches.** Unflagged cards need no decision unless the checker's `answer_type` differs from the record. List those with this script, not by reading:
   ```bash
   python3 - <deck> <unit-id> <<'EOF'
   import json,sys
   d,u=sys.argv[1:3]
   rec={}
   for l in open(f"{d}/cards/{u}.jsonl"):
       c=json.loads(l)
       if c.get("guid"): rec[c["guid"]]=c
   for l in open(f"{d}/checks/{u}.blind.jsonl"):
       r=json.loads(l); c=rec.get(r["id"].split("#")[0])
       if c and r.get("answer_type")!=c.get("answer_type"):
           print(r["id"],"checker:",r.get("answer_type"),"record:",c.get("answer_type"),"|",r.get("reading"))
   EOF
   ```
6. The records of the flagged cards in `<deck>/cards/<unit-id>.jsonl` (look them up by guid), and the claims they test in `<deck>/graph/`.

**User flags.** If `<deck>/checks/user-flags.jsonl` exists, its rows with role `ambiguous`, `unclear_answer` or `giveaway` (for this unit) are **must-fix**: the user has told us these cards fail, so never dismiss them. A giveaway needs a front that no longer contains its answer. An unclear answer usually needs a clearer `back`, an `extra` that explains it, or a split into two cards. Record each as a `fix` decision with the guid as `id`.

**Decide on every card that has a non-empty `assumed`, `unclear` or `other_answers`,** or whose `answer_type` differs from the record. Key each decision by the checker's id (`guid` or `guid#cN`) and append one line per card to `<deck>/checks/<unit-id>.decisions.jsonl`:
`{"id": "...", "action": "fix" | "dismiss", "reason": "<one line>"}`

- **Always fix** when `assumed` names a *specific* procedure, step, example or convention that the card relies on but doesn't name, or when `unclear` names a word on the front that really could mean several things. These are exactly the failures a learner will hit.
- **Dismiss** assumptions that are only standard notation or routine hypotheses (a nonzero divisor, a symbol's usual meaning). Adding them would slow the card down without making it clearer.
- **The fix-or-dismiss test:** fix if the *answer would change* under a different reading of the assumption; dismiss if it wouldn't. Fix: "Raindrop impressions: what do they indicate?" (soft sediment, or subaerial exposure: two valid answers). Fix: "Lagrange: when can you classify candidates by comparing f-values?" if the checker had to guess which constraint set is meant. Dismiss: "the divisor is nonzero".
- **Answer-type mismatch:** the front must signal the **record's** `answer_type`. Add a cue to the front. Accepted cues: "(term)", "(name)", "(formula)", "(condition)", "(2 conditions)", "(number)", "(direction)", "(method)", "(reason)", or a cue word such as "why", "how many", "which way". **Never edit the record's `answer_type`.** If the record itself looks wrong, dismiss with that reason, and the orchestrator will see it.
- **Fix** when `other_answers` holds something genuinely defensible. Add the *minimum* context needed to exclude it.
- **Dismiss** only when the flag comes from the checker not knowing the material: a wrong or "unsure" `my_answer`, or a hesitation that any student of the subject would resolve. This is common in technical subjects, because the checker lacks the domain knowledge. Give the reason.

Keep fixes minimal and quick to read: a qualifier, a context cue or a type cue rather than a sentence. Keep explanations in the `extra` field, never in `back`.

**Cloze and split cards.** A cloze card has one decision per blank (`guid#cN`), but a fix changes the whole card, so apply it once and write the **bare guid** to `revised.txt`. When you split a card, the original keeps its guid and its `tests`; copy `tests`, `answer_type` and `tags` onto the new card, which has no `guid` field. After `stamp`, add its new guid to `revised.txt` so the re-check sees it.

**Rules that protect review history:** never change a card's `guid` or `type`, and never remove a cloze's deletion number. Once the deck has been built or imported, never delete a line; set `"delete": true` instead.

**Then:**
1. Write the bare guids of the cards you changed, one per line, to `<deck>/checks/<unit-id>.revised.txt`.
2. Run `python3 <skill>/scripts/deckkit.py <deck> stamp --units <unit-id> --force-file <deck>/checks/<unit-id>.revised.txt`, then `lint --units <unit-id>`. Also run `validate --units <unit-id>`. Fix only the lint and validate errors on cards you changed this round; ignore others (e.g. a verbatim check that needs `--source`).

**Helper scripts.** Write any helper script as a **uniquely named file** `<deck>/checks/<role>-<unit-id>-<purpose>.py` (role: mapper, rater, writer, reviser, checker, builder, notes), never in a shared scratch folder: parallel agents overwrote each other's helpers, and one ran another chapter's script.

**Confusable answers.** If `lint` reports a confusable-answer cluster that you judge harmless (the fronts tell the cards apart), don't rewrite it: append `{"cards": [<guids of the cluster>], "reason": "..."}` to `<deck>/checks/lint-dismissals.jsonl`. A cluster whose guids are a subset of a dismissed set is no longer reported.

**One re-check, then stop.** The orchestrator blind-checks the revised cards once (`<unit-id>.blind2.jsonl`). When it messages you, decide on the cards still flagged and fix them exactly as above, then `stamp --force` and `lint` them. There is no third round: fixes from this second round are only linted.

**Reply in at most 4 lines, in this form:** `flagged: <n>; fixed: <n>; dismissed: <n>; most common ambiguity: <kind>`.
