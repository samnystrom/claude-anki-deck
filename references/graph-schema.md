# Claim graph schema

The graph records *what the deck knows*. Cards record *how each piece is asked*. The graph lives in `graph/<unit>.jsonl`, one claim per line, and is kept permanently.

## Contents
1. Claim record
2. Claim kinds and their card patterns
3. Edges and their card patterns
4. Factoring procedures
5. The `applies_when` trap
5b. Cross-unit edges
6. Card record
7. Worked examples

## 1. Claim record
```json
{"id": "geo1.c14", "kind": "fact",
 "text": "Raindrop impressions imply the sediment was soft when the rain fell",
 "src": "slide 12",
 "edges": [{"rel": "evidence_for", "to": "geo1.c20"},
           {"rel": "contrasts", "to": "geo1.c22", "skip": "obvious from both cards"}]}
```

| Field | Meaning |
|---|---|
| `id` | `<unit>.c<n>`. Global, permanent, never renumbered. **Next free ID** = the highest `<n>` in the unit's file, retired claims included, plus one. Cross-unit edges just use another unit's IDs. |
| `kind` | One of the nine kinds below. |
| `text` | **One proposition.** If you need "and" or a semicolon, make two claims. Write it as a statement, not a question. |
| `src` | Where it comes from: the `[PAGE n]` **marker** number (`"p313"`), a slide (`"slide 12"`) or a timestamp. Or **exactly** `"inferred"` (see below), or `"cards"` when the only source is an existing deck's cards. Never invent a page. |
| `note` | Optional free-text explanation, e.g. why a claim is inferred. Never put explanations in `src`. |
| `edges` | Optional. A list of `{rel, to, …}`, with optional condition fields (`if`, `when`, `until`, `prefer_when`), an optional `skip`, and an optional `"src": "inferred"`. |
| `skip` | The reason the claim gets no card: known, inferable, trivia, obvious, or covered by an edge card. |
| `retired` | `true` when the claim no longer holds or was removed. Never delete the line. |

**The inferred standard** (it drives the `beyond-source` tag). Mark a claim or an edge `"src": "inferred"` only if it is **not accessible from the source alone, or would take real effort to derive from it**. Anything a reader would *trivially* infer is not inferred: an obvious "because" the source leaves implicit, a restatement, a one-line consequence. Such claims cite the page, and such edges simply carry no `src`. Every inferred item must be true. The build tags each card that tests an inferred claim or edge `beyond-source`.

**Prerequisites with no graph of their own.** Earlier material the learner knows, or a chapter not in the deck, becomes local claims marked `"skip": "known"`. They exist so that edges have something to point to.

## 2. Claim kinds and their card patterns
| Kind | What it is | Card patterns |
|---|---|---|
| `definition` | A term, a building block of models and theories | term → meaning; meaning → term "(term)", only if the term must be produced; key attributes; example vs. non-example |
| `fact` | A claim accepted without further evidence in this source | the fact itself, asked from its most useful direction; "how is it known?" only if the source says |
| `argument` | Premises, reasoning and a conclusion. A theorem is one: hypotheses are premises, the result is the conclusion. | conclusion given the premises; the missing premise; the key reasoning step; "why is premise P needed?" |
| `counterargument` | Targets a premise or a reasoning step. A counterexample is one, aimed at a dropped hypothesis. | which premise or step it attacks; what it shows |
| `model` | A representation of reality | what it represents; its assumptions; where it breaks down |
| `theory` | A network of claims that generates predictions or explanations | what it explains or predicts; which claims it rests on |
| `procedure` | A way of achieving a goal. Can nest: a step may itself be a procedure. | its goal; the skeleton cloze; method choice (see `alternative_to`) |
| `step` | One action within a procedure, reduced to its keyword | usually tested through its edges (conditions, whys, pitfalls) rather than on its own |
| `decision` | A branch point inside a procedure | "what decides at D?"; one card per branch |

**Conceptual lenses for hub claims.** Central claims deserve several angles. See principles 20–25.
- attributes: always, sometimes or never true
- similarities and differences with neighbors
- parts and wholes
- causes and effects
- significance

## 3. Edges and their card patterns
An edge is identified as `src>rel>dst`, e.g. `geo1.c3>contrasts>geo1.c4`. A card tests an edge by putting that ID in `tests`. **An edge earns a card only when it carries information neither endpoint card gives.**

**Edge IDs must be unique.** Two edges with the same source, relation and target would share an ID, so `deckkit graph` and `lint` report an error. When edges differ only by condition (`if`, `when`), model them as separate claims, one per condition, rather than as parallel edges.

**Informative vs. structural edges.**
- **Informative** edges carry knowledge of their own. Each one needs a card or a `skip` reason. They are:
  - `because`, `contrasts`, `attacks`, `requires`, `assumes`, `alternative_to`, `applies_when`, `applies`, `branch`, `until`, `heads_up`, `pitfall`, `analogous_to`, `generalizes`,
  - `next` when it has a `when` condition,
  - any inferred edge.
- **Structural** edges are covered by their endpoints' cards and the skeleton cloze, so they need neither a card nor a skip. They are: `first`, plain `next`, `part_of`, `kind_of`, `example_of`, `uses`, `supports`, `implies`, `evidence_for`.

`deckkit coverage` applies this split.

**Conceptual edges**

| rel | Meaning | Card pattern |
|---|---|---|
| `because` | src holds because of dst | "Why src?" |
| `supports` / `attacks` | argument structure | "What supports or undermines src?"; "which premise does this attack?" |
| `implies` / `evidence_for` | inference | "X: what does it show about **Y-aspect**?" Always name the aspect. |
| `requires` / `assumes` | a precondition or hypothesis | "src needs which condition?"; "why is it needed?" |
| `contrasts` | neighbors that are easily confused | "A vs. B: the difference in **aspect**?" |
| `kind_of` / `part_of` / `example_of` | hierarchy | "src is a kind of what?" Only when the category is informative. |
| `analogous_to` / `generalizes` | links across units or domains | "src is the ___ analogue of dst" |

**Procedural edges**

| rel | Meaning | Card pattern |
|---|---|---|
| `first`, `next` | order of steps | one **skeleton cloze** per procedure, with keywords only, fixed order, ≤ about 5 visible steps. Nest a longer procedure. |
| `next` + `when` | a conditional transition | "When do you move from A to B?" |
| `branch` + `if` | the outcome of a decision | "At D, if c: what?" One card per branch. |
| `until` | a loop exit or duration | "Stop or continue A until?" |
| `uses` | a step needs a definition, fact or formula elsewhere in the graph | "Step A needs which ___?" This links procedures to concepts. |
| `heads_up`, `pitfall` | a step → a `fact` | situation first: "Doing A: what must you check?"; "Doing A: what goes wrong if you ___?" |
| `alternative_to` + `prefer_when` | competing procedures | "Situation X: method?", always against a **named** alternative |
| `applies_when` | a procedure's applicability condition | see §5 |

## 4. Factoring procedures
Procedures go wrong as cards in two ways: one long unfocused list, or rote "what comes next?" cards that get pattern-matched. The knowledge actually lives in:
- the **keywords** (the important verbs and adverbs),
- the **conditions for moving on**,
- the **branch points**,
- the **heads-ups**,
- the **why** of each step.

To factor a procedure:
1. Create a `procedure` node holding the goal, and `step` nodes linked by `first` and `next`. Reduce each step's `text` to its keyword: "bring to a simmer *slowly*".
2. Keep obvious steps in the graph, so the skeleton stays faithful to the source, but mark them `"skip": "obvious"`.
3. Turn every condition for moving on into `next` + `when`, every branch into a `decision` node with `branch` + `if` edges, and every loop into `until`.
4. Attach the why of each step with `because`, and each gotcha with `heads_up`/`pitfall` edges to `fact` claims.
5. Link steps to the concepts they rely on with `uses`.
6. If there are more than about 5 non-obvious steps, nest: make a step its own `procedure`. Learning big steps as single chunks is how expertise grows.
7. Link competing procedures with `alternative_to` + `prefer_when`. Method-choice cards are among the most valuable cards in a deck.

## 5. The `applies_when` trap
"When is method M applicable?" invites an open list: many true answers, inconsistent recall. Instead:
- **Default to situation-first.** Cue a concrete feature, ask for the method: "C closed, N_x − M_y simple: method?" That has exactly one answer.
- **Compare against a named alternative.** "Green rather than parametrizing when…?", never "When is Green good?"
- **Method → conditions only for a closed list** that the source actually states, with the count as a cue: "(2 conditions)".

## 5b. Cross-unit edges
The top-level reviewer adds these after all unit graphs exist. Put each edge **on the claim in the dependent unit**, the later or more advanced one, pointing back to the earlier claim. Example: `{"rel": "generalizes", "to": "u2.c7"}` on claim `u5.c3`. A card testing the edge goes in the **dependent unit's** card file, which is where the learner first meets the connection. `deckkit coverage` warns when a card is filed elsewhere. Orient the relation so that it reads correctly from the dependent claim: `generalizes`, `analogous_to`, `requires`, `uses`, `contrasts`, `kind_of`, `applies`.

## 6. Card record
`cards/<unit>.jsonl`, one card per line:
```json
{"guid": "k9Qp2xLmT4aZ", "tests": "geo1.c2", "answer_type": "property", "basis": "3fa2c1d0",
 "type": "basic", "front": "…", "back": "<core answer>", "extra": "<optional explanation>", "tags": []}
{"guid": "…", "tests": ["cook1.p"], "answer_type": "step", "basis": "…",
 "type": "cloze", "text": "Stock:<ol><li>combine</li><li>{{c1::slowly to a simmer}}</li><li>{{c2::bare simmer 90 min}}</li></ol>", "extra": ""}
```

| Field | Notes |
|---|---|
| `guid` | Assigned by `deckkit stamp`. Permanent. Anki matches notes by it. |
| `tests` | A claim ID, an edge ID `src>rel>dst`, or a list of them. Every card tests something in the graph. |
| `answer_type` | The canonical list, identical to `deckkit.py`: term, name, formula, definition, property, condition, reason, cause, effect, direction, number, method, step, example, comparison, list-item, other. lint checks that the front signals term, name, condition, number, direction, method and reason answers. |
| `back` / `extra` | `back` holds the core answer only. `extra` holds an optional explanation, rendered smaller and grey below the answer. Cloze cards use `text`/`extra`. |
| `basis` | Assigned by `stamp`: a hash of the tested claims' text. `coverage` reports **stale** cards when it no longer matches. |
| `type` | `basic` (front/back) or `cloze` (text/extra). Never changes once the card exists. |
| `tags` | Optional extras. Unit, kind/rel, answer-type and `beyond-source` tags are derived at build time. |
| `delete` | `true` to remove a card that has already been built or imported. The build tags it `DELETE_ME`. Before the first build, just remove the line. |

**Images.** A card field may contain `<img src="name.png">`. The file must exist as `<deck>/media/name.png` (flat names, no folders): `lint` errors if it's missing, and `build` packs it into the `.apkg`. Use it only for what text can't carry (see `technical.md`).

Blind-check results go in `checks/`, not on the cards.

## 7. Worked examples

**Factoring a compound claim** (geology slides). The source says "Raindrop impressions indicate soft sediment exposed to the air."
- `geo1.c1` (definition): raindrop impressions are small pits made by raindrops in soft sediment.
- `geo1.c2` (fact): raindrop impressions imply the sediment was soft when the rain fell.
- `geo1.c3` (fact): raindrop impressions imply subaerial exposure.
- The edges `c1 evidence_for c2` and `c1 evidence_for c3` produce two cards, each naming its aspect: "…about the *sediment*?" and "…about the *depositional environment*?"

**A linear procedure** (Matuschak's chicken stock).
- `p` (procedure): make chicken stock.
- `s1` "combine" is skipped as obvious. `s1` → `next` → `s2` "bring to a simmer **slowly**".
- `s2` has a `because` edge to `f1` "low heat gives a bright, clean flavor" and a `heads_up` edge to `f2` "heating takes about an hour".
- `s2` → `next` (`when`: "it reaches a simmer") → `s3` "hold at a bare simmer". `s3` → `until` (`until`: "90 min") → `s4` "strain and store", skipped as obvious.
- Cards: the skeleton cloze; "why slowly?"; "how long to reach a simmer?"; "when do you lower the heat?"; "how long at a bare simmer?"

**A branching procedure** (choosing a method for a line integral).
- `d` (decision): "is F a gradient near C?"
  - `branch if yes`: use a potential, f(B) − f(A).
  - `branch if C is closed and N_x − M_y is simple`: Green.
  - otherwise: parametrize. This is a nested `procedure` with its own steps and the `pitfall` "orientation".
- The `alternative_to` edges between the three methods carry `prefer_when`.
- Cards: one per branch, written situation-first, plus "what decides between them?"
