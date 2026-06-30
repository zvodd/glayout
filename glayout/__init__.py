"""
glayout — a YAML-based 3D scene layout language.

Think SVG for 3D: declare primitive instances with transforms in a YAML file,
resolve them against a library of mesh primitives, and export to glTF/GLB.

Quick start:
    from glayout import Scene
    scene = Scene.from_files("examples/library.yaml", "examples/layout.yaml")
    scene.export_glb("output.glb")
    for node in scene.nodes:
        print(node.name, node.world_aabb)
"""
from .library import Library, Primitive
from .layout import LayoutNode, LayoutDoc
from .builder import SceneNode, Scene

__all__ = [
    "Library", "Primitive",
    "LayoutNode", "LayoutDoc",
    "SceneNode", "Scene",
]
