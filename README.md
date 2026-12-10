<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logos/banner-dark.svg">
  <img src="logos/banner.svg" alt="/anki-deck: Any source in, a lean deck out." width="100%">
</picture>

A Claude Code skill that turns textbooks, lecture slides, papers and notes into Anki decks. It can also take over a deck you already have and clean it up, without losing your review history.

Ask an LLM to "make flashcards from this chapter" and you tend to get cards that are wordy, ambiguous and redundant. You pay for that on every review, for as long as you keep the deck. This skill does more work up front so you pay less later. It maps the source into a graph of atomic claims, writes cards from that graph following Andy Matuschak's [prompt-writing principles](https://andymatuschak.org/prompts), checks every card for ambiguity, and then uses your own review data to decide which cards are worth keeping active.

## Before and after

**Before:** ask for flashcards on Stokes's theorem and you typically get a card like this:

> **Q:** What does Stokes's theorem state?
>
> **A:** Let $S$ be a bounded, piecewise smooth, oriented surface whose boundary $\partial S$ consists of finitely many piecewise smooth simple closed curves oriented consistently with $S$, and let $\vec F$ be a $C^1$ vector field on an open set containing $S$. Then $`\oint_{\partial S}\vec F\cdot d\vec s=\iint_S\nabla\times\vec F\cdot d\vec S.`$

**A:** Let $S$ be a bounded, piecewise smooth, oriented surface whose boundary $\partial S$ consists of finitely many piecewise smooth simple closed curves oriented consistently with $S$, and let $\vec F$ be a $C^1$ vector field on an open set containing $S$. Then $`\oint_{\partial S}\vec F\cdot d\vec s=\iint_S\nabla\times\vec F\cdot d\vec S.`$

It's correct, but it can't be reviewed in a few seconds, and it's hard to say whether you got it right.

**After:** this skill splits the same material into short cards, each testing one idea. These come from a deck it built from a vector calculus textbook:

| Prompt | Answer | Kind |
|---|---|---|
| Stokes: $`\oint_{\partial S}\vec F\cdot d\vec s=`$? | $`\iint_S(\nabla\times\vec F)\cdot d\vec S`$ | Theorem |
| $`\dfrac{-y\,\vec\imath+x\,\vec\jmath}{x^2+y^2}`$ on the unit disk: curl $\vec 0$, circulation $2\pi$. Why no contradiction with Stokes? | It's undefined at the origin, which lies on $S$. | Hypothesis |
| Stokes: $`\iint_S\nabla\times\vec F\cdot d\vec S`$ and $`\oint_{\partial S}\vec F\cdot d\vec s`$ both look hard. Strategy? | Swap $S$ for a simpler surface with the same boundary and direction (often a flat disk). | Procedure |
| Stokes intuition: add circulations around tiny patches tiling $S$. Why does only $\partial S$ survive? | Shared interior edges are traversed both ways and cancel. | Intuition |
| Stokes with $`\vec F=\nabla f`$: value of both sides? | $0$: $`\nabla\times\nabla f=\vec 0`$, and $`\oint\nabla f\cdot d\vec s=0`$. | Connection |

Each one reads in a few seconds. Some go beyond the text: procedures the book leaves implicit, and connections between sections.

## Results

On that deck (about 1,000 cards across nine textbook sections), the average review time fell from 20–25 seconds per card to about 14, after a rewrite using the rules this skill now follows. In testing, the ambiguity check caught both of the bad cards planted in a sample to test it.

## Install

```sh
git clone https://github.com/samnystrom/claude-anki-deck.git ~/.claude/skills/anki-deck
```

You need:
- [Claude Code](https://claude.com/claude-code),
- Anki desktop,
- Python 3 with `genanki` (`pip install genanki`), to build the `.apkg`,
- `mutool` (MuPDF), if your sources are PDFs,
- FSRS turned on in Anki, only for the optional tiering step.

## Use

Ask Claude for flashcards in plain words, for example "make an Anki deck from chapter 4 of this PDF" or "clean up my Spanish deck". The skill explains its plan and asks a few setup questions, including which models to use. It then checks in with you at three points: to review the claim graph, to look at sample cards, and to decide which cards to keep active.

You get a deck folder containing:
- `graph/`: the claim graph for each unit, kept so later revisions can build on it,
- `cards/`: the cards, one JSONL file per unit,
- `build/<deck>.apkg`: import it in Anki with "Update notes: If newer". Card IDs stay fixed, so you can edit, rebuild and re-import without losing review history,
- `checks/`: lint reports, ambiguity-check results and a usage log.

## Cost

A full run spawns many subagents, and on a long source it can use a lot of tokens. Per-stage cost hasn't been measured yet; each run logs its usage to `checks/usage.jsonl`.

It should still cost far less than pasting a whole PDF into a conversation and asking for flashcards. In that approach, an expensive model holds the entire source in context, and every follow-up message sends it again. Here, small and cheap models do the bulk reading and checking, and a medium model writes the graph and the cards. The top-level agent only reads compact summaries, and scripts do the mechanical checks.

## How it works

1. **Notes:** small models read the source and turn it into structured notes, one unit at a time.
2. **Claim graph:** a medium model extracts atomic facts, procedures and connections. You review the graph.
3. **Cards:** a medium model writes cards from the graph. It does one unit first, so you can check the style.
4. **Ambiguity check:** a small model sees only the cards' questions, shuffled and without the answers. Cards it can't pin down to one answer get revised.
5. **Build:** scripts lint the cards, check that they cover the graph, and build the `.apkg`.
6. **Tiers (optional):** after you review a sample of about 50 cards, a script uses your FSRS data to chart value against review time. You then choose which cards are core, extra or cut.

You choose which models fill the large, medium and small tiers, so the skill isn't tied to particular models. `SKILL.md` describes the workflow, `references/` holds the subagent briefs and the graph schema, and `scripts/deckkit.py` and `scripts/frontier.py` do the mechanical work.

## Status

This is a personal tool. So far it has been used on a vector calculus textbook and a probability textbook, so expect rough edges with other kinds of material.

## License

ISC. See [LICENSE](LICENSE). The exception is `references/matuschak-prompts.md`, Andy Matuschak's essay, which is CC BY-NC 4.0.
