#!/usr/bin/env python3
"""frontier: Pareto frontier of value coverage vs. review time for an anki-deck folder.

  frontier.py build     --deck DIR --anki PATH [--units U ...] [--out DIR]
  frontier.py calibrate --deck DIR --anki PATH [--units U ...]
  frontier.py flags     --deck DIR --anki PATH [--units U ...]
  frontier.py apply     --deck DIR --tiers FILE
  frontier.py sample    --deck DIR --anki PATH --unit U [--n 50] [--seed S]

Standard library only. The Anki collection is always opened read-only (pass a copy).
Model: time per review from the deck's own revlog; Monte-Carlo FSRS review counts per
(difficulty, horizon); item values from ratings files; greedy value/cost ordering.
Horizon h: all cards are introduced within h days, evenly spread (new-card limit = cards/h);
a card costs its empirical first-day reviews (learning steps) plus the FSRS reviews, with
empirical same-day relearning reviews per lapse, that fall inside the window left after its
introduction day (averaged over the introduction day).
"""
import argparse, bisect, datetime, heapq, json, math, random, re, sqlite3, struct, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deckkit  # noqa: E402

HORIZONS = [1, 3, 7, 14, 30, 90, 180, 365, 730, 1825]
DAY_MS = 12 * 3600 * 1000  # reviews this soon after a card's first one count as its first day (learning steps)
DGRID = [1 + 0.5 * i for i in range(19)]
CAP_S = 59.5
DEFAULT_W = [0.2172, 1.1771, 3.2602, 16.1507, 7.0114, 0.57, 2.0966, 0.0069, 1.5261, 0.112, 1.0178,
             1.849, 0.1133, 0.3127, 2.2934, 0.2191, 3.0004, 0.7536, 0.3332, 0.1437, 0.2]
# Relations whose in-edges signal that a claim is central (not graph-schema's informative/structural split for coverage).
CENTRALITY_RELS = {"uses", "requires", "assumes", "because", "supports", "implies", "generalizes"}
DEFAULT_PARAMS = {"beta": 0.5, "delta": 0.7, "alpha": 0.4}
TIERS = ("core", "extra", "cut")


def warn(msg):
    print(f"WARNING: {msg}", file=sys.stderr)


# ------------------------------------------------------------------ Anki access
def open_ro(path):
    return sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro", uri=True)


def _varint(b, i):
    v = s = 0
    while True:
        x = b[i]; i += 1
        v |= (x & 127) << s; s += 7
        if x < 128:
            return v, i


def parse_pb(b):
    """Top-level protobuf fields -> [(field, wiretype, value)]. Raises on malformed input."""
    i, out = 0, []
    while i < len(b):
        k, i = _varint(b, i)
        f, w = k >> 3, k & 7
        if w == 0:
            v, i = _varint(b, i)
        elif w == 2:
            n, i = _varint(b, i)
            v = b[i:i + n]
            if len(v) != n:
                raise ValueError("truncated")
            i += n
        elif w == 5:
            v = struct.unpack("<f", b[i:i + 4])[0]; i += 4
        elif w == 1:
            v = b[i:i + 8]; i += 8
        else:
            raise ValueError(f"wire type {w}")
        out.append((f, w, v))
    return out


def decode_config(blob):
    """-> (weights or None, retention or None)."""
    weights = retention = None
    for f, w, v in parse_pb(blob):
        if w == 2 and len(v) % 4 == 0 and len(v) // 4 in (17, 19, 21):
            fl = list(struct.unpack(f"<{len(v)//4}f", v))
            if all(math.isfinite(x) and abs(x) < 1000 for x in fl) and \
                    (weights is None or len(fl) > len(weights)):
                weights = fl
        elif w == 5 and retention is None and 0.7 <= v <= 0.97:
            retention = v
    return weights, retention


def load_fsrs_params(con, config_ids):
    """Pick the deck config used by the deck's cards if decodable; else any; else defaults."""
    rows = {r[0]: r[1] for r in con.execute("select id, config from deck_config")}
    order = [i for i in config_ids if i in rows] + [i for i in rows if i not in config_ids]
    w = ret = None
    src = None
    for cid in order:
        try:
            ww, rr = decode_config(rows[cid])
        except Exception:
            continue
        if ww is not None and w is None:
            w, src = ww, cid
        if rr is not None and ret is None:
            ret = rr
        if w is not None and ret is not None:
            break
    if w is None:
        warn("could not decode FSRS weights; using FSRS-6 defaults")
        w, src = list(DEFAULT_W), "default"
    if ret is None:
        warn("could not decode desired retention; using 0.9")
        ret = 0.9
    return w, ret, src


def deck_config_ids(con, dids):
    ids = defaultdict(int)
    for did, in con.execute("select distinct did from cards"):
        if did not in dids:
            continue
        r = con.execute("select kind from decks where id=?", (did,)).fetchone()
        try:
            for f, w, v in parse_pb(r[0]):
                if f == 1 and w == 2:
                    for f2, w2, v2 in parse_pb(v):
                        if f2 == 1 and w2 == 0:
                            ids[v2] += 1
        except Exception:
            pass
    return [k for k, _ in sorted(ids.items(), key=lambda kv: -kv[1])]


def median(xs):
    xs = sorted(xs)
    n = len(xs)
    if not n:
        return None
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def time_medians(revs):
    """revs: list of (cid, id_ms, ease, time_ms). -> dict of times (s) + counts.

    first_day: DIAGNOSTIC ONLY (printed, not used in costs; the cost model uses learning_stats):
    mean total time a new card takes on its introduction day (first view plus
    same-day learning steps). success/failure: medians over later reviews; if there are
    fewer than 20 of those, same-day repeats stand in for them.
    """
    bycard = defaultdict(list)
    for cid, rid, ease, tms, *_ in revs:
        if ease in (1, 2, 3, 4):
            bycard[cid].append((rid, ease, tms))
    first, day_tot = [], []
    later = {"success": [], "failure": []}
    sameday = {"success": [], "failure": []}
    capped = {"first": 0, "success": 0, "failure": 0}
    for cid, rs in bycard.items():
        rs.sort()
        t0 = rs[0][0]
        tot = 0.0
        for i, (rid, ease, tms) in enumerate(rs):
            sec = tms / 1000.0
            if i == 0:
                cat = "first"
            else:
                cat = "failure" if ease == 1 else "success"
            if sec >= CAP_S:
                capped[cat] += 1
            if rid - t0 < DAY_MS:
                tot += min(sec, CAP_S)
                if i == 0:
                    if sec < CAP_S:
                        first.append(sec)
                elif sec < CAP_S:
                    sameday[cat].append(sec)
            elif sec < CAP_S:
                later[cat].append(sec)
        day_tot.append(tot)
    fallback = {"first": 13.5, "success": 10.5, "failure": 22.0}
    med = {"first": median(first) if first else fallback["first"]}
    src = {}
    for k in ("success", "failure"):
        v = later[k] if len(later[k]) >= 20 else later[k] + sameday[k]
        src[k] = "later" if len(later[k]) >= 20 else "same-day"
        med[k] = median(v) if v else fallback[k]
        if not v:
            warn(f"no {k} reviews; using fallback {med[k]}s")
    first_day = sum(day_tot) / len(day_tot) if day_tot else med["first"]
    return {"first": med["first"], "first_day": round(first_day, 3), "success": med["success"],
            "failure": med["failure"], "src": src,
            "n": {"first": len(bycard), "success": len(later["success"]) + len(sameday["success"]),
                  "failure": len(later["failure"]) + len(sameday["failure"])},
            "capped": capped}


def _day(rid):
    """Calendar day of a revlog id (ms), with Anki's default 4 am rollover, local time."""
    return datetime.datetime.fromtimestamp(rid / 1000.0 - 4 * 3600).toordinal()


def learning_stats(revs, tm):
    """Empirical same-day costs from the revlog. revs: (cid, id_ms, ease, time_ms, type).

    learning: per card whose first row is a learn row (type 0), the reviews on that calendar
    day; mean count overall and by first rating, share rated Again, median seconds per review.
    relearning: after a review-phase Again (type 1, ease 1), the same-day type 2/3 rows that
    follow; mean count per lapse and median seconds. Times are capped at CAP_S.
    """
    bycard = defaultdict(list)
    for cid, rid, ease, tms, typ in revs:
        if ease in (1, 2, 3, 4):
            bycard[cid].append((rid, ease, min(tms / 1000.0, CAP_S), typ))
    fd_counts, by_first, fd_times, fd_again, fd_total = [], defaultdict(list), [], 0, 0
    re_counts, re_times = [], []
    for rs in bycard.values():
        rs.sort()
        if rs[0][3] == 0:
            d0 = _day(rs[0][0])
            day = [r for r in rs if _day(r[0]) == d0]
            fd_counts.append(len(day)); by_first[rs[0][1]].append(len(day))
            fd_times += [r[2] for r in day]
            fd_again += sum(1 for r in day if r[1] == 1); fd_total += len(day)
        for i, (rid, ease, sec, typ) in enumerate(rs):
            if typ == 1 and ease == 1:
                dd, j, k, ts = _day(rid), i + 1, 0, []
                while j < len(rs) and rs[j][3] in (2, 3) and _day(rs[j][0]) == dd:
                    k += 1; ts.append(rs[j][2]); j += 1
                re_counts.append(k); re_times += ts
    mean = lambda x: sum(x) / len(x)
    if len(fd_counts) >= 10:
        n_all = mean(fd_counts)
        t_learn = median(fd_times)
        n_by = {g: (mean(by_first[g]) if len(by_first[g]) >= 5 else n_all) for g in (1, 2, 3, 4)}
        src_l = "revlog"
    else:
        warn("too few new cards in the revlog for learning stats; assuming 1 review per first day")
        n_all, t_learn, n_by, src_l = 1.0, tm["first"], {g: 1.0 for g in (1, 2, 3, 4)}, "fallback"
    if len(re_counts) >= 10 and re_times:
        n_re, t_re, src_r = mean(re_counts), median(re_times), "revlog"
    else:
        warn("too few lapses in the revlog for relearning stats; assuming 1 same-day follow-up review")
        n_re, t_re, src_r = 1.0, tm["success"], "fallback"
    return {"learn": {"cards": len(fd_counts), "reviews_per_card": round(n_all, 3),
                      "by_first_rating": {str(g): {"n_cards": len(by_first[g]), "reviews": round(n_by[g], 3)} for g in (1, 2, 3, 4)},
                      "again_share": round(fd_again / fd_total, 4) if fd_total else None,
                      "median_s": round(t_learn, 2), "source": src_l},
            "relearn": {"lapses": len(re_counts), "reviews_per_lapse": round(n_re, 3),
                        "median_s": round(t_re, 2), "source": src_r},
            "_n_by": n_by, "_t_learn": t_learn, "_n_re": n_re, "_t_re": t_re}


def rating_dists(revs):
    seen, first, succ = set(), [0] * 4, [0] * 3
    for cid, rid, ease, tms, *_ in sorted(revs, key=lambda r: (r[0], r[1])):
        if ease not in (1, 2, 3, 4):
            continue
        if cid not in seen:
            seen.add(cid); first[ease - 1] += 1
        elif ease >= 2:
            succ[ease - 2] += 1
    if sum(first) == 0:
        first = [1, 1, 6, 2]
    if sum(succ) == 0:
        succ = [1, 8, 1]
    return first, succ


# ------------------------------------------------------------------ FSRS simulation
class FSRS:
    def __init__(self, w, retention):
        if len(w) == 21:
            self.decay = max(0.1, min(0.8, w[20]))
        else:
            self.decay = 0.5
            if len(w) == 17:
                warn("17-weight (FSRS-4.5) config: approximating with FSRS-5 formulas")
                w = list(w) + [0, 0]
        self.w, self.r = w, retention
        self.factor = 0.9 ** (-1 / self.decay) - 1

    def retr(self, t, s):
        return (1 + self.factor * t / s) ** (-self.decay)

    def interval(self, s):
        t = s / self.factor * (self.r ** (-1 / self.decay) - 1)
        return max(1, min(36500, round(t)))

    def d0(self, g):
        return self.w[4] - math.exp(self.w[5] * (g - 1)) + 1

    def next_d(self, d, g):
        w = self.w
        d1 = d - w[6] * (g - 3)
        d1 = d + (d1 - d) * (10 - d) / 9
        d2 = w[7] * self.d0(4) + (1 - w[7]) * d1
        return min(10.0, max(1.0, d2))

    def s_success(self, s, d, r, g):
        w = self.w
        hard = w[15] if g == 2 else 1.0
        easy = w[16] if g == 4 else 1.0
        return s * (1 + math.exp(w[8]) * (11 - d) * s ** (-w[9]) * (math.exp(w[10] * (1 - r)) - 1) * hard * easy)

    def s_fail(self, s, d, r):
        w = self.w
        return min(s, w[11] * d ** (-w[12]) * ((s + 1) ** w[13] - 1) * math.exp(w[14] * (1 - r)))


def build_cost_table(fs, first_dist, succ_dist, tm, ls, n_paths=500, seed=1):
    """-> {D: {H: expected seconds}} for one card introduced evenly over a period of H days.

    Each simulated path costs: day 0 = empirical first-day reviews (by first rating) x median
    learning time; each FSRS review on a later day = success/failure time, a lapse adding the
    empirical relearning reviews on that day. The card's introduction day u is uniform on
    0..H-1, so it has a window w = H-u days (uniform on 1..H); its cost is the cumulative
    cost over the first w days. Cost(H) = mean over w of that cumulative cost.
    """
    rng = random.Random(seed)
    hmax = max(HORIZONS)
    t_ok, t_bad = tm["success"], tm["failure"] + ls["_n_re"] * ls["_t_re"]
    table = {}
    for D in DGRID:
        day = [0.0] * hmax            # mean cost on day offset t, summed over paths
        for _ in range(n_paths):
            g = rng.choices([1, 2, 3, 4], first_dist)[0]
            day[0] += ls["_n_by"][g] * ls["_t_learn"]
            s = max(0.01, fs.w[g - 1])
            d = D
            t = 0
            ivl = fs.interval(s)
            while t + ivl <= hmax - 1:
                t += ivl
                r = fs.retr(ivl, s)
                ok = rng.random() < r
                if ok:
                    g = rng.choices([2, 3, 4], succ_dist)[0]
                    s = max(0.01, fs.s_success(s, d, r, g))
                    day[t] += t_ok
                else:
                    g = 1
                    s = max(0.01, fs.s_fail(s, d, r))
                    day[t] += t_bad
                d = fs.next_d(d, g)
                ivl = fs.interval(s)
        cum, pre, tot = [0.0], [0.0], 0.0   # cum[w]: cost of first w days; pre[H]: sum cum[1..H]
        for w in range(1, hmax + 1):
            cum.append(cum[-1] + day[w - 1] / n_paths)
            pre.append(pre[-1] + cum[w])
        table[D] = {h: pre[h] / h for h in HORIZONS}
    return table


def interp_cost(table, d, h):
    d = min(10.0, max(1.0, d))
    x = (d - 1) * 2
    lo = int(math.floor(x)); hi = min(lo + 1, 18); f = x - lo
    return table[DGRID[lo]][h] * (1 - f) + table[DGRID[hi]][h] * f


# ------------------------------------------------------------------ deck + anki loading
def plain_text(s, n=160):
    s = deckkit.plain(s or "")
    return s if len(s) <= n else s[:n - 1] + "…"


def cloze_count(text):
    return len({m.group(1) for m in deckkit.CLOZE_RE.finditer(text or "")}) or 1


def load_units(deck, units_arg):
    cfg, units, graph, cards = deckkit.load_deck(deck)
    fdir = deck / "frontier"
    use = []
    for u in (units_arg or units):
        if u not in graph:
            warn(f"unit {u} not in deck.json"); continue
        if graph[u] and (fdir / f"ratings-{u}.jsonl").exists():
            use.append(u)
        else:
            print(f"skipping unit {u}: needs graph and ratings file", file=sys.stderr)
    if not use:
        sys.exit("no units with both a graph and a ratings file")
    ratings = {}
    for u in use:
        for r in deckkit.read_jsonl(fdir / f"ratings-{u}.jsonl"):
            ratings[r["id"]] = r
    return cfg, use, graph, cards, ratings


def build_items(graph, units, ratings, params):
    """-> items {id: dict}, covered_always set (known/skipped claims)."""
    claims = {}
    for u in units:
        for c in graph[u]:
            claims[c["id"]] = c
    indeg = defaultdict(int)
    for c in claims.values():
        for e in c.get("edges", []):
            if e.get("rel") in CENTRALITY_RELS:
                indeg[e["to"]] += 1
    raw = {i: math.log1p(n) for i, n in indeg.items()}
    mx = max(raw.values(), default=0) or 1.0
    items, known = {}, set()
    for cid, c in claims.items():
        if c.get("skip") or c.get("known") or c.get("retired"):
            known.add(cid)
        r = ratings.get(cid)
        if r and cid not in known:
            items[cid] = mk_item(r, raw.get(cid, 0) / mx)
        for e in c.get("edges", []):
            eid = deckkit.edge_id(cid, e)
            r = ratings.get(eid)
            if r:
                items[eid] = mk_item(r, 0.0)
    return items, known


def mk_item(r, c):
    f = r.get("forget_cost", 0) / 3
    return {"exam": r.get("exam", 0) / 3 * f, "und": r.get("understanding", 0) / 3 * f, "c": c,
            "der": r.get("derivable", 0) / 3, "from": list(r.get("derivable_from") or [])}


class Valuer:
    def __init__(self, items, known, params):
        self.items, self.known, self.p = items, known, params
        self.count = defaultdict(int)

    def reset(self):
        self.count.clear()

    def _covered(self, i):
        return i in self.known or self.count[i] > 0

    def marginal(self, tests, mode):
        tot = 0.0
        p = self.p
        for t in tests:
            it = self.items.get(t)
            if not it:
                continue
            v = it["exam"] + (it["und"] if mode == "total" else 0.0)
            v *= 1 + p["beta"] * it["c"]
            if it["from"] and all(self._covered(x) for x in it["from"]):
                v *= 1 - p["delta"] * it["der"]
            tot += v * p["alpha"] ** self.count[t]
        return tot

    def add(self, tests):
        for t in tests:
            if t in self.items:
                self.count[t] += 1
            else:
                self.count[t] += 1  # still counts as coverage for derivable_from


def greedy(cards, costs, items, known, params, mode):
    """cards: list of dict with 'tests'. Returns (order, gains) using lazy greedy."""
    V = Valuer(items, known, params)
    heap = [(-V.marginal(c["tests"], mode) / costs[i], i) for i, c in enumerate(cards)]
    heapq.heapify(heap)
    order, gains = [], []
    while heap:
        neg, i = heapq.heappop(heap)
        cur = V.marginal(cards[i]["tests"], mode) / costs[i]
        if heap and cur < -heap[0][0] - 1e-15:
            heapq.heappush(heap, (-cur, i)); continue
        order.append(i); gains.append(cur * costs[i]); V.add(cards[i]["tests"])
    return order, gains


def set_value(order, subset, cards, items, known, params, mode):
    """Value of `subset` (set of indices) added in the sequence given by `order`."""
    V = Valuer(items, known, params)
    tot = 0.0
    for i in order:
        if i in subset:
            tot += V.marginal(cards[i]["tests"], mode); V.add(cards[i]["tests"])
    return tot


# ------------------------------------------------------------------ gathering card data
def gather(deck, args, params_override=None):
    cfg, units, graph, cards_by_unit, ratings = load_units(deck, args.units)
    con = open_ro(args.anki)
    params = dict(DEFAULT_PARAMS)
    pf = deck / "frontier" / "params.json"
    if pf.exists():
        params.update({k: v for k, v in json.loads(pf.read_text()).items() if k in params})
        print(f"using calibrated params from {pf}: {params}")
    if params_override:
        params.update(params_override)
    items, known = build_items(graph, units, ratings, params)

    cards = []
    for u in units:
        for c in cards_by_unit[u]:
            if c.get("delete") or not c.get("guid"):
                continue
            c["_unit"] = u
            cards.append(c)
    # match notes
    guid_nid = {g: n for n, g in con.execute("select id, guid from notes")}
    nid_cards = defaultdict(list)
    for cid, nid, did, ord_, flags, data in con.execute("select id, nid, did, ord, flags, data from cards"):
        nid_cards[nid].append((cid, did, ord_, flags, data))
    dids, deck_cids = set(), set()
    for c in cards:
        nid = guid_nid.get(c["guid"])
        c["_acards"] = nid_cards.get(nid, []) if nid else []
        for cid, did, *_ in c["_acards"]:
            dids.add(did); deck_cids.add(cid)
    # revlog for timing: the selected units if they have enough reviews, else the whole deck
    # (all units), else the whole collection. Other decks can have very different speeds.
    all_cids = set()
    for u2, recs in cards_by_unit.items():
        for c2 in recs:
            nid = guid_nid.get(c2.get("guid"))
            for cid, *_ in (nid_cards.get(nid, []) if nid else []):
                all_cids.add(cid)
    allrev = [(cid, rid, ease, t, ty) for cid, rid, ease, t, ty in
              con.execute("select cid, id, ease, time, type from revlog where type in (0,1,2,3)")]
    unitrev = [r for r in allrev if r[0] in deck_cids]
    deckrev = [r for r in allrev if r[0] in all_cids]
    if len(unitrev) >= 300:
        revs, scope = unitrev, "units"
    elif len(deckrev) >= 100:
        if len(unitrev) < len(deckrev):
            warn(f"only {len(unitrev)} reviews in the selected units; using all {len(deckrev)} deck reviews for timing")
        revs, scope = deckrev, "deck"
    else:
        warn(f"only {len(deckrev)} deck reviews; using whole-collection revlog for timing")
        revs, scope = allrev, "collection"
    tm = time_medians(revs)
    first_d, succ_d = rating_dists(revs)
    ls = learning_stats(revs, tm)
    w, ret, wsrc = load_fsrs_params(con, deck_config_ids(con, dids))
    return dict(cfg=cfg, units=units, graph=graph, cards=cards, ratings=ratings, items=items,
                known=known, params=params, tm=tm, tm_scope=scope, first_d=first_d, succ_d=succ_d,
                w=w, ret=ret, wsrc=wsrc, ls=ls)


def card_difficulties(cards):
    """Per-card list of per-anki-card difficulties (FSRS d, or predicted)."""
    def feat(c):
        return (c.get("answer_type", "other"), c.get("type", "basic"), c.get("tier", "-"))
    studied = {}
    for c in cards:
        ds = []
        for cid, did, ord_, flags, data in c["_acards"]:
            try:
                d = json.loads(data).get("d") if data else None
            except Exception:
                d = None
            ds.append(d)
        c["_ds"] = ds
        real = [d for d in ds if d is not None]
        c["_dmean"] = sum(real) / len(real) if real else None
        if c["_dmean"] is not None:
            studied[id(c)] = c["_dmean"]
    allv = list(studied.values())
    gmean = sum(allv) / len(allv) if allv else 5.0
    groups = defaultdict(list)
    for c in cards:
        if c["_dmean"] is not None:
            groups[feat(c)].append(c["_dmean"])
    for c in cards:
        g = groups.get(feat(c), [])
        pred = (sum(g) + 5 * gmean) / (len(g) + 5)
        n = len(c["_acards"]) or (cloze_count(c.get("text")) if c.get("type") == "cloze" else 1)
        c["_pred_d"] = pred
        c["_ds_full"] = [(d if d is not None else pred) for d in c["_ds"]] + [pred] * (n - len(c["_ds"]))
        c["_has_fsrs"] = c["_dmean"] is not None
    return gmean


def card_costs(cards, table):
    for c in cards:
        c["_cost"] = {}
        for h in HORIZONS:
            tot = 0.0
            for d in c["_ds_full"]:
                tot += interp_cost(table, d, h)
            c["_cost"][h] = tot


def card_tests(c):
    return deckkit.tests_of(c)


# ------------------------------------------------------------------ build
def cmd_build(args):
    deck = Path(args.deck)
    G = gather(deck, args)
    cards = G["cards"]
    gmean = card_difficulties(cards)
    fs = FSRS(G["w"], G["ret"])
    print("simulating FSRS review counts ...")
    table = build_cost_table(fs, G["first_d"], G["succ_d"], G["tm"], G["ls"])
    card_costs(cards, table)
    for c in cards:
        c["tests"] = card_tests(c)
    out = {"title": G["cfg"].get("title", "deck"), "horizons": HORIZONS, "params": G["params"],
           "time": G["tm"], "learning": {k: v for k, v in G["ls"].items() if not k.startswith("_")}, "fsrs": {"weights": G["w"], "retention": G["ret"]},
           "cards": [], "frontiers": {}, "current": {}}
    for c in cards:
        txt = c.get("front") if c.get("type") == "basic" else c.get("text")
        out["cards"].append({"guid": c["guid"], "unit": c["_unit"], "text": plain_text(txt),
                             "tier": c.get("tier"), "n_anki": len(c["_ds_full"]),
                             "d": round(sum(c["_ds_full"]) / len(c["_ds_full"]), 2),
                             "d_pred": not c["_has_fsrs"],
                             "cost": {str(h): round(c["_cost"][h], 2) for h in HORIZONS}})
    n = len(cards)
    cur_core = {i for i, c in enumerate(cards) if c.get("tier") == "core"}
    cur_keep = {i for i, c in enumerate(cards) if c.get("tier") in ("core", "extra")}
    for h in HORIZONS:
        costs = [max(c["_cost"][h], 1e-6) for c in cards]
        fr = {}
        for mode in ("exam", "total"):
            order, gains = greedy(cards, costs, G["items"], G["known"], G["params"], mode)
            tot = sum(gains) or 1.0
            cum_g = cum_m = 0.0
            pct, mins = [0.0], [0.0]
            for i, g in zip(order, gains):
                cum_g += g; cum_m += costs[i] / h / 60
                pct.append(round(100 * cum_g / tot, 3)); mins.append(round(cum_m, 4))
            fr[mode] = {"order": order, "pct": pct, "min": mins, "total_value": tot}
        out["frontiers"][str(h)] = fr
        cur = {}
        for key, mode, sub in (("core", "exam", cur_core), ("keep", "total", cur_keep)):
            if sub:
                v = set_value(fr[mode]["order"], sub, cards, G["items"], G["known"], G["params"], mode)
                cur[key] = {"min": round(sum(costs[i] for i in sub) / h / 60, 4),
                            "pct": round(100 * v / fr[mode]["total_value"], 3), "n": len(sub)}
        out["current"][str(h)] = cur
    outdir = Path(args.out) if args.out else deck / "frontier"
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "frontier.json").write_text(json.dumps(out, ensure_ascii=False))
    (outdir / "frontier.html").write_text(render_html(out))
    nm = sum(1 for c in cards if not c["_acards"])
    print(f"cards: {n} ({n - nm} matched in Anki, {nm} unmatched; {sum(1 for c in cards if c['_has_fsrs'])} with FSRS d)")
    print(f"items: {len(G['items'])}; units: {G['units']}; global mean d {gmean:.2f}")
    print(f"times ({G['tm_scope']}): first day {G['tm']['first_day']:.1f}s (mean, learning steps incl.), first view {G['tm']['first']:.1f}s, success {G['tm']['success']:.1f}s, "
          f"failure {G['tm']['failure']:.1f}s")
    L, R = G["ls"]["learn"], G["ls"]["relearn"]
    print(f"learning (first day, {L['source']}): {L['reviews_per_card']} reviews/card over {L['cards']} cards, "
          f"by first rating " + ", ".join(f"{g}:{v['reviews']} (n={v['n_cards']})" for g, v in L["by_first_rating"].items())
          + f"; Again share {L['again_share']}; median {L['median_s']}s/review")
    print(f"relearning ({R['source']}): {R['reviews_per_lapse']} same-day reviews per lapse over {R['lapses']} lapses, median {R['median_s']}s")
    ncard = sum(c["n_anki"] for c in out["cards"])
    for h in (1, 7, 30, 365):
        print(f"  all {ncard} anki cards, H={h}: {sum(c['_cost'][h] for c in cards) / h / 60:.2f} min/day")
    print(f"wrote {outdir/'frontier.json'} and {outdir/'frontier.html'}")


# ------------------------------------------------------------------ calibrate
def ranks(xs):
    idx = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(idx):
        j = i
        while j + 1 < len(idx) and xs[idx[j + 1]] == xs[idx[i]]:
            j += 1
        for k in range(i, j + 1):
            r[idx[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra); vb = sum((y - mb) ** 2 for y in rb)
    return cov / math.sqrt(va * vb) if va > 0 and vb > 0 else 0.0


FLAG_ROLES = ("low_value", "high_value", "ambiguous", "unclear_answer", "giveaway")
DEFAULT_FLAGS = {1: "low_value", 3: "high_value"}


def flag_roles(deck):
    """Anki flag number -> role, from deck.json 'flags' (default: 1 = low_value, 3 = high_value)."""
    cfg = json.loads((deck / "deck.json").read_text())
    if "flags" not in cfg:
        return dict(DEFAULT_FLAGS)
    out = {}
    for k, v in cfg["flags"].items():
        if v not in FLAG_ROLES:
            sys.exit(f"deck.json flags: unknown role {v!r} (allowed: {', '.join(FLAG_ROLES)})")
        out[int(k)] = v
    return out


def cmd_flags(args):
    """List flagged cards by role; write checks/user-flags.jsonl for the reviser."""
    deck = Path(args.deck)
    fmap = flag_roles(deck)
    cfg, units, graph, cards_by_unit = deckkit.load_deck(deck)   # needs no graph or ratings
    con = open_ro(args.anki)
    guid_nid = {g: n for n, g in con.execute("select id, guid from notes")}
    nid_flags = defaultdict(set)
    for nid, f in con.execute("select nid, flags from cards where flags != 0"):
        nid_flags[nid].add(f & 7)
    rows, counts = [], defaultdict(int)
    for u in (args.units or units):
      for c in cards_by_unit.get(u, []):
        if c.get("delete") or not c.get("guid"):
            continue
        roles = sorted({fmap[f] for f in nid_flags.get(guid_nid.get(c["guid"]), ()) if f in fmap})
        for role in roles:
            rows.append({"guid": c["guid"], "unit": u, "role": role,
                         "front": plain_text(c.get("front") or c.get("text", ""), 200)})
            counts[role] += 1
    rows.sort(key=lambda r: (FLAG_ROLES.index(r["role"]), r["unit"]))
    (deck / "checks").mkdir(exist_ok=True)
    (deck / "checks" / "user-flags.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    for role in FLAG_ROLES:
        print(f"{role}: {counts[role]}")
    print(f"wrote {deck/'checks'/'user-flags.jsonl'} ({len(rows)} rows)")


def cmd_calibrate(args):
    deck = Path(args.deck)
    G = gather(deck, args)
    cards = [c for c in G["cards"] if c["_acards"]]
    card_difficulties(G["cards"])
    fs = FSRS(G["w"], G["ret"])
    table = build_cost_table(fs, G["first_d"], G["succ_d"], G["tm"], G["ls"], n_paths=200)
    card_costs(G["cards"], table)
    fmap = flag_roles(deck)
    in_use = {f for c in cards for _, _, _, f, _ in c["_acards"] if f}
    has_high = any(fmap.get(f) == "high_value" for f in in_use)
    flag_score = {0: 0.5 if has_high else 1.0}
    for f, role in fmap.items():
        if role == "high_value":
            flag_score[f] = 1.0
        elif role == "low_value":
            flag_score[f] = 0.0   # ambiguous / unclear_answer flags say nothing about value
    rows, nflag = [], 0
    for c in cards:
        fl = [flag_score[f] for _, _, _, f, _ in c["_acards"] if f in flag_score]
        if not fl:
            continue  # other flag colours carry no signal for this model
        score = sum(fl) / len(fl)
        if score != flag_score[0]:
            nflag += 1
        c["tests"] = card_tests(c)
        rows.append((c, score))
    if nflag == 0:
        print("no flagged cards; nothing to calibrate (params.json not written)")
        return
    if nflag < 15:
        warn(f"only {nflag} flagged cards; calibration will be noisy")
    best = None
    flags = [s for _, s in rows]
    for beta in (0, .25, .5, 1):
        for delta in (0, .35, .7, 1):
            for alpha in (.2, .4, .6):
                p = {"beta": beta, "delta": delta, "alpha": alpha}
                items, known = build_items(G["graph"], G["units"], G["ratings"], p)
                V = Valuer(items, known, p)
                vps = [V.marginal(c["tests"], "total") / c["_cost"][365] for c, _ in rows]
                rho = spearman(vps, flags)
                if best is None or rho > best[0] + 1e-12:
                    best = (rho, p)
    rho, p = best
    res = dict(p, spearman=round(rho, 4), n=nflag, n_cards=len(rows))
    fdir = deck / "frontier"; fdir.mkdir(exist_ok=True)
    print(f"flagged n={nflag} (of {len(rows)} cards compared); best {p}; Spearman {rho:.3f}")
    # a handful of flags can't support a fit; writing it would silently override the defaults in every build
    if nflag < 15 and not args.force:
        print(f"NOT writing params.json: {nflag} flagged cards < 15 (defaults stay in use; pass --force to write anyway)")
        return
    (fdir / "params.json").write_text(json.dumps(res, indent=1))
    print(f"wrote {fdir/'params.json'}")


# ------------------------------------------------------------------ apply
def cmd_apply(args):
    deck = Path(args.deck)
    tiers = json.loads(Path(args.tiers).read_text())
    bad = {g: t for g, t in tiers.items() if t not in TIERS}
    if bad:
        sys.exit(f"invalid tiers (must be core|extra|cut): {list(bad.items())[:3]}")
    cfg = json.loads((deck / "deck.json").read_text())
    seen = changed = 0
    for u in cfg["units"]:
        p = deck / "cards" / f"{u}.jsonl"
        if not p.exists():
            continue
        recs = deckkit.read_jsonl(p)
        dirty = False
        for r in recs:
            t = tiers.get(r.get("guid"))
            if t is None:
                continue
            seen += 1
            if r.get("tier") != t:
                r["tier"] = t; changed += 1; dirty = True
        if dirty:
            deckkit.write_jsonl(p, recs)
    print(f"matched {seen}/{len(tiers)} guids; changed {changed} tiers")


# ------------------------------------------------------------------ page
def render_html(data):
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return HTML.replace("__TITLE__", re.sub(r"[<>&]", "", data["title"])).replace("__DATA__", blob)


HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Review frontier: __TITLE__</title>
<style>
:root{--bg:#fafaf8;--fg:#1d1d1b;--mut:#6b6b66;--line:#d9d8d2;--card:#fff;--exam:#c2410c;--total:#1d6fa5;--core:#c2410c;--extra:#1d6fa5;--cut:#8a8a84}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#171716;--fg:#ecebe6;--mut:#9b9a94;--line:#3a3a36;--card:#1f1f1d;--exam:#fb923c;--total:#60a5fa;--core:#fb923c;--extra:#60a5fa;--cut:#85857f}}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.45 system-ui,sans-serif}
main{max-width:1000px;margin:0 auto;padding:20px 16px 48px}
h1{font-size:20px;margin:0 0 4px}.sub{color:var(--mut);margin:0 0 16px;font-size:13px}
.bar{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:10px}
select,button{font:inherit;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:6px;padding:5px 10px}
button{cursor:pointer}button:hover{border-color:var(--mut)}
svg{width:100%;height:auto;display:block;background:var(--card);border:1px solid var(--line);border-radius:8px;touch-action:none}
svg text{fill:var(--mut);font-size:11px}.grid{stroke:var(--line);stroke-width:1}
.ce{fill:none;stroke:var(--exam);stroke-width:2}.ct{fill:none;stroke:var(--total);stroke-width:2}
.handle{cursor:ew-resize}.handle:focus{outline:none}.handle:focus circle{stroke-width:4}
.readouts{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:14px 0}
.ro{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 12px}
.ro b{display:block;font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--mut);font-weight:600}
.ro span{font-size:20px;font-variant-numeric:tabular-nums}.ro small{display:block;color:var(--mut)}
.lists{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}
.lists h3{font-size:14px;margin:0 0 6px}ol{margin:0;padding:0;list-style:none}
li{display:flex;gap:8px;font-size:13px;padding:3px 0;border-bottom:1px solid var(--line)}
li .t{flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}li .m{color:var(--mut);font-variant-numeric:tabular-nums}
li.out{color:var(--mut)}.sep{font-size:11px;color:var(--mut);text-transform:uppercase;letter-spacing:.05em;padding:4px 0}
.legend{font-size:12px;color:var(--mut);display:flex;gap:14px;flex-wrap:wrap;margin:6px 0}
.sw{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px;vertical-align:-1px}
</style></head><body><main>
<h1>Review frontier: __TITLE__</h1>
<p class="sub">Value covered against daily review time. Drag the core handle on the exam curve and the extra handle on the total curve (arrow keys work too).</p>
<div class="bar"><label>Horizon <select id="hz"></select></label><button id="exp">Export tiers (JSON)</button><span id="note" class="sub"></span></div>
<svg id="svg" viewBox="0 0 900 380" role="img" aria-label="Value against minutes per day"></svg>
<div class="legend"><span><i class="sw" style="background:var(--exam)"></i>exam value</span><span><i class="sw" style="background:var(--total)"></i>total value (exam + understanding)</span><span>hollow dots: where current tiers sit (core on exam, core+extra on total)</span></div>
<div class="readouts" id="ro"></div>
<p class="sub">Assumption: new cards are spread evenly over the period; new-card limit = cards &divide; days (implied new cards per day = ceil(Anki cards in the tier / days)). Minutes per day = expected total review time over the period / days.</p>
<div class="lists" id="lists"></div>
<script id="data" type="application/json">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent);
const NS='http://www.w3.org/2000/svg',W=900,H=380,M={l:52,r:20,t:14,b:38};
const svg=document.getElementById('svg');
let hz=String(D.horizons.includes(365)?365:D.horizons[0]);
const N=D.cards.length;
const st={core:null,extra:null}; // prefix lengths, set per-horizon defaults
function fr(){return D.frontiers[hz]}
function cost(i){return D.cards[i].cost[hz]/ +hz/60}
function el(n,a,p){const e=document.createElementNS(NS,n);for(const k in a)e.setAttribute(k,a[k]);(p||svg).appendChild(e);return e}
function initBounds(){
  // default boundaries from current tiers if any, else 40%/75% of the cards
  const f=fr();
  const nc=D.cards.filter(c=>c.tier==='core').length, nk=D.cards.filter(c=>c.tier==='core'||c.tier==='extra').length;
  st.core=nc||Math.round(N*.4); st.extra=Math.min(N,Math.max(st.core,nk||Math.round(N*.75)));
}
const tierOf=()=>{ // tier per card index from boundaries
  const f=fr(),t=new Array(N).fill('cut');
  for(let k=0;k<st.core;k++)t[f.exam.order[k]]='core';
  for(let k=0;k<st.extra;k++){const i=f.total.order[k];if(t[i]==='cut')t[i]='extra'}
  return t;
};
function draw(){
  const f=fr();svg.innerHTML='';
  const xmax=Math.max(f.exam.min.at(-1),f.total.min.at(-1))||1;
  const X=v=>M.l+v/xmax*(W-M.l-M.r),Y=p=>H-M.b-p/100*(H-M.t-M.b);
  for(let p=0;p<=100;p+=20){el('line',{x1:M.l,x2:W-M.r,y1:Y(p),y2:Y(p),class:'grid'});el('text',{x:M.l-6,y:Y(p)+4,'text-anchor':'end'}).textContent=p+'%'}
  const step=niceStep(xmax/6);
  for(let v=0;v<=xmax+1e-9;v+=step){el('line',{x1:X(v),x2:X(v),y1:H-M.b,y2:H-M.b+4,class:'grid'});el('text',{x:X(v),y:H-M.b+16,'text-anchor':'middle'}).textContent=+v.toFixed(2)}
  el('text',{x:(W+M.l)/2,y:H-4,'text-anchor':'middle'}).textContent='minutes per day';
  const pts=m=>f[m].min.map((x,i)=>X(x)+','+Y(f[m].pct[i])).join(' ');
  el('polyline',{points:pts('total'),class:'ct'});el('polyline',{points:pts('exam'),class:'ce'});
  const cur=D.current[hz]||{};
  if(cur.core)el('circle',{cx:X(cur.core.min),cy:Y(cur.core.pct),r:6,fill:'none',stroke:'var(--exam)','stroke-width':2,'stroke-dasharray':'3 2'}).appendChild(title('current core: '+cur.core.n+' cards'));
  if(cur.keep)el('circle',{cx:X(cur.keep.min),cy:Y(cur.keep.pct),r:6,fill:'none',stroke:'var(--total)','stroke-width':2,'stroke-dasharray':'3 2'}).appendChild(title('current core+extra: '+cur.keep.n+' cards'));
  handle('core','exam',X,Y);handle('extra','total',X,Y);
  svg._X=X;svg._xmax=xmax;
}
function title(t){const e=document.createElementNS(NS,'title');e.textContent=t;return e}
function niceStep(r){const p=Math.pow(10,Math.floor(Math.log10(r)));for(const m of[1,2,5,10])if(m*p>=r)return m*p;return 10*p}
function handle(key,mode,X,Y){
  const f=fr()[mode],k=st[key],x=X(f.min[k]),y=Y(f.pct[k]),col=mode==='exam'?'var(--exam)':'var(--total)';
  const g=el('g',{class:'handle',tabindex:0,role:'slider','aria-label':key+' boundary','aria-valuenow':k,'aria-valuemin':0,'aria-valuemax':N});
  el('line',{x1:x,x2:x,y1:Y(100),y2:H-M.b,stroke:col,'stroke-width':1.5,'stroke-dasharray':'5 4'},g);
  el('circle',{cx:x,cy:y,r:9,fill:col,stroke:'var(--card)','stroke-width':2},g);
  el('text',{x:x+(x>W/2?-12:12),y:Y(100)+10,'text-anchor':x>W/2?'end':'start',style:'fill:'+col+';font-weight:600'},g).textContent=key;
  g.dataset.key=key;g.dataset.mode=mode;
  g.addEventListener('keydown',e=>{const s=e.shiftKey?10:1;
    if(e.key==='ArrowRight'||e.key==='ArrowUp'){st[key]=Math.min(N,st[key]+s)}else if(e.key==='ArrowLeft'||e.key==='ArrowDown'){st[key]=Math.max(0,st[key]-s)}else return;
    e.preventDefault();update(true,key)});
}
let drag=null;
function moveTo(px){const mode=drag==='core'?'exam':'total',f=fr()[mode],r=svg.getBoundingClientRect(),
  v=((px-r.left)/r.width*W-M.l)/(W-M.l-M.r)*svg._xmax,mins=f.min;let lo=0,hi=mins.length-1;
  while(lo<hi){const m=(lo+hi)>>1;if(mins[m]<v)lo=m+1;else hi=m}
  if(lo>0&&Math.abs(mins[lo-1]-v)<Math.abs(mins[lo]-v))lo--;st[drag]=lo;update()}
svg.addEventListener('pointerdown',e=>{const g=e.target.closest&&e.target.closest('.handle');if(!g)return;drag=g.dataset.key;svg.setPointerCapture(e.pointerId);e.preventDefault()});
svg.addEventListener('pointermove',e=>{if(drag)moveTo(e.clientX)});
svg.addEventListener('pointerup',()=>{drag=null});svg.addEventListener('pointercancel',()=>{drag=null});
const fmt=v=>v<1?v.toFixed(2):v<10?v.toFixed(1):Math.round(v);
function readouts(){
  const f=fr(),t=tierOf(),n={core:0,extra:0,cut:0},m={core:0,extra:0,cut:0};
  t.forEach((tt,i)=>{n[tt]++;m[tt]+=cost(i)});
  const na={core:0,extra:0};
  t.forEach((tt,i)=>{if(tt!=='cut')na[tt]+=D.cards[i].n_anki});
  const perDay=k=>Math.ceil(k/ +hz);
  const box=(h,v,s)=>`<div class="ro"><b>${h}</b><span>${v}</span><small>${s}</small></div>`;
  document.getElementById('ro').innerHTML=
   box('Core',n.core+' cards',fmt(m.core)+' min/day · '+perDay(na.core)+' new cards/day')+box('Extra',n.extra+' cards',fmt(m.extra)+' min/day · '+perDay(na.extra)+' new/day')+
   box('Cut',n.cut+' cards',fmt(m.cut)+' min/day')+
   box('Exam value in core',f.exam.pct[st.core].toFixed(1)+'%','of the value the cards can deliver')+
   box('Total value at extra',f.total.pct[st.extra].toFixed(1)+'%','core+extra: '+fmt(m.core+m.extra)+' min/day, '+perDay(na.core+na.extra)+' new cards/day');
}
function lists(){
  const f=fr(),t=tierOf();let h='';
  const row=(i,out)=>`<li class="${out?'out':''}"><span class="t" title="${esc(D.cards[i].text)}">${esc(D.cards[i].text)}</span><span class="m">${t[i]} · ${cost(i).toFixed(2)}m</span></li>`;
  const ec=f.exam.order,tc=f.total.order;
  h+='<div><h3>Core boundary (exam order)</h3><div class="sep">just inside core</div><ol>'+ec.slice(Math.max(0,st.core-8),st.core).map(i=>row(i,false)).join('')+'</ol><div class="sep">just outside</div><ol>'+ec.slice(st.core,st.core+8).map(i=>row(i,true)).join('')+'</ol></div>';
  const inCore=new Set(ec.slice(0,st.core));
  const ins=tc.slice(0,st.extra).filter(i=>!inCore.has(i)).slice(-8);
  const outs=tc.slice(st.extra).filter(i=>!inCore.has(i)).slice(0,8);
  h+='<div><h3>Extra boundary (total order)</h3><div class="sep">just inside extra</div><ol>'+ins.map(i=>row(i,false)).join('')+'</ol><div class="sep">just outside</div><ol>'+outs.map(i=>row(i,true)).join('')+'</ol></div>';
  document.getElementById('lists').innerHTML=h;
}
function esc(s){return s.replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function update(refocus,key){draw();readouts();lists();if(refocus){const hs=svg.querySelectorAll('.handle');(key==='core'?hs[0]:hs[1]).focus()}}
const LBL={1:'1 day',3:'3 days',7:'1 week',14:'2 weeks',30:'1 month',90:'3 months',180:'6 months',365:'1 year',730:'2 years',1825:'5 years'};
const sel=document.getElementById('hz');
D.horizons.forEach(h=>{const o=document.createElement('option');o.value=h;o.textContent=LBL[h]||(h+' days');if(String(h)===hz)o.selected=true;sel.appendChild(o)});
sel.onchange=()=>{hz=sel.value;update()};
document.getElementById('exp').onclick=()=>{
  const t=tierOf(),out={};D.cards.forEach((c,i)=>out[c.guid]=t[i]);
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(out,null,1)],{type:'application/json'}));
  a.download='tiers.json';a.click();URL.revokeObjectURL(a.href)};
initBounds();update();
</script></main></body></html>
"""


def cmd_sample(a):
    """Pick ~n NEW Anki cards from one unit, spread over tiers and answer types, for the timing/flag sample."""
    d = Path(a.deck)
    cfg, units, graph, cards = deckkit.load_deck(d)
    if a.unit not in units:
        sys.exit(f"unknown unit {a.unit!r}")
    con = sqlite3.connect(f"file:{a.anki}?mode=ro", uri=True)
    nid_of = {g: n for n, g in con.execute("select id, guid from notes")}
    by_nid = defaultdict(list)
    for cid, nid, ord_, queue, reps in con.execute("select id, nid, ord, queue, reps from cards"):
        by_nid[nid].append((cid, ord_, queue, reps))
    pool = defaultdict(list)          # tier -> [(answer_type, cid, queue, guid)]
    unit_unstudied = []               # every unstudied card of the unit: (cid, queue)
    for c in cards[a.unit]:
        if c.get("delete") or c.get("guid") not in nid_of:
            continue
        for cid, ord_, queue, reps in by_nid[nid_of[c["guid"]]]:
            if reps == 0:
                unit_unstudied.append((cid, queue))
                pool[c.get("tier") or "untiered"].append((c.get("answer_type") or "?", cid, queue, c["guid"]))
    total = sum(len(v) for v in pool.values())
    if total == 0:
        sys.exit("no unstudied cards in this unit")
    n = min(a.n, total)
    # proportional allocation, but every tier present gets at least 15% of the sample (marginal tiers matter most)
    alloc = {t: max(round(n * len(v) / total), min(len(v), math.ceil(0.15 * n))) for t, v in pool.items()}
    while sum(alloc.values()) > n:
        t = max(alloc, key=lambda k: alloc[k] - 0.15 * n)
        alloc[t] -= 1
    rng = random.Random(a.seed)
    chosen = []
    for t, v in pool.items():
        by_type = defaultdict(list)
        for x in v:
            by_type[x[0]].append(x)
        for lst in by_type.values():
            rng.shuffle(lst)
        keys, picked = sorted(by_type), []
        while len(picked) < alloc[t] and any(by_type.values()):
            for k in keys:                  # round-robin over answer types
                if by_type[k] and len(picked) < alloc[t]:
                    picked.append(by_type[k].pop())
        chosen += [(t,) + x for x in picked]
    out = d / "frontier" / f"sample-{a.unit}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps([{"cid": cid, "guid": g, "tier": t, "answer_type": at}
                               for t, at, cid, q, g in chosen], indent=1) + "\n")
    susp = [str(cid) for t, at, cid, q, g in chosen if q == -1]
    print(f"sample of {len(chosen)} new cards from {a.unit}: " +
          ", ".join(f"{t} {sum(1 for x in chosen if x[0] == t)}" for t in pool) + f"  -> {out}")
    print("In Anki: Browse, paste the search, select all, Toggle Suspend (Ctrl+J) to unsuspend:")
    print("  cid:" + ",".join(susp) if susp else "  (nothing suspended)")
    # the unit's other unstudied cards would show up while studying the subdeck: suspend them for the sample
    picked_ids = {cid for t, at, cid, q, g in chosen}
    others = [str(cid) for cid, q in unit_unstudied if cid not in picked_ids and q != -1]
    if others:
        sfile = d / "frontier" / f"sample-{a.unit}-suspended.txt"
        sfile.write_text("cid:" + ",".join(others) + "\n")
        print(f"To study ONLY the sample, suspend the unit's {len(others)} other unstudied cards "
              f"(Browse, paste, select all, Toggle Suspend Ctrl+J):")
        print("  cid:" + ",".join(others))
        print(f"Afterwards, unsuspend exactly those cards the same way (same search; they are all suspended by then). "
              f"The search is also saved in {sfile}.")
    print("Study through this unit's subdeck only; flag red (Ctrl+1) = not worth my time, green (Ctrl+3) = glad it exists.")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("build", "calibrate", "flags"):
        p = sub.add_parser(name)
        p.add_argument("--deck", required=True)
        p.add_argument("--anki", required=True)
        p.add_argument("--units", nargs="*")
        if name == "build":
            p.add_argument("--out")
        if name == "calibrate":
            p.add_argument("--force", action="store_true", help="write params.json even with < 15 flagged cards")
    p = sub.add_parser("sample")
    p.add_argument("--deck", required=True)
    p.add_argument("--anki", required=True)
    p.add_argument("--unit", required=True)
    p.add_argument("--n", type=int, default=50)
    p.add_argument("--seed", type=int, default=0)
    p = sub.add_parser("apply")
    p.add_argument("--deck", required=True)
    p.add_argument("--tiers", required=True)
    a = ap.parse_args()
    {"build": cmd_build, "calibrate": cmd_calibrate, "flags": cmd_flags, "apply": cmd_apply, "sample": cmd_sample}[a.cmd](a)


if __name__ == "__main__":
    main()
