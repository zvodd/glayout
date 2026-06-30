#!/usr/bin/env python
"""
glayout CLI — parse library + layout YAML, export to glTF/GLB, query AABBs.

Usage:
  glayout export  --library lib.yaml --layout scene.yaml --out scene.glb
  glayout nodes   --library lib.yaml --layout scene.yaml
  glayout prims   --library lib.yaml

  # Convert a .glb mesh into a library.yaml primitive entry:
  glayout convert --input mesh.glb --name statue --output lib_statue.yaml
"""
from __future__ import annotations
import sys
import json
import argparse
from pathlib import Path

import numpy as np
import trimesh
import yaml

from .library import Library
from .builder import Scene


def cmd_export(args):
    scene = Scene.from_files(args.library, args.layout)
    out = Path(args.out)
    if out.suffix.lower() == ".glb":
        scene.export_glb(str(out))
    elif out.suffix.lower() == ".gltf":
        scene.export_gltf(out)
    else:
        print(f"Unknown extension: {out.suffix}. Use .glb or .gltf", file=sys.stderr)
        sys.exit(1)
    print(f"Exported {len(scene.list_nodes())} nodes → {out}")


def cmd_nodes(args):
    scene = Scene.from_files(args.library, args.layout)
    nodes = scene.list_nodes()
    if args.json:
        print(json.dumps(nodes, indent=2))
    else:
        for n in nodes:
            indent = "  " * _depth(n)
            prim = f"[{n['primitive']}]" if n["primitive"] else "[group]"
            aabb = f"AABB({n['aabb_min']})→({n['aabb_max']})"
            print(f"{indent}{n['name']} {prim} pos={n['pos']} {aabb}")


def _depth(node_dict, _d=0):
    # Can't determine depth from flat dict, so we just return 0 for the flat list.
    # For tree printing, we'd need to walk tree — keeping simple for flat output.
    return 0


def cmd_prims(args):
    lib = Library.from_yaml(args.library)
    prims = lib.list_primitives()
    if args.json:
        print(json.dumps(prims, indent=2))
    else:
        for p in prims:
            aabb = f"AABB({p['aabb_min']})→({p['aabb_max']}) {p['aabb_extent']}"
            print(f"  {p['name']:20s} kind={p['kind']:8s} {aabb}")


def cmd_convert(args):
    """Convert a .glb/.gltf mesh into a library.yaml primitive entry."""
    path = Path(args.input)
    if not path.exists():
        print(f"Not found: {path}", file=sys.stderr)
        sys.exit(1)
    scene = trimesh.load(path, force="scene", process=False)
    meshes = list(scene.geometry.values())
    if not meshes:
        print(f"No meshes in {path}", file=sys.stderr)
        sys.exit(1)
    mesh = trimesh.util.concatenate(meshes)
    lo, hi = mesh.bounds[0], mesh.bounds[1]

    entry = {
        "primitives": {
            args.name: {
                "kind": "mesh",
                "source": str(path),
            }
        }
    }
    # Write YAML
    out_path = Path(args.output) if args.output else Path(f"lib_{args.name}.yaml")
    with open(out_path, "w") as f:
        yaml.dump(entry, f, default_flow_style=False, sort_keys=False)
    print(f"Primitive '{args.name}' → {out_path}")
    print(f"  source: {path}")
    print(f"  AABB min: {[round(float(v), 6) for v in lo]}")
    print(f"  AABB max: {[round(float(v), 6) for v in hi]}")


def main():
    p = argparse.ArgumentParser(
        prog="glayout",
        description="YAML-based 3D scene layout language → glTF exporter",
    )
    sub = p.add_subparsers(dest="command", required=True)

    # export
    pe = sub.add_parser("export", help="Export layout + library to glTF/GLB")
    pe.add_argument("--library", "-l", required=True)
    pe.add_argument("--layout", "-s", required=True)
    pe.add_argument("--out", "-o", required=True, help="Output .glb or .gltf path")
    pe.set_defaults(func=cmd_export)

    # nodes
    pn = sub.add_parser("nodes", help="List all scene nodes with world AABBs")
    pn.add_argument("--library", "-l", required=True)
    pn.add_argument("--layout", "-s", required=True)
    pn.add_argument("--json", action="store_true", help="Output as JSON")
    pn.set_defaults(func=cmd_nodes)

    # prims
    pp = sub.add_parser("prims", help="List primitives in library with AABBs")
    pp.add_argument("--library", "-l", required=True)
    pp.add_argument("--json", action="store_true")
    pp.set_defaults(func=cmd_prims)

    # convert
    pc = sub.add_parser("convert", help="Convert a .glb mesh into a library.yaml entry")
    pc.add_argument("--input", "-i", required=True, help="Input .glb or .gltf file")
    pc.add_argument("--name", "-n", required=True, help="Primitive name")
    pc.add_argument("--output", "-o", help="Output YAML path (default: lib_<name>.yaml)")
    pc.set_defaults(func=cmd_convert)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
