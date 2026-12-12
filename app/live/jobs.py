"""Run live jobs in background threads and keep their progress for the page to poll.
Pasted text is kept only in memory, only for the job's lifetime, and is never written to disk or logged."""
import threading
import time
import traceback
import uuid
from collections import deque

from app.live import config

JOBS = {}
_LOCK = threading.Lock()
# Separate slots, so runs with visitors' own keys can never block runs on our model (and the other way round).
_POOLS = {"ours": threading.BoundedSemaphore(max(1, config.MAX_JOBS)),
          "own": threading.BoundedSemaphore(max(1, config.MAX_JOBS_OWN))}
_HITS = {}                      # visitor IP -> deque of run start times (rate limit)
KEEP_S = 1800                   # finished jobs are dropped after 30 minutes


def _gc():
    now = time.time()
    for jid in [j for j, v in JOBS.items() if v["status"] in ("done", "error", "cancelled") and now - v["updated"] > KEEP_S]:
        JOBS.pop(jid, None)


def hit_ok(key, limit, window):
    """Generic sliding-window limiter: at most `limit` hits per `window` seconds for `key`."""
    q = _HITS.setdefault(key, deque())
    now = time.time()
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        return False
    q.append(now)
    return True


def rate_ok(ip):
    if config.RATE_LIMIT <= 0:
        return True
    q = _HITS.setdefault(ip, deque())
    now = time.time()
    while q and now - q[0] > 3600:
        q.popleft()
    if len(q) >= config.RATE_LIMIT:
        return False
    q.append(now)
    return True


def start(fn, pool="ours", **job_fields):
    """fn(job) does the work and returns the result; raises on failure. Returns the job id, or None if all slots of
    that pool ("ours" or "own") are busy. A run longer than RUN_TIMEOUT is stopped."""
    if not _POOLS[pool].acquire(blocking=False):
        return None
    jid = uuid.uuid4().hex[:12]
    job = {"id": jid, "status": "running", "stage": "starting", "created": time.time(), "updated": time.time(),
           "segments": 0, "done": {"entities": 0, "relations": 0, "statements": 0, "merge": 0, "notes": 0},
           "partial": [], "usage": {}, "log": [], "result": None, "error": None, "cancel": threading.Event(),
           "released": False, "pool": pool, "timed_out": False, **job_fields}
    with _LOCK:
        _gc()
        JOBS[jid] = job

    def expire():
        if job["status"] == "running":
            job["timed_out"] = True
            job["cancel"].set()
            job["status"], job["stage"] = "error", "error"
            t = config.RUN_TIMEOUT
            job["error"] = f"Stopped: the run took longer than {t // 60} minutes." if t >= 120 else \
                f"Stopped: the run took longer than {t} seconds."
            job["updated"] = time.time()
            _release(job)

    timer = threading.Timer(max(30, config.RUN_TIMEOUT), expire)
    timer.daemon = True

    def work():
        try:
            result = fn(job)
            if not job["cancel"].is_set():          # a stopped run's late result is discarded
                job["result"] = result
                job["status"], job["stage"] = "done", "done"
        except Exception as e:  # report the failure to the page instead of leaving the job hanging
            if job["cancel"].is_set():
                if not job["timed_out"]:
                    job["status"], job["stage"], job["error"] = "cancelled", "cancelled", None
                return
            job["status"], job["error"] = "error", (str(e) if isinstance(e, RuntimeError) else f"{type(e).__name__}: {e}")
            if not isinstance(e, RuntimeError):      # RuntimeError = a message for the visitor, not a crash
                traceback.print_exc()
        finally:
            timer.cancel()
            job["updated"] = time.time()
            _release(job)

    timer.start()
    threading.Thread(target=work, daemon=True).start()
    return jid


def _release(job):
    """Give the job's slot back exactly once (on Stop, or when the work ends)."""
    with _LOCK:
        if job["released"]:
            return
        job["released"] = True
    _POOLS[job["pool"]].release()


def cancel(jid):
    """Stop a run: no new model calls start, and its slot is freed at once so a new run can begin. Calls already
    sent finish in the background and their results are discarded. Returns False for an unknown job."""
    job = JOBS.get(jid)
    if not job:
        return False
    job["cancel"].set()
    if job["status"] == "running":
        job["status"], job["stage"] = "cancelled", "cancelled"
    _release(job)
    return True


def log(job, msg):
    job["log"] = (job["log"] + [f"{time.time() - job['created']:5.1f}s  {msg}"])[-40:]
    job["updated"] = time.time()


def public(job):
    """What the page sees while polling (no pasted text)."""
    return {k: job[k] for k in ("id", "status", "stage", "segments", "done", "partial", "usage", "log", "result", "error")} | \
        {"elapsed": round(time.time() - job["created"], 1)}
