"""
library.py — Primitive library parser and registry.

A library.yaml file defines named mesh primitives that layout files can instantiate.

Two kinds of primitives:
  1. builtin  — procedural meshes generated at runtime (cube, sphere, cylinder, etc.)
  2. mesh     — loaded from an external .glb/.gltf file

Each primitive carries an AABB (axis-aligned bounding box) in local space.

Example library.yaml:
    primitives:
      cube:
        kind: builtin
        shape: cube
        size: [1, 1, 1]          # half-extents; full dims = 2*size

      wall:
        kind: builtin
        shape: box               # alias for cube
        size: [2, 0.1, 1.5]

      red_cube:
        kind: builtin
        shape: cube
        size: [0.5, 0.5, 0.5]
        color: [0.8, 0.1, 0.1]

      pillar:
        kind: builtin
        shape: cylinder
        radius: 0.3
        height: 2.0

      statue:
        kind: mesh
        source: assets/statue.glb
"""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
import trimesh
import trimesh.creation
import yaml


@dataclass
class Primitive:
    """A named mesh primitive with a local-space AABB."""
    name: str
    kind: str                       # "builtin" | "mesh"
    # mesh data (populated on load)
    mesh: trimesh.Trimesh = field(default=None, repr=False)
    # metadata for regeneration / inspection
    meta: dict = field(default_factory=dict)

    @property
    def aabb(self) -> tuple[np.ndarray, np.ndarray]:
        """Local-space AABB as (min_corner, max_corner)."""
        if self.mesh is None:
            return np.zeros(3), np.zeros(3)
        bounds = self.mesh.bounds  # (2, 3): [min, max]
        return bounds[0], bounds[1]

    @property
    def aabb_extent(self) -> np.ndarray:
        """AABB dimensions (dx, dy, dz)."""
        lo, hi = self.aabb
        return hi - lo

    def to_dict(self) -> dict:
        """Serialise primitive metadata for CLI / AI agent consumption."""
        lo, hi = self.aabb
        return {
            "name": self.name,
            "kind": self.kind,
            "aabb_min": [round(float(v), 6) for v in lo],
            "aabb_max": [round(float(v), 6) for v in hi],
            "aabb_extent": [round(float(v), 6) for v in self.aabb_extent],
            **{k: v for k, v in self.meta.items()
               if k not in ("source",) and not k.startswith("_")},
        }


class Library:
    """Parsed primitive library."""

    def __init__(self, primitives: dict[str, Primitive] | None = None,
                 base_dir: Path | str = "."):
        self.primitives: dict[str, Primitive] = primitives or {}
        self.base_dir = Path(base_dir)

    @classmethod
    def from_yaml(cls, path: Path | str) -> "Library":
        path = Path(path)
        with open(path) as f:
            data = yaml.safe_load(f)
        lib = cls(base_dir=path.parent)
        for name, spec in (data or {}).get("primitives", {}).items():
            lib.add(name, spec)
        return lib

    def add(self, name: str, spec: dict) -> Primitive:
        """Build and register a primitive from a spec dict."""
        kind = spec.get("kind", "builtin")
        if kind == "builtin":
            prim = self._make_builtin(name, spec)
        elif kind == "mesh":
            prim = self._load_mesh(name, spec)
        else:
            raise ValueError(f"Unknown primitive kind: {kind!r} for {name!r}")
        prim.meta.setdefault("color", spec.get("color"))
        self.primitives[name] = prim
        return prim

    # --- builtin generation ---

    def _make_builtin(self, name: str, spec: dict) -> Primitive:
        shape = spec.get("shape", "cube").lower()
        color = spec.get("color")
        # Pre-built shapes map
        shape_lc = shape.lower()
        if shape_lc in ("cube", "box"):
            size = spec.get("size", [0.5, 0.5, 0.5])
            # `size` in glayout = half-extents. trimesh.box wants extents (full).
            ext = [2 * s for s in size]
            mesh = trimesh.creation.box(extents=ext)
        elif shape_lc == "sphere":
            radius = spec.get("radius", 0.5)
            mesh = trimesh.creation.icosphere(radius=radius)
        elif shape_lc == "cylinder":
            radius = spec.get("radius", 0.5)
            height = spec.get("height", 1.0)
            mesh = trimesh.creation.cylinder(radius=radius, height=height)
        elif shape_lc == "cone":
            radius = spec.get("radius", 0.5)
            height = spec.get("height", 1.0)
            mesh = trimesh.creation.cone(radius=radius, height=height)
        elif shape_lc == "capsule":
            radius = spec.get("radius", 0.3)
            height = spec.get("height", 1.0)
            mesh = trimesh.creation.capsule(radius=radius, height=height)
        elif shape_lc == "plane":
            size = spec.get("size", [0.5, 0.5])
            w, h = size[0] * 2, size[1] * 2
            mesh = trimesh.Trimesh(
                vertices=np.array([
                    [-w/2, -h/2, 0], [w/2, -h/2, 0],
                    [w/2, h/2, 0], [-w/2, h/2, 0],
                ]),
                faces=np.array([[0, 1, 2], [0, 2, 3]]),
            )
        else:
            raise ValueError(f"Unknown builtin shape: {shape!r} for {name!r}")

        if color:
            mesh.visual.face_colors = [int(c * 255) for c in color] + [255]

        return Primitive(
            name=name,
            kind="builtin",
            mesh=mesh,
            meta={"shape": shape, **{k: v for k, v in spec.items() if k not in ("kind", "shape", "color")}},
        )

    # --- mesh loading ---

    def _load_mesh(self, name: str, spec: dict) -> Primitive:
        source = spec.get("source")
        if not source:
            raise ValueError(f"Primitive {name!r} has kind=mesh but no source")
        path = (self.base_dir / source).resolve()
        if not path.exists():
            raise FileNotFoundError(f"Primitive {name!r} mesh not found: {path}")
        scene = trimesh.load(path, force="scene", process=False)
        # Merge all meshes into one
        meshes = [g for g in scene.geometry.values()]
        if not meshes:
            raise ValueError(f"No meshes found in {path} for primitive {name!r}")
        mesh = trimesh.util.concatenate(meshes)
        return Primitive(
            name=name,
            kind="mesh",
            mesh=mesh,
            meta={"source": source},
        )

    # --- query ---

    def get(self, name: str) -> Primitive:
        if name not in self.primitives:
            raise KeyError(f"Primitive {name!r} not in library. Available: {list(self.primitives)}")
        return self.primitives[name]

    def list_primitives(self) -> list[dict]:
        return [p.to_dict() for p in self.primitives.values()]
