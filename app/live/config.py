"""Live-mode settings, read from environment variables (see .env.example)."""
import os


def _int(name, default):
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


LLM_BASE_URL = os.getenv("LLM_BASE_URL", "mock")           # "mock" replays the sample sessions without a model
LLM_MODEL = os.getenv("LLM_MODEL", "qwen25-32b")            # served model name (vLLM --served-model-name)
LLM_API_KEY = os.getenv("LLM_API_KEY", "dummy")
LLM_BILL_TO = os.getenv("LLM_BILL_TO", "").strip()           # HF router: org to bill (sent as X-HF-Bill-To)
LLM_TIMEOUT = _int("LLM_TIMEOUT", 600)                      # seconds per call
SEG_WORKERS = _int("SEG_WORKERS", 4)                        # segments built in parallel
TARGET_CHARS = _int("TARGET_CHARS", 1800)                   # segment size, as in the paper runs
BUILD_MAX_TOKENS = _int("BUILD_MAX_TOKENS", 6000)           # per extraction call, as in the paper runs
NOTE_MAX_TOKENS = _int("NOTE_MAX_TOKENS", 2048)             # per note, as in the paper runs
MAX_CHARS = _int("MAX_CHARS", 15000)                        # longest transcript accepted
MAX_JOBS = _int("MAX_JOBS", 2)                              # runs at the same time on our model (access code)
MAX_JOBS_OWN = _int("MAX_JOBS_OWN", 1)                      # runs at the same time with visitors' own keys
OWN_RATE_LIMIT = _int("OWN_RATE_LIMIT", 30)                 # own-key runs per visitor IP per hour (0 = no limit)
OWN_RUNS_PER_HOUR = _int("OWN_RUNS_PER_HOUR", 200)          # own-key runs per hour for everyone together (0 = no limit)
RUN_TIMEOUT = _int("RUN_TIMEOUT", 600)                      # seconds; a longer run is stopped
DEFAULT_RUN_WITH = os.getenv("DEFAULT_RUN_WITH", "code")    # tab Try your own opens on: code (access code) or key
RATE_LIMIT = _int("RATE_LIMIT", 10)                         # runs per visitor IP per hour (0 = no limit)
LIVE_ACCESS_CODE = os.getenv("LIVE_ACCESS_CODE", "").strip()   # if set, runs need this code (e.g. the one in the paper)
RUNS_PER_VIEWER = _int("RUNS_PER_VIEWER", 20)               # runs per viewer per day, UTC (0 = no limit)
RUNS_PER_DAY = _int("RUNS_PER_DAY", 400)                    # runs per day for everyone together (0 = no limit)
CONTACT = os.getenv("CONTACT", "moh173@pitt.edu").strip()                 # shown when a limit is reached, e.g. an email address
ALLOW_OWN_MODEL = os.getenv("ALLOW_OWN_MODEL", "1") == "1"   # visitors may run with their own provider + API key
OWN_MODEL_PRIVATE = os.getenv("OWN_MODEL_PRIVATE", "0") == "1"  # 1 allows http/local addresses (only for a local install)
LIVE_STATEMENTS = os.getenv("LIVE_STATEMENTS", "1") == "1"  # 0 skips the clinical-statement call (faster)
MOCK = LLM_BASE_URL.strip().lower() == "mock"
