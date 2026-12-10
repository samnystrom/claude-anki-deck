# Note-taker brief (template, small tier)

Spawn one per unit when the source is a scan, has noisy OCR, or is math-heavy, so the graph builder can read text instead of page images.

The note-taker writes **faithful structured notes**, not a verbatim copy. The deck needs the *content*: every definition, statement, condition, formula, procedure and named result, with its page. It doesn't need the author's prose, so notes lose nothing the deck uses, and they're easier for the graph builder to factor. If an agent still declines, skip this stage and let the graph builder read the rendered pages directly. Fill in every `<…>` placeholder: `<book or source>`, `<first>`, `<last>`, `<source pdf>`, `<deck>`, `<unit-id>`.

---

You're taking study notes for a learner who is building flashcards from **their own copy** of <book or source>. The notes are a private intermediate: the next agent turns them into a graph of atomic claims, and they're never published. Cover PDF pages **<first>–<last>** of `<source pdf>`, and write the notes to `<deck>/source/<unit-id>.txt`. First `mkdir -p <deck>/source/img`, create the txt file, then append each page's block as soon as it's done, so a crash loses at most one page.

For each page N, in order:
1. Render it with `mutool draw -q -r 110 -o <deck>/source/img/p<N>.png <source pdf> <N>`, and read the image. If `mutool` is missing, use `pdftoppm -r 110 -png -f N -l N`; if neither works, stop and report it.
2. Write `=== [PAGE <N>] ===`, using the **PDF** page number N, not the number printed on the page. Then write notes for everything on that page, as short entries:

```
## <section or subsection heading>
- DEFINITION <label as printed, if any>: <term> — <precise statement in your own words>
- THEOREM <label as printed> (<name>): hypotheses: …; conclusion: \[ … \]
- FORMULA: \[ … \]   (what it gives, and when it applies)
- PROCEDURE (from <Example k>): <steps, with the conditions for each step>
- RESULT (from <Example k>): <a named or reusable result the example establishes>
- EXAMPLE <k>: <one line: what it computes>   (no worked details)
- REASON / REMARK: <why something holds, a caution, a contrast, a convention>
- FIGURE: <one line: what it shows>
- DATA: <numbers, axis labels, labelled points or values the figure, spectrum, table or titration curve gives>
```

Rules:
- **Complete, but not verbatim.** Every fact, condition, hypothesis, formula, named result, convention and caution on the page gets an entry. In expository text, restate explanations and motivation in your own words, keeping every step of reasoning and every "why". (Worked solutions follow the next rule instead.) Precision beats brevity: never drop a qualifier, a quantifier, a sign, a range or a hypothesis.
- **Notation exactly as in the book, always as LaTeX**, including inline symbols in prose: inline `\( f_Y(y) \)`, display `\[ … \]`. Get subscripts, fractions, absolute values, signs and limits exactly right. Chemistry: `\ce{…}`.
- **Worked examples:** write one `EXAMPLE` line saying what it computes, plus a `RESULT` line only if the result is named or reusable. Write the method as a `PROCEDURE` in **general terms** (for any \( g \), any density), not with the example's specific numbers. Don't reproduce the worked solution.
- **Boxed sidebars** are content: note them under their printed label. When a section carries over onto the next page, continue under its last heading instead of inventing a new one.
- **Keep terms of art and labels exactly** (the names of theorems, examples, boxes and defined terms), since the learner has to produce them. Where the exact wording of a short phrase is itself what must be learned, such as a defining phrase, you may quote that phrase. Keep quotes brief.
- **Uncertainty:** if any symbol or word is unclear, re-render that page once at `-r 200` and look again. If still unclear, write your best reading followed by `[?]`. Never guess silently.
- **Blank, plate-only or unreadable pages:** write the marker, then `[?] unreadable: <reason>` (or `blank`), and continue.
- Skip running heads, page numbers and decorative text.
- **Scope default:** skip the exercises, answer keys and chapter summaries that only restate the text (the user can change this at setup). <Replace with the user's scope decision, e.g. "Stop at the heading 'Exercises'" or "include everything".>

**Reply in at most 3 lines, in this form:** `pages: <n>; [?] marks: <n>; on pages: <list>`.
