"""ScribeGraph demo server: cached results for ACI-Bench test1 (ScribeGraph vs KOSMOS) and four made-up
rehab sessions (ScribeGraph vs KOSMOS, no reference notes), served to one HTML page.

Run:  .venv/bin/uvicorn app.main:app --reload   ->  http://localhost:8000
"""
import json
import os
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.linking import link_note, norm

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data"
ACI, SYN = DATA / "aci_test1", DATA / "synthetic_rehab"


def _json(p):
    return json.loads(Path(p).read_text())


def _jsonl(p):
    return [json.loads(l) for l in open(p) if l.strip()]


# ---- ACI-Bench test1 ----
ACI_ENC = {e["eid"]: e for e in _jsonl(ACI / "encounters.jsonl")}
ACI_NOTES = {n["eid"]: n for n in _jsonl(ACI / "notes.jsonl")}
ACI_SCORES = _json(ACI / "scores.json")
ACI_COST = {c["eid"]: c for c in _json(ACI / "cost.json")["per_encounter"]}
ACI_QUALITY = _json(ACI / "graph_quality.json")
ACI_FAITH = {s: _json(ACI / "faithfulness" / f"{s}.json") for s in ("ScribeGraph", "KOSMOS")}
ACI_GRAPHS = {"ScribeGraph": {e: _json(ACI / "scribegraph" / f"{e}.json") for e in ACI_ENC},
              "KOSMOS": {e: _json(ACI / "kosmos" / f"{e}.json") for e in ACI_ENC}}
FIG3 = _json(DATA / "paper_fig3.json")              # the paper's Figure 3 (graph quality and cost), Results tab
TABLE1 = _json(DATA / "paper_table1.json")          # the paper's Table 1 (note quality), shown on the Results tab

# ---- synthetic rehab ----
SYN_SESS = {s["eid"]: s for s in _json(SYN / "sessions.json")}
SYN_NOTES = {n["eid"]: n for n in _jsonl(SYN / "notes.jsonl")}
SYN_GRAPHS = {g: {e: _json(SYN / "graphs" / g / f"{e}.json") for e in SYN_SESS}
              for g in ("ScribeGraph", "KOSMOS")}

# systems shown per dataset: data keys and the note file key for each graph variant (rels / nodes)
SYSTEMS = {
    "aci": [{"key": "scribegraph", "label": "ScribeGraph", "graph": "ScribeGraph", "note": "ScribeGraph_{arm}"},
            {"key": "kosmos", "label": "KOSMOS", "graph": "KOSMOS", "note": "KOSMOS_{arm}"}],
    "synthetic": [{"key": "scribegraph", "label": "ScribeGraph", "graph": "ScribeGraph", "note": "scribegraph_{arm}"},
                  {"key": "kosmos", "label": "KOSMOS", "graph": "KOSMOS", "note": "kosmos_{arm}"}],
}

app = FastAPI(title="ScribeGraph: Leveraging Enhanced Knowledge Graphs for Automated Clinical Documentation in Ambient AI")

# Live mode ("Try your own" in the page): LIVE_MODE=1 turns it on, LIVE_MODE=0 turns it off. If LIVE_MODE is not set, it is on when a model is
# configured (LLM_BASE_URL set to anything but "mock"). When off, nothing from app/live is imported.
_lm, _url = os.getenv("LIVE_MODE"), os.getenv("LLM_BASE_URL", "")
LIVE_MODE = _lm == "1" or (_lm is None and _url.strip() not in ("", "mock"))
# Which view the page opens on: "precomputed" (Paper results; default) or "live" (Try your own, only when live mode is on).
DEFAULT_VIEW = os.getenv("DEFAULT_VIEW", "precomputed") if LIVE_MODE else "precomputed"
if LIVE_MODE:
    from app.live.routes import info as live_info, router as live_router
    app.include_router(live_router)


def ntype(n):
    return n.get("type") or n.get("entity_type") or "OTHER"


STATEMENT = "CLINICAL_STATEMENT"     # FINDING nodes of ScribeGraph, shown as clinical statements


def clean_nodes(nodes):
    return [{"id": n["id"], "name": n.get("name", ""),
             "type": STATEMENT if ntype(n) in ("FINDING", STATEMENT) else ntype(n), "attributes": n.get("attributes") or {},
             "turn_ids": n.get("turn_ids") or [], "mentions": n.get("mentions") or [],
             **({"finding": n["finding"]} if n.get("finding") else {})} for n in nodes]


def statement_edges(g, nodes):
    """'about' edges from each clinical statement to the entities it is about. Uses the edges stored with the graph
    (computed by app/statement_edges.py: name, mention alias or fuzzy match); falls back to an exact-name match on the
    statement's 'about' list when a graph has none."""
    if g.get("statement_edges") is not None:
        return [{"source": e["source"], "target": e["target"], "relation": "about", "kind": "statement"}
                for e in g["statement_edges"]]
    by_name = {norm(n["name"]): n["id"] for n in nodes if n["type"] != STATEMENT}
    out = []
    for n in nodes:
        for a in (n.get("finding") or {}).get("about") or []:
            tid = by_name.get(norm(a))
            if tid:
                out.append({"source": n["id"], "target": tid, "relation": "about", "kind": "statement"})
    return out


MENTION = re.compile(r"^The conversation mentions (.+?)(?:, with .*)?\.$")


def faith_items(sys_graph, eid, nodes):
    """Judged graph items for one encounter; each tied to a node id when the text names one."""
    items = ACI_FAITH.get(sys_graph, {}).get("per_encounter", {}).get(eid, [])
    by_name = {norm(n["name"]): n["id"] for n in nodes}
    out = []
    for it in items:
        nid = None
        if it["kind"] == "finding":
            nid = by_name.get(norm(it["text"]))
        else:
            m = MENTION.match(it["text"])
            if m:
                nid = by_name.get(norm(m.group(1)))
        out.append({**it, "node": nid})
    return out


@app.get("/api/meta")
def meta():
    aci = [{"eid": e["eid"], "label": f"{e['eid']} · {e['dataset']} · {len(e['turns'])} turns"}
           for e in sorted(ACI_ENC.values(), key=lambda x: x["idx"])]
    syn = [{"eid": s["eid"], "label": f"{s['eid'].replace('synth_', '').replace('_', ' ')} · made up · {len(s['turns'])} turns"}
           for s in SYN_SESS.values()]
    return {"datasets": {"aci": {"label": "ACI-Bench", "items": aci, "systems": SYSTEMS["aci"]},
                         "synthetic": {"label": "Synthetic", "items": syn, "systems": SYSTEMS["synthetic"]}},
            "table1": TABLE1, "fig3": FIG3,
            "cost_mean": _cost_mean(),
            "live": live_info() if LIVE_MODE else {"enabled": False},
            "default_view": DEFAULT_VIEW}


def _cost_mean():
    rows = list(ACI_COST.values())
    m = lambda f: round(sum(f(r) for r in rows) / len(rows), 1)
    return {"n": len(rows),
            "scribegraph": {"calls": m(lambda r: r["ScribeGraph"]["calls"] + 1),   # + the turn-splitting call shared with KOSMOS (3S+2, as in the paper)
                            "tokens": m(lambda r: _tok(r["ScribeGraph"])),
                            "seconds": m(lambda r: r["ScribeGraph"]["build_seconds"])},
            "kosmos": {"calls": m(lambda r: r["KOSMOS"]["llm_calls_logged"]),
                       "tokens": m(lambda r: _tok(r["KOSMOS"])),
                       "seconds": m(lambda r: r["KOSMOS"]["llm_seconds"])}}


def _tok(c):
    """Measured tokens (prompt + completion, as reported by the model server, from a rebuild with the same settings)."""
    return (c.get("prompt_tokens") or 0) + (c.get("completion_tokens") or 0)


@app.get("/api/item/{dataset}/{eid}")
def item(dataset: str, eid: str, arm: str = "rels"):
    if dataset not in SYSTEMS:
        raise HTTPException(404, "Unknown dataset")
    if arm not in ("rels", "nodes"):
        raise HTTPException(400, "arm must be rels or nodes")
    if dataset == "aci":
        if eid not in ACI_ENC:
            raise HTTPException(404, f"Unknown encounter {eid}")
        enc, notes, graphs = ACI_ENC[eid], ACI_NOTES.get(eid, {}), ACI_GRAPHS
    else:
        if eid not in SYN_SESS:
            raise HTTPException(404, f"Unknown session {eid}")
        enc, notes, graphs = SYN_SESS[eid], SYN_NOTES.get(eid, {}), SYN_GRAPHS
    systems = {}
    for s in SYSTEMS[dataset]:
        g = graphs[s["graph"]][eid]
        nodes = clean_nodes(g["nodes"])
        rels = [{"source": r["source"], "target": r["target"], "relation": r.get("relation", ""),
                 "evidence_turn_ids": r.get("evidence_turn_ids") or []} for r in g.get("relations", [])]
        key = s["note"].format(arm=arm)
        note = notes.get(key, "")
        out = {"label": s["label"], "nodes": nodes, "relations": rels, "statement_edges": statement_edges(g, nodes),
               "meta": g.get("meta", {}), "note": link_note(note, nodes), "note_key": key}
        if dataset == "aci":
            out["scores"] = ACI_SCORES.get("per_encounter", {}).get(eid, {}).get(key)
            out["faith"] = faith_items(s["graph"], eid, nodes)
        systems[s["key"]] = out
    return {"dataset": dataset, "eid": eid, "turns": enc["turns"], "gold_note": enc.get("gold_note"),
            "arm": arm, "systems": systems,
            "cost": ACI_COST.get(eid) if dataset == "aci" else None,
            "graph_metrics": graph_metrics(eid, systems) if dataset == "aci" else None}


def graph_metrics(eid, systems):
    """Figure 3's graph metrics for one encounter: coverage = MedCon recall of the graph text against the reference
    note; faithful = share of graph items supported by the turns they cite (Llama-3.3-70B judge)."""
    out = {}
    for key, name in (("scribegraph", "ScribeGraph"), ("kosmos", "KOSMOS")):
        cov = ACI_QUALITY.get(name, {}).get("graphtext_medcon", {}).get("per_encounter", {}).get(eid, {})
        items = systems.get(key, {}).get("faith") or []
        out[key] = {"coverage": cov.get("r"),
                    "faithful": (sum(1 for x in items if x.get("cited")) / len(items)) if items else None}
    cost = ACI_COST.get(eid, {})     # measured per-encounter tokens for both systems
    out["scribegraph"]["tokens"] = _tok(cost.get("ScribeGraph", {}))
    out["kosmos"]["tokens"] = _tok(cost.get("KOSMOS", {}))
    return out


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
