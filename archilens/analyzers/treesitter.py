"""
Tree-sitter AST-based code extraction for accurate, language-aware parsing.

Used as the primary extraction backend in dependencies.py, falling back
to regex patterns for languages without a tree-sitter grammar or when the
tree-sitter packages are not installed.

Supports tree-sitter >= 0.24 (QueryCursor-based API).
Supported languages: Python, JavaScript, TypeScript, Java, Go, Kotlin.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Grammar registry — lazy-loaded per language
# ---------------------------------------------------------------------------

_LANGUAGES: dict[str, Any] = {}  # language_name -> Language object
_PARSERS: dict[str, Any] = {}  # language_name -> Parser object
_FALLBACK_WARNED: set[str] = set()  # languages already warned about


def _get_lang_parser(language: str) -> tuple[Any, Any] | None:
    """Return (Language, Parser) for *language*, or None if unavailable."""
    if language in _PARSERS:
        return _LANGUAGES[language], _PARSERS[language]

    try:
        from tree_sitter import Language, Parser

        lang_obj: Any

        if language == "python":
            import tree_sitter_python as _py

            lang_obj = Language(_py.language())

        elif language == "javascript":
            import tree_sitter_javascript as _js

            lang_obj = Language(_js.language())

        elif language == "typescript":
            import tree_sitter_typescript as _ts

            fn = getattr(_ts, "language_typescript", None) or getattr(_ts, "language", None)
            if fn is None:
                return None
            lang_obj = Language(fn())

        elif language == "java":
            import tree_sitter_java as _java

            lang_obj = Language(_java.language())

        elif language == "kotlin":
            import tree_sitter_kotlin as _kotlin

            lang_obj = Language(_kotlin.language())

        elif language == "go":
            import tree_sitter_go as _go

            lang_obj = Language(_go.language())

        else:
            return None

        parser = Parser(lang_obj)
        _LANGUAGES[language] = lang_obj
        _PARSERS[language] = parser
        return lang_obj, parser

    except (ImportError, AttributeError, Exception) as exc:
        if language not in _FALLBACK_WARNED:
            _FALLBACK_WARNED.add(language)
            logger.warning(
                "tree-sitter grammar for '%s' unavailable (%s) — falling back to regex. "
                "For better accuracy install: pip install tree-sitter-%s",
                language,
                exc,
                language,
            )
        return None


# ---------------------------------------------------------------------------
# Query strings per language
# ---------------------------------------------------------------------------

# We capture the full import statement node and post-process its text with
# the existing IMPORT_PATTERNS regex — this lets tree-sitter filter out false
# positives (imports inside strings / block comments) while keeping regex for
# the actual path extraction.

_IMPORT_QUERIES: dict[str, str] = {
    "python": """
        [ (import_statement) @stmt
          (import_from_statement) @stmt ]
    """,
    "javascript": """
        [ (import_statement) @stmt
          (export_statement source: (string)) @stmt
          (call_expression
            function: (identifier) @_fn
            (#eq? @_fn "require")) @stmt
          (call_expression function: (import)) @stmt ]
    """,
    "typescript": """
        [ (import_statement) @stmt
          (export_statement source: (string)) @stmt
          (call_expression
            function: (identifier) @_fn
            (#eq? @_fn "require")) @stmt
          (call_expression function: (import)) @stmt ]
    """,
    "java": """
        (import_declaration) @stmt
    """,
    "kotlin": """
        (import) @stmt
    """,
    "go": """
        [ (import_declaration) @stmt
          (import_spec) @stmt ]
    """,
}

_CLASS_QUERIES: dict[str, str] = {
    "python": """
        (class_definition name: (identifier) @class_name)
    """,
    "javascript": """
        (class_declaration name: (identifier) @class_name)
    """,
    "typescript": """
        [ (class_declaration name: (type_identifier) @class_name)
          (interface_declaration name: (type_identifier) @class_name) ]
    """,
    "java": """
        [ (class_declaration name: (identifier) @class_name)
          (interface_declaration name: (identifier) @class_name)
          (enum_declaration name: (identifier) @class_name) ]
    """,
    # In the Kotlin grammar an interface is a class_declaration too (its keyword
    # child is "interface"), and a named singleton is an object_declaration.
    "kotlin": """
        [ (class_declaration name: (identifier) @class_name)
          (object_declaration name: (identifier) @class_name) ]
    """,
    "go": """
        (type_declaration (type_spec name: (type_identifier) @class_name))
    """,
}

_FUNCTION_QUERIES: dict[str, str] = {
    "python": """
        (function_definition name: (identifier) @func_name)
    """,
    # `const f = () => {}` and `exports.f = function () {}` declare a function as much as
    # `function f() {}` does; modern and CommonJS code is mostly written that way.
    "javascript": """
        [ (function_declaration name: (identifier) @func_name)
          (generator_function_declaration name: (identifier) @func_name)
          (variable_declarator
            name: (identifier) @func_name
            value: [(arrow_function) (function_expression)])
          (assignment_expression
            left: (member_expression property: (property_identifier) @func_name)
            right: [(arrow_function) (function_expression)])
          (method_definition name: (property_identifier) @func_name) ]
    """,
    "typescript": """
        [ (function_declaration name: (identifier) @func_name)
          (generator_function_declaration name: (identifier) @func_name)
          (variable_declarator
            name: (identifier) @func_name
            value: [(arrow_function) (function_expression)])
          (assignment_expression
            left: (member_expression property: (property_identifier) @func_name)
            right: [(arrow_function) (function_expression)])
          (method_definition name: (property_identifier) @func_name)
          (method_signature name: (property_identifier) @func_name) ]
    """,
    "java": """
        (method_declaration name: (identifier) @func_name)
    """,
    "kotlin": """
        (function_declaration name: (identifier) @func_name)
    """,
    "go": """
        [ (function_declaration name: (identifier) @func_name)
          (method_declaration name: (field_identifier) @func_name) ]
    """,
}

# Python-specific: extract base class names alongside the class name
_PYTHON_BASES_QUERY = """
    (class_definition
      name: (identifier) @class_name
      superclasses: (argument_list (identifier) @base))
"""

# Kotlin-specific: supertypes sit in delegation specifiers (`class A : B(), C`).
# Capture the whole user_type: it may be qualified (com.acme.Base) or generic
# (Base<String>), and the simple name is taken from it in code.
_KOTLIN_BASES_QUERY = """
    (class_declaration
      name: (identifier) @class_name
      (delegation_specifiers
        (delegation_specifier
          [ (constructor_invocation (user_type) @base)
            (user_type) @base
            (explicit_delegation (user_type) @base) ])))
"""


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass
class TSImport:
    path: str
    is_relative: bool = False


@dataclass
class TSClass:
    name: str
    line: int
    bases: list[str] = field(default_factory=list)


@dataclass
class TSFunction:
    name: str
    line: int
    #: Declared at the top of the file: not a method, and not nested in another function
    top_level: bool = False
    #: Marked private by a keyword (Kotlin's ``private fun``), where a name alone can't say so
    private: bool = False


@dataclass
class TSExtractionResult:
    imports: list[TSImport] = field(default_factory=list)
    classes: list[TSClass] = field(default_factory=list)
    functions: list[TSFunction] = field(default_factory=list)
    used_treesitter: bool = False


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def extract_from_file(
    file_path: Path,
    language: str,
    source: str,
) -> TSExtractionResult:
    """
    Extract imports, classes, and functions using Tree-sitter AST parsing.

    Returns a result with ``used_treesitter=False`` when tree-sitter is
    unavailable for *language*; the caller should then fall back to regex.
    """
    result = TSExtractionResult()
    pair = _get_lang_parser(language)
    if pair is None:
        return result

    lang_obj, parser = pair
    source_bytes = source.encode("utf-8", errors="replace")

    try:
        tree = parser.parse(source_bytes)
    except Exception as exc:
        logger.debug("Tree-sitter parse error in %s: %s", file_path, exc)
        return result

    result.used_treesitter = True

    # --- Imports -------------------------------------------------------
    import_query_str = _IMPORT_QUERIES.get(language)
    if import_query_str:
        try:
            captures = _query_captures(lang_obj, import_query_str, tree.root_node)
            for node in captures.get("stmt", []):
                text = source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")
                result.imports.extend(_parse_import_text(text, language))
        except Exception as exc:
            logger.debug("Import query failed for %s (%s): %s", file_path, language, exc)

    # --- Classes -------------------------------------------------------
    class_query_str = _CLASS_QUERIES.get(language)
    if class_query_str:
        try:
            captures = _query_captures(lang_obj, class_query_str, tree.root_node)
            seen: set[str] = set()
            for node in captures.get("class_name", []):
                name = _node_text(node, source_bytes)
                if name and name not in seen:
                    seen.add(name)
                    result.classes.append(TSClass(name=name, line=node.start_point[0] + 1))
        except Exception as exc:
            logger.debug("Class query failed for %s (%s): %s", file_path, language, exc)

    # Python: enrich with superclass names
    if language == "python" and result.classes:
        try:
            bases_map: dict[str, list[str]] = {}
            for _, cap_dict in _query_matches(lang_obj, _PYTHON_BASES_QUERY, tree.root_node):
                cn_nodes = cap_dict.get("class_name", [])
                base_nodes = cap_dict.get("base", [])
                if cn_nodes:
                    cn = _node_text(cn_nodes[0], source_bytes)
                    bases = [_node_text(b, source_bytes) for b in base_nodes]
                    bases_map.setdefault(cn, []).extend(bases)
            for cls in result.classes:
                if cls.name in bases_map:
                    cls.bases = list(dict.fromkeys(bases_map[cls.name]))
        except Exception as exc:
            logger.debug("Base class query failed for %s: %s", file_path, exc)

    # Kotlin: enrich with supertype names from the delegation specifiers
    if language == "kotlin" and result.classes:
        try:
            bases_map = {}
            for _, cap_dict in _query_matches(lang_obj, _KOTLIN_BASES_QUERY, tree.root_node):
                cn_nodes = cap_dict.get("class_name", [])
                base_nodes = cap_dict.get("base", [])
                if cn_nodes:
                    cn = _node_text(cn_nodes[0], source_bytes)
                    # "com.acme.Base<String>" names the class Base
                    bases = [_node_text(b, source_bytes).split("<")[0].rsplit(".", 1)[-1] for b in base_nodes]
                    bases_map.setdefault(cn, []).extend(b for b in bases if b)
            for cls in result.classes:
                if cls.name in bases_map:
                    cls.bases = list(dict.fromkeys(bases_map[cls.name]))
        except Exception as exc:
            logger.debug("Base class query failed for %s: %s", file_path, exc)

    # --- Functions -----------------------------------------------------
    func_query_str = _FUNCTION_QUERIES.get(language)
    if func_query_str:
        try:
            captures = _query_captures(lang_obj, func_query_str, tree.root_node)
            seen_fn: set[tuple[str, int]] = set()
            for node in captures.get("func_name", []):
                name = _node_text(node, source_bytes)
                if not name:
                    continue
                # Skip dunder methods
                if name.startswith("__") and name.endswith("__"):
                    continue
                if name == "exports":  # `module.exports = function () {}` names nothing
                    continue
                line = node.start_point[0] + 1
                key = (name, line)
                if key not in seen_fn:
                    seen_fn.add(key)
                    result.functions.append(
                        TSFunction(
                            name=name,
                            line=line,
                            top_level=_is_top_level(node),
                            private=_is_private(node, source_bytes),
                        )
                    )
        except Exception as exc:
            logger.debug("Function query failed for %s (%s): %s", file_path, language, exc)

    return result


# ---------------------------------------------------------------------------
# Query execution helpers — tree-sitter >= 0.24 (QueryCursor API)
# ---------------------------------------------------------------------------


_QUERIES: dict[tuple[int, str], Any] = {}  # (id(Language), query text) -> compiled Query


def _compiled_query(query_cls: Any, lang_obj: Any, query_str: str) -> Any:
    """Compile each query once per language; compiling is far costlier than running it."""
    key = (id(lang_obj), query_str)  # Language objects live for the process in _LANGUAGES
    if key not in _QUERIES:
        _QUERIES[key] = query_cls(lang_obj, query_str)
    return _QUERIES[key]


def _query_captures(lang_obj: Any, query_str: str, node: Any) -> dict[str, list[Any]]:
    """
    Execute a query and return captures as ``dict[capture_name, list[Node]]``.

    Uses the tree-sitter 0.24+ ``Query`` + ``QueryCursor`` API.
    Falls back to the deprecated ``Language.query().captures()`` for older builds.
    """
    try:
        from tree_sitter import Query, QueryCursor

        cursor = QueryCursor(_compiled_query(Query, lang_obj, query_str))
        result = cursor.captures(node)
        if isinstance(result, dict):
            return result
        # Older list-of-tuples shape
        out: dict[str, list[Any]] = {}
        for n, name in result:
            out.setdefault(name, []).append(n)
        return out
    except Exception:
        pass

    # Last-resort: deprecated lang.query() path
    try:
        q = lang_obj.query(query_str)
        raw = q.captures(node)
        if isinstance(raw, dict):
            return raw
        out = {}
        for n, name in raw:
            out.setdefault(name, []).append(n)
        return out
    except Exception:
        return {}


def _query_matches(
    lang_obj: Any,
    query_str: str,
    node: Any,
) -> list[tuple[int, dict[str, list[Any]]]]:
    """
    Execute a query and return matches as a list of (pattern_idx, capture_dict).
    """
    try:
        from tree_sitter import Query, QueryCursor

        cursor = QueryCursor(_compiled_query(Query, lang_obj, query_str))
        raw = cursor.matches(node)
        out = []
        for item in raw:
            if isinstance(item, tuple) and len(item) == 2:
                idx, caps = item
                if isinstance(caps, dict):
                    normalised = {k: (v if isinstance(v, list) else [v]) for k, v in caps.items()}
                    out.append((idx, normalised))
        return out
    except Exception:
        return []


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


#: Node types a function can be declared inside without being a function of the file itself.
_ENCLOSING_SCOPES = frozenset(
    {
        # Python
        "function_definition",
        "class_definition",
        "lambda",
        # JavaScript / TypeScript
        "function_declaration",
        "generator_function_declaration",
        "function_expression",
        "generator_function",
        "arrow_function",
        "method_definition",
        "class_declaration",
        "class",
        "abstract_class_declaration",
        "interface_declaration",
        "object",
        "object_type",
        # Go: a method has a receiver, so it belongs to a type
        "method_declaration",
        # Java has no functions outside a class
        "class_body",
        "interface_body",
        "enum_body",
    }
)


def _is_top_level(name_node: Any) -> bool:
    """True when the function named by *name_node* is declared at the top of its file."""
    definition = name_node.parent
    if definition is None or definition.type in ("method_definition", "method_signature", "method_declaration"):
        return False
    if definition.type == "member_expression":  # `exports.f = function () {}`
        definition = definition.parent
    node = definition.parent if definition is not None else None
    while node is not None:
        if node.type in _ENCLOSING_SCOPES:
            return False
        node = node.parent
    return True


def _is_private(name_node: Any, source_bytes: bytes) -> bool:
    """True when the declaration named by *name_node* carries a ``private`` visibility modifier (Kotlin)."""
    definition = name_node.parent
    if definition is None:
        return False
    for child in definition.children:
        if child.type == "modifiers":
            return any(
                m.type == "visibility_modifier" and _node_text(m, source_bytes) == "private" for m in child.children
            )
    return False


def _node_text(node: Any, source_bytes: bytes) -> str:
    """Decode the source span covered by *node*."""
    try:
        return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace").strip()
    except Exception:
        return ""


# Reuse the same pattern set as dependencies.py applied to tree-sitter-captured
# import statement text (avoids false positives from comments / strings).

#: ``import('./views/Home.vue')``: how Vue Router and React lazy routes, and code loading an
#: optional package, name a module. A bundler comment may come before the path
#: (``import(/* webpackChunkName: "home" */ './Home.vue')``). A template literal is skipped:
#: its path isn't known until run time. ``obj.import('x')`` is a method, not an import.
#: The comment part is written so that it can match a run of comments in one way only: with
#: `(?:/\*.*?\*/\s*)*`, a line of 40 empty comments and no path took hours to reject.
DYNAMIC_IMPORT = re.compile(r"""(?<![\w$.])import\s*\(\s*(?:/\*[^*]*\*+(?:[^/*][^*]*\*+)*/\s*)*['"]([^'"]+)['"]""")
_IMPORT_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    "python": [
        # "import a.b" is handled by _python_import_names (it may list several modules)
        re.compile(r"^\s*from\s+([\w.]+)\s+import", re.MULTILINE),
        re.compile(r"^\s*from\s+(\.+[\w.]*)\s+import", re.MULTILINE),
    ],
    "javascript": [
        re.compile(r"""from\s+['"]([^'"]+)['"]"""),
        re.compile(r"""require\s*\(\s*['"]([^'"]+)['"]\s*\)"""),
        re.compile(r"""^\s*import\s+['"]([^'"]+)['"]""", re.MULTILINE),  # side-effect import
        DYNAMIC_IMPORT,
    ],
    "typescript": [
        re.compile(r"""from\s+['"]([^'"]+)['"]"""),
        re.compile(r"""require\s*\(\s*['"]([^'"]+)['"]\s*\)"""),
        re.compile(r"""^\s*import\s+['"]([^'"]+)['"]""", re.MULTILINE),  # side-effect import
        DYNAMIC_IMPORT,
    ],
    "java": [
        # "import static a.b.C.m;" and "import a.b.*;" both name a class or package
        re.compile(r"import\s+(?:static\s+)?([\w.]+(?:\.\*)?)\s*;"),
    ],
    "kotlin": [
        # Kotlin imports have no semicolon and may end in ".*" or carry an
        # "as Alias" suffix; both name the imported class or package either way
        re.compile(r"import\s+([\w]+(?:\.[\w]+)*(?:\.\*)?)"),
    ],
    "go": [
        re.compile(r'"([\w./\-]+)"'),
    ],
}


def _parse_import_text(text: str, language: str) -> list[TSImport]:
    """Extract import paths from a single import statement's source text."""
    patterns = _IMPORT_PATTERNS.get(language, [])
    found: list[str] = []
    for pat in patterns:
        found.extend(m.group(1).strip() for m in pat.finditer(text))
    if language == "python":
        found.extend(_python_import_names(text))
    results: list[TSImport] = []
    seen: set[str] = set()
    for path in found:
        if path and path not in seen:
            seen.add(path)
            results.append(TSImport(path=path, is_relative=path.startswith(".")))
    return results


def _python_import_names(text: str) -> list[str]:
    """Module names from ``import a.b, c as d`` (not ``from ... import``)."""
    match = re.match(r"\s*import\s+(.+)", text, re.DOTALL)
    if not match:
        return []
    names = []
    for part in match.group(1).replace("\\\n", " ").split(","):  # join backslash continuations
        name = part.strip().split()[0] if part.strip() else ""
        if re.fullmatch(r"[\w.]+", name):
            names.append(name)
    return names
