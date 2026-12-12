"""ScribeGraph graph construction (the paper's Steps 1-5), the same code as used for the paper's runs.
Constants (prompts, relation vocabulary, types) come from assets/prompts.json."""
import concurrent.futures as cf
import json
import re
import time
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

_P = json.loads((Path(__file__).resolve().parents[1] / "assets" / "prompts.json").read_text())
CATEGORY_TYPE = _P["category_type"]
FINE_TYPES = _P["fine_types"]
REL_NAMES = set(_P["rel_names"])
MERGE_SYSTEM = _P["merge"]
FINDINGS_SYSTEM = _P["statements"]["rehab"]

def segments(turns, target):
    """Whole turns, ~target chars each, each segment starting with the previous segment's last turn."""
    segs, cur, size = [], [], 0
    for t in turns:
        n = len(t["text"]) + 12
        if cur and size + n > target:
            segs.append(cur)
            cur, size = [cur[-1]], len(cur[-1]["text"]) + 12
        cur.append(t); size += n
    if cur and (not segs or cur != [segs[-1][-1]]):
        segs.append(cur)
    return segs

def norm(name):
    s = re.sub(r"\s+", " ", str(name).strip().lower())
    s = re.sub(r"^(the|a|an|my|your|his|her)\s+", "", s)
    return s.strip(" .,;:!?\"'")

def parse_json(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    i, j = text.find("{"), text.rfind("}")
    return json.loads(text[i:j + 1]) if i != -1 and j > i else None

def _segment_llm(seg, cli, sys_prompt, fine, findings, findings_sys, log_usage):
    """--seg-workers > 1 (opt-in): the LLM calls of ONE segment, same prompts / parsing as the sequential loop in build();
    the relation and statement calls (both need only this segment's entities) run concurrently. Returns
    (res, segment findings, usage dict or None); usage is per thread, so it is returned and summed by the caller."""
    if log_usage:
        cli.usage_reset()
    valid = {t["turn_id"] for t in seg}
    user = "Segment turns:\n" + "\n".join(f"[{t['turn_id']}] {t['speaker']}: {t['text']}" for t in seg)
    seg_finds = []
    if not isinstance(sys_prompt, tuple):
        res = cli.json_call(sys_prompt, user) or {}
        return res, seg_finds, (dict(cli.local.u) if log_usage else None)
    ent_sys, rel_sys = sys_prompt
    found = [e for e in ((cli.json_call(ent_sys, user) or {}).get("entities") or []) if isinstance(e, dict) and e.get("name")]
    rels_out, fr = [], {}
    if found:
        listing = "\n".join(f"- {e['name']} ({e.get('type') if fine and e.get('type') else str(e.get('category', ''))[:1]})"
                            for e in found)
        rel_user = user + "\n\nEntities extracted from this segment:\n" + listing
        fnd_user = user + "\n\nEntities extracted from this segment:\n" + "\n".join(f"- {e['name']}" for e in found)

        def rel_call():
            if log_usage:
                cli.usage_reset()
            out = (cli.json_call(rel_sys, rel_user) or {}).get("relations") or []
            return out, (dict(cli.local.u) if log_usage else None)

        def fnd_call():
            if log_usage:
                cli.usage_reset()
            out = cli.json_call(findings_sys or FINDINGS_SYSTEM, fnd_user) or {}
            return out, (dict(cli.local.u) if log_usage else None)
        base = dict(cli.local.u) if log_usage else None
        with cf.ThreadPoolExecutor(2) as ex:
            f_rel = ex.submit(rel_call)
            f_fnd = ex.submit(fnd_call) if findings else None
            (rels_out, u_rel) = f_rel.result()
            (fr, u_fnd) = f_fnd.result() if f_fnd else ({}, None)
        if log_usage:
            for u in (u_rel, u_fnd):
                if u:
                    for k in base:
                        base[k] += u[k]
            cli.local.u = base
    for f in fr.get("findings") or []:
        if isinstance(f, dict) and str(f.get("statement", "")).strip():
            seg_finds.append({"statement": str(f["statement"]).strip(),
                              "basis": f.get("basis") if f.get("basis") in ("stated", "inferred") else None,
                              "turns": [x for x in (f.get("turn_ids") or []) if x in valid],
                              "about": [str(x) for x in (f.get("about") or []) if x]})
    return {"entities": found, "relations": rels_out}, seg_finds, (dict(cli.local.u) if log_usage else None)

def build(eid, turns, cli, sys_prompt, target, fine=False, attr_merge="first", findings=False, findings_sys=None,
          seg_workers=1):
    """attr_merge: "first" (default) keeps the first value seen per attribute; "all" keeps every distinct value, in order
    of appearance, joined with " | " (a repeated activity keeps all its counts / assistance / cues, not only the first)."""
    t0 = time.time()
    segs = segments(turns, target)
    ents = {}                                    # norm name -> record
    rels = defaultdict(set)                      # (src, rel, tgt) -> evidence turn ids
    finds = []                                   # --findings: [{statement, basis, turns, about}]
    pre = None                                   # --seg-workers > 1 (opt-in): all segments' LLM calls run concurrently
    if seg_workers > 1:
        log_usage = getattr(cli.local, "u", None) is not None
        base = dict(cli.local.u) if log_usage else None
        with cf.ThreadPoolExecutor(seg_workers) as ex:
            pre = list(ex.map(lambda sg: _segment_llm(sg, cli, sys_prompt, fine, findings, findings_sys, log_usage), segs))
        if log_usage:                            # per-thread usage -> this encounter's usage
            for _, _, u in pre:
                for k in base:
                    base[k] += u[k]
            cli.local.u = base
    for si, seg in enumerate(segs):
        valid = {t["turn_id"] for t in seg}
        user = "Segment turns:\n" + "\n".join(f"[{t['turn_id']}] {t['speaker']}: {t['text']}" for t in seg)
        if pre is not None:                      # results of the concurrent calls, consumed in segment order
            res, seg_finds, _ = pre[si]
            finds += seg_finds
        elif isinstance(sys_prompt, tuple):      # v2: exhaustive entity call, then a relation call
            ent_sys, rel_sys = sys_prompt
            found = [e for e in ((cli.json_call(ent_sys, user) or {}).get("entities") or [])
                     if isinstance(e, dict) and e.get("name")]
            rels_out = []
            if found:
                listing = "\n".join(f"- {e['name']} ({e.get('type') if fine and e.get('type') else str(e.get('category', ''))[:1]})"
                                    for e in found)
                rr = cli.json_call(rel_sys, user + "\n\nEntities extracted from this segment:\n" + listing) or {}
                rels_out = rr.get("relations") or []
            res = {"entities": found, "relations": rels_out}
            if findings and found:
                fr = cli.json_call(findings_sys or FINDINGS_SYSTEM, user + "\n\nEntities extracted from this segment:\n" +
                                   "\n".join(f"- {e['name']}" for e in found)) or {}
                for f in fr.get("findings") or []:
                    if isinstance(f, dict) and str(f.get("statement", "")).strip():
                        finds.append({"statement": str(f["statement"]).strip(),
                                      "basis": f.get("basis") if f.get("basis") in ("stated", "inferred") else None,
                                      "turns": [x for x in (f.get("turn_ids") or []) if x in valid],
                                      "about": [str(x) for x in (f.get("about") or []) if x]})
        else:                                    # v1: one call returns entities and relations
            res = cli.json_call(sys_prompt, user) or {}
        for e in res.get("entities") or []:
            if not isinstance(e, dict) or not e.get("name"):
                continue
            k = norm(e["name"])
            rec = ents.setdefault(k, {"name": str(e["name"]).strip(), "cats": Counter(), "turns": set(),
                                      "attrs": {}, "mentions": []})
            cat = str(e.get("category", "")).strip()[:1].upper()
            if cat in CATEGORY_TYPE:
                rec["cats"][cat] += 1
            ft = str(e.get("type", "")).strip().upper()
            if fine and ft in FINE_TYPES:
                rec.setdefault("types", Counter())[ft] += 1
            tids = [x for x in (e.get("turn_ids") or []) if x in valid]
            rec["turns"].update(tids)
            rec["mentions"].append({"text": str(e["name"]), "turn_ids": tids})
            for ak, av in (e.get("attributes") or {}).items():
                if av in (None, "", "none", []):
                    continue
                if attr_merge == "all":
                    vals = rec["attrs"].setdefault(ak, [])
                    if str(av) not in vals:
                        vals.append(str(av))
                elif ak not in rec["attrs"]:
                    rec["attrs"][ak] = str(av)
        for r in res.get("relations") or []:
            if not isinstance(r, dict) or r.get("relation") not in REL_NAMES:
                continue
            s, t = norm(r.get("source", "")), norm(r.get("target", ""))
            if s and t and s != t:
                rels[(s, r["relation"], t)].update(x for x in (r.get("evidence_turn_ids") or []) if x in valid)
    for who, cat in (("patient", "A"), ("clinician", "A")):   # relation hubs, as KOSMOS seeds them
        if any(who in (s, t) for s, _, t in rels) and who not in ents:
            ents[who] = {"name": who, "cats": Counter({cat: 1}), "turns": set(), "attrs": {}, "mentions": []}
    rels = {k: v for k, v in rels.items() if k[0] in ents and k[2] in ents}

    # one call to merge exact synonyms across segments
    canon = {k: k for k in ents}
    if len(ents) > 1:
        names = [ents[k]["name"] for k in ents]
        res = cli.json_call(MERGE_SYSTEM, "Entity names:\n" + "\n".join(f"- {n}" for n in names)) or {}
        for grp in res.get("groups") or []:
            keys = [norm(g) for g in grp if norm(g) in ents]
            if len(keys) >= 2:
                head = max(keys, key=lambda k: (len(ents[k]["mentions"]), -len(k)))
                for k in keys:
                    canon[k] = head
    merged = {}
    for k, rec in ents.items():
        h = canon[k]
        m = merged.setdefault(h, {"name": ents[h]["name"], "cats": Counter(), "turns": set(), "attrs": {}, "mentions": []})
        m["cats"].update(rec["cats"]); m["turns"] |= rec["turns"]; m["mentions"] += rec["mentions"]
        if rec.get("types"):
            m.setdefault("types", Counter()).update(rec["types"])
        for ak, av in rec["attrs"].items():
            if attr_merge == "all":
                vals = m["attrs"].setdefault(ak, [])
                vals += [v for v in av if v not in vals]
            else:
                m["attrs"].setdefault(ak, av)
    if attr_merge == "all":
        for m in merged.values():
            m["attrs"] = {ak: " | ".join(v) for ak, v in m["attrs"].items()}
    edges = defaultdict(set)
    for (s, r, t), ev in rels.items():
        s, t = canon[s], canon[t]
        if s != t:
            edges[(s, r, t)] |= ev

    nid = {k: f"n{i + 1:04d}" for i, k in enumerate(merged)}

    def etype(k, m):
        if fine:                                  # fine type, hubs fixed, else fall back to the A-H mapping
            if k in ("patient", "clinician"):
                return "PERSON_" + k.upper()
            if m.get("types"):
                return m["types"].most_common(1)[0][0]
        return CATEGORY_TYPE.get(m["cats"].most_common(1)[0][0]) if m["cats"] else "OTHER"
    nodes = [{"id": nid[k], "encounter_id": eid, "class": None,
              "entity_type": etype(k, m),
              "canonical_name": m["name"], "attributes": m["attrs"], "ontology": None,
              "turn_ids": sorted(m["turns"]),
              "mentions": [{"mention_id": f"{nid[k]}_m{j}", "text": x["text"], "turn_id": (x["turn_ids"] or [None])[0]}
                           for j, x in enumerate(m["mentions"])]}
             for k, m in merged.items()]
    rel_out = [{"pair_id": f"p{i:04d}", "source_node_id": nid[s], "target_node_id": nid[t],
                "source_canonical_name": merged[s]["name"], "target_canonical_name": merged[t]["name"],
                "llm_relation": {"relation": r, "direction": "source->target", "explanation": "",
                                 "evidence_turn_ids": sorted(ev)}}
               for i, ((s, r, t), ev) in enumerate(edges.items())]
    meta = {"n_segments": len(segs), "n_entities_pre_merge": len(ents), "n_nodes": len(nodes),
            "n_relations": len(rel_out), "seconds": round(time.time() - t0, 1),
            "version": "v3" if fine else ("v2" if isinstance(sys_prompt, tuple) else "v1")}
    if seg_workers > 1:
        meta["seg_workers"] = seg_workers
    if attr_merge != "first":
        meta["attr_merge"] = attr_merge
    if findings:                                  # FINDING nodes, near-duplicates (>= 0.9 similar) merged
        kept = []
        for f in finds:
            dup = next((k for k in kept if SequenceMatcher(None, norm(k["statement"]), norm(f["statement"])).ratio() >= 0.9), None)
            if dup:
                dup["turns"] = sorted(set(dup["turns"]) | set(f["turns"]))
                dup["about"] += [x for x in f["about"] if x not in dup["about"]]
            else:
                kept.append(dict(f))
        nodes += [{"id": f"n{len(merged) + i + 1:04d}", "encounter_id": eid, "class": None, "entity_type": "FINDING",
                   "canonical_name": f["statement"], "attributes": {}, "ontology": None, "turn_ids": sorted(f["turns"]),
                   "finding_meta": {"basis": f["basis"], "about": f["about"]},
                   "mentions": [{"mention_id": f"n{len(merged) + i + 1:04d}_m0", "text": f["statement"],
                                 "turn_id": (sorted(f["turns"]) or [None])[0]}]}
                  for i, f in enumerate(kept)]
        meta.update(n_findings=len(kept), n_findings_raw=len(finds), n_nodes=len(nodes))
    return nodes, rel_out, meta
