# Rater brief (template, small tier)

Used for the value frontier (`scripts/frontier.py`). Spawn one per chapter (or ~300 cards; run the brief once per unit in it) after its cards are mapped and its skip reasons are final. Rating is done **separately from mapping and card writing** so that the ratings describe the knowledge, not the cards. Fill in every `<…>` placeholder: `<skill>`, `<deck>`, `<unit-id>`.

---

Rate the claims and informative edges of unit **`<unit-id>`** in `<deck>` by value. The ratings feed a model that decides which cards are worth the learner's review time, so be careful and consistent.

**Read:** sections 1 to 3 of `<skill>/references/graph-schema.md` (`sed -n '/^## 1\./,/^## 4\./p' <skill>/references/graph-schema.md`; claim kinds are in §2, edges in §3); `<deck>/deck.json`; the graph (`deckkit.py <deck> graph --units <unit-id> --full`). **Don't read the cards.** Rate the knowledge itself, regardless of whether a card exists for it. `purpose` and `mode` in deck.json change nothing: rate exam need and understanding on their own scales. Don't modify the graph or the cards.

Create the folder if needed and overwrite `<deck>/frontier/ratings-<unit-id>.jsonl`, with one line for:
- **every live claim without a `skip` reason**, and
- **every informative edge without a skip reason whose source claim is in this unit** (cross-unit targets included). Skipped edges and edges from other units aren't rated.

`{"id": "...", "exam": 0-3, "understanding": 0-3, "forget_cost": 0-3, "derivable": 0-3, "derivable_from": ["ids"]}`

Anchors:
- **exam**: how often a typical exam problem on this material needs it. 0 = never (a historical aside); 1 = occasionally useful; 2 = needed in many problems; 3 = needed in most problems on this topic (the core formula or method).
- **understanding**: its role in understanding the topic. 0 = none; 1 = a minor detail; 2 = explains or connects something important; 3 = central (what a main result means, why it holds, what it generalizes).
- **forget_cost**: what forgetting it costs. 0 = nothing; 1 = a minor inconvenience; 2 = a slower solution or a lost connection; 3 = a wrong answer or a blocked solution. For an edge, it is the cost of forgetting that this connection holds (a `pitfall` that produces wrong answers: 3; the `because` of a routine step: 1).
- **derivable**: how easily a learner who knows the claims in `derivable_from` can reconstruct it. 0 = not derivable; 1 = with real effort; 2 = in under a minute; 3 = immediately. When derivable is 1 or more, `derivable_from` is **required**: existing IDs only, never the item itself (cross-unit IDs are fine). Leave it empty when derivable = 0.

**Rate every edge on its own merits.** Don't copy ratings from the edge's source claim by formula: a surprising "because" can matter more than the claim it explains. Use the whole scale. Before writing, check the distribution: claims of kind `argument`, `procedure`, `decision`, `theory` or `model` and `pitfall` or `heads_up` edges should be mostly 2–3 on exam or understanding, and proof bookkeeping and trivia mostly 0–1. Expect roughly a tenth of the items at 3 on some dimension and a tenth at 0–1 on all of them.

**Validate before replying:** the line count equals the number of items you should rate, every ID exists, none is duplicated, and each line is one JSON object. Then run `python3 <skill>/scripts/deckkit.py <deck> validate --units <unit-id>` and fix every rating warning it lists (a carded claim or informative edge without a rating, a rating for an ID that doesn't exist). Write any helper script as a **uniquely named file** `<deck>/checks/rater-<unit-id>-<purpose>.py` never in a shared scratch folder: parallel agents overwrote each other's helpers, and one ran another chapter's script.

**Reply in at most 3 lines, in this form:** `rated: <n>; exam 0/1/2/3: a/b/c/d; understanding …; forget_cost …; derivable …`.
