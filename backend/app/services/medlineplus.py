"""Separate retrieval module for the official MedlinePlus Web Service (NLM/NIH).

Docs: https://medlineplus.gov/about/developers/webservices/
Returns real titles, URLs, and short plain-text snippets parsed safely from XML.
Never fabricates citations or URLs; returns an empty list on timeout or network errors.
"""

from __future__ import annotations

import html
import logging
import re
import time
import xml.etree.ElementTree as ET
from typing import Any

import requests

logger = logging.getLogger(__name__)

MEDLINEPLUS_ENDPOINT = "https://wsearch.nlm.nih.gov/ws/query"
_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")
_MAX_XML_BYTES = 512_000  # Safety cap against unexpectedly large payloads

# Tiny in-memory TTL cache to avoid hitting MedlinePlus repeatedly for identical topics
_CACHE: dict[str, tuple[float, list[dict[str, str]]]] = {}
_CACHE_TTL_SECONDS = 3600


def _clean_snippet(raw: str | None, max_len: int = 380) -> str:
    if not raw:
        return ""
    unescaped = html.unescape(raw)
    stripped = _TAG_RE.sub(" ", unescaped)
    normalized = _SPACE_RE.sub(" ", stripped).strip()
    if len(normalized) > max_len:
        return normalized[: max_len - 1].rsplit(" ", 1)[0] + "…"
    return normalized


def _extract_search_term(query: str) -> str:
    """Distill a concise English search query suitable for MedlinePlus healthTopics."""
    cleaned = re.sub(r"[^A-Za-z0-9\s\-]", " ", (query or "").strip().lower())
    stop = {
        "what", "are", "is", "the", "of", "for", "how", "can", "i", "to", "in",
        "about", "tell", "me", "please", "explain", "do", "does", "why", "and",
        "or", "a", "an", "my", "should", "with", "it", "get", "from", "more",
        "info", "information", "health", "awareness", "tips", "ways", "give",
        "share", "common", "quick", "good", "best", "ways", "prevent", "avoid",
        "balanced", "healthy", "difference", "between", "daily", "summarize",
    }
    tokens = [tok for tok in cleaned.split() if len(tok) > 1 and tok not in stop]
    return " ".join(tokens[:5]).strip()


def _is_valid_medlineplus_url(url: str) -> bool:
    return bool(url) and url.startswith(("https://medlineplus.gov/", "https://www.nlm.nih.gov/"))


def parse_medlineplus_xml(xml_text: str, max_results: int = 3) -> list[dict[str, str]]:
    """Safely parse MedlinePlus search XML into structured source dicts."""
    if not xml_text or len(xml_text.encode("utf-8", errors="ignore")) > _MAX_XML_BYTES:
        return []
    # Reject DTD/entity declarations conservatively
    if "<!DOCTYPE" in xml_text.upper() or "<!ENTITY" in xml_text.upper():
        return []

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        logger.warning("MedlinePlus XML parse failed: %s", exc)
        return []

    results: list[dict[str, str]] = []
    for doc in root.findall(".//document"):
        url = (doc.attrib.get("url") or "").strip()
        if not _is_valid_medlineplus_url(url):
            continue

        title = ""
        snippet = ""
        for content in doc.findall("content"):
            name = (content.attrib.get("name") or "").strip().lower()
            text = _clean_snippet(content.text)
            if name == "title" and not title:
                title = text
            elif name == "fullsummary" and not snippet:
                snippet = _clean_snippet(content.text, max_len=420)
            elif name == "snippet" and not snippet:
                snippet = text

        if not title:
            continue

        results.append(
            {
                "title": f"MedlinePlus — {title}",
                "name": f"MedlinePlus — {title}",
                "url": url,
                "snippet": snippet,
                "source_type": "medlineplus",
            }
        )
        if len(results) >= max_results:
            break

    return results


def retrieve_medlineplus(
    query: str,
    config: dict[str, Any] | None = None,
    max_results: int = 3,
) -> tuple[str, list[dict[str, str]]]:
    """Query MedlinePlus healthTopics for an English query.

    Returns (context_text_for_llm, source_citation_list).
    """
    cfg = config or {}
    if not cfg.get("MEDLINEPLUS_ENABLED", True):
        return "", []

    term = _extract_search_term(query)
    if not term:
        return "", []

    now = time.time()
    cached = _CACHE.get(term)
    if cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
        items = cached[1]
    else:
        timeout = float(cfg.get("MEDLINEPLUS_TIMEOUT_SECONDS", 6))
        try:
            resp = requests.get(
                MEDLINEPLUS_ENDPOINT,
                params={"db": "healthTopics", "term": term, "retmax": str(max_results)},
                timeout=timeout,
                headers={"Accept": "application/xml", "User-Agent": "ArogyaAI-PublicHealth/1.0"},
            )
            resp.raise_for_status()
            items = parse_medlineplus_xml(resp.text, max_results=max_results)
        except Exception as exc:
            logger.info("MedlinePlus retrieval skipped/unavailable for '%s': %s", term, type(exc).__name__)
            return "", []
        _CACHE[term] = (now, items)

    if not items:
        return "", []

    context_lines = [
        f"- {item['title']} ({item['url']}): {item['snippet']}"
        for item in items
    ]
    sources = [
        {
            "title": item["title"],
            "name": item["name"],
            "url": item["url"],
            "source_type": "medlineplus",
        }
        for item in items
    ]
    return "\n".join(context_lines), sources


def clear_medlineplus_cache() -> None:
    _CACHE.clear()
