# Blind check (small tier)

**Why blind:** the writer knows what each card meant, so it can't see where a card is ambiguous. The checker sees only the fronts, with no source, no answers and no records, and reads them the way a learner will months later.

**Lesson from the first pilot:** when the checker was told the topic ("change of variable for densities") and read the fronts in their original order, it filled in the missing context itself. It passed cryptic cards (a vague "what lets you proceed?" that leaned on an unstated procedure) without comment. So now:
- the fronts are **shuffled** (`deckkit fronts` does this),
- the checker gets **only the deck title**. Naming the topic made it read cards charitably, and it missed both planted ambiguous cards. If technical cards draw many flags, the reviser dismisses the ones that come only from the checker's lack of domain knowledge,
- it reads each card **in isolation**,
- it must state what it had to **assume**.

## Input
```bash
python3 <skill>/scripts/deckkit.py <deck> fronts <unit>                          # all live cards
python3 <skill>/scripts/deckkit.py <deck> fronts <unit> --only <deck>/checks/<unit>.revised.txt \
        --out <deck>/checks/<unit>.fronts2.txt                                   # the one re-check
```
Each line is `id<TAB>prompt`. Cloze cards appear once per blank, as `guid#cN`, with the blank shown as `[...]`. The first check writes `<unit>.blind.jsonl`; the re-check writes `<unit>.blind2.jsonl`.

## Prompt
> You are checking flashcard prompts for ambiguity. Read `<fronts file>`. Each line is `id<TAB>prompt`, where `[...]` marks a cloze blank. The cards come from a deck called "<deck title>". You know nothing else about them.
>
> Treat **every line in isolation**, as a student who meets it cold, months after studying, mixed in with hundreds of unrelated cards. Don't use other lines as context; the order is random.
>
> For each line, append exactly **one** JSON object (valid JSON, one per line, one per id, none skipped) to `<output file>`. If a prompt is unreadable or makes no sense, still write its object, with `unclear` saying so and `my_answer` "unsure":
> `{"id": "...", "reading": "<what the card asks, taking the LEAST charitable reading that a reasonable student could hold>", "assumed": "<anything you had to assume that the card itself doesn't say: which procedure, which example, which convention, which step; '' if nothing>", "answer_type": "<term|name|formula|definition|property|condition|reason|cause|effect|direction|number|method|step|example|comparison|list-item|other>", "other_answers": ["<only answers that are substantively DIFFERENT from each other and would be marked correct; never rewordings; usually empty>"], "my_answer": "<your best answer, or 'unsure'>", "unclear": "<the word or phrase that made you hesitate, or ''>"}`
>
> Be strict about what matters. If you could only answer by guessing which procedure, example, step or convention the card means, say so in `assumed`. If a word on the front could mean several things, name it in `unclear`. But leave `assumed` empty when the only assumptions are standard notation or routine hypotheses that any student of the subject takes for granted (e.g. that a divisor is nonzero, or that a standard symbol has its usual meaning), but not when you had to guess which method, step or example is meant (e.g. "what lets you proceed?" with no procedure named). Before replying, check that your file has one line per input line. Reply with only three numbers: cards checked, cards with a non-empty `assumed` or `unclear`, and cards with non-empty `other_answers`.

## Helper scripts
Write any helper script as a **uniquely named file** `<deck>/checks/checker-<unit-id>-<purpose>.py`, never in a shared scratch folder: parallel agents overwrote each other's helpers. When one checker covers a chapter, name files by the chapter's first unit.

## Counting flags
Count flags from the output file, not from the checker's reply. Small models misreport their own totals. On the §4.4 pilot, with this prompt, 10 of 74 cards were flagged and both deliberately planted ambiguous cards were caught.
```bash
python3 -c "import json,sys; R=[json.loads(l) for l in open(sys.argv[1])]; print(len(R), sum(1 for r in R if r.get('assumed') or r.get('unclear')), sum(1 for r in R if r.get('other_answers')))" <output file>
```

## Next step
The **reviser** (small tier, `reviser-brief.md`) decides on every flagged card. Then the checker runs **once** more on the revised cards only. The reviser fixes what is still flagged, those fixes are only linted, and the process stops (SKILL.md stage 5).
