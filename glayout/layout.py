"""
layout.py — Layout YAML parser.

Parses a scene-tree of primitive instances with transforms.

Example layout.yaml:
    name: "Level 1"
    root:
      - primitive: floor
        name: ground_plane
        pos: [0, 0, 0]
        scale: [10, 10, 10]

      - primitive: cube
        name: player_spawn
        pos: [0, 1, 0]
        scale: [0.5, 0.5, 0.5]
        children:
          - primitive: cube
            name: antenna
            pos: [0, 1.5, 0]
            scale: [0.1, 0.3, 0.1]

      - node: group                          # named group node, no primitive
        name: walls
        children:
          - primitive: wall
            pos: [0, 0, 5]
          - primitive: wall
            pos: [0, 0, -5]
            rot: [0, 1.5708, 0]
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
import numpy as np
import yaml


@dataclass
class LayoutNode:
    """A single node in the layout tree."""
    name: Optional[str] = None
    primitive: Optional[str] = None          # primitive name from library; None = group node
    pos: np.ndarray = field(default_factory=lambda: np.zeros(3))
    rot: np.ndarray = field(default_factory=lambda: np.zeros(3))    # Euler XYZ in radians
    scale: np.ndarray = field(default_factory=lambda: np.ones(3))
    children: list["LayoutNode"] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "LayoutNode":
        children = [cls.from_dict(c) for c in d.get("children", [])]
        return cls(
            name=d.get("name"),
            primitive=d.get("primitive"),
            pos=np.array(d.get("pos", [0, 0, 0]), dtype=float),
            rot=np.array(d.get("rot", [0, 0, 0]), dtype=float),
            scale=np.array(d.get("scale", [1, 1, 1]), dtype=float),
            children=children,
        )

    @property
    def is_group(self) -> bool:
        return self.primitive is None

    def to_dict(self) -> dict:
        d: dict = {}
        if self.name:
            d["name"] = self.name
        if self.primitive:
            d["primitive"] = self.primitive
        d["pos"] = [round(float(v), 6) for v in self.pos]
        d["rot"] = [round(float(v), 6) for v in self.rot]
        d["scale"] = [round(float(v), 6) for v in self.scale]
        if self.children:
            d["children"] = [c.to_dict() for c in self.children]
        return d


@dataclass
class LayoutDoc:
    """Parsed layout document — a root-level list of nodes."""
    name: str = "scene"
    root: list[LayoutNode] = field(default_factory=list)

    @classmethod
    def from_yaml(cls, path) -> "LayoutDoc":
        with open(path) as f:
            data = yaml.safe_load(f)
        if data is None:
            data = {}
        # Support both `root: [...]` and bare top-level list
        if isinstance(data, list):
            root_nodes = data
            name = "scene"
        else:
            root_nodes = data.get("root", [])
            name = data.get("name", "scene")
        root = [LayoutNode.from_dict(n) for n in root_nodes]
        return cls(name=name, root=root)

    def iter_nodes(self):
        """Depth-first iteration yielding all nodes."""
        def _walk(nodes):
            for n in nodes:
                yield n
                yield from _walk(n.children)
        yield from _walk(self.root)
