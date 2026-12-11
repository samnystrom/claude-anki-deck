# Prompt-writing principles: a distilled checklist

Distilled from Andy Matuschak, "How to write good prompts: using spaced repetition to create understanding" (2020), CC BY-NC 4.0. The full text is in `matuschak-prompts.md`.

The mechanism is retrieval practice: pulling an answer from memory strengthens it, and rereading doesn't. Taken together, the prompts should make you retrieve every key detail, and go beyond the page to connections and implications.

**★★ = most important.** These are where AI-written cards fail most often. **★ = important.** **⚠︎ = needs adapting when an AI writes the cards.**

## A. The five properties, and scope
1. ★★ **Focused: one detail at a time.** A prompt asking for several things dulls concentration and gets partial retrievals, and you can't tell which part you missed. If the answer holds two things that can be forgotten independently, it's two cards. (Example: raindrop impressions → "soft sediment" and "subaerial environment" are two separate cards.)
2. ★★ **Precise: clear about what it asks.** Vague questions get vague answers. The reader must know *what* is asked and *what kind* of answer is wanted, from the front alone. Name the aspect ("…about the sediment?"), signal unusual answer types ("(term)"), and replace words like "indicate", "significance" or "role" with the specific thing asked.
3. ★ **Consistent: the same answer every time.** Prompts with several valid answers cause retrieval-induced forgetting. Add context until only one answer fits.
4. ★ **Tractable: you can almost always answer it.** If a card is hard, break it down further or add a cue in parentheses.
5. ★ **Effortful: real recall.** The answer mustn't be inferable from the wording, and cues mustn't give it away.
6. ★ **Most failures come from a scope that's too broad.** Break knowledge into its components first (the claim graph), then write prompts for the components.

## B. Factual knowledge
7. Simple facts: ask one thing. Pair important facts with an explanation prompt ("why…?"), worded so that only one reason fits.
8. Closed lists: one cloze per item, keeping the order fixed so you learn the list's shape. Add "why" prompts for the items.
9. Cues and mnemonics: a cue is fine if real recall remains. A mnemonic belongs in parentheses on the answer side, for arbitrary facts.
10. Interpretation: capture the general knowledge, not one source's quirks (a ratio, not "this recipe's 2 lbs").
11. "Write more prompts than feels natural." Coarse prompts don't reduce what must be learned. ⚠︎ For AI writers the opposite risk dominates, over-granularity. Each card must earn its place (SKILL.md stage 4). This point means: don't merge independent ideas to save cards.
12. Familiarity sets the size of a chunk: fewer prompts for familiar material, bigger chunks as expertise grows.

## C. Procedural knowledge
13. Pick out the keywords: the important verbs, conditions and adverbs. Skip the obvious steps.
14. Prompt the conditions for moving between steps, and the branch points.
15. Add heads-up prompts (what to expect, gotchas) and a "why" for each step.
16. Mark tentative claims and record where they came from (`src`, `"inferred"`).

## D. Conceptual knowledge: lenses for tracing a concept's edges
17. Attributes and tendencies: what's always, sometimes, or never true.
18. Similarities and differences with neighboring concepts.
19. Parts and wholes: examples, sub-concepts, and the broader category.
20. Causes and effects: what it does, what causes it, and when it's used.
21. Significance and implications: why it matters.
22. ★ **A definition card alone ≠ understanding.** For every *central* concept, write cards from several of the lenses above so that, together, they trace the concept's edges. Spend this effort on hub claims, not leaves.

## E. Open lists and salience
23. Open lists ("ways to use X") work like tags. Write instance → tag prompts and prompts about patterns. A fuzzy "give an example" prompt is weak on its own.
24. Creative prompts ("an answer you haven't given before") are application practice, not retrieval. They're less well understood, so use them sparingly.
25. ⚠︎ Salience prompts keep an idea in view so you use it in your life ("When I notice X, ask Y"). They need the learner's own context, so only write them when the user supplies it.

## F. Litmus tests
26. False positives: avoid long or oddly worded questions that can be pattern-matched, and clozes copied from the source.
27. Avoid binary (yes/no, this-or-that) prompts. Ask for the reason, condition or consequence instead.
28. False negatives: give enough context to rule out other correct answers. State general knowledge generally rather than as one source's version.

## G. Practice
29. ⚠︎ Matuschak recommends writing iteratively, 5–10 prompts per pass. When an AI writes the deck, write thoroughly the first time, but expect the user to add cards as they study, and keep the graph so that's easy.
30. Writing prompts exposes gaps. Note what the source leaves unexplained, and don't invent answers.
31. Revise prompts when reviewing them produces an internal "sigh". Revise holistically, across cards.
32. ⚠︎ What matters most is the learner's emotional connection to the material. Drop cards nobody would miss. That's the justification for every `skip`.
