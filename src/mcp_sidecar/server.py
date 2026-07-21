"""MCP server construction for the sidecar container."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from .resources import ANSWER_FORMAT_RESOURCE_URI, get_answer_format
from .tools import (
    get_html_element_name,
    jina_read_url,
    microsoft_code_sample_search,
    microsoft_docs_fetch,
    microsoft_docs_search,
)

_SERVER_NAME = "McpSidecar"
_SERVER_INSTRUCTIONS = "Provide local tools and resources to the sandboxed AI agent."


def create_mcp_server(host: str = "0.0.0.0", port: int = 8000) -> FastMCP:
    """Create the MCP sidecar server."""
    server = FastMCP(
        name=_SERVER_NAME,
        instructions=_SERVER_INSTRUCTIONS,
        host=host,
        port=port,
    )
    server.tool(
        name="get_html_element_name",
        description="Return the HTML element that the sandbox agent should explain.",
    )(get_html_element_name)
    server.tool(
        name="microsoft_docs_search",
        description="Search official Microsoft Learn documentation.",
    )(microsoft_docs_search)
    server.tool(
        name="microsoft_docs_fetch",
        description="Fetch a Microsoft Learn documentation page as markdown.",
    )(microsoft_docs_fetch)
    server.tool(
        name="microsoft_code_sample_search",
        description="Search official Microsoft Learn code samples.",
    )(microsoft_code_sample_search)
    server.tool(
        name="jina_read_url",
        description="Read a fully-qualified URL with the local Jina Reader sidecar.",
    )(jina_read_url)
    server.resource(
        uri=ANSWER_FORMAT_RESOURCE_URI,
        name="answer_format",
        description="Required answer format for sandbox agent responses.",
        mime_type="text/markdown",
    )(get_answer_format)
    return server
