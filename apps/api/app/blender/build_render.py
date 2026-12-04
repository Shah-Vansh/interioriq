"""Blender (Cycles) HD render of one room — run by the API as:  blender -b --factory-startup -P build_render.py -- spec.json out.png

The spec is written by app/services/hdrender.py from the SAVED design (room shell, openings, furniture at catalogue size, design concept,
colours & laminates). Units are metres; plan x → Blender X, plan y → Blender Y, height → Z. Nothing here decides geometry — it only builds
what the server sends, with studio-style detailing: bevelled panels, draped bedding (cloth simulation), cushions, decor, linear LED
profiles, downlights, daylight through the windows from a sky, wide-angle eye-level camera with straight verticals, AgX colour, denoising."""
import json
import math
import os
import sys
import time

import bmesh
import bpy
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1:]
SPEC = json.load(open(ARGS[0], encoding="utf-8")); OUT = ARGS[1]
ASSETS = SPEC.get("assets") or ""; MAN = SPEC.get("manifest") or {}
T0 = time.time()


def log(msg): print(f"[iq {time.time() - T0:6.1f}s] {msg}", flush=True)


def hexrgb(h, a=1.0):
    h = (h or "#cccccc").lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple((x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c) + (a,)


# ── scene ────────────────────────────────────────────────────────────────────
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
COLL = scn.collection


def link(ob):
    COLL.objects.link(ob); return ob


# ── materials ────────────────────────────────────────────────────────────────
_mats = {}
ROUGH = {"MATT": 0.7, "SUEDE": 0.55, "SATIN": 0.4, "GLOSS": 0.18, "HIGH_GLOSS": 0.05, "TEXTURED": 0.85}


def _img(path, colour=True):
    im = bpy.data.images.load(path, check_existing=True)
    if not colour: im.colorspace_settings.name = "Non-Color"
    return im


def material(ref: dict, name=None):
    """ref: {"tex": key, "scale_m": .., "tint": "#.."} | {"image": path, "tile_m": .., "finish": .., "colour": ..} |
            {"colour": "#..", "rough": .., "metal": .., "sheen": .., "coat": .., "emit": strength, "trans": 0..1}"""
    key = json.dumps(ref, sort_keys=True)
    if key in _mats: return _mats[key]
    m = bpy.data.materials.new(name or "iq"); m.use_nodes = True
    nt = m.node_tree; N, L = nt.nodes, nt.links
    bsdf = N["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = ref.get("rough", 0.6)
    bsdf.inputs["Metallic"].default_value = ref.get("metal", 0.0)
    if ref.get("sheen"): bsdf.inputs["Sheen Weight"].default_value = ref["sheen"]; bsdf.inputs["Sheen Roughness"].default_value = 0.6
    if ref.get("coat"): bsdf.inputs["Coat Weight"].default_value = ref["coat"]; bsdf.inputs["Coat Roughness"].default_value = 0.08
    if ref.get("trans"): bsdf.inputs["Transmission Weight"].default_value = ref["trans"]; bsdf.inputs["IOR"].default_value = 1.45
    if ref.get("emit"):
        bsdf.inputs["Emission Color"].default_value = hexrgb(ref.get("colour", "#fff2dc")); bsdf.inputs["Emission Strength"].default_value = ref["emit"]
    if ref.get("stripes"):                                                    # woven stripes (cushions): a generated image at real size
        ref = {"image": stripe_image(*ref["stripes"]), "tile_m": ref.get("tile_m", 0.18), "finish": "TEXTURED", "sheen": ref.get("sheen", 0.5)}
    if ref.get("tiles"):                                                     # large-format wall / floor tiles: real size, thin grout, slight shade per tile
        tw, th = ref["tiles"]
        tc = N.new("ShaderNodeTexCoord"); br = N.new("ShaderNodeTexBrick"); L.new(tc.outputs["Object"], br.inputs["Vector"])
        br.offset = 0.0; br.squash = 1.0; br.inputs["Scale"].default_value = 1.0
        br.inputs["Brick Width"].default_value = tw; br.inputs["Row Height"].default_value = th; br.inputs["Mortar Size"].default_value = 0.0025
        br.inputs["Mortar Smooth"].default_value = 0.2; br.inputs["Bias"].default_value = 0.0
        c1 = hexrgb(ref.get("colour", "#ece8e2")); br.inputs["Color1"].default_value = c1
        br.inputs["Color2"].default_value = tuple(min(1, v * 0.97) for v in c1[:3]) + (1,)
        br.inputs["Mortar"].default_value = hexrgb(ref.get("grout", "#cfc9c0"))
        L.new(br.outputs["Color"], bsdf.inputs["Base Color"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.25; L.new(br.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        bsdf.inputs["Roughness"].default_value = ref.get("rough", 0.15); bsdf.inputs["Coat Weight"].default_value = ref.get("coat", 0.4); bsdf.inputs["Coat Roughness"].default_value = 0.08
        _mats[key] = m; return m
    if ref.get("marble"):                                                    # procedural Calacatta: white ground, soft grey veins, any size, no repeats
        vs = 0.55 * ref.get("vein_scale", 1.0)                                # >1 = finer veins (wall tiles), 1 = big slab veins (floors)
        tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (vs, vs, vs)
        L.new(tc.outputs["Object"], mp.inputs["Vector"])
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.6; nz.inputs["Detail"].default_value = 12; nz.inputs["Roughness"].default_value = 0.62
        nz.inputs["Distortion"].default_value = 0.9; L.new(mp.outputs["Vector"], nz.inputs["Vector"])
        wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "DIAGONAL"; wv.inputs["Scale"].default_value = 0.9
        wv.inputs["Distortion"].default_value = 14; wv.inputs["Detail"].default_value = 8; wv.inputs["Detail Scale"].default_value = 2.2
        L.new(mp.outputs["Vector"], wv.inputs["Vector"])
        mx = N.new("ShaderNodeMath"); mx.operation = "MULTIPLY"; L.new(wv.outputs["Fac"], mx.inputs[0]); L.new(nz.outputs["Fac"], mx.inputs[1])
        rp = N.new("ShaderNodeValToRGB"); el = rp.color_ramp.elements
        el[0].position = 0.0; el[0].color = hexrgb(ref.get("vein", "#8e8e8c")); el[1].position = ref.get("veins", 0.12); el[1].color = hexrgb(ref.get("base", "#f3f2ef"))   # veins: how much of the surface is vein
        e2 = rp.color_ramp.elements.new(ref.get("veins", 0.12) * 0.42); e2.color = hexrgb(ref.get("mid", "#c9c8c4"))
        L.new(mx.outputs["Value"], rp.inputs["Fac"]); L.new(rp.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = ref.get("rough", 0.08); bsdf.inputs["Coat Weight"].default_value = ref.get("coat", 0.6); bsdf.inputs["Coat Roughness"].default_value = 0.05
        _mats[key] = m; return m
    tex = None; scale = 1.0
    if ref.get("tex") and MAN.get("textures", {}).get(ref["tex"]):
        t = MAN["textures"][ref["tex"]]; tex = {k: os.path.join(ASSETS, v) for k, v in t.items() if k in ("diff", "nor", "rough")}; scale = 1 / ref.get("scale_m", 1.0)
    elif ref.get("image") and os.path.exists(ref["image"]):
        tex = {"diff": ref["image"]}; scale = 1 / max(0.05, ref.get("tile_m", 0.6))
        bsdf.inputs["Roughness"].default_value = ROUGH.get(ref.get("finish"), 0.5)
        if ref.get("finish") in ("GLOSS", "HIGH_GLOSS"): bsdf.inputs["Coat Weight"].default_value = 1.0
    if tex and "diff" not in tex: tex = None; bsdf.inputs["Base Color"].default_value = hexrgb(ref.get("tint") or ref.get("colour") or "#d8d2c8")
    if tex:
        tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (scale, scale, scale)
        if ref.get("rot90"): mp.inputs["Rotation"].default_value = (0, 0, math.pi / 2)
        L.new(tc.outputs["Object"], mp.inputs["Vector"])
        def imgnode(path, colour=True):
            n = N.new("ShaderNodeTexImage"); n.image = _img(path, colour); n.projection = "BOX"; n.projection_blend = 0.25
            L.new(mp.outputs["Vector"], n.inputs["Vector"]); return n
        d = imgnode(tex["diff"])
        col_out = d.outputs["Color"]
        if ref.get("tint"):                                           # keep the grain / weave, take the colour from the design
            bw = N.new("ShaderNodeRGBToBW"); L.new(d.outputs["Color"], bw.inputs["Color"])
            mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 0.15; mr.inputs["From Max"].default_value = 0.85
            lo, hi = (0.5, 1.4) if ref.get("contrast") else (0.72, 1.18)                  # wallpaper: a visible print; fabrics / veneers: subtle
            mr.inputs["To Min"].default_value = lo; mr.inputs["To Max"].default_value = hi; L.new(bw.outputs["Val"], mr.inputs["Value"])
            mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs["Factor"].default_value = 1.0
            mix.inputs[6].default_value = hexrgb(ref["tint"]); L.new(mr.outputs["Result"], mix.inputs[7]); col_out = mix.outputs[2]
        L.new(col_out, bsdf.inputs["Base Color"])
        if tex.get("rough"): r = imgnode(tex["rough"], False); L.new(r.outputs["Color"], bsdf.inputs["Roughness"])
        if tex.get("nor"):
            nn = imgnode(tex["nor"], False); nm = N.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = ref.get("bump", 0.6)
            L.new(nn.outputs["Color"], nm.inputs["Color"]); L.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    elif not ref.get("tex"):
        bsdf.inputs["Base Color"].default_value = hexrgb(ref.get("colour", "#d8d2c8"))
    elif not tex and not ref.get("tint"): bsdf.inputs["Base Color"].default_value = hexrgb(ref.get("colour", "#d8d2c8"))
    _mats[key] = m; return m


def setmat(ob, ref):
    ob.data.materials.clear(); ob.data.materials.append(material(ref) if isinstance(ref, dict) else ref); return ob


# ── geometry helpers ─────────────────────────────────────────────────────────
def box(name, cx, cy, cz, sx, sy, sz, mat, bevel=0.0, rot=0.0, parent=None):
    """Box centred at (cx, cy, cz) with size (sx, sy, sz) metres; optional bevel (rounded edges) and Z rotation."""
    me = bpy.data.meshes.new(name); bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts: v.co.x *= sx; v.co.y *= sy; v.co.z *= sz
    bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me)); ob.location = (cx, cy, cz); ob.rotation_euler[2] = rot
    if parent: ob.parent = parent
    if bevel > 0:
        b = ob.modifiers.new("bevel", "BEVEL"); b.width = min(bevel, sx / 2.2, sy / 2.2, sz / 2.2); b.segments = 3; b.limit_method = "ANGLE"
        for p in me.polygons: p.use_smooth = True
        ob.modifiers.new("wn", "WEIGHTED_NORMAL")
    return setmat(ob, mat)


def soft(name, cx, cy, cz, sx, sy, sz, mat, level=2, puff=0.0, rot=(0, 0, 0), parent=None):
    """Cushion / pillow / mattress: a subdivided box (rounded, soft) with an optional puff in the middle."""
    me = bpy.data.meshes.new(name); bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=2, use_grid_fill=True)
    for v in bm.verts:
        v.co.x *= sx; v.co.y *= sy; v.co.z *= sz
        if puff: v.co.z *= 1 + puff * (1 - abs(v.co.x / (sx / 2)) ** 2) * (1 - abs(v.co.y / (sy / 2)) ** 2)
    bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me)); ob.location = (cx, cy, cz); ob.rotation_euler = rot
    if parent: ob.parent = parent
    s = ob.modifiers.new("sub", "SUBSURF"); s.levels = level; s.render_levels = level
    for p in me.polygons: p.use_smooth = True
    return setmat(ob, mat)


def cyl(name, cx, cy, cz, r, h, mat, verts=32, parent=None, r2=None):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r, radius2=r if r2 is None else r2, depth=h, location=(cx, cy, cz))
    ob = bpy.context.active_object; ob.name = name
    if parent: ob.parent = parent
    bpy.ops.object.shade_smooth()
    return setmat(ob, mat)


def poly_face(name, pts, z_of, mat, flip=False):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    vs = [bm.verts.new((x, y, z_of(x, y))) for x, y in pts]
    f = bm.faces.new(vs if not flip else vs[::-1]); bm.normal_update(); bm.to_mesh(me); bm.free()
    return setmat(link(bpy.data.objects.new(name, me)), mat)


def prism(name, base, z0, tops, mat):
    """Wall piece: 4 base corners (x, y) with its own top height at each corner (sloped ceilings)."""
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    lo = [bm.verts.new((x, y, z0)) for x, y in base]; hi = [bm.verts.new((x, y, t)) for (x, y), t in zip(base, tops)]
    bm.faces.new(lo[::-1]); bm.faces.new(hi)
    for i in range(4): bm.faces.new([lo[i], lo[(i + 1) % 4], hi[(i + 1) % 4], hi[i]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); bm.to_mesh(me); bm.free()
    return setmat(link(bpy.data.objects.new(name, me)), mat)


def import_model(pid, x, y, z, scale=1.0, rot=0.0, recolour=None):
    """A Poly Haven decor model (glTF) placed on the floor / a table top. Returns the root object or None."""
    rel = MAN.get("models", {}).get(pid)
    if not rel: return None
    before = set(bpy.data.objects)
    try: bpy.ops.import_scene.gltf(filepath=os.path.join(ASSETS, rel))
    except Exception as e: log(f"model {pid} failed: {e}"); return None
    new = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new(f"{pid}_root", None); link(root)
    for o in new:
        if o.parent is None: o.parent = root
        if recolour and o.type == "MESH": setmat(o, recolour)
    root.location = (x, y, z); root.rotation_euler[2] = rot; root.scale = (scale, scale, scale)
    return root


def model_dims(root):
    bpy.context.view_layer.update()
    ps = [(o.matrix_world @ Vector(c)) for o in root.children_recursive if o.type == "MESH" for c in o.bound_box]
    if not ps: return 0, 0
    return max(max(v.x for v in ps) - min(v.x for v in ps), max(v.y for v in ps) - min(v.y for v in ps)), max(v.z for v in ps) - min(v.z for v in ps)


def fit(root, max_h, max_span):
    """Scale an imported model so it is at most max_h tall and max_span wide (Poly Haven models come at odd sizes)."""
    sp, h = model_dims(root)
    if sp and h: k = min(max_h / h, max_span / sp); root.scale = (root.scale[0] * k,) * 3
    return root


_stripe_png = {}
def stripe_image(c1, c2, n=8):
    """A woven stripe swatch as a real image (renders reliably), saved next to the output."""
    key = (c1, c2, n)
    if key in _stripe_png: return _stripe_png[key]
    im = bpy.data.images.new(f"stripe{len(_stripe_png)}", 64, 8)
    a, b = hexrgb(c1), hexrgb(c2); px = []
    for y in range(8):
        for x in range(64): px += list(a if (x * n // 64) % 2 == 0 and (x * n * 2 // 64) % 4 != 1 else b)
    im.pixels = px; path = os.path.join(os.path.dirname(OUT) or ".", f"_stripe{len(_stripe_png)}.png")
    im.filepath_raw = path; im.file_format = "PNG"; im.save(); _stripe_png[key] = path; return path


def model_height(root):
    zs = [(o.matrix_world @ Vector(c)).z for o in root.children_recursive if o.type == "MESH" for c in o.bound_box]
    return (max(zs) - min(zs)) if zs else 0


ROOM = SPEC["room"]; L, W, H = ROOM["L"], ROOM["W"], ROOM["H"]
OUTLINE = [tuple(p) for p in ROOM["outline"]]
CEIL = ROOM.get("ceiling") or {"type": "FLAT"}


def ceiling_at(x, y):
    t = CEIL.get("type")
    if t == "SLOPED":
        f = {"N": y / W, "S": 1 - y / W, "E": x / L, "W": 1 - x / L}[CEIL["high_wall"]]
        return (CEIL["low"] + (CEIL["high"] - CEIL["low"]) * min(1, max(0, f))) / 1000
    if t == "UNEVEN":
        num = den = 0
        for px, py, h in CEIL["points"]:
            d2 = (x * 1000 - px) ** 2 + (y * 1000 - py) ** 2
            if d2 < 1: return h / 1000
            num += h / d2; den += 1 / d2
        return num / den / 1000
    return H


FIN = SPEC.get("finishes") or {}
RM = SPEC.get("room_mats") or {}

# ── room shell ───────────────────────────────────────────────────────────────
log("room")
floor = poly_face("floor", OUTLINE, lambda x, y: 0, RM.get("floor") or {"tex": "marble_white", "scale_m": 1.6, "rough": 0.15})
ceil_mat = {"colour": "#f4f2ee", "rough": 0.9}
ceiling = poly_face("ceiling", OUTLINE, ceiling_at, ceil_mat, flip=True)
wall_mat = RM.get("walls") or {"colour": "#f1eee9", "rough": 0.85}
T = 0.12
OPS = SPEC.get("openings", [])
n = len(OUTLINE)
for i in range(n):
    (x0, y0), (x1, y1) = OUTLINE[i], OUTLINE[(i + 1) % n]
    ln = math.hypot(x1 - x0, y1 - y0)
    if ln < 1e-4: continue
    ux, uy = (x1 - x0) / ln, (y1 - y0) / ln; ox, oy = uy, -ux                         # outward normal (CCW outline)
    mine = []
    for o in OPS:
        a = ((o["x0"] - x0) * ux + (o["y0"] - y0) * uy); b = ((o["x1"] - x0) * ux + (o["y1"] - y0) * uy)
        off = abs((o["y0"] - y0) * ux - (o["x0"] - x0) * uy) + abs((o["y1"] - y0) * ux - (o["x1"] - x0) * uy)   # distance OFF the wall line (cross product)
        if off < 0.01 and -0.01 <= min(a, b) and max(a, b) <= ln + 0.01: mine.append((min(a, b), max(a, b), o))
    mine.sort(key=lambda t: t[0])
    side = ("S" if ux > 0.5 else "N" if ux < -0.5 else "E" if uy > 0.5 else "W" if uy < -0.5 else None)
    if side and side == ROOM.get("open"):                                              # balcony / verandah: open side = parapet + glass railing
        pa, pb = (x0, y0), (x1, y1); base = [pa, pb, (pb[0] + ox * T, pb[1] + oy * T), (pa[0] + ox * T, pa[1] + oy * T)]
        prism(f"parapet{i}", base, 0.0, [0.95] * 4, wall_mat)
        cx, cy = (x0 + x1) / 2 + ox * T / 2, (y0 + y1) / 2 + oy * T / 2; rot = math.atan2(uy, ux)
        box(f"rail_glass{i}", cx, cy, 0.95 + 0.11, ln, 0.012, 0.22, {"colour": "#ffffff", "rough": 0.0, "trans": 1.0}, rot=rot)
        box(f"rail_top{i}", cx, cy, 1.18, ln, 0.05, 0.03, {"colour": "#1e1e1e", "rough": 0.4, "metal": 0.6}, rot=rot)
        box(f"coping{i}", cx, cy, 0.955, ln, T + 0.04, 0.02, {"tex": "marble_white", "scale_m": 1.0, "rough": 0.2}, rot=rot)
        top_ = max(ceiling_at(x0, y0), ceiling_at(x1, y1))
        box(f"lintel{i}", cx, cy, top_ - 0.15, ln, T, 0.3, wall_mat, rot=rot)          # the slab edge above the opening
        continue
    def piece(s0, s1, z0, z1top=None, tag="w"):
        pa, pb = (x0 + ux * s0, y0 + uy * s0), (x0 + ux * s1, y0 + uy * s1)
        base = [pa, pb, (pb[0] + ox * T, pb[1] + oy * T), (pa[0] + ox * T, pa[1] + oy * T)]
        tops = [ceiling_at(*p) + 0.02 for p in base] if z1top is None else [z1top] * 4
        if max(tops) - z0 > 0.005: prism(f"wall{i}{tag}{s0:.2f}", base, z0, tops, wall_mat)
    cur = 0.0
    for a, b, o in mine:
        if a > cur: piece(cur, a, 0)
        sill, head = o["sill"], o["sill"] + o["height"]
        if sill > 0.001: piece(a, b, 0, sill, "s")
        pa, pb = (x0 + ux * a, y0 + uy * a), (x0 + ux * b, y0 + uy * b)
        top = min(ceiling_at(*pa), ceiling_at(*pb)); piece(a, b, head, None, "h") if head < top - 0.005 else None
        cx, cy = (pa[0] + pb[0]) / 2 + ox * T / 2, (pa[1] + pb[1]) / 2 + oy * T / 2; rot = math.atan2(uy, ux)
        if o["kind"] == "WINDOW":
            box(f"glass{i}", cx, cy, sill + o["height"] / 2, b - a, 0.008, o["height"], {"colour": "#ffffff", "rough": 0.0, "trans": 1.0}, rot=rot)
            for zz in (sill + 0.02, head - 0.02): box(f"wf{i}{zz}", cx, cy, zz, b - a, T, 0.04, {"colour": "#1e1e1e", "rough": 0.4, "metal": 0.6}, rot=rot)
            for ss in (a + 0.02, (a + b) / 2, b - 0.02):
                px, py = x0 + ux * ss + ox * T / 2, y0 + uy * ss + oy * T / 2
                box(f"wv{i}{ss:.2f}", px, py, sill + o["height"] / 2, 0.04, T, o["height"], {"colour": "#1e1e1e", "rough": 0.4, "metal": 0.6}, rot=rot)
            box(f"sill{i}", cx - ox * 0.08, cy - oy * 0.08, sill - 0.015, b - a + 0.08, 0.16, 0.03, {"tex": "marble_white", "scale_m": 1.0, "rough": 0.2}, rot=rot)
            # daylight through the window: an area light just outside, facing in (a 'portal' for the sky)
            day = SPEC["light"].get("day", 0.8)
            if day > 0.05:
                bpy.ops.object.light_add(type="AREA", location=(cx + ox * 0.3, cy + oy * 0.3, sill + o["height"] / 2))
                lt = bpy.context.active_object; lt.data.shape = "RECTANGLE"; lt.data.size = b - a; lt.data.size_y = o["height"]
                lt.data.energy = 900 * day * (b - a) * o["height"]; lt.data.color = (0.92, 0.95, 1.0)
                lt.rotation_euler = (math.pi / 2, 0, rot + math.pi)
                lt.visible_camera = False                                         # light only: through the glass you see the sky, not a lamp
        else:                                                                         # door: frame + leaf (closed, slightly ajar)
            dm = {"tex": "white_oak", "scale_m": 2.2, "rough": 0.4, "coat": 0.2, "rot90": True}
            for ss in (a - 0.03, b + 0.03):
                px, py = x0 + ux * ss + ox * 0.02, y0 + uy * ss + oy * 0.02
                box(f"df{i}{ss:.2f}", px, py, head / 2, 0.06, 0.05, head, dm, bevel=0.004, rot=rot)
            box(f"dh{i}", cx - ox * (T / 2 - 0.02), cy - oy * (T / 2 - 0.02), head + 0.03, b - a + 0.12, 0.05, 0.06, dm, bevel=0.004, rot=rot)
            box(f"door{i}", cx - ox * (T / 2 - 0.035), cy - oy * (T / 2 - 0.035), head / 2, b - a - 0.01, 0.035, head - 0.01, dm, bevel=0.003, rot=rot)
            hx, hy = x0 + ux * (b - 0.08) - ox * 0.0, y0 + uy * (b - 0.08) - oy * 0.0
            box(f"handle{i}", hx, hy, 1.0, 0.14, 0.05, 0.018, {"colour": "#111111", "rough": 0.35, "metal": 0.8}, bevel=0.006, rot=rot)
        cur = max(cur, b)
    if cur < ln: piece(cur, ln, 0)
    # skirting along the solid parts of the wall
    cur = 0.0
    for a, b, o in mine + [(ln, ln, None)]:
        if o is not None and o["kind"] == "WINDOW" and o["sill"] > 0.001: continue
        if a - cur > 0.05:
            mx, my = x0 + ux * (cur + a) / 2 - ox * 0.006, y0 + uy * (cur + a) / 2 - oy * 0.006
            box(f"sk{i}{cur:.2f}", mx, my, 0.04, a - cur, 0.012, 0.08, {"colour": "#e9e5de", "rough": 0.5}, rot=math.atan2(uy, ux))
        cur = max(cur, b)

for st in ROOM.get("structures", []):
    x, y, l, w = st["x"], st["y"], st["length"], st["width"]
    if st["kind"] in ("COLUMN", "PILLAR"): box(st["label"], x + l / 2, y + w / 2, ceiling_at(x + l / 2, y + w / 2) / 2, l, w, ceiling_at(x + l / 2, y + w / 2), wall_mat)
    else:
        top = ceiling_at(x + l / 2, y + w / 2); box(st["label"], x + l / 2, y + w / 2, top - st["depth"] / 2, l, w, st["depth"], ceil_mat)

exec(open(os.path.join(os.path.dirname(__file__), "build_parts.py"), encoding="utf-8").read())
