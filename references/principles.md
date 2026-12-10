# Prompt-writing principles: a distilled checklist

Distilled from Andy Matuschak, "How to write good prompts: using spaced repetition to create understanding" (2020), CC BY-NC 4.0. The full text is in `matuschak-prompts.md`.

**★★ = most important.** These are where AI-written cards fail most often. **★ = important.** **⚠︎ = needs adapting when an AI writes the cards.**

## A. Frame
1. A prompt is a task you give your future self. Designing prompts means designing tasks.
2. The mechanism is retrieval practice: pulling an answer from memory strengthens it, and rereading doesn't. Taken together, the prompts should make you retrieve every key detail.
3. Writing prompts is like translating, not transcribing. Good prompts go beyond the page to connections and implications.

## B. The five properties, and scope
4. ★★ **Focused: one detail at a time.** A prompt asking for several things dulls concentration and gets partial retrievals, and you can't tell which part you missed. If the answer holds two things that can be forgotten independently, it's two cards. (Example: raindrop impressions → "soft sediment" and "subaerial environment" are two separate cards.)
5. ★★ **Precise: clear about what it asks.** Vague questions get vague answers. The reader must know *what* is asked and *what kind* of answer is wanted, from the front alone. Name the aspect ("…about the sediment?"), signal unusual answer types ("(term)"), and replace words like "indicate", "significance" or "role" with the specific thing asked.
6. ★ **Consistent: the same answer every time.** Prompts with several valid answers cause retrieval-induced forgetting. Add context until only one answer fits.
7. ★ **Tractable: you can almost always answer it.** If a card is hard, break it down further or add a cue in parentheses.
8. ★ **Effortful: real recall.** The answer mustn't be inferable from the wording, and cues mustn't give it away.
9. ★ **Most failures come from a scope that's too broad.** Break knowledge into its components first (the claim graph), then write prompts for the components.

## C. Factual knowledge
10. Simple facts: ask one thing. Pair important facts with an explanation prompt ("why…?"), worded so that only one reason fits.
11. Closed lists: one cloze per item, keeping the order fixed so you learn the list's shape. Add "why" prompts for the items.
12. Cues and mnemonics: a cue is fine if real recall remains. A mnemonic belongs in parentheses on the answer side, for arbitrary facts.
13. Interpretation: capture the general knowledge, not one source's quirks (a ratio, not "this recipe's 2 lbs").
14. "Write more prompts than feels natural." Coarse prompts don't reduce what must be learned. ⚠︎ For AI writers the opposite risk dominates, over-granularity. Each card must earn its place (SKILL.md stage 3). This point means: don't merge independent ideas to save cards.
15. Familiarity sets the size of a chunk: fewer prompts for familiar material, bigger chunks as expertise grows. This is why the skill asks for the learner's assumed background.

## D. Procedural knowledge
16. Pick out the keywords: the important verbs, conditions and adverbs. Skip the obvious steps.
17. Prompt the conditions for moving between steps, and the branch points.
18. Add heads-up prompts (what to expect, gotchas) and a "why" for each step.
19. Mark tentative claims and record where they came from (`src`, `"inferred"`).

## E. Conceptual knowledge: lenses for tracing a concept's edges
20. Attributes and tendencies: what's always, sometimes, or never true.
21. Similarities and differences with neighboring concepts.
22. Parts and wholes: examples, sub-concepts, and the broader category.
23. Causes and effects: what it does, what causes it, and when it's used.
24. Significance and implications: why it matters.
25. ★ **A definition card alone ≠ understanding.** For every *central* concept, write cards from several of the lenses above so that, together, they trace the concept's edges. Spend this effort on hub claims, not leaves.

## F. Open lists and salience
26. Open lists ("ways to use X") work like tags. Write instance → tag prompts and prompts about patterns. A fuzzy "give an example" prompt is weak on its own.
27. Creative prompts ("an answer you haven't given before") are application practice, not retrieval. They're less well understood, so use them sparingly.
28. ⚠︎ Salience prompts keep an idea in view so you use it in your life ("When I notice X, ask Y"). They need the learner's own context, so only write them when the user supplies it.

## G. Litmus tests
29. False positives: avoid long or oddly worded questions that can be pattern-matched, and clozes copied from the source.
30. Avoid binary (yes/no, this-or-that) prompts. Ask for the reason, condition or consequence instead.
31. False negatives: give enough context to rule out other correct answers. State general knowledge generally rather than as one source's version.

## H. Practice
32. ⚠︎ Matuschak recommends writing iteratively, 5–10 prompts per pass. When an AI writes the deck, write thoroughly the first time, but expect the user to add cards as they study, and keep the graph so that's easy.
33. Writing prompts exposes gaps. Note what the source leaves unexplained, and don't invent answers.
34. Revise prompts when reviewing them produces an internal "sigh". Revise holistically, across cards.
35. ⚠︎ What matters most is the learner's emotional connection to the material. Drop cards nobody would miss. That's the justification for every `skip`.
