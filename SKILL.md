---
name: anki-deck
description: Build, extend, or revise high-quality Anki / spaced-repetition flashcard decks from any source (textbook chapters, lecture slides, papers, articles, notes) using Andy Matuschak's prompt-writing principles, a persistent claim graph, parallel writer subagents, a blind ambiguity check, and bundled lint/coverage/build scripts that produce an importable .apkg while preserving review history. Use this whenever the user wants flashcards, Anki cards, SRS or spaced-repetition prompts, wants to turn reading or lecture material into review cards, or wants to fix, shorten, re-tag, or extend an existing deck — even if they never say "Anki".
---

# Anki decks from any source

Turn source material into cards that are **focused**, **precise** and quick to review, and keep the deck maintainable afterwards.

## Tell the user the plan first
Before starting, show the user a short description of the process, adapted to their request. For example:

> Here's how I'll build your deck:
> 1. A few setup questions: the source, what you already know, exam or understanding, scope, where to keep the deck folder, and which models to use.
> 2. Cheaper agents turn each section into notes, then into a graph of atomic facts, procedures and connections. **You see a summary of each graph before any cards are written.**
> 3. Cards are written from the graph. One section comes first, so **you can check the style** before the rest.
> 4. A separate agent sees only each card's question, to catch ambiguity, and flagged cards are fixed.
> 5. Scripts check everything and build an `.apkg`. Re-importing it updates cards in place, so review history is never lost.
> 6. Optionally, after you've reviewed a sample, I chart value against review time so **you decide which cards to keep active**.
>
> You'll be asked to weigh in at setup, the graph review, the sample cards, and the tier boundaries.

For an existing deck, say that it is first synced from Anki and mapped onto a graph, then checked, fixed and gap-filled, with review history preserved.

**Precedence.** The user's latest explicit instruction wins, then `conventions.md` (the user's earlier decisions), then the defaults in this file.

## Why this is a pipeline, not one prompt

When an LLM writes cards in one pass, it reproduces the flashcards it was trained on, and most of those are bad. Three failures recur:

- **Ambiguity.** It's unclear what is being asked, or what *kind* of answer is wanted. In a deck where most answers are formulas, a card that wants a term needs a "(term)" cue, or the reader stalls.
- **Unfactored ideas.** "What do raindrop impressions indicate?" bundles two independent inferences: the sediment was soft, and the environment was subaerial. Those need two cards, each saying what it asks about.
- **Invisible to the writer.** The writer knows what it meant, so it can't see its own ambiguity.

So the work is split into stages. Each stage is run by a **separate agent** that produces an explicit artifact, and the next stage works from that artifact rather than from prose. Separate agents keep each job self-contained and stop corners from being cut. An agent that both factors the source and writes the cards tends to skip the factoring. The final check is done **blind**, by a reader who never saw the source or the writer's intent.

## Model tiers

The skill uses three abstract tiers. At setup, ask the user which concrete model to use for each, and record the answer in `deck.json` under `"models"`:

| Tier | Used for | Example (Claude) |
|---|---|---|
| **large** | the top-level orchestrator: graph review, talking to the user | Opus |
| **medium** | graph builders, card writers | Sonnet |
| **small** | note-takers, blind checkers, revisers, mappers, raters, delegated reviews and bulk checks | Haiku |

The Agent tool's `model` argument takes `opus`, `sonnet` or `haiku`: pass the one recorded for the tier. A **bulk check** is any check that needs reading more than about 10 items.

**Why only two roles get the medium tier.** Small models are now very capable, so the question isn't capability but **where an error is costly and invisible downstream**:
- **Graph building:** an omitted claim is never caught later. Coverage checks cards against the graph, never the graph against the source, and everything downstream inherits the graph.
- **Card writing:** the wording is what the learner reads thousands of times. The blind check catches ambiguity, but not weak selection or flat phrasing.

Every other role is narrow, mechanical, or checked downstream:
- the reviser's fixes are blind re-checked,
- the mapper's IDs are validated by scripts,
- the rater is calibrated against the user's flags,
- delegated reviews feed the user check-in.

**Escalate on evidence:** if a small-tier role underperforms on the pilot unit, promote that role to medium for the rest of the deck, and note it in `conventions.md`.

## Token discipline (applies to every agent)
Input tokens are the main cost, and they're spent by whoever *reads*. **Volume flows down the tiers:**
- **Small tier:** high-volume work, and any judgment that's narrow or checked downstream. Notes, blind checks, revising, mapping, rating, delegated reviews, bulk checks and migrations.
- **Medium tier:** only graph building and card writing (see *Model tiers*).
- **Large tier (the orchestrator):** coordination, talking to the user, and judgment on *small samples*. It never does bulk work, and never re-checks bulk work by reading it.

Rules:
1. **The orchestrator reads only compact output:**
   - script output and counts,
   - `deckkit graph --flagged`,
   - subagent replies, which are at most 5 lines,
   - at most about 10 sampled items per unit per stage.

   It never reads source pages, full card files, raw graph JSON or check logs. The two exceptions are skimming one source page in stage 1 and reading the pilot's ~10 sample cards in stage 4. If a bulk check seems necessary, it delegates it to a small-tier agent with a checklist and reads that agent's summary.
2. **Verify with scripts, not by re-reading.** `lint`, `coverage`, `graph` and `validate` are the acceptance test. Don't redo an agent's work to confirm it. Counts from grep or other heuristics are **upper bounds** (an estimate of ~125 fixes turned out to be 45): brief the agent with the heuristic, but let it judge each case.
3. **Each agent reads only what its role needs.**
   - Briefs name the exact files and sections, e.g. `sed -n '/^## 4\./,/^## 5\./p' SKILL.md` instead of the whole file.
   - Pass paths, never pasted file contents.
4. **Images are expensive.** Render at 110 dpi, view each page once, and prefer the notes text. Graph builders render pages only for `[?]` marks and for key formulas.
5. **Resume rather than respawn.** When an agent's follow-up needs its earlier context (a reviser's re-check, a pilot's next stop), send it a message instead of starting a fresh agent that re-reads everything. If it can't be resumed, start a fresh one with the old output as input.
6. **Size the work units.** Light stages (mapping, rating, revising, blind checks) run as **one agent per chapter** (or per ~300 cards), not per unit. Heavy stages (graph building, card writing) stay per unit. Split very large units. Cards, graphs and logs go to files; replies carry only counts and decisions.
7. **Don't re-read after writing.** A script that writes a file validates it; check the counts, not the content.
8. **Log usage.** When a subagent finishes, append its stage, unit, tier, tokens and seconds (from the completion notice) to `checks/usage.jsonl`. At the end of a run, report the totals per stage, so later optimization is measured rather than guessed.

## Stages at a glance

| # | Stage | Who | Artifact |
|---|---|---|---|
| 1 | Setup, extract, take notes | top level; **note-taker** (small) for PDFs with math or bad text | `deck.json`, `conventions.md`, `source/` |
| 2 | Build the claim graph | **graph builder** (medium), one per unit | `graph/<unit>.jsonl` |
| 3 | Review the graph, add cross-unit edges, check in | top level **and the user** | approved graph |
| 4 | Select and write cards | **card writer** (medium), one per unit, pilot first | `cards/<unit>.jsonl` |
| 5 | Blind check, then revise | **checker** (small) → **reviser** (small) | `checks/`, revised cards |
| 6 | Verify and build | top level | `build/<title>.apkg` |
| 7 | Tier by value, after the user reviews a sample | **rater** (small), then top level and the user | `tier` on every card |

The top level orchestrates. Under token discipline it reads only compact output, never bulk content.

## Deck folder

```
<deck>/
  deck.json          title, units, source, background, mode, purpose, preferences, models
  conventions.md     source/page rules, unit IDs, notation, card style; grows over time
  source/<unit>.txt  clean text with === [PAGE n] === markers;  source/img/p<N>.png renders
  graph/<unit>.jsonl claims and edges: the persistent record of what the deck knows
  cards/<unit>.jsonl card records: how each piece is asked
  checks/            blind-check inputs, logs, decisions, agents' helper scripts; lint-dismissals.jsonl
  media/<name>.png   images for diagrams that text can't carry (flat names; see references/technical.md)
  build/<title>.apkg
```

Templates for `deck.json` and `conventions.md` are in `references/templates.md`.

- **Unit IDs** are short and stable, e.g. `s4.4` or `lec07`. Claim IDs are `<unit>.c<n>`.
- **The `units` map** gives each unit its subdeck path *below* the title; the build prefixes the title.
- **The graph is permanent.** It's what you revise against later, so keep it accurate even for claims that get no card. Claim IDs are never renumbered. To remove a claim, mark it `"retired": true`.
- **The scripts** are run as `python3 <skill>/scripts/deckkit.py <deck> <command>`. The commands are `graph`, `cards`, `stamp`, `lint`, `coverage`, `validate`, `fronts` and `build`, plus `snapshot` (no deck argument). Parallel agents pass `--units <unit-id>` to `stamp`, `lint`, `coverage` and `validate`, so that each touches only its own unit. Agents write any helper script as a **uniquely named file** `<deck>/checks/<role>-<unit-id>-<purpose>.py`, never in a shared scratch folder (parallel agents overwrote each other's helpers). If `pip` is blocked, install `genanki` any other way that works, or ask the user.

## 1. Setup, extract, take notes (top level)

Ask the user:
1. **Source and units.** What material, split into which units? Default: one lecture or section per unit, split if it runs over about 25 pages or 40 slides. Each unit becomes a subdeck.
2. **Assumed background and mode.** What does the learner already know? That material is skipped as known. Is this **first learning** or **review**? Review allows terser fronts with less explanation, but **never less coverage**.
3. **Purpose.** Exam performance, deep understanding, or both? This affects which claims earn cards.
4. **Deck name and folder, and whether a deck already exists.** Default folder: `<deck-name>` (lowercase, hyphenated) in the current working directory. If a deck exists, follow *Revising an existing deck* below.
5. **Scope defaults.** Confirm or change these:
   - No cards about specific worked examples. Card the general procedures and patterns the examples illustrate.
   - **Named or reusable results** that happen to appear inside an example are facts and get cards.
   - End-of-section **exercises, answer keys and chapter summaries that only restate the text are out of scope**.
6. **Models** for the three tiers.

It's fine to extract first so the questions can be concrete, e.g. "these four named results live only in examples: should they get cards?" Record the answers in `deck.json` and `conventions.md`. For sources with formulas, structures or diagrams, read `references/technical.md` and settle notation in `conventions.md` now, before parallel agents start.

**Find the units.** Use the PDF outline (`mutool show file.pdf outline`). If there's none, search the extracted text for section headers or running heads.

**Page numbers.** Markers and claim `src` fields use **PDF page numbers**, because that's what the render command takes. Record the offset to the printed page numbers in `deck.json`.

**Get clean text into `source/<unit>.txt`:**
- **Clean digital text without math:** extract directly (`pdftotext`, `mutool draw -F txt`, `python-pptx` for slides) and add `=== [PAGE n] ===` markers.
- **Scans, noisy OCR, or math- and diagram-heavy pages** (`pdftotext` loses structures): spawn one **note-taker** (small tier) per unit with `references/notes-brief.md`. It renders each page and writes **faithful structured notes**, not a verbatim copy: every definition, statement, hypothesis, procedure and named result in its own words, math in exact LaTeX, labels and terms exactly, and `[?]` where it's unsure. The deck needs the content, not the author's prose, so nothing the deck uses is lost. Verbatim transcription of whole pages tends to get declined over copyright, and isn't needed anyway. If a note-taker still declines, skip it and let the graph builder read the rendered pages.

Don't read the source into your own context. Skim one page to confirm extraction worked.

## 2. Build the claim graph (graph builders, medium tier)

Spawn one **graph builder** per unit, all in parallel, with `references/graph-brief.md`. Each one:
- restates its unit as **atomic claims**: one subject, one relation, one object. Anything that needs "and" or a semicolon, or says what something "indicates" without saying about what, gets split.
- gives each a kind: `definition`, `fact`, `argument`, `counterargument`, `model`, `theory`, `procedure`, `step` or `decision`.
- links them with typed edges.
- marks claims and edges **inferred** (`"src": "inferred"`) only if they're **not accessible from the source alone, or would take real effort to derive from it**. Things a reader would trivially infer get the page citation instead. The build tags cards that test inferred items `beyond-source`.

It writes no cards. `references/graph-schema.md` defines everything (including *hub*: a claim many edges point at; and *basis*: a hash of the tested claim's text, which `stamp` records and `coverage` compares to detect stale cards).

## 3. Review the graph and check in (top level, with the user)

Review each unit with `deckkit graph --units <u> --flagged`. It shows only the stats, the main results and procedures, and the claims that need a look: `*` inferred, `s` skipped, `!` isolated, `&` possibly compound. It also shows inferred and cross-unit edges. With more than 3 units, give the per-unit review to a small-tier agent with this checklist, and read only its findings. Check:
- **Atomicity.** Look at every `&` claim.
- **Completeness.** Look for procedures behind the examples, the whys of steps, the roles of hypotheses of central results, and contrasts between easily confused neighbors.
- **Inferred items** must be true and must meet the standard. Neither too few nor everything that isn't literally on the page.
- **Isolated claims (`!`)** are trivia, or a connection is missing.
- **Scope against the background.** Prerequisites the learner knows, and that have no graph of their own, stay in the unit as local claims marked `"skip": "known"`. They serve as edge targets.

**You may edit the graph yourself,** through the compact view and a small script (you don't read the raw JSON): split compound claims, fix wrong ones, add missing ones, normalize `src`. Keep a copy of the builder's version in `checks/`. Hand **bulk** changes, ones that need the source re-read across many claims, to a medium-tier subagent.

**Add cross-unit edges.** This is the step only the top level can do, because only it sees every unit. Write each edge **on the claim in the dependent unit**, the one that builds on, generalizes, applies or contrasts with an earlier claim. Its card is then filed in the dependent unit's subdeck, where the learner meets the connection. With a single unit, there's nothing to add here.

**Check in with the user** before any cards are written. Give a short summary per unit:
- claim counts,
- the main results and procedures,
- the inferred claims,
- anything skipped that they might want,
- the cross-unit connections,
- any open questions.

When the graph was built from the cards alone (`"src": "cards"` or `"inferred"`, see *Adopting*), the summary is a **topic outline**: the claims a complete treatment would include. The user approves it **before any gap card is written**.

Apply their changes. A wrong graph makes a wrong deck, and fixing it here is cheap.

## 4. Select and write cards (card writers, medium tier)

Spawn one **card writer** per unit with `references/card-brief.md`. **Always pilot one unit first**, unless the deck has only one unit (then that unit is the pilot). Show the user about 10 representative cards (`deckkit cards --units <u> --sample 10`) and the unit's skip list, and read the sample yourself too: it's cheap and catches real problems. Record their style decisions in `conventions.md`, then launch the rest in parallel. A card that needs a diagram uses an image in `media/` (see `references/technical.md`). If a unit's card file already exists, writers append and keep every existing guid. The card writer works **from the graph**, using the source only to check details.

### Select: each card must earn its place
The graph is free; every card costs review time.

- **No card if any of these holds:**
  - It can be inferred within a few seconds from other cards. The exception is facts used so often that caching them pays off.
  - The learner already knows it.
  - Forgetting it would cost nothing: no wrong answer, no lost connection, no stuck step.
- **Split when the parts can be forgotten independently.** Test: could you know A without B? Would a failure tell you which part you missed?
- **Merge** what is always recalled as one chunk: a formula, a coordinate pair, two linked effects such as "range wider, density lower".
- **Edges get a card only if they carry information the endpoints don't.** A surprising "because" earns one. Structural edges (`first`, plain `next`, `part_of`, `uses`, …) are covered by their endpoints' cards and the procedure's skeleton cloze. They need neither a card nor a skip.
- **Reverse cards** (meaning → term) only for terms the learner must *produce*, not just recognize.
- **Weight effort by importance.** Hubs (central definitions, main theorems, key procedures; claims many edges point at) get several angles from the conceptual lenses in `references/principles.md`. Leaves get at most one card. An isolated leaf nothing depends on is often trivia.
- **No card that only repeats another card's answer** from a different angle unless that angle adds a real retrieval cue.

Give every claim, and every informative edge, that gets no card a `"skip": "<reason>"` in the graph.

### Write: record first, then wording
```json
{"tests": "u3.c14", "answer_type": "property", "type": "basic",
 "front": "Raindrop impressions: what do they show about the sediment?",
 "back": "It was soft.", "extra": "Raindrops leave pits only in soft, exposed sediment."}
```
- `tests` is the claim ID, or an edge `src>rel>dst`, that the card exists to test. A list is allowed for a list cloze.
- `answer_type` is from the list in `graph-schema.md` §6. Decide it before the wording.
- `back` is the **core answer only**.
- `extra` is an optional explanation (the why, the "else …", the converse case). It renders below the answer, smaller and grey, so the learner can skip it on success and read it on struggle.
- `deckkit stamp` adds `guid` and `basis`.

Wording rules. The first two matter most:

1. **Focused.** One retrieval target per card. A front never asks two things ("which X, and what Y?"). If the back would hold two independent answers, it's two cards.
2. **Precise.** Exactly one acceptable answer, and its *type* must be obvious from the front alone. If it isn't, cue it: "(term)", "(2 conditions)", "(direction)", "(method)". Replace vague words such as "indicate", "significance", "role", "relationship" or "lets you proceed" with what exactly is asked, e.g. "…about the sediment?"
3. **Context cue, only when needed.** A short label such as "Green:", "Lagrange:" or "Stock:" lets the card make sense on its own, months later, mixed in with a thousand others. The card mustn't depend on an example or a figure the learner won't see. Leave the label out when the question is already unambiguous.
4. **The core idea, quick to read.** Use telegraphic phrasing; "Purpose: …" style is fine. Leave hypotheses out unless they're the point, but **keep any qualifier that makes the answer unique**, e.g. "…in simulation". Optimize for *time to understand and recall*, not character count. A short card can still be slow if it's cryptic.
5. **No binary prompts.** Rephrase yes/no and this-or-that questions to ask for the reason, condition or consequence.
6. **Self-contained, and not copied.** No "the example above" or "Theorem 3". Don't paste source sentences into clozes, because learners end up pattern-matching them.
7. **Formatting.** Anki renders HTML, not markdown. Use `<ol><li>` for lists, never inline "1) … 2) …". Use `<i>`/`<b>` sparingly.
8. **Procedure clozes: one blank per step,** in a fixed order. If many steps seem too obvious to blank, the procedure is badly cut. Merge the obvious steps and reduce the rest to keywords.
9. **Avoid confusable answers.** When several answers are near-identical symbol strings (\(M\,dx+N\,dy\), \(-N\,dx+M\,dy\), \(N_x-M_y\), \(M_x+N_y\)), the learner can't tell which belongs to which prompt, and every review interferes with the others. Instead:
   - anchor each answer to its meaning: the front names the concept, the answer says what it is ("\(N_x-M_y\), the scalar curl");
   - card the canonical forms plus the **generator rules** that produce the variants (flux element: rotate \((dx,dy)\) to \((dy,-dx)\)), and skip the derivable variants;
   - add a **discrimination card** contrasting the confusable pair.

   `deckkit lint` warns about clusters of confusable answers.

Before/after examples:
- "What do raindrop impressions indicate?" → two cards: "Raindrop impressions: what do they show about the sediment?" → *Soft.* and "…about the depositional environment?" → *Subaerial exposure.*
- "Before solving a Lagrange system, which property of the constraint set should you check, because it decides how you will classify the candidates?" → "Lagrange: when can you classify candidates just by comparing f-values?" → *Constraint set compact.*
- "How can a curl-free field fail to be conservative even though the curl test 'passes' pointwise?" → "Curl-free but not conservative: what's the culprit?" → *A hole in the domain.*
- In a formula-heavy deck: "Matrix of second partials?" → "Term for matrix of second partials?" → *Hessian.*
- "Which two probabilities are equated (and what identity results)?" → two cards, one per question.

The card writer finishes by reading its whole card list for redundancy and for two-part answers, then runs `stamp`, `lint` and `coverage`, each with `--units <unit-id>`.

## 5. Blind check, then revise (small tier)

For each unit, once its card writer finishes:
1. Run `deckkit fronts <unit>`. It writes the fronts **shuffled**, with no answers, so neighboring cards can't supply context.
2. **Checker** (small tier; prompt in `references/blind-check.md`). It is told nothing about the topic beyond the deck title, because naming the topic made it read cards charitably. For each card it reports:
   - the *least charitable* plausible reading,
   - what it had to assume that the card doesn't say,
   - the answer type,
   - genuinely different valid answers,
   - its own answer.
3. **Reviser** (small tier; `references/reviser-brief.md`). It records a decision, fix or dismiss with a reason, for every flagged card. Flags about a vague word or assumed context always get fixed. It restamps what it changed.
4. **One blind re-check, then stop.** Run `fronts <unit> --only checks/<unit>.revised.txt` and the checker again. **Resume the same reviser** (it keeps its context, so this is cheap) to fix what's still flagged. Those second-round fixes are **only linted**, not checked again.

## 6. Verify and build (top level)

Run deck-wide `validate`, `lint` and `coverage` and read their summaries. **`validate` errors block the build**: a live card testing a `skip` item (tiering would score it as zero value), malformed claim or edge IDs, a non-canonical `answer_type`, a duplicate guid. Its warnings (when `frontier/ratings-<unit>.jsonl` exists) list carded or informative items without a rating, and ratings for IDs that don't exist. Then:
- **lint** errors block the build. Its warnings are red flags to look at, not orders:
  - yes/no openers,
  - vague words,
  - two-part fronts,
  - answers holding several ideas or an explanatory tail,
  - answer types the front doesn't signal,
  - text copied from the source.
- **coverage** lists:
  - claims and informative edges with neither a card nor a skip,
  - cards testing retired claims,
  - cards filed in the wrong unit,
  - **stale** cards, whose claim changed after they were written,
  - **granularity outliers**: it regresses cards per claim against connectedness and flags claims far off the trend. Treat these as prompts to look, not verdicts. A hub tested only through procedure or edge cards can look under-covered.

Send substantial fixes to a subagent: medium tier for rewriting cards, small tier for mechanical fixes. Spot-check about 10 random cards per unit with `deckkit cards --units <u> --sample 10`. Then build:
```bash
python3 -m venv <deck>/.venv && <deck>/.venv/bin/pip install genanki   # once
<deck>/.venv/bin/python <skill>/scripts/deckkit.py <deck> build          # → <deck>/build/<title>.apkg
```
The build:
- sanitizes HTML (a raw `<` inside math or prose would otherwise be parsed as a tag),
- derives tags from the unit, the claim kind or edge relation, and the answer type,
- adds `beyond-source` to cards testing inferred items,
- gives every note its permanent `guid`,
- packs the images cards reference from `media/` into the `.apkg`.

Tell the user how to import: File → Import, with **Update notes: If newer**.

## 7. Tier by value (after the user has reviewed a sample)
Coverage against review time is a curved Pareto frontier. Guessing during writing where to stop is unreliable, so the default is: **write cards for full coverage, let the user review a sample, then choose the core/extra/cut boundaries from data.**
- **core:** what's needed for exams.
- **extra:** what's needed for understanding.
- **cut:** everything else.

Tiers are applied by **suspending** cards in Anki, so nothing is deleted, and boundaries can be revisited as review data accumulates. This stage is new; its calibration has been tried on only one deck.

1. **Rate.** A small-tier rater (`references/rater-brief.md`) scores every claim and informative edge 0–3 on four dimensions:
   - exam need,
   - role in understanding,
   - cost of forgetting,
   - derivability, with `derivable_from`.

   The rater sees the graph, not the cards.
2. **Sample.** Run `scripts/frontier.py sample --deck <deck> --anki <snapshot> --unit <u>`. It picks about 50 **new** cards from **one** unit of representative difficulty, spread over tiers and answer types. It prints a search that unsuspends the sampled cards that are suspended, a search that **suspends the unit's other unstudied cards** (so only the sample appears in the subdeck), and the reverse search for afterwards.
   - The user studies them **through that unit's subdeck only**, because mixing in other topics inflates the timings.
   - **When the sample is drawn, agree the flag colours and their roles with the user** (low value, high value, `ambiguous`, `unclear_answer`, `giveaway`) and record them in `deck.json` `"flags"` (`references/templates.md`). Defaults: red = low value ("not worth my time"), green = high value ("glad this exists").
   - Timing data is usable after the first pass. FSRS difficulty firms up over one to two weeks.
3. **Calibrate and plot.** On a fresh snapshot of the collection, run `frontier.py calibrate`, then `frontier.py build`.
   - **Cost** = expected reviews over the horizon, from a Monte Carlo FSRS simulation with the user's own parameters and each card's difficulty, × the user's seconds per review (first exposure, success, failure).

     Horizons run from 1 day to 5 years. All cards are assumed introduced within the horizon, evenly spread (new-card limit = cards ÷ days). A card's first-day cost is the user's measured number of introduction-day reviews (learning steps; more after an Again than a Good) × their median learning-step time. Later costs are the FSRS reviews inside the horizon, each lapse adding the measured same-day relearning reviews.

     Difficulty is the card's own FSRS value if it has one, otherwise predicted from similar cards. After a brevity pass, card length barely affects time; failures dominate cost.
   - **Value** of an item = (need/3) × (forget_cost/3), separately for exam and for understanding. It's then adjusted:
     - × (1 + β·centrality), where centrality comes from how many claims use or require the item,
     - × (1 − δ·derivable/3), only when the items it derives from are already covered,
     - the k-th card on the same item adds only α^k of its value.

     The flags calibrate α, β and δ.
   - **Two frontiers.** Cards are ordered greedily by marginal value per second. The **core** boundary is read from the **exam-value** curve and the **extra** boundary from the **total-value** curve.
   - The output is an interactive page: value coverage against minutes per day, a horizon selector, draggable core and extra boundaries, and the cards just inside and outside each boundary.
   - Only the **value** roles (`low_value`, `high_value`) feed calibration. If the user has no high-value flag, unflagged counts as good.
   - Flags the user has marked **ambiguous**, **unclear_answer** or **giveaway** (the prompt gives the answer away) say the card fails. Run `frontier.py flags --deck <deck> --anki <snapshot>`; it writes `checks/user-flags.jsonl`, and those cards go to the reviser as **must-fix** (`references/reviser-brief.md`).
4. **Apply.** `frontier.py apply` writes the tiers the user exports. Then rebuild. The build tags tiers as `tier::…`, and the user suspends the tiers they don't want.

## Orchestration notes
- **Briefs are self-contained.** Subagents start cold, so give them paths to everything: the skill's references, `deck.json`, `conventions.md`, the relevant graph and source files.
- **Placeholders.** Fill in every `<…>` placeholder in a brief's header, and keep or delete each line marked *(if …)*.
- **Waiting.** Background subagents notify you when they finish, so don't poll or loop on their output files. **Handle notices in batches:** each notice is a full orchestrator turn (in a 201-agent run the orchestrator was 39% of the cost). While a stage's agents run, don't act on each notice; wait until they're all done, then validate once with scripts. If an agent dies on a network or API error, check what it wrote to disk and relaunch it; every stage is re-runnable.
- **Validate outputs with the scripts**, not with an agent's own summary.
- **When this skill runs inside a subagent**, the user check-ins (the stage 1 questions, the stage 3 graph review, the stage 4 pilot) go back to the caller: stop, return what you would have shown the user, and wait to be resumed.

## Adopting and revising an existing deck
Use this when the deck already exists, whether the skill built it or not. Its cards already carry review history, so **the history rules below apply from the first step.**

1. **Sync from Anki first, every time.** The user may have edited cards in Anki since the last build, and a build from stale files would overwrite those edits. Ask the user for their Anki **profile**, the **root deck** name and where to keep the deck folder (default as in stage 1), and take a **snapshot**: `python3 <skill>/scripts/deckkit.py snapshot --profile ~/.local/share/Anki2/<profile> --out <file>`. It uses sqlite's backup API, which includes the WAL, so it is correct even while Anki is open. Never copy `collection.anki2` by hand.
   - **First adoption:** `deckkit.py <deck> import --anki <snapshot> --root "<Deck name>"` (`--units-at-depth N` cuts unit paths at depth N below the root; the default is one unit per leaf subdeck; `--force` overwrites existing `cards/` files, so use it only on purpose). This creates `deck.json`, `cards/<unit>.jsonl` (one unit per subdeck) and `notetypes.json`. The original note types are preserved, so the rebuilt notes update in place.
   - **Later revisions:** `import --sync` merges Anki's current text into the card files by guid. It keeps `tests`, `answer_type`, `tier` and the rest, and reports notes that are new in Anki or have gone missing.
2. **Source.** Extract it, or have notes taken, as in stage 1; of the stage 1 questions, ask only background and mode, purpose, scope and models. If there is no source, the graph builder works from the cards plus general knowledge of the subject and proposes the claims a complete treatment would include (`"src": "cards"` or `"inferred"`; `graph-brief.md`, *cards as source*).
3. **Graph** (stage 2), then **review** with the user (stage 3). Without a source, the user approves the topic outline before any gap card is written.
4. **Map** the existing cards onto the graph with a small-tier mapper (`references/mapper-brief.md`). This adds `tests` and `answer_type`, and reports **coverage gaps** and cards that test nothing worth knowing.
5. **Blind check and revise the existing cards** (stage 5). The usual problems in a legacy deck are ambiguity and unfactored cards.
6. **Fill the gaps.** A card writer (stage 4) writes cards only for the gaps the user wants filled, and adds `skip` reasons for the rest.
7. `stamp`, `lint`, `coverage` and `build`. Then the user imports with **Update notes: If newer**, and deletes anything tagged `DELETE_ME`.

For later revisions, start with the **graph**: update claims, retire ones that no longer hold, run `coverage` for stale and uncovered items, and rewrite only what it flags.

**Rules that protect the user's review history.** These apply once a card has been built or imported. Before the first build, nothing has history, so lines may simply be removed. Anki matches notes by `guid`; a note that loses its guid comes back as a brand-new card with no history.
- Never change or remove a card's `guid`. Never change its `type` (basic ↔ cloze) or its `notetype`.
- Keep each cloze's deletion numbers. Removing `c3` orphans that card's history.
- When splitting a card, the rewritten original keeps its guid; the new card gets a new one.
- Never delete a line. Set `"delete": true`; the build tags it `DELETE_ME` and the user deletes those in Anki. Suggest **suspending** rather than deleting when the user only wants fewer reviews, since suspension is reversible.
- Before any bulk change to an existing deck, show the user a handful of before/after pairs and wait for approval.

## References
- `references/graph-schema.md`: **read before building or reviewing any graph.** Record formats, kinds, edges, the inferred standard, procedure factoring, cross-unit edges, card patterns, answer types.
- `references/principles.md`: a distilled checklist of Matuschak's principles, with the points that matter most for AI-written cards marked. Give it to every card writer and reviser.
- `references/notes-brief.md`, `graph-brief.md`, `card-brief.md`, `reviser-brief.md`, `mapper-brief.md`, `rater-brief.md`: prompt templates for the subagents.
- `references/blind-check.md`: the checker prompt.
- `references/templates.md`: skeletons for `deck.json` and `conventions.md`.
- `references/technical.md`: **load only for sources with notation or diagrams** (math, physics, chemistry, …). MathJax and `\ce{}`, notation conventions, images for diagrams, theorem and formula card patterns.
- `references/matuschak-prompts.md`: Andy Matuschak's full article "How to write good prompts" (CC BY-NC 4.0). Optional. Load it when a judgment call isn't settled by the checklist.
