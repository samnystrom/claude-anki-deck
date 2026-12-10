#!/usr/bin/env python3
"""deckkit: mechanical checks and build for an anki-deck folder.

Usage:
  deckkit.py DECK graph    [--units U ...] [--full] [--flagged]  graph listing + stats + problems; --flagged = review view
  deckkit.py DECK lint     [--units U ...] [--source DIR]   card-level red flags (errors block the build)
  deckkit.py DECK coverage [--units U ...] [--z 2.0]  graph<->card consistency, stale cards, granularity outliers
  deckkit.py DECK stamp    [--units U ...] [--force GUID ...]  assign missing guids and basis hashes; with --units,
                                            rewrites only those units' card files (safe for parallel writers)
  deckkit.py DECK cards    [--units U ...] [--sample N]  compact card listing / random sample for spot checks
  deckkit.py DECK fronts   UNIT [--only FILE] [--out FILE]  shuffled card fronts for the blind check
  deckkit.py DECK build    [--out FILE]     write the .apkg (needs `genanki`); packs <img src> files from DECK/media/
  deckkit.py DECK validate [--units U ...]  consistency check: skipped targets, malformed ids, answer types, duplicate guids,
                                            missing/orphan ratings (exit 1 on errors)
  deckkit.py snapshot --profile DIR --out FILE  consistent copy of DIR/collection.anki2 (sqlite backup, includes the WAL;
                                            safe while Anki is open); use the copy for import and frontier.py
  deckkit.py DECK import   --anki SNAPSHOT_OF_collection.anki2 --root "Deck::Name" [--units-at-depth N] [--sync] [--force]
                                            adopt an existing Anki deck (read-only), or merge later Anki edits (--sync)

DECK is a folder with deck.json, graph/<unit>.jsonl, cards/<unit>.jsonl and optionally media/ (flat image files).
Only `build` needs a third-party package; everything else is standard library.
"""
import argparse, hashlib, json, math, random, re, sqlite3, string, sys
from collections import Counter, defaultdict
from pathlib import Path

CLAIM_KINDS = {"definition", "fact", "argument", "counterargument", "model", "theory",
               "procedure", "step", "decision"}
KNOWN_RELS = {
    # conceptual
    "because", "supports", "attacks", "implies", "requires", "evidence_for", "contrasts",
    "kind_of", "part_of", "example_of", "analogous_to", "generalizes", "assumes", "applies",
    # procedural
    "first", "next", "branch", "until", "uses", "heads_up", "pitfall",
    "alternative_to", "applies_when",
}
# canonical answer types (graph-schema.md lists the same set)
ANSWER_TYPES = {"term", "name", "formula", "definition", "property", "condition", "reason", "cause",
                "effect", "direction", "number", "method", "step", "example", "comparison",
                "list-item", "other"}
# words on a front that already signal the answer type; checked for types that are easy to misread
TYPE_CUES = {
    "term": r"\b(term|name|called|word)\b", "name": r"\b(name|named|called|who)\b",
    "condition": r"\b(conditions?|when|if|unless|requires?|needs?|hypothes[ie]s|assum\w*|check|decides?)\b",
    "number": r"\b(how (many|much|long|far|often)|number|count|value|rate|probability)\b",
    "direction": r"\b(direction|which way|sign|up|down|orientation|toward)\b",
    "method": r"\b(method|technique|strategy|approach|how (do|would|to|can|could)|procedure|tool|ways?)\b",
    "reason": r"\b(why|reason|because)\b",
}
# edges whose relation carries information of its own; other (structural) edges need no card or skip
INFORMATIVE_RELS = {"because", "contrasts", "attacks", "requires", "assumes", "alternative_to",
                    "applies_when", "branch", "until", "heads_up", "pitfall", "analogous_to",
                    "generalizes", "applies"}
EXTRA_DIV_RE = re.compile(r"<div class=[\"']?extra[\"']?>.*?</div>", re.S | re.I)
TWO_PART_RE = re.compile(r"\((and|also|plus)\b|\b(and|also) (what|which|how|why|when|where|whose)\b|\?.+\?", re.I)
TAIL_RE = re.compile(r"\((else|otherwise|since|because|i\.e\.|e\.g\.|so |and |but |not )", re.I)
MAIN_KINDS = {"argument", "procedure", "decision", "theory", "model"}
COMPOUND_RE = re.compile(r"\band\b|;|\bboth\b|\bas well as\b|\bindicates?\b", re.I)
ALLOWED_HTML = r"br|b|i|u|ul|ol|li|hr|sub|sup|div|span|p|img|table|tr|td|th"
MATH_RE = re.compile(r"\\\(.*?\\\)|\\\[.*?\\\]", re.S)
TAG_RE = re.compile(rf"</?(?:{ALLOWED_HTML})\b[^<>]*>", re.I)
CLOZE_RE = re.compile(r"\{\{c(\d+)::(.*?)\}\}", re.S)
BINARY_RE = re.compile(r"(?:^|:\s+)(is|are|does|do|did|can|could|should|must|will|would|has|have|was|were)\b", re.I)
VAGUE_RE = re.compile(r"\b(indicates?|significance|role of|relationship between|relate to|tells? us|"
                      r"what about|describe|explain|discuss|importance of)\b", re.I)


# ---------------------------------------------------------------- loading
def load_deck(d: Path):
    cfg = json.loads((d / "deck.json").read_text())
    units = list(cfg["units"])
    graph, cards = {}, {}
    for u in units:
        g, c = d / "graph" / f"{u}.jsonl", d / "cards" / f"{u}.jsonl"
        graph[u] = read_jsonl(g) if g.exists() else []
        cards[u] = read_jsonl(c) if c.exists() else []
    return cfg, units, graph, cards


def read_jsonl(p: Path):
    out = []
    for n, line in enumerate(p.read_text().splitlines(), 1):
        if line.strip():
            try:
                rec = json.loads(line)
            except json.JSONDecodeError as e:
                sys.exit(f"{p}:{n}: invalid JSON ({e})")
            rec["_loc"] = f"{p.parent.name}/{p.name}:{n}"
            out.append(rec)
    return out


def write_jsonl(p: Path, recs):
    p.write_text("".join(json.dumps({k: v for k, v in r.items() if not k.startswith("_")},
                                    ensure_ascii=False) + "\n" for r in recs))


IMG_RE = re.compile(r"<img\b[^>]*?\bsrc\s*=\s*[\"']([^\"']+)[\"']", re.I)


def card_images(c):
    """Local image names referenced by a card's fields (URLs and data: URIs are ignored)."""
    return [m for f in card_fields(c) for m in IMG_RE.findall(f or "")
            if not re.match(r"(?:[a-z]+:|//)", m, re.I)]


def edge_id(src, e):
    return f"{src}>{e['rel']}>{e['to']}"


def tests_of(card):
    t = card.get("tests", [])
    return [t] if isinstance(t, str) else list(t)


def card_fields(c):
    if c.get("type") == "basic":
        return [c.get("front", ""), c.get("back", ""), c.get("extra", "")]
    return [c.get("text", ""), c.get("extra", "")]


def is_edge_informative(e):
    return e.get("rel") in INFORMATIVE_RELS or (e.get("rel") == "next" and "when" in e) \
        or e.get("src") == "inferred"


def plain(s):
    s = MATH_RE.sub(" M ", s or "")
    s = CLOZE_RE.sub(lambda m: m.group(2), s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"&[a-z]+;", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def short_hash(s):
    return hashlib.sha1(s.encode()).hexdigest()[:8]


# ---------------------------------------------------------------- graph index
def index_graph(graph):
    claims, edges, problems = {}, {}, []
    for u, recs in graph.items():
        for r in recs:
            cid = r.get("id")
            if not cid:
                problems.append(("ERROR", r["_loc"], "claim without id"))
                continue
            if cid in claims:
                problems.append(("ERROR", r["_loc"], f"duplicate claim id {cid}"))
            r["_unit"] = u
            claims[cid] = r
            if r.get("kind") not in CLAIM_KINDS:
                problems.append(("WARN", r["_loc"], f"{cid}: unknown kind {r.get('kind')!r}"))
            if not r.get("text"):
                problems.append(("ERROR", r["_loc"], f"{cid}: empty text"))
            src = r.get("src")
            if not src:
                problems.append(("WARN", r["_loc"], f"{cid}: no src (cite the [PAGE n] marker, or 'inferred')"))
            elif src != "inferred" and src.lower().startswith("inferred"):
                problems.append(("WARN", r["_loc"], f"{cid}: src must be exactly 'inferred' (put explanations in 'note')"))
    for cid, r in claims.items():
        for e in r.get("edges", []):
            eid = edge_id(cid, e)
            if e.get("to") not in claims:
                problems.append(("ERROR", r["_loc"], f"edge {eid}: target does not exist"))
                continue
            if e.get("rel") not in KNOWN_RELS:
                problems.append(("WARN", r["_loc"], f"edge {eid}: unknown rel (fine if deliberate)"))
            if "src" in e and e["src"] != "inferred":
                problems.append(("WARN", r["_loc"], f"edge {eid}: edge src is either absent or exactly 'inferred'"))
            if eid in edges:
                problems.append(("ERROR", r["_loc"], f"duplicate edge id {eid}: edges that differ only by "
                                 "condition need separate claims"))
            edges[eid] = (cid, e)
    return claims, edges, problems


def live_claim(c):
    return not c.get("retired")


def basis_of(target, claims, edges):
    if target in claims:
        return short_hash(claims[target]["text"])
    if target in edges:
        src, e = edges[target]
        cond = json.dumps({k: v for k, v in e.items() if k not in ("to", "rel", "skip")}, sort_keys=True)
        return short_hash("|".join([claims[src]["text"], e["rel"], cond, claims[e["to"]]["text"]]))
    return None


def card_basis(card, claims, edges):
    parts = [basis_of(t, claims, edges) for t in sorted(tests_of(card))]
    return None if None in parts or not parts else short_hash("+".join(parts))


# ---------------------------------------------------------------- lint
def math_problems(s):
    errs = []
    if s.count(r"\(") != s.count(r"\)"):
        errs.append(r"unbalanced \( \)")
    if s.count(r"\[") != s.count(r"\]"):
        errs.append(r"unbalanced \[ \]")
    depth = 0
    for m in re.finditer(r"\\\(|\\\)|\\\[|\\\]|\{\{c\d+::", s):
        t = m.group()
        depth += 1 if t in (r"\(", r"\[") else -1 if t in (r"\)", r"\]") else 0
        if t.startswith("{{") and depth > 0:
            errs.append("cloze opens inside a math span")
    for m in CLOZE_RE.finditer(s):
        b = m.group(2)
        if b.count(r"\(") != b.count(r"\)") or b.count(r"\[") != b.count(r"\]"):
            errs.append("cloze body has unbalanced math (a '}}' inside math ends the cloze early; write '} }')")
    return errs


def norm_answer(c):
    """Normalized answer text for the confusable-answer check: no HTML, math delimiters, spacing commands or whitespace."""
    if c.get("type") == "cloze":
        raw = " ".join(m.group(2).split("::")[0] for m in CLOZE_RE.finditer(c.get("text", "")))
    else:
        raw = EXTRA_DIV_RE.sub(" ", c.get("back", ""))
    # compare each formula separately: an answer holding two formulas ("circulation: ... flux: ...")
    # must still match a card whose answer is one of them. Prose is ignored; only math gets confused this way.
    spans = []
    for m in MATH_RE.finditer(re.sub(r"&[a-z]+;", " ", re.sub(r"<[^>]+>", " ", raw))):
        x = re.sub(r"\\[,;!:]|\\left|\\right|\\displaystyle|\\\(|\\\)|\\\[|\\\]", "", m.group())
        x = re.sub(r"\s+", "", x)
        if len(x) >= 4:
            spans.append(x)
    return spans


def confusable_clusters(items):
    """items: [(loc, normalized answer)]. Connected components of 'confusable' pairs, as lists of locs.
    Confusable = the same symbols rearranged, or at least 16 characters long and 92% similar."""
    import difflib
    items = [(l, a) for l, a in items if len(a) >= 6]   # short fragments (\\partial D) aren't confusable answers
    sig = lambda a: Counter(re.sub(r"[+\-()·\d]", "", a))
    sigs = [sig(a) for _, a in items]
    parent = list(range(len(items)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i][1], items[j][1]
            if a == b or items[i][0] == items[j][0]:
                continue
            # same symbols rearranged (N_x-M_y vs M_y-N_x), or long and almost identical
            if (sigs[i] and sigs[i] == sigs[j]) or (min(len(a), len(b)) >= 16
                                                     and difflib.SequenceMatcher(None, a, b).ratio() >= 0.92):
                parent[find(i)] = find(j)
    comp = defaultdict(list)
    for i in range(len(items)):
        comp[find(i)].append(i)
    out = []
    for m in comp.values():
        locs = sorted({items[i][0] for i in m}, key=lambda l: (len(l), l))
        if len(locs) > 1:
            out.append([(l, a) for l in locs for a in [next(items[i][1] for i in m if items[i][0] == l)]])
    return out


def cmd_lint(d, args):
    lint_nts = {v.get("name", k): v for k, v in load_notetypes(d).items()}
    cfg, units, graph, cards = load_deck(d)
    out, guids, fronts = [], {}, {}
    src_shingles, unit_ans = {}, {}
    if args.source:
        for u in units:
            p = Path(args.source) / f"{u}.txt"
            if p.exists():
                w = re.sub(r"\s+", " ", p.read_text().lower()).split()
                src_shingles[u] = {" ".join(w[i:i + 8]) for i in range(len(w) - 7)}
    for u in units:
        if getattr(args, "units", None) and u not in args.units:
            continue
        for c in cards[u]:
            loc, E, W = c["_loc"], [], []
            t = c.get("type")
            if t not in ("basic", "cloze"):
                E.append(f"type must be basic or cloze, got {t!r}")
            elif t == "basic" and not (c.get("front") and c.get("back")):
                E.append("basic card needs front and back")
            elif t == "cloze" and not CLOZE_RE.search(c.get("text", "")):
                E.append("cloze card has no {{cN::...}} deletion")
            imported = bool(c.get("notetype"))
            unmapped = "not yet mapped to the graph"
            if not tests_of(c) and not c.get("delete"):   # cards being deleted need no graph link
                (W if imported else E).append(f"missing 'tests' ({unmapped})" if imported
                                              else "missing 'tests' (which claim or edge does this card test?)")
            at = c.get("answer_type")
            if not at and not c.get("delete"):
                (W if imported else E).append(f"missing answer_type ({unmapped})" if imported else "missing answer_type")
            elif at not in ANSWER_TYPES:
                W.append(f"unusual answer_type {at!r}")
            for f in card_fields(c):
                E += math_problems(f)
                if re.search(r"\*\*|(?<![\w\\])`[^`]+`", f):
                    E.append("markdown syntax (Anki renders HTML, not markdown)")
            for img in ([] if imported else card_images(c)):
                if "/" in img or "\\" in img:
                    E.append(f"image {img!r}: src must be a flat file name (files live in media/)")
                elif not (d / "media" / img).is_file():
                    E.append(f"image {img!r} not found in media/")
            g = c.get("guid")
            if g:
                if g in guids:
                    E.append(f"duplicate guid (also {guids[g]})")
                guids[g] = loc
            key = re.sub(r"\W+", "", plain(c.get("front") or c.get("text", "")).lower())
            if key in fronts and not c.get("delete"):
                W.append(f"same prompt as {fronts[key]}")
            fronts.setdefault(key, loc)
            if c.get("delete"):
                out += [("ERROR", loc, e) for e in E]
                continue
            # heuristics: ambiguity and factoring red flags
            q = plain(c.get("front", "")) if t == "basic" else ""
            if q and BINARY_RE.search(q):
                W.append("possible yes/no prompt: ask for the reason, condition or consequence instead")
            if q and VAGUE_RE.search(q):
                W.append("vague relation word: say exactly what about it is asked (e.g. 'about the sediment')")
            if q and TWO_PART_RE.search(q):
                W.append("front may ask two things: one retrieval target per card")
            core = plain(EXTRA_DIV_RE.sub(" ", c.get("back", ""))) if t == "basic" else ""
            if core and (";" in core or len(re.findall(r"[.!?] +[A-Z]", core)) >= 1):
                W.append("answer may hold several ideas: split if they can be forgotten independently")
            if core and TAIL_RE.search(core):
                W.append("explanatory tail in the answer: move it to the card's 'extra' field")
            # a note type without an Extra field (adopted decks) has nowhere else to put it
            nt = lint_nts.get(c.get("notetype") or "", {})
            if EXTRA_DIV_RE.search(c.get("back", "")) and (not nt or "extra" in nt.get("field_map", {})):
                W.append("explanation inside 'back': move it to the 'extra' field")
            if q and at in TYPE_CUES and "(" not in q and not re.search(TYPE_CUES[at], q, re.I):
                W.append(f"front doesn't signal the answer type {at!r}: add a cue such as '({at})'")
            if src_shingles.get(u):
                w = plain(c.get("text") or c.get("front", "")).lower().split()
                if any(" ".join(w[i:i + 8]) in src_shingles[u] for i in range(len(w) - 7)):
                    W.append("8+ words copied verbatim from the source: rephrase around the idea")
            out += [("ERROR", loc, e) for e in E] + [("WARN", loc, w) for w in W]
            unit_ans.setdefault(u, []).extend((loc, a) for a in norm_answer(c))
    dismissed = []   # <deck>/checks/lint-dismissals.jsonl: {"cards": [guids], "reason": "..."}
    dp = d / "checks" / "lint-dismissals.jsonl"
    if dp.exists():
        dismissed = [set(r.get("cards", [])) for r in read_jsonl(dp)]
    loc_guid = {c["_loc"]: c.get("guid") for u in units for c in cards[u]}
    for u, its in unit_ans.items():
        for cl in confusable_clusters(its):
            gs = {loc_guid.get(l) for l, _ in cl}
            if None not in gs and any(gs <= ds for ds in dismissed):
                continue
            out.append(("WARN", cl[0][0], "cards " + ", ".join(l for l, _ in cl) + " have confusable answers ("
                        + "; ".join(sorted({a for _, a in cl}, key=len)[:3])[:90] + "): anchor each answer to its meaning, "
                        "card the canonical form plus the rule that generates the variants, or add a discrimination card"))
    return report(out, getattr(args, "quiet", False))


# ---------------------------------------------------------------- validate

def cmd_validate(d, args):
    """Consistency checks that agent summaries tend to miss. Errors exit 1."""
    cfg, units, graph, cards = load_deck(d)
    claims, edges, out = index_graph(graph)
    out = [(s, l, m) for s, l, m in out if s == "ERROR"]   # `graph` reports the warnings
    sel = [u for u in units if not getattr(args, "units", None) or u in args.units]
    for u in units:
        for r in graph[u]:
            cid = r.get("id") or ""
            if cid and not re.fullmatch(re.escape(u) + r"\.c\d+", cid):
                out.append(("ERROR", r["_loc"], f"claim id {cid!r} is not <unit>.c<n> (unit {u})"))
    for eid, (src, e) in edges.items():
        if not e.get("rel") or e["to"] not in claims:
            out.append(("ERROR", claims[src]["_loc"], f"edge id {eid!r} is not src>rel>dst with both ends existing"))
    skipped = {cid for cid, r in claims.items() if r.get("skip")} | {eid for eid, (_, e) in edges.items() if e.get("skip")}
    seen, tested = {}, set()
    for u in units:
        for c in cards[u]:
            g = c.get("guid")
            if g:
                if g in seen and (u in sel or seen[g][0] in sel):
                    out.append(("ERROR", c["_loc"], f"duplicate guid {g} (also {seen[g][1]})"))
                seen.setdefault(g, (u, c["_loc"]))
            if c.get("delete"):
                continue
            tested.update(tests_of(c))
            if u not in sel:
                continue
            at = c.get("answer_type")
            if at and at not in ANSWER_TYPES:
                out.append(("ERROR", c["_loc"], f"answer_type {at!r} is not in the canonical list"))
            for t in tests_of(c):
                if t in claims or t in edges:
                    if t in skipped:
                        out.append(("ERROR", c["_loc"], f"tests {t}, which is marked skip (tiering would score the card as zero value)"))
                elif ">" in t:
                    out.append(("ERROR", c["_loc"], f"edge id {t!r} is not src>rel>dst with both ends existing"))
                else:
                    out.append(("ERROR", c["_loc"], f"claim id {t!r} is not an existing <unit>.c<n>"))
    for u in sel:
        rp = d / "frontier" / f"ratings-{u}.jsonl"
        if not rp.exists():
            continue
        rated = set()
        for r in read_jsonl(rp):
            rid = r.get("id")
            rated.add(rid)
            if rid not in claims and rid not in edges:
                out.append(("WARN", r["_loc"], f"rating for unknown id {rid!r}"))
        need = [cid for cid in claims if claims[cid]["_unit"] == u and cid in tested and live_claim(claims[cid])]
        # edges touching a retired claim are retired too: they need no rating
        live_edge = lambda src, e: live_claim(claims[src]) and live_claim(claims[e["to"]])
        need += [eid for eid, (src, e) in edges.items() if claims[src]["_unit"] == u and is_edge_informative(e)
                 and not e.get("skip") and live_edge(src, e) and (eid in tested)]
        for i in need:
            if i not in rated:
                out.append(("WARN", rp.name, f"carded {i} has no rating"))
        for eid, (src, e) in edges.items():
            if (claims[src]["_unit"] == u and is_edge_informative(e) and not e.get("skip") and live_edge(src, e)
                    and eid not in rated and eid not in need):
                out.append(("WARN", rp.name, f"informative edge {eid} has no rating"))
    return report(out)


def cmd_snapshot(args):
    """Copy <profile>/collection.anki2 with the sqlite backup API: includes the WAL, safe while Anki is open."""
    src = Path(args.profile) / "collection.anki2"
    if not src.exists():
        sys.exit(f"{src} not found")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    try:
        a = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
        a.execute("select count(*) from sqlite_master").fetchone()
    except sqlite3.Error:
        a = sqlite3.connect(str(src))   # a read-only open can fail on a WAL file without write access to its -shm
    b = sqlite3.connect(str(out))
    with b:
        a.backup(b)
    n = b.execute("select count(*) from revlog").fetchone()[0]
    a.close(); b.close()
    print(f"snapshot of {src} -> {out} (revlog rows: {n})")
    return 0


# ---------------------------------------------------------------- coverage
def cmd_coverage(d, args):
    cfg, units, graph, cards = load_deck(d)
    claims, edges, out = index_graph(graph)
    live_cards = [c for u in units for c in cards[u] if not c.get("delete")]
    tested = Counter(t for c in live_cards for t in tests_of(c))
    via_edge = {x for t in tested if t in edges for x in (edges[t][0], edges[t][1]["to"])}
    card_unit = {id(c): u for u in units for c in cards[u]}
    for c in live_cards:
        owners = {claims[t]["_unit"] if t in claims else claims[edges[t][0]]["_unit"]
                  for t in tests_of(c) if t in claims or t in edges}
        if owners and card_unit[id(c)] not in owners:
            out.append(("WARN", c["_loc"], f"card belongs in the subdeck of unit {sorted(owners)[0]} "
                        "(cards live with the claim, or the edge's source claim, they test)"))
        for t in tests_of(c):
            if t not in claims and t not in edges:
                out.append(("ERROR", c["_loc"], f"tests unknown id {t!r}"))
            elif t in claims and claims[t].get("retired"):
                out.append(("WARN", c["_loc"], f"tests retired claim {t}: rewrite or flag delete"))
        b = card_basis(c, claims, edges)
        if not c.get("basis"):
            if c.get("notetype") and not tests_of(c):
                pass   # imported card not mapped to the graph yet: nothing to stamp
            else:
                out.append(("WARN", c["_loc"], "unstamped (run `stamp`)"))
        elif b and c["basis"] != b:
            out.append(("WARN", c["_loc"], "STALE: the claim/edge it tests changed since it was written"))
    for cid, r in claims.items():
        if not live_claim(r):
            continue
        if not r.get("skip") and tested[cid] == 0 and cid not in via_edge:
            out.append(("WARN", r["_loc"], f"claim {cid} has no card and no skip reason"))
    for eid, (src, e) in edges.items():
        if claims[src].get("retired") or claims[e["to"]].get("retired"):
            continue
        if is_edge_informative(e) and not e.get("skip") and tested[eid] == 0:
            out.append(("WARN", claims[src]["_loc"], f"edge {eid} has no card and no skip reason"))
    out += granularity_outliers(claims, edges, live_cards, args.z)
    if args.units:   # judge the whole graph, report only these units
        keep = tuple(f"{k}/{u}.jsonl" for u in args.units for k in ("graph", "cards"))
        out = [x for x in out if x[1] == "granularity" or x[1].startswith(keep)]
    return report(out)


def granularity_outliers(claims, edges, live_cards, z):
    """Regress cards-per-claim on connectedness; flag claims far from the trend."""
    deg, n_cards = Counter(), Counter()
    for eid, (src, e) in edges.items():
        if not (claims[src].get("retired") or claims[e["to"]].get("retired")):
            deg[src] += 1
            deg[e["to"]] += 1
    for c in live_cards:
        touched = set()
        for t in tests_of(c):
            if t in claims:
                touched.add(t)
            elif t in edges:
                touched.update({edges[t][0], edges[t][1]["to"]})
        for cid in touched:
            n_cards[cid] += 1
    pts = [(cid, deg[cid], n_cards[cid]) for cid, r in claims.items()
           if live_claim(r) and not r.get("skip")]
    if len(pts) < 10:
        return []
    xs, ys = [math.log1p(p[1]) for p in pts], [p[2] for p in pts]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs) or 1e-9
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    a = my - b * mx
    res = [y - (a + b * x) for x, y in zip(xs, ys)]
    sd = (sum(r * r for r in res) / max(len(res) - 2, 1)) ** 0.5 or 1e-9
    out = []
    for (cid, dg, n), r in zip(pts, res):
        if abs(r) / sd >= z:
            what = ("more cards than its connectedness suggests: over-split, redundant, or trivia?"
                    if r > 0 else "fewer cards than its connectedness suggests: an under-covered hub?")
            out.append(("WARN", claims[cid]["_loc"], f"{cid}: {n} cards, degree {dg}: {what}"))
    out.append(("INFO", "granularity", f"cards ≈ {a:.2f} + {b:.2f}·ln(1+degree), residual sd {sd:.2f}, n={len(pts)}"))
    return out


# ---------------------------------------------------------------- graph review
def cmd_graph(d, args):
    cfg, units, graph, cards = load_deck(d)
    claims, edges, out = index_graph(graph)
    show = set(args.units or units)
    indeg = Counter(e["to"] for _, e in edges.values())
    for u in units:
        if u not in show:
            continue
        recs = [r for r in graph[u] if live_claim(r)]
        kinds = Counter(r.get("kind") for r in recs)
        rels = Counter(e["rel"] for r in recs for e in r.get("edges", []))
        print(f"## {u}  ({cfg['units'][u]}): {len(recs)} claims, "
              f"{sum(rels.values())} edges, {sum(1 for r in recs if r.get('src') == 'inferred')} inferred, "
              f"{sum(1 for r in recs if r.get('skip'))} skipped")
        print("   kinds: " + ", ".join(f"{k} {n}" for k, n in kinds.most_common()))
        print("   rels:  " + ", ".join(f"{k} {n}" for k, n in rels.most_common()))
        for r in recs:
            cid = r["id"]
            flags = ("*" if r.get("src") == "inferred" else " ") + ("s" if r.get("skip") else " ")
            if not r.get("edges") and not indeg[cid]:
                flags += "!"   # isolated: trivia, or a missing connection?
            compound = bool(COMPOUND_RE.search(MATH_RE.sub(" ", r["text"])))
            if compound:
                flags += "&"   # possibly compound: check atomicity
            text = r["text"] if args.full or compound or len(r["text"]) <= 160 else r["text"][:157] + "..."
            # --flagged: only what a reviewer must look at, plus the unit's main results and procedures
            if args.flagged and not (flags.strip() or r.get("kind") in MAIN_KINDS):
                continue
            print(f"   {cid:<10} {flags:<4} {r.get('kind', '?'):<15} {text}")
            for e in r.get("edges", []):
                cond = "".join(f" [{k}: {e[k]}]" for k in ("if", "when", "until", "prefer_when") if k in e)
                xu = "  (cross-unit)" if claims.get(e["to"], {}).get("_unit") != u else ""
                inf = " (inferred)" if e.get("src") == "inferred" else ""
                if args.flagged and not (xu or inf):
                    continue
                print(f"   {'':<10}      --{e['rel']}--> {e['to']}{cond}{inf}{' (skip)' if e.get('skip') else ''}{xu}")
    print("legend: * inferred   s skipped   ! isolated (no edges in or out)   & possibly compound (check atomicity)")
    return report(out)


# ---------------------------------------------------------------- fronts (blind check input)
def cmd_fronts(d, args):
    cfg, units, graph, cards = load_deck(d)
    if args.unit not in units:
        sys.exit(f"unknown unit {args.unit!r}")
    only = set(Path(args.only).read_text().split()) if args.only else None
    lines = []
    for c in cards[args.unit]:
        if c.get("delete") or (only is not None and c.get("guid") not in only):
            continue
        if not c.get("guid"):
            sys.exit(f"{c['_loc']}: no guid (run `stamp` first)")
        if c["type"] == "basic":
            lines.append(f"{c['guid']}\t{plain_keep_math(c['front'])}")
        else:
            for n in sorted(set(re.findall(r"\{\{c(\d+)::", c["text"])), key=int):
                t = re.sub(r"\{\{c%s::.*?\}\}" % n, "[...]", c["text"])
                t = re.sub(r"\{\{c\d+::(.*?)(::.*?)?\}\}", r"\1", t)
                lines.append(f"{c['guid']}#c{n}\t{plain_keep_math(t)}")
    random.SystemRandom().shuffle(lines)   # neighbours must not supply context
    out = Path(args.out or d / "checks" / f"{args.unit}.fronts.txt")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    print(f"wrote {len(lines)} prompts to {out}")
    return 0


def plain_keep_math(s):
    s = re.sub(r"<li>", " • ", s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- stamp
def new_guid():
    # letters and digits only, so guids can be passed on a command line (stamp --force)
    alphabet = string.ascii_letters + string.digits
    return "".join(random.SystemRandom().choice(alphabet) for _ in range(12))


def cmd_stamp(d, args):
    cfg, units, graph, cards = load_deck(d)
    claims, edges, _ = index_graph(graph)
    force = set(args.force or [])
    if getattr(args, "force_file", None):
        force |= set(Path(args.force_file).read_text().split())
    n_guid = n_basis = 0
    for u in units:
        if args.units and u not in args.units:
            continue
        changed = False
        for c in cards[u]:
            if not c.get("guid"):
                c["guid"] = new_guid(); n_guid += 1; changed = True
            if not c.get("basis") or c["guid"] in force:
                b = card_basis(c, claims, edges)
                if b and b != c.get("basis"):
                    c["basis"] = b; n_basis += 1; changed = True
        if changed:
            write_jsonl(d / "cards" / f"{u}.jsonl", cards[u])
    print(f"assigned {n_guid} guids, stamped {n_basis} cards")
    return 0


# ---------------------------------------------------------------- cards (spot check)
def cmd_cards(d, args):
    cfg, units, graph, cards = load_deck(d)
    rows = [(u, c) for u in units if not args.units or u in args.units for c in cards[u] if not c.get("delete")]
    if args.sample and args.sample < len(rows):
        rows = random.sample(rows, args.sample)
    for u, c in rows:
        t = c.get("tests", [])
        t = t if isinstance(t, str) else ",".join(t)
        q = c.get("front") if c.get("type") == "basic" else c.get("text")
        a = c.get("back", "") if c.get("type") == "basic" else ""
        print(f"{u}  {c.get('guid', '-')}  [{c.get('answer_type', '?')}] tests={t}\n   Q: {plain_keep_math(q)}"
              + (f"\n   A: {plain_keep_math(a)}" if a else ""))
    print(f"-- {len(rows)} cards")
    return 0


# ---------------------------------------------------------------- build
CSS = """
.card { font-family: -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 20px;
        text-align: left; color: #1d1d1f; background: #fff; max-width: 42em; margin: 0 auto; line-height: 1.45; }
.nightMode .card, .card.nightMode { color: #e8e8e8; background: #1e1e1e; }
.cloze { font-weight: bold; color: #1a62c9; }
.nightMode .cloze { color: #7ab4ff; }
.extra { margin-top: 1em; font-size: 0.85em; color: #666; }
.nightMode .extra { color: #aaa; }
ol, ul { margin: 0.4em 0; padding-left: 1.6em; }
li { margin: 0.2em 0; }
.src { margin-top: 1.2em; font-size: 0.7em; color: #999; }
"""


ANY_TAG_RE = re.compile(r"</?[A-Za-z][^<>]*>|<!--.*?-->", re.S)


def sanitize(s, any_html=False):
    """Anki fields are HTML: '<' inside math or prose must not be parsed as a tag.
    any_html (imported notes): keep every well-formed tag, since the user's own HTML (font, a, code...) is authoritative."""
    tag_re = ANY_TAG_RE if any_html else TAG_RE
    s = MATH_RE.sub(lambda m: m.group().replace("<", r"\lt ").replace(">", r"\gt "), s or "")
    out, pos = [], 0
    for m in tag_re.finditer(s):
        out.append(s[pos:m.start()].replace("<", "&lt;").replace(">", "&gt;"))
        out.append(m.group())
        pos = m.end()
    out.append(s[pos:].replace("<", "&lt;").replace(">", "&gt;"))
    return "".join(out)


def unsanitize(s):
    """Inverse of sanitize() for comparisons: Anki stores the sanitized form."""
    s = MATH_RE.sub(lambda m: m.group().replace(r"\lt ", "<").replace(r"\gt ", ">"), s or "")
    return s.replace("&lt;", "<").replace("&gt;", ">")


def stable_id(s):
    return int(hashlib.sha1(s.encode()).hexdigest()[:8], 16) | (1 << 30)


def slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")


def cmd_build(d, args):
    if cmd_lint(d, argparse.Namespace(source=None, quiet=True)) != 0:
        sys.exit("lint errors: fix them before building")
    try:
        import genanki
    except ImportError:
        sys.exit("needs genanki: python3 -m venv .venv && .venv/bin/pip install genanki, then run with .venv/bin/python")
    cfg, units, graph, cards = load_deck(d)
    claims, edges, _ = index_graph(graph)
    title = cfg["title"]
    basic = genanki.Model(stable_id("deckkit-basic-v2"), "deckkit Basic",
                          fields=[{"name": "Front"}, {"name": "Back"}, {"name": "Extra"}, {"name": "Unit"}],
                          templates=[{"name": "Card 1", "qfmt": "{{Front}}",
                                      "afmt": "{{FrontSide}}<hr id=answer>{{Back}}"
                                              "{{#Extra}}<div class=extra>{{Extra}}</div>{{/Extra}}"
                                              "<div class=src>{{Unit}}</div>"}],
                          css=CSS)
    cloze = genanki.Model(stable_id("deckkit-cloze-v1"), "deckkit Cloze",
                          fields=[{"name": "Text"}, {"name": "Extra"}, {"name": "Unit"}],
                          templates=[{"name": "Cloze", "qfmt": "{{cloze:Text}}",
                                      "afmt": "{{cloze:Text}}{{#Extra}}<div class=extra>{{Extra}}</div>{{/Extra}}<div class=src>{{Unit}}</div>"}],
                          css=CSS, model_type=genanki.Model.CLOZE)
    nts = load_notetypes(d)
    gmodels, skipped = {}, []
    decks, n, media = [], 0, set()
    for u in units:
        name = f"{title}::{cfg['units'][u]}" if cfg["units"][u] else title
        deck = genanki.Deck(stable_id(name), name)
        label = cfg["units"][u].split("::")[-1]
        for c in cards[u]:
            if not c.get("guid"):
                sys.exit(f"{c['_loc']}: no guid (run `stamp` first)")
            imported = None
            if c.get("notetype"):
                imported = nts.get(c["notetype"])
                if imported is None:
                    sys.exit(f"{c['_loc']}: notetype {c['notetype']!r} missing from notetypes.json (re-run import --sync)")
                if imported.get("preserve_only"):
                    skipped.append(c)
                    continue
            tags = [f"{slug(title)}::{slug(u)}"] + [t.replace(" ", "_") for t in c.get("tags", [])]
            for t in tests_of(c):
                if t in claims:
                    tags.append(f"kind::{claims[t].get('kind')}")
                    if claims[t].get("src") == "inferred":
                        tags.append("beyond-source")
                elif t in edges:
                    tags.append(f"rel::{edges[t][1]['rel']}")
                    if edges[t][1].get("src") == "inferred":
                        tags.append("beyond-source")
            if c.get("answer_type"):
                tags.append(f"answer::{c['answer_type']}")
            if c.get("delete"):
                tags.append("DELETE_ME")
            if c.get("tier"):
                tags.append(f"tier::{c['tier']}")
            if imported:
                if imported["name"] not in gmodels:
                    gmodels[imported["name"]] = genanki_model(genanki, imported)
                note = genanki.Note(model=gmodels[imported["name"]], fields=imported_fields(c, imported),
                                    tags=sorted(set(tags)), guid=c["guid"])
            elif c["type"] == "basic":
                note = genanki.Note(model=basic, fields=[sanitize(c["front"]), sanitize(c["back"]),
                                                         sanitize(c.get("extra", "")), label],
                                    tags=sorted(set(tags)), guid=c["guid"])
            else:
                note = genanki.Note(model=cloze, fields=[sanitize(c["text"]), sanitize(c.get("extra", "")), label],
                                    tags=sorted(set(tags)), guid=c["guid"])
            if not imported:
                media.update(card_images(c))
            deck.add_note(note); n += 1
        decks.append(deck)
    out = Path(args.out or d / "build" / f"{slug(title)}.apkg")
    out.parent.mkdir(parents=True, exist_ok=True)
    pkg = genanki.Package(decks)
    pkg.media_files = [str(d / "media" / m) for m in sorted(media)]
    pkg.write_to_file(str(out))
    print(f"wrote {out} ({n} notes, {len(media)} media files)")
    if skipped:
        names = sorted({c["notetype"] for c in skipped})
        print(f"WARNING: skipped {len(skipped)} notes whose note type could not be decoded reliably "
              f"({', '.join(names)}): edit those notes in Anki directly.", file=sys.stderr)
    return 0


# ---------------------------------------------------------------- note types (import / build)
def load_notetypes(d):
    p = d / "notetypes.json"
    return json.loads(p.read_text()) if p.exists() else {}


def imported_fields(c, nt):
    fm, other = nt["field_map"], c.get("other_fields", {})
    inv = {name: key for key, name in fm.items()}
    return [sanitize(str(c.get(inv[f], "")), True) if f in inv else sanitize(str(other.get(f, "")), True)
            for f in nt["fields"]]


def genanki_model(genanki, nt):
    kw = {}
    if nt.get("latex_pre"):
        kw["latex_pre"] = nt["latex_pre"]
    if nt.get("latex_post"):
        kw["latex_post"] = nt["latex_post"]
    return genanki.Model(nt["id"], nt["name"], fields=[{"name": f} for f in nt["fields"]],
                         templates=[{"name": t["name"], "qfmt": t["qfmt"], "afmt": t["afmt"]} for t in nt["templates"]],
                         css=nt.get("css", ""),
                         model_type=genanki.Model.CLOZE if nt["kind"] == "cloze" else genanki.Model.FRONT_BACK, **kw)


def pb_parse(b):
    """Minimal protobuf wire-format reader: list of (field_number, wire_type, value). Raises ValueError if malformed."""
    out, i, n = [], 0, len(b)

    def varint():
        nonlocal i
        v = sh = 0
        while True:
            if i >= n or sh > 63:
                raise ValueError("truncated varint")
            x = b[i]; i += 1
            v |= (x & 0x7F) << sh; sh += 7
            if not x & 0x80:
                return v
    while i < n:
        key = varint()
        f, wt = key >> 3, key & 7
        if f == 0:
            raise ValueError("field number 0")
        if wt == 0:
            v = varint()
        elif wt == 2:
            ln = varint()
            if i + ln > n:
                raise ValueError("length overruns buffer")
            v = bytes(b[i:i + ln]); i += ln
        elif wt == 1 or wt == 5:
            ln = 8 if wt == 1 else 4
            if i + ln > n:
                raise ValueError("truncated fixed field")
            v = bytes(b[i:i + ln]); i += ln
        else:
            raise ValueError(f"unsupported wire type {wt}")
        out.append((f, wt, v))
    return out


def pb_str(fields, num, default=""):
    for f, wt, v in fields:
        if f == num:
            if wt != 2:
                raise ValueError(f"field {num} is not a string")
            return v.decode("utf-8")
    return default


def pb_int(fields, num, default=0):
    for f, wt, v in fields:
        if f == num:
            if wt != 0:
                raise ValueError(f"field {num} is not a varint")
            return v
    return default


EXTRA_NAME_RE = re.compile(r"^\s*(back[ _-]*extra|extra|notes?|explanation)\s*$", re.I)
TIER_RE = re.compile(r"^tier::(.+)$", re.I)


def field_map_for(kind, names):
    """card-record key -> note field name"""
    fm = {}
    if kind == "cloze":
        fm["text"] = names[0]
        for nm in names[1:]:
            if EXTRA_NAME_RE.match(nm):
                fm["extra"] = nm
                break
    else:
        fm["front"] = names[0]
        if len(names) > 1:
            fm["back"] = names[1]
        for nm in names[2:]:
            if EXTRA_NAME_RE.match(nm):
                fm["extra"] = nm
                break
    return fm


def read_notetypes(con, mids):
    """Return {mid: notetype dict}. Modern schema: protobuf blobs decoded by hand; old schema: col.models JSON."""
    tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    res = {}
    if "notetypes" in tables:
        for mid in mids:
            row = con.execute("select name, config from notetypes where id=?", (mid,)).fetchone()
            if row is None:
                sys.exit(f"note type {mid} is used by notes but missing from the collection")
            name, cfg = row
            nt = {"id": mid, "name": name}
            try:
                top = pb_parse(cfg)
                kind_n = pb_int(top, 1)
                if kind_n not in (0, 1):
                    raise ValueError(f"unknown notetype kind {kind_n}")
                nt["kind"] = "cloze" if kind_n == 1 else "basic"
                nt["css"] = pb_str(top, 3)
                nt["sort_field"] = pb_int(top, 2)
                nt["latex_pre"], nt["latex_post"] = pb_str(top, 5), pb_str(top, 6)
                nt["fields"] = [r[0] for r in con.execute("select name from fields where ntid=? order by ord", (mid,))]
                nt["templates"] = []
                for tname, tcfg in con.execute("select name, config from templates where ntid=? order by ord", (mid,)):
                    t = pb_parse(tcfg)
                    nt["templates"].append({"name": tname, "qfmt": pb_str(t, 1), "afmt": pb_str(t, 2)})
                # decode sanity: each field's config must parse too
                for (fc,) in con.execute("select config from fields where ntid=?", (mid,)):
                    pb_parse(fc)
                bad = None
                if not nt["fields"] or not nt["templates"]:
                    bad = "no fields or templates"
                elif any(not t["qfmt"] for t in nt["templates"]):
                    bad = "empty question template"
                elif (nt["kind"] == "cloze") != any("cloze:" in t["qfmt"] for t in nt["templates"]):
                    bad = "kind disagrees with templates"
                if bad:
                    raise ValueError(bad)
            except (ValueError, UnicodeDecodeError) as e:
                nt.setdefault("kind", "basic"); nt.setdefault("css", "")
                nt.setdefault("fields", [r[0] for r in con.execute("select name from fields where ntid=? order by ord", (mid,))])
                nt.setdefault("templates", [])
                nt["preserve_only"] = True
                nt["preserve_reason"] = f"could not decode note type reliably: {e}"
            res[mid] = nt
    else:
        raw = con.execute("select models from col").fetchone()[0]
        models = json.loads(raw)
        for mid in mids:
            m = models.get(str(mid))
            if m is None:
                sys.exit(f"note type {mid} is used by notes but missing from col.models")
            res[mid] = {"id": mid, "name": m["name"], "kind": "cloze" if m.get("type") == 1 else "basic",
                        "css": m.get("css", ""), "sort_field": m.get("sortf", 0),
                        "latex_pre": m.get("latexPre", ""), "latex_post": m.get("latexPost", ""),
                        "fields": [f["name"] for f in sorted(m["flds"], key=lambda f: f["ord"])],
                        "templates": [{"name": t["name"], "qfmt": t["qfmt"], "afmt": t["afmt"]}
                                      for t in sorted(m["tmpls"], key=lambda t: t["ord"])]}
    for nt in res.values():
        if nt["kind"] == "basic" and len(nt["fields"]) < 2 and not nt.get("preserve_only"):
            nt["preserve_only"] = True
            nt["preserve_reason"] = "basic note type with fewer than two fields cannot be mapped to front/back"
        nt["field_map"] = field_map_for(nt["kind"], nt["fields"]) if nt["fields"] else {}
    return res


def unit_id_for(last, taken):
    m = re.match(r"^(\d+(?:\.\d+)*)(?=\s|$)", last)
    base = m.group(1) if m else (slug(last).lower()[:24] or "unit")
    uid, k = base, 2
    while uid in taken:
        uid = f"{base}-{k}"; k += 1
    return uid


def derived_tag(t, title_slug):
    tl = t.lower()
    return tl.startswith(("kind::", "rel::", "answer::")) or tl.startswith(title_slug.lower() + "::") \
        or tl in ("beyond-source", "delete_me")


def cmd_import(d, args):
    anki = Path(args.anki)
    if not anki.exists():
        sys.exit(f"{anki} not found")
    con = sqlite3.connect(f"file:{anki}?mode=ro", uri=True)
    con.create_collation("unicase", lambda a, b: (a.lower() > b.lower()) - (a.lower() < b.lower()))
    root = args.root.replace("::", "\x1f")
    decks = {i: n for i, n in con.execute("select id, name from decks")} \
        if "decks" in {r[0] for r in con.execute("select name from sqlite_master")} else \
        {int(i): v["name"].replace("::", "\x1f") for i, v in json.loads(con.execute("select decks from col").fetchone()[0]).items()}
    # locate the root: exact name, or the same path under a common prefix (e.g. "root\x1f...")
    cands = {n[:len(n) - len(root)] if n.endswith("\x1f" + root) or n == root else None
             for n in decks.values() if n == root or n.endswith("\x1f" + root)}
    cands.discard(None)
    if not cands:
        sys.exit(f"no deck named {args.root!r} in the collection")
    if len(cands) > 1:
        sys.exit(f"deck {args.root!r} is ambiguous: found under prefixes {sorted(cands)}; pass the full path")
    prefix = cands.pop()
    full_root = prefix + root
    sel = {i: n for i, n in decks.items() if n == full_root or n.startswith(full_root + "\x1f")}
    base_depth = len(full_root.split("\x1f"))

    def unit_path(did):
        parts = decks[did].split("\x1f")[base_depth:]
        if args.units_at_depth:
            parts = parts[:args.units_at_depth]
        return "::".join(parts)
    # notes with a card in the selection; the unit is that of the note's first card
    qs = ",".join(str(i) for i in sel)
    first = {}
    for nid, did, odid, ord_, cid in con.execute(
            f"select nid, did, odid, ord, id from cards where did in ({qs}) or odid in ({qs}) order by nid, ord, id"):
        first.setdefault(nid, odid if odid in sel else did)
    notes = {}
    for nid, guid, mid, flds, tags in con.execute(
            f"select id, guid, mid, flds, tags from notes where id in (select nid from cards where did in ({qs}) or odid in ({qs})) order by id"):
        notes[nid] = (guid, mid, flds.split("\x1f"), tags.split())
    nts = read_notetypes(con, sorted({v[1] for v in notes.values()}))
    # units
    paths = sorted({unit_path(first[nid]) for nid in notes}, key=lambda p: [x.lower() for x in p.split("::")])
    deck_json = d / "deck.json"
    existing_cfg = json.loads(deck_json.read_text()) if deck_json.exists() else None
    uid_of = {}
    if existing_cfg:
        uid_of = {v: k for k, v in existing_cfg["units"].items()}
    taken = set(uid_of.values())
    for p in paths:
        if p not in uid_of:
            uid_of[p] = unit_id_for(p.split("::")[-1] if p else "root", taken) if p else "root"
            taken.add(uid_of[p])
    title = existing_cfg["title"] if existing_cfg else args.root
    title_slug = slug(title)
    # build records
    recs = defaultdict(list)
    for nid, (guid, mid, flds, tags) in notes.items():
        nt = nts[mid]
        names = nt["fields"]
        if len(flds) != len(names):
            sys.exit(f"note {nid}: {len(flds)} fields but note type {nt['name']!r} has {len(names)}")
        r = {"guid": guid, "type": nt["kind"], "notetype": nt["name"]}
        inv = {name: key for key, name in nt["field_map"].items()}
        other = {}
        for nm, val in zip(names, flds):
            if nm in inv:
                r[inv[nm]] = val
            else:
                other[nm] = val
        r["tags"] = [t for t in tags if not derived_tag(t, title_slug) and not TIER_RE.match(t)]
        tier = [TIER_RE.match(t).group(1) for t in tags if TIER_RE.match(t)]
        if tier:
            r["tier"] = tier[0]
        if any(t.lower() == "delete_me" for t in tags):
            r["delete"] = True
        r["other_fields"] = other
        recs[unit_path(first[nid])].append(r)
    d.mkdir(parents=True, exist_ok=True)
    (d / "cards").mkdir(exist_ok=True)
    nt_out = {nt["name"]: nt for nt in nts.values()}
    used_names = {nt["name"] for nt in nts.values()}
    if not args.sync:
        clash = [d / "cards" / f"{uid_of[p]}.jsonl" for p in recs if (d / "cards" / f"{uid_of[p]}.jsonl").exists()]
        if clash and not args.force:
            sys.exit("refusing to overwrite existing card files (use --force, or --sync to merge):\n  " +
                     "\n  ".join(map(str, clash)))
        n = 0
        for p, rs in recs.items():
            write_jsonl(d / "cards" / f"{uid_of[p]}.jsonl", rs); n += len(rs)
        (d / "notetypes.json").write_text(json.dumps(nt_out, indent=1, ensure_ascii=False) + "\n")
        if not deck_json.exists():
            deck_json.write_text(json.dumps({"title": title, "units": {uid_of[p]: p for p in uid_of}, "mode": "review",
                                             "source": f"imported from Anki deck {args.root}"}, indent=2, ensure_ascii=False) + "\n")
        print(f"imported {n} notes into {len(recs)} units, {len(nt_out)} note types"
              + "".join(f"\n  note type {x['name']!r} is preserve_only: {x['preserve_reason']}" for x in nt_out.values() if x.get("preserve_only")))
        return 0
    # ---- sync: merge by guid
    if existing_cfg is None:
        sys.exit("--sync needs an existing deck.json (run import without --sync first)")
    old_files = {u: read_jsonl(d / "cards" / f"{u}.jsonl") if (d / "cards" / f"{u}.jsonl").exists() else []
                 for u in existing_cfg["units"]}
    by_guid = {r["guid"]: (u, r) for u, rs in old_files.items() for r in rs if r.get("guid")}
    nts_by_name = {x["name"]: x for x in nts.values()}
    upd = new = unch = 0
    new_list, touched = [], set()
    for p, rs in recs.items():
        u = uid_of[p]
        for r in rs:
            hit = by_guid.get(r["guid"])
            if hit is None:
                old_files.setdefault(u, []).append(dict(r, _loc=""))
                touched.add(u); new += 1; new_list.append((u, r))
                continue
            fu, o = hit
            changed = False
            for k in ["type", "notetype"] + list(nts_by_name[r["notetype"]]["field_map"]):
                if k == "extra" and "extra" not in r:
                    continue
                # text that only differs by build sanitization (\lt, &lt;, ...) is unchanged
                if o.get(k, "") != r[k] and sanitize(o.get(k, "")) != sanitize(r[k]) \
                        and o.get(k, "") != unsanitize(r[k]):
                    o[k] = r[k]; changed = True
            if set(o.get("tags", [])) != set(r["tags"]):
                o["tags"] = r["tags"]; changed = True
            if (o.get("other_fields") or {}) != r["other_fields"]:
                if r["other_fields"] or "other_fields" in o:
                    o["other_fields"] = r["other_fields"]
                changed = True
            if "tier" in r and o.get("tier") != r["tier"]:
                o["tier"] = r["tier"]; changed = True
            if r.get("delete") and not o.get("delete"):
                o["delete"] = True; changed = True
            if changed:
                upd += 1; touched.add(fu)
            else:
                unch += 1
    missing = [(u, o) for u, rs in old_files.items() for o in rs if o.get("guid") and o["guid"] not in notes_guids(notes)]
    for u in touched:
        write_jsonl(d / "cards" / f"{u}.jsonl", old_files[u])
    cfg_changed = False
    for p, u in uid_of.items():
        if u not in existing_cfg["units"]:
            existing_cfg["units"][u] = p; cfg_changed = True
    if cfg_changed:
        deck_json.write_text(json.dumps(existing_cfg, indent=2, ensure_ascii=False) + "\n")
    allnt = load_notetypes(d)
    allnt.update(nt_out)
    (d / "notetypes.json").write_text(json.dumps(allnt, indent=1, ensure_ascii=False) + "\n")
    for u, r in new_list:
        print(f"NEW     {u}: {r['guid']} {plain(r.get('front') or r.get('text', ''))[:70]}")
    for u, o in missing:
        print(f"MISSING {u}: {o['guid']} {plain(o.get('front') or o.get('text', ''))[:70]} (kept; no longer in Anki)")
    print(f"sync: {upd} updated, {new} new, {len(missing)} missing, {unch} unchanged")
    return 0


def notes_guids(notes):
    if not hasattr(notes_guids, "cache") or notes_guids.cache[0] is not notes:
        notes_guids.cache = (notes, {v[0] for v in notes.values()})
    return notes_guids.cache[1]


# ---------------------------------------------------------------- main
def report(items, quiet=False):
    errs = sum(1 for s, _, _ in items if s == "ERROR")
    warns = sum(1 for s, _, _ in items if s == "WARN")
    for s, loc, msg in items:
        if not quiet or s == "ERROR":
            print(f"{s:5} {loc}: {msg}")
    print(f"-- {errs} errors, {warns} warnings")
    return 1 if errs else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    if len(sys.argv) > 1 and sys.argv[1] == "snapshot":   # no deck folder
        sp = argparse.ArgumentParser(prog="deckkit.py snapshot")
        sp.add_argument("cmd"); sp.add_argument("--profile", required=True, help="Anki profile folder holding collection.anki2")
        sp.add_argument("--out", required=True)
        sys.exit(cmd_snapshot(sp.parse_args()))
    ap.add_argument("deck", type=Path)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("graph"); p.add_argument("--units", nargs="*"); p.add_argument("--full", action="store_true")
    p.add_argument("--flagged", action="store_true",
                   help="review view: only flagged claims (* s ! &), main results and procedures, inferred/cross-unit edges")
    p = sub.add_parser("lint"); p.add_argument("--units", nargs="*"); p.add_argument("--source", help="folder of <unit>.txt to detect verbatim copying")
    p = sub.add_parser("coverage"); p.add_argument("--units", nargs="*"); p.add_argument("--z", type=float, default=2.0, help="outlier threshold in residual SDs")
    p = sub.add_parser("stamp"); p.add_argument("--units", nargs="*", help="rewrite only these units' card files")
    p.add_argument("--force", nargs="*", help="re-stamp these guids after rewriting them")
    p.add_argument("--force-file", help="file of guids, one per line, to re-stamp (safe for guids with shell characters)")
    p = sub.add_parser("cards"); p.add_argument("--units", nargs="*"); p.add_argument("--sample", type=int)
    p = sub.add_parser("fronts"); p.add_argument("unit"); p.add_argument("--only", help="file of guids to include")
    p.add_argument("--out")
    p = sub.add_parser("validate"); p.add_argument("--units", nargs="*")
    p = sub.add_parser("build"); p.add_argument("--out")
    p = sub.add_parser("import"); p.add_argument("--anki", required=True, help="snapshot of collection.anki2 (opened read-only)")
    p.add_argument("--root", required=True, help='Anki deck path, e.g. "Vector Calculus (Colley)"')
    p.add_argument("--units-at-depth", type=int, help="cut unit paths at this depth below the root (default: leaf decks)")
    p.add_argument("--sync", action="store_true", help="merge Anki edits into existing cards/ by guid")
    p.add_argument("--force", action="store_true", help="overwrite existing cards/ files")
    a = ap.parse_args()
    sys.exit({"graph": cmd_graph, "lint": cmd_lint, "coverage": cmd_coverage, "stamp": cmd_stamp, "cards": cmd_cards,
              "fronts": cmd_fronts, "validate": cmd_validate, "build": cmd_build, "import": cmd_import}[a.cmd](a.deck, a))


if __name__ == "__main__":
    main()
