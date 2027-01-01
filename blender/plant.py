"""Plants leaf by leaf: bilberry and heather for the heath in the scene and for the tufts that the page puts up round your feet, and flowers for the boxes on the deck."""
import math

import bpy
from mathutils import Vector


def bush(kind, chance):
    """A small plant with stems: bilberry with oval leaves on crooked twigs, or heather with upright shoots full of tiny ones."""
    heather = kind == "heather bush"
    verts, faces, shades = [], [], []

    def stem(a, b, thick):
        side = Vector((b - a).cross(Vector((chance.gauss(0, 1), chance.gauss(0, 1), chance.gauss(0, 1))))).normalized() * thick / 2
        verts.extend([a - side, a + side, b + side * 0.7, b - side * 0.7])
        faces.append(tuple(range(len(verts) - 4, len(verts))))
        shades.append(0)

    def leaf(at, way, long, wide, shade):
        way = way.normalized()
        side = way.cross(Vector((chance.gauss(0, 0.5), chance.gauss(0, 0.5), 1))).normalized() * wide / 2
        n = len(verts)
        verts.extend([at, at + way * long * 0.35 + side, at + way * long * 0.75 + side * 0.8, at + way * long, at + way * long * 0.75 - side * 0.8, at + way * long * 0.35 - side])
        faces.append(tuple(range(n, n + 6)))
        shades.append(shade)

    def grow(at, way, long, level):
        steps = 5 if heather else 4
        for n in range(steps):
            way = (way + Vector((chance.gauss(0, 0.16), chance.gauss(0, 0.16), 0.10 if heather else 0.04))).normalized() if heather else (way + Vector((chance.gauss(0, 0.38), chance.gauss(0, 0.38), chance.gauss(0.08, 0.2)))).normalized()
            end = at + way * long / steps
            stem(at, end, (0.0026 if heather else 0.0022) * (0.75 ** level))
            if heather:
                for k in range(15 if n > 0 else 4):
                    a = chance.uniform(0, 6.28)
                    leaf(at.lerp(end, chance.random()), Vector((math.cos(a), math.sin(a), chance.uniform(0.5, 1.4))), chance.uniform(0.006, 0.012), 0.0042, 4 if n == steps - 1 and chance.random() < 0.14 else chance.choice((1, 1, 2, 3)))
            elif n > 0 or level:
                for k in range(3):
                    a = chance.uniform(0, 6.28)
                    leaf(at.lerp(end, (k + chance.random()) / 3), Vector((math.cos(a), math.sin(a), chance.uniform(-0.1, 0.7))), chance.uniform(0.016, 0.029), chance.uniform(0.010, 0.016), chance.choice((1, 2, 2, 3)))
            if level < (1 if heather else 2) and n >= 1 and chance.random() < 0.85:
                a = chance.uniform(0, 6.28)
                grow(end, (way * 0.7 + Vector((math.cos(a), math.sin(a), 0.35)) * 0.6).normalized(), long * chance.uniform(0.35, 0.6), level + 1)
            at = end

    for _ in range(26 if heather else 13):
        a, r = chance.uniform(0, 6.28), 0.07 * math.sqrt(chance.random())
        grow(Vector((r * math.cos(a), r * math.sin(a), -0.01)), Vector((math.cos(a) * 0.45, math.sin(a) * 0.45, 1)).normalized(), chance.uniform(0.15, 0.26) if heather else chance.uniform(0.17, 0.29), 0)
    mesh = bpy.data.meshes.new(kind)
    mesh.from_pydata([tuple(v) for v in verts], [], faces)
    # stems first, then three greens, and for heather the first flowers
    for number, colour in enumerate([(0.14, 0.09, 0.055), (0.06, 0.085, 0.028), (0.10, 0.145, 0.045), (0.17, 0.20, 0.07), (0.34, 0.16, 0.23)] if heather else [(0.12, 0.10, 0.04), (0.07, 0.14, 0.03), (0.12, 0.22, 0.05), (0.20, 0.30, 0.08)]):
        mat = bpy.data.materials.new(f"{kind} {number}")
        mat.use_nodes = True
        mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*colour, 1)
        mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index", shades)
    return mesh


def flowers(colours, chance, stems=7):
    """A plant for a box on a deck: a cushion of oval leaves, and flowers with a ring of petals standing over it. `colours` is for the petals and for the middle."""
    verts, faces, shades = [], [], []

    def leaf(at, way, long, wide, shade, up=Vector((0, 0, 1))):
        way = way.normalized()
        side = way.cross(up).normalized() * wide / 2
        n = len(verts)
        verts.extend([at, at + way * long * 0.45 + side, at + way * long, at + way * long * 0.45 - side])
        faces.append((n, n + 1, n + 2, n + 3))
        shades.append(shade)

    for _ in range(170):
        a, r, h = chance.uniform(0, 6.28), 0.15 * math.sqrt(chance.random()), chance.uniform(0.0, 0.14)
        out = Vector((math.cos(a), math.sin(a), chance.uniform(0.0, 0.7)))
        leaf(Vector((r * math.cos(a), r * math.sin(a), h * (1.15 - r * 3))), out, chance.uniform(0.03, 0.055), chance.uniform(0.016, 0.026), chance.choice((0, 0, 1)))
    for _ in range(stems):
        a, r = chance.uniform(0, 6.28), 0.12 * math.sqrt(chance.random())
        top = Vector((r * math.cos(a) * 1.15, r * math.sin(a) * 1.15, chance.uniform(0.14, 0.22)))
        face = Vector((math.cos(a) * 0.5, math.sin(a) * 0.5, 1)).normalized()  # a flower looks up, and a little outward
        u = face.cross(Vector((0.3, 0.9, 0.1))).normalized()
        v = face.cross(u)
        for k in range(8):
            b = k * math.pi / 4 + chance.uniform(-0.1, 0.1)
            leaf(top, u * math.cos(b) + v * math.sin(b) + face * 0.25, chance.uniform(0.019, 0.025), 0.013, 2, face)
        for k in range(4):
            b = k * math.pi / 2
            leaf(top + face * 0.003, u * math.cos(b) + v * math.sin(b) + face * 0.5, 0.008, 0.009, 3, face)
        leaf(top, -top + Vector((top.x * 0.6, top.y * 0.6, 0)), top.z, 0.004, 1, Vector((1, 0.2, 0)))  # its stem
    mesh = bpy.data.meshes.new("flowers")
    mesh.from_pydata([tuple(q) for q in verts], [], faces)
    for number, colour in enumerate([(0.05, 0.11, 0.025), (0.10, 0.19, 0.05), *colours]):
        mat = bpy.data.materials.new(f"flowers {number}")
        mat.use_nodes = True
        mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*colour, 1)
        mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index", shades)
    return mesh
