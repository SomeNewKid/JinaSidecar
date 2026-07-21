"""AI agent that summarizes a Nibblon content page."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agents import Agent

_OUTPUT_DIRECTORY = Path("/sandbox-output")
_SITE_DIRECTORY = _OUTPUT_DIRECTORY / "site"
_DEFAULT_MODEL = "gpt-5-mini"
_AGENT_PROMPT = """
Use Jina Reader to read these two pages:

1. https://www.nibblon.com/
2. https://www.nibblon.com/movies/10

Use the content from both pages to summarize what the website provides at
https://www.nibblon.com/movies/10.
"""


def create_openai_agent(model: str = _DEFAULT_MODEL) -> Agent:
    """Create the Sandbox Agent Nibblon page summarizer."""
    from agents import Agent

    from .openai_tools import (
        jina_read_url_tool,
        save_answer_tool,
    )

    return Agent(
        name="NibblonSummaryAgent",
        model=model,
        instructions=(
            "You summarize web content by reading pages through the Jina Reader "
            "tool. Call jina_read_url for both the Nibblon home page and the "
            "requested content page. Use both returned documents to explain what "
            "the website provides at https://www.nibblon.com/movies/10. Keep the "
            "summary concise, grounded in the page content, and avoid inventing "
            "details not present in the Reader output. Save the exact summary "
            "text to answer.txt with the save_answer tool. Do not finish until "
            "the save tool call has succeeded. Your final output must be the "
            "same summary text."
        ),
        tools=[
            jina_read_url_tool,
            save_answer_tool,
        ],
    )


def run_nibblon_summary_agent(model: str = _DEFAULT_MODEL) -> str:
    """Run the Nibblon summary agent and return its final output."""
    from agents import Runner

    _SITE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    result = Runner.run_sync(
        create_openai_agent(model),
        _AGENT_PROMPT,
        max_turns=10,
    )

    return str(result.final_output)


def run_microsoft_learn_agent(model: str = _DEFAULT_MODEL) -> str:
    """Run the current Sandbox Agent workload and return its final output."""
    return run_nibblon_summary_agent(model)


def run_html_element_agent(model: str = _DEFAULT_MODEL) -> str:
    """Run the current Sandbox Agent workload and return its final output."""
    return run_nibblon_summary_agent(model)


def run_html_lesson_agent(model: str = _DEFAULT_MODEL) -> str:
    """Run the current Sandbox Agent workload and return its final output."""
    return run_nibblon_summary_agent(model)
