"""
Positions for the viewer's module graph.

A force-directed layout treats an architecture as a cloud: on a real project it piled the
modules, and the capability boxes around them, on top of one another. This layout is a grid
of swimlanes instead, computed here so it is the same on every load:

- **Rows are dependency depth.** A module that depends on others sits above the modules it
  depends on, so entry points are at the top, the foundations at the bottom, and every
  arrow points down (modules on a dependency cycle share a row).
- **Columns are business capabilities.** Each capability is a lane; its box spans the rows
  its modules occupy. Modules with no capability share one lane without a box.
- **Nothing overlaps, by construction.** Lanes have separate columns and rows have separate
  bands, so two boxes can never be given the same space.

Depth is worked out per module, not per capability: a capability such as "Core" usually
holds both the command line at the top and the data model at the bottom, so capabilities
depend on each other in circles and have no order of their own.

All sizes are in the pixels the viewer's stylesheet draws at zoom 1.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

import networkx as nx

# ── What the viewer's stylesheet draws (keep the two in step) ──────────────
NODE_HEIGHT = 44  # two lines of 11px text: the name, and its lines of code
CHAR_WIDTH = 7.0  # an 11px label, per character, with room to spare
NODE_PADDING_X = 30
MIN_NODE_WIDTH, MAX_NODE_WIDTH = 90, 240
GROUP_PADDING = 18  # the capability box's padding around its modules
GROUP_TITLE = 26  # the capability's name, drawn above its box
TITLE_CHAR_WIDTH = 8.5  # a 13px semi-bold title

# ── Spacing ───────────────────────────────────────────────────────────────
NODE_GAP_X, NODE_GAP_Y = 22, 18  # between modules that share a lane and a row
LANE_GAP_X = 64  # between lanes: more than two box paddings
BAND_GAP_Y = 78  # between rows: room for a box's padding and title, and for arrowheads
LANE_COLUMNS = 3  # modules side by side in one capability's row, before it wraps
FREE_COLUMNS = 6  # the same for the lane of modules with no capability

_FREE = ""  # key of the lane for modules with no capability


def node_size(lines: list[str]) -> tuple[int, int]:
    """Width and height of a module's box, wide enough for the longest line of its label."""
    longest = max((len(line) for line in lines), default=0)
    width = int(min(MAX_NODE_WIDTH, max(MIN_NODE_WIDTH, longest * CHAR_WIDTH + NODE_PADDING_X)))
    return width, NODE_HEIGHT


@dataclass
class _Lane:
    """One column: a capability and its modules, or the modules that have no capability."""

    key: str
    by_layer: dict[int, list[str]] = field(default_factory=dict)
    columns: int = 1
    cell_width: float = 0.0
    width: float = 0.0  # including a capability box's padding
    weight: int = 0  # dependencies that touch its modules

    def rows_in(self, layer: int) -> int:
        return math.ceil(len(self.by_layer.get(layer, [])) / self.columns)


def layered_layout(
    sizes: dict[str, tuple[int, int]],
    edges: list[tuple[str, str]],
    group_of: dict[str, str] | None = None,
    group_titles: dict[str, str] | None = None,
) -> dict[str, tuple[float, float]]:
    """
    The centre of every module, as ``{module id: (x, y)}``.

    Args:
        sizes:        module id -> (width, height) of its box.
        edges:        (dependent, dependency) pairs between module ids.
        group_of:     module id -> capability id, for modules that have one.
        group_titles: capability id -> the name drawn above its box.
    """
    group_of = {m: g for m, g in (group_of or {}).items() if m in sizes}
    group_titles = group_titles or {}
    edges = sorted({(a, b) for a, b in edges if a in sizes and b in sizes and a != b})
    if not sizes:
        return {}

    layer_of = _layers(sorted(sizes), edges)
    lanes = _lanes(sizes, edges, group_of, group_titles, layer_of)

    # Rows: each layer is a band tall enough for the lane that needs the most rows in it.
    band_top: dict[int, float] = {}
    top = 0.0
    for layer in range(max(layer_of.values()) + 1):
        rows = max((lane.rows_in(layer) for lane in lanes), default=0)
        if rows == 0:
            continue
        band_top[layer] = top
        top += rows * NODE_HEIGHT + (rows - 1) * NODE_GAP_Y + BAND_GAP_Y

    # Columns: lanes side by side, centred on x = 0.
    total = sum(lane.width for lane in lanes) + LANE_GAP_X * (len(lanes) - 1)
    left = -total / 2
    positions: dict[str, tuple[float, float]] = {}
    for lane in lanes:
        middle = left + lane.width / 2
        for layer, members in lane.by_layer.items():
            for index, module in enumerate(members):
                row, column = divmod(index, lane.columns)
                in_this_row = min(lane.columns, len(members) - row * lane.columns)
                row_width = in_this_row * lane.cell_width + (in_this_row - 1) * NODE_GAP_X
                x = middle - row_width / 2 + column * (lane.cell_width + NODE_GAP_X) + lane.cell_width / 2
                y = band_top[layer] + row * (NODE_HEIGHT + NODE_GAP_Y) + NODE_HEIGHT / 2
                positions[module] = (round(x, 1), round(y, 1))
        left += lane.width + LANE_GAP_X
    return positions


def _lanes(
    sizes: dict[str, tuple[int, int]],
    edges: list[tuple[str, str]],
    group_of: dict[str, str],
    group_titles: dict[str, str],
    layer_of: dict[str, int],
) -> list[_Lane]:
    """The lanes, sized, in the order they are drawn from left to right."""
    lanes: dict[str, _Lane] = {}
    for module in sorted(sizes):
        lane = lanes.setdefault(group_of.get(module, _FREE), _Lane(group_of.get(module, _FREE)))
        lane.by_layer.setdefault(layer_of[module], []).append(module)
    for a, b in edges:
        lanes[group_of.get(a, _FREE)].weight += 1
        lanes[group_of.get(b, _FREE)].weight += 1

    for lane in lanes.values():
        widest_row = max(len(members) for members in lane.by_layer.values())
        lane.columns = min(widest_row, FREE_COLUMNS if lane.key == _FREE else LANE_COLUMNS)
        lane.cell_width = max(sizes[m][0] for members in lane.by_layer.values() for m in members)
        lane.width = lane.columns * lane.cell_width + (lane.columns - 1) * NODE_GAP_X
        if lane.key != _FREE:  # a capability's box: padding, and wide enough for its name above it
            title = group_titles.get(lane.key, lane.key)
            lane.width = max(lane.width + 2 * GROUP_PADDING, len(title) * TITLE_CHAR_WIDTH + 2 * GROUP_PADDING)

    # The busiest lane in the middle and the others alternately to its right and left, so the
    # lanes that exchange the most arrows are neighbours.
    ordered: deque[_Lane] = deque()
    for index, lane in enumerate(sorted(lanes.values(), key=lambda lane: (-lane.weight, lane.key))):
        if index % 2:
            ordered.appendleft(lane)
        else:
            ordered.append(lane)
    return list(ordered)


def _layers(nodes: list[str], edges: list[tuple[str, str]]) -> dict[str, int]:
    """
    A layer for each node: 0 for a node nothing depends on, and otherwise one more than the
    deepest of its dependents. Nodes on a dependency cycle share a layer.
    """
    graph: nx.DiGraph = nx.DiGraph()
    graph.add_nodes_from(nodes)
    graph.add_edges_from(edges)
    condensed = nx.condensation(graph)  # each cycle becomes one node, so the rest is a DAG
    layer: dict[int, int] = {}
    for component in nx.topological_sort(condensed):
        layer[component] = max((layer[p] + 1 for p in condensed.predecessors(component)), default=0)
    return {node: layer[condensed.graph["mapping"][node]] for node in nodes}
