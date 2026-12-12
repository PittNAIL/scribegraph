"""One live run: turns -> ScribeGraph graph (build_core.build) -> two notes (with / without
relations) -> demo format. Settings match the paper runs: clinical statements on, temperature 0, 1,800-character
segments, 6,000 tokens per extraction call, 2,048 per note."""
import concurrent.futures as cf
import json
import time
from pathlib import Path

from app.live import config
from app.live.pipeline import build_core
from app.live.pipeline.note import write_note
from app.statement_edges import compute_edges

_P = json.loads((Path(__file__).resolve().parents[1] / "assets" / "prompts.json").read_text())
KINDS = {  # session kind -> clinical-statement prompt and note framing (as in the paper's ACI / rehab runs)
    "visit": {"statements": "general", "framing": False, "label": "Medical visit"},
    "therapy": {"statements": "rehab", "framing": True, "label": "Therapy session"},
}


def stage_map(kind):
    return {_P["entity"]: "entities", _P["relation"]: "relations", _P["merge"]: "merge",
            _P["statements"][KINDS[kind]["statements"]]: "statements"}


def to_demo(nodes, rels):
    """Build format -> the demo graph format used by the precomputed data."""
    out = []
    for n in nodes:
        d = {"id": n["id"], "name": n.get("canonical_name", ""), "type": n.get("entity_type") or "OTHER",
             "attributes": n.get("attributes") or {}, "turn_ids": n.get("turn_ids") or [],
             "mentions": sorted({m.get("text", "") for m in n.get("mentions") or [] if m.get("text")})}
        if n.get("finding_meta"):
            d["finding"] = n["finding_meta"]
        out.append(d)
    rel = [{"source": r["source_node_id"], "target": r["target_node_id"],
            "relation": (r.get("llm_relation") or {}).get("relation", ""),
            "evidence_turn_ids": (r.get("llm_relation") or {}).get("evidence_turn_ids", [])} for r in rels]
    return out, rel


def run(turns, kind, client, progress=lambda **k: None):
    k = KINDS[kind]
    ent_sys, rel_sys = _P["entity"], _P["relation"]
    t0 = time.time()
    progress(stage="graph", segments=len(build_core.segments(turns, config.TARGET_CHARS)))
    nodes, rels, meta = build_core.build(
        "live", turns, client, (ent_sys, rel_sys), config.TARGET_CHARS, fine=True, attr_merge="first",
        findings=config.LIVE_STATEMENTS, findings_sys=_P["statements"][k["statements"]],
        seg_workers=max(1, config.SEG_WORKERS))
    build_s = time.time() - t0
    usage_graph = dict(client.usage)
    progress(stage="notes")
    t1 = time.time()
    with cf.ThreadPoolExecutor(2) as ex:                  # the two notes are independent
        fr = ex.submit(write_note, client, nodes, rels, True, k["framing"], config.NOTE_MAX_TOKENS, "note (with relations)")
        fn = ex.submit(write_note, client, nodes, rels, False, k["framing"], config.NOTE_MAX_TOKENS, "note (nodes only)")
        (note_rels, chars_rels), (note_nodes, chars_nodes) = fr.result(), fn.result()
    note_s = time.time() - t1
    dnodes, drels = to_demo(nodes, rels)
    return {
        "nodes": dnodes, "relations": drels, "statement_edges": compute_edges(dnodes),
        "notes": {"rels": note_rels, "nodes": note_nodes}, "kg_chars": {"rels": chars_rels, "nodes": chars_nodes},
        "meta": {**{k: v for k, v in meta.items() if k != "version"}, "kind": kind},
        "cost": {"graph_calls": usage_graph["calls"], "graph_prompt_tokens": usage_graph["prompt_tokens"],
                 "graph_completion_tokens": usage_graph["completion_tokens"], "graph_seconds": round(build_s, 1),
                 "note_seconds": round(note_s, 1), "calls": client.usage["calls"],
                 "prompt_tokens": client.usage["prompt_tokens"], "completion_tokens": client.usage["completion_tokens"],
                 "json_failures": client.fails},
    }
