"""The land across the bay for the page cabin.html: few triangles, one picture with the daylight in it, and every tree as a number of a small sheet. web_model.py calls this for its jobs that begin with `far`.

  far        the land that is seen from the plot, the islets, all houses: one shape and one picture. As fine as it looks from the plot: close by and in the open more than far off and under trees
  far-wide   the rest of the square of 2.5 km and the land out to 14 km, seen from the air: their shapes, and a picture of each from straight above
  far-trees  every kind of tree there from a few sides, and where they all stand
"""
import math
import time

import bpy
import numpy as np

import fewer
import forest
import in_sight
import new_site
import surroundings as su

PLOT = np.array([-6.0, 8.0])  # the middle of where people stand
SCREEN = 1150.0  # how many points of a laptop's screen a radian takes up
SIZE = 2048  # of the picture


def _far(x, y):
    return np.maximum(np.hypot(x - PLOT[0], y - PLOT[1]) - 28, 20)


# ---------- shapes ----------
def _page_land():
    """The land that is seen from the plot in triangles: x, y, z of the corners, faces, and for every face if it lies in the open."""
    gx, gy, low, kind, _, there = su.close_ground()
    open_ = np.repeat(np.repeat(su._mask("open"), 2, 0), 2, 1)
    z = su.met(gx, gy, low)  # as close_land() has it along the ground that the model has itself
    out = []
    for x0, y0, step, n, first, last, coarse in ((-512, -320, 1, 2049, 0, 462, 11), (gx[0] - 0.25, gy[0] - 0.25, 2, 4097, 455, 9999, 13)):  # every half metre near by, every metre further off
        i0, j0 = round((x0 - gx[0]) * 2), round((y0 - gy[0]) * 2)
        rows, columns = np.clip(j0 + np.arange(n) * step, 0, len(gy) - 1), np.clip(i0 + np.arange(n) * step, 0, len(gx) - 1)
        inside = np.logical_and.outer((j0 + np.arange(n) * step) < len(gy), (i0 + np.arange(n) * step) < len(gx)) & np.logical_and.outer((j0 + np.arange(n) * step) >= 0, (i0 + np.arange(n) * step) >= 0)
        cut = np.ix_(rows, columns)
        h, t, o = z[cut], there[cut] & inside, open_[cut]
        r = np.hypot(*np.meshgrid(gx[columns] - PLOT[0], gy[rows] - PLOT[1]))
        allowed = np.maximum(r - 28, 60) / SCREEN * np.where(o, 1.3, coarse)
        allowed[~t | (r < first) | (r > last)] = 1e6
        f = fewer.triangles(np.where(t, h, 0), allowed)
        c = np.stack([f // n, f % n], -1).mean(1).round().astype(int).clip(0, n - 1)
        f = f[t[c[:, 0], c[:, 1]] & (r[c[:, 0], c[:, 1]] >= first) & (r[c[:, 0], c[:, 1]] <= last)]
        ok = t.ravel()[f].all(1)
        used, f = fewer.compact(f, ok)
        row, column = used // n, used % n
        place = np.column_stack([gx[columns[column]], gy[rows[row]], h[row, column]])
        place[:, 2] -= su._sunk(place[:, 0], place[:, 1])
        rough = _object("rough land", place, f, [])  # cut along a grid there are more triangles than it takes: now those go that change least
        place, f, _ = _thinned(rough, 0.58)
        bpy.data.objects.remove(rough)
        middle = place[f].mean(1)
        i, j = np.clip(((middle[:, 0] - gx[0]) * 2).round().astype(int), 0, len(gx) - 1), np.clip(((middle[:, 1] - gy[0]) * 2).round().astype(int), 0, len(gy) - 1)
        out.append((place, f[:, [0, 2, 1]] if _down(place, f) else f, open_[j, i]))
    return out


def _down(place, f):
    a, b, c = (place[f[:, k]] for k in range(3))
    return np.median((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]) < 0


def _object(name, place, faces, mats, slots=None):
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(place))
    mesh.vertices.foreach_set("co", np.asarray(place, "f4").ravel())
    mesh.loops.add(faces.size)
    mesh.loops.foreach_set("vertex_index", faces.astype("i4").ravel())
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start", np.arange(0, faces.size, 3, dtype="i4"))
    for mat in mats:
        mesh.materials.append(mat)
    if slots is not None:
        mesh.polygons.foreach_set("material_index", slots.astype("i4"))
    mesh.update(calc_edges=True)
    mesh.shade_smooth()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _triangles_of(obj):
    """Corners and triangles of an object as it is drawn, and which material each has."""
    shown = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = shown.to_mesh()
    mesh.calc_loop_triangles()
    place, index, slot = np.empty(len(mesh.vertices) * 3, "f4"), np.empty(len(mesh.loop_triangles) * 3, "i4"), np.empty(len(mesh.loop_triangles), "i4")
    mesh.vertices.foreach_get("co", place)
    mesh.loop_triangles.foreach_get("vertices", index)
    mesh.loop_triangles.foreach_get("material_index", slot)
    place = place.reshape(-1, 3) @ np.array(obj.matrix_world.to_3x3()).T + np.array(obj.matrix_world.translation)
    shown.to_mesh_clear()
    return place, index.reshape(-1, 3), slot


def _thinned(obj, share, free=None):
    """An object with fewer triangles. `free` says of every corner if it may go; without it they all may."""
    fewer_ = obj.modifiers.new("fewer", "DECIMATE")
    fewer_.ratio = share
    if free is not None:
        group = obj.vertex_groups.new(name="free")
        group.add(np.flatnonzero(free).tolist(), 1.0, "REPLACE")
        fewer_.vertex_group = group.name
    out = _triangles_of(obj)
    obj.modifiers.remove(fewer_)
    return out


def _corners(obj):
    place = np.empty(len(obj.data.vertices) * 3, "f4")
    obj.data.vertices.foreach_get("co", place)
    return place.reshape(-1, 3) @ np.array(obj.matrix_world.to_3x3()).T + np.array(obj.matrix_world.translation)


# ---------- what can show from the plot ----------
def _far_trees():
    """The far trees as they stand, and for the shape of each how far its twigs reach and how high it is."""
    objects = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.name.split(".")[0] in forest.KINDS]
    spread = {}
    for mesh in {o.data.name: o.data for o in objects}.values():
        at = np.empty(len(mesh.vertices) * 3, "f4")
        mesh.vertices.foreach_get("co", at)
        at = at.reshape(-1, 3)
        spread[mesh.name] = float(np.quantile(np.hypot(at[:, 0], at[:, 1]), 0.9995)), float(at[:, 2].max())
    return objects, spread


def _in_sight():
    """For every far tree and every corner of the cloth, whether it can show from the plot; and the same test for other places: rows of x, y, z and half a width."""
    scene = bpy.context.scene
    objects, spread = _far_trees()
    rows = np.array([(*o.matrix_world.translation, o.scale.x * spread[o.data.name][0], o.scale.z * spread[o.data.name][1]) for o in objects])
    cloth, land = _corners(scene.objects["far cloth"]), _corners(scene.objects["far land"])
    square = np.round((land[:, :2] - land[:, :2].min(0)) * 2).astype(int)
    land = land[(square % 4 == 0).all(1)]  # every 2 m is enough
    ours = np.stack(np.meshgrid(np.arange(su.BOX[0], su.BOX[2], 4), np.arange(su.BOX[1], su.BOX[3], 4)), -1).reshape(-1, 2)
    blocking = np.concatenate([
        np.column_stack([land, np.full(len(land), 1.0)]),
        np.column_stack([cloth[:, :2], cloth[:, 2] - 2, np.full(len(cloth), 2.5)]),
        np.column_stack([rows[:, :2], rows[:, 2] + 0.85 * rows[:, 4], 0.6 * rows[:, 3]]),  # a crown lets you look through near its rim and its top
        np.column_stack([ours, np.maximum(new_site.national(ours[:, 0], ours[:, 1]), 0), np.full(len(ours), 2.0)]),
    ])
    places = in_sight.eyes(new_site.national)
    test = lambda things: in_sight.over_all_nearer(things, blocking, places)
    return test(np.column_stack([rows[:, :2], rows[:, 2] + rows[:, 4], rows[:, 3]])) | su._on_islets(rows[:, 0], rows[:, 1]), test(np.column_stack([cloth, np.full(len(cloth), 2.5)])), test


def _near_by(at):
    """A number for every spot, so that spots with numbers close to each other lie close together."""
    def apart(v):  # a 0 between all the bits
        for shift, mask in ((8, 0x00FF00FF), (4, 0x0F0F0F0F), (2, 0x33333333), (1, 0x55555555)):
            v = (v | v << shift) & mask
        return v

    q = ((at[:, :2] - at[:, :2].min(0)) / 2).astype("i8") & 0xFFFF
    return apart(q[:, 0]) | apart(q[:, 1]) << 1


# ---------- a place in the picture for every face ----------
def _pieces(faces, group):
    """Faces that hang together and are of the same group get the same number."""
    edges = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), 1)
    owner = np.tile(np.arange(len(faces)), 3)
    key = edges[:, 0].astype("i8") * (faces.max() + 1) + edges[:, 1]
    order = np.argsort(key, kind="stable")
    key, owner = key[order], owner[order]
    same = np.flatnonzero((key[1:] == key[:-1]) & (group[owner[1:]] == group[owner[:-1]]))
    a, b = owner[same], owner[same + 1]
    label = np.arange(len(faces))
    while True:
        low = np.minimum(label[a], label[b])
        new = label.copy()
        np.minimum.at(new, a, low)
        np.minimum.at(new, b, low)
        new = new[new]
        if (new == label).all():
            return np.unique(label, return_inverse=True)[1]
        label = new


def lay_out(place, faces, fine, land, size=SIZE, rim=2):
    """Cuts a surface into pieces that are nearly flat, and packs them into a square picture. `fine` is how many points a metre of every face should get, next to the others, and `land`
    is true for ground, where a face goes with the slope round it, so that a bank of rock is one piece and not hundreds.
    Returns the place in the picture of the three corners of every face, and how many points a metre gets where `fine` is 1."""
    p = place[faces]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])  # as long as the face is large
    middle = p.mean(1)
    cell = np.unique(np.floor(middle / 5.0).astype(int), axis=0, return_inverse=True)[1].ravel()
    slope = np.stack([np.bincount(cell, n[:, k]) for k in range(3)], 1)[cell]
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    slope /= np.maximum(np.linalg.norm(slope, axis=1, keepdims=True), 1e-12)
    way = np.round(np.arctan2(slope[:, 1], slope[:, 0]) / (math.pi / 4)) * math.pi / 4
    towards = np.where(np.abs(slope[:, 2:]) > 0.56, (0.0, 0.0, 1.0), np.column_stack([np.cos(way), np.sin(way), np.zeros(len(n))]))
    n = np.where((land & ((n * towards).sum(1) > 0.30))[:, None], slope, n)  # but not one that would be seen nearly edge on
    level = np.abs(n[:, 2]) > 0.56
    way = np.round(np.arctan2(n[:, 1], n[:, 0]) / (math.pi / 4)).astype(int) % 8
    step = np.round(np.log2(np.maximum(fine, 1e-3)) * 2).astype(int)  # pieces are as fine all over
    wide = np.where(fine > 1.5, 24.0, 72.0)
    tile = np.floor(middle[:, :2] / wide[:, None]).astype(int)
    group = np.unique(np.column_stack([np.where(level, 8 + (n[:, 2] < 0), way), step, tile, fine > 1.5]), axis=0, return_inverse=True)[1].ravel()
    piece = _pieces(faces, group)
    count = piece.max() + 1
    angle = way * math.pi / 4
    u = np.where(level[:, None], p[..., 0], -p[..., 0] * np.sin(angle)[:, None] + p[..., 1] * np.cos(angle)[:, None])
    v = np.where(level[:, None], p[..., 1], p[..., 2])
    density = 2.0 ** (step / 2)
    u, v = u * density[:, None], v * density[:, None]
    low_u, high_u, low_v, high_v = (np.full(count, s * 1e9) for s in (1, -1, 1, -1))
    for k in range(3):
        np.minimum.at(low_u, piece, u[:, k]), np.maximum.at(high_u, piece, u[:, k]), np.minimum.at(low_v, piece, v[:, k]), np.maximum.at(high_v, piece, v[:, k])
    tall_wide = np.stack([high_u - low_u, high_v - low_v], 1)
    turned = tall_wide[:, 1] > tall_wide[:, 0]  # every piece lies on its longer side
    box = np.where(turned[:, None], tall_wide[:, ::-1], tall_wide)

    def packed(scale):
        cells = np.ceil(box * scale).astype(int) + 2 * rim
        order = np.argsort(-cells[:, 1], kind="stable")
        at = np.zeros((count, 2), int)
        x = y = high = 0
        for k in order.tolist():
            w, h = cells[k]
            if w > size:
                return None
            if x + w > size:
                x, y, high = 0, y + high, 0
            if y + h > size:
                return None
            at[k], x, high = (x, y), x + w, max(high, h)
        return at

    low, high = 0.02, 60.0
    for _ in range(22):
        scale = math.sqrt(low * high)
        if packed(scale) is None:
            high = scale
        else:
            low = scale
    at = packed(low)
    u, v = (u - low_u[piece][:, None]) * low, (v - low_v[piece][:, None]) * low
    u, v = np.where(turned[piece][:, None], v, u), np.where(turned[piece][:, None], u, v)
    spot = np.stack([u + at[piece, 0][:, None] + rim, v + at[piece, 1][:, None] + rim], -1) / size
    print(f"  {count} pieces, {low:.2f} points a metre where 1 was asked for, {100 * (((u.max(1) - u.min(1)) * (v.max(1) - v.min(1))) / 2).sum() / size**2:.0f} % of the picture used")
    return spot.astype("f4"), low, piece


# ---------- materials that read a map instead of the points of the fine land ----------
def _maps(size=None):
    """What the ground is made of and its tone, as pictures from above: the page's triangles are too large to keep it in their corners."""
    gx, gy, low, kind, tone, there = su.close_ground()
    shade = su.ground_tone(kind, tone)
    woods = np.zeros((su.SIDE, su.SIDE), "f4")
    woods[su._mask("keep")] = su.raw["woods"] / 15
    west, south, cell = su.raw["islets_at"]
    rock = su.raw["islets_kind"] == su.ROCK
    one = lambda name, rgba, box: (_image(name, rgba), box)
    square = (su.X0, su.Y0, su.X0 + su.SIDE, su.Y0 + su.SIDE)
    small = (west, south, west + cell * rock.shape[1], south + cell * rock.shape[0])
    solid = lambda *channels: np.stack([np.broadcast_to(np.asarray(c, "f4"), channels[0].shape) for c in channels], -1)
    return {"far land": {"kinds": one("far kinds", solid(kind == su.ROCK, kind == su.GRASS, kind == su.GRAVEL, 1.0), square), "woods": one("far woods", solid(woods, woods, woods, 1.0), square), "own tone": one("far tone", np.concatenate([shade / 2, np.ones((*shade.shape[:2], 1), "f4")], -1), square)},
            "far islets": {"kinds": one("islet kinds", solid(rock, 0.0, 0.0, 1.0), small), "woods": None, "own tone": one("islet tone", solid(*[su.islet_tone(rock) / 2] * 3, 1.0), small)}}


def _image(name, rgba):
    image = bpy.data.images.new(name, rgba.shape[1], rgba.shape[0], float_buffer=False, alpha=False)
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(np.clip(rgba, 0, 1).astype("f4").ravel())
    return image


def _reading(mat, maps, name):
    """A copy of the material of the far land that reads these maps."""
    made = mat.copy()
    made.name = name
    tree = made.node_tree
    place = tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"]

    def sample(entry):
        image, (x0, y0, x1, y1) = entry
        lie = tree.nodes.new("ShaderNodeMapping")
        lie.vector_type = "POINT"
        lie.inputs["Location"].default_value = (-x0 / (x1 - x0), -y0 / (y1 - y0), 0)
        lie.inputs["Scale"].default_value = (1 / (x1 - x0), 1 / (y1 - y0), 0)
        tree.links.new(place, lie.inputs["Vector"])
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image, tex.extension, tex.interpolation = image, "EXTEND", "Linear"
        tree.links.new(lie.outputs[0], tex.inputs["Vector"])
        return tex.outputs["Color"]

    split = tree.nodes.new("ShaderNodeSeparateColor")
    tree.links.new(sample(maps["kinds"]), split.inputs[0])
    for node in [n for n in tree.nodes if n.type == "ATTRIBUTE"]:
        field = node.attribute_name
        for out in node.outputs:
            for link in list(out.links):
                end = link.to_socket
                if field in ("rock", "grass", "gravel"):
                    tree.links.new(split.outputs[("rock", "grass", "gravel").index(field)], end)
                elif maps.get(field):
                    source = sample(maps[field])
                    if field == "own tone":  # kept at half its size, so that it can also be lighter than usual
                        twice = tree.nodes.new("ShaderNodeVectorMath")
                        twice.operation, twice.inputs[3].default_value = "SCALE", 2.0
                        tree.links.new(source, twice.inputs[0])
                        source = twice.outputs[0]
                    tree.links.new(source, end)
                else:
                    tree.links.remove(link)
                    end.default_value = (1, 1, 1, 1) if field == "own tone" else 0.0
    return made


def page_shape():
    """Everything that goes into the one picture, as one object with its places in it, and the dark windows apart."""
    started, scene = time.time(), bpy.context.scene
    parts = []  # corners, faces, how fine, material
    maps = _maps()
    land, islet = scene.objects["far land"], scene.objects["far islets"]
    shore = _reading(land.data.materials[0], maps["far land"], "far land from maps")
    for place, faces, open_ in _page_land():
        m = place[faces].mean(1)
        parts.append((place, faces, np.where(open_, 1.25, 0.16) * 1000 / (_far(m[:, 0], m[:, 1]) + 40), shore))
    place, faces, _ = _thinned(islet, 0.10)
    parts.append((place, faces, np.full(len(faces), 14.0), _reading(islet.data.materials[0], maps["far islets"], "far islets from maps")))
    for stone in [o for o in scene.objects if o.name.startswith("far stone")]:
        place, faces, _ = _thinned(stone, 0.22)
        a, b, c = (place[faces[:, k]] - place.mean(0) for k in range(3))
        if (a * np.cross(b, c)).sum() < 0:  # the light is taken on the side a face looks to, and these look inwards
            faces = faces[:, ::-1]
        parts.append((place, faces, np.full(len(faces), 14.0), stone.data.materials[0]))
    homes = scene.objects["far houses"]
    place, faces, _ = _triangles_of(homes)
    m, seen = place[faces].mean(1), np.empty(len(homes.data.polygons), "f4")
    homes.data.attributes["seen"].data.foreach_get("value", seen)
    homes.data.calc_loop_triangles()
    owner = np.empty(len(homes.data.loop_triangles), "i4")
    homes.data.loop_triangles.foreach_get("polygon_index", owner)
    seen = seen[owner] > 0.5
    parts.append((place, faces, np.where(seen, 2.2 * 1000 / (_far(m[:, 0], m[:, 1]) + 40), 0.9), homes.data.materials[0]))
    mats = list(dict.fromkeys(part[3] for part in parts))
    land_ = np.concatenate([np.full(len(part[1]), k < len(parts) - 1) for k, part in enumerate(parts)])  # all but the houses, which come last
    first = np.cumsum([0] + [len(part[0]) for part in parts])
    place, faces = np.concatenate([part[0] for part in parts]), np.concatenate([part[1] + n for part, n in zip(parts, first)])
    fine, slots = np.concatenate([part[2] for part in parts]) * np.where(place[faces][..., 2].max(1) < 0, 0.35, 1.0), np.concatenate([np.full(len(part[1]), mats.index(part[3])) for part in parts])
    spot, scale, piece = lay_out(place, faces, fine, land_)
    order = np.lexsort((_near_by(place[faces].mean(1)), piece, ~land_))  # what lies together in the picture and on the ground comes together in the file, which then zips to half the size
    faces, slots, spot, piece, land_ = faces[order], slots[order], spot[order], piece[order], land_[order]
    one = _object("far", place, faces, mats, slots)
    tones = homes.data.attributes["own tone"]  # the houses have a colour for every face, which the triangles take over
    colour = np.empty(len(homes.data.polygons) * 4, "f4")
    tones.data.foreach_get("color", colour)
    all_ = np.ones((len(faces), 4), "f4")
    all_[-len(owner) :] = colour.reshape(-1, 4)[owner]
    all_ = all_[order]
    one.data.attributes.new("own tone", "FLOAT_COLOR", "FACE").data.foreach_set("color", all_.ravel())
    one.data.polygons.foreach_set("use_smooth", land_)
    layer = one.data.uv_layers.new(name="bake")
    layer.uv.foreach_set("vector", spot.ravel())
    one.data.uv_layers.active = layer
    print(f"  far: {len(faces)} triangles, {len(place)} corners, {time.time() - started:.0f} s")
    return one, piece


# ---------- the jobs ----------
def far(w):
    """The light on the land across the bay, in one picture. `w` is web_model.py, whose tools this uses."""
    started, scene = time.time(), bpy.context.scene
    w.stage("whole")
    samples = min(w.args.samples, 256)  # from so far off more cannot be seen
    w.use_gpu(samples)
    w.WATER.hide_render = True
    for modifier in list(w.GROUND[0].modifiers):  # the grass
        w.GROUND[0].modifiers.remove(modifier)
    su.clear_air()
    one, piece = page_shape()
    panes = scene.objects["far panes"]
    np.savez(w.OUT / "far-dark.npz", **w.shape(panes, uv=False, normal=True))
    for obj in [scene.objects["far land"], scene.objects["far islets"], scene.objects["far houses"], panes, *(o for o in scene.objects if o.name.startswith("far stone"))]:
        obj.hide_render = True  # the same things with more triangles
    everything = [o for o in scene.objects if o.type == "MESH" and not o.hide_render]
    for obj in everything:
        obj.hide_render = obj != one
    colour = w.halved(w.pixels(w.paint(one, "colour", SIZE * 2, 6, {"COLOR"}))[..., :3]).astype("f2")
    for obj in everything:
        obj.hide_render = False
    light = w.smooth(w.paint(one, "light", SIZE, samples, {"DIRECT", "INDIRECT"}), _guide(one, piece)).astype("f2")
    whole, owner = w.shape(one), np.empty(len(one.data.loop_triangles), "i4")
    one.data.loop_triangles.foreach_get("polygon_index", owner)
    slot = np.empty(len(one.data.polygons), "i4")
    one.data.polygons.foreach_get("material_index", slot)
    land_ = (slot == 0)[owner]
    np.savez(w.OUT / "far.npz", colour=colour, light=light, glow=np.zeros((SIZE // 2, SIZE // 2, 3), "f2"), rows=whole["rows"], index=whole["index"].reshape(-1, 3)[land_].ravel(), things=whole["index"].reshape(-1, 3)[~land_].ravel())
    print(f"PIECE far {len(one.data.polygons)} faces, {time.time() - started:.0f} s")


def _guide(obj, piece):
    """A picture with a colour of its own for every piece, so that the grain is not smoothed away across their edges."""
    spot = np.empty(len(obj.data.loops) * 2, "f4")
    obj.data.uv_layers["bake"].uv.foreach_get("vector", spot)
    spot = spot.reshape(-1, 3, 2) * SIZE
    count, rng = piece.max() + 1, np.random.default_rng(3)
    low, high = np.full((count, 2), 1e9), np.full((count, 2), -1e9)
    for k in range(3):
        for c in range(2):
            np.minimum.at(low[:, c], piece, spot[:, k, c]), np.maximum.at(high[:, c], piece, spot[:, k, c])
    low, high = np.floor(low - 1).clip(0).astype(int), np.ceil(high + 1).astype(int)
    rgba = np.ones((SIZE, SIZE, 4), "f4")
    for (x0, y0), (x1, y1), tone in zip(low, high, rng.uniform(0.15, 0.95, (count, 3))):
        rgba[y0:y1, x0:x1, :3] = tone
    image = bpy.data.images.new("far pieces", SIZE, SIZE, float_buffer=True, alpha=False)
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(rgba.ravel())
    return image


WIDE, ROUND = (su.X0, su.Y0, su.X0 + su.SIDE, su.Y0 + su.SIDE), (-14100.0, -14100.0, 14100.0, 14100.0)


def far_wide(w):
    """What is only seen from the air: its shape, and pictures of it from straight above with the trees on it."""
    started, scene = time.time(), bpy.context.scene
    w.stage("whole")
    w.use_gpu(64)
    su.clear_air()
    _, shows, test = _in_sight()
    for name, source, share in (("square", ["far cloth"], 0.05 + shows.mean()), ("round", ["far round", "far gap"], 0.32)):
        place, faces, n = [], [], 0
        for obj in source:
            p, f, _ = _thinned(scene.objects[obj], share, ~shows if obj == "far cloth" else None)  # the hills that can show over the woods stay as they are
            place.append(p), faces.append(f + n)
            n += len(p)
        place, faces = np.concatenate(place), np.concatenate(faces)
        half = np.zeros(len(place))
        np.maximum.at(half, faces.ravel(), np.repeat(np.linalg.norm(np.ptp(place[faces][..., :2], axis=1), axis=1) / 2, 3))
        show = test(np.column_stack([place, half]))[faces].any(1)
        faces = faces[np.lexsort((_near_by(place[faces].mean(1)), ~show))]  # first those that can show from the plot, the only ones that are drawn there; neighbours together, which zips better
        np.savez(w.OUT / f"far-ground-{name}.npz", rows=place.astype("f4"), index=faces.ravel().astype("u4"), shown=3 * show.sum())
        print(f"PIECE far-ground-{name} {len(faces)} triangles, {show.sum()} of them can show from the plot")
    w.WATER.hide_render = True
    camera = scene.camera
    for name, (x0, y0, x1, y1), size in (("square", WIDE, 1000), ("round", ROUND, 1024)):
        camera.data.type, camera.data.clip_start, camera.data.clip_end = "ORTHO", 1, 3000
        camera.rotation_euler, camera.location, camera.data.ortho_scale = (0, 0, 0), ((x0 + x1) / 2, (y0 + y1) / 2, 1500), x1 - x0
        seen = w.picture(f"far-above-{name}", 2 * size, 2 * size, 48, alpha=True)
        light = w.halved(seen[..., :3]) / np.maximum(w.halved(seen[..., 3:]), 0.02)
        np.savez(w.OUT / f"far-above-{name}.npz", light=_run_out(light, w.halved(seen[..., 3:])[..., 0] > 0.3).astype("f2"), window=np.array([x0, y0, x1, y1]))
        print(f"PIECE far-above-{name} {light.shape}, {time.time() - started:.0f} s")


def _run_out(light, known):
    """Lets the colours along the shore run out over the water, so that no dark rim is mixed in there."""
    light, weight = np.where(known[..., None], light, 0), known.astype("f4")[..., None]
    for step in (1, 2, 4, 8):
        total, share = light * weight, weight.copy()
        for axis in (0, 1):
            total = total + np.roll(total, step, axis) + np.roll(total, -step, axis)
            share = share + np.roll(share, step, axis) + np.roll(share, -step, axis)
        light, weight = np.where(weight > 0, light, total / np.maximum(share, 1e-6)), np.maximum(weight, (share > 0).astype("f4"))
    return light


SHEET = [("far pine", 0), ("far pine", 1), ("far pine", 2), ("tall pine", 0), ("tall pine", 1), ("tall pine", 2), ("low pine", 0), ("low pine", 1), ("spruce", 0), ("oak", 0), ("oak", 1), ("oak", 2), ("aspen", 0), ("aspen", 1), ("far birch", 0), ("far bush", 0)]
TILE, TURNS = (176, 256), 5


def far_trees(w):
    """Every kind of far tree from five sides, and where they stand: x, y, foot, which of SHEET, how wide and how high next to its picture, its tone, how much light reaches it, and whether it can show from the plot."""
    started, scene = time.time(), bpy.context.scene
    w.use_gpu(48)
    su.clear_air()
    objects, spread = _far_trees()
    shapes = {}
    for o in objects:
        shapes.setdefault(o.name.split(".")[0], {}).setdefault(o.data.name, o.data)
    shapes = {kind: [by[k] for k in sorted(by)] for kind, by in shapes.items()}
    columns = [(kind, shapes[kind][k % len(shapes[kind])]) for kind, k in SHEET]
    column = {}
    for kind, meshes in shapes.items():
        mine = [n for n, (k, _) in enumerate(SHEET) if k == kind] or [n for n, (k, _) in enumerate(SHEET) if k == "far bush"]  # a juniper is a bush from here
        for k, mesh in enumerate(meshes):
            column[mesh.name] = mine[k % len(mine)]
    rows = []
    for o in objects:
        x, y, z = o.matrix_world.translation
        size = o.matrix_world.to_scale()
        mesh, n = o.data.name, column[o.data.name]
        like = columns[n][1].name
        rows.append((x, y, z, n, size.x * spread[mesh][0] / spread[like][0], size.z * spread[mesh][1] / spread[like][1], *o.color[:3]))
    rows = np.array(rows, "f4")
    high = np.array([spread[columns[int(n)][1].name] for n in rows[:, 3]])
    light = _sunlit(rows[:, :3], rows[:, 4] * high[:, 0], rows[:, 5] * high[:, 1], np.array(scene.objects["sun"].matrix_world.col[2][:3]))
    seen = _in_sight()[0]
    bpy.data.batch_remove([o for o in scene.objects if o.type == "MESH"])  # or every small picture would take as long as the whole scene
    floor = w.floor_of_grass()
    camera = scene.camera
    camera.data.type, camera.data.clip_start, camera.data.clip_end = "ORTHO", 1, 400
    sheet, sizes, tree = [], [], None
    for kind, mesh in columns:
        reach, tall = spread[mesh.name]
        wide = max(2 * reach, tall * TILE[0] / TILE[1]) * 1.02
        sizes.append((wide, wide * TILE[1] / TILE[0]))
        tree = bpy.data.objects.new("one tree", mesh)
        scene.collection.objects.link(tree)
        tiles = []
        for turn in range(TURNS):
            angle = turn * math.tau / TURNS
            camera.location = (60 * math.cos(angle), 60 * math.sin(angle), sizes[-1][1] / 2)
            camera.rotation_euler = (math.pi / 2, 0, angle + math.pi / 2)
            camera.data.ortho_scale = max(sizes[-1])
            tiles.append(w.halved(w.picture("one far tree", 2 * TILE[0], 2 * TILE[1], 32, alpha=True)))
        sheet.append(np.concatenate(tiles))
        bpy.data.objects.remove(tree)
    bpy.data.objects.remove(floor)
    np.savez(w.OUT / "far-trees.npz", sheet=np.concatenate(sheet, 1).astype("f2"), sizes=np.array(sizes, "f4"), turns=TURNS, stand=np.column_stack([rows, light, seen]).astype("f4"))
    print(f"PIECE far-trees {len(rows)} trees, {int(seen.sum())} of them can show from the plot, light {np.round(np.quantile(light, (0.1, 0.5, 0.9)), 2)}, {time.time() - started:.0f} s")


def _sunlit(foot, wide, high, sun):
    """How much of the light a tree has by itself is left to it among the others: those towards the sun throw their shadow on it, and those all round take some of the sky."""
    order = np.argsort(foot[:, 0])
    foot, wide, high = foot[order], wide[order], high[order]
    crown, half = foot + np.column_stack([np.zeros((len(foot), 2)), 0.62 * high]), np.column_stack([wide, wide, 0.38 * high])
    top, left, crowd = foot + np.column_stack([np.zeros((len(foot), 2)), 0.72 * high]), np.ones(len(foot)), np.zeros(len(foot))
    a, b = np.searchsorted(foot[:, 0], foot[:, 0] - 32), np.searchsorted(foot[:, 0], foot[:, 0] + 32)
    for i in range(len(foot)):
        k = np.arange(a[i], b[i])
        k = k[(np.abs(foot[k, 1] - foot[i, 1]) < 32) & (k != i)]
        d = (crown[k] - top[i]) / half[k]
        s = sun / half[k]
        t = np.maximum((d * s).sum(1) / (s * s).sum(1), 0)
        near = np.linalg.norm(d - t[:, None] * s, axis=1)
        left[i] = np.prod(1 - 0.75 * np.clip(1.25 - near, 0, 1) * (t > 1.0))
        crowd[i] = np.clip(np.exp(-(((foot[k, :2] - foot[i, :2]) ** 2).sum(1)) / 49).sum() / 4, 0, 1)
    out = np.empty(len(foot))
    out[order] = (0.97 - 0.22 * crowd) * (0.42 + 0.58 * np.maximum(left, 0.05))  # so that the woods are as light as they come out in Blender
    return out


def horizon(w):
    """What windows and railings mirror of the bay: a small picture all the way round, and the clear sky by itself, which web_pack.py turns into a formula."""
    started, scene = time.time(), bpy.context.scene
    w.use_gpu(48)
    keep = {w.WATER, *(o for o in scene.objects if o.type == "MESH" and (o.name.startswith("far ") or o.name.split(".")[0] in forest.KINDS))}
    for obj in scene.objects:
        if obj.type == "MESH":
            obj.hide_render = obj not in keep
    camera = scene.camera
    camera.data.type, camera.data.clip_start, camera.data.clip_end = "PANO", 0.1, 30000
    camera.data.panorama_type = "EQUIRECTANGULAR"
    camera.location, camera.rotation_euler = (-2, 8, 6.5), (math.pi / 2, 0, 0)  # north in the middle
    land = w.picture("horizon", 2048, 1024, 48, alpha=True)
    for obj in keep:
        obj.hide_render = True
    sky = w.picture("sky", 512, 256, 1)[..., :3]
    np.savez(w.OUT / "horizon.npz", land=land.astype("f2"), sky=sky.astype("f2"), sun=np.array(scene.objects["sun"].matrix_world.col[2][:3]))
    print(f"PIECE horizon, {time.time() - started:.0f} s")
