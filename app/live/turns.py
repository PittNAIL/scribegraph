"""Pasted text -> numbered turns.

Accepted line formats (case-insensitive): "[doctor] ...", "[patient] ...", "Doctor: ...", "D: ...", "Patient: ...",
"P: ...", and clinician / therapist / provider / nurse for the clinician. A line without a speaker label continues
the previous turn. If no line has a label, each non-empty line is a turn, alternating clinician and patient."""
import re

CLIN = r"doctor|dr|d|clinician|therapist|provider|nurse"
PAT = r"patient|p|pt|client"
LABEL = re.compile(rf"^\s*(?:\[(?P<b>{CLIN}|{PAT})\]|(?P<c>{CLIN}|{PAT})\s*:)\s*(?P<t>.*)$", re.I)


def _who(label):
    return "P" if re.fullmatch(PAT, label, re.I) else "D"


def parse(text):
    lines = [l.rstrip() for l in (text or "").splitlines() if l.strip()]
    labelled = [LABEL.match(l) for l in lines]
    turns = []
    if any(labelled):
        for l, m in zip(lines, labelled):
            if m:
                turns.append({"speaker": _who(m.group("b") or m.group("c")), "text": m.group("t").strip()})
            elif turns:
                turns[-1]["text"] += " " + l.strip()
            else:
                turns.append({"speaker": "D", "text": l.strip()})
    else:
        turns = [{"speaker": "DP"[i % 2], "text": l.strip()} for i, l in enumerate(lines)]
    turns = [t for t in turns if t["text"]]
    for i, t in enumerate(turns, 1):
        t["turn_id"] = f"t{i:04d}"
    return [{"turn_id": t["turn_id"], "speaker": t["speaker"], "text": t["text"]} for t in turns]


def to_text(turns):
    """Turns -> pasteable text ("[doctor] ..." / "[patient] ...")."""
    return "\n".join(f"[{'patient' if t['speaker'] == 'P' else 'doctor'}] {t['text']}" for t in turns)
