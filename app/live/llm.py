"""OpenAI-compatible chat client (vLLM, Ollama, OpenRouter, ...) with the interface build_core.build() expects:
json_call(system, user), usage_reset(), .local, .calls, .fails. Every call is counted (calls, tokens, seconds) and
reported to an optional hook, which the job uses for progress."""
import json
import re
import threading
import time

from openai import OpenAI

from app.live import config
from app.live.pipeline.build_core import parse_json


class Cancelled(RuntimeError):
    """The visitor pressed Stop: no further model calls are made."""


_THINK = re.compile(r"<think>.*?</think>", re.S)


def strip_thinking(text):
    """Reasoning models may put their thinking before the answer; keep only the answer."""
    text = _THINK.sub("", text or "")
    return text.split("</think>", 1)[1] if "</think>" in text else text


class Client:
    def __init__(self, stages=None, on_call=None, cancel=None, own=None):
        """own = {"base_url", "model", "key"}: a visitor's own provider and key, used for this run only (never
        stored or logged, and no X-HF-Bill-To header). Without it, the server's configured model is used."""
        if own:
            self.c = OpenAI(base_url=own["base_url"], api_key=own["key"], timeout=config.LLM_TIMEOUT, max_retries=1)
            self.model = own["model"]
        else:
            self.c = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, timeout=config.LLM_TIMEOUT,
                            default_headers={"X-HF-Bill-To": config.LLM_BILL_TO} if config.LLM_BILL_TO else None)
            self.model = config.LLM_MODEL
        self.max_tokens = config.BUILD_MAX_TOKENS
        self.calls = self.fails = 0
        self.local = threading.local()          # build_core reads .local.u only when usage logging is on; it is not
        self.stages = stages or {}              # system prompt -> stage name ("entities", "relations", ...)
        self.on_call = on_call                  # on_call(stage, parsed_or_text, usage)
        self.usage = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "llm_seconds": 0.0}
        self._lock = threading.Lock()
        self.cancel = cancel                    # threading.Event set by Stop; checked before every call

    def usage_reset(self):                      # kept for build_core compatibility (per-thread logging is unused)
        self.local.u = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}

    def _chat(self, msgs, max_tokens):
        if self.cancel is not None and self.cancel.is_set():
            raise Cancelled("Stopped")
        t0 = time.time()
        r = self.c.chat.completions.create(model=self.model, messages=msgs, temperature=0, max_tokens=max_tokens)
        dt = time.time() - t0
        with self._lock:
            self.calls += 1
            self.usage["calls"] += 1
            self.usage["llm_seconds"] += dt
            if r.usage:
                self.usage["prompt_tokens"] += r.usage.prompt_tokens or 0
                self.usage["completion_tokens"] += r.usage.completion_tokens or 0
        return strip_thinking(r.choices[0].message.content or "")

    def json_call(self, system, user):
        """Same retry rule as the paper's runs: one retry asking for valid JSON."""
        stage = self.stages.get(system, "call")
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        for _ in range(2):
            out = self._chat(msgs, self.max_tokens)
            try:
                obj = parse_json(out)
                if isinstance(obj, dict):
                    if self.on_call:
                        self.on_call(stage, obj, dict(self.usage))
                    return obj
            except json.JSONDecodeError:
                pass
            msgs = msgs + [{"role": "assistant", "content": out},
                           {"role": "user", "content": "That was not valid JSON. Return ONLY the JSON object."}]
        with self._lock:
            self.fails += 1
        if self.on_call:
            self.on_call(stage, None, dict(self.usage))
        return None

    def text_call(self, messages, max_tokens, stage="note"):
        out = self._chat(messages, max_tokens)
        if self.on_call:
            self.on_call(stage, out, dict(self.usage))
        return out
