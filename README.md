<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logos/banner-dark.svg">
  <img src="logos/banner.svg" alt="/anki-deck: Generate high-quality Anki decks from textbooks, slides, or notes." width="100%">
</picture>

A skill for [Claude Code](https://claude.com/claude-code): instructions and scripts that Claude follows when you ask it for flashcards. It turns textbooks, lecture slides, papers and notes into Anki decks. It can also take over a deck you already have and clean it up, without losing your review history.

Ask an LLM to "make flashcards from this chapter" and you tend to get cards that are wordy, ambiguous and redundant. You pay for that on every review, for as long as you keep the deck. This skill does more work up front so you pay less later. It maps the source into a claim graph (single-fact statements, linked by how they depend on each other), writes cards from that graph following Andy Matuschak's [prompt-writing principles](https://andymatuschak.org/prompts), checks every card for ambiguity, and then uses your own Anki review history to decide which cards to keep active.

## Before and after

**Before:** ask for flashcards on Bayes' rule and you typically get a card like this:

> **Q:** What is Bayes' rule?
>
> **A:** If $`B_1, \dots, B_n`$ form a partition of the outcome space and $A$ is an event with $P(A)>0$, then $`P(B_i|A) = \frac{P(A|B_i)P(B_i)}{P(A|B_1)P(B_1) + \cdots + P(A|B_n)P(B_n)}`$. The $`P(B_i)`$ are the prior probabilities, the $`P(A|B_i)`$ are the likelihoods, and the $`P(B_i|A)`$ are the posterior probabilities.

It's correct, but it can't be reviewed in a few seconds, and it's hard to say whether you got it right.

**After:** this skill splits the same material into short cards, each testing one idea. These come from a deck it built from a probability textbook:

| Prompt | Answer |
|---|---|
| Bayes' rule goal: the posteriors are expressed in terms of which two inputs? | The priors and the likelihoods. |
| Rare disease, reliable test: why can a positive result still leave the disease unlikely? (reason) | Low prior (base rate): false positives from the many healthy people are comparable in number to true positives from the few diseased. |
| Bayes-type problem with no stated prior: answering with equal likelihood of each first-stage result silently assumes what? | That every first-stage result was equally likely a priori. |
| Sequential updating with Bayes' rule: what serves as the prior for the next observation? | The posterior from the previous observation. |
| Bayes' rule: which reduced versions of the priors and likelihoods are sufficient? (odds form) | Only the prior odds ratios and the likelihood ratios. |

Each one reads in a few seconds. Some go beyond the text: procedures the book leaves implicit, and connections between sections.

## Install

With git:

```sh
git clone https://github.com/samnystrom/claude-anki-deck.git ~/.claude/skills/anki-deck
```

Without git:

1. [Download the ZIP](https://github.com/samnystrom/claude-anki-deck/archive/refs/heads/main.zip) and unzip it.
2. Rename the unzipped folder from `claude-anki-deck-main` to `anki-deck`.
3. Move it into the `.claude/skills` folder in your home folder, creating `skills` if it doesn't exist:
   - macOS: `/Users/<you>/.claude/skills/`. In Finder, press Cmd+Shift+. to show hidden folders like `.claude`.
   - Windows: `C:\Users\<you>\.claude\skills\`.
   - Linux: `/home/<you>/.claude/skills/`. Press Ctrl+H in most file managers to show hidden folders.
4. Check that `SKILL.md` is directly inside `anki-deck`, not inside another folder within it.

Alternatively, you can ask Claude Code to install it for you: "Install the skill from https://github.com/samnystrom/claude-anki-deck". It can also install the Python requirements below.

You need:
- [Claude Code](https://claude.com/claude-code),
- Anki desktop,
- Python 3 with `genanki` (`pip install genanki`), to build the `.apkg`,
- `mutool` (MuPDF) or Poppler's `pdftoppm`/`pdftotext`, if your sources are PDFs,
- FSRS (Anki's newer scheduler, turned on in deck options), only for the optional tiering step.

## Use

Ask Claude for flashcards in plain words, for example "make an Anki deck from chapter 4 of this PDF" or "clean up my Spanish deck", or type `/anki-deck`. The skill explains its plan and asks a few setup questions, including where to keep the deck and which models to use in the large, medium and small roles (for example Opus, Sonnet and Haiku). It then checks in with you at three points: to review the claim graph, to look at sample cards, and to decide which cards to keep active.

The deck folder (by default, a new folder in the one you run Claude Code from) contains:
- `graph/`: the claim graph for each unit, kept so later revisions can build on it,
- `cards/`: the cards, one JSONL file per unit,
- `build/<deck>.apkg`: import it in Anki with "Update notes: If newer". Card IDs stay fixed, so you can edit, rebuild and re-import without losing review history,
- `checks/`: lint reports, ambiguity-check results and a usage log.

## Cost

A full run spawns many subagents, and on a long source it can use a lot of tokens. Per-stage cost hasn't been measured yet; each run logs its usage to `checks/usage.jsonl`.

It should still cost far less than pasting a PDF into a conversation and asking for flashcards. In that approach, an expensive model has the full source in its context, and every follow-up message sends it again. Here, small and cheap models do the bulk reading and checking, and a medium model writes the graph and the cards. The top-level agent only reads compact summaries, and scripts do the mechanical checks.

## How it works

1. **Notes:** small models read the source and turn it into structured notes, one unit at a time.
2. **Claim graph:** a medium model extracts atomic facts, procedures and connections. You review the graph.
3. **Cards:** a medium model writes cards from the graph. It does one unit first, so you can check the style.
4. **Ambiguity check:** a small model sees only the cards' questions, shuffled and without the answers. Cards it can't pin down to one answer get revised.
5. **Build:** scripts lint the cards, check that they cover the graph, and build the `.apkg`.
6. **Tiers (optional):** after you review a sample of about 50 cards, a script uses your FSRS data to chart value against review time. You then choose which cards are core, extra or cut.

You choose which models fill the large, medium and small roles, so the skill isn't tied to particular models. `SKILL.md` describes the workflow, `references/` holds the subagent briefs and the graph schema, and `scripts/deckkit.py` and `scripts/frontier.py` handle linting, building and the value-versus-review-time chart.

## Status

This is a personal tool. So far it has been used on a vector calculus textbook and a probability textbook, so expect rough edges with other kinds of material.

## License

ISC. See [LICENSE](LICENSE). The exception is `references/matuschak-prompts.md`, Andy Matuschak's essay, which is CC BY-NC 4.0.
