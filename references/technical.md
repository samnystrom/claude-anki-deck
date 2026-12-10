# Technical sources (math, physics, chemistry, engineering, …)

Load this when the source relies on notation or diagrams: formulas, equations, reaction schemes, structures, circuits. Use the **subject's own notation**, in the form the source uses.

## Extraction
- PDF text extraction garbles notation: integral signs come out as `�`, and fractions, subscripts, charges and spacing are lost. For such pages or scans, use the **note-taking stage** (`notes-brief.md`): a small-tier agent renders every page and writes structured notes with exact LaTeX, so the graph builder reads text, not images. Render command: `mutool draw -q -r 110 -o <deck>/source/img/p<N>.png <pdf> <N>`. 110 dpi is legible and cheap.
- Check that a formula on a card matches the rendered page exactly: signs, constants, orientation conventions, hypotheses, charges and states.

## Notation in Anki (MathJax)
- Inline `\( … \)`, display `\[ … \]`. In JSON the backslashes are doubled. Generating the records from a Python script with raw strings avoids escaping mistakes.
- **Chemistry:** `\( \ce{H2SO4} \)`, `\( \ce{2H2 + O2 -> 2H2O} \)` (mhchem). Reaction conditions go over the arrow: `\ce{A ->[\Delta] B}`. Use names or SMILES in prose where a structure isn't needed.
- **Clozes.** Wrap a *whole* math span in a cloze: `{{c1::\( \nabla\cdot F \)}}`. Never open a cloze inside `\( \)`. Anki ends a cloze at the first `}}`, so math containing `}}` inside a cloze must be written `} }`. `deckkit lint` catches both mistakes.
- `<` and `>` inside math would be parsed as HTML. `deckkit build` converts them to `\lt` and `\gt` automatically, so write them normally.
- Some LaTeX commands aren't in Anki's MathJax (e.g. `\oiint`). Use a fallback such as `\mathop{∯}\nolimits_S` and record the choice in `conventions.md`.

## Diagrams go on cards as images
Anything that exists only as a diagram (structures, mechanisms, circuit diagrams, labelled figures) can't be written in text. Render or crop it from the source page (e.g. `mutool draw -r 200 -o <deck>/media/<name>.png <pdf> <N>`, then crop) and store it in **`<deck>/media/`**.
- Reference it as `<img src="name.png">` in a card field. Names are **flat** (no folders), unique, and descriptive (`sn2-mechanism.png`).
- `deckkit lint` errors on a referenced image that's missing; `deckkit build` packs every referenced file into the `.apkg`.
- Show only what the card needs: crop away the answer and any neighbouring labels, so the image doesn't leak it. Prefer text or `\ce{}` whenever it says the same thing.
- Imported (legacy) cards keep their own media in Anki; the build doesn't touch it.

## Notation conventions
Decide notation once, follow the source's own conventions, put it in `conventions.md` **before** the parallel writers start, and enforce it in the check. Typical decisions:
- how variables, functions, species and named objects are written (e.g. `\vec{F}` or bold; `f_X` and `F_X`; "normal (μ, σ²)"; whether states `(aq)` are shown),
- the names of standard parameters,
- notation for special integrals or operators,
- phrasing for sign and orientation conventions.

Watch for one symbol meaning two things across units, e.g. \(\vec T\) as both a unit tangent and a change-of-variables map.

## Answer-type cues matter more here
In formula-heavy units most answers are formulas, so a card wanting a **term**, a **condition**, a **direction** or a **sign** must say so on the front: "(term)", "(sign)", "(2 conditions)". `deckkit lint` warns when a term, name, condition, number, direction, method or reason card has neither a cue word nor a parenthetical cue on its front.

## Confusable answers
Formula units produce families of answers built from the same symbols (\(M\,dx+N\,dy\) vs. \(-N\,dx+M\,dy\), \(N_x-M_y\) vs. \(M_x+N_y\)). Carded separately, they interfere: the learner can't keep track of which belongs to which prompt. In one vector-calculus unit, 23 of 102 cards were like this, yet the knowledge was two canonical pairs (circulation; flux/divergence). Card the canonical forms with the meaning in the answer ("\(N_x-M_y\), the scalar curl"), card the **generator rule** for the variants (rotate \((dx,dy)\) to \((dy,-dx)\)) and skip the variants, and add a discrimination card for the pair. `deckkit lint` warns on clusters.

## Mapping to the claim graph
- **Theorem or law → `argument`.** Each hypothesis is a premise, with `requires` edges to the hypothesis claims; the result is the conclusion. Cards: the conclusion; each hypothesis (cloze list, fixed order); "why is hypothesis H needed?"
- **Counterexample → `counterargument`** with an `attacks` edge to the hypothesis it shows is necessary. Cards: "drop H: what goes wrong (example)?"
- **Proof or derivation → `argument`** chain. Card only the *key idea*. Individual algebra steps and index bookkeeping almost never earn a card.
- **Computation method or mechanism → `procedure`.** Turn worked examples into procedure claims; never card the specific example. Method-choice decisions (`decision` and `alternative_to` + `prefer_when`) are among the highest-value cards. A reaction mechanism is a procedure whose steps have `because` edges (why this bond breaks first).
- **Formula or equation → `fact`** (answer type `formula`). Cloze the *meaningful* piece, e.g. the speed factor \(\|\vec x'(t)\|\), not arbitrary symbols. Keep the general formula and skip special cases that can be derived in seconds.
- **Analogies across dimensions or units** (arclength ↔ surface area, Green ↔ Stokes ↔ Gauss) → `analogous_to` / `generalizes` edges. These are good understanding cards.

## Pitfall cards
Errors that produce wrong answers deserve cards, framed situation-first:
- signs and orientation (which way a normal points, clockwise vs. counterclockwise),
- absolute values (\(|g|\) when pulling a scalar out of a norm),
- singularities inside the region when applying a theorem,
- hypotheses silently violated.
