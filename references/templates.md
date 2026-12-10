# Templates

## deck.json
```json
{
  "title": "Probability (Pitman)",
  "units": {
    "s4.4": "Ch4 Continuous Distributions::4.4 Change of Variable"
  },
  "source": "Jim Pitman, Probability (1993). PDF: /path/to/book.pdf (scan). Printed page = PDF page - 9.",
  "unit_pages": {"s4.4": "PDF 311-318 (printed 302-309); exercises out of scope"},
  "background": "What the learner already knows (skipped as known).",
  "mode": "review | first learning",
  "purpose": "exam | understanding | both",
  "preferences": "No cards about specific worked examples; named results from examples are facts. Exercises out of scope.",
  "models": {"large": "opus", "medium": "sonnet", "small": "haiku"}
}
```
- `flags` (optional) maps Anki flag numbers (1 red, 2 orange, 3 green, 4 blue, 5 pink, 6 turquoise, 7 purple) to the user's meaning, e.g. `{"1": "low_value", "2": "ambiguous", "4": "unclear_answer"}`. Roles: `low_value`, `high_value`, `ambiguous`, `unclear_answer`, `giveaway` (the prompt gives the answer away). Default when absent: `{"1": "low_value", "3": "high_value"}`. `frontier.py calibrate` uses only the value roles; `frontier.py flags` lists the flagged cards by role into `checks/user-flags.jsonl`.
- `units` maps a unit ID to its subdeck path **below** the title. The build creates `<title>::<path>`.
- Units are built in the order listed.

## conventions.md
```markdown
# Conventions: <deck title>

## Source and pages
- Source: <path>; <scan / digital>; printed page = PDF page <±offset>.
- Markers `=== [PAGE n] ===` and claim `src` use PDF page numbers: `"p<n>"`, optionally with a label, e.g. `"p313 box: One-to-one change of variable"`.
- Render pages with: `mutool draw -q -r 110 -o <deck>/source/img/p<N>.png <pdf> <N>`.

## Units
- ID style: `<e.g. s4.4>`. Claim IDs `<unit>.c<n>`. Subdeck path: `<e.g. Ch<k> <chapter title>::<k.m> <section title>>`.

## Scope (user decisions)
- Background / mode / purpose: <…>
- Worked examples: <default: card the general procedure, not the example; named or reusable results are facts>.
- Exercises: <default: out of scope>.
- Inferred standard: inferred = not accessible from the source alone, or takes real effort to derive. Trivially implied items cite the page.

## Notation
- <symbols, names of distributions or objects, how variables and functions are written; follow the source>

## Card style
- Core answer in `back`; any explanation in `extra`.
- One retrieval target per front; cue unusual answer types.
- <decisions from the pilot review, each with a short example>
```
