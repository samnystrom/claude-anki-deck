<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logos/banner-dark.svg">
  <img src="logos/banner.svg" alt="/anki-deck: Any source in, a lean deck out." width="100%">
</picture>

A Claude Code skill that turns textbooks, lecture slides and notes into Anki decks you can actually review quickly. It also adopts and cleans up decks you already have, without losing review history.

It follows Andy Matuschak's [prompt-writing principles](https://andymatuschak.org/prompts). Cards are written from a graph of atomic claims rather than straight from the text, and each card is checked by an agent that sees only the question, to catch ambiguity.

## Install

```sh
git clone <this repo> ~/sources/anki-deck
ln -s ~/sources/anki-deck ~/.claude/skills/anki-deck
```

Requirements:
- Python 3,
- `mutool` (MuPDF), for PDFs,
- `genanki` (`pip install genanki`), only for building the `.apkg`.

## Use

Ask Claude for flashcards: "make an Anki deck from chapter 4 of this PDF", or "clean up my Spanish deck". The skill explains its plan and asks a few setup questions. It checks in with you at the graph review, on sample cards, and on which cards to keep active.

## How it works

1. **Notes:** cheap agents turn source pages into structured notes.
2. **Claim graph:** atomic facts, procedures and connections, which you review.
3. **Cards:** written from the graph, one unit first so you can check the style.
4. **Blind check:** an agent sees only each card's question, and ambiguous cards get revised.
5. **Build:** scripts lint everything and build the `.apkg`. Card IDs are stable, so re-importing keeps your review history.
6. **Tiers (optional):** after you've reviewed a sample, chart value against review time and choose core, extra and cut tiers.

Model tiers are abstract (large, medium, small), so it isn't tied to particular models.

## Layout

- `SKILL.md`: the workflow Claude follows.
- `references/`: subagent briefs, the graph schema, and the prompt-writing principles.
- `scripts/deckkit.py`: graph, stamp, lint, coverage, import/sync and build.
- `scripts/frontier.py`: the value-versus-review-time frontier, from your FSRS data.

## License

ISC. See [LICENSE](LICENSE). The exception is `references/matuschak-prompts.md`, Andy Matuschak's essay, which is CC BY-NC 4.0.
