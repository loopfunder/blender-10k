#!/usr/bin/env python3
"""
Static Python AST lint for blender-10k contributor build.py scripts.
Runs purely on syntax trees (zero execution).

Allowed imports ONLY: bpy, bmesh, mathutils, math
Enforces a strict bpy.* attribute allowlist, blocks forbidden builtins,
dunder escapes, bpy aliasing/from-imports, .format/.format_map calls,
and file/script I/O keyword arguments and attributes.
Requires top-level `def build():`.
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
    "bytearray",
    "help",
    "object",
    "type",
}

ALLOWED_BPY_INTERMEDIATE = {
    "bpy.context",
    "bpy.context.scene",
    "bpy.context.scene.collection",
    "bpy.context.view_layer",
    "bpy.context.collection",
    "bpy.data",
    "bpy.data.images",
}

ALLOWED_BPY_TERMINAL = {
    "bpy.context.scene.objects",
    "bpy.context.scene.collection.objects",
    "bpy.context.scene.collection.objects.link",
    "bpy.context.scene.collection.objects.unlink",
    "bpy.context.scene.collection.children",
    "bpy.context.scene.collection.children.link",
    "bpy.context.scene.collection.children.unlink",
    "bpy.context.collection.objects",
    "bpy.context.collection.objects.link",
    "bpy.context.collection.objects.unlink",
    "bpy.context.collection.children",
    "bpy.context.collection.children.link",
    "bpy.context.collection.children.unlink",
    "bpy.context.view_layer.update",
    "bpy.data.images.new",
    "bpy.data.materials",
    "bpy.data.materials.new",
    "bpy.data.materials.get",
    "bpy.data.materials.remove",
    "bpy.data.meshes",
    "bpy.data.meshes.new",
    "bpy.data.meshes.get",
    "bpy.data.meshes.remove",
    "bpy.data.objects",
    "bpy.data.objects.new",
    "bpy.data.objects.get",
    "bpy.data.objects.remove",
    "bpy.data.collections",
    "bpy.data.collections.new",
    "bpy.data.collections.get",
    "bpy.data.collections.remove",
}

FORBIDDEN_KEYWORD_NAMES = {
    "filepath",
    "filepath_raw",
    "directory",
    "filename",
    "files",
}

FORBIDDEN_ATTR_NAMES = {
    "wm",
    "script",
    "file",
    "export_scene",
    "import_scene",
    "export_mesh",
    "import_mesh",
    "export_anim",
    "import_anim",
    "export_curve",
    "import_curve",
    "usd_export",
    "usd_import",
    "render",
    "preferences",
    "save",
    "save_as",
    "save_all",
    "save_render",
    "save_mainfile",
    "save_as_mainfile",
    "open",
    "open_mainfile",
    "read_factory_settings",
    "read_homefile",
    "pack",
    "unpack",
    "execfile",
    "load",
    "load_scripts",
    "reload",
    "filepath",
    "filepath_raw",
    "path",
    "libraries",
    "app",
    "utils",
    "texts",
    "text",
    "fonts",
    "sounds",
    "movieclips",
    "masks",
    "cachefile",
    "cache_files",
    "from_string",
    "as_string",
    "run_script",
    "temp_override",
    "screenshot",
    "window_manager",
    "extensions",
    "script_paths",
    "driver_add",
    "driver_remove",
    "keyframe_insert",
    "keyframe_delete",
    "handlers",
    "format",
    "format_map",
    "id_data",
    "bl_rna",
    "rna_type",
    "path_resolve",
    "bl_system_properties_get",
    "evaluated_get",
    "original",
    "sequence_editor",
    "sequence_editor_create",
    "strips",
    "sequences",
    "new_image",
    "new_sound",
    "new_movie",
    "new_scene",
    "compositing_node_group",
    "compositor_effects",
    "filepath_from_user",
    "world",
    "camera",
    "library",
    "override_library",
    "users_scene",
    "users_collection",
    "cell_contents",
    "with_traceback",
    "add_note",
    "mro",
}

FORBIDDEN_ATTR_PREFIXES = (
    "_",
    "gi_",
    "cr_",
    "ag_",
    "f_",
    "tb_",
    "co_",
    "func_",
    "im_",
)

DISALLOWED_GENERATOR_COROUTINE_NODES = (
    ast.Yield,
    ast.YieldFrom,
    ast.Await,
    ast.AsyncFunctionDef,
    ast.AsyncFor,
    ast.AsyncWith,
)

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
        # 0. Disallowed generator/coroutine constructs
        if isinstance(node, DISALLOWED_GENERATOR_COROUTINE_NODES):
            errors.append(
                f"Line {node.lineno}: generator/coroutine syntax '{type(node).__name__}' is forbidden"
            )
            continue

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
            if mod == "bpy" or mod.startswith("bpy."):
                errors.append(
                    f"Line {node.lineno}: 'from {mod} import ...' is forbidden; use 'import bpy'"
                )
            elif mod not in ALLOWED_IMPORTS:
                errors.append(f"Line {node.lineno}: forbidden from-import '{mod}'")

        # 2. Forbidden direct builtin names, dunder identifier escapes, and bare bpy aliasing
        elif isinstance(node, ast.Name):
            if node.id in FORBIDDEN_CALL_NAMES:
                errors.append(f"Line {node.lineno}: forbidden builtin/identifier '{node.id}'")
            elif node.id.startswith("__") and node.id not in SAFE_DUNDERS:
                errors.append(f"Line {node.lineno}: forbidden dunder identifier '{node.id}'")
            elif node.id == "bpy" and not (isinstance(parent, ast.Attribute) and parent.value is node):
                errors.append(
                    f"Line {node.lineno}: aliasing or passing bare 'bpy' is forbidden"
                )

        # 3. Forbidden private/dunder/introspection attributes, unsafe receiver attributes, and strict bpy.* allowlist
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith(FORBIDDEN_ATTR_PREFIXES):
                kind = "dunder/private" if node.attr.startswith("_") else "introspection"
                errors.append(f"Line {node.lineno}: forbidden {kind} attribute '.{node.attr}'")
            if node.attr in FORBIDDEN_ATTR_NAMES:
                errors.append(f"Line {node.lineno}: forbidden attribute '.{node.attr}'")
            full = dotted_attr(node)
            if full == "bpy" or full.startswith("bpy."):
                is_chained = isinstance(parent, ast.Attribute) and parent.value is node
                if full in ALLOWED_BPY_TERMINAL:
                    pass
                elif full in ALLOWED_BPY_INTERMEDIATE:
                    if not is_chained:
                        errors.append(
                            f"Line {node.lineno}: aliasing or passing '{full}' directly is forbidden"
                        )
                else:
                    errors.append(
                        f"Line {node.lineno}: disallowed bpy attribute '{full}'"
                    )

        # 4. Forbidden 3-arg type(), .format/.format_map calls, **kwargs unpacking, and file-I/O keyword args
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "type" and len(node.args) > 1:
                errors.append(f"Line {node.lineno}: dynamic 3-argument type() is forbidden")
            if isinstance(node.func, ast.Attribute) and node.func.attr in {"format", "format_map"}:
                errors.append(f"Line {node.lineno}: '.{node.func.attr}()' calls are forbidden")
            for kw in node.keywords:
                if kw.arg is None:
                    errors.append(
                        f"Line {node.lineno}: '**kwargs' keyword unpacking is forbidden"
                    )
                elif kw.arg in FORBIDDEN_KEYWORD_NAMES:
                    errors.append(
                        f"Line {node.lineno}: forbidden keyword argument '{kw.arg}='"
                    )

        # 5. Forbidden attribute access via structural pattern matching (MatchClass.kwd_attrs)
        elif isinstance(node, ast.MatchClass):
            for attr in node.kwd_attrs:
                if attr.startswith(FORBIDDEN_ATTR_PREFIXES):
                    kind = "dunder/private" if attr.startswith("_") else "introspection"
                    errors.append(
                        f"Line {node.lineno}: forbidden {kind} pattern attribute '{attr}'"
                    )
                if attr in FORBIDDEN_ATTR_NAMES:
                    errors.append(
                        f"Line {node.lineno}: forbidden pattern attribute '{attr}'"
                    )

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
