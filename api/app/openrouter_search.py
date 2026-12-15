"""Bounded OpenRouter web discovery for the active CRO profile."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen

SOURCE = "openrouter_web_search"
MODEL = "z-ai/glm-5.3-flash"
URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_QUERIES = 6
MAX_RESULTS = 5
MAX_RUN_COST_USD = 0.01


def _urls(content):
    if not isinstance(content, str):
        raise ValueError("OpenRouter response has no text")
    value = content.strip()
    if value.startswith("```"):
        value = value.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    parsed = json.loads(value)
    urls = parsed.get("urls")
    if not isinstance(urls, list):
        raise ValueError("OpenRouter did not return a URL list")
    normalized = []
    for candidate in urls[:MAX_RESULTS]:
        if not isinstance(candidate, str):
            continue
        try:
            parts = urlsplit(candidate)
            valid = (parts.scheme == "https" and parts.hostname and not parts.username
                     and not parts.password and parts.port in (None, 443))
        except ValueError:
            valid = False
        if not valid:
            continue
        normalized.append(urlunsplit(("https", parts.hostname.lower(), parts.path or "/", parts.query, "")))
    return normalized


def search(term, key):
    payload = {
        "model": MODEL, "max_tokens": 1200, "max_tool_calls": 1,
        "reasoning": {"effort": "low"}, "usage": {"include": True},
        "tools": [{"type": "openrouter:web_search", "parameters": {
            "engine": "parallel", "mode": "fast", "max_uses": 1,
            "max_results": MAX_RESULTS, "max_total_results": MAX_RESULTS,
            "max_characters": 1000,
        }}],
        "messages": [
            {"role": "system", "content": "Find recent original company announcements relevant to the CRO discovery query. Return only a JSON object with a urls array of at most five HTTPS original publisher page URLs. Exclude secondary articles, social posts, old publications and generic homepages. Do not infer demand for CRO services."},
            {"role": "user", "content": term},
        ],
    }
    request = Request(URL, data=json.dumps(payload).encode(), headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
    })
    with urlopen(request, timeout=60) as response:
        result = json.load(response)
    choices = result.get("choices") or []
    if not choices or choices[0].get("finish_reason") != "stop":
        raise ValueError("OpenRouter discovery response was incomplete")
    content = (choices[0].get("message") or {}).get("content")
    urls = _urls(content)
    usage = result.get("usage") or {}
    cost = usage.get("cost")
    requests = (usage.get("server_tool_use_details") or {}).get("web_search_requests")
    if not isinstance(cost, (int, float)) or not isinstance(requests, int):
        raise ValueError("OpenRouter did not report cost or web-search usage")
    if requests < 1:
        raise ValueError("OpenRouter returned links without a reported web search")
    return urls, float(cost), requests


def discovery_links(terms, key, lookup=search):
    links, errors = {}, []
    cost = 0.0
    requests = queries = 0
    for term in terms[:MAX_QUERIES]:
        if cost >= MAX_RUN_COST_USD or requests >= MAX_QUERIES:
            errors.append("OpenRouter discovery stopped at the local run budget")
            break
        try:
            urls, billed, used = lookup(term, key)
            cost += billed
            requests += used
            queries += 1
            for url in urls:
                links.setdefault(url, set()).add(term)
            if used > 1:
                errors.append("OpenRouter reported more than one web search for a query")
        except HTTPError as error:
            errors.append(f"OpenRouter HTTP {error.code}")
            if error.code in (401, 402, 403, 429):
                break
        except ValueError as error:
            errors.append(str(error)[:160])
            break
        except (URLError, TimeoutError, KeyError, TypeError, AttributeError):
            errors.append("OpenRouter discovery response unavailable or invalid")
    return links, errors, {"queries": queries, "web_search_requests": requests, "cost_usd": round(cost, 8)}


def configured():
    return bool(os.getenv("OPENROUTER_GLM_API_KEY", "").strip())
