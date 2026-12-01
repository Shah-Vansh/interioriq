"""M43 colours & finishes: which laminate / colour goes on which part of a room.

A room's choice is stored in its design version as design_json['materials'] = {group: {"material_id": id | None, "colour": "#rrggbb" | None}}
(a new version every time — design history is never overwritten). A material (from the library) wins over a plain colour.
Groups name what a carpenter / painter works on: wardrobe shutters, kitchen shutters, countertop, cabinet bodies, TV unit, other storage,
bed & headboard, sofa / seating fabric, loose wood furniture, walls, feature wall, floor, curtains. Each group lists the catalogue categories
it covers and which part of the 3D model it skins (front / body / top / fabric / wood) — the web 3D view and the drawings read the same table."""
import re

from app.models import models as m

KINDS = ("LAMINATE", "VENEER", "ACRYLIC", "PU_PAINT", "FABRIC", "LEATHER", "STONE", "TILE", "WALLPAPER", "PAINT", "METAL", "OTHER")
FINISHES = ("MATT", "SUEDE", "SATIN", "GLOSS", "HIGH_GLOSS", "TEXTURED")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

STORAGE = ["crockery", "crockery unit", "shoe rack", "console table", "console", "bookshelf", "bookcase", "storage", "dresser", "bedside table",
           "nightstand", "pooja unit", "mandir", "vanity", "vanity unit", "linen cabinet", "mirror cabinet", "study", "desk"]
KITCHEN = ["kitchen", "kitchen sink", "kitchen hob", "kitchen filler", "utility base", "utility cabinet"]
CABINETS = ["wardrobe", "tv unit", "kitchen wall", "utility wall", "utility tall", "broom cabinet"] + KITCHEN + STORAGE

# group → (label, part of the model it skins, catalogue categories it covers; [] = the room itself)
GROUPS: dict[str, tuple[str, str, list[str]]] = {
    "wardrobe":     ("Wardrobe shutters", "front", ["wardrobe"]),
    "kitchen_base": ("Kitchen base shutters", "front", KITCHEN),
    "kitchen_wall": ("Kitchen wall & tall units", "front", ["kitchen wall", "utility wall", "utility tall", "broom cabinet"]),
    "countertop":   ("Countertop", "top", ["kitchen", "kitchen sink", "kitchen hob", "utility base", "vanity", "vanity unit"]),
    "carcass":      ("Cabinet bodies (inside & sides)", "body", CABINETS),
    "tv_unit":      ("TV unit", "front", ["tv unit"]),
    "storage":      ("Other storage (crockery, shoe rack, dresser, bedside, study…)", "front", STORAGE),
    "bed":          ("Bed & headboard", "fabric", ["bed"]),
    "sofa":         ("Sofa & seating fabric", "fabric", ["sofa", "armchair", "accent chair", "lounge chair", "outdoor chair", "office chair"]),
    "wood":         ("Tables & chairs (wood)", "wood", ["dining table", "dining", "dining chair", "chair", "study chair", "coffee table", "centre table",
                                                         "center table", "side table", "outdoor table"]),
    "walls":        ("Wall paint", "room", []),
    "feature":      ("Feature wall", "room", []),
    "floor":        ("Floor", "room", []),
    "curtains":     ("Curtains / blinds", "room", []),
}


class MaterialError(ValueError):
    def __init__(self, status: int, detail: str): super().__init__(detail); self.status, self.detail = status, detail


def groups_for(objects: list[dict], finishes: dict | None) -> list[str]:
    """Groups that apply to this room: those with furniture in it, plus walls / floor (always), feature wall / curtains when the concept has them."""
    cats = {(o.get("category") or "").strip().lower() for o in objects}
    out = [g for g, (_, part, covers) in GROUPS.items() if part != "room" and cats & set(covers)]
    out += ["walls", "floor"]
    if (finishes or {}).get("accent"): out.append("feature")
    if (finishes or {}).get("curtains"): out.append("curtains")
    return out


def group_of(category: str | None, part: str) -> str | None:
    c = (category or "").strip().lower()
    return next((g for g, (_, p, covers) in GROUPS.items() if p == part and c in covers), None)


def clean(db, assign: dict) -> dict:
    """Validate {group: {material_id, colour}}; unknown groups / missing or archived materials / bad colours → MaterialError(422)."""
    out = {}
    if not isinstance(assign, dict): raise MaterialError(422, "materials must be {group: {material_id, colour}}")
    for g, v in assign.items():
        if g not in GROUPS: raise MaterialError(422, f"Unknown finish group '{g}' (use {', '.join(GROUPS)})")
        if v is None: continue
        if not isinstance(v, dict) or set(v) - {"material_id", "colour"}: raise MaterialError(422, f"{GROUPS[g][0]}: give material_id and/or colour")
        mid, col = v.get("material_id"), v.get("colour")
        if col is not None and not HEX.match(str(col)): raise MaterialError(422, f"{GROUPS[g][0]}: colour must look like #a1b2c3")
        if mid:
            mat = db.get(m.FinishMaterial, mid)
            if not mat: raise MaterialError(422, f"{GROUPS[g][0]}: that material is not in the library")
            if mat.archived: raise MaterialError(422, f"{GROUPS[g][0]}: {mat.name} is archived — pick another")
        if mid or col: out[g] = {"material_id": mid or None, "colour": col.lower() if col else None}
    return out


def defaults(style: str | None) -> dict:
    """Starting colours for a style (the designer then swaps in real laminates)."""
    from app.services import concept
    S = concept.STYLES.get(style or "modern") or concept.STYLES["modern"]
    pale = "#efe9df"
    return {"wardrobe": {"material_id": None, "colour": S["wood"]}, "kitchen_base": {"material_id": None, "colour": S["accent"]},
            "kitchen_wall": {"material_id": None, "colour": pale}, "countertop": {"material_id": None, "colour": "#e9e4dc"},
            "carcass": {"material_id": None, "colour": pale}, "tv_unit": {"material_id": None, "colour": S["wood"]},
            "storage": {"material_id": None, "colour": S["wood"]}, "bed": {"material_id": None, "colour": S["fabric"]},
            "sofa": {"material_id": None, "colour": S["fabric"]}, "wood": {"material_id": None, "colour": S["wood"]},
            "walls": {"material_id": None, "colour": S["wall"]}, "feature": {"material_id": None, "colour": S["accent"]},
            "floor": {"material_id": None, "colour": S["floor"][1]}, "curtains": {"material_id": None, "colour": S["curtain"]}}


def colour_of(db, v: dict | None) -> str | None:
    if not v: return None
    if v.get("material_id"):
        mat = db.get(m.FinishMaterial, v["material_id"])
        if mat: return mat.colour
    return v.get("colour")


def apply_to_finishes(db, fin: dict | None, assign: dict) -> dict | None:
    """Walls / feature wall / floor / curtain colours also go into the design concept, so drawings, presentation and take-off agree."""
    if not fin: return fin
    fin = {**fin}
    if (c := colour_of(db, assign.get("walls"))): fin["walls"] = {**(fin.get("walls") or {}), "colour": c}
    if fin.get("accent") and (c := colour_of(db, assign.get("feature"))): fin["accent"] = {**fin["accent"], "colour": c}
    if fin.get("floor") and (c := colour_of(db, assign.get("floor"))): fin["floor"] = {**fin["floor"], "tone": c}
    if fin.get("curtains") and (c := colour_of(db, assign.get("curtains"))): fin["curtains"] = [{**x, "colour": c} for x in fin["curtains"]]
    return fin


def describe(db, assign: dict | None, groups: list[str] | None = None) -> list[dict]:
    """Finish schedule rows for drawings / presentation: group label, material name + code + brand, or the colour."""
    rows = []
    for g in (groups or list(GROUPS)):
        v = (assign or {}).get(g)
        if not v: continue
        mat = db.get(m.FinishMaterial, v["material_id"]) if v.get("material_id") else None
        rows.append({"group": g, "label": GROUPS[g][0], "material": mat.name if mat else None, "code": mat.code if mat else None,
                     "brand": mat.brand if mat else None, "kind": mat.kind if mat else "PAINT", "finish": mat.finish if mat else None,
                     "colour": mat.colour if mat else v.get("colour")})
    return rows


def out(mat: m.FinishMaterial) -> dict:
    return {"id": mat.id, "name": mat.name, "code": mat.code, "brand": mat.brand, "kind": mat.kind, "finish": mat.finish, "colour": mat.colour,
            "has_photo": bool(mat.photo), "photo_rev": (mat.photo or "")[-12:], "tile_mm": mat.tile_mm, "archived": mat.archived}
