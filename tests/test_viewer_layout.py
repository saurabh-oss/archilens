"""
The viewer's module graph: a layered, swimlane layout in which nothing can overlap.

The viewer used a force-directed layout (with gravity at 80 times the default) that piled
modules and capability boxes on top of one another. Positions now come from
``archilens.viewer.layout``: rows are dependency depth, columns are capabilities.
"""

from __future__ import annotations

import itertools
import random

import pytest

from archilens.viewer.layout import (
    FREE_COLUMNS,
    GROUP_PADDING,
    GROUP_TITLE,
    LANE_COLUMNS,
    MAX_NODE_WIDTH,
    MIN_NODE_WIDTH,
    NODE_HEIGHT,
    layered_layout,
    node_size,
)

Rect = tuple[float, float, float, float]  # left, top, right, bottom


def _rect(centre: tuple[float, float], size: tuple[int, int]) -> Rect:
    (x, y), (w, h) = centre, size
    return (x - w / 2, y - h / 2, x + w / 2, y + h / 2)


def _overlap(a: Rect, b: Rect) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _group_boxes(positions, sizes, group_of) -> dict[str, Rect]:
    """Each capability's box as the viewer draws it: its modules, padding, and the title above."""
    boxes: dict[str, Rect] = {}
    for group in set(group_of.values()):
        rects = [_rect(positions[m], sizes[m]) for m, g in group_of.items() if g == group]
        boxes[group] = (
            min(r[0] for r in rects) - GROUP_PADDING,
            min(r[1] for r in rects) - GROUP_PADDING - GROUP_TITLE,
            max(r[2] for r in rects) + GROUP_PADDING,
            max(r[3] for r in rects) + GROUP_PADDING,
        )
    return boxes


def _assert_nothing_overlaps(positions, sizes, group_of) -> None:
    rects = {m: _rect(positions[m], sizes[m]) for m in sizes}
    for a, b in itertools.combinations(sorted(rects), 2):
        assert not _overlap(rects[a], rects[b]), f"modules {a} and {b} overlap"
    boxes = _group_boxes(positions, sizes, group_of)
    for a, b in itertools.combinations(sorted(boxes), 2):
        assert not _overlap(boxes[a], boxes[b]), f"capabilities {a} and {b} overlap"
    for group, box in boxes.items():
        for module, rect in rects.items():
            if group_of.get(module) != group:
                assert not _overlap(box, rect), f"{module} is inside the box of {group}"


def _random_graph(seed: int, modules: int, groups: int, acyclic: bool):
    rng = random.Random(seed)
    names = [f"m{i:03d}" for i in range(modules)]
    sizes = {n: node_size([n * rng.randint(1, 3), "1,234 LOC"]) for n in names}
    group_of = {n: f"g{rng.randrange(groups)}" for n in names if groups and rng.random() < 0.7}
    edges = set()
    for _ in range(modules * 2):
        a, b = rng.sample(names, 2)
        edges.add((min(a, b), max(a, b)) if acyclic else (a, b))
    return sizes, sorted(edges), group_of


# ---------------------------------------------------------------------------
# The guarantee
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize(("modules", "groups"), [(12, 5), (40, 0), (60, 7), (150, 12)])
def test_nothing_overlaps_whatever_the_graph(seed, modules, groups):
    sizes, edges, group_of = _random_graph(seed, modules, groups, acyclic=seed % 2 == 0)
    positions = layered_layout(sizes, edges, group_of, {g: f"Capability {g}" for g in group_of.values()})
    assert set(positions) == set(sizes)
    _assert_nothing_overlaps(positions, sizes, group_of)


@pytest.mark.parametrize("seed", range(8))
def test_every_dependency_points_down_when_there_are_no_cycles(seed):
    sizes, edges, group_of = _random_graph(seed, 50, 6, acyclic=True)
    positions = layered_layout(sizes, edges, group_of)
    for dependent, dependency in edges:
        assert positions[dependent][1] < positions[dependency][1], (dependent, dependency)


def test_it_is_the_same_on_every_load():
    sizes, edges, group_of = _random_graph(3, 80, 9, acyclic=False)
    first = layered_layout(sizes, edges, group_of)
    shuffled = list(edges)
    random.Random(1).shuffle(shuffled)
    assert layered_layout(dict(reversed(list(sizes.items()))), shuffled, group_of) == first


# ---------------------------------------------------------------------------
# What the picture says
# ---------------------------------------------------------------------------

SIZES = {name: node_size([name]) for name in ("cli", "engine", "analyzers", "generators", "models", "viewer", "scripts")}
EDGES = [
    ("cli", "engine"), ("cli", "viewer"), ("viewer", "engine"), ("engine", "analyzers"), ("engine", "generators"),
    ("analyzers", "models"), ("generators", "models"), ("scripts", "engine"),
]
GROUPS = {"cli": "core", "engine": "core", "models": "core", "analyzers": "analysis", "generators": "rendering", "viewer": "ui"}


def test_rows_are_dependency_depth():
    positions = layered_layout(SIZES, EDGES, GROUPS)
    rows = sorted({y for _, y in positions.values()})
    assert [sorted(m for m, (_, y) in positions.items() if y == row) for row in rows] == [
        ["cli", "scripts"],  # nothing depends on them
        ["viewer"],
        ["engine"],
        ["analyzers", "generators"],
        ["models"],  # depends on nothing
    ]


def test_a_capability_is_a_column_spanning_the_rows_of_its_modules():
    positions = layered_layout(SIZES, EDGES, GROUPS)
    # "core" holds the entry point and the data model: one lane, top to bottom
    assert positions["cli"][0] == positions["engine"][0] == positions["models"][0]
    assert positions["cli"][1] < positions["engine"][1] < positions["models"][1]
    # each other lane has its own x, and the busiest lane ("core") is in the middle
    lanes = sorted({"core": positions["cli"][0], "analysis": positions["analyzers"][0], "rendering": positions["generators"][0],
                    "ui": positions["viewer"][0], "none": positions["scripts"][0]}.items(), key=lambda item: item[1])
    assert len({x for _, x in lanes}) == 5
    assert lanes[2][0] == "core"
    _assert_nothing_overlaps(positions, SIZES, GROUPS)


def test_capabilities_are_not_layered_as_wholes():
    # At capability level this is a cycle (core -> analysis -> core), which is the usual case:
    # ordering whole capabilities put all of them in one row. Per module there is no cycle.
    positions = layered_layout(SIZES, EDGES, GROUPS)
    assert positions["engine"][1] < positions["analyzers"][1] < positions["models"][1]


def test_modules_on_a_cycle_share_a_row():
    sizes = {name: node_size([name]) for name in ("a", "b", "c", "d")}
    positions = layered_layout(sizes, [("a", "b"), ("b", "c"), ("c", "b"), ("c", "d")])
    assert positions["b"][1] == positions["c"][1]
    assert positions["a"][1] < positions["b"][1] < positions["d"][1]
    _assert_nothing_overlaps(positions, sizes, {})


def test_a_crowded_row_wraps():
    names = [f"n{i:02d}" for i in range(20)]
    sizes = {n: node_size([n]) for n in names}
    free = layered_layout(sizes, [])  # no dependencies: one layer
    assert max(len(list(group)) for _, group in itertools.groupby(sorted(y for _, y in free.values()))) == FREE_COLUMNS
    grouped = layered_layout(sizes, [], dict.fromkeys(names, "cap"))
    assert max(len(list(group)) for _, group in itertools.groupby(sorted(y for _, y in grouped.values()))) == LANE_COLUMNS
    _assert_nothing_overlaps(grouped, sizes, dict.fromkeys(names, "cap"))


def test_a_box_is_as_wide_as_its_title():
    sizes = {"a": node_size(["a"]), "b": node_size(["b"])}
    title = "A Very Long Capability Name Indeed"
    positions = layered_layout(sizes, [], {"a": "long", "b": "other"}, {"long": title, "other": "B"})
    assert abs(positions["a"][0] - positions["b"][0]) > len(title) * 8.5 / 2  # the title has room


def test_edge_cases():
    assert layered_layout({}, []) == {}
    assert layered_layout({"only": (100, NODE_HEIGHT)}, [("only", "only"), ("only", "missing")]) == {"only": (0.0, NODE_HEIGHT / 2)}
    assert node_size(["x"]) == (MIN_NODE_WIDTH, NODE_HEIGHT)
    assert node_size(["x" * 200]) == (MAX_NODE_WIDTH, NODE_HEIGHT)
    assert node_size(["Engine", "1,234 LOC"])[0] > node_size(["Ai"])[0]


# ---------------------------------------------------------------------------
# The viewer
# ---------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path):
    pytest.importorskip("flask")
    from archilens.viewer.app import create_app

    files = {
        "app/api/routes.py": "from app.orders.service import place\nfrom app.models.order import Order\n",
        "app/orders/service.py": "from app.models.order import Order\n\ndef place():\n    pass\n",
        "app/models/order.py": "class Order:\n    pass\n",
        ".archilens.yml": (
            "capabilities:\n"
            '  - name: "Ordering"\n    modules: ["app/orders/**", "app/api/**"]\n'
            '  - name: "Billing"\n    modules: ["app/billing/**"]\n'  # matches nothing
        ),
    }
    for rel, body in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(body, encoding="utf-8")
    return create_app(tmp_path).test_client()


def test_the_graph_comes_with_sizes_and_positions(client):
    graph = client.get("/api/graph/l1").get_json()
    modules = {n["data"]["name"]: n for n in graph["nodes"] if n["data"]["type"] == "module"}
    assert set(modules) == {"Api", "Orders", "Models"}
    for node in modules.values():
        data = node["data"]
        assert node["position"] == {"x": data["x"], "y": data["y"]}
        assert (data["w"], data["h"]) == tuple(node_size(data["label"].split("\n")))
    assert modules["Orders"]["data"]["label"].startswith("Orders\n") and modules["Orders"]["data"]["label"].endswith(" LOC")
    # api -> orders -> models: three rows, top to bottom
    assert modules["Api"]["position"]["y"] < modules["Orders"]["position"]["y"] < modules["Models"]["position"]["y"]
    # the two modules of "Ordering" share a lane; "Models" has no capability and is elsewhere
    assert modules["Api"]["position"]["x"] == modules["Orders"]["position"]["x"] != modules["Models"]["position"]["x"]


def test_a_capability_with_no_module_gets_no_box(client):
    graph = client.get("/api/graph/l1").get_json()
    assert [n["data"]["label"] for n in graph["nodes"] if n["data"]["type"] == "capability"] == ["Ordering"]


def test_the_page_starts_on_the_layered_layout(client):
    page = client.get("/").get_data(as_text=True)
    assert page.index('<option value="layered">') < page.index('<option value="cose">')  # the default
    assert "layout: { name: 'preset'" in page
    assert "gravity:           80" not in page  # what pulled every module into the centre
    assert "'width':               'data(w)'" in page
