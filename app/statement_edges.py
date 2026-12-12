"""'about' edges from each clinical statement to the entities it is about -- the rule used for the paper's graphs:
exact name, then mention alias, then fuzzy match (SequenceMatcher ratio >= 0.9).
Works on the demo graph format (name / type / mentions as strings) and the build format (canonical_name /
entity_type / mentions as objects)."""
import re
from difflib import SequenceMatcher

STATEMENT = ("FINDING", "CLINICAL_STATEMENT")


def norm(name):
    """Same name normalisation as the graph builder (build_core.norm)."""
    s = re.sub(r"\s+", " ", str(name).strip().lower())
    s = re.sub(r"^(the|a|an|my|your|his|her)\s+", "", s)
    return s.strip(" .,;:!?\"'")


def _type(n):
    return n.get("type") or n.get("entity_type")


def _name(n):
    return n.get("name") or n.get("canonical_name") or ""


def compute_edges(nodes):
    ents = [n for n in nodes if _type(n) not in STATEMENT]
    canon = {norm(_name(n)): n["id"] for n in ents}
    alias = {}
    for n in ents:
        for m in n.get("mentions") or []:
            alias.setdefault(norm(m if isinstance(m, str) else m.get("text", "")), n["id"])
    pool = [(k, v) for k, v in list(canon.items()) + list(alias.items()) if k]
    turns = {n["id"]: set(n.get("turn_ids") or []) for n in ents}
    edges = []
    for n in nodes:
        if _type(n) not in STATEMENT:
            continue
        linked = set()
        for name in (n.get("finding") or n.get("finding_meta") or {}).get("about") or []:
            k = norm(name)
            if not k:
                continue
            if k in canon:
                tid, how = canon[k], "exact"
            elif k in alias:
                tid, how = alias[k], "alias"
            else:
                best = max(pool, key=lambda kv: SequenceMatcher(None, k, kv[0]).ratio(), default=None)
                if not best or SequenceMatcher(None, k, best[0]).ratio() < 0.9:
                    continue
                tid, how = best[1], "fuzzy"
            if tid in linked:
                continue
            linked.add(tid)
            edges.append({"source": n["id"], "target": tid, "relation": "about", "match": how,
                          "evidence_turn_ids": sorted(set(n.get("turn_ids") or []) & turns[tid])})
    return edges
