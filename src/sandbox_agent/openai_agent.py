"""AI agent that answers a Microsoft Learn code sample question."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agents import Agent

_OUTPUT_DIRECTORY = Path("/sandbox-output")
_SITE_DIRECTORY = _OUTPUT_DIRECTORY / "site"
_DEFAULT_MODEL = "gpt-5-mini"
_AGENT_PROMPT = """
Use Microsoft Learn code sample search to get a C# code sample showing how
an instance of HttpClient should be obtained when using .NET Core 8.
"""


def create_openai_agent(model: str = _DEFAULT_MODEL) -> Agent:
    """Create the Sandbox Agent Microsoft Learn code sample generator."""
    from agents import Agent

    from .openai_tools import (
        get_answer_format_tool,
        microsoft_code_sample_search_tool,
        save_answer_tool,
    )

    return Agent(
        name="MicrosoftLearnAgent",
        model=model,
        instructions=(
            "You answer questions by searching Microsoft Learn code samples "
            "only. Use get_answer_format first and follow the returned format "
            "exactly. Then use microsoft_code_sample_search with language set "
            "to csharp. Answer with the most relevant C#/.NET 8 guidance and "
            "code sample you can derive from the returned Microsoft Learn "
            "content. Save the exact answer text to answer.txt with the "
            "save_answer tool. Do not finish until the save tool call has "
            "succeeded. Your final output must be the same answer text."
        ),
        tools=[
            get_answer_format_tool,
            microsoft_code_sample_search_tool,
            save_answer_tool,
        ],
    )


def run_microsoft_learn_agent(model: str = _DEFAULT_MODEL) -> str:
    """Run the Microsoft Learn agent and return its final output."""
    from agents import Runner

    _SITE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    result = Runner.run_sync(
        create_openai_agent(model),
        _AGENT_PROMPT,
        max_turns=10,
    )

    return str(result.final_output)


def run_html_element_agent(model: str = _DEFAULT_MODEL) -> str:
    """Run the Microsoft Learn agent and return its final output."""
    return run_microsoft_learn_agent(model)


def run_html_lesson_agent(model: str = _DEFAULT_MODEL) -> str:
    """Run the Microsoft Learn agent and return its final output."""
    return run_microsoft_learn_agent(model)
