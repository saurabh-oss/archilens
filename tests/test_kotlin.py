"""
Kotlin beyond classes: what is private, and what an import can name.

Kotlin says ``private fun`` where other languages use a leading underscore, and an import
often names a top-level function, extension function, property or type alias, not a class.
"""

from __future__ import annotations

import time
from pathlib import Path

from archilens.analyzers.resolution import _kotlin_declarations
from archilens.analyzers.treesitter import extract_from_file
from archilens.config import ArchiLensConfig
from archilens.engine import analyze_repository
from archilens.models import ArchSnapshot, DiagramLevel, NodeType

BASE = "src/main/kotlin/com/acme"


def _repo(root: Path, files: dict[str, str]) -> Path:
    for rel, body in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(body, encoding="utf-8")
    return root


def _analyze(repo: Path) -> ArchSnapshot:
    return analyze_repository(repo, ArchiLensConfig(), use_ai=False)


def _edges(snap: ArchSnapshot) -> set[tuple[str, str]]:
    return {
        (e.source.removeprefix(f"module:{BASE}/"), e.target.removeprefix(f"module:{BASE}/"))
        for e in snap.edges
        if e.source.startswith("module:") and e.target.startswith("module:")
    }


def _function_files(snap: ArchSnapshot) -> dict[str, list[str]]:
    return {
        n.name: n.members for n in snap.nodes if n.level == DiagramLevel.COMPONENT and n.node_type == NodeType.FUNCTION
    }


# ---------------------------------------------------------------------------
# Visibility
# ---------------------------------------------------------------------------


class TestPrivateFunctions:
    SOURCE = (
        "package com.acme.billing\n\n"
        "private fun helper() = 1\n\n"
        "internal fun shared() = 2\n\n"
        "fun publicFun() = 3\n\n"
        "class Invoice {\n    private fun calc() = 1\n}\n"
    )

    def test_the_parser_reads_the_private_keyword(self):
        result = extract_from_file(Path("Billing.kt"), "kotlin", self.SOURCE)
        assert {fn.name: fn.private for fn in result.functions} == {
            "helper": True, "shared": False, "publicFun": False, "calc": True,
        }

    def test_a_private_fun_is_not_listed_beside_public_ones(self, tmp_path):
        snap = _analyze(_repo(tmp_path, {f"{BASE}/billing/Billing.kt": self.SOURCE}))
        # `internal` is visible to the whole module, so it is part of the file's interface
        assert _function_files(snap) == {"Billing.kt": ["shared", "publicFun"]}

    def test_private_helpers_beside_a_class_are_not_a_second_component(self, tmp_path):
        snap = _analyze(_repo(tmp_path, {
            f"{BASE}/billing/Invoice.kt": "package com.acme.billing\n\nclass Invoice\n\nprivate fun round(x: Int) = x\n",
        }))
        assert _function_files(snap) == {}

    def test_a_file_of_only_private_functions_is_still_a_component(self, tmp_path):
        snap = _analyze(_repo(tmp_path, {
            f"{BASE}/billing/Internals.kt": "package com.acme.billing\n\nprivate fun a() = 1\n\nprivate fun b() = 2\n",
        }))
        assert _function_files(snap) == {"Internals.kt": ["a", "b"]}

    def test_other_languages_still_go_by_their_own_convention(self, tmp_path):
        snap = _analyze(_repo(tmp_path, {"app/util/helpers.py": "def shown():\n    pass\n\ndef _hidden():\n    pass\n"}))
        assert _function_files(snap) == {"helpers.py": ["shown"]}


# ---------------------------------------------------------------------------
# What a Kotlin file declares
# ---------------------------------------------------------------------------


class TestDeclarations:
    def test_types_and_everything_else_an_import_can_name(self):
        types, others = _kotlin_declarations(
            "package com.acme.util\n\n"
            "import com.acme.billing.Invoice\n\n"
            "// class Commented is not a declaration\n"
            "/* nor is\n   class InABlockComment\n*/\n"
            'const val TEXT = "class InAString"\n'
            "data class Money(val cents: Long)\n"
            "sealed interface Result\n"
            "fun interface Action { fun run() }\n"
            "internal object Registry\n"
            "enum class Colour { RED }\n"
            "@JvmInline value class Id(val raw: String)\n"
            "typealias Handler = (String) -> Unit\n"
            "fun formatPrice(cents: Long): String = \"\"\n"
            "suspend fun <T> List<T>.second(): T = this[1]\n"
            "private fun String.shout() = uppercase()\n"
            "val DEFAULT_CURRENCY: String = \"EUR\"\n"
            "var String.lastSeen: Long\n    get() = 0\n    set(value) {}\n"
            "val (a, b) = Pair(1, 2)\n"
            "class Outer {\n    class Nested\n    fun member() = 1\n    val field = 2\n}\n"
        )
        assert types == {"Money", "Result", "Action", "Registry", "Colour", "Id", "Outer"}
        assert others == {"Handler", "formatPrice", "second", "shout", "DEFAULT_CURRENCY", "lastSeen", "TEXT"}

    def test_it_stays_fast_on_a_huge_or_hostile_file(self):
        hostile = ("fun " + "a." * 20_000 + "\n") * 3 + "class " + "x" * 200_000 + "\n" + "val " * 50_000
        start = time.perf_counter()
        _kotlin_declarations(hostile)
        assert time.perf_counter() - start < 1.0


# ---------------------------------------------------------------------------
# Imports that name something other than a class
# ---------------------------------------------------------------------------


class TestImportsOfTopLevelDeclarations:
    def _snap(self, tmp_path: Path, imported: str, util: str) -> ArchSnapshot:
        return _analyze(_repo(tmp_path, {
            f"{BASE}/orders/OrderService.kt": f"package com.acme.orders\n\nimport {imported}\n\nclass OrderService\n",
            f"{BASE}/util/Format.kt": f"package com.acme.util\n\n{util}\n",
        }))

    def test_a_top_level_function(self, tmp_path):
        snap = self._snap(tmp_path, "com.acme.util.formatPrice", "fun formatPrice(cents: Long): String = \"\"")
        assert _edges(snap) == {("orders", "util")}

    def test_an_extension_function_with_an_alias(self, tmp_path):
        snap = self._snap(tmp_path, "com.acme.util.shout as yell", "fun String.shout() = uppercase()")
        assert _edges(snap) == {("orders", "util")}

    def test_a_property_and_a_type_alias(self, tmp_path):
        for imported, util in (
            ("com.acme.util.DEFAULT_CURRENCY", 'const val DEFAULT_CURRENCY = "EUR"'),
            ("com.acme.util.Handler", "typealias Handler = (String) -> Unit"),
        ):
            repo = tmp_path / imported.rsplit(".", 1)[-1]
            assert _edges(self._snap(repo, imported, util)) == {("orders", "util")}, imported

    def test_a_member_of_an_object_still_resolves_to_its_file(self, tmp_path):
        snap = self._snap(tmp_path, "com.acme.util.Registry.lookup", "object Registry {\n    fun lookup() = 1\n}")
        assert _edges(snap) == {("orders", "util")}

    def test_a_class_wins_over_a_function_of_the_same_name(self, tmp_path):
        # Kotlin's factory-function idiom: `fun Money(text: String)` beside `class Money` elsewhere
        snap = _analyze(_repo(tmp_path, {
            f"{BASE}/orders/OrderService.kt": "package com.acme.orders\n\nimport com.acme.money.Money\n\nclass OrderService\n",
            f"{BASE}/money/Money.kt": "package com.acme.money\n\nclass Money\n",
            f"{BASE}/parsing/Parsers.kt": "package com.acme.money\n\nfun Money(text: String) = 1\n",
        }))
        assert _edges(snap) == {("orders", "money")}

    def test_a_comment_cannot_claim_a_class(self, tmp_path):
        # Kotlin does not tie a package to a directory, so a stray "class Invoice" in another
        # directory's comment used to capture the import.
        snap = _analyze(_repo(tmp_path, {
            f"{BASE}/orders/OrderService.kt": "package com.acme.orders\n\nimport com.acme.billing.Invoice\n\nclass OrderService\n",
            f"{BASE}/billing/Invoice.kt": "package com.acme.billing\n\nclass Invoice\n",
            f"{BASE}/zzz/Notes.kt": "package com.acme.billing\n\n// the class Invoice is declared elsewhere\nclass Notes\n",
        }))
        assert _edges(snap) == {("orders", "billing")}

    def test_stdlib_and_third_party_functions_stay_unresolved(self, tmp_path):
        snap = self._snap(tmp_path, "kotlinx.coroutines.launch", "fun formatPrice(cents: Long): String = \"\"")
        assert _edges(snap) == set()

    def test_java_files_are_still_indexed_by_their_package_line(self, tmp_path):
        snap = _analyze(_repo(tmp_path, {
            "src/main/kotlin/com/acme/orders/OrderService.kt": "package com.acme.orders\n\nimport com.acme.legacy.Ledger\n\nclass OrderService\n",
            "src/main/java/com/acme/legacy/Ledger.java": "package com.acme.legacy;\n\npublic class Ledger {\n" + "    // filler\n" * 2000 + "}\n",
        }))
        assert {(e.source, e.target) for e in snap.edges if e.source.startswith("module:")} == {
            ("module:src/main/kotlin/com/acme/orders", "module:src/main/java/com/acme/legacy")
        }
