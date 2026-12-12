"""Daily run quotas for Try your own: an optional access code, a per-viewer limit and a limit for everyone together.
Counts live in memory and reset at midnight UTC (and when the server restarts); the provider's spending limit stays
the hard ceiling. A viewer is identified by a random id their browser keeps, and also by IP address, so clearing
the browser's storage alone does not reset their count."""
import hmac
import threading
import time

from app.live import config

_LOCK = threading.Lock()
_DAY = {"date": None, "total": 0, "by": {}}


def _today():
    return time.strftime("%Y-%m-%d", time.gmtime())


def _roll():
    if _DAY["date"] != _today():
        _DAY.update(date=_today(), total=0, by={})


def client_ip(request):
    """The visitor's IP. Behind the Hugging Face proxy, request.client is the proxy, so use X-Forwarded-For."""
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "?"


def _keys(cid, ip):
    return [k for k in (f"c:{cid}" if cid else None, f"ip:{ip}") if k]


def _used(cid, ip):
    return max(_DAY["by"].get(k, 0) for k in _keys(cid, ip))


def status(cid, ip):
    with _LOCK:
        _roll()
        used = _used(cid, ip)
        return {"code_required": bool(config.LIVE_ACCESS_CODE),
                "per_viewer": config.RUNS_PER_VIEWER, "used": used,
                "left": max(0, config.RUNS_PER_VIEWER - used) if config.RUNS_PER_VIEWER > 0 else None,
                "per_day": config.RUNS_PER_DAY, "day_used": _DAY["total"],
                "day_left": max(0, config.RUNS_PER_DAY - _DAY["total"]) if config.RUNS_PER_DAY > 0 else None,
                "contact": config.CONTACT}


def code_ok(code):
    if not config.LIVE_ACCESS_CODE:
        return True
    return hmac.compare_digest((code or "").strip().encode(), config.LIVE_ACCESS_CODE.encode())


def take(cid, ip):
    """Count one run. Returns None if allowed, else 'viewer' or 'day' (which limit was reached)."""
    with _LOCK:
        _roll()
        if config.RUNS_PER_DAY > 0 and _DAY["total"] >= config.RUNS_PER_DAY:
            return "day"
        if config.RUNS_PER_VIEWER > 0 and _used(cid, ip) >= config.RUNS_PER_VIEWER:
            return "viewer"
        _DAY["total"] += 1
        for k in _keys(cid, ip):
            _DAY["by"][k] = _DAY["by"].get(k, 0) + 1
        return None


def give_back(cid, ip):
    """Undo take() when the run could not start (all slots busy)."""
    with _LOCK:
        _DAY["total"] = max(0, _DAY["total"] - 1)
        for k in _keys(cid, ip):
            if _DAY["by"].get(k):
                _DAY["by"][k] -= 1
