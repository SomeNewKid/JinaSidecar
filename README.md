# JinaSidecar

JinaSidecar is a Python command-line project for running an OpenAI Agents SDK
workload inside a hardened, disposable Docker sandbox with colocated sidecar
containers.

The current topology combines:

- a sandboxed AI agent container
- a Squid proxy sidecar that controls network egress
- a Jina Reader sidecar that fetches and converts web pages or documents into
  readable Markdown-like text
- an MCP server sidecar that exposes only the tools and resources declared in
  `sandbox_spec.toml`
- a Docker internal network that lets containers communicate without exposing
  sidecars directly to the host

> [!WARNING]
> This is an experimental sandboxing and sidecar orchestration project. It is a
> learning and hardening exercise, not a finished security model.

The current sample workload asks the agent to read two Nibblon pages through the
local Jina Reader MCP tool, summarize what the page at
`https://www.nibblon.com/movies/10` provides, save that summary to `answer.txt`,
and print the same summary to stdout.

## Current Workflow

Run the project from the repository root:

```powershell
.\.venv\Scripts\python.exe -m sandbox_agent
```

The host-side command:

1. Loads `src/sandbox_agent/sandbox_spec.toml`.
2. Generates a Dockerfile and low-level Docker profile from the spec.
3. Builds or reuses a hash-tagged Docker image for the agent.
4. Builds or reuses the MCP sidecar image.
5. Creates a per-run Docker internal network.
6. Starts Squid when the `network` capability is declared.
7. Starts Jina Reader when the `jina_reader` capability is declared.
8. Starts the MCP sidecar and exposes only declared MCP tools/resources.
9. Runs the disposable agent container.
10. Streams stdout/stderr, persists artifacts, and removes disposable containers
    and the Docker network.

Inside the agent container, Sandbox Agent:

1. Creates an OpenAI Agents SDK agent.
2. Calls the MCP tool `jina_read_url` for `https://www.nibblon.com/`.
3. Calls the same tool for `https://www.nibblon.com/movies/10`.
4. Uses both returned documents to write a concise summary of the content page.
5. Saves the exact summary text to `/sandbox-output/answer.txt`.
6. Prints the same summary text to stdout.

Run artifacts are written under `.docker_sandbox/runs/run-*`.

## Sandbox Spec

The sandbox is driven by a declarative TOML file:

```toml
schema_version = 1
capabilities = [
  "network",
  "mcp_client",
  "jina_reader",
  "openai_agents",
]

[squid_proxy]
allowed_domains = [
  ".example.com",
  ".gov.uk",
  ".microsoft.com",
  ".nibblon.com"
]
allowed_ip_addresses = []

[mcp_sidecar]
tools = [
  "jina_read_url",
]
resources = []
```

The design rule is that the sandbox starts minimal, and every softened boundary
must be declared. Unknown top-level keys, unknown table keys, and unsupported
capability values fail closed.

`[squid_proxy]` owns the egress allowlist used by the Squid sidecar. The
allowlists refine the `network` capability; they do not enable networking by
themselves.

`[mcp_sidecar]` owns MCP exposure. Tools and resources are disabled unless their
server-side names are explicitly listed. For example, exposing
`"jina_read_url"` makes that MCP tool visible; omitting it keeps the tool
dormant even though its implementation exists in `mcp_sidecar`.

Environment variables can be declared explicitly:

```toml
[[environment_variables]]
name = "API_BASE_URL"
value = "https://example.com"
```

Or copied from the host:

```toml
[[environment_variables]]
name = "OPENAI_API_KEY"
from_host = true
```

OpenAI-backed capabilities add `OPENAI_API_KEY` automatically where the sandbox
system knows the provider convention.

## Capabilities

The current workload uses these capabilities:

- `network`: enables the Squid egress gateway. Network access is default-deny
  except for domains and IP addresses allowed by `[squid_proxy]`, plus provider
  domains added by declared provider capabilities.
- `mcp_client`: installs the Python MCP client package in the agent image and
  requires `network`.
- `jina_reader`: starts the Jina Reader sidecar on the internal Docker network
  and requires `network`. This capability is independent of `mcp_client`.
- `openai_agents`: installs `openai-agents`, requires `network`, adds
  `.openai.com`, and forwards `OPENAI_API_KEY` from the host.

## Sidecars

### Squid Proxy

The Squid sidecar runs with the network alias `egress-gateway` and listens on
port `3128`. Its generated `squid.conf` is written into the run artifact
directory.

Containers that need outbound network access receive proxy environment
variables pointing at Squid:

```text
HTTP_PROXY=http://egress-gateway:3128
HTTPS_PROXY=http://egress-gateway:3128
```

### Jina Reader

Jina Reader uses the published image:

```text
ghcr.io/jina-ai/reader:oss
```

The Docker harness starts it only when `jina_reader` is declared in
`capabilities`. It is attached to the internal Docker network with the alias
`jina-reader` and receives Squid proxy settings so its outbound fetches are
controlled by the egress gateway.

The MCP sidecar receives:

```text
JINA_READER_URL=http://jina-reader:8081
```

The Jina MCP tool calls Reader's URL-prefix route. A request for:

```text
https://example.com/page
```

is sent to Reader as:

```text
http://jina-reader:8081/https://example.com/page
```

The harness performs a two-phase readiness check before the agent runs:

1. TCP readiness against the Reader container port.
2. A Reader fetch probe through the service.

Readiness results are persisted as
`jina-reader-readiness-results.json`.

### MCP Sidecar

The sidecar package can run directly:

```powershell
.\.venv\Scripts\python.exe -m mcp_sidecar --host 0.0.0.0 --port 8000
```

When launched by the Docker harness, it runs on the internal network with the
alias `mcp-sidecar`, and the agent receives:

```text
MCP_SIDECAR_URL=http://mcp-sidecar:8000/mcp
```

The MCP sidecar reads an exposure file generated from `[mcp_sidecar]`. With no
declared tools or resources, it exposes nothing. Unknown exposure names fail
closed at server startup.

Implemented MCP tools include:

- `get_html_element_name`: returns a configured HTML element name for legacy
  sample tasks.
- `microsoft_docs_search`: searches official Microsoft Learn documentation.
- `microsoft_docs_fetch`: fetches a selected Microsoft Learn documentation page
  as Markdown text.
- `microsoft_code_sample_search`: searches official Microsoft Learn code
  samples.
- `jina_read_url`: fetches a fully-qualified `http` or `https` URL through the
  local Jina Reader sidecar and returns readable Markdown-like content.

Implemented MCP resources include:

- `answer_format`: exposes
  `mcp-sidecar://instructions/answer-format.md` as a Markdown answer-format
  resource for tasks that opt into that format.

The Microsoft wrapper tools call the public Microsoft Learn MCP endpoint:

```text
https://learn.microsoft.com/api/mcp
```

The MCP sidecar Docker image uses `python:3.12-slim` and installs the `mcp`
package. The host runner bind-mounts `src/mcp_sidecar` into the sidecar
container as read-only source so sidecar Python changes are visible to the next
run without rebuilding the image.

## Run Artifacts

A successful run directory contains files similar to:

```text
.docker_sandbox/runs/run-YYYY-mm-dd-HH-MM-SS/
  Dockerfile
  answer.txt
  config.json
  gateway-logs.json
  gateway-start-results.json
  jina-reader-logs.json
  jina-reader-metadata.json
  jina-reader-readiness-results.json
  jina-reader-start-results.json
  jina-reader-stderr.txt
  jina-reader-stdout.txt
  landlock-policy.json
  mcp-sidecar-exposure.json
  mcp-sidecar-logs.json
  mcp-sidecar-metadata.json
  mcp-sidecar-start-results.json
  mcp-sidecar-stderr.txt
  mcp-sidecar-stdout.txt
  mcp-sidecar-tool-calls.jsonl
  resolved-profile.json
  run-metadata.json
  sandbox-spec.json
  seccomp-profile.json
  squid.conf
  stderr.txt
  stdout.txt
```

`answer.txt` contains the final answer saved by the agent. `stdout.txt`
contains the same answer as printed by the in-container process. `stderr.txt`
should normally be empty.

`mcp-sidecar-tool-calls.jsonl` is the sidecar audit log. It records MCP tool and
resource calls, including inputs, success or failure, result length, and a short
preview. Full fetched documents are not written to the audit log.

For the current workload, a successful run should include `jina_read_url` calls
for both Nibblon URLs and Jina Reader artifacts showing that the Reader
container started, became ready, and fetched through the Squid-controlled
network path.

## Sandbox Probes

The project can run the copied SandboxTester probe suite against the generated
sandbox:

```powershell
.\.venv\Scripts\python.exe -m sandbox_agent --test-sandbox
```

By default, probe evidence is redacted from `report.json`. To serialize evidence
for troubleshooting, run:

```powershell
.\.venv\Scripts\python.exe -m sandbox_agent --test-sandbox --serialize-evidence
```

## Requirements

- Python 3.11.
- PowerShell on Windows.
- Docker Desktop with Linux containers enabled.
- `OPENAI_API_KEY` in the host environment for the OpenAI Agents SDK workload.
- Network access during image builds to download Python packages and Docker base
  images.
- Network access during runs to allowed model-provider and page-fetch endpoints
  through the Squid gateway.

Docker image builds can take several minutes the first time an image is created.

## Setup

Create the virtual environment and install development dependencies:

```powershell
.\scripts\setup-dev.ps1
```

The setup script expects Python 3.11 at the path configured in
`scripts\setup-dev.ps1`.

## Development Checks

Run formatting, linting, type checking, and tests:

```powershell
.\scripts\check.ps1
```

This runs:

- `ruff format .`
- `ruff check .`
- `pyright`
- `pytest`

## Architecture

The project has four main packages:

- `sandbox_agent`: the in-container workload. It owns the OpenAI Agents SDK
  prompt, tool adapters, MCP client calls into the sidecar, and answer saving.
- `mcp_sidecar`: the MCP server container workload. It owns local MCP resources,
  local MCP tools, Microsoft Learn proxy tools, Jina Reader client logic,
  streamable HTTP server setup, and sidecar audit logging.
- `docker_sandbox`: the host/container harness copied and adapted from sibling
  sandbox projects. It owns sandbox spec loading, Dockerfile generation, profile
  resolution, image creation, Docker local network creation, Squid gateway
  setup, Jina Reader startup, MCP sidecar startup, disposable agent container
  execution, artifact persistence, and teardown.
- `sandbox_tester`: the copied probe suite used by `--test-sandbox` to produce
  `report.json` for comparing sandbox behavior over time.

The command path deliberately differs by location:

- On the host, `python -m sandbox_agent` delegates to `docker_sandbox`.
- Inside the container, `python -m sandbox_agent` runs the workload.

The in-container path is guarded by `SANDBOX_AGENT_CONTAINER=1` and expected
mounts such as `/sandbox-output`, `/sandbox-work`, and `/sandbox-source/src`.

The default Docker topology for the current workload is:

```text
Docker host
  docker_sandbox host runner
    |
    +-- Docker internal network
          |
          +-- sandbox-agent-* container
          |     MCP_SIDECAR_URL=http://mcp-sidecar:8000/mcp
          |
          +-- mcp-sidecar-* container
          |     JINA_READER_URL=http://jina-reader:8081
          |     HTTP_PROXY=http://egress-gateway:3128
          |
          +-- jina-reader-* container
          |     HTTP_PROXY=http://egress-gateway:3128
          |
          +-- squid proxy container
                network alias: egress-gateway
```

The agent container does not fetch Nibblon directly. It calls the local MCP
sidecar, the MCP sidecar calls local Jina Reader, and Jina Reader fetches the
target pages through Squid.

## Project Structure

```text
ARCHITECTURE.png               Static Docker topology infographic

src/sandbox_agent/
  __main__.py                  Package entry point for python -m sandbox_agent
  cli.py                       Host delegation and in-container workload entry point
  openai_agent.py              OpenAI Agents SDK workload
  openai_tools.py              OpenAI Agents SDK tool adapters
  sandbox_spec.toml            Declarative sandbox capability spec
  tools.py                     Neutral tools, MCP client calls, and answer saving

src/mcp_sidecar/
  __main__.py                  Package entry point for python -m mcp_sidecar
  audit.py                     JSONL audit logging for resources and tools
  cli.py                       MCP sidecar command-line entry point
  resources.py                 Local MCP resources
  server.py                    FastMCP server construction and exposure registry
  tools.py                     Local, Microsoft Learn, and Jina Reader tools
  dockerfile/Dockerfile        MCP sidecar image definition

src/docker_sandbox/
  __main__.py                  Package entry point for python -m docker_sandbox
  cli.py                       Docker sandbox command-line orchestration
  container_factory.py         Docker image inspection and build
  container_guard.py           Runtime guard for in-container execution
  landlock_runner.py           Linux Landlock path-policy launcher
  models.py                    Docker orchestration dataclasses
  profiles.py                  Legacy named profile definitions
  run_results.py               Local run artifact persistence
  sandbox_container.py         Containers, network, sidecars, artifacts, teardown
  sandbox_spec.py              Spec validation and profile/Dockerfile generation
  dockerfile/remove_python_packaging.py
  dockerfile/runtime_sitecustomize.py

src/sandbox_tester/
  Probe definitions and report generation used by --test-sandbox

tests/
  test_mcp_sidecar.py
  test_mcp_sidecar_container.py
  test_mcp_sidecar_dockerfile.py
  test_sandbox_agent_tools.py
  test_sandbox_spec.py
  test_sandbox_tester_serialization.py
  test_smoke.py

scripts/
  setup-dev.ps1
  check.ps1
```

## Notes

JinaSidecar is a learning and hardening exercise, not a security proof. The
container policy reduces accidental host exposure and makes required capability
softening visible, but Docker, Landlock, seccomp, Squid, MCP tool boundaries,
Jina Reader behavior, and Python runtime guards should not be interpreted as a
complete isolation guarantee.

Generated content can vary between runs because it is model-generated. Model API
calls may incur usage costs.

Run artifacts under `.docker_sandbox/runs` are ignored by Git.

The Microsoft Learn MCP endpoint is treated as an upstream third-party MCP
server. The local sidecar currently proxies selected tools from that endpoint.

## Third-Party Notices

This project uses third-party packages including `mcp`, `openai`,
`openai-agents`, and `pillow`. It also uses Docker images such as
`python:3.12-slim` for the agent and MCP sidecar, `ubuntu/squid:latest` for the
Squid gateway, and `ghcr.io/jina-ai/reader:oss` for the Jina Reader sidecar. See
each package and image license metadata for details.

## License

GNU General Public License v3.0. See the `LICENSE` file for details.
