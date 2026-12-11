# How the value frontier is computed (stage 7)

Read this before explaining the chart or the model behind it to the user. `scripts/frontier.py` does all of it.

- **Cost** = expected reviews over the horizon, from a Monte Carlo FSRS simulation with the user's own parameters and each card's difficulty, × the user's seconds per review (first exposure, success, failure).
  - Horizons run from 1 day to 5 years. All cards are assumed introduced within the horizon, evenly spread (new-card limit = cards ÷ days).
  - A card's first-day cost is the user's measured number of introduction-day reviews (learning steps; more after an Again than a Good) × their median learning-step time. Later costs are the FSRS reviews inside the horizon, each lapse adding the measured same-day relearning reviews.
  - Difficulty is the card's own FSRS value if it has one, otherwise predicted from similar cards. After a brevity pass, card length barely affects time; failures dominate cost.
- **Value** of an item = (need/3) × (forget_cost/3), separately for exam and for understanding, then adjusted:
  - × (1 + β·centrality), where centrality comes from how many claims use or require the item,
  - × (1 − δ·derivable/3), only when the items it derives from are already covered,
  - the k-th card on the same item adds only α^k of its value.
- **Calibration.** The user's value flags (`low_value`, `high_value`) calibrate α, β and δ. If the user has no high-value flag, unflagged counts as good. Other flag roles don't feed calibration.
- **Two frontiers.** Cards are ordered greedily by marginal value per second. The **core** boundary is read from the **exam-value** curve and the **extra** boundary from the **total-value** curve.
- **The page** shows value coverage against minutes per day, a horizon selector, draggable core and extra boundaries, and the cards just inside and outside each boundary.
