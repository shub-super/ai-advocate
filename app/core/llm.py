"""Phase 6: LLM router.

Priority chain (Blueprint V6/V7): Groq -> Mistral -> OpenRouter -> local
Ollama fallback. Keys come from llm_keys.json in the data dir (never in
git) or environment variables. Every call is stateless: nothing is
retained by providers beyond their own policies.
"""
import json
import os
import urllib.request

from app.core import config

PROVIDERS = [
    ("groq", "https://api.groq.com/openai/v1/chat/completions",
     "openai/gpt-oss-120b"),
    ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
     "gemini-3.5-flash"),
    ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
     "gemini-3.5-flash"),
    ("mistral", "https://api.mistral.ai/v1/chat/completions",
     "mistral-small-latest"),
    ("openrouter", "https://openrouter.ai/api/v1/chat/completions",
     "meta-llama/llama-3.3-70b-instruct"),
    ("ollama", "http://localhost:11434/api/chat", "llama3.1"),
]

ENV_KEYS = {"groq": "GROQ_API_KEY", "gemini": "GEMINI_API_KEY",
            "gemini": "GEMINI_API_KEY", "mistral": "MISTRAL_API_KEY",
            "openrouter": "OPENROUTER_API_KEY"}


def keys_file():
    return config.LITIGATION_DATA_DIR / "llm_keys.json"


def load_keys() -> dict:
    p = keys_file()
    keys = json.loads(p.read_text()) if p.exists() else {}
    for name, env_name in ENV_KEYS.items():
        if os.environ.get(env_name):
            keys[name] = os.environ[env_name]
    return keys


def save_key(name: str, key: str) -> None:
    p = keys_file()
    data = json.loads(p.read_text()) if p.exists() else {}
    data[name] = key.strip()
    p.write_text(json.dumps(data, indent=2))


def available_providers() -> list:
    keys = load_keys()
    names = [n for n, _, _ in PROVIDERS if keys.get(n)]
    names.append("ollama (fallback, if installed)")
    return names


def provider_chain() -> list:
    keys = load_keys()
    chain = [(n, url, model, keys[n]) for n, url, model in PROVIDERS if keys.get(n)]
    chain.append(("ollama", "http://localhost:11434/api/chat", "llama3.1", None))
    return chain


def chat(messages: list, max_tokens: int = 900) -> dict:
    """Send a chat completion through the chain. Returns {'text', 'provider'}."""
    last_err = None
    for name, url, model, key in provider_chain():
        try:
            if name == "ollama":
                body = {"model": model, "messages": messages, "stream": False,
                        "options": {"num_predict": max_tokens}}
            else:
                if name == "gemini":
                    # Reasoning models spend thinking tokens from this cap;
                    # floor it so small budgets cannot produce empty answers.
                    max_tokens = max(max_tokens, 800)
                body = {"model": model, "messages": messages,
                        "max_tokens": max_tokens, "temperature": 0.2}
            req = urllib.request.Request(
                url, data=json.dumps(body).encode(),
                headers={
                "Content-Type": "application/json",
                "User-Agent": "ai-advocate/1.0",
            },
            )
            if key:
                req.add_header("Authorization", "Bearer " + key)
            timeout = 120 if name == "ollama" else 60
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read())
            if name == "ollama":
                text = data["message"]["content"]
            else:
                text = data["choices"][0]["message"]["content"]
            return {"text": text, "provider": name}
        except Exception as e:  # try the next provider
            last_err = e
    raise RuntimeError("All LLM providers failed; last error: {}".format(last_err))
