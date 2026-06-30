# glayout

A YAML-based 3D scene layout language — think **SVG for 3D**.

Declare primitive instances with transforms in a YAML file, resolve them against a library of mesh primitives, and export to **glTF/GLB**.

## Quick start

```bash
# List primitives in a library
python -m glayout.cli prims -l examples/library.yaml

# List all scene nodes with world-space AABBs (JSON or text)
python -m glayout.cli nodes -l examples/library.yaml -s examples/layout.yaml --json

# Export to GLB
python -m glayout.cli export -l examples/library.yaml -s examples/layout.yaml -o output.glb

# Convert an existing .glb mesh into a library entry
python -m glayout.cli convert -i mesh.glb -n statue -o lib_statue.yaml
```

## How it works

1. **library.yaml** — defines named primitives:
   - `builtin` shapes: `cube`, `sphere`, `cylinder`, `cone`, `capsule`, `plane`
   - `mesh` primitives: loaded from external `.glb`/`.gltf` files
   - Each primitive carries an AABB (axis-aligned bounding box)

2. **layout.yaml** — defines a scene tree of instances:
   - Each node references a primitive by name
   - Transform: `pos`, `rot` (Euler XYZ radians), `scale`
   - Nodes can have `children` (nested transforms)
   - Group nodes (no `primitive`) for organisation

3. **Export** — resolves all instances, applies hierarchical transforms, computes world AABBs, and exports a glTF/GLB file.

## library.yaml format

```yaml
primitives:
  cube:
    kind: builtin
    shape: cube
    size: [0.5, 0.5, 0.5]         # half-extents → 1×1×1 cube

  red_cube:
    kind: builtin
    shape: cube
    size: [0.5, 0.5, 0.5]
    color: [0.8, 0.1, 0.1]        # RGB 0.0–1.0

  wall:
    kind: builtin
    shape: box                    # alias for cube
    size: [2.0, 0.1, 1.5]         # 4×0.2×3 wall

  pillar:
    kind: builtin
    shape: cylinder
    radius: 0.25
    height: 2.0

  statue:                          # load from external mesh
    kind: mesh
    source: assets/statue.glb
```

### Builtin shapes

| Shape     | Parameters                    |
|-----------|-------------------------------|
| cube/box  | `size: [hx, hy, hz]` (half-extents) |
| sphere    | `radius: r`                   |
| cylinder  | `radius: r`, `height: h`     |
| cone      | `radius: r`, `height: h`     |
| capsule   | `radius: r`, `height: h`     |
| plane     | `size: [hx, hz]` (half-extents) |

## layout.yaml format

```yaml
name: "Level 1"

root:
  - primitive: floor
    name: ground
    pos: [0, 0, 0]

  - primitive: pillar
    name: central_pillar
    pos: [0, 1.0, 0]
    children:
      - primitive: sphere
        name: topper
        pos: [0, 1.2, 0]
        scale: [0.6, 0.6, 0.6]

  - name: walls                    # group node (no primitive)
    pos: [0, 1.5, 0]
    children:
      - primitive: wall
        name: wall_north
        pos: [0, 0, 5]
      - primitive: wall
        name: wall_east
        pos: [5, 0, 0]
        rot: [0, 1.5708, 0]       # 90° Y rotation
```

### Node properties

| Property   | Default      | Description                     |
|------------|--------------|---------------------------------|
| `name`     | primitive name or "group" | Instance name |
| `primitive`| (none — group node) | Library primitive to instantiate |
| `pos`      | `[0, 0, 0]`  | World-space position            |
| `rot`      | `[0, 0, 0]`  | Euler XYZ rotation (radians)    |
| `scale`    | `[1, 1, 1]`  | Per-axis scale                  |
| `children` | `[]`         | Child nodes (inherit transform) |

## Python API

```python
from glayout import Scene

# Build scene from files
scene = Scene.from_files("library.yaml", "layout.yaml")

# Query primitives (name + AABB — all an AI agent needs)
for p in scene.list_primitives():
    print(p["name"], p["aabb_min"], p["aabb_max"])

# Query scene nodes with world AABBs
for n in scene.list_nodes():
    print(n["name"], n["aabb_min"], n["aabb_max"])

# Export
scene.export_glb("output.glb")
```

## Project structure

```
proj_glayout/
├── glayout/
│   ├── __init__.py     # Public API
│   ├── library.py      # Primitive library parser + builtin mesh generation
│   ├── layout.py       # Layout YAML parser (scene tree)
│   ├── builder.py      # Scene builder (transforms, AABBs, export)
│   └── cli.py          # CLI: export, nodes, prims, convert
├── examples/
│   ├── library.yaml    # Example primitive library
│   ├── layout.yaml     # Example scene layout
│   └── demo_level.glb  # Compiled output
└── pyproject.toml
```

## Running

```bash
# Using the venv directly
/tmp/glayout_venv/bin/python -m glayout.cli prims -l examples/library.yaml
```
