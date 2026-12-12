"""Link note sentences to graph nodes (and, through the nodes, to transcript turns).

The exported notes carry no citations, so links are found by matching each node's name and
mentions against the sentence text (case-insensitive, whole words). No LLM call is involved.
"""
import re

HEADER = re.compile(r"^[A-Z][A-Z /&\-]{2,}$")
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")
# hub / filler names that would match almost every sentence
SKIP = {"patient", "clinician", "doctor", "provider", "pt", "he", "she", "they", "today", "none", "other"}


def norm(s):
    s = re.sub(r"[^a-z0-9]+", " ", str(s).lower())
    return re.sub(r"\s+", " ", s).strip()


def node_patterns(nodes):
    """node id -> list of compiled whole-word patterns (longest phrases first)."""
    out = {}
    for n in nodes:
        t = str(n.get("type") or n.get("entity_type") or "")
        if t.startswith("PERSON") or t in ("FINDING", "CLINICAL_STATEMENT"):   # names match everywhere; statements are sentences
            continue
        phrases = {norm(n.get("name", ""))} | {norm(m) for m in n.get("mentions", []) or []}
        phrases = {p for p in phrases if len(p) >= 3 and p not in SKIP and not p.isdigit()}
        if phrases:
            out[n["id"]] = [re.compile(r"\b" + re.escape(p) + r"\b") for p in sorted(phrases, key=len, reverse=True)]
    return out


def split_note(note):
    """-> [{"header": str|None, "sentences": [str]}] keeping the note's own section headers."""
    sections, cur = [], {"header": None, "sentences": []}
    for line in (note or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if HEADER.match(line) and len(line) < 60:
            if cur["header"] or cur["sentences"]:
                sections.append(cur)
            cur = {"header": line, "sentences": []}
            continue
        line = re.sub(r"^[-*•]\s*", "", line)
        cur["sentences"] += [s.strip() for s in SENT_SPLIT.split(line) if s.strip()]
    if cur["header"] or cur["sentences"]:
        sections.append(cur)
    return sections


def link_note(note, nodes):
    pats = node_patterns(nodes)
    turns_of = {n["id"]: n.get("turn_ids", []) or [] for n in nodes}
    sections, linked, total = [], set(), 0
    for sec in split_note(note):
        sents = []
        for s in sec["sentences"]:
            ns = norm(s)
            hits = [nid for nid, ps in pats.items() if any(p.search(ns) for p in ps)]
            turns = sorted({t for nid in hits for t in turns_of[nid]})
            sents.append({"text": s, "nodes": hits, "turns": turns})
            total += 1
            linked.update(hits)
        sections.append({"header": sec["header"], "sentences": sents})
    n_with = sum(1 for sec in sections for s in sec["sentences"] if s["nodes"])
    return {"sections": sections,
            "stats": {"sentences": total, "sentences_linked": n_with, "nodes_used": len(linked)}}
