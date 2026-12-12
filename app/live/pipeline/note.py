"""Graph -> note, as in the paper (KOSMOS graph-only note prompt, no citations):
node / relation summaries -> plain-text graph (KOSMOS _kg_to_text) -> KOSMOS note prompt -> one LLM call ->
fences and citations stripped."""
import json
import re
from collections import OrderedDict
from pathlib import Path

_A = json.loads((Path(__file__).resolve().parents[1] / "assets" / "note_prompt.json").read_text())
_CITE = re.compile(r"\s*\[(?:p?n\d+(?:_n\d+)?)\]")      # graph_to_note.py
_CITE_NUM = re.compile(r"\[\d+\]")                       # prompts_kosmos.strip_citations


def _summarize_node(n):
    return {"id": n.get("id"), "class": n.get("class"), "entity_type": n.get("entity_type"),
            "canonical_name": n.get("canonical_name"), "attributes": n.get("attributes", {})}


def _summarize_relationship(rel):
    meta = rel.get("llm_relation") or {}
    relation = meta.get("relation") or rel.get("relation")
    if not relation or relation == "no_relation":
        return None
    return {"relation": relation, "direction": meta.get("direction", "source->target"),
            "source_canonical_name": rel.get("source_canonical_name"),
            "target_canonical_name": rel.get("target_canonical_name")}


def kg_to_text(node_summaries, rel_summaries):
    """KOSMOS graph serializer (plain-text graph), unchanged."""
    groups = OrderedDict()
    for n in node_summaries:
        et = (n.get("entity_type") or n.get("class") or "OTHER").replace("_", " ").title()
        name = n.get("canonical_name") or ""
        if not name:
            continue
        attrs = {k: v for k, v in (n.get("attributes") or {}).items() if v not in (None, "", "none")}
        extra = ("; ".join(f"{k}={v}" for k, v in attrs.items()))
        groups.setdefault(et, []).append(f"{name}" + (f" ({extra})" if extra else ""))
    lines = ["Entities extracted from the visit:"]
    for et, items in groups.items():
        lines.append(f"- {et}: " + "; ".join(items))
    if rel_summaries:
        lines.append("Relationships:")
        for r in rel_summaries:
            s = r.get("source_canonical_name"); t = r.get("target_canonical_name")
            rel = (r.get("relation") or "").replace("_", " ")
            if s and t and rel:
                if r.get("direction") == "target->source":
                    s, t = t, s
                lines.append(f"- {s} {rel} {t}")
    return "\n".join(lines)


def build_messages(nodes, relationship_candidates, include_relationships, framing=False):
    node_summaries = [_summarize_node(n) for n in nodes if n.get("id")]
    rel_summaries = []
    if include_relationships:
        rel_summaries = [s for s in (_summarize_relationship(r) for r in relationship_candidates) if s]
    user_input = "KNOWLEDGE_GRAPH\n" + kg_to_text(node_summaries, rel_summaries)
    msgs = [dict(m) for m in _A["messages"]]
    if framing and _A.get("framing_minimal"):            # KOSMOS_DOMAIN_FRAMING=minimal (therapy sessions)
        msgs[0]["content"] = msgs[0]["content"] + "\n\n" + _A["framing_minimal"]   # as graph_to_note.py leaves it
    msgs[-1]["content"] = user_input.strip()
    return msgs, user_input


def clean(note):
    t = str(note or "").strip()
    if t.startswith("```"):
        parts = t.split("```", 2)
        if len(parts) == 3:
            t = parts[1].strip()
    if t.startswith("json"):
        t = t[len("json"):].lstrip()
    t = _CITE.sub("", t)
    t = _CITE_NUM.sub("", t)
    t = re.sub(r"[ \t]+([.,;:])", r"\1", t)
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r" +\n", "\n", t)
    return t.strip()


def write_note(client, nodes, rels, include_relationships, framing, max_tokens, stage):
    msgs, user_input = build_messages(nodes, rels, include_relationships, framing)
    return clean(client.text_call(msgs, max_tokens, stage=stage)), len(user_input)
