#!/usr/bin/env python
"""End-to-end test for glayout: parse → build → export → verify."""
import sys
import os
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from glayout import Scene


def test_e2e():
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # Build scene from example files
    scene = Scene.from_files(
        os.path.join(base, "examples/library.yaml"),
        os.path.join(base, "examples/layout.yaml"),
    )

    # Verify primitives
    prims = scene.list_primitives()
    assert len(prims) == 11, f"Expected 11 primitives, got {len(prims)}"
    cube = [p for p in prims if p["name"] == "cube"][0]
    assert cube["aabb_extent"] == [1.0, 1.0, 1.0]
    print(f"✓ {len(prims)} primitives loaded")

    # Verify nodes (14 total: ground, pillar, topper, 4 corners, walls group,
    # 4 walls, 2 cones)
    nodes = scene.list_nodes()
    assert len(nodes) == 14, f"Expected 14 nodes, got {len(nodes)}"
    print(f"✓ {len(nodes)} scene nodes built")

    # Verify hierarchical transforms: pillar_topper should be above pillar
    topper = [n for n in nodes if n["name"] == "pillar_topper"][0]
    assert topper["aabb_min"][1] > 1.5, "Topper should be above y=1.5"
    print(f"✓ Hierarchical transforms correct (topper y_min={topper['aabb_min'][1]:.1f})")

    # Export to GLB
    with tempfile.NamedTemporaryFile(suffix=".glb", delete=False) as f:
        out_path = f.name
    scene.export_glb(out_path)
    assert os.path.getsize(out_path) > 0, "GLB file is empty"
    print(f"✓ Exported GLB ({os.path.getsize(out_path)} bytes)")

    # Verify GLB can be read back
    import trimesh
    v = trimesh.load(out_path, force="scene")
    assert len(v.geometry) == 13, f"Expected 13 meshes in GLB, got {len(v.geometry)}"
    print(f"✓ GLB verified ({len(v.geometry)} meshes read back)")

    os.unlink(out_path)
    print("\nAll tests passed!")


if __name__ == "__main__":
    test_e2e()
