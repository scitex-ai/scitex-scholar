#!/usr/bin/env python3
# File: src/scitex_scholar/_cli/library.py

"""``library`` command group for the Scholar CLI.

Extracted verbatim from ``_cli_main.py`` (which had grown past the repo's
512-line limit) so new subcommands — starting with ``library dedupe`` — can be
added without touching that oversized module. See ``GITIGNORED/REFACTORING.md``.

This module is the thin orchestrator: it defines the ``library`` group and
registers the subcommands, which live in focused sibling modules:

* ``_library_layout``    — link-project-tree, materialize, dematerialize, bind
* ``_library_db``        — db (index build / list / lookup / audit)
* ``_library_zotero``    — zotero import / export / diff
* ``_library_audit``     — audit-files, dedupe
* ``_library_refresh``   — refresh (+ per-project metadata helpers)
* ``_library_export``    — export (+ BibTeX / tarball / flat-PDF writers)
* ``_library_sync``      — sync
* ``_library_open_urls`` — open-urls
* ``_library_list``      — list

Registered by ``_cli_main`` via ``from ._cli.library import library`` +
``cli.add_command(library)``. The private option-decorators / ``_do_*``
helpers and the ``library_db_*`` commands are re-imported there so the legacy
top-level deprecation aliases keep dispatching to a single implementation;
every name previously defined here stays importable from this module.
"""

from __future__ import annotations

from pathlib import Path

import click

from ._library_audit import library_audit_files, library_dedupe
from ._library_db import (
    library_db,
    library_db_audit,
    library_db_build,
    library_db_list,
    library_db_lookup,
)
from ._library_export import (
    _bibtex_escape,
    _export_bibtex,
    _export_flat_pdfs,
    _export_tarball,
    _metadata_to_bibtex,
    _project_papers,
    _resolve_export_dir,
    library_export,
)
from ._library_layout import (
    _do_dematerialize,
    _do_link_project_tree,
    _do_materialize,
    _library_dematerialize_options,
    _library_link_options,
    _library_materialize_options,
    library_bind,
    library_dematerialize,
    library_link_project_tree,
    library_materialize,
)
from ._library_list import _summarize_projects, library_list
from ._library_open_urls import _gather_project_papers, library_open_urls
from ._library_refresh import (
    _load_project_metadata,
    _project_metadata_path,
    _save_project_metadata,
    library_refresh,
)
from ._library_shared import default_library_root as _default_library_root
from ._library_sync import library_sync
from ._library_zotero import (
    library_zotero,
    library_zotero_diff,
    library_zotero_export,
    library_zotero_import,
)
from ._scaffolding import (
    CONTEXT_SETTINGS,
    _CategorizedGroup,
    spec_group_kwargs,
)

try:  # SpecGroup is the spec-built base (audit §4b); before it existed,
    # the sectioned plain-click base below was the fallback.
    from scitex_dev.ecosystem import SpecGroup as _SpecGroupBase
except ImportError:  # pragma: no cover — old scitex-dev without help_spec
    _SpecGroupBase = _CategorizedGroup  # type: ignore[assignment]

__all__ = [
    "library",
    "library_db",
    "library_db_audit",
    "library_db_build",
    "library_db_list",
    "library_db_lookup",
]

# Names defined here before the split, re-exported so every existing
# ``from scitex_scholar._cli.library import <name>`` keeps working.
_REEXPORTED = (
    _bibtex_escape,
    _do_dematerialize,
    _do_link_project_tree,
    _do_materialize,
    _export_bibtex,
    _export_flat_pdfs,
    _export_tarball,
    _gather_project_papers,
    _library_dematerialize_options,
    _library_link_options,
    _library_materialize_options,
    _load_project_metadata,
    _metadata_to_bibtex,
    _project_metadata_path,
    _project_papers,
    _resolve_export_dir,
    _save_project_metadata,
    _summarize_projects,
    library_zotero_diff,
    library_zotero_export,
    library_zotero_import,
)

# ---------------------------------------------------------------------------
# Group: library
# ---------------------------------------------------------------------------


class _LibraryGroup(_SpecGroupBase):  # type: ignore[valid-type, misc]
    # Spec-built help (audit §4b) rides on the SpecGroup base; the sections
    # below feed it as COMMAND_CATEGORIES (SECTIONS is the same content in
    # the legacy shape, kept so the pre-SpecGroup fallback still sections).
    # The get_command() shorthand override is untouched — project-name
    # dispatch is runtime behavior, not help text.
    COMMAND_CATEGORIES = (
        ("Daily", ("list", "open-urls", "refresh")),
        ("Layout", ("bind", "link-project-tree", "materialize", "dematerialize")),
        ("Share", ("sync", "export", "zotero")),
        ("Database", ("db", "audit-files", "dedupe")),
    )
    SECTIONS = [
        ("Daily", ["list", "open-urls", "refresh"]),
        ("Layout", ["bind", "link-project-tree", "materialize", "dematerialize"]),
        ("Share", ["sync", "export", "zotero"]),
        ("Database", ["db", "audit-files", "dedupe"]),
    ]

    def get_command(self, ctx, name):
        # Real subcommands win.
        cmd = super().get_command(ctx, name)
        if cmd is not None:
            return cmd

        # Fall through: if `name` is an existing project under the home
        # library, treat `library <name> <project-root>` as a shorthand
        # for `library bind <name> <project-root>`.
        try:
            home_root = _default_library_root()
            home_proj = home_root / name
        except Exception:
            return None
        if not (home_proj.exists() or home_proj.is_symlink()):
            return None
        return _make_shorthand_bind(name)


def _make_shorthand_bind(project_name: str):
    """Build an ad-hoc Click command for `library <project> <project-root>`.

    Just delegates to the canonical `library_bind` so behavior, flags, and
    error handling stay in one place.
    """

    @click.command(
        name=project_name,
        short_help=f"Bind '{project_name}' into <project-root> (alias for "
        f"`library bind {project_name} ...`).",
    )
    @click.argument("project_dir", type=click.Path(file_okay=False, path_type=Path))
    @click.option(
        "--unbind",
        is_flag=True,
        help="Reverse: move the project tree back into home.",
    )
    @click.option("--dry-run", is_flag=True)
    @click.option("--yes", "-y", is_flag=True)
    @click.pass_context
    def _shorthand(ctx, project_dir, unbind, dry_run, yes):
        ctx.invoke(
            library_bind,
            project=project_name,
            project_dir=project_dir,
            unbind=unbind,
            dry_run=dry_run,
            yes=yes,
        )

    return _shorthand


@click.group(
    **spec_group_kwargs(
        "Library-tree management.",
        description=(
            "Common workflow: `list` shows what's in the library, "
            "`open-urls` opens paper URLs in a browser, `refresh` "
            "reconciles and regenerates symlinks.",
        ),
        cls=_LibraryGroup,
    ),
    context_settings=CONTEXT_SETTINGS,
)
def library() -> None:
    """Library-tree management.

    \b
    Common workflow:
      list       — see what's in the library
      open-urls  — open paper URLs in a browser (--watch auto-imports PDFs)
      refresh    — reconcile + regenerate symlinks (+ optional rsync)
    """


# ---------------------------------------------------------------------------
# Subcommand registration — order is the pre-split definition order.
#
# `library db` lives in `_library_db.py`; the five db names are re-exported
# here because `_cli_main.py` and `_cli/aliases.py` import them from this
# module by name to keep the deprecated top-level `db` aliases dispatching to
# a single implementation.
# ---------------------------------------------------------------------------

for _cmd in (
    library_link_project_tree,
    library_materialize,
    library_dematerialize,
    library_db,
    library_zotero,
    library_audit_files,
    library_refresh,
    library_export,
    library_bind,
    library_sync,
    library_open_urls,
    library_list,
    library_dedupe,
):
    library.add_command(_cmd)
del _cmd
