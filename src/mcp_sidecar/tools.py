"""Tools provided by the MCP sidecar server."""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import urlopen

from .audit import write_mcp_audit_record

_MICROSOFT_LEARN_MCP_URL_ENVIRONMENT_VARIABLE = "MICROSOFT_LEARN_MCP_URL"
_DEFAULT_MICROSOFT_LEARN_MCP_URL = "https://learn.microsoft.com/api/mcp"
_MICROSOFT_DOCS_SEARCH_TOOL_NAME = "microsoft_docs_search"
_MICROSOFT_DOCS_FETCH_TOOL_NAME = "microsoft_docs_fetch"
_MICROSOFT_CODE_SAMPLE_SEARCH_TOOL_NAME = "microsoft_code_sample_search"
_JINA_READ_URL_TOOL_NAME = "jina_read_url"
_JINA_READER_URL_ENVIRONMENT_VARIABLE = "JINA_READER_URL"
_DEFAULT_JINA_READER_URL = "http://jina-reader:8081"
_JINA_READER_TIMEOUT_SECONDS = 60.0


def get_html_element_name() -> str:
    """Return the HTML element that the sandbox agent should explain."""
    arguments: dict[str, str] = {}
    try:
        result = "<table>"
    except Exception as error:
        write_mcp_audit_record("tool", "get_html_element_name", arguments, error=error)
        raise

    write_mcp_audit_record("tool", "get_html_element_name", arguments, result=result)
    return result


async def microsoft_docs_search(query: str) -> str:
    """Search official Microsoft Learn documentation through upstream MCP."""
    arguments = {"query": query}
    return await _call_audited_microsoft_learn_tool(
        _MICROSOFT_DOCS_SEARCH_TOOL_NAME,
        arguments,
    )


async def microsoft_docs_fetch(url: str) -> str:
    """Fetch a Microsoft Learn documentation page through upstream MCP."""
    arguments = {"url": url}
    return await _call_audited_microsoft_learn_tool(
        _MICROSOFT_DOCS_FETCH_TOOL_NAME,
        arguments,
    )


async def microsoft_code_sample_search(query: str, language: str | None = None) -> str:
    """Search official Microsoft Learn code samples through upstream MCP."""
    arguments = {"query": query}
    if language:
        arguments["language"] = language

    return await _call_audited_microsoft_learn_tool(
        _MICROSOFT_CODE_SAMPLE_SEARCH_TOOL_NAME,
        arguments,
    )


async def jina_read_url(url: str) -> str:
    """Return Markdown content for a fully-qualified URL."""
    arguments = {"url": url}
    try:
        result = await asyncio.to_thread(_read_jina_url_sync, url)
    except Exception as error:
        write_mcp_audit_record("tool", _JINA_READ_URL_TOOL_NAME, arguments, error=error)
        raise

    write_mcp_audit_record("tool", _JINA_READ_URL_TOOL_NAME, arguments, result=result)
    return result


def _read_jina_url_sync(url: str) -> str:
    _validate_jina_reader_target_url(url)
    reader_url = _build_jina_reader_endpoint(url)
    try:
        with urlopen(reader_url, timeout=_JINA_READER_TIMEOUT_SECONDS) as response:
            status_code = response.getcode()
            body = response.read()
    except HTTPError as error:
        raise RuntimeError(
            f"Jina Reader returned HTTP {error.code} for URL: {url}"
        ) from error
    except URLError as error:
        raise RuntimeError(f"Jina Reader request failed for URL: {url}") from error

    if status_code < 200 or status_code >= 300:
        raise RuntimeError(f"Jina Reader returned HTTP {status_code} for URL: {url}")

    return body.decode("utf-8", errors="replace")


async def _call_audited_microsoft_learn_tool(
    tool_name: str, arguments: dict[str, str]
) -> str:
    try:
        result = await _call_microsoft_learn_tool(tool_name, arguments)
    except Exception as error:
        write_mcp_audit_record("tool", tool_name, arguments, error=error)
        raise

    write_mcp_audit_record("tool", tool_name, arguments, result=result)
    return result


async def _call_microsoft_learn_tool(tool_name: str, arguments: dict[str, str]) -> str:
    mcp_url = os.environ.get(
        _MICROSOFT_LEARN_MCP_URL_ENVIRONMENT_VARIABLE,
        _DEFAULT_MICROSOFT_LEARN_MCP_URL,
    )
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    async with streamablehttp_client(mcp_url) as (
        read_stream,
        write_stream,
        _get_session_id,
    ):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, arguments)

    return _read_mcp_tool_result(result)


def _validate_jina_reader_target_url(url: str) -> None:
    parsed_url = urlparse(url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise ValueError("Jina Reader URL must be fully-qualified HTTP or HTTPS.")


def _build_jina_reader_endpoint(url: str) -> str:
    reader_base_url = os.environ.get(
        _JINA_READER_URL_ENVIRONMENT_VARIABLE,
        _DEFAULT_JINA_READER_URL,
    )
    encoded_url = quote(url, safe=":/?=&%")
    return f"{reader_base_url.rstrip('/')}/{encoded_url}"


def _read_mcp_tool_result(result: Any) -> str:
    structured_content = getattr(result, "structuredContent", None)
    if structured_content is not None:
        return json.dumps(structured_content, indent=2)

    content_blocks = getattr(result, "content", ())
    text_blocks = [
        text
        for block in content_blocks
        if isinstance((text := getattr(block, "text", None)), str)
    ]
    if text_blocks:
        return "\n\n".join(text_blocks)

    raise RuntimeError("Microsoft Learn MCP tool did not return text content.")
