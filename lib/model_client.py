"""The one place a model is called. Standard library only, no vendor named.

Speaks the OpenAI-compatible chat completions API, which open-model servers
such as vLLM, llama.cpp server and Ollama offer. Configure with LLM_BASE_URL,
LLM_MODEL and, if the server needs one, LLM_API_KEY.
"""
import json
import os
import urllib.request


def configured():
    return bool(os.environ.get("LLM_BASE_URL") and os.environ.get("LLM_MODEL"))


def call_model(system, user, timeout=120, temperature=0):
    base = os.environ["LLM_BASE_URL"].rstrip("/")
    body = {
        "model": os.environ["LLM_MODEL"],
        "temperature": temperature,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    headers = {"Content-Type": "application/json"}
    if os.environ.get("LLM_API_KEY"):
        headers["Authorization"] = "Bearer " + os.environ["LLM_API_KEY"]
    request = urllib.request.Request(base + "/chat/completions", json.dumps(body).encode(), headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read())
    return data["choices"][0]["message"]["content"], data.get("usage") or {}


def cost_usd(usage):
    price_in = float(os.environ.get("LLM_PRICE_IN", "0"))
    price_out = float(os.environ.get("LLM_PRICE_OUT", "0"))
    return (usage.get("prompt_tokens", 0) * price_in + usage.get("completion_tokens", 0) * price_out) / 1e6
