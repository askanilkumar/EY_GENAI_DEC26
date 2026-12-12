"""
LangChain helpers for Day 2 (same Azure key file as Day 1: ~/labs/.env).

    from _shared.lc import chat_model, embeddings
    llm = chat_model()                 # a LangChain chat model (init_chat_model)
    emb = embeddings()                 # a LangChain Embeddings object (cached on disk)

Java people: this is like a Spring bean factory. You ask for "the chat model"
and get one that is already configured with the endpoint, key and retries.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import openai
from langchain.chat_models import init_chat_model
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.embeddings import Embeddings

from .llm import CHAT_MODEL, EMBED_MODEL, METER, _azure_base, _env, client

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache" / "embeddings.json"


class _UsageMeter(BaseCallbackHandler):
    """Adds every LangChain model call to the same token meter the labs report."""

    def on_llm_end(self, response, **kwargs):
        METER["calls"] += 1
        try:
            u = response.generations[0][0].message.usage_metadata or {}
            METER["prompt_tokens"] += u.get("input_tokens", 0)
            METER["completion_tokens"] += u.get("output_tokens", 0)
            return
        except Exception:
            pass
        t = (response.llm_output or {}).get("token_usage") or {}
        METER["prompt_tokens"] += t.get("prompt_tokens", 0)
        METER["completion_tokens"] += t.get("completion_tokens", 0)


_METER_CB = _UsageMeter()


def chat_model(temperature: float = 0, max_tokens: int = 400):
    """The course chat model (gpt-4.1-mini on Azure) as a LangChain model."""
    ep = _env("AZURE_OPENAI_ENDPOINT", "AZURE_ENDPOINT", "AZURE_OPENAI_BASE_URL")
    key = _env("AZURE_OPENAI_API_KEY", "AZURE_OPENAI_KEY", "AZURE_API_KEY", "OPENAI_API_KEY")
    if not ep or not key:
        raise SystemExit("No endpoint/key in ~/labs/.env. Tell the trainer in chat.")
    return init_chat_model(CHAT_MODEL, model_provider="openai", base_url=_azure_base(ep), api_key=key,
                           temperature=temperature, max_tokens=max_tokens, max_retries=4, timeout=60,
                           callbacks=[_METER_CB], name="llm")   # name shows as "llm" in Langfuse traces


class LabEmbeddings(Embeddings):
    """text-embedding-3-small with a disk cache, so re-runs cost nothing and are fast."""

    def _cache(self):
        try:
            return json.loads(CACHE.read_text()) if CACHE.exists() else {}
        except Exception:
            return {}

    def embed_documents(self, texts):
        cache = self._cache()
        key = lambda t: hashlib.sha1(f"{EMBED_MODEL}|{t}".encode()).hexdigest()
        todo = list(dict.fromkeys(t for t in texts if key(t) not in cache))
        for i in range(0, len(todo), 64):                     # one call, many texts
            r = client.embeddings.create(model=EMBED_MODEL, input=todo[i:i + 64])
            for t, d in zip(todo[i:i + 64], r.data):
                cache[key(t)] = d.embedding
        if todo:
            CACHE.parent.mkdir(exist_ok=True)
            CACHE.write_text(json.dumps(cache))
        return [cache[key(t)] for t in texts]

    def embed_query(self, text):
        return self.embed_documents([text])[0]


def embeddings():
    return LabEmbeddings()


def is_content_filtered(e: Exception) -> bool:
    """True when Azure's content filter blocked the request (counts as 'blocked', not a crash)."""
    m = str(e)
    return isinstance(e, openai.BadRequestError) and ("content_filter" in m or "content management policy" in m)
