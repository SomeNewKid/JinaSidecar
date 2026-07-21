"""Tests for Docker MCP sidecar container orchestration."""

from __future__ import annotations

import json
import subprocess
from dataclasses import replace
from pathlib import Path

from docker_sandbox.models import DockerConfiguration, NetworkGatewayProfile
from docker_sandbox.profiles import MINIMAL_PROFILE_NAME, get_docker_profile
from docker_sandbox.sandbox_container import (
    _build_container_environment,
    _build_docker_run_command,
    _build_mcp_sidecar_cleanup_commands,
    _build_mcp_sidecar_container_name,
    _build_mcp_sidecar_image_build_command,
    _build_mcp_sidecar_image_inspect_command,
    _build_mcp_sidecar_run_command,
    _write_mcp_sidecar_logs,
)


def test_mcp_sidecar_container_name_is_created_for_agent_network_runs() -> None:
    """Verify agent runs with a network gateway get an MCP sidecar container."""
    configuration = _create_network_configuration()

    container_name = _build_mcp_sidecar_container_name(
        configuration,
        "2026-07-20-16-00-00",
    )

    assert container_name == "mcp-sidecar-2026-07-20-16-00-00"


def test_mcp_sidecar_container_name_is_omitted_without_network() -> None:
    """Verify no-network runs do not get an MCP sidecar container."""
    configuration = _create_minimal_configuration()

    container_name = _build_mcp_sidecar_container_name(
        configuration,
        "2026-07-20-16-00-00",
    )

    assert container_name is None


def test_mcp_sidecar_run_command_uses_internal_network_and_proxy() -> None:
    """Verify the sidecar is started on the internal network with Squid proxy env."""
    command = _build_mcp_sidecar_run_command(
        _create_network_configuration(),
        Path(".docker_sandbox") / "runs" / "run-1",
        "sandbox-agent-net-1",
        "mcp-sidecar-1",
    )

    assert command[:4] == ["docker", "run", "--detach", "--name"]
    assert "mcp-sidecar-1" in command
    assert _option_value(command, "--network") == "sandbox-agent-net-1"
    assert _option_value(command, "--network-alias") == "mcp-sidecar"
    assert "HTTP_PROXY=http://egress-gateway:3128" in _option_values(
        command,
        "--env",
    )
    assert "HTTPS_PROXY=http://egress-gateway:3128" in _option_values(
        command,
        "--env",
    )
    assert "NO_PROXY=localhost,127.0.0.1,mcp-sidecar" in _option_values(
        command,
        "--env",
    )
    assert (
        "MCP_SIDECAR_AUDIT_LOG_PATH=/mcp-sidecar-output/mcp-sidecar-tool-calls.jsonl"
    ) in _option_values(command, "--env")
    assert _option_values(command, "--mount") == [
        "type=bind,source=src\\mcp_sidecar,target=/opt/mcp-sidecar/mcp_sidecar,readonly",
        ("type=bind,source=.docker_sandbox\\runs\\run-1,target=/mcp-sidecar-output"),
    ]
    assert command[-8:] == [
        "mcp-sidecar:dev",
        "python",
        "-m",
        "mcp_sidecar",
        "--host",
        "0.0.0.0",
        "--port",
        "8000",
    ]


def test_mcp_sidecar_image_commands_use_static_dockerfile() -> None:
    """Verify the MCP sidecar image commands target the static Dockerfile."""
    configuration = _create_network_configuration()

    inspect_command = _build_mcp_sidecar_image_inspect_command()
    build_command = _build_mcp_sidecar_image_build_command(configuration)

    assert inspect_command == ["docker", "image", "inspect", "mcp-sidecar:dev"]
    assert build_command == [
        "docker",
        "build",
        "--file",
        str(Path("src") / "mcp_sidecar" / "dockerfile" / "Dockerfile"),
        "--tag",
        "mcp-sidecar:dev",
        ".",
    ]


def test_mcp_sidecar_cleanup_removes_sidecar_before_network_cleanup() -> None:
    """Verify MCP sidecar cleanup removes the sidecar container."""
    configuration = _create_network_configuration()

    cleanup_commands = _build_mcp_sidecar_cleanup_commands(
        configuration,
        "mcp-sidecar-1",
    )

    assert cleanup_commands == [["docker", "rm", "--force", "mcp-sidecar-1"]]


def test_agent_environment_includes_mcp_sidecar_url() -> None:
    """Verify the agent container receives the MCP sidecar URL."""
    configuration = _create_network_configuration()

    environment = _build_container_environment(configuration, {})

    assert environment["MCP_SIDECAR_URL"] == "http://mcp-sidecar:8000/mcp"
    assert "mcp-sidecar" in environment["NO_PROXY"].split(",")
    assert "mcp-sidecar" in environment["no_proxy"].split(",")


def test_agent_environment_omits_mcp_sidecar_url_without_network() -> None:
    """Verify no-network agent containers do not receive MCP sidecar settings."""
    configuration = _create_minimal_configuration()

    environment = _build_container_environment(configuration, {})

    assert "MCP_SIDECAR_URL" not in environment


def test_agent_docker_run_command_includes_mcp_sidecar_url() -> None:
    """Verify the agent Docker command passes MCP sidecar connection info."""
    configuration = _create_network_configuration()

    command = _build_docker_run_command(
        configuration=configuration,
        run_directory=Path(".docker_sandbox") / "runs" / "run-1",
        container_name="sandbox-agent-run-1",
        remote_run_directory="/tmp/sandbox-tester/run-1",
        network_name="sandbox-agent-net-1",
    )

    env_values = _option_values(command, "--env")
    assert "MCP_SIDECAR_URL=http://mcp-sidecar:8000/mcp" in env_values


def test_write_mcp_sidecar_logs_persists_debug_artifacts(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Verify MCP sidecar logs are persisted as text and metadata artifacts."""
    configuration = _create_network_configuration()

    def fake_run(
        command: list[str],
        check: bool,
        capture_output: bool,
        text: bool,
    ) -> subprocess.CompletedProcess[str]:
        assert command == ["docker", "logs", "mcp-sidecar-1"]
        assert check is False
        assert capture_output is True
        assert text is True
        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout="sidecar stdout\n",
            stderr="sidecar stderr\n",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    _write_mcp_sidecar_logs(configuration, tmp_path, "mcp-sidecar-1")

    metadata = json.loads((tmp_path / "mcp-sidecar-metadata.json").read_text())
    assert (tmp_path / "mcp-sidecar-stdout.txt").read_text() == "sidecar stdout\n"
    assert (tmp_path / "mcp-sidecar-stderr.txt").read_text() == "sidecar stderr\n"
    assert metadata == {
        "container_name": "mcp-sidecar-1",
        "image_name": "mcp-sidecar:dev",
        "log_command": ["docker", "logs", "mcp-sidecar-1"],
        "log_returncode": 0,
    }


def _create_network_configuration() -> DockerConfiguration:
    profile = get_docker_profile(MINIMAL_PROFILE_NAME)
    network_gateway = NetworkGatewayProfile(
        image_name="ubuntu/squid:latest",
        proxy_host="egress-gateway",
        proxy_port=3128,
    )
    profile = replace(
        profile,
        network_gateway=network_gateway,
    )
    return DockerConfiguration(
        base_directory=Path(".docker_sandbox"),
        dockerfile_path=Path("Dockerfile"),
        build_context=Path("."),
        guest_user="sandbox",
        profile=profile,
    )


def _create_minimal_configuration() -> DockerConfiguration:
    return DockerConfiguration(
        base_directory=Path(".docker_sandbox"),
        dockerfile_path=Path("Dockerfile"),
        build_context=Path("."),
        guest_user="sandbox",
        profile=get_docker_profile(MINIMAL_PROFILE_NAME),
    )


def _option_value(command: list[str], option: str) -> str:
    return command[command.index(option) + 1]


def _option_values(command: list[str], option: str) -> list[str]:
    return [
        value
        for index, value in enumerate(command)
        if index > 0 and command[index - 1] == option
    ]
