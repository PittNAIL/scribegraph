"""'Use my own model': a visitor's provider, model and API key for their runs. The key is used only for that run
(or that connection test) and is never stored, logged or returned. The address must be public https, so the server
cannot be pointed at its own network."""
import ipaddress
import socket
from urllib.parse import urlparse

from app.live import config

# OpenAI-compatible providers. Models are suggestions; visitors can type any model their provider offers.
PROVIDERS = [
    {"id": "hf", "label": "Hugging Face", "base_url": "https://router.huggingface.co/v1",
     "model": "Qwen/Qwen3-Next-80B-A3B-Instruct", "key_url": "https://huggingface.co/settings/tokens"},
    {"id": "openrouter", "label": "OpenRouter", "base_url": "https://openrouter.ai/api/v1",
     "model": "qwen/qwen-2.5-72b-instruct", "key_url": "https://openrouter.ai/keys"},
    {"id": "openai", "label": "OpenAI", "base_url": "https://api.openai.com/v1",
     "model": "gpt-4.1-mini", "key_url": "https://platform.openai.com/api-keys"},
    {"id": "together", "label": "Together AI", "base_url": "https://api.together.xyz/v1",
     "model": "Qwen/Qwen2.5-72B-Instruct-Turbo", "key_url": "https://api.together.ai/settings/api-keys"},
    {"id": "groq", "label": "Groq", "base_url": "https://api.groq.com/openai/v1",
     "model": "llama-3.3-70b-versatile", "key_url": "https://console.groq.com/keys"},
    {"id": "deepinfra", "label": "DeepInfra", "base_url": "https://api.deepinfra.com/v1/openai",
     "model": "Qwen/Qwen2.5-72B-Instruct", "key_url": "https://deepinfra.com/dash/api_keys"},
    {"id": "custom", "label": "Other (OpenAI-compatible)", "base_url": "", "model": "", "key_url": ""},
]


def check(own):
    """Validate {base_url, model, key}; returns a cleaned dict or raises ValueError with a message for the visitor."""
    base = (own.get("base_url") or "").strip().rstrip("/")
    model, key = (own.get("model") or "").strip(), (own.get("key") or "").strip()
    if not base or not model or not key:
        raise ValueError("Fill in the provider address, the model and your API key.")
    if len(base) > 300 or len(model) > 200 or len(key) > 500:
        raise ValueError("One of the fields is too long.")
    u = urlparse(base)
    if not config.OWN_MODEL_PRIVATE:
        if u.scheme != "https" or not u.hostname:
            raise ValueError("The provider address must start with https://")
        host = u.hostname.lower()
        if host in ("localhost",) or host.endswith((".local", ".internal", ".localhost")):
            raise ValueError("That address is not allowed here.")
        try:
            addrs = {a[4][0] for a in socket.getaddrinfo(host, u.port or 443, proto=socket.IPPROTO_TCP)}
        except OSError:
            raise ValueError(f"Could not find the server {host}.")
        for a in addrs:
            ip = ipaddress.ip_address(a.split("%")[0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
                raise ValueError("That address is not allowed here.")
    return {"base_url": base, "model": model, "key": key}


def friendly(e):
    """Turn a provider error into a short message (no key, no raw response)."""
    import openai
    if isinstance(e, openai.AuthenticationError):
        return "The provider rejected your API key."
    if isinstance(e, openai.PermissionDeniedError):
        return "Your API key is not allowed to use this model."
    if isinstance(e, openai.NotFoundError):
        return "The provider does not offer this model (check the model name)."
    if isinstance(e, openai.RateLimitError):
        return "The provider says you are over your rate limit or out of credit."
    if isinstance(e, openai.BadRequestError):
        return "The provider refused the request (check the model name)."
    if isinstance(e, (openai.APIConnectionError, openai.APITimeoutError)):
        return "Could not reach the provider."
    if isinstance(e, openai.APIStatusError):
        return f"The provider returned an error ({e.status_code})."
    return None
