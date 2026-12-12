"""/api/live endpoints (mounted only when LIVE_MODE=1)."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.linking import link_note
from app.live import config, jobs, mock, own_model, quota
from app.live.pipeline.run import KINDS
from app.live.turns import parse

router = APIRouter(prefix="/api/live")


class RunRequest(BaseModel):
    text: str
    kind: str = "visit"
    code: str = ""
    client_id: str = ""
    own: dict | None = None        # {"base_url", "model", "key"}: the visitor's own provider (see own_model.py)


class TestRequest(BaseModel):
    own: dict


def info():
    return {"enabled": True, "mock": config.MOCK, "model": "mock (replays samples)" if config.MOCK else config.LLM_MODEL,
            "max_chars": config.MAX_CHARS, "statements": config.LIVE_STATEMENTS,
            "kinds": [{"id": k, "label": v["label"]} for k, v in KINDS.items()], "samples": mock.samples(),
            "own_model": config.ALLOW_OWN_MODEL and not config.MOCK, "providers": own_model.PROVIDERS,
            "default_run_with": "key" if config.DEFAULT_RUN_WITH == "key" else "code"}


def _view(raw, turns, kind, model_label=None):
    """Pipeline result -> the same shape as /api/item, so the page renders it with the usual panes."""
    nodes = [{**n, "type": "CLINICAL_STATEMENT" if n.get("type") in ("FINDING", "CLINICAL_STATEMENT") else n.get("type")}
             for n in raw["nodes"]]
    linked = {arm: link_note(raw["notes"][arm], nodes) for arm in ("rels", "nodes")}
    sys = {"label": "ScribeGraph", "nodes": nodes, "relations": raw["relations"],
           "statement_edges": raw["statement_edges"], "meta": raw["meta"], "notes": linked, "note": linked["rels"],
           "kg_chars": raw.get("kg_chars", {})}
    return {"dataset": "live", "eid": "live", "turns": turns, "gold_note": None, "arm": "rels", "kind": kind,
            "systems": {"scribegraph": sys}, "cost": raw["cost"], "model": model_label or info()["model"], "mock": config.MOCK,
            "own": bool(model_label)}


@router.get("/info")
def get_info():
    return info()


def _limits_on():
    return not config.MOCK            # replaying recorded samples costs nothing, so it is never limited


@router.get("/quota")
def get_quota(request: Request, cid: str = ""):
    return {**quota.status(cid[:64], quota.client_ip(request)), "enabled": _limits_on()}


def _contact():
    return f", or contact the authors at {config.CONTACT}" if config.CONTACT else ", or contact the authors"


def _own_hint():
    return ", or switch to your own API key" if config.ALLOW_OWN_MODEL and not config.MOCK else ""


def _ask():
    who = f"the authors at {config.CONTACT}" if config.CONTACT else "the authors"
    return f"Codes are given to reviewers and invited users; request one from {who}{_own_hint().replace(', or switch to', ', or use')}."


@router.post("")
def run(req: RunRequest, request: Request):
    if req.kind not in KINDS:
        raise HTTPException(400, f"kind must be one of {list(KINDS)}")
    if not req.text.strip():
        raise HTTPException(400, "Paste a transcript first.")
    if len(req.text) > config.MAX_CHARS:
        raise HTTPException(413, f"The transcript is {len(req.text):,} characters; the limit is {config.MAX_CHARS:,}.")
    turns = parse(req.text)
    if len(turns) < 2:
        raise HTTPException(400, "Could not find at least two turns. Put one speaker turn per line, e.g. "
                                 "'[doctor] ...' and '[patient] ...'.")
    ip, cid = quota.client_ip(request), req.client_id[:64]
    own = None
    if req.own:
        if not (config.ALLOW_OWN_MODEL and not config.MOCK):
            raise HTTPException(400, "Using your own model is not available on this server.")
        try:
            own = own_model.check(req.own)
        except ValueError as e:
            raise HTTPException(400, str(e))
    limited = _limits_on() and own is None          # own key: the visitor pays, so no access code or daily quota
    if limited:
        if not quota.code_ok(req.code):
            raise HTTPException(401, ("Incorrect code. " if (req.code or "").strip() else "Enter the access code. ") + _ask())
        hit = quota.take(cid, ip)
        if hit == "viewer":
            raise HTTPException(429, f"You have used your {config.RUNS_PER_VIEWER} run{'s' if config.RUNS_PER_VIEWER != 1 else ''} for today. "
                                     f"Please try again tomorrow{_contact()}{_own_hint()}.")
        if hit == "day":
            raise HTTPException(429, f"Today's shared limit of {config.RUNS_PER_DAY} runs has been reached. "
                                     f"Please try again tomorrow{_contact()}{_own_hint()}.")
    if own:
        if config.OWN_RATE_LIMIT > 0 and not jobs.hit_ok("own:" + ip, config.OWN_RATE_LIMIT, 3600):
            raise HTTPException(429, "Too many runs from your connection in the last hour. Please try again later.")
        if config.OWN_RUNS_PER_HOUR > 0 and not jobs.hit_ok("own:all", config.OWN_RUNS_PER_HOUR, 3600):
            raise HTTPException(429, "Busy. Please try again later.")
    elif not jobs.rate_ok(ip):
        if limited:
            quota.give_back(cid, ip)
        raise HTTPException(429, f"Run limit reached ({config.RATE_LIMIT} per hour). Try again later.")

    def work(job):
        if config.MOCK:
            raw = mock.run(turns, req.kind, job)
        else:
            from app.live.llm import Client
            from app.live.pipeline import run as pipe

            def on_call(stage, obj, usage):
                key = "notes" if stage.startswith("note") else stage
                if key in job["done"]:
                    job["done"][key] += 1
                job["usage"] = usage
                if stage == "entities" and isinstance(obj, dict):
                    job["partial"] += [{"name": str(e.get("name")), "type": str(e.get("type") or "OTHER").upper()}
                                       for e in obj.get("entities") or [] if isinstance(e, dict) and e.get("name")]
                jobs.log(job, f"{stage} {'ok' if obj is not None else 'failed (invalid JSON)'}")

            def progress(stage, segments=None):
                job["stage"] = stage
                if segments:
                    job["segments"] = segments
                jobs.log(job, f"stage: {stage}" + (f" ({segments} segments)" if segments else ""))

            raw = pipe.run(turns, req.kind, Client(stages=pipe.stage_map(req.kind), on_call=on_call,
                                                   cancel=job["cancel"], own=own), progress)
        return _view(raw, turns, req.kind, f"{own['model']} (your key)" if own else None)

    def counted(job):
        try:
            return work(job)
        except Exception as e:
            if limited and not job["cancel"].is_set():   # a stopped run still counts (its calls were made)
                quota.give_back(cid, ip)        # a failed run does not use up the viewer's quota
            msg = own_model.friendly(e)
            if msg:
                raise RuntimeError(msg) from None   # short message for the page; no raw provider response
            raise

    jid = jobs.start(counted, pool="own" if own else "ours", kind=req.kind)
    if not jid and limited:
        quota.give_back(cid, ip)
    if not jid:
        raise HTTPException(503, "Busy: another run with a personal API key is in progress. Please wait a minute and try "
                                 "again." if own else "Another run is in progress. Please wait a minute and try again.")
    return {"job": jid}


@router.post("/test")
def test_own(req: TestRequest, request: Request):
    """One tiny request with the visitor's own settings, to check the key and model before a full run."""
    if not (config.ALLOW_OWN_MODEL and not config.MOCK):
        raise HTTPException(400, "Using your own model is not available on this server.")
    if not jobs.hit_ok("test:" + quota.client_ip(request), 30, 3600):
        raise HTTPException(429, "Too many tests. Try again later.")
    try:
        own = own_model.check(req.own)
    except ValueError as e:
        raise HTTPException(400, str(e))
    from app.live.llm import Client
    try:
        out = Client(own=own)._chat([{"role": "user", "content": "Reply with the single word OK."}], 10)
    except Exception as e:
        raise HTTPException(400, own_model.friendly(e) or "The test request failed.")
    return {"ok": True, "reply": out.strip()[:40]}


@router.post("/{jid}/cancel")
def cancel(jid: str):
    if not jobs.cancel(jid):
        raise HTTPException(404, "Unknown or expired run.")
    return {"ok": True}


@router.get("/{jid}")
def status(jid: str):
    job = jobs.JOBS.get(jid)
    if not job:
        raise HTTPException(404, "Unknown or expired run.")
    return jobs.public(job)
