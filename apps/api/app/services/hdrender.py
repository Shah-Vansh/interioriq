"""M44 HD renders: a SAVED room design → a Blender (Cycles) scene → a studio-style image (render-quality light bounce, real textures,
draped bedding, decor). Blender is free and optional: tools/blender-*/blender.exe or BLENDER_PATH. Assets: python -m app.render_assets fetch.

spec() builds the JSON the Blender script reads (metres): room shell + openings + structures, furniture with the wall each piece backs onto
and the material of each part (front / body / top / fabric / wood) from the room's colours & laminates, the design concept, downlights from the
ceiling plan, a camera framed like an interior photographer's (eye height, wide lens, verticals straight) and render quality.
run() renders it in a subprocess; jobs are queued in render_jobs and a worker thread renders one at a time."""
import glob
import json
import math
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from app.core.config import settings
from app.models import models as m
from app.services import geometry, materials as mats, mep

QUALITY = {"draft": {"w": 1280, "h": 720, "samples": 32}, "good": {"w": 1920, "h": 1080, "samples": 96}, "best": {"w": 2560, "h": 1440, "samples": 256}}
VIEWS = ("front", "corner", "door")
FLOOR_TEX = {"MARBLE": ("marble_white", 1.6), "STONE": ("marble_tiles", 1.2), "TILE": ("floor_tiles", 1.2), "TERRAZZO": ("terrazzo", 1.2),
             "CONCRETE": ("concrete", 2.0), "WOOD": ("oak_planks", 2.4)}
# M45: free CC0 default models (Poly Haven) used when a catalogue item has no model of its own — chosen BY THE ROOM'S STYLE (a chesterfield
# belongs in a luxury room, not a modern one); a category with no fitting model keeps the generated one. Fronts face -Y already (turn 0).
_MODERN = {"armchair": ("modern_arm_chair_01",), "accent chair": ("modern_arm_chair_01",), "lounge chair": ("mid_century_lounge_chair",),
           "ottoman": ("Ottoman_01",), "coffee table": ("coffee_table_round_01", "modern_coffee_table_01"), "centre table": ("coffee_table_round_01",),
           "center table": ("coffee_table_round_01",), "side table": ("side_table_01",), "dining chair": ("dining_chair_02",)}
DEFAULTS = {
    "modern": _MODERN, "minimal": _MODERN, "scandinavian": {**_MODERN, "coffee table": ("modern_coffee_table_01",)},
    "luxury": {**_MODERN, "sofa": ("sofa_03",), "armchair": ("ArmChair_01", "modern_arm_chair_01")},
    "traditional": {"sofa": ("sofa_02", "Sofa_01"), "armchair": ("ArmChair_01",), "accent chair": ("ArmChair_01",), "coffee table": ("CoffeeTable_01",),
                    "centre table": ("CoffeeTable_01",), "side table": ("side_table_01",), "dining chair": ("dining_chair_02",), "ottoman": ("Ottoman_01",)},
    "industrial": {**_MODERN, "armchair": ("mid_century_lounge_chair",), "bookshelf": ("Shelf_01",), "stool": ("metal_stool_02",)},
    "boho": {**_MODERN, "coffee table": ("modern_coffee_table_01",)},
}
DEFAULT_TURN: dict[str, int] = {}


def model_for(db, o: dict, mf: dict, use_defaults: bool = True, style: str | None = None) -> dict | None:
    """The real 3D model for a placed object: its catalogue item's own (by SKU), else a free default for its category."""
    from app.services import models3d
    it = db.query(m.FurnitureItem).filter_by(sku=o.get("sku")).first() if o.get("sku") else None
    if it and it.model_file and models3d.path(it.model_file):
        return {"glb": str(models3d.path(it.model_file)), "turn": it.model_turn or 0, "own": True}
    if not use_defaults: return None
    glbs = (mf or {}).get("glb") or {}
    for pid in DEFAULTS.get(style or "modern", _MODERN).get((o.get("category") or "").strip().lower(), ()):
        if pid in glbs: return {"glb": os.path.join(str(_assets_root()), glbs[pid]["glb"]), "turn": DEFAULT_TURN.get(pid, 0), "own": False, "id": pid, "auto_turn": True}
    return None


def _assets_root():
    from app import render_assets
    return render_assets.root()


BODY_ON = {"wardrobe", "kitchen wall", "utility wall", "utility tall", "broom cabinet", "kitchen", "kitchen sink", "kitchen hob", "kitchen filler", "utility base", "utility cabinet"}
TOP_ON = {"kitchen", "kitchen sink", "kitchen hob", "utility base", "vanity", "vanity unit"}


def blender() -> str | None:
    if settings.BLENDER_PATH and Path(settings.BLENDER_PATH).exists(): return settings.BLENDER_PATH
    tools = Path(__file__).resolve().parents[4] / "tools"
    found = sorted(glob.glob(str(tools / "blender-*" / "blender.exe")) + glob.glob(str(tools / "blender-*" / "blender")))
    return found[-1] if found else None


def status() -> dict:
    from app import render_assets
    b = blender(); mf = render_assets.manifest()
    return {"blender": b, "ready": bool(b), "assets": bool(mf), "textures": len((mf or {}).get("textures", {})), "models": len((mf or {}).get("models", {}))}


def _lib(db, assign: dict | None) -> dict:
    from app.services import photos
    out = {}
    for g, v in (assign or {}).items():
        if not v: continue
        mat = db.get(m.FinishMaterial, v["material_id"]) if v.get("material_id") else None
        if mat:
            p = photos.path(mat.photo, "full")
            out[g] = ({"image": str(p), "tile_m": mat.tile_mm / 1000, "finish": mat.finish} if p else
                      {"colour": mat.colour, "rough": {"MATT": 0.7, "SUEDE": 0.55, "SATIN": 0.4, "GLOSS": 0.18, "HIGH_GLOSS": 0.05}.get(mat.finish, 0.5),
                       "coat": 1.0 if mat.finish in ("GLOSS", "HIGH_GLOSS") else 0.15})
            if mat.kind in ("FABRIC", "LEATHER"): out[g]["sheen"] = 0.7
        elif v.get("colour"):
            out[g] = {"colour": v["colour"]}
    return out


def _part_ref(group: str, ref: dict, part: str) -> dict:
    """A plain colour becomes the right finish for the part: a lacquered laminate, a woven fabric, a tinted veneer, matt paint."""
    if "colour" not in ref or len(ref) > 1: return ref
    c = ref["colour"]
    if part == "fabric": return {"tex": "linen", "scale_m": 0.45, "tint": c, "sheen": 0.6, "rough": 0.85}
    if part == "wood": return {"tex": "oak", "scale_m": 1.0, "tint": c, "rough": 0.4, "coat": 0.2}
    if part == "top": return {"tex": "marble_white", "scale_m": 1.2, "tint": c, "rough": 0.15, "coat": 0.4}
    return {"colour": c, "rough": 0.42, "coat": 0.15}


def _skin(category: str, refs: dict, own_colour: str | None) -> dict:
    c = (category or "").strip().lower(); out = {}
    front = next((g for g in ("wardrobe", "kitchen_base", "kitchen_wall", "tv_unit", "storage") if c in mats.GROUPS[g][2]), None)
    if front and front in refs and not own_colour: out["front"] = _part_ref(front, refs[front], "front")
    if own_colour and front: out["front"] = {"colour": own_colour, "rough": 0.42, "coat": 0.15}
    if c in BODY_ON and "carcass" in refs: out["body"] = _part_ref("carcass", refs["carcass"], "body")
    elif front and "front" in out: out["body"] = out["front"]
    if c in TOP_ON and "countertop" in refs: out["top"] = _part_ref("countertop", refs["countertop"], "top")
    fab = next((g for g in ("bed", "sofa") if c in mats.GROUPS[g][2]), None)
    if fab and (fab in refs or own_colour): out["fabric"] = _part_ref(fab, {"colour": own_colour} if own_colour else refs[fab], "fabric")
    if c in mats.GROUPS["wood"][2] and ("wood" in refs or own_colour): out["wood"] = _part_ref("wood", {"colour": own_colour} if own_colour else refs["wood"], "wood")
    return out


def _mm(v): return None if v is None else v / 1000


def _lift(hexc: str, amt: float = 0.55) -> str:
    """Painted walls photograph lighter than their swatch (light bounces all round a room): blend the paint colour toward white."""
    h = hexc.lstrip("#"); c = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(v + (255 - v) * amt):02x}" for v in c)


def _finishes_m(f: dict | None) -> dict:
    """The design concept with its millimetres turned into metres (Blender works in metres)."""
    if not f: return {}
    f = json.loads(json.dumps(f))
    if f.get("accent"):
        for k in ("from", "to", "height", "z0"): f["accent"][k] = _mm(f["accent"].get(k, 0))
    if f.get("ceiling"):
        for k in ("border", "drop"):
            if f["ceiling"].get(k) is not None: f["ceiling"][k] = _mm(f["ceiling"][k])
    for c in f.get("curtains") or []:
        for k in ("offset", "width", "sill", "height"): c[k] = _mm(c[k])
    if f.get("rug"):
        for k in ("x", "y", "length", "width"): f["rug"][k] = _mm(f["rug"][k])
    for a in f.get("art") or []:
        for k in ("pos", "width", "height", "z"): a[k] = _mm(a[k])
    for p in f.get("plants") or []: p["x"], p["y"] = _mm(p["x"]), _mm(p["y"])
    return f


def open_side(kind: str | None, ops: list[dict]) -> str | None:
    """A balcony / verandah is open on its outer side: the wall opposite the door (a parapet with a glass railing and the sky beyond)."""
    if kind != "OUTDOOR": return None
    door = next((o["wall"] for o in ops if o["kind"] == "DOOR" and o.get("wall") in ("N", "S", "E", "W")), "S")
    return {"N": "S", "S": "N", "E": "W", "W": "E"}[door]


SMALL_ROOM = 2800      # mm: rooms shallower than this are shot from behind the opposite wall (clipped), like an archviz cut-away
BEHIND = 450          # mm behind the wall's inner face (the wall is 120 mm thick in the render)


def camera(view: str, L: float, W: float, objs: list[dict], ops: list[dict], fin: dict, poly, kind: str | None = None) -> dict:
    """Interior-photographer framing (mm in, metres out): stand against the wall opposite the feature / bed wall, eye height 1.3 m, look level
    (verticals stay vertical), lens wide enough for the whole wall. 'corner' = from a corner of that opposite wall; 'door' = from the doorway."""
    from shapely.geometry import Point, box as sbox
    bed = next((o for o in objs if (o.get("category") or "").lower() == "bed"), None)
    ol = list(poly.exterior.coords)[:-1]                                    # M47: units on a notch's inner wall face the right way
    sofa = next((o for o in objs if (o.get("category") or "").lower() == "sofa"), None) if kind == "LIVING" else None
    if kind == "OUTDOOR": fin = {**fin, "accent": {"wall": open_side(kind, ops)}}; bed = None          # a balcony is shot looking out
    main = (sofa and geometry.back_wall(sofa["x"], sofa["y"], sofa["length"], sofa["width"], L, W, ol)) or (fin.get("accent") or {}).get("wall") \
        or (bed and geometry.back_wall(bed["x"], bed["y"], bed["length"], bed["width"], L, W, ol))   # a living room's hero is the sofa wall (TV behind the camera)
    if not main:
        big = max(objs, key=lambda o: o["length"] * o["width"], default=None)
        main = geometry.back_wall(big["x"], big["y"], big["length"], big["width"], L, W, ol) if big else ("N" if L >= W else "E")
    along = main in "NS"; wl, depth = (L, W) if along else (W, L)
    focus = bed or sofa or next((o for o in objs if geometry.back_wall(o["x"], o["y"], o["length"], o["width"], L, W, ol) == main), None)
    fu = ((focus["x"] + focus["length"] / 2) if along else (focus["y"] + focus["width"] / 2)) if focus else wl / 2
    def pt(u, dist):                       # u along the main wall, dist = distance from the main wall into the room
        return {"N": (u, W - dist), "S": (u, dist), "W": (dist, u), "E": (L - dist, u)}[main]
    # the photographer stands on free floor: clear of tall units (250 mm) and not over a table, bed or chair (150 mm) — a camera over the
    # dining table filled half the picture with the table top
    tall = [sbox(o["x"] - m_, o["y"] - m_, o["x"] + o["length"] + m_, o["y"] + o["width"] + m_) for o in objs if (o.get("z") or 0) < 1500
            for m_ in [250 if (o.get("height") or 0) > 900 else 150]]
    def free(x, y): return poly.buffer(-150).contains(Point(x, y)) and not any(t.contains(Point(x, y)) for t in tall)
    if view == "door" and any(o["kind"] == "DOOR" for o in ops):
        d = next(o for o in ops if o["kind"] == "DOOR"); mx, my = (d["x0"] + d["x1"]) / 2, (d["y0"] + d["y1"]) / 2
        cx, cy = mx + d["nx"] * 450, my + d["ny"] * 450; tx, ty = L / 2, W / 2; lens = 16
    else:
        u = min(max(fu, 700), wl - 700) if view == "front" else (450 if fu > wl / 2 else wl - 450)
        def spot():
            for du in (0, -400, 400, -800, 800):
                uu = min(max(u + du, 500), wl - 500); d_ = depth - 380
                while d_ >= depth * 0.55:
                    if free(*pt(uu, d_)): return uu, d_
                    d_ -= 150
            return None
        found = None if depth < SMALL_ROOM or (kind == "DINING" and view == "front") else spot()   # dining: whole table + every chair
        if found is None:
            # a small room (bathroom, foyer, pooja, utility, balcony) or no free floor to stand on: from inside the camera would be too close
            # / over the furniture, so - like an architectural photographer's 'cut-away' - it stands behind the opposite wall and the
            # camera's clipping plane cuts through it
            u = min(max(u, wl * 0.4), wl * 0.6); cx, cy = pt(u, depth + BEHIND); tu = fu if view == "front" else (wl - u + fu) / 2
            tx, ty = pt(tu, 0); lens = 17.0 if view == "front" else 16.0
            return {"pos": [cx / 1000, cy / 1000, 1.25], "target": [tx / 1000, ty / 1000, 1.25], "lens": lens, "shift_y": 0.06,
                    "clip": round((BEHIND + 120 + 60) / 1000, 3)}
        u, dist = found; cx, cy = pt(u, dist)
        tu = fu if view == "front" else (wl - u + fu) / 2
        tx, ty = pt(tu, 0)
        lens = 17.0 if view == "front" else 15.0          # wide like an interior photographer's lens: the whole wall + a bit of both side walls
    return {"pos": [cx / 1000, cy / 1000, 1.2], "target": [tx / 1000, ty / 1000, 1.2], "lens": round(lens, 1), "shift_y": 0.07 if view == "front" else 0.05}   # lens shift, not tilt: shows the ceiling, verticals stay straight


def spec(db, rid: str, version: int | None, view: str = "front", quality: str = "draft", hour: float = 11.0, lights: bool = True) -> dict:
    from app import render_assets
    from app.routers.api import room_openings, room_shape
    room = db.get(m.Room, rid); q = db.query(m.Design).filter_by(room_id=rid)
    d = q.filter_by(version=version).first() if version else q.order_by(m.Design.version.desc()).first()
    if not d: raise ValueError("Save a design for this room first")
    sh = room_shape(db, rid)
    if not sh: raise ValueError("The room needs Length and Width first")
    L, W, H = sh["L"], sh["W"], sh["H"]; objs = d.design_json.get("objects", []); fin = d.design_json.get("finishes") or {}
    ops = room_openings(db, rid); assign = d.design_json.get("materials") or {}
    refs = _lib(db, assign); mf = render_assets.manifest() or {}
    from app.services import shape as shp
    poly = shp.polygon(L, W, sh["shape"])
    objects = []
    for o in objs:
        wall = geometry.back_wall(o["x"], o["y"], o["length"], o["width"], L, W, sh["outline"])
        objects.append({"id": o["id"], "name": o["name"], "category": o.get("category"), "x": o["x"] / 1000, "y": o["y"] / 1000, "length": o["length"] / 1000,
                        "width": o["width"] / 1000, "height": (o.get("height") or 0) / 1000, "z": (o.get("z") or 0) / 1000, "rotation": o.get("rotation") or 0,
                        "wall": wall, "skin": _skin(o.get("category"), refs, o.get("colour")), "model": model_for(db, o, mf, style=fin.get("style"))})
    floor_kind = (fin.get("floor") or {}).get("kind") or "WOOD"
    tex, sc = FLOOR_TEX.get(floor_kind, FLOOR_TEX["WOOD"])
    floor = {"tex": tex, "scale_m": sc, "rough": 0.18 if floor_kind in ("MARBLE", "STONE", "TILE") else 0.35, "coat": 0.5 if floor_kind in ("MARBLE", "STONE") else 0.2}
    if floor_kind == "MARBLE": floor = {"marble": True, "base": "#f3f2ef", "vein": "#8e8e8c", "rough": 0.08, "coat": 0.6}     # white Calacatta
    if "floor" in refs: floor = refs["floor"] if "image" in refs["floor"] else {**floor, "tint": refs["floor"]["colour"]} if floor_kind == "WOOD" else floor
    room_mats = {"floor": floor}
    wall_c = (refs.get("walls") or {}).get("colour") or (fin.get("walls") or {}).get("colour") or "#f4f2ee"
    room_mats["walls"] = refs["walls"] if "image" in (refs.get("walls") or {}) else {"tex": "plaster", "scale_m": 2.0, "tint": _lift(wall_c), "rough": 0.9, "bump": 0.1}
    if "feature" in refs and "image" in refs["feature"]: room_mats["feature"] = refs["feature"]
    from app.services import concept as cpt
    if cpt.kind_of(room.room_type) == "BATHROOM":            # a designer's bathroom: large-format marble-look tiles to the ceiling, warm stone feature
        if "image" not in (refs.get("walls") or {}):
            room_mats["walls"] = {"tiles": [0.6, 1.2], "colour": "#f4f2ee", "grout": "#dcd7cf", "rough": 0.12, "coat": 0.5}      # 600 x 1200 glazed tiles
        if "feature" not in room_mats and ((fin.get("accent") or {}).get("type") in ("TILE", "STONE")):
            room_mats["feature"] = {"tiles": [0.6, 1.2], "colour": "#c9b9a4", "grout": "#b3a48f", "rough": 0.18, "coat": 0.3}      # warm stone-look feature tiles
    if cpt.kind_of(room.room_type) == "KITCHEN" and "feature" not in room_mats and (fin.get("accent") or {}).get("type") == "TILE":
        room_mats["feature"] = {"marble": True, "base": "#f1efea", "vein": "#c2bdb5", "mid": "#e4e1dc", "veins": 0.05, "vein_scale": 2.0, "rough": 0.08, "coat": 0.6}   # quartz backsplash
    if "curtains" in refs: room_mats["curtains"] = _part_ref("curtains", refs["curtains"], "fabric")
    c = mep.ceiling(L, W, H, objs, sh)
    day = 0.0 if hour < 6.3 or hour > 18.2 else max(0.15, math.sin(math.pi * min(1, max(0, (hour - 6) / 12))))
    return {"room": {"L": L / 1000, "W": W / 1000, "H": H / 1000, "type": (room.room_type or "").upper(), "outline": [[x / 1000, y / 1000] for x, y in sh["outline"]],
                     "open": open_side(cpt.kind_of(room.room_type), ops),
                     "ceiling": sh["ceiling"], "structures": [{**s, "x": s["x"] / 1000, "y": s["y"] / 1000, "length": s["length"] / 1000, "width": s["width"] / 1000,
                                                                 "depth": (s.get("depth") or 0) / 1000} for s in sh["structures"]]},
            "openings": [{"kind": o["kind"], "x0": o["x0"] / 1000, "y0": o["y0"] / 1000, "x1": o["x1"] / 1000, "y1": o["y1"] / 1000, "nx": o["nx"], "ny": o["ny"],
                          "sill": (o.get("sill") or 0) / 1000, "height": o["height"] / 1000, "swing": o.get("swing")} for o in ops if "x0" in o],
            "objects": objects, "finishes": _finishes_m(fin), "room_mats": room_mats,
            "downlights": [[p["x"] / 1000, p["y"] / 1000] for p in c["lights"] if p["type"] == "DOWNLIGHT"],
            "camera": camera(view, L, W, objs, ops, fin, poly, cpt.kind_of(room.room_type)), "light": {"hour": hour, "lights_on": lights, "day": day, "sky": "day" if 9 <= hour <= 16 else "evening"},
            "quality": QUALITY[quality], "assets": str(render_assets.root()), "manifest": mf, "version": d.version}


def run(sp: dict, out_png: str, timeout_s: int = 7200, on_line=None) -> str:
    b = blender()
    if not b: raise RuntimeError("Blender is not installed — put the free Blender (blender.org) in tools/ or set BLENDER_PATH")
    with tempfile.TemporaryDirectory() as tmp:
        sp_path = os.path.join(tmp, "spec.json"); Path(sp_path).write_text(json.dumps(sp), encoding="utf-8")
        script = str(Path(__file__).resolve().parents[1] / "blender" / "build_render.py")
        p = subprocess.Popen([b, "-b", "--factory-startup", "-noaudio", "-P", script, "--", sp_path, out_png], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
        tail, t0 = [], time.time()
        for line in p.stdout:
            tail = (tail + [line.rstrip()])[-40:]
            if on_line and ("[iq" in line or "Sample" in line): on_line(line.strip())
            if time.time() - t0 > timeout_s: p.kill(); raise RuntimeError("The render took too long and was stopped")
        p.wait()
        if p.returncode != 0 or not Path(out_png).exists():
            raise RuntimeError("Blender stopped: " + " | ".join(x for x in tail if x)[-600:])
    return out_png


# ── background jobs ──────────────────────────────────────────────────────────
_started = False


def job_out(j: m.RenderJob, room_name: str | None = None) -> dict:
    return {"id": j.id, "room_id": j.room_id, "room": room_name, "version": j.version, "view": j.view, "quality": j.quality, "hour": j.hour, "lights": j.lights,
            "status": j.status, "progress": j.progress, "error": j.error, "document_id": j.document_id,
            "created_at": j.created_at.isoformat() if j.created_at else None, "started_at": j.started_at.isoformat() if j.started_at else None,
            "finished_at": j.finished_at.isoformat() if j.finished_at else None}


def process(Session, job_id: str) -> None:
    """Render one claimed job; the finished image becomes a RENDER document of the room (Design → Renders, presentation)."""
    import io
    from PIL import Image
    from app.services import documents as docs, flow
    db = Session()
    try:
        j = db.get(m.RenderJob, job_id)
        sp = spec(db, j.room_id, j.version, j.view, j.quality, j.hour, j.lights); j.version = sp["version"]; db.commit()
        last = [0.0]

        def progress(line: str):
            if time.time() - last[0] < 4: return
            last[0] = time.time(); s2 = Session()
            try:
                x = s2.get(m.RenderJob, job_id); x.progress = (line.split("] ", 1)[-1] if "[iq" in line else line)[-120:]; s2.commit()
            finally: s2.close()
        with tempfile.TemporaryDirectory() as tmp:
            out = run(sp, os.path.join(tmp, "render.png"), on_line=progress)
            buf = io.BytesIO(); Image.open(out).convert("RGB").save(buf, "JPEG", quality=92); data = buf.getvalue()
        room = db.get(m.Room, j.room_id)
        d = m.Document(project_id=j.project_id, room_id=j.room_id, original_name=f"HD render - {room.name} - {j.view} - v{j.version}.jpg"[:120], kind="jpg",
                       size_bytes=len(data), sha256=docs.sha256(data), storage_path="", category="RENDER", uploaded_by=j.requested_by, status="STORED")
        db.add(d); db.flush(); d.storage_path = docs.store(j.project_id, d.id, "jpg", data)
        j.status = "DONE"; j.document_id = d.id; j.finished_at = flow.now(); j.progress = "Done"
        flow.event(db, j.project_id, "DESIGN", f"{room.name}: HD render ready ({j.view}, {j.quality})", None)
        db.commit()
    except Exception as e:
        from app.services import flow
        db.rollback(); j = db.get(m.RenderJob, job_id)
        if j: j.status = "FAILED"; j.error = str(e)[:1000]; j.finished_at = flow.now(); db.commit()
    finally:
        db.close()


def claim_next(Session) -> str | None:
    """Claim the oldest queued job with one conditional UPDATE (safe with several API processes)."""
    from sqlalchemy import update
    from app.services import flow
    db = Session()
    try:
        j = db.query(m.RenderJob).filter_by(status="QUEUED").order_by(m.RenderJob.created_at).first()
        if not j: return None
        n = db.execute(update(m.RenderJob).where(m.RenderJob.id == j.id, m.RenderJob.status == "QUEUED")
                       .values(status="RUNNING", started_at=flow.now(), progress="Starting Blender")).rowcount
        db.commit(); return j.id if n == 1 else None
    finally: db.close()


def start_worker(Session):
    """One render at a time in this API process (a render takes the whole CPU). Jobs left RUNNING by a restart go back to the queue."""
    global _started
    if _started: return
    _started = True
    db = Session()
    try:
        for j in db.query(m.RenderJob).filter_by(status="RUNNING"): j.status = "QUEUED"; j.progress = "Re-queued after a restart"
        db.commit()
    finally: db.close()

    def loop():
        while True:
            try:
                jid = claim_next(Session)
                if jid: process(Session, jid); continue
            except Exception: pass
            time.sleep(3)
    threading.Thread(target=loop, name="hd-render", daemon=True).start()
