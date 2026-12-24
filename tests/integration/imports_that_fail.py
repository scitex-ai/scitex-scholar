"""Import every module and name a package's source imports; print what fails.

Usage: ``python imports_that_fail.py SRC/PACKAGE`` prints a JSON object
``{"module[:name]": {"missing": ..., "where": [...]}}``. Imports inside ``try``
count as all others: caught and silent is how a dead one stays unnoticed.
Run it in a process of its own, for it really imports.
"""

import ast
import contextlib
import importlib
import io
import json
import os
import sys
import warnings
from pathlib import Path

#: Calls whose first argument names a module, and a second one a name in it.
CALLS = {"import_module", "try_import_optional", "__import__"}


def _text(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def imports_of(tree, package):
    """Yield ``(module, name or None, line)`` for every import in ``tree``."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, None, node.lineno
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            module = ".".join([*base, *([node.module] if node.module else [])])
            for alias in node.names:
                name = None if alias.name == "*" else alias.name
                yield module, name, node.lineno
        elif isinstance(node, ast.Call) and node.args:
            called = getattr(node.func, "attr", getattr(node.func, "id", None))
            module = _text(node.args[0])
            if called in CALLS and module and not module.startswith("."):
                name = _text(node.args[1]) if len(node.args) > 1 else None
                yield module, name, node.lineno


def missing_part(module, name):
    """The module that does not exist, or ``None``.

    Any other failure (a package that refuses without its own dependency, a
    framework without settings) comes from a module that is there.
    """
    try:
        loaded = importlib.import_module(module)
        if name and not hasattr(loaded, name):
            importlib.import_module(f"{module}.{name}")
    except ModuleNotFoundError as e:
        return e.name or str(e)
    except (Exception, SystemExit):
        return None
    return None


def failing_imports(root):
    root = Path(root).resolve()
    sys.path.insert(0, str(root.parent))
    found = {}
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root.parent)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for module, name, line in imports_of(tree, list(rel.parts[:-1])):
            found.setdefault((module, name), []).append(f"{rel}:{line}")
    failing = {}
    for (module, name), where in sorted(found.items(), key=str):
        missing = missing_part(module, name)
        if missing:
            key = f"{module}:{name}" if name else module
            failing[key] = {"missing": missing, "where": where}
    return failing


def main():
    warnings.simplefilter("ignore")
    out = os.fdopen(os.dup(1), "w")
    with contextlib.redirect_stdout(io.StringIO()):
        failing = failing_imports(sys.argv[1])
    out.write(json.dumps(failing))
    out.flush()
    # A module imported here may have left a thread behind.
    os._exit(0)


if __name__ == "__main__":
    main()
