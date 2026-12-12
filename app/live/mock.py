"""LLM_BASE_URL=mock: replay a sample session's precomputed graph and notes, with the stages paced like a real run,
so the live interface can be tried without a model. Any other text is refused with a message."""
import json
import time
from pathlib import Path

from app.live import config
from app.live.pipeline.build_core import segments
from app.live.turns import parse, to_text

DATA = Path(__file__).resolve().parents[2] / "data" / "synthetic_rehab"


def samples():
    sess = json.loads((DATA / "sessions.json").read_text())
    return [{"id": s["eid"], "label": s["eid"].replace("synth_", "").replace("_", " ") + " (made up)",
             "kind": "therapy", "text": to_text(s["turns"])} for s in sess]


def _key(turns):
    return [(t["speaker"], t["text"].strip()) for t in turns]


def run(turns, kind, job, step=0.7):
    match = next((s for s in samples() if _key(parse(s["text"])) == _key(turns)), None)
    if not match:
        raise RuntimeError("Mock mode only replays the sample sessions. Load a sample, or connect a model "
                           "(set LLM_BASE_URL and LLM_MODEL) to run your own text.")
    eid = match["id"]
    g = json.loads((DATA / "graphs" / "ScribeGraph" / f"{eid}.json").read_text())
    notes = next(json.loads(l) for l in open(DATA / "notes.jsonl") if json.loads(l)["eid"] == eid)
    segs = segments(turns, config.TARGET_CHARS)
    job["segments"] = len(segs)
    job["stage"] = "graph"
    shown = set()
    for i, seg in enumerate(segs, 1):
        ids = {t["turn_id"] for t in seg}
        for stage in ("entities", "relations", "statements"):
            time.sleep(step)
            if job["cancel"].is_set():
                raise RuntimeError("Stopped")
            job["done"][stage] += 1
            if stage == "entities":
                new = [n for n in g["nodes"] if n["type"] != "FINDING" and n["id"] not in shown and ids & set(n["turn_ids"])]
                shown |= {n["id"] for n in new}
                job["partial"] += [{"name": n["name"], "type": n["type"], "segment": i} for n in new]
            job["log"] = (job["log"] + [f"segment {i}/{len(segs)}: {stage}"])[-40:]
    time.sleep(step); job["done"]["merge"] = 1; job["stage"] = "notes"
    time.sleep(step * 2); job["done"]["notes"] = 2
    u = (g.get("meta") or {}).get("usage") or {}
    return {"nodes": g["nodes"], "relations": g["relations"], "statement_edges": g.get("statement_edges", []),
            "notes": {"rels": notes["scribegraph_rels"], "nodes": notes["scribegraph_nodes"]}, "kg_chars": {}, "meta": g.get("meta", {}),
            "cost": {"graph_calls": u.get("calls"), "graph_prompt_tokens": u.get("prompt_tokens"),
                     "graph_completion_tokens": u.get("completion_tokens"),
                     "graph_seconds": (g.get("meta") or {}).get("seconds"), "note_seconds": None,
                     "calls": u.get("calls"), "prompt_tokens": u.get("prompt_tokens"),
                     "completion_tokens": u.get("completion_tokens"), "json_failures": 0,
                     "replayed": True}}
