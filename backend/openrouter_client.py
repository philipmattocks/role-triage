from __future__ import annotations

import json
import time
from typing import Any, AsyncIterator

import httpx

from backend.config import OPENROUTER_BASE_URL, get_openrouter_api_key
from backend.models import Citation, ModelConfig

CURATED_MODELS = [
    {
        "id": "~google/gemini-neon-latest",
        "name": "Google: Gemini Neon Latest (default)",
        "context_length": 1048576,
    },
    {
        "id": "google/gemini-4-neon",
        "name": "Google: Gemini 4 Neon",
        "context_length": 1048576,
    },
    {
        "id": "~google/gemini-pro-latest",
        "name": "Google: Gemini Pro Latest",
        "context_length": 1048576,
    },
    {
        "id": "~google/gemini-flash-latest",
        "name": "Google: Gemini Flash Latest",
        "context_length": 1048576,
    },
    {
        "id": "google/gemini-3.5-flash-lite",
        "name": "Google: Gemini 3.5 Flash Lite (cheapest screener)",
        "context_length": 1048576,
    },
    {
        "id": "anthropic/claude-sonnet-4.6",
        "name": "Anthropic: Claude Sonnet 4.6",
        "context_length": 1000000,
    },
    {
        "id": "openai/gpt-5.2",
        "name": "OpenAI: GPT-5.2",
        "context_length": 400000,
    },
]

_models_cache: tuple[float, list[dict[str, Any]]] | None = None
MODELS_CACHE_TTL_SECONDS = 600


def build_responses_payload(
    *,
    model: str,
    instructions: str,
    messages: list[dict[str, str]],
    model_cfg: ModelConfig,
    enable_web_search: bool,
    enable_web_fetch: bool,
    reasoning_effort: str | None = None,
) -> dict[str, Any]:
    input_items = [
        {
            "type": "message",
            "role": m["role"],
            "content": m["content"],
        }
        for m in messages
    ]

    tools: list[dict[str, Any]] = []
    if enable_web_search:
        ws_params: dict[str, Any] = {"engine": model_cfg.search_engine}
        if model_cfg.search_engine == "native" and (
            model_cfg.user_location_city or model_cfg.user_location_country
        ):
            loc: dict[str, str] = {"type": "approximate"}
            if model_cfg.user_location_city:
                loc["city"] = model_cfg.user_location_city
            if model_cfg.user_location_country:
                loc["country"] = model_cfg.user_location_country
            ws_params["user_location"] = loc
        tools.append({"type": "openrouter:web_search", "parameters": ws_params})

    if enable_web_fetch:
        tools.append(
            {
                "type": "openrouter:web_fetch",
                "parameters": {"engine": model_cfg.fetch_engine},
            }
        )

    payload: dict[str, Any] = {
        "model": model,
        "instructions": instructions,
        "input": input_items,
        "max_output_tokens": model_cfg.max_output_tokens,
        "stream": True,
    }
    if tools:
        payload["tools"] = tools
        payload["max_tool_calls"] = model_cfg.max_tool_calls

    effort = reasoning_effort or model_cfg.reasoning_effort
    if effort:
        payload["reasoning"] = {"effort": effort}

    return payload


def _extract_citations_from_response_obj(response_obj: dict[str, Any]) -> list[Citation]:
    seen: set[str] = set()
    citations: list[Citation] = []
    for item in response_obj.get("output") or []:
        if not isinstance(item, dict):
            continue
        for part in item.get("content") or []:
            if not isinstance(part, dict):
                continue
            for ann in part.get("annotations") or []:
                if not isinstance(ann, dict):
                    continue
                url = ann.get("url") or (ann.get("url_citation") or {}).get("url")
                title = ann.get("title") or (ann.get("url_citation") or {}).get("title") or ""
                if url and url not in seen:
                    seen.add(url)
                    citations.append(Citation(title=title, url=url))
    return citations



async def stream_openrouter_response(
    *,
    model: str,
    instructions: str,
    messages: list[dict[str, str]],
    model_cfg: ModelConfig,
    enable_web_search: bool,
    enable_web_fetch: bool,
    reasoning_effort: str | None = None,
    api_key: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    key = api_key or get_openrouter_api_key()
    if not key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not configured. Add it to your .env file and try again."
        )

    payload = build_responses_payload(
        model=model,
        instructions=instructions,
        messages=messages,
        model_cfg=model_cfg,
        enable_web_search=enable_web_search,
        enable_web_fetch=enable_web_fetch,
        reasoning_effort=reasoning_effort,
    )

    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://localhost:8000",
        "X-OpenRouter-Title": "Role Triage",
    }

    accumulated_text: list[str] = []
    citations_map: dict[str, Citation] = {}
    usage: dict[str, Any] | None = None
    resolved_model: str = model

    timeout = httpx.Timeout(connect=30.0, read=300.0, write=30.0, pool=30.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream(
            "POST",
            f"{OPENROUTER_BASE_URL}/responses",
            headers=headers,
            json=payload,
        ) as resp:
            if resp.status_code >= 400:
                body = (await resp.aread()).decode("utf-8", errors="replace")
                try:
                    err_json = json.loads(body)
                    err_msg = (
                        (err_json.get("error") or {}).get("message")
                        if isinstance(err_json.get("error"), dict)
                        else err_json.get("error") or body
                    )
                except json.JSONDecodeError:
                    err_msg = body
                raise RuntimeError(f"OpenRouter API error ({resp.status_code}): {err_msg}")

            async for raw_line in resp.aiter_lines():
                line = raw_line.strip()
                if not line or line.startswith(":") or not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break

                try:
                    event = json.loads(data_str)
                except json.JSONDecodeError:
                    continue

                ev_type = event.get("type", "")

                if ev_type == "response.output_text.delta":
                    delta = event.get("delta") or ""
                    if delta:
                        accumulated_text.append(delta)
                        yield {"type": "delta", "delta": delta}

                elif ev_type == "response.output_text.annotation.added":
                    ann = event.get("annotation") or {}
                    url = ann.get("url") or (ann.get("url_citation") or {}).get("url")
                    title = ann.get("title") or (ann.get("url_citation") or {}).get("title") or ""
                    if url and url not in citations_map:
                        citations_map[url] = Citation(title=title, url=url)

                elif ev_type in (
                    "response.web_search_call.in_progress",
                    "response.web_search_call.searching",
                ):
                    yield {"type": "status", "status": "Searching the web..."}

                elif ev_type == "response.output_item.added":
                    item = event.get("item") or {}
                    item_type = item.get("type", "")
                    if "web_search" in item_type:
                        yield {"type": "status", "status": "Searching the web..."}
                    elif "web_fetch" in item_type:
                        yield {"type": "status", "status": "Fetching web page..."}
                    elif item_type == "reasoning":
                        yield {"type": "status", "status": "Thinking..."}

                elif ev_type == "response.failed":
                    err = (event.get("response") or {}).get("error") or {}
                    raise RuntimeError(err.get("message") or "OpenRouter response failed")

                elif ev_type == "response.incomplete":
                    details = (event.get("response") or {}).get("incomplete_details") or {}
                    reason = details.get("reason") or "incomplete"
                    yield {"type": "status", "status": f"Response ended early ({reason})"}

                elif ev_type == "response.completed":
                    response_obj = event.get("response") or {}
                    usage = response_obj.get("usage")
                    if response_obj.get("model"):
                        resolved_model = response_obj["model"]
                    for c in _extract_citations_from_response_obj(response_obj):
                        citations_map.setdefault(c.url, c)
                    if not accumulated_text:
                        fallback = _extract_fallback_text_from_response_obj(response_obj)
                        if fallback:
                            accumulated_text.append(fallback)
                            yield {"type": "delta", "delta": fallback}

    yield {
        "type": "final",
        "content": "".join(accumulated_text),
        "citations": list(citations_map.values()),
        "usage": usage,
        "model": resolved_model,
    }


async def fetch_available_models() -> list[dict[str, Any]]:
    global _models_cache
    now = time.time()
    if _models_cache and (now - _models_cache[0]) < MODELS_CACHE_TTL_SECONDS:
        return _models_cache[1]

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{OPENROUTER_BASE_URL}/models")
            resp.raise_for_status()
            raw_models = resp.json().get("data") or []

        curated_ids = {m["id"] for m in CURATED_MODELS}
        result: list[dict[str, Any]] = list(CURATED_MODELS)
        for m in raw_models:
            mid = m.get("id")
            if not mid or mid in curated_ids or ":batch" in mid:
                continue
            endpoints = m.get("endpoints") or []
            if endpoints and "/api/v1/responses" not in endpoints:
                continue
            result.append(
                {
                    "id": mid,
                    "name": m.get("name") or mid,
                    "context_length": m.get("context_length"),
                }
            )
        _models_cache = (now, result)
        return result
    except Exception:
        return list(CURATED_MODELS)



def _extract_fallback_text_from_response_obj(response_obj: dict[str, Any]) -> str:
    parts_text: list[str] = []
    for item in response_obj.get("output") or []:
        if isinstance(item, dict) and item.get("type") == "message":
            for part in item.get("content") or []:
                if isinstance(part, dict) and part.get("type") == "output_text" and part.get("text"):
                    parts_text.append(part["text"])
    return "".join(parts_text)
