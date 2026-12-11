# Blind check (small tier)

The writer knows what each card meant, so it can't see its own ambiguity. The checker sees only the fronts: no source, no answers, no records, and nothing about the topic but the deck title (when told the topic, it read cards charitably and missed planted ambiguous cards). The fronts are **shuffled** (`deckkit fronts` does this), it reads each card **in isolation**, and it must state what it had to **assume**.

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
Write any helper script as a **uniquely named file** `<deck>/checks/checker-<unit-id>-<purpose>.py`, never in a shared scratch folder (parallel agents collide). When one checker covers a chapter, name files by the chapter's first unit.

## Counting flags
Count flags from the output file, not from the checker's reply: small models misreport their own totals.
```bash
python3 -c "import json,sys; R=[json.loads(l) for l in open(sys.argv[1])]; print(len(R), sum(1 for r in R if r.get('assumed') or r.get('unclear')), sum(1 for r in R if r.get('other_answers')))" <output file>
```
