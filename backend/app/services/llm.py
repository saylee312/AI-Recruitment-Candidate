"""Groq LLM access through LangChain (ChatGroq).

* JSON mode for every structured call, robust parsing, retry with back-off on rate limits.
* Automatic fall-back from the large model to the fast model if the big one is exhausted
  (Groq's free tier has per-minute and per-day token caps).
"""
import asyncio
import json
import logging
import re
from typing import Optional

from ..config import get_settings

log = logging.getLogger("hirewise.llm")


class LLMUnavailable(Exception):
    pass


def parse_json_loose(text: str) -> dict:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        a, b = text.find("{"), text.rfind("}")
        if a != -1 and b > a:
            return json.loads(text[a : b + 1])
        raise


class LLMService:
    def __init__(self):
        self._clients: dict = {}
        self._sem = asyncio.Semaphore(3)
        self.last_error: Optional[str] = None
        self.calls = 0

    @property
    def available(self) -> bool:
        return bool(get_settings().groq_api_key)

    def _client(self, model: str, temperature: float, max_tokens: int, json_mode: bool):
        key = (model, temperature, max_tokens, json_mode)
        if key not in self._clients:
            from langchain_groq import ChatGroq

            c = ChatGroq(model=model, temperature=temperature, max_tokens=max_tokens,
                         api_key=get_settings().groq_api_key, timeout=60, max_retries=0)
            if json_mode:
                c = c.bind(response_format={"type": "json_object"})
            self._clients[key] = c
        return self._clients[key]

    async def _invoke(self, system: str, user: str, *, fast: bool, temperature: float,
                      max_tokens: int, json_mode: bool) -> str:
        if not self.available:
            raise LLMUnavailable("GROQ_API_KEY is not configured")
        from langchain_core.messages import HumanMessage, SystemMessage

        s = get_settings()
        models = [s.groq_fast_model] if fast else [s.groq_model, s.groq_fast_model]
        last = None
        for model in models:
            for attempt in range(3):
                try:
                    async with self._sem:
                        resp = await self._client(model, temperature, max_tokens, json_mode).ainvoke(
                            [SystemMessage(content=system), HumanMessage(content=user)])
                    self.calls += 1
                    self.last_error = None
                    return resp.content
                except Exception as e:  # noqa: BLE001 - provider errors vary
                    last = e
                    msg = str(e).lower()
                    self.last_error = str(e)[:300]
                    if "429" in msg or "rate" in msg:
                        # daily quota exhausted -> try the next model straight away
                        if "per day" in msg or "tpd" in msg:
                            break
                        wait = 2 ** attempt * 2
                        m = re.search(r"try again in ([\d.]+)s", msg)
                        if m:
                            wait = min(20, float(m[1]) + 0.5)
                        log.warning("Groq rate limit on %s, retry in %.1fs", model, wait)
                        await asyncio.sleep(wait)
                        continue
                    if "decommission" in msg or "not found" in msg or "model" in msg and "does not exist" in msg:
                        break
                    if attempt == 2:
                        break
                    await asyncio.sleep(1 + attempt)
        raise LLMUnavailable(f"Groq call failed: {str(last)[:200]}")

    async def json_call(self, system: str, user: str, *, fast: bool = False,
                        temperature: float = 0.1, max_tokens: int = 2000) -> dict:
        raw = await self._invoke(system, user, fast=fast, temperature=temperature,
                                 max_tokens=max_tokens, json_mode=True)
        try:
            return parse_json_loose(raw)
        except json.JSONDecodeError as e:
            raise LLMUnavailable(f"Model returned invalid JSON: {e}") from e

    async def text_call(self, system: str, user: str, *, fast: bool = False,
                        temperature: float = 0.3, max_tokens: int = 1200) -> str:
        return (await self._invoke(system, user, fast=fast, temperature=temperature,
                                   max_tokens=max_tokens, json_mode=False)).strip()

    async def ping(self) -> dict:
        if not self.available:
            return {"configured": False, "ok": False}
        try:
            await self.text_call("Reply with the single word: ok", "ping", fast=True, max_tokens=5)
            return {"configured": True, "ok": True}
        except LLMUnavailable as e:
            return {"configured": True, "ok": False, "error": str(e)}


llm = LLMService()
