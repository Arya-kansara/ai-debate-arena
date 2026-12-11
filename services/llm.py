"""Thin Groq wrapper. The API key is read server-side only."""
import json

from groq import Groq

from config import Config

_client = None


def _get():
    global _client
    if _client is None:
        if not Config.GROQ_API_KEY:
            raise RuntimeError("GROQ_API_KEY is missing in .env")
        _client = Groq(api_key=Config.GROQ_API_KEY)
    return _client


def chat(system, user, max_tokens=320, temperature=0.7, json_mode=False):
    kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
    if Config.GROQ_MODEL.startswith("openai/gpt-oss"):
        kwargs["extra_body"] = {"reasoning_effort": "low"}  # keep "thinking" short
        max_tokens += 800                                   # room for reasoning + answer
    resp = _get().chat.completions.create(
        model=Config.GROQ_MODEL, max_tokens=max_tokens, temperature=temperature,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **kwargs)
    return (resp.choices[0].message.content or "").strip()

def chat_json(system, user, max_tokens=1400, retries=1):
    last = None
    for _ in range(retries + 1):
        try:
            return json.loads(chat(system, user, max_tokens, 0.3, json_mode=True))
        except Exception as e:  # bad JSON or API hiccup: retry once
            last = e
    raise RuntimeError(f"AI returned invalid JSON: {last}")
