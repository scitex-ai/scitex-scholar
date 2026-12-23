#!/usr/bin/env python3
# File: src/scitex_scholar/_cli/mcp.py

"""``mcp`` command group for the Scholar CLI.

Extracted verbatim from ``_cli_main.py`` (which had grown past the repo's
512-line limit) so the module stays under that gate. See
``GITIGNORED/REFACTORING.md``.

Registered by ``_cli_main`` via ``from ._cli.mcp import mcp`` +
``cli.add_command(mcp)``.
"""

from __future__ import annotations

import json as _json
import sys

import click

from ._scaffolding import CONTEXT_SETTINGS, spec_command_kwargs, spec_group_kwargs

# ---------------------------------------------------------------------------
# Group: mcp
# ---------------------------------------------------------------------------


@click.group(
    **spec_group_kwargs("MCP (Model Context Protocol) server commands."),
    context_settings=CONTEXT_SETTINGS,
)
def mcp() -> None:
    """MCP (Model Context Protocol) server commands."""


@mcp.command(
    "start",
    **spec_command_kwargs(
        "Start the scitex-scholar MCP server.",
        examples=(
            ("{prog} mcp start", "Serve over stdio."),
            ("{prog} mcp start --dry-run", "Print the launch plan only."),
        ),
    ),
)
@click.option("--dry-run", is_flag=True, help="Print launch plan without starting.")
@click.option("--yes", "-y", is_flag=True, help="Assume yes; non-interactive.")
def mcp_start(dry_run, yes):
    """Start the scitex-scholar MCP server.

    \b
    Example:
      $ scitex-scholar mcp start
      $ scitex-scholar mcp start --dry-run
    """
    if dry_run:
        click.echo("DRY RUN — would start scitex-scholar MCP server (stdio transport)")
        return
    from .._mcp_server import ALL_EXTRA_HINT
    from .._mcp_server import mcp as server

    if server is None:
        raise click.ClickException(f"fastmcp is not installed: {ALL_EXTRA_HINT}")
    # Blocks until the client closes stdin; stdout belongs to the protocol.
    server.run(transport="stdio", show_banner=False)


@mcp.command(
    "list-tools",
    **spec_command_kwargs(
        "List available MCP tools.",
        examples=(
            ("{prog} mcp list-tools", "List tool names."),
            ("{prog} mcp list-tools --json", "Machine-readable output."),
        ),
    ),
)
@click.option("--json", "as_json", is_flag=True, help="JSON output.")
def mcp_list_tools(as_json):
    """List available MCP tools.

    \b
    Example:
      $ scitex-scholar mcp list-tools
      $ scitex-scholar mcp list-tools --json
    """
    from .._mcp.all_handlers import __all__ as _handler_names

    tools = [
        "scholar_" + name.removesuffix("_handler") for name in sorted(_handler_names)
    ]
    if as_json:
        click.echo(_json.dumps({"tools": tools, "count": len(tools)}, indent=2))
        return
    for t in tools:
        click.echo(t)


@mcp.command(
    "doctor",
    **spec_command_kwargs(
        "Check MCP server dependencies.",
        examples=(
            ("{prog} mcp doctor", "Exit non-zero when fastmcp is missing."),
        ),
        exit_codes=(
            (0, "MCP server ready."),
            (1, "fastmcp not installed, or a handler import failed."),
        ),
    ),
)
def mcp_doctor():
    """Check MCP server dependencies.

    \b
    Example:
      $ scitex-scholar mcp doctor
    """
    click.echo("Checking MCP dependencies...")
    try:
        import fastmcp  # type: ignore

        click.secho(f"  OK  fastmcp {fastmcp.__version__}", fg="green")
    except ImportError:
        click.secho("  NG  fastmcp not installed", fg="red")
        click.echo("      Install: pip install scitex-scholar[all]")
        sys.exit(1)
    try:
        from .._mcp import all_handlers as _h

        click.secho(
            f"  OK  scitex-scholar handlers ({len(_h.__all__)} tools)", fg="green"
        )
    except Exception as exc:  # pragma: no cover
        click.secho(f"  NG  handler import error: {exc}", fg="red")
        sys.exit(1)
    click.echo("\nMCP server ready.")
    click.echo("Run: scitex-scholar mcp start")


@mcp.command(
    "install",
    **spec_command_kwargs(
        "Show MCP installation instructions.",
        examples=(
            ("{prog} mcp install", "Print the setup steps."),
            ("{prog} mcp install --claude-code", "Claude Code config snippet."),
        ),
    ),
)
@click.option("--claude-code", is_flag=True, help="Show Claude Code config snippet.")
@click.option("--dry-run", is_flag=True, help="Print plan without executing.")
@click.option("--yes", "-y", is_flag=True)
def mcp_install(claude_code, dry_run, yes):
    """Show MCP installation instructions.

    \b
    Example:
      $ scitex-scholar mcp install
      $ scitex-scholar mcp install --claude-code
    """
    if dry_run:
        click.echo(
            f"DRY RUN — would print install instructions (claude_code={claude_code})"
        )
        return
    if claude_code:
        click.echo("Add to Claude Code MCP config:")
        click.echo()
        click.echo('  "scitex-scholar": {')
        click.echo('    "command": "scitex-scholar",')
        click.echo('    "args": ["mcp", "start"]')
        click.echo("  }")
        return
    click.echo("scitex-scholar MCP Server Installation")
    click.echo("=" * 40)
    click.echo()
    click.echo("1. Install: pip install scitex-scholar[all]")
    click.echo("2. Config:  scitex-scholar mcp install --claude-code")
    click.echo("3. Test:    scitex-scholar mcp doctor")


# EOF
