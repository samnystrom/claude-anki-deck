# Adopting and revising an existing deck

Read this when the deck already exists, whether the skill built it or not. Stage numbers refer to SKILL.md. The cards already carry review history, so the history rules in SKILL.md apply from the first step.

1. **Sync from Anki first, every time.** The user may have edited cards in Anki since the last build. Ask for their Anki **profile**, the **root deck** name and where to keep the deck folder (default as in stage 1), and take a **snapshot**: `python3 <skill>/scripts/deckkit.py snapshot --profile ~/.local/share/Anki2/<profile> --out <file>`. It's safe while Anki is open. Never copy `collection.anki2` by hand.
   - **First adoption:** `deckkit.py <deck> import --anki <snapshot> --root "<Deck name>"` (`--units-at-depth N` cuts unit paths at depth N below the root; the default is one unit per leaf subdeck; `--force` overwrites existing `cards/` files, so use it only on purpose). This creates `deck.json`, `cards/<unit>.jsonl` (one unit per subdeck) and `notetypes.json`. The original note types are preserved, so the rebuilt notes update in place.
   - **Later revisions:** `import --sync` merges Anki's current text into the card files by guid. It keeps `tests`, `answer_type`, `tier` and the rest, and reports notes that are new in Anki or have gone missing.
2. **Source.** Extract it, or have notes taken, as in stage 1; of the stage 1 questions, ask only background and mode, purpose, scope and models. If there is no source, the graph builder works from the cards plus general knowledge of the subject and proposes the claims a complete treatment would include (`"src": "cards"` or `"inferred"`; `graph-brief.md`, *cards as source*).
3. **Graph** (stage 2), then **review** with the user (stage 3). Without a source, the user approves the topic outline before any gap card is written.
4. **Map** the existing cards onto the graph with a small-tier mapper (`mapper-brief.md`). This adds `tests` and `answer_type`, and reports **coverage gaps** and cards that test nothing worth knowing.
5. **Blind check and revise the existing cards** (stage 5). The usual problems in a legacy deck are ambiguity and unfactored cards.
6. **Fill the gaps.** A card writer (stage 4) writes cards only for the gaps the user wants filled, and adds `skip` reasons for the rest.
7. `stamp`, `lint`, `coverage` and `build`. Then the user imports with **Update notes: If newer**, and deletes anything tagged `DELETE_ME`.

For later revisions, sync (step 1), then start with the **graph**: update claims, retire ones that no longer hold, run `coverage` for stale and uncovered items, and rewrite only what it flags.
