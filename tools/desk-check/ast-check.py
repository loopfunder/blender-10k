#!/usr/bin/env python3
"""
Static Python AST lint for blender-10k contributor build.py scripts.
Runs purely on syntax trees (zero execution).

Allowed imports ONLY: bpy, bmesh, mathutils, math
Blocks forbidden builtins, dunder escapes, bpy aliasing/from-imports,
and Blender file/script I/O operators. Requires top-level `def build():`.
"""

import ast
import json
import sys
from pathlib import Path

ALLOWED_IMPORTS = {
    "bpy",
    "bmesh",
    "mathutils",
    "math",
}

FORBIDDEN_CALL_NAMES = {
    "open",
    "eval",
    "exec",
    "compile",
    "__import__",
    "getattr",
    "setattr",
    "delattr",
    "globals",
    "locals",
    "vars",
    "dir",
    "breakpoint",
    "input",
    "memoryview",
    "help",
}

FORBIDDEN_BPY_PREFIXES = (
    "bpy.ops.wm.",
    "bpy.ops.export_scene.",
    "bpy.ops.import_scene.",
    "bpy.ops.script.",
    "bpy.ops.file.",
    "bpy.data.images.load",
    "bpy.data.libraries.",
    "bpy.path.",
    "bpy.utils.execfile",
)

FORBIDDEN_ATTR_NAMES = {
    "wm",
    "script",
    "file",
    "export_scene",
    "import_scene",
    "export_mesh",
    "import_mesh",
    "export_anim",
    "render",
    "preferences",
    "save",
    "save_render",
    "save_mainfile",
    "save_as_mainfile",
    "open_mainfile",
    "read_factory_settings",
    "read_homefile",
    "pack",
    "unpack",
    "execfile",
    "load",
    "load_scripts",
    "filepath",
    "filepath_raw",
    "path",
    "libraries",
    "app",
}

FORBIDDEN_BARE_BPY_REFS = {"bpy.ops", "bpy.data"}

SAFE_DUNDERS = {"__name__"}


def dotted_attr(node: ast.AST) -> str:
    parts = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return ".".join(reversed(parts))
    return ""


def check_source(source: str, filename: str = "build.py") -> dict:
    errors = []
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as exc:
        return {"ok": False, "errors": [f"SyntaxError at line {exc.lineno}: {exc.msg}"]}

    parents = {
        child: parent
        for parent in ast.walk(tree)
        for child in ast.iter_child_nodes(parent)
    }

    build_fns = [
        stmt for stmt in tree.body
        if isinstance(stmt, ast.FunctionDef) and stmt.name == "build"
    ]
    for fn in build_fns:
        req_pos = len(fn.args.posonlyargs) + len(fn.args.args) - len(fn.args.defaults)
        req_kw = sum(1 for d in fn.args.kw_defaults if d is None)
        if req_pos > 0 or req_kw > 0:
            errors.append(
                f"Line {fn.lineno}: `def build()` must accept 0 required arguments "
                f"(found {req_pos} required positional and {req_kw} required keyword-only)"
            )

    for node in ast.walk(tree):
        parent = parents.get(node)
        # 1. Import allowlist
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in ALLOWED_IMPORTS:
                    errors.append(f"Line {node.lineno}: forbidden import '{alias.name}'")
                elif alias.name == "bpy" and alias.asname is not None:
                    errors.append(
                        f"Line {node.lineno}: aliasing 'bpy' as '{alias.asname}' is forbidden"
                    )
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                errors.append(f"Line {node.lineno}: relative imports are forbidden")
            mod = node.module or ""
            if mod == "bpy":
                errors.append(
                    f"Line {node.lineno}: 'from bpy import ...' is forbidden; use 'import bpy'"
                )
            elif mod not in ALLOWED_IMPORTS:
                errors.append(f"Line {node.lineno}: forbidden from-import '{mod}'")

        # 2. Forbidden direct builtin names, dunder identifier escapes, and bare bpy aliasing
        elif isinstance(node, ast.Name):
            if node.id in FORBIDDEN_CALL_NAMES:
                errors.append(f"Line {node.lineno}: forbidden builtin/identifier '{node.id}'")
            elif node.id.startswith("__") and node.id.endswith("__") and node.id not in SAFE_DUNDERS:
                errors.append(f"Line {node.lineno}: forbidden dunder identifier '{node.id}'")
            elif node.id == "bpy" and not (isinstance(parent, ast.Attribute) and parent.value is node):
                errors.append(
                    f"Line {node.lineno}: aliasing or passing bare 'bpy' is forbidden"
                )

        # 3. Forbidden dunder attributes, unsafe receiver attributes, and bpy file/script I/O
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") and node.attr.endswith("__"):
                errors.append(f"Line {node.lineno}: forbidden dunder attribute '.{node.attr}'")
            if node.attr in FORBIDDEN_ATTR_NAMES:
                errors.append(f"Line {node.lineno}: forbidden attribute '.{node.attr}'")
            full = dotted_attr(node)
            if full in FORBIDDEN_BARE_BPY_REFS and not (isinstance(parent, ast.Attribute) and parent.value is node):
                errors.append(
                    f"Line {node.lineno}: aliasing or passing '{full}' directly is forbidden"
                )
            for bad in FORBIDDEN_BPY_PREFIXES:
                if full == bad.rstrip(".") or full.startswith(bad):
                    errors.append(f"Line {node.lineno}: forbidden Blender I/O attribute '{full}'")

        # 4. Forbidden 3-arg type() dynamic class creation
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "type" and len(node.args) > 1:
                errors.append(f"Line {node.lineno}: dynamic 3-argument type() is forbidden")

    if not build_fns:
        errors.append("Missing required top-level function `def build():`")

    return {"ok": len(errors) == 0, "errors": errors}


def main():
    if len(sys.argv) != 2:
        print(json.dumps({"ok": False, "errors": ["Usage: ast-check.py <path/to/build.py>"]}))
        sys.exit(2)
    path = Path(sys.argv[1])
    if not path.is_file():
        print(json.dumps({"ok": False, "errors": [f"File not found: {path}"]}))
        sys.exit(1)
    result = check_source(path.read_text(encoding="utf-8"), filename=path.name)
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
