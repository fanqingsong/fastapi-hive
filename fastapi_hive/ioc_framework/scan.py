import importlib
import os
import pkgutil
import sys
from collections.abc import Sequence
from pathlib import Path

from fastapi_hive.ioc_framework.decorators import collect_hooks


def iter_child_packages(package_path: str) -> list[str]:
    """Return sorted child directory names that are importable packages."""
    names = []
    for name in os.listdir(package_path):
        if name.startswith(".") or name == "__pycache__":
            continue
        child = os.path.join(package_path, name)
        if os.path.isdir(child) and os.path.isfile(os.path.join(child, "__init__.py")):
            names.append(name)
    names.sort()
    return names


def filesystem_path_to_module(path: str) -> str:
    """Convert a filesystem package path into a dotted import name.

    Absolute paths, relative paths, and platform separators are accepted.
    The shortest relative path from ``sys.path`` or the working directory wins.
    """
    resolved = Path(path).resolve()
    best = None
    search = [Path.cwd(), *[Path(entry or os.getcwd()) for entry in sys.path]]
    for base in search:
        try:
            relative = resolved.relative_to(base.resolve())
        except (ValueError, OSError):
            continue
        if best is None or len(relative.parts) < len(best.parts):
            best = relative
    if best is None or not best.parts:
        text = str(path).replace("\\", "/")
        if text.startswith("./"):
            text = text[2:]
        module = text.replace("/", ".").strip(".")
        if not module:
            raise ImportError(f"Cannot convert package path {path!r} to a module name")
        return module
    return ".".join(best.parts)


def import_package_tree(package_name: str) -> list:
    root = importlib.import_module(package_name)
    modules = [root]
    paths = getattr(root, "__path__", None)
    if paths is None:
        return modules
    for module_info in pkgutil.walk_packages(paths, root.__name__ + "."):
        leaf = module_info.name.rsplit(".", 1)[-1]
        if leaf == "__pycache__":
            continue
        modules.append(importlib.import_module(module_info.name))
    return modules


def collect_root_hooks(imported_modules: Sequence, *, role: str) -> list[type]:
    if not imported_modules:
        return []
    root_name = imported_modules[0].__name__
    hooks = []
    misplaced = []
    seen = set()
    for module in imported_modules:
        for cls in collect_hooks(module, role=role):
            if cls in seen:
                continue
            seen.add(cls)
            if cls.__module__ != root_name:
                misplaced.append(cls)
            else:
                hooks.append(cls)
    if misplaced:
        names = ", ".join(f"{cls.__module__}.{cls.__name__}" for cls in misplaced)
        raise TypeError(
            f"@{role} classes must be defined in the {role} package root "
            f"{root_name!r}, not in submodules: {names}"
        )
    return hooks
