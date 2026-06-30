"""
builder.py — Scene builder.

Takes a parsed LayoutDoc + Library and builds a scene: resolves primitives,
applies hierarchical transforms, and computes world-space AABBs for every instance.

Also produces a trimesh.Scene exportable to glTF/GLB.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
import numpy as np
import trimesh

from .library import Library
from .layout import LayoutDoc, LayoutNode


def _euler_xyz_to_matrix(rot: np.ndarray) -> np.ndarray:
    """Convert Euler XYZ (radians) to 3x3 rotation matrix (right-handed)."""
    cx, cy, cz = np.cos(rot)
    sx, sy, sz = np.sin(rot)
    # Rz @ Ry @ Rx  (intrinsic XYZ)
    return np.array([
        [cy * cz,                        sx * sy * cz - cx * sz,         cx * sy * cz + sx * sz],
        [cy * sz,                        sx * sy * sz + cx * cz,         cx * sy * sz - sx * cz],
        [-sy,                            sx * cy,                        cx * cy],
    ])


def _compose_transform(pos, rot, scale):
    """Compose a 4x4 transform matrix from pos, Euler XYZ rot, and scale."""
    R = _euler_xyz_to_matrix(rot)
    T = np.eye(4)
    T[:3, :3] = np.diag(scale) @ R
    T[:3, 3] = pos
    return T


@dataclass
class SceneNode:
    """A resolved instance in the scene tree."""
    name: str
    primitive: Optional[str]               # None for group nodes
    mesh: Optional[trimesh.Trimesh]        # None for group nodes
    local_transform: np.ndarray = field(default_factory=lambda: np.eye(4))
    world_transform: np.ndarray = field(default_factory=lambda: np.eye(4))
    parent: Optional["SceneNode"] = None
    children: list["SceneNode"] = field(default_factory=list)

    @property
    def world_aabb(self) -> tuple[np.ndarray, np.ndarray]:
        """World-space AABB as (min, max). Returns (zeros, zeros) if no mesh."""
        if self.mesh is None:
            return np.zeros(3), np.zeros(3)
        # Apply world transform to vertices
        verts = self.mesh.vertices @ self.world_transform[:3, :3].T + self.world_transform[:3, 3]
        return verts.min(axis=0), verts.max(axis=0)

    @property
    def world_aabb_extent(self) -> np.ndarray:
        lo, hi = self.world_aabb
        return hi - lo

    def to_dict(self) -> dict:
        lo, hi = self.world_aabb
        return {
            "name": self.name,
            "primitive": self.primitive,
            "pos": [round(float(v), 6) for v in self.world_transform[:3, 3]],
            "aabb_min": [round(float(v), 6) for v in lo],
            "aabb_max": [round(float(v), 6) for v in hi],
            "aabb_extent": [round(float(v), 6) for v in self.world_aabb_extent],
            "children": [c.to_dict() for c in self.children],
        }


class Scene:
    """A fully resolved scene ready for export or querying."""

    def __init__(self, name: str = "scene"):
        self.name = name
        self.nodes: list[SceneNode] = []
        self.library: Optional[Library] = None

    @classmethod
    def build(cls, layout: LayoutDoc, library: Library) -> "Scene":
        scene = cls(name=layout.name)
        scene.library = library
        for ln in layout.root:
            node = scene._build_node(ln, library, parent=None, world=np.eye(4))
            scene.nodes.append(node)
        return scene

    @classmethod
    def from_files(cls, library_path, layout_path) -> "Scene":
        lib = Library.from_yaml(library_path)
        layout = LayoutDoc.from_yaml(layout_path)
        return cls.build(layout, lib)

    def _build_node(self, ln: LayoutNode, library: Library,
                    parent, world: np.ndarray) -> SceneNode:
        local = _compose_transform(ln.pos, ln.rot, ln.scale)
        world = world @ local

        mesh = None
        if ln.primitive:
            prim = library.get(ln.primitive)
            mesh = prim.mesh.copy()

        name = ln.name or (ln.primitive or "group")
        sn = SceneNode(
            name=name,
            primitive=ln.primitive,
            mesh=mesh,
            local_transform=local,
            world_transform=world,
            parent=parent,
        )
        for child in ln.children:
            cn = self._build_node(child, library, parent=sn, world=world)
            sn.children.append(cn)
        return sn

    # --- export ---

    def to_trimesh_scene(self) -> trimesh.Scene:
        """Convert to a trimesh.Scene for export."""
        geometries: list[trimesh.Trimesh] = []
        transforms: list[np.ndarray] = []
        names: list[str] = []

        def _collect(sn: SceneNode):
            if sn.mesh is not None:
                geometries.append(sn.mesh)
                transforms.append(sn.world_transform)
                names.append(sn.name)
            _collect_children(sn)

        def _collect_children(sn: SceneNode):
            for c in sn.children:
                _collect(c)
            return

        for node in self.nodes:
            _collect(node)

        if not geometries:
            return trimesh.Scene()

        # Build named geometry dict
        geom_dict: dict[str, trimesh.Trimesh] = {}
        for i, (g, name) in enumerate(zip(geometries, names)):
            key = name
            if key in geom_dict:
                key = f"{name}_{i}"
            geom_dict[key] = g

        scene = trimesh.Scene()
        for i, (name, geom, tf) in enumerate(zip(names, geometries, transforms)):
            scene.add_geometry(geom, node_name=name, transform=tf)
        return scene

    def export_glb(self, path: str):
        """Export scene as a binary glTF (.glb) file."""
        ts = self.to_trimesh_scene()
        data = ts.export(file_type="glb")
        with open(path, "wb") as f:
            f.write(data)

    def export_gltf(self, path: str | Path):
        """Export scene as a .gltf file (with embedded .bin buffer)."""
        ts = self.to_trimesh_scene()
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        # trimesh writes to the same directory as the .gltf
        data = ts.export(file_type="gltf")
        # trimesh returns (json_bytes, bin_bytes) for gltf export
        if isinstance(data, tuple) or isinstance(data, list):
            gltf_json, gltf_bin = data
            # Rewrite buffer URI to embed as base64 (single file output)
            import base64
            b64 = base64.b64encode(gltf_bin).decode("ascii")
            import json as _json
            doc = _json.loads(gltf_json)
            if "buffers" in doc and doc["buffers"]:
                doc["buffers"][0]["uri"] = f"data:application/octet-stream;base64,{b64}"
            with open(path, "w") as f:
                _json.dump(doc, f, indent=2)
        elif isinstance(data, dict):
            # Multiple files — write the .gltf and embed buffers
            gltf_name = Path(path).name
            gltf_json = data.get(gltf_name, data.get("model.gltf", ""))
            import json as _json
            doc = _json.loads(gltf_json)
            for key, content in data.items():
                if key.endswith(".bin"):
                    import base64
                    b64 = base64.b64encode(content).decode("ascii")
                    uri = f"data:application/octet-stream;base64,{b64}"
                    for buf in doc.get("buffers", []):
                        if buf.get("uri") == key:
                            buf["uri"] = uri
            with open(path, "w") as f:
                _json.dump(doc, f, indent=2)
        else:
            with open(path, "wb") as f:
                f.write(data)

    # --- query ---

    def list_nodes(self) -> list[dict]:
        """Return all scene nodes as dicts (for AI agent consumption)."""
        result = []

        def _walk(nodes):
            for n in nodes:
                result.append(n.to_dict())
                _walk(n.children)

        _walk(self.nodes)
        return result

    def list_primitives(self) -> list[dict]:
        """Return all primitives in the library."""
        if self.library:
            return self.library.list_primitives()
        return []
