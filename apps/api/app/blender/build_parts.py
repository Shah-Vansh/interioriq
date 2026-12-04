# Second half of build_render.py (exec'd in its namespace): furniture, feature wall, ceiling lights, curtains, decor, sun/sky, camera, render.
# Local frame of every piece of furniture: origin at the footprint centre on the floor, +X along its wall, BACK towards +Y, FRONT towards -Y.
STYLE = FIN.get("style") or "modern"
DARK = {"colour": "#121212", "rough": 0.45, "metal": 0.6}
BRASS = {"colour": "#b08d57", "rough": 0.25, "metal": 1.0}
CHROME = {"colour": "#d8d8d8", "rough": 0.12, "metal": 1.0}
WHITE_LAM = {"colour": "#ece8e1", "rough": 0.35, "coat": 0.2}
LINEN = {"tex": "linen", "scale_m": 0.5, "tint": "#f3f1ec", "sheen": 0.6, "rough": 0.85}
QUARTZ = {"marble": True, "base": "#f1f0ec", "vein": "#a3a19c", "rough": 0.1, "coat": 0.5}
YAW = {"N": 0.0, "S": math.pi, "E": -math.pi / 2, "W": math.pi / 2}


def root_for(o):
    wall = o.get("wall") or "N"; along = wall in "NS"
    l, d = (o["length"], o["width"]) if along else (o["width"], o["length"])
    r = bpy.data.objects.new(o["id"], None); link(r)
    r.location = (o["x"] + o["length"] / 2, o["y"] + o["width"] / 2, o.get("z") or 0)
    r.rotation_euler[2] = YAW[wall] + math.radians(o.get("rotation") or 0)
    return r, l, d, o["height"]


def sk(o, part, fallback):
    return (o.get("skin") or {}).get(part) or fallback


def handle(r, x, z, h, front_y, kind):
    if kind == "knob": cyl("knob", x, front_y - 0.02, z, 0.018, 0.04, DARK, parent=r).rotation_euler[0] = math.pi / 2
    else: box("bar", x, front_y - 0.018, z, 0.014, 0.02, h, BRASS if kind == "brass" else DARK, bevel=0.005, parent=r)


HANDLE = {"modern": "bar", "minimal": "knob", "luxury": "brass", "scandinavian": "knob", "industrial": "bar", "traditional": "brass", "boho": "knob"}.get(STYLE, "bar")


def cabinet(o, r, l, d, h, front, body, plinth=0.0, doors=None, drawers=0, top=None, loft=0.0, hstyle=None):
    hstyle = hstyle or HANDLE; ch = h - plinth; fy = -d / 2
    box("carcass", 0, 0.01, plinth + ch / 2, l, d - 0.02, ch, body, bevel=0.002, parent=r)
    if plinth: box("plinth", 0, 0.04, plinth / 2, l - 0.02, d - 0.1, plinth, DARK, parent=r)
    gap = 0.003
    if drawers:
        dh = ch / drawers
        for k in range(drawers):
            box(f"dr{k}", 0, fy + 0.009, plinth + dh * k + dh / 2, l - 2 * gap, 0.018, dh - 2 * gap, front, bevel=0.002, parent=r)
            box(f"dp{k}", 0, fy - 0.004, plinth + dh * (k + 1) - 0.045, min(0.3, l * 0.4), 0.012, 0.012, DARK if hstyle != "brass" else BRASS, bevel=0.003, parent=r)
    else:
        n = doors or max(1, round(l / 0.45)); w = l / n
        rows = [(plinth, ch - loft - gap), (plinth + ch - loft + gap, loft - gap)] if loft > 0.2 else [(plinth, ch)]
        for ri, (y0, rh) in enumerate(rows):
            for k in range(n):
                x = -l / 2 + w * k + w / 2
                box(f"sh{ri}{k}", x, fy + 0.009, y0 + rh / 2, w - 2 * gap, 0.018, rh - 2 * gap, front, bevel=0.0025, parent=r)
                if ri == 0 and h > 1.0:
                    ex = x + (w / 2 - 0.06 if k % 2 == 0 else -w / 2 + 0.06)
                    handle(r, ex, y0 + min(1.05, rh * 0.5), min(0.7, rh * 0.32), fy, hstyle)
                elif ri == 0: handle(r, x, y0 + rh - 0.06, 0.012, fy, "knob" if hstyle == "knob" else "bar")
    if top: box("top", 0, -0.01, h + 0.02, l + 0.01, d + 0.02, 0.04, top, bevel=0.003, parent=r)


def bed(o):
    r, l, d, h = root_for(o)
    fab = sk(o, "fabric", {"tex": "linen", "scale_m": 0.5, "tint": "#d9d3c8", "sheen": 0.6, "rough": 0.85})
    base = 0.3; mat_h = 0.22; top = base + mat_h
    box("plinth", 0, 0.0, 0.05, l - 0.2, d - 0.2, 0.1, DARK, parent=r)
    box("base", 0, 0.0, 0.1 + (base - 0.1) / 2, l, d - 0.04, base - 0.1, sk(o, "wood", WHITE_LAM) if STYLE in ("modern", "minimal") else fab, bevel=0.03, parent=r)
    mat = soft("mattress", 0, -0.02, base + mat_h / 2, l - 0.06, d - 0.14, mat_h, {"colour": "#f6f5f2", "rough": 0.8, "sheen": 0.4}, level=2, parent=r)
    hb_h = max(h, 1.0) - base
    if STYLE in ("modern", "minimal", "scandinavian"):                         # upholstered panel headboard, rounded corners
        soft("headboard", 0, d / 2 - 0.05, base + hb_h / 2 + 0.05, l + 0.06, 0.1, hb_h, fab, level=2, parent=r)
    else:                                                                    # channel-tufted headboard
        nch = max(6, round(l / 0.17)); cw = (l + 0.06) / nch
        for k in range(nch): soft(f"hb{k}", -l / 2 - 0.03 + cw * (k + 0.5), d / 2 - 0.05, base + hb_h / 2 + 0.05, cw - 0.004, 0.11, hb_h, fab, level=2, parent=r)
    pillows = []
    for s in (-1, 1):
        pillows.append(soft(f"pillow{s}", s * l / 4.3, d / 2 - 0.32, top + 0.09, l / 2.5, 0.42, 0.16, {"colour": "#f7f6f3", "rough": 0.8, "sheen": 0.5}, level=2, puff=0.35, rot=(-0.35, 0, 0), parent=r))
    stripe = {"stripes": ["#1b1b1b", "#f1efea"], "tile_m": 0.16, "sheen": 0.5}    # black-and-white woven stripes (studio styling)
    for s in (-1, 0, 1):
        soft(f"cushion{s}", s * l / 3.4, d / 2 - 0.5 + (0.03 if s == 0 else 0), top + 0.2, 0.5 if s else 0.54, 0.14, 0.4 if s else 0.36,
             stripe, level=2, puff=0.25, rot=(-0.4, 0, 0.06 * s), parent=r)
    # duvet + throw: cloth simulation drapes them over the mattress and pillows
    cols = [mat] + pillows
    for c in cols:
        c.modifiers.new("col", "COLLISION"); c.collision.thickness_outer = 0.008
    def drape(name, sx, sy, cy, z, matref, thick, cx=0.0, turn=0.0):
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=int(sx / 0.05), y_subdivisions=int(sy / 0.05), size=1, location=(cx, cy, z))
        g = bpy.context.active_object; g.name = name; g.scale = (sx, sy, 1); g.rotation_euler[2] = turn; g.parent = r
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        cl = g.modifiers.new("cloth", "CLOTH"); s = cl.settings; s.quality = 6; s.mass = 0.4; s.bending_stiffness = 2.5; s.tension_stiffness = 12
        cl.collision_settings.distance_min = 0.006; cl.collision_settings.use_self_collision = False
        g.modifiers.new("sub", "SUBSURF").levels = 1
        so = g.modifiers.new("solid", "SOLIDIFY"); so.thickness = thick; so.offset = 0
        bpy.ops.object.shade_smooth(); setmat(g, matref); return g
    duvet_col = "#d8d3cb"                                                   # soft warm grey duvet over white sheets, dark throw — studio bed styling
    duv = drape("duvet", l + 0.36, d * 0.72, -d * 0.12, top + 0.07, {"tex": "linen", "scale_m": 0.45, "tint": duvet_col, "sheen": 0.7, "rough": 0.85}, 0.03)
    duv.modifiers.new("col", "COLLISION"); duv.collision.thickness_outer = 0.01      # the throw lies ON the duvet
    drape("throw", l * 0.95, 0.6, -d / 2 + 0.55, top + 0.24, {"tex": "velvet", "scale_m": 0.3, "tint": "#1e1b19", "sheen": 0.9, "rough": 0.85, "bump": 1.0}, 0.014,
          cx=-l * 0.08, turn=0.45)                                              # dark knit throw laid diagonally across the foot
    if SPEC.get("styling", True): bed_styling(o, r, l, d)
    return r


def bed_styling(o, r, l, d):
    """Render-only dressing like a studio's photo (never in the design / BOQ): floating bedside tables with a vase of dried grass, books and
    a small sculpture when the design has none, and an oval LED mirror with a wall light beside the bed when the wall has room."""
    has_side = any((x.get("category") or "").lower() in ("bedside table", "nightstand", "side table") for x in SPEC.get("objects", []))
    def inside(lx, ly, pad=0.2):
        w = r.matrix_world @ Vector((lx, ly, 0)); return pad < w.x < L - pad and pad < w.y < W - pad
    sw = 0.5
    for s in (-1, 1):
        x = s * (l / 2 + 0.04 + sw / 2)
        if not has_side and inside(x + s * sw / 2, d / 2 - 0.2, 0.05):
            box(f"bs{s}", x, d / 2 - 0.22, 0.47, sw, 0.4, 0.15, WHITE_LAM, bevel=0.005, parent=r)
            box(f"bsl{s}", x, d / 2 - 0.42 - 0.001, 0.47, sw - 0.04, 0.002, 0.004, DARK, parent=r)
            if s < 0: decor_on(r, x + 0.05, 0.545, sw, 0.4)
            else:
                books(r, x - 0.08, 0.545, 2)
                cyl("sculpt", x + 0.12, d / 2 - 0.25, 0.62, 0.035, 0.15, {"colour": "#3a3632", "rough": 0.5}, verts=24, parent=r)
                soft("sculpt2", x + 0.12, d / 2 - 0.25, 0.72, 0.09, 0.03, 0.09, {"colour": "#3a3632", "rough": 0.5}, level=2, parent=r)
    mx = -(l / 2 + 0.04 + sw + 0.45)
    if inside(mx - 0.3, d / 2 - 0.05, 0.1):                                     # oval LED mirror + wall spot
        g = bpy.data.objects.new("mirror", None); link(g); g.parent = r; g.location = (mx, d / 2 - 0.02, 1.62)
        me = bpy.data.meshes.new("oval"); bm = bmesh.new()
        pts = [(0.22 * math.cos(a), 0, (0.33 if math.sin(a) > 0 else -0.33) + 0.22 * math.sin(a)) for a in [i * 2 * math.pi / 64 for i in range(64)]]
        vs = [bm.verts.new(p) for p in pts]; bm.faces.new(vs); bm.to_mesh(me); bm.free()
        frame = link(bpy.data.objects.new("ovalframe", me)); frame.parent = g; frame.location = (0, 0.012, 0); frame.scale = (1.12, 1, 1.08)
        so = frame.modifiers.new("s", "SOLIDIFY"); so.thickness = 0.035; setmat(frame, DARK)
        glass = link(bpy.data.objects.new("ovalglass", me)); glass.parent = g; glass.location = (0, -0.03, 0); setmat(glass, {"colour": "#dfe4e6", "rough": 0.02, "metal": 1.0})
        led = link(bpy.data.objects.new("ovalled", me)); led.parent = g; led.location = (0, -0.025, 0); led.scale = (1.06, 1, 1.04)
        sl = led.modifiers.new("s", "SOLIDIFY"); sl.thickness = 0.004; setmat(led, {"colour": "#fff1d8", "emit": 12.0})
        box("walllight", mx, d / 2 - 0.06, 2.42, 0.3, 0.1, 0.06, DARK, bevel=0.005, parent=r)
        if SPEC["light"].get("lights_on", True):
            bpy.ops.object.light_add(type="SPOT", location=(0, 0, 0)); sp_ = bpy.context.active_object; sp_.parent = r
            sp_.location = (mx, d / 2 - 0.15, 2.38); sp_.rotation_euler = (math.radians(-15), 0, 0); sp_.data.energy = 25; sp_.data.spot_size = math.radians(70); sp_.data.spot_blend = 0.8


def sofa(o):
    r, l, d, h = root_for(o)
    f = sk(o, "fabric", {"tex": "linen", "scale_m": 0.45, "tint": (FIN.get("palette") or {}).get("fabric", "#8a8f96"), "sheen": 0.6, "rough": 0.85})
    arm = min(0.2, l * 0.1); H = max(h, 0.78); n = max(1, round((l - 2 * arm) / 0.7)); cw = (l - 2 * arm) / n
    box("frame", 0, 0, 0.27, l, d, 0.22, f, bevel=0.04, parent=r)
    for s in (-1, 1): soft(f"arm{s}", s * (l / 2 - arm / 2), 0.01, 0.38, arm, d - 0.02, 0.6, f, level=2, parent=r)
    soft("back", 0, d / 2 - 0.1, (H + 0.2) / 2, l - 0.01, 0.2, H - 0.2, f, level=2, parent=r)
    for k in range(n):
        x = -l / 2 + arm + cw * (k + 0.5)
        soft(f"seat{k}", x, -0.06, 0.44, cw - 0.012, d - 0.26, 0.17, f, level=2, puff=0.12, parent=r)
        soft(f"bc{k}", x, d / 2 - 0.27, 0.7, cw - 0.03, 0.18, 0.42, f, level=2, puff=0.15, rot=(0.14, 0, 0), parent=r)
    for s in (-1, 1): soft(f"sc{s}", s * (l / 2 - arm - 0.22), d / 2 - 0.42, 0.66, 0.42, 0.12, 0.4, {"tex": "fabric_pattern", "scale_m": 0.3, "rough": 0.8, "sheen": 0.5}, level=2, puff=0.2, rot=(0.3, 0, 0.15 * s), parent=r)
    for sx in (-1, 1):
        for sy in (-1, 1): cyl("leg", sx * (l / 2 - 0.08), sy * (d / 2 - 0.08), 0.075, 0.016, 0.15, {"tex": "walnut", "scale_m": 0.5, "rough": 0.4}, parent=r, r2=0.012)
    return r


def table(o, round_=False):
    r, l, d, h = root_for(o); wd = sk(o, "wood", {"tex": "oak", "scale_m": 1.0, "rough": 0.35, "coat": 0.3})
    if round_: cyl("top", 0, 0, h - 0.02, min(l, d) / 2, 0.04, wd, verts=64, parent=r)
    else: box("top", 0, 0, h - 0.02, l, d, 0.04, wd, bevel=0.006, parent=r)
    for sx in (-1, 1):
        for sy in (-1, 1): box("leg", sx * (l / 2 - 0.07), sy * (d / 2 - 0.07), (h - 0.04) / 2, 0.045, 0.045, h - 0.04, wd, bevel=0.004, parent=r)
    return r


def chair(o):
    r, l, d, h = root_for(o); wd = sk(o, "wood", {"tex": "walnut", "scale_m": 0.6, "rough": 0.4}); seat = 0.46
    soft("seat", 0, 0, seat, l, d, 0.06, {"tex": "linen", "scale_m": 0.4, "tint": "#bfb4a3", "sheen": 0.5}, level=2, parent=r)
    for sx in (-1, 1):
        for sy in (-1, 1): box("leg", sx * (l / 2 - 0.03), sy * (d / 2 - 0.03), seat / 2, 0.03, 0.03, seat, wd, bevel=0.004, parent=r)
    box("back", 0, d / 2 - 0.025, (seat + max(h, 0.8)) / 2 + 0.03, l - 0.04, 0.03, max(h, 0.8) - seat, wd, bevel=0.008, parent=r)
    return r


def office_chair(o):
    """Task chair: 5-star base on castors, gas lift, upholstered seat and back, arms."""
    r, l, d, h = root_for(o); fab = sk(o, "fabric", {"tex": "linen", "scale_m": 0.35, "tint": "#4b4f55", "sheen": 0.4, "rough": 0.85})
    blk = {"colour": "#1b1b1b", "rough": 0.35, "metal": 0.3}; seat = 0.48; sw = min(l, 0.5); sd = min(d, 0.48)
    for k in range(5):
        a = k * 2 * math.pi / 5
        box(f"star{k}", math.sin(a) * 0.16, math.cos(a) * 0.16, 0.07, 0.04, 0.32, 0.025, blk, bevel=0.006, rot=-a, parent=r)
        cyl(f"castor{k}", math.sin(a) * 0.31, math.cos(a) * 0.31, 0.03, 0.025, 0.04, blk, verts=12, parent=r)
    cyl("lift", 0, 0, 0.25, 0.025, 0.36, CHROME, verts=16, parent=r)
    soft("seat", 0, 0, seat, sw, sd, 0.08, fab, level=2, parent=r)
    back = soft("back", 0, sd / 2 - 0.02, seat + 0.33, sw * 0.92, 0.07, 0.5, fab, level=2, parent=r)
    if back: back.rotation_euler = (math.radians(-8), 0, 0)
    box("spine", 0, sd / 2 + 0.02, seat + 0.1, 0.05, 0.03, 0.25, blk, parent=r)
    for sx in (-1, 1):
        box(f"armpost{sx}", sx * (sw / 2 + 0.01), 0.02, seat + 0.1, 0.03, 0.03, 0.2, blk, parent=r)
        box(f"armpad{sx}", sx * (sw / 2 + 0.01), 0.0, seat + 0.21, 0.06, 0.26, 0.025, blk, bevel=0.008, parent=r)
    return r


def mandir(o):
    """Pooja unit like an Indian home mandir: drawers below, an open niche with a backlit jaali under an arch, a stepped crown on top,
    brass diya, bell and kalash. (No idols are modelled — the family places their own.)"""
    r, l, d, h = root_for(o)
    wood = sk(o, "front", {"tex": "walnut", "scale_m": 1.0, "rough": 0.4, "coat": 0.2}); glow = {"colour": "#ffd9a0", "emit": 4.0}
    base_h = min(0.75, h * 0.38); niche_top = min(h - 0.25, base_h + 0.85)
    cabinet(o, r, l, d, base_h, wood, wood, drawers=2, hstyle="brass")
    for sx in (-1, 1): box(f"post{sx}", sx * (l / 2 - 0.03), 0, (base_h + niche_top) / 2, 0.06, d, niche_top - base_h, wood, bevel=0.004, parent=r)
    box("back", 0, d / 2 - 0.01, (base_h + niche_top) / 2, l - 0.12, 0.012, niche_top - base_h, glow, parent=r)       # backlit panel
    n = max(4, int((l - 0.12) / 0.07)); m = max(5, int((niche_top - base_h) / 0.07))
    for k in range(1, n): box(f"jv{k}", -(l - 0.12) / 2 + (l - 0.12) * k / n, d / 2 - 0.025, (base_h + niche_top) / 2, 0.012, 0.012, niche_top - base_h, wood, parent=r)
    for k in range(1, m): box(f"jh{k}", 0, d / 2 - 0.025, base_h + (niche_top - base_h) * k / m, l - 0.12, 0.012, 0.012, wood, parent=r)
    # the arch: a wooden arched frame at the front of the niche with a warm LED line along it (like the bedroom arch)
    rad = (l - 0.12) / 2; spring = niche_top - rad * 0.55 - 0.03
    for nm, depth_, bev, mat_, inset in (("archframe", -d / 2 + 0.02, 0.018, wood, 1.0), ("archled", -d / 2 + 0.035, 0.004, {"colour": "#ffe3b8", "emit": 18.0}, 0.94)):
        cu = bpy.data.curves.new(nm, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = bev
        sp = cu.splines.new("POLY"); arc = [(-rad * inset * math.cos(a), spring + rad * 0.55 * inset * math.sin(a)) for a in [i * math.pi / 40 for i in range(41)]]
        arc = [(-rad * inset, base_h + 0.03)] + arc + [(rad * inset, base_h + 0.03)]
        sp.points.add(len(arc) - 1)
        for p_, (x, z) in zip(sp.points, arc): p_.co = (x, depth_, z, 1)
        ob = link(bpy.data.objects.new(nm, cu)); ob.parent = r; ob.data.materials.append(material(mat_))
    box("shelf", 0, 0, base_h + 0.012, l - 0.1, d, 0.024, wood, parent=r)
    z = niche_top
    for i, (wf, hh) in enumerate(((1.04, 0.07), (0.86, 0.08), (0.66, 0.09))):                  # stepped crown (shikhara)
        if z + hh > h + 0.02: break
        box(f"crown{i}", 0, 0, z + hh / 2, l * wf, d * (0.95 - i * 0.12), hh, wood, bevel=0.006, parent=r); z += hh
        box(f"crownbrass{i}", 0, -d * (0.95 - i * 0.12) / 2 - 0.002, z - 0.01, l * wf, 0.004, 0.012, BRASS, parent=r)
    cyl("kalash_top", 0, 0, min(h, z) + 0.06, 0.04, 0.08, BRASS, verts=24, parent=r, r2=0.015)
    cyl("diya", -l * 0.22, -d * 0.15, base_h + 0.04, 0.035, 0.03, BRASS, verts=24, parent=r, r2=0.05)
    cyl("flame", -l * 0.22, -d * 0.15, base_h + 0.075, 0.007, 0.03, {"colour": "#ffb347", "emit": 25.0}, verts=10, parent=r, r2=0.0)
    soft("kalash", l * 0.22, -d * 0.1, base_h + 0.08, 0.1, 0.1, 0.13, BRASS, level=2, parent=r)
    cyl("bell", l * 0.3, -d / 2 + 0.06, niche_top - 0.18, 0.03, 0.06, BRASS, verts=20, parent=r, r2=0.012)
    box("bellchain", l * 0.3, -d / 2 + 0.06, niche_top - 0.09, 0.003, 0.003, 0.12, BRASS, parent=r)
    return r


def bedside(o):
    r, l, d, h = root_for(o); fr = sk(o, "front", WHITE_LAM)
    box("float", 0, 0.0, 0.47, l, d, 0.15, fr, bevel=0.004, parent=r)                                     # floating, wall-hung (like a studio's)
    box("line", 0, -d / 2 - 0.001, 0.47, l - 0.04, 0.002, 0.004, DARK, parent=r)
    decor_on(r, 0, 0.545, l, d)
    return r


def decor_on(r, x, z, l, d):
    """A vase with dried branches + a book stack on a table top (Poly Haven models)."""
    wx = r.matrix_world @ Vector((x - l * 0.18, -0.02, z)); v = import_model("ceramic_vase_01", wx.x, wx.y, wx.z)
    if v:
        fit(v, 0.24, 0.14)
        b = import_model("dry_branches_medium_01", wx.x, wx.y, wx.z + 0.16)
        if b: fit(b, 0.5, 0.32)                                                  # a few dried stems, not a tree
    books(r, x + l * 0.2, z, 3)


BOOKC = ["#2f3a45", "#c9bfae", "#7a4a33", "#e9e4da", "#3f4a3c", "#a3a09a"]
def books(r, x, z, n, standing=False):
    """A small stack of hard-cover books (or a row standing on a shelf)."""
    for k in range(n):
        if standing: box(f"bk{k}", x + k * 0.032, -0.0, z + 0.11 + (k % 3) * 0.01, 0.028, 0.16, 0.22 + (k % 3) * 0.02, {"colour": BOOKC[k % 6], "rough": 0.6}, bevel=0.002, parent=r)
        else: box(f"bk{k}", x + (k % 2) * 0.01, -0.0, z + 0.016 + k * 0.032, 0.2 - k * 0.02, 0.15 - k * 0.012, 0.03, {"colour": BOOKC[k % 6], "rough": 0.6}, bevel=0.002, parent=r).rotation_euler[2] = 0.08 * k


def generic(o, kind="cabinet"):
    r, l, d, h = root_for(o); c = (o.get("category") or "").lower()
    front = sk(o, "front", {"tex": "oak", "scale_m": 1.2, "rough": 0.4, "coat": 0.2}); body = sk(o, "body", WHITE_LAM)
    if c == "wardrobe":
        ctop = ceiling_at(o["x"] + o["length"] / 2, o["y"] + o["width"] / 2) - 0.01; gap = ctop - h
        cabinet(o, r, l, d, ctop if 0.25 < gap < 1.2 else h, sk(o, "front", {"colour": "#d9d4cc", "rough": 0.45, "coat": 0.15}), body, plinth=0.05,
                loft=(gap + 0.003) if 0.25 < gap < 1.2 else (0.55 if h > 2.25 else 0))
    elif c in ("kitchen", "kitchen sink", "kitchen hob", "utility base"):
        if h >= 1.8: cabinet(o, r, l, d, h, front, body, plinth=0.1, doors=1)
        else:
            cabinet(o, r, l, d, h - 0.04, front, body, plinth=0.1, drawers=3 if c == "kitchen hob" else 0, top=sk(o, "top", QUARTZ))
            if c == "kitchen sink":
                box("basin", 0, -0.02, h - 0.07, min(0.6, l - 0.15), d * 0.62, 0.12, CHROME, parent=r)
                cyl("tap", 0, d / 2 - 0.1, h + 0.14, 0.012, 0.28, CHROME, parent=r)
            if c == "kitchen hob":
                box("hob", 0, -0.02, h + 0.006, min(0.75, l - 0.1), d * 0.8, 0.008, {"colour": "#050505", "rough": 0.05, "coat": 1}, parent=r)
                box("chimney", 0, d / 2 - 0.25, 2.05, min(0.9, l), 0.5, 0.1, CHROME, bevel=0.01, parent=r)
                box("duct", 0, d / 2 - 0.15, 2.45, 0.3, 0.25, 0.7, CHROME, parent=r)
    elif c in ("kitchen wall", "utility wall"): cabinet(o, r, l, d, h, front, body)
    elif c == "tv unit":
        cabinet(o, r, l, d, h, front, front, doors=max(2, round(l / 0.6)), hstyle="none")
        box("tv", 0, d / 2 - 0.03, h + 0.5, min(1.45, l * 0.8), 0.03, 0.82, {"colour": "#040404", "rough": 0.05, "coat": 1}, bevel=0.004, parent=r)
    elif c in ("bedside table", "nightstand", "side table"): r.matrix_world; bpy.data.objects.remove(r); return bedside(o)
    elif c == "dresser": cabinet(o, r, l, d, h, front, front, drawers=3); box("mirror", 0, d / 2 - 0.02, h + 0.45, min(0.7, l * 0.6), 0.02, 0.8, CHROME, parent=r)
    elif c in ("bookshelf", "bookcase", "storage"):
        wd = sk(o, "front", {"tex": "oak", "scale_m": 1.0, "rough": 0.4}); n = max(2, round(h / 0.38))
        for s in (-1, 1): box("side", s * (l / 2 - 0.009), 0, h / 2, 0.018, d, h, wd, parent=r)
        for k in range(n + 1): box(f"shelf{k}", 0, 0, (h - 0.018) * k / n + 0.009, l - 0.036, d, 0.018, wd, parent=r)
        for k in range(1, n):
            books(r, -l / 2 + 0.06, (h - 0.018) * k / n + 0.018, max(4, int(l / 0.05) // 2), standing=True)
    elif c in ("study", "desk"): table(o)
    elif c in ("wc", "toilet", "water closet"):
        soft("bowl", 0, -0.05, 0.22, l * 0.8, d * 0.75, 0.4, {"colour": "#fbfbf9", "rough": 0.05, "coat": 1}, level=2, parent=r)
        box("cistern", 0, d / 2 - 0.08, 0.5, l * 0.85, 0.16, 0.5, {"colour": "#fbfbf9", "rough": 0.05, "coat": 1}, bevel=0.03, parent=r)
    elif c in ("vanity", "vanity unit"):
        cabinet(o, r, l, d, h - 0.04, front, body, plinth=0.1, top=sk(o, "top", QUARTZ), hstyle="none")
        soft("basin", 0, -0.02, h + 0.06, min(0.48, l * 0.6), min(0.36, d * 0.7), 0.12, {"colour": "#fbfbf9", "rough": 0.05, "coat": 1}, level=2, parent=r)
    elif c in ("shower enclosure", "shower"):
        box("tray", 0, 0, 0.03, l, d, 0.06, {"colour": "#f5f5f3", "rough": 0.2}, parent=r)
        box("glass", 0, -d / 2 + 0.01, h / 2, l, 0.008, h, {"colour": "#ffffff", "rough": 0.0, "trans": 1.0}, parent=r)
    elif c in ("plant", "planter"): bpy.data.objects.remove(r); place_plant(o["x"] + o["length"] / 2, o["y"] + o["width"] / 2); return None
    else: cabinet(o, r, l, d, h, front, body)
    return r


def place_plant(x, y, height=1.1, model="potted_plant_01"):
    p = import_model(model, x, y, 0)
    if p: ph = model_height(p) or 1.0; p.scale = (height / ph,) * 3
    return p


def real_model(o):
    """M45: the product's real 3D model (normalised GLB: origin at the footprint centre on the floor), turned to face the room and scaled to
    the item's EXACT catalogue size — what the client buys is what the render shows."""
    r, l, d, h = root_for(o); spec = o["model"]
    before = set(bpy.data.objects)
    try: bpy.ops.import_scene.gltf(filepath=spec["glb"])
    except Exception as e: log(f"model {o.get('name')}: {e}"); bpy.data.objects.remove(r); return None
    new = [x for x in bpy.data.objects if x not in before]
    holder = bpy.data.objects.new(f"{o['id']}_model", None); link(holder); holder.parent = r
    for x in new:
        if x.parent is None: x.parent = holder
    holder.rotation_euler[2] = math.radians(spec.get("turn") or 0)
    bpy.context.view_layer.update()
    if spec.get("auto_turn"):                                                # a long model goes the long way (never squash a coffee table sideways)
        inv0 = r.matrix_world.inverted(); q = [inv0 @ (x.matrix_world @ Vector(c)) for x in new if x.type == "MESH" for c in x.bound_box]
        if q and ((max(p.x for p in q) - min(p.x for p in q)) < (max(p.y for p in q) - min(p.y for p in q))) != (l < d):
            holder.rotation_euler[2] += math.pi / 2; spec = {**spec, "turn": (spec.get("turn") or 0) + 90}; bpy.context.view_layer.update()
    inv = r.matrix_world.inverted()
    ps = [inv @ (x.matrix_world @ Vector(c)) for x in new if x.type == "MESH" for c in x.bound_box]
    if not ps: return r
    sx = max(p.x for p in ps) - min(p.x for p in ps); sy = max(p.y for p in ps) - min(p.y for p in ps); sz = max(p.z for p in ps) - min(p.z for p in ps)
    k = (l / sx if sx else 1, d / sy if sy else 1, h / sz if sz else 1)
    turn = (spec.get("turn") or 0) % 180
    holder.scale = (k[1], k[0], k[2]) if turn == 90 else k                    # scale is applied before the turn
    bpy.context.view_layer.update()
    ps = [inv @ (x.matrix_world @ Vector(c)) for x in new if x.type == "MESH" for c in x.bound_box]
    holder.location = (-(max(p.x for p in ps) + min(p.x for p in ps)) / 2, -(max(p.y for p in ps) + min(p.y for p in ps)) / 2, -min(p.z for p in ps))
    if (o.get("category") or "").lower() in ("bedside table", "nightstand", "side table"): decor_on(r, 0, h + 0.005, l, d)
    return r


BUILD = {"bed": bed, "sofa": sofa, "armchair": sofa, "accent chair": sofa, "lounge chair": sofa, "outdoor chair": sofa,
         "dining table": lambda o: table(o, abs(o["length"] - o["width"]) < 50 / 1000), "coffee table": table, "centre table": table, "center table": table,
         "outdoor table": table, "dining chair": chair, "chair": chair, "study chair": office_chair, "office chair": office_chair, "pooja unit": mandir, "mandir": mandir}
log("furniture")
for o in SPEC.get("objects", []):
    c = (o.get("category") or "").lower()
    try: (real_model if o.get("model") else (BUILD.get(c) or generic))(o)
    except Exception as e: log(f"furniture {o.get('name')}: {e}")

# ── feature wall ─────────────────────────────────────────────────────────────
log("feature wall")
A = FIN.get("accent")
def on_wall(wall, u, off):
    """(x, y, yaw) of a point u metres along a box side (west→east on N/S, south→north on W/E), `off` metres into the room."""
    return {"N": (u, W - off, 0.0), "S": (u, off, math.pi), "W": (off, u, math.pi / 2), "E": (L - off, u, -math.pi / 2)}[wall]
if A:
    wall = A["wall"]; u0, u1 = A["from"], A["to"]; z0 = A.get("z0", 0); hgt = A["height"]; wl = u1 - u0
    fr = bpy.data.objects.new("feature", None); link(fr); cx, cy, yaw = on_wall(wall, (u0 + u1) / 2, 0.0)
    fr.location = (cx, cy, z0); fr.rotation_euler[2] = yaw
    t = A["type"]; col = A.get("colour")
    # doors / windows on this wall stay open: the feature wall is built in pieces between them (u = along the wall, from its centre)
    mid_u = (u0 + u1) / 2; holes = []
    for o in OPS:
        on = {"N": abs(o["y0"] - W) < 0.02 and abs(o["y1"] - W) < 0.02, "S": abs(o["y0"]) < 0.02 and abs(o["y1"]) < 0.02,
              "W": abs(o["x0"]) < 0.02 and abs(o["x1"]) < 0.02, "E": abs(o["x0"] - L) < 0.02 and abs(o["x1"] - L) < 0.02}[wall]
        if not on: continue
        a, b = sorted((o["x0"], o["x1"]) if wall in "NS" else (o["y0"], o["y1"]))
        holes.append((a - mid_u - 0.05, b - mid_u + 0.05))
    if wall in ("S", "E"): holes = [(-b, -a) for a, b in holes]          # local +X runs the other way on these walls
    def spans():
        out, cur = [], -wl / 2
        for a, b in sorted(holes):
            if b <= cur or a >= wl / 2: continue
            if a > cur: out.append((cur, a))
            cur = max(cur, b)
        if cur < wl / 2: out.append((cur, wl / 2))
        return [(a, b) for a, b in out if b - a > 0.05]
    def in_hole(x): return any(a <= x <= b for a, b in holes)
    def slab(name, y, depth, matref):
        for k, (a, b) in enumerate(spans()): box(f"{name}{k}", (a + b) / 2, y, hgt / 2, b - a, depth, hgt, matref, parent=fr)
    fmat = RM.get("feature")
    wood = fmat or ({"tex": "oak", "scale_m": 1.4, "rough": 0.45, "coat": 0.1} if STYLE in ("modern", "scandinavian", "minimal") else {"tex": "walnut", "scale_m": 1.4, "rough": 0.45})
    led = {"colour": "#ffe3b8", "emit": 18.0}
    if t == "FLUTED_WOOD":
        n = max(4, int(wl / 0.16))                                            # wide vertical planks with V-grooves (like the reference)
        for k in range(n):
            px = -wl / 2 + wl * (k + 0.5) / n
            if not in_hole(px): box(f"plank{k}", px, -0.02, hgt / 2, wl / n - 0.004, 0.025, hgt, wood, bevel=0.002, parent=fr)
        if not holes and (SPEC.get("room") or {}).get("type") in ("MASTER_BEDROOM", "BEDROOM", "GUEST_BEDROOM", "KIDS_BEDROOM") and wl > 1.8 and hgt > 1.9:
            # arch inset with botanical wallpaper and a hidden LED line along the arch
            rad = min(wl * 0.42, (hgt - 0.05) / 2 + 0.25); spring = min(hgt - rad - 0.05, 1.0)
            pts = [(-rad, 0)] + [(-rad * math.cos(a), spring + rad * math.sin(a)) for a in [i * math.pi / 32 for i in range(33)]] + [(rad, 0)]
            me = bpy.data.meshes.new("arch"); bm = bmesh.new(); vs = [bm.verts.new((x, 0, z)) for x, z in pts]; bm.faces.new(vs)
            ext = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:]); bmesh.ops.translate(bm, verts=[v for v in ext["geom"] if isinstance(v, bmesh.types.BMVert)], vec=(0, -0.008, 0))
            bm.to_mesh(me); bm.free(); arch = link(bpy.data.objects.new("arch", me)); arch.parent = fr; arch.location = (0, -0.033, 0)
            setmat(arch, {"tex": "jacquard", "scale_m": 0.35, "tint": "#d3c3ad", "contrast": True, "rough": 0.8, "bump": 0.5})        # light beige patterned wallpaper
            cu = bpy.data.curves.new("archled", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.004
            sp = cu.splines.new("POLY"); arc = [(-rad * math.cos(a), spring + rad * math.sin(a)) for a in [i * math.pi / 48 for i in range(49)]]
            sp.points.add(len(arc) - 1)
            for p, (x, z) in zip(sp.points, arc): p.co = (x * 1.02, -0.045, z * 1.0 + 0.01, 1)
            lo = link(bpy.data.objects.new("archled", cu)); lo.parent = fr; lo.data.materials.append(material(led))
    elif t == "PANELLING":                                                   # PU panels with brass strips, white fluted sides (like the reference)
        side = min(0.45, wl * 0.15); mid = wl - 2 * side; n = max(2, round(mid / 0.6))
        pmat = {"colour": col or "#9b9892", "rough": 0.45, "coat": 0.2}
        for k, (a, b) in enumerate(spans()):                                   # pieces between the doors / windows on this wall
            a2, b2 = max(a, -mid / 2), min(b, mid / 2)
            if b2 - a2 > 0.05:
                box(f"panel{k}", (a2 + b2) / 2, -0.015, hgt / 2, b2 - a2, 0.02, hgt, pmat, parent=fr)
                box(f"ledtop{k}", (a2 + b2) / 2, -0.03, hgt - 0.01, b2 - a2, 0.01, 0.01, led, parent=fr)
        for k in range(1, n):
            bx = -mid / 2 + mid * k / n
            if not in_hole(bx): box(f"brass{k}", bx, -0.026, hgt / 2, 0.012, 0.004, hgt, BRASS, parent=fr)
        for s in (-1, 1):
            for k in range(int(side / 0.03)):
                fx = s * (mid / 2 + 0.015 + k * 0.03)
                if not in_hole(fx): cyl(f"flute{s}{k}", fx, -0.015, hgt / 2, 0.013, hgt, {"colour": "#f1efea", "rough": 0.5}, verts=12, parent=fr)
    elif t in ("WALLPAPER",): slab("wp", -0.004, 0.004, fmat or {"tex": "jacquard", "scale_m": 0.6, "tint": col or "#cbb9a0", "rough": 0.8})
    elif t == "STONE": slab("stone", -0.012, 0.02, fmat or {"marble": True, "base": "#ebe5dc", "vein": "#5e5852", "rough": 0.12, "coat": 0.5})   # large slabs, darker veins
    elif t == "BRICK": slab("brick", -0.012, 0.02, fmat or {"tex": "brick", "scale_m": 1.0, "rough": 0.9, "bump": 1.0})
    elif t == "TILE": slab("tile", -0.006, 0.008, fmat or {"tex": "mosaic", "scale_m": 0.6, "rough": 0.15, "coat": 0.5})
    elif t == "JAALI":
        box("jaali_back", 0, -0.004, hgt / 2, wl, 0.004, hgt, {"colour": "#ffd9a0", "emit": 3.0}, parent=fr)
        n = max(3, int(wl / 0.18))
        for k in range(n + 1): box(f"jv{k}", -wl / 2 + wl * k / n, -0.02, hgt / 2, 0.025, 0.02, hgt, wood, parent=fr)
        for k in range(int(hgt / 0.18) + 1): box(f"jh{k}", 0, -0.02, k * 0.18, wl, 0.02, 0.025, wood, parent=fr)
    else: slab("accent", -0.003, 0.004, fmat or {"colour": col or "#6b4a32", "rough": 0.85})
    # switchboards beside the bed on the feature wall
    bedo = next((o for o in SPEC.get("objects", []) if (o.get("category") or "").lower() == "bed"), None)
    if bedo and bedo.get("wall") == wall:
        bl = bedo["length"] if wall in "NS" else bedo["width"]; bc = (bedo["x"] + bedo["length"] / 2) if wall in "NS" else (bedo["y"] + bedo["width"] / 2)
        for s in (-1, 1):
            px, py, yw = on_wall(wall, bc + s * (bl / 2 + 0.25), 0.045)
            box(f"switch{s}", px, py, 0.72, 0.16, 0.01, 0.08, DARK, bevel=0.002, rot=yw)

# ── ceiling: profile LED lines, downlights, cove, fan, AC ────────────────────
log("ceiling + lights")
cz = lambda x, y: ceiling_at(x, y) - 0.002
LON = SPEC["light"].get("lights_on", True)
if (FIN.get("ceiling") or {}).get("type") in ("COVE", "ISLAND"):
    c = FIN["ceiling"]; b = c.get("border", 600) / 1000 if c.get("border", 600) > 50 else c.get("border", 0.6); drop = (c.get("drop", 250) / 1000) if c.get("drop", 250) > 5 else c.get("drop", 0.25)
    for (x0, y0, x1, y1) in ((0, 0, L, b), (0, W - b, L, W), (0, b, b, W - b), (L - b, b, L, W - b)):
        box("fc", (x0 + x1) / 2, (y0 + y1) / 2, cz((x0 + x1) / 2, (y0 + y1) / 2) - drop / 2, x1 - x0, y1 - y0, drop, ceil_mat)
    if LON:
        for (x0, y0, x1, y1) in ((b, b, L - b, b), (b, W - b, L - b, W - b), (b, b, b, W - b), (L - b, b, L - b, W - b)):
            box("cove", (x0 + x1) / 2, (y0 + y1) / 2, cz(0, 0) - drop + 0.03, max(0.01, x1 - x0), max(0.01, y1 - y0), 0.01, {"colour": "#ffe1b0", "emit": 10.0})
# linear LED profiles set into the ceiling (two runs along the long side), like the references
runs = ([(0.55, W * 0.28, L - 0.55, W * 0.28), (0.55, W * 0.72, L - 0.55, W * 0.72)] if L >= W else [(L * 0.28, 0.55, L * 0.28, W - 0.55), (L * 0.72, 0.55, L * 0.72, W - 0.55)])
for k, (x0, y0, x1, y1) in enumerate(runs):
    box(f"profile{k}", (x0 + x1) / 2, (y0 + y1) / 2, cz((x0 + x1) / 2, (y0 + y1) / 2), max(0.025, x1 - x0), max(0.025, y1 - y0), 0.006,
        {"colour": "#fff6e8", "emit": 25.0 if LON else 0.0} if LON else {"colour": "#e8e8e8", "rough": 0.3})
for i, (x, y) in enumerate(SPEC.get("downlights", [])):
    cyl(f"dl{i}", x, y, cz(x, y), 0.045, 0.006, {"colour": "#fff4e0", "emit": 30.0} if LON else CHROME, verts=24)
    if LON:
        bpy.ops.object.light_add(type="SPOT", location=(x, y, cz(x, y) - 0.02)); s = bpy.context.active_object
        s.data.energy = 35; s.data.spot_size = math.radians(95); s.data.spot_blend = 0.9; s.data.shadow_soft_size = 0.03; s.data.color = (1.0, 0.9, 0.78)
def model_span(root):
    xs = [(o.matrix_world @ Vector(c)) for o in root.children_recursive if o.type == "MESH" for c in o.bound_box]
    return max(max(v.x for v in xs) - min(v.x for v in xs), max(v.y for v in xs) - min(v.y for v in xs)) if xs else 0
def ceiling_fan(x, y):
    """Black 3-blade designer fan (like the reference renders): canopy flush with the ceiling, short rod, motor, long tapered blades."""
    top = ceiling_at(x, y); blk = {"colour": "#111111", "rough": 0.38, "coat": 0.2}
    g = bpy.data.objects.new("fan", None); link(g); g.location = (x, y, top)
    cyl("canopy", 0, 0, -0.03, 0.07, 0.06, blk, parent=g); cyl("rod", 0, 0, -0.12, 0.012, 0.14, blk, parent=g)
    soft("motor", 0, 0, -0.24, 0.2, 0.2, 0.09, blk, level=2, parent=g)
    for k in range(3):
        me = bpy.data.meshes.new(f"blade{k}"); bm = bmesh.new()
        prof = [(0.09, -0.05), (0.3, -0.07), (0.62, -0.06), (0.66, 0.0), (0.62, 0.035), (0.3, 0.05), (0.09, 0.04)]
        vs = [bm.verts.new((px, py, 0)) for px, py in prof]; bm.faces.new(vs)
        ext = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:]); bmesh.ops.translate(bm, verts=[v for v in ext["geom"] if isinstance(v, bmesh.types.BMVert)], vec=(0, 0, 0.012))
        bm.to_mesh(me); bm.free(); b = link(bpy.data.objects.new(f"blade{k}", me)); b.parent = g
        b.location = (0, 0, -0.25); b.rotation_euler = (0.06, 0, k * 2 * math.pi / 3 + 0.4)
        bv = b.modifiers.new("bevel", "BEVEL"); bv.width = 0.004; bv.segments = 2
        sub = b.modifiers.new("sub", "SUBSURF"); sub.levels = 2; sub.render_levels = 2
        for p_ in me.polygons: p_.use_smooth = True
        setmat(b, blk)
fan_x, fan_y = L / 2, W / 2
bedo2 = next((o for o in SPEC.get("objects", []) if (o.get("category") or "").lower() == "bed"), None)
if bedo2: fan_x, fan_y = bedo2["x"] + bedo2["length"] / 2, bedo2["y"] + bedo2["width"] / 2     # over the bed, like the references
ceiling_fan(fan_x, fan_y)
win = next((o for o in OPS if o["kind"] == "WINDOW"), None)
NO_AC = ("KITCHEN", "BATHROOM", "TOILET", "UTILITY", "LAUNDRY", "WASH_AREA", "POOJA", "FOYER", "PASSAGE", "STORE", "BALCONY", "VERANDAH")   # as the electrical plan
if win and (ROOM.get("type") or "") not in NO_AC and ceiling_at(win["x0"], win["y0"]) - (win["sill"] + win["height"]) > 0.38:     # split AC above the window
    ux, uy = (win["x1"] - win["x0"]), (win["y1"] - win["y0"]); ln = math.hypot(ux, uy); ux, uy = ux / ln, uy / ln
    mx, my = (win["x0"] + win["x1"]) / 2 + win["nx"] * 0.12, (win["y0"] + win["y1"]) / 2 + win["ny"] * 0.12
    box("ac", mx, my, win["sill"] + win["height"] + 0.22, 0.95, 0.22, 0.3, {"colour": "#f7f7f5", "rough": 0.3, "coat": 0.3}, bevel=0.04, rot=math.atan2(uy, ux))

# ── curtains / blinds, rug, art, plants ──────────────────────────────────────
log("soft furnishings + decor")
def curtain_panel(name, w, h, matref, parent):
    me = bpy.data.meshes.new(name); bm = bmesh.new(); nx, nz = max(8, int(w / 0.02)), 6
    rows = [[bm.verts.new((-w / 2 + w * i / nx, 0.04 * math.sin(i / nx * w / 0.11 * math.pi), h * j / nz)) for i in range(nx + 1)] for j in range(nz + 1)]
    for j in range(nz):
        for i in range(nx): bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
    bm.to_mesh(me); bm.free(); ob = link(bpy.data.objects.new(name, me)); ob.parent = parent
    so = ob.modifiers.new("solid", "SOLIDIFY"); so.thickness = 0.006; ob.modifiers.new("sub", "SUBSURF").levels = 1
    for p in me.polygons: p.use_smooth = True
    return setmat(ob, matref)
for k, c in enumerate(FIN.get("curtains") or []):
    u0, u1 = c["offset"], c["offset"] + c["width"]; mid = (u0 + u1) / 2
    px, py, yw = on_wall(c["wall"], mid, 0.12); top = ceiling_at(px, py) - 0.03
    g = bpy.data.objects.new(f"curt{k}", None); link(g); g.location = (px, py, 0); g.rotation_euler[2] = yw
    cm = RM.get("curtains") or {"tex": "linen", "scale_m": 0.6, "tint": c.get("colour") or "#cfc6b8", "sheen": 0.6, "rough": 0.9}
    if c.get("kind") == "BLIND":                                                  # roman blind, a third raised: flat fabric, crisp folds at the bottom
        g.location = on_wall(c["wall"], mid, 0.07)[:2] + (0,)
        top_b = c["sill"] + c["height"] + 0.08; bh = c["height"] * 0.62; bw = (u1 - u0) + 0.08
        box(f"blind{k}", 0, 0, top_b - bh / 2, bw, 0.008, bh, cm, parent=g)
        for f in range(3): box(f"fold{k}{f}", 0, -0.008 - f * 0.004, top_b - bh + 0.04 + f * 0.07, bw, 0.012, 0.075, cm, bevel=0.004, parent=g)
        box(f"blindrail{k}", 0, 0.004, top_b + 0.02, bw + 0.02, 0.03, 0.04, {"colour": "#f3f2ef", "rough": 0.5}, parent=g)
    else:
        pw = max(0.4, (u1 - u0) * 0.32)
        for s in (-1, 1):
            p = curtain_panel(f"cp{k}{s}", pw, top - 0.02, cm, g); p.location = (s * ((u1 - u0) / 2 + 0.25 - pw / 2), 0, 0.01)
        box(f"track{k}", 0, 0.02, top, (u1 - u0) + 0.6, 0.03, 0.02, DARK, parent=g)
if FIN.get("rug"):
    rg = FIN["rug"]; box("rug", rg["x"] + rg["length"] / 2, rg["y"] + rg["width"] / 2, 0.006, rg["length"], rg["width"], 0.012,
                         {"tex": "fabric_pattern_2", "scale_m": 0.8, "tint": rg.get("colour") or "#b9b2a6", "rough": 1.0, "sheen": 0.4})
def art_piece(k, a):
    """Framed abstract art like a designer would hang: thin black frame, cream canvas, a large disc / arch and blocks in the palette."""
    w, h = a["width"], a["height"]; cols = (a.get("colours") or []) + ["#c7a24a", "#2f4f6f", "#b5835a"]
    px, py, yw = on_wall(a["wall"], a["pos"] + w / 2, 0.02)
    g = link(bpy.data.objects.new(f"art{k}", None)); g.location = (px, py, a["z"] + h / 2); g.rotation_euler = (0, 0, yw)
    box(f"artframe{k}", 0, 0, 0, w + 0.03, 0.03, h + 0.03, DARK, bevel=0.003, parent=g)
    box(f"canvas{k}", 0, -0.016, 0, w - 0.01, 0.004, h - 0.01, {"colour": "#efe8dc", "rough": 0.95}, parent=g)
    m = min(w, h); v = k % 3
    def disc(name, x, z, r, col):
        cyl(name, x, -0.02, z, r, 0.004, {"colour": col, "rough": 0.9}, verts=48, parent=g); ob = bpy.context.active_object
        ob.rotation_euler = (math.pi / 2, 0, 0)
    if v == 0:      # sun over hills
        disc(f"sun{k}", -w * 0.12, h * 0.12, m * 0.24, cols[0])
        box(f"hill{k}", 0, -0.021, -h * 0.28, w * 0.86, 0.004, h * 0.3, {"colour": cols[1], "rough": 0.9}, parent=g)
        box(f"line{k}", w * 0.2, -0.022, h * 0.05, 0.006, 0.004, h * 0.55, {"colour": "#1f1f1f", "rough": 0.9}, parent=g)
    elif v == 1:    # arch and block
        box(f"arch{k}", -w * 0.14, -0.02, -h * 0.12, w * 0.4, 0.004, h * 0.5, {"colour": cols[0], "rough": 0.9}, parent=g)
        disc(f"archtop{k}", -w * 0.14, h * 0.13, w * 0.2, cols[0])
        box(f"block{k}", w * 0.2, -0.021, -h * 0.05, w * 0.28, 0.004, h * 0.5, {"colour": cols[1], "rough": 0.9}, parent=g)
        disc(f"dot{k}", w * 0.22, h * 0.32, m * 0.06, "#1f1f1f")
    else:           # layered bands
        for i, (zz, cc) in enumerate(((-0.3, cols[1]), (-0.08, cols[0]), (0.14, cols[2]))):
            box(f"band{k}{i}", (i - 1) * w * 0.06, -0.02 - i * 0.0005, h * zz, w * (0.7 - i * 0.12), 0.004, h * 0.16, {"colour": cc, "rough": 0.9}, parent=g)
        disc(f"moon{k}", w * 0.22, h * 0.3, m * 0.1, "#f6f1e7")
    return g


for k, a in enumerate(FIN.get("art") or []): art_piece(k, a)
for k, p in enumerate(FIN.get("plants") or []):
    place_plant(p["x"], p["y"], 1.15, "potted_plant_02" if k % 2 else "potted_plant_01")

# ── sun, sky, camera, render ─────────────────────────────────────────────────
log("sun + sky + camera")
world = bpy.data.worlds.new("sky"); scn.world = world; world.use_nodes = True; wn = world.node_tree
hdr = MAN.get("hdris", {}).get(SPEC["light"].get("sky", "day"))
if hdr:
    env = wn.nodes.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(os.path.join(ASSETS, hdr))
    wn.links.new(env.outputs["Color"], wn.nodes["Background"].inputs["Color"])
wn.nodes["Background"].inputs["Strength"].default_value = 1.0 * SPEC["light"].get("day", 0.8) + 0.05
hour = SPEC["light"].get("hour", 11.0); t = min(1, max(0, (hour - 6) / 12))
az = math.radians(90 + 180 * t); el = math.radians(max(4, 60 * math.sin(math.pi * t)))
if SPEC["light"].get("day", 0.8) > 0.05:
    bpy.ops.object.light_add(type="SUN"); sun = bpy.context.active_object; sun.data.energy = 3.5 * SPEC["light"]["day"]; sun.data.angle = math.radians(1.5)
    d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))        # east +X, north +Y
    sun.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler(); sun.data.color = (1.0, 0.95, 0.88)
cam = SPEC["camera"]
cd = bpy.data.cameras.new("cam"); cd.lens = cam.get("lens", 18); cd.sensor_width = 36; cd.clip_start = cam.get("clip", 0.05)   # small rooms: clip through the wall
co = link(bpy.data.objects.new("cam", cd)); co.location = cam["pos"]
co.rotation_euler = (Vector(cam["target"]) - Vector(cam["pos"])).to_track_quat("-Z", "Y").to_euler(); scn.camera = co
cd.shift_y = cam.get("shift_y", 0.0)

Q = SPEC["quality"]
scn.render.engine = "CYCLES"; cy = scn.cycles; cy.device = "CPU"; cy.samples = Q["samples"]; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.04
cy.use_denoising = True; cy.denoiser = "OPENIMAGEDENOISE"
cy.max_bounces = 6; cy.diffuse_bounces = 3; cy.glossy_bounces = 3; cy.transmission_bounces = 6; cy.transparent_max_bounces = 6
cy.caustics_reflective = False; cy.caustics_refractive = False; cy.blur_glossy = 1.0; cy.sample_clamp_indirect = 8
scn.render.resolution_x, scn.render.resolution_y = Q["w"], Q["h"]; scn.render.resolution_percentage = 100
scn.render.threads_mode = "AUTO"
vs = scn.view_settings; vs.view_transform = "AgX"
try: vs.look = "AgX - Medium High Contrast"
except Exception: pass
vs.exposure = SPEC["light"].get("exposure", 0.9)
scn.render.image_settings.file_format = "PNG"; scn.render.filepath = OUT
# step the cloth simulations so the bedding has settled, then render that frame
FR = 35; scn.frame_start, scn.frame_end = 1, FR
log("draping bedding")
for f in range(1, FR + 1): scn.frame_set(f)
log(f"rendering {Q['w']}x{Q['h']} @ {Q['samples']} samples")
bpy.ops.render.render(write_still=True)
log(f"done {OUT}")
