"""
Security hardening (0.18.3). A repository being analysed, its config and any model output
are untrusted input: each test here is an attack that worked before the fix beside it.
"""

from __future__ import annotations

import contextlib
import os
import re
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from click.testing import CliRunner

import archilens
from archilens.analyzers.diff import compute_diff
from archilens.analyzers.discovery import _is_test_file, discover_files
from archilens.analyzers.embedded import script_source
from archilens.analyzers.git_utils import _extract_tree
from archilens.analyzers.resolution import _GO_MODULE
from archilens.analyzers.treesitter import DYNAMIC_IMPORT
from archilens.cli import main
from archilens.config import ArchiLensConfig, _parse_config
from archilens.generators.diff_report import REPORT_MARKER, _ai_text, format_diff_as_markdown
from archilens.generators.mermaid import _member_text, _sequence_text, escape_label, generate_system_context
from archilens.generators.plantuml import PlantUMLGenerator, _text
from archilens.models import ArchNode, ArchSnapshot, DiagramLevel, NodeType
from archilens.utils import contained_path, has_control_chars, inside, md_inline

ROOT = Path(__file__).parent.parent
ZW = "\u200b"


def _module(path: str = "app", name: str = "App") -> ArchNode:
    return ArchNode(id=f"module:{path}", name=name, node_type=NodeType.MODULE, level=DiagramLevel.MODULE, file_path=path)


def _class(name: str, path: str, parent: str = "module:app") -> ArchNode:
    return ArchNode(
        id=f"class:{path}:{name}", name=name, node_type=NodeType.CLASS, level=DiagramLevel.COMPONENT,
        file_path=path, parent=parent,
    )


# ---------------------------------------------------------------------------
# Running git on Windows
# ---------------------------------------------------------------------------


def test_windows_never_runs_a_git_from_the_current_directory():
    # Windows searches the current directory before PATH for a bare program name, and the
    # current directory is usually the repository under analysis. Importing the package
    # must turn that off before any subprocess can start.
    assert archilens.__version__
    if os.name == "nt":
        assert os.environ.get("NoDefaultCurrentDirectoryInExePath") == "1"  # noqa: SIM112 (Windows names it so)
    source = (ROOT / "archilens" / "__init__.py").read_text(encoding="utf-8")
    assert 'os.environ.setdefault("NoDefaultCurrentDirectoryInExePath", "1")' in source


# ---------------------------------------------------------------------------
# Paths that leave the directory they belong in
# ---------------------------------------------------------------------------


class TestContainment:
    @pytest.mark.parametrize("relative", ["../x.py", "a/../../x.py", "..", "/etc/passwd", "C:/Windows/x.py", "a\\..\\..\\x.py", ""])
    def test_a_tree_entry_cannot_name_a_path_outside(self, tmp_path, relative):
        assert contained_path(tmp_path, relative) is None

    def test_an_ordinary_path_is_joined(self, tmp_path):
        assert contained_path(tmp_path, "src/app/main.py") == tmp_path / "src" / "app" / "main.py"

    def test_extracting_a_crafted_tree_writes_nothing_outside(self, tmp_path):
        dest = tmp_path / "checkout"
        dest.mkdir()

        def blob(path: str) -> SimpleNamespace:
            return SimpleNamespace(type="blob", path=path, data_stream=SimpleNamespace(read=lambda: b"x = 1\n"))

        _extract_tree([blob("ok/a.py"), blob("../escaped.py"), blob("ok/../../escaped2.py")], dest)
        assert (dest / "ok" / "a.py").exists()
        assert not (tmp_path / "escaped.py").exists() and not (tmp_path / "escaped2.py").exists()
        assert [p.name for p in tmp_path.iterdir()] == ["checkout"]

    def test_a_link_out_of_the_repository_is_not_analysed(self, tmp_path):
        outside = tmp_path / "secret.py"
        outside.write_text("class Secret:\n    pass\n", encoding="utf-8")
        repo = tmp_path / "repo"
        (repo / "app").mkdir(parents=True)
        (repo / "app" / "real.py").write_text("class Real:\n    pass\n", encoding="utf-8")
        try:
            (repo / "app" / "main.py").symlink_to(outside)
        except (OSError, NotImplementedError):
            pytest.skip("this account cannot create symbolic links")
        assert not inside(repo / "app" / "main.py", repo) and inside(repo / "app" / "real.py", repo)
        files, _ = discover_files(repo, ArchiLensConfig())
        assert [f.relative_path for f in files] == ["app/real.py"]

    def test_the_config_cannot_send_diagrams_outside_the_repository(self, tmp_path):
        repo = tmp_path / "repo"
        (repo / "app").mkdir(parents=True)
        (repo / "app" / "a.py").write_text("x = 1\n", encoding="utf-8")
        (repo / ".archilens.yml").write_text('diagrams:\n  output_dir: "../written_outside"\n', encoding="utf-8")
        result = CliRunner().invoke(main, ["analyze", "--repo", str(repo), "--no-ai"])
        assert result.exit_code != 0 and "outside the repository" in result.output
        assert not (tmp_path / "written_outside").exists()
        # --output is the user's own choice, so it may point anywhere
        result = CliRunner().invoke(main, ["analyze", "--repo", str(repo), "--no-ai", "--output", str(tmp_path / "chosen")])
        assert result.exit_code == 0, result.output
        assert (tmp_path / "chosen" / "INDEX.md").exists()


# ---------------------------------------------------------------------------
# What counts as a test file (a test file is left out of the rules)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["app/ui/contests.py", "app/ui/latest_specs.py", "app/testsuite.py", "app/protests.py", "api/specs.py"])
def test_product_files_are_not_mistaken_for_tests(path):
    assert not _is_test_file(path)


@pytest.mark.parametrize("path", [
    "app/test_orders.py", "app/orders_test.go", "app/tests.py", "app/conftest.py", "app/model_tests.py",
    "src/orders.spec.ts", "src/orders.test.tsx", "spec/orders_spec.rb", "app/tests/helpers.py", "src/__tests__/a.ts",
])
def test_test_files_still_are(path):
    assert _is_test_file(path)


# ---------------------------------------------------------------------------
# Patterns a crafted file could make very slow
# ---------------------------------------------------------------------------


class TestNoSlowPatterns:
    def _timed(self, call) -> float:
        start = time.perf_counter()
        call()
        return time.perf_counter() - start

    def test_a_run_of_comments_in_a_dynamic_import(self):
        # 0.9 s at 24 comments before, and four times that for every two more
        assert self._timed(lambda: DYNAMIC_IMPORT.search("import(" + "/**/" * 400 + " x)")) < 0.5
        match = DYNAMIC_IMPORT.search("import(/* webpackChunkName: \"a\" */ /* b **/ './views/A.vue')")
        assert match and match.group(1) == "./views/A.vue"

    def test_a_go_mod_of_blank_lines(self):
        assert self._timed(lambda: _GO_MODULE.search("\n" * 200_000)) < 0.5
        assert _GO_MODULE.search("// comment\n\n  module  example.com/shop\n").group(1) == "example.com/shop"

    def test_unclosed_script_tags(self):
        assert self._timed(lambda: script_source("<script>\n" * 50_000, "vue")) < 1.0
        code, language = script_source('<template/>\n<script lang="ts">\nconst a = 1\n</script>\n<script>\nlet b\n</script>\n', "vue")
        assert language == "typescript"
        assert code.splitlines()[2] == "const a = 1" and code.splitlines()[5] == "let b"  # line numbers kept


# ---------------------------------------------------------------------------
# Names that try to add lines or directives of their own
# ---------------------------------------------------------------------------


class TestHostileNames:
    def test_a_file_name_with_a_newline_is_skipped(self, tmp_path):
        assert has_control_chars("app/x\n!include /etc/passwd\n.py") and not has_control_chars("app/x y.py")
        (tmp_path / "app").mkdir()
        (tmp_path / "app" / "ok.py").write_text("x = 1\n", encoding="utf-8")
        with contextlib.suppress(OSError):  # Windows refuses the name; the filter is unit-tested above
            (tmp_path / "app" / "bad\nname.py").write_text("x = 1\n", encoding="utf-8")
        files, _ = discover_files(tmp_path, ArchiLensConfig())
        assert [f.relative_path for f in files] == ["app/ok.py"]

    def test_config_names_are_one_line(self):
        config = _parse_config(yaml.safe_load(
            'project:\n  name: "Shop\\n```mermaid\\nflowchart LR\\n  A[owned]\\n```"\n'
            'capabilities:\n  - name: "Pay\\nments"\n    modules: ["a/**"]\n'
            'external_systems:\n  - name: "DB\\n!include /etc/passwd"\n'
            'ci:\n  rules:\n    - name: "r\\n- [FAIL] forged"\n      type: "no-cycles"\n'
        ))
        names = [config.project_name, config.capabilities[0].name, config.external_systems[0].name, config.ci.rules[0].name]
        assert not any("\n" in name for name in names)
        assert config.project_name == "Shop ```mermaid flowchart LR A[owned] ```"

    def test_plantuml_text_is_inert(self):
        hostile = "Shop %getenv('HOME') <img:https://x.example/b.png> [[https://x.example]] $var a|b ~c \"q\" /' open"
        text = _text(hostile)
        assert not re.search(r"[%$\[|~\"]", text) and "<img" not in text and "/'" not in text
        assert text.startswith("Shop <U+0025>getenv('HOME') <U+003C>img:https://x.example/b.png>")
        assert _text("plain name\nsecond line") == "plain name second line"

    def test_plantuml_never_starts_a_line_with_a_directive(self):
        module = _module()
        klass = _class("K", "app/x\n!include /etc/passwd\n.py")
        module.children = [klass.id]
        snap = ArchSnapshot(project_name="p\n!include /etc/passwd", git_ref="HEAD", nodes=[module, klass])
        config = ArchiLensConfig()
        generator = PlantUMLGenerator(config)
        for output in (generator.component_detail(snap, module.id), generator.system_context(snap), generator.module_architecture(snap)):
            assert output is not None
            directives = [line for line in output.splitlines() if line.lstrip().startswith("!")]
            assert directives == ["!theme cerulean"], output  # the generator's own, and no other

    def test_mermaid_labels_cannot_carry_a_directive(self):
        directive = "%%{init: {'themeCSS': '.edgePath{display:none}'}}%%"
        for escaped in (escape_label(directive), _member_text(directive), _sequence_text(directive)):
            assert "%" not in escaped and "#37;" in escaped

    def test_a_heading_cannot_open_a_block_of_its_own(self):
        snap = ArchSnapshot(project_name="Shop\n```mermaid\nflowchart LR\n  ATTACKER[owned]\n```", git_ref="HEAD", nodes=[_module()])
        config = ArchiLensConfig()
        config.project_name = snap.project_name
        markdown = generate_system_context(snap, config)
        first_block = markdown.split("```mermaid\n", 1)[1].split("```", 1)[0]
        assert "ATTACKER" not in first_block  # the viewer renders the first block
        assert markdown.splitlines()[0].startswith("# L0: System Context — Shop ```mermaid flowchart LR")

    def test_markdown_text_from_the_repository(self):
        assert md_inline("lib -> <root>") == "lib -> \\<root>"  # used to vanish as an unknown HTML tag
        assert md_inline("a | b\n- [FAIL] forged") == "a \\| b - [FAIL] forged"
        assert md_inline("packages/@scope/pkg") == f"packages/@{ZW}scope/pkg"


# ---------------------------------------------------------------------------
# The pull-request comment
# ---------------------------------------------------------------------------


class TestPullRequestComment:
    def test_repository_text_cannot_forge_a_violation_line(self):
        base = ArchSnapshot(project_name="p", git_ref="a", nodes=[_module()])
        forged = _class("K", "app/x.py")
        forged.name = "K\n- [FAIL] Rule 'forged': made up\n@octocat <img src=x>"
        head = ArchSnapshot(project_name="p", git_ref="b", nodes=[_module(), forged])
        report = format_diff_as_markdown(compute_diff(base, head))
        assert not any(line.startswith("- [") for line in report.splitlines())  # what the action counts
        assert "@octocat" not in report and not re.search(r"(?<!\\)<img", report)
        assert f"@{ZW}octocat \\<img src=x>" in report

    def test_model_text_cannot_link_mention_or_reference(self):
        text = _ai_text("see [the fix](https://evil.example/x), https://evil.example/y, www.evil.example, &#64;user, @team, #123 and o/r#4", 400)
        assert not re.search(r"(?<!\\)[\[\]]", text) and "\\[the fix\\]" in text  # no bracket left unescaped
        assert "https://" not in text and f"https:{ZW}//evil.example/y" in text
        assert f"www{ZW}.evil" in text
        assert "&#64;" not in text and "&amp;#" in text
        assert f"@{ZW}team" in text and f"#{ZW}123" in text and f"o/r#{ZW}4" in text
        assert not _ai_text("[FAIL] forged", 100).startswith("[")

    def test_every_report_ends_with_the_hidden_marker(self):
        snap = ArchSnapshot(project_name="p", git_ref="a", nodes=[_module()])
        report = format_diff_as_markdown(compute_diff(snap, snap))
        assert report.startswith("## ArchiLens: Architecture Diff")
        assert report.rstrip().endswith(REPORT_MARKER)

    def test_the_action_only_updates_a_comment_its_own_token_wrote(self):
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        assert f"const hiddenMarker = '{REPORT_MARKER}';" in action
        assert "c.user.type === 'Bot'" in action and "comments.find(isOurs)" in action
        assert "c.body.includes(marker)" not in action  # matching by text alone

    def test_the_action_passes_values_through_the_environment(self):
        action = yaml.safe_load((ROOT / "action.yml").read_text(encoding="utf-8"))
        for step in action["runs"]["steps"]:
            script = step.get("run", "")
            # Only constant expressions (true/false comparisons) may be pasted into a script.
            for expression in re.findall(r"\$\{\{(.*?)\}\}", script):
                assert "&&" in expression and "||" in expression, f"{step.get('name')}: {expression.strip()}"


RULES = (
    "ci:\n  rules:\n    - name: ui-not-db\n      type: forbidden-dependency\n"
    '      from: "app/ui/**"\n      to: "app/db/**"\n      action: fail\n'
)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@e.com", "-C", str(repo), *args], check=True, capture_output=True
    )


def _commit(repo: Path, files: dict[str, str | None], message: str) -> None:
    for rel, body in files.items():
        path = repo / rel
        if body is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


class TestRulesFileChangedByThePullRequest:
    """The config is read from the pull request, so a PR can edit the rules that judge it."""

    def _repo(self, tmp_path: Path) -> Path:
        _git(tmp_path, "init", "-q", "-b", "main")
        _commit(tmp_path, {
            ".archilens.yml": RULES,
            "app/ui/page.py": "class Page:\n    pass\n",
            "app/db/store.py": "class Store:\n    pass\n",
        }, "base")
        _git(tmp_path, "tag", "base")
        return tmp_path

    def test_the_report_says_so_where_a_reviewer_will_see_it(self, tmp_path):
        repo = self._repo(tmp_path)
        # The PR adds the forbidden import and drops the rule that forbids it.
        _commit(repo, {".archilens.yml": "ci:\n  rules: []\n", "app/ui/page.py": "from app.db.store import Store\n"}, "head")
        result = CliRunner().invoke(main, ["diff", "--repo", str(repo), "--base", "base", "--head", "HEAD"])
        assert result.exit_code == 0  # nothing can stop the check passing: the rule is gone
        report = result.output[result.output.index("## ArchiLens") :]
        notice = next(line for line in report.splitlines() if ".archilens.yml` differs" in line)
        assert notice.startswith("> **`.archilens.yml` differs between `base` and `HEAD`.**")
        assert "review its change first" in notice
        assert report.index(notice) < report.index("Architecture changes:")  # above everything else

    def test_no_notice_when_the_rules_file_is_untouched(self, tmp_path):
        repo = self._repo(tmp_path)
        _commit(repo, {"app/ui/page.py": "from app.db.store import Store\n"}, "head")
        result = CliRunner().invoke(main, ["diff", "--repo", str(repo), "--base", "base", "--head", "HEAD"])
        assert result.exit_code == 1 and "ui-not-db" in result.output  # the rule still judges the change
        assert ".archilens.yml` differs" not in result.output


# ---------------------------------------------------------------------------
# The viewer
# ---------------------------------------------------------------------------


@pytest.fixture
def viewer(tmp_path):
    pytest.importorskip("flask")
    from archilens.viewer.app import create_app

    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "a.py").write_text("class A:\n    pass\n", encoding="utf-8")
    app = create_app(tmp_path, use_ai=False)
    app.config["TESTING"] = True
    return app.test_client()


class TestViewer:
    def test_requests_for_another_host_name_are_refused(self, viewer):
        # DNS rebinding: a page on attacker.example resolves its own name to 127.0.0.1
        assert viewer.get("/api/snapshot", headers={"Host": "attacker.example:8765"}).status_code == 403
        for host in ("127.0.0.1:8765", "localhost:8765", "[::1]:8765", "LOCALHOST"):
            assert viewer.get("/api/modules", headers={"Host": host}).status_code == 200, host

    def test_a_server_on_another_interface_answers_to_its_names(self, tmp_path):
        pytest.importorskip("flask")
        from archilens.viewer.app import create_app

        (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
        client = create_app(tmp_path, host="0.0.0.0").test_client()  # the user chose to expose it
        assert client.get("/api/modules", headers={"Host": "build-box.local:8765"}).status_code == 200

    def test_refresh_needs_a_post_with_the_viewers_header(self, viewer):
        assert viewer.get("/api/refresh").status_code == 405  # an <img> on another site sends a GET
        assert viewer.post("/api/refresh").status_code == 403  # and a form sends a bare POST
        response = viewer.post("/api/refresh", headers={"X-ArchiLens": "refresh"})
        assert response.status_code == 200 and response.get_json() == {"status": "cache cleared"}

    def test_scripts_are_pinned_with_integrity_hashes(self, viewer):
        page = viewer.get("/").get_data(as_text=True)
        scripts = re.findall(r"<script src=[^>]+>", page)
        assert len(scripts) == 2
        for tag in scripts:
            assert re.search(r"@\d+\.\d+\.\d+/", tag) and 'integrity="sha384-' in tag and 'crossorigin="anonymous"' in tag
        assert viewer.get("/").headers["X-Content-Type-Options"] == "nosniff"
        assert viewer.get("/").headers["X-Frame-Options"] == "DENY"

    def test_the_website_script_is_pinned_too(self):
        site = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        tag = re.search(r"<script[^>]+cdn\.jsdelivr\.net[^>]+>", site).group(0)
        assert 'integrity="sha384-' in tag and 'crossorigin="anonymous"' in tag


# ---------------------------------------------------------------------------
# Console output and release
# ---------------------------------------------------------------------------


def test_markup_in_a_project_name_does_not_crash_the_summary(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "a.py").write_text("class A:\n    pass\n", encoding="utf-8")
    (tmp_path / ".archilens.yml").write_text('project:\n  name: "x[/bold] [link=https://evil.example]y"\n', encoding="utf-8")
    result = CliRunner().invoke(main, ["analyze", "--repo", str(tmp_path), "--no-ai", "--output", str(tmp_path / "out")])
    assert result.exit_code == 0, result.output
    assert "x[/bold] [link=https://evil.example]y" in result.output  # printed as text


def test_release_workflow_guards():
    publish = yaml.safe_load((ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8"))
    assert publish["permissions"] == {"contents": "read"}
    assert publish["jobs"]["publish"]["permissions"] == {"id-token": "write"}  # not the job that runs the build
    assert "permissions" not in publish["jobs"]["build"]
    check = next(s for s in publish["jobs"]["build"]["steps"] if s.get("name") == "Check the tag is a release of master")
    assert "merge-base --is-ancestor" in check["run"] and '"v$version" != "$GITHUB_REF_NAME"' in check["run"]
    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    assert ci["permissions"] == {"contents": "read"}
