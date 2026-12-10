# Graph builder brief (template, medium tier)

Spawn one per unit, in parallel. Subagents start cold, so the brief must be self-contained. Fill in every `<…>` placeholder: `<skill>`, `<deck>`, `<unit-id>`, `<unit title>`, `<source pdf>` (absolute path of the PDF or deck; "none" if the source is only notes or cards) and the list of other units. Lines marked *(if …)* are kept or deleted by the orchestrator.

---

You are building the **claim graph** for unit **`<unit-id>` (<unit title>)** of the Anki deck in `<deck>`. You write **only** `<deck>/graph/<unit-id>.jsonl`. You write no cards; another agent writes them later from your graph, so the graph must contain everything worth knowing in this unit. If the file already exists, keep its existing IDs and claims, and append new claims with the next free ID (graph-schema §1).

**Read first:**
1. Sections 1–5b of `<skill>/references/graph-schema.md` (record format, kinds, edges, the inferred standard, procedure factoring); you don't need the card sections: `sed -n '/^## 1\./,/^## 6\./p' <skill>/references/graph-schema.md`. Follow it exactly.
2. `<deck>/deck.json` and `<deck>/conventions.md`. `background` in deck.json decides `skip: known` (step 6); `mode` (first learning or review) changes nothing about what you extract.
3. *(if technical)* `<skill>/references/technical.md`, section *Mapping to the claim graph*.
4. The source, by type:
   - *(if notes)* `<deck>/source/<unit-id>.txt` are structured notes (definitions, theorems, formulas, procedures and remarks, with exact math). Render a page where you see `[?]`, to double-check a formula that goes into a definition or theorem claim, or wherever the notes seem to leave out a qualifier or a step.
   - *(if raw extraction)* The same file is raw text. Where it's garbled, render the page and read the image.
   - *(if cards as source)* There is no source text. Work from the cards in `<deck>/cards/<unit-id>.jsonl` plus your general knowledge of the subject, and propose the claims a **complete treatment** of the topic would include. Use `"src": "cards"` for claims a card states and `"inferred"` for claims you add from general knowledge. The user approves your topic outline before any gap card is written, so keep every added claim true and standard.
   - Render command: `mutool draw -q -r 110 -o <deck>/source/img/p<N>.png <source pdf> <N>`. Render only pages that carry a `[?]` or a load-bearing formula or diagram. If `mutool` is missing, try `pdftoppm -r 110 -png -f N -l N`; if neither works, say so in your reply and work from the text.

**Other units:** <unit ids and titles, or "none">. For context only. **Write no cross-unit edges**: the reviewer adds them. A prerequisite taught in another unit gets no claim and no edge here.

**Do this:**
1. Work through the unit in order. For every definition, fact, argument (including theorems), counterargument (including counterexamples), model, theory and procedure, write **atomic** claims. One proposition each: split anything that needs "and" or a semicolon, or that says what something "indicates" without saying about what.
2. Cite `src` as the `[PAGE n]` marker number (`"p<n>"`) or, for slides, `"slide <n>"`; never the number printed on the page.
3. Model every procedure as `graph-schema.md` §4 describes: steps reduced to keywords, conditions for moving on, decisions with branches, loops, a "why" for each non-obvious step, heads-ups and pitfalls as `fact` claims, and `uses` edges to the concepts steps rely on.
4. **Follow the scope rules in conventions.md.** By default: turn worked examples into the general procedure they illustrate, never the example itself; give named or reusable results from examples their own `fact` claims; leave exercises out.
5. **Go beyond the page only where it adds real knowledge:** the whys of results and steps, the role of each hypothesis, contrasts between easily confused neighbors, procedures behind the examples. Mark `"src": "inferred"` (exactly that string) **only** for claims and edges that are not accessible from the source alone or would take real effort to derive. Anything a reader would trivially infer cites the page instead. Example (chemistry): a mechanism step the book shows in a scheme is not inferred; *why* that bond breaks first, if the book never says, is. Every inferred claim must be true. Put any explanation of a claim in a `note` field.
6. Prerequisites the learner already knows (per `background`) that you need as edge targets: add them as local claims with `"skip": "known"`. Mark pure trivia `"skip": "trivia"`. Keep both in the graph.
7. For a long unit, write the file in chunks (append as you go) and validate at the end. Write any helper script as a **uniquely named file** `<deck>/checks/builder-<unit-id>-<purpose>.py` never in a shared scratch folder: parallel agents overwrote each other's helpers, and one ran another chapter's script.
8. Validate with `python3 <skill>/scripts/deckkit.py <deck> graph --units <unit-id>`. It must report 0 errors and 0 warnings, except for a residual list you state in your reply: a confirmed standalone `!` claim, or an `&` claim that isn't really compound (leave it as is). Split every `&` claim that really is compound. For every `!` claim, connect it or confirm it stands alone.

**Reply in at most 5 lines, in this form:** `claims: <kind counts>; inferred: <n claims>, <n edges>; residual flags: <ids or none>; source problems: <unclear or contradictory spots, or none>`. Don't paste the graph.
