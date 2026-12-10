"""
The website's technical page (docs/architecture.html) makes claims about the code. These tests
fail when the code moves on and the page doesn't.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parent.parent
DOCS = ROOT / "docs"
PAGE = (DOCS / "architecture.html").read_text(encoding="utf-8")


def _diagrams() -> list[str]:
    return re.findall(r'<script type="text/plain" class="mermaid-src">(.*?)</script>', PAGE, re.S)


def test_the_landing_page_and_the_readme_link_to_it():
    index = (DOCS / "index.html").read_text(encoding="utf-8")
    assert index.count('href="architecture.html"') == 2  # under the pipeline, and in the footer
    assert "https://saurabh-oss.github.io/archilens/architecture.html" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert 'href="./"' in PAGE  # and it links back


@pytest.mark.parametrize("page", sorted(p.name for p in DOCS.glob("*.html")))
def test_every_page_pins_its_script_with_an_integrity_hash(page):
    html = (DOCS / page).read_text(encoding="utf-8")
    tags = re.findall(r"<script[^>]+src=[^>]+>", html)
    assert tags, page
    for tag in tags:
        assert re.search(r"@\d+\.\d+\.\d+/", tag) and 'integrity="sha384-' in tag and 'crossorigin="anonymous"' in tag


def test_three_diagrams_each_with_a_text_alternative():
    assert [d.split()[0] for d in _diagrams()] == ["flowchart", "flowchart", "sequenceDiagram"]
    assert PAGE.count('class="mermaid-out"') == 3 and PAGE.count('role="img" aria-label="') == 3


def test_its_own_diagram_names_every_module_of_the_package():
    # "ArchiLens, as ArchiLens sees it" must not go stale when a module is added or removed.
    packages = {p.name for p in (ROOT / "archilens").iterdir() if p.is_dir() and (p / "__init__.py").exists()}
    packages -= {"templates"}  # holds a YAML file, no Python to analyse
    drawn = set(re.findall(r"module_archilens_(\w+)\[", _diagrams()[1]))
    assert drawn == packages
    assert 'module_archilens["Archilens"]' in _diagrams()[1]  # the top-level module: cli.py


def test_it_lists_the_rules_the_repository_really_has():
    config = yaml.safe_load((ROOT / ".archilens.yml").read_text(encoding="utf-8"))
    rules = [rule["name"] for rule in config["ci"]["rules"]]
    listed = re.findall(r"<li><code>([\w-]+)</code>", PAGE)
    assert sorted(listed) == sorted(rules) and len(rules) == 7
    capabilities = {c["name"] for c in config["capabilities"]}
    assert capabilities == set(re.findall(r'subgraph \w+\["([^"]+)"\]', _diagrams()[1]))


def test_it_names_the_languages_that_are_really_parsed():
    from archilens.analyzers.treesitter import _IMPORT_QUERIES

    assert len(_IMPORT_QUERIES) == 6 and "<span>6 languages parsed</span>" in PAGE
    row = re.search(r"<td>Parsing</td><td>(.*?)</td>", PAGE).group(1)
    for name in ("Python", "JavaScript", "TypeScript", "Java", "Kotlin", "Go"):
        assert name in row
