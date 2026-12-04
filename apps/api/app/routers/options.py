"""M43 design options: three different designs for a room to choose from — each a different style (feature wall, ceiling, colours, decor),
price tier (catalogue items chosen cheapest / best-fit / premium) and, where the room allows, a different layout (the bed / sofa / desk on
another wall, another kitchen shape). Nothing is saved until the designer picks one (POST /rooms/{id}/designs with its objects, finishes and
materials) — then it can be customised (colours & laminates, 3D editor)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models import models as m
from app.services import concept, layouts, materials as mats

router = APIRouter(tags=["Design"])
DESIGN = ("ADMIN", "PROJECT_MANAGER", "INTERIOR_DESIGNER")
MAIN = {"BEDROOM": "bed", "LIVING": "sofa", "STUDY": "desk", "OUTDOOR": "outdoor_seat", "FOYER": "shoe_rack", "UTILITY": "washer", "BATHROOM": "wc"}
CONTRAST = {"modern": ("luxury", "scandinavian"), "luxury": ("modern", "traditional"), "scandinavian": ("modern", "boho"), "traditional": ("modern", "luxury"),
            "minimal": ("scandinavian", "luxury"), "industrial": ("modern", "scandinavian"), "boho": ("scandinavian", "traditional")}
TIERS = ("BALANCED", "PREMIUM", "BUDGET")
SHAPES = ("AUTO", "L", "PARALLEL", "U", "STRAIGHT")


class OptionsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    styles: list[str] = Field(default_factory=list, max_length=3)
    catalogue_filter_in_stock: bool = False
    room_type: str | None = None


def _sig(objs): return sorted((o["category"], round(o["x"] / 100), round(o["y"] / 100)) for o in objs)


@router.post("/rooms/{rid}/design-options")
def design_options(rid: str, b: OptionsIn, db: Session = Depends(get_db), user: dict = Depends(require_roles(*DESIGN))):
    from app.routers.api import GenerateIn, LayoutOptions, _room_dims, generate, room_openings, room_shape
    room = db.get(m.Room, rid)
    if not room: raise HTTPException(404, "Room not found")
    L, W, H = _room_dims(db, rid)
    bad = [s for s in b.styles if s not in concept.STYLES]
    if bad: raise HTTPException(422, f"Unknown style(s): {', '.join(bad)} (use {', '.join(concept.STYLES)})")
    row = db.get(m.CompanySetting, f"concept:{room.project_id}")
    first = b.styles[0] if b.styles else ((row.value or {}).get("style") if row and row.value else None) or "modern"
    styles = (b.styles + [s for s in (first,) + CONTRAST[first] if s not in b.styles])[:3]
    kind = layouts.kind_of(b.room_type or room.room_type) or (b.room_type or room.room_type or "").upper()
    main = MAIN.get(kind); used_walls: list[str] = []; shapes = list(SHAPES); seen = []; options = []
    ops = room_openings(db, rid)
    outline = (room_shape(db, rid) or {}).get("outline")
    for i, style in enumerate(styles):
        tier = TIERS[i % 3]; layout_note = None; g = None
        tries = []
        if kind == "KITCHEN":
            for sh in shapes: tries.append(({"kitchen_shape": sh}, f"{sh.title() if sh != 'AUTO' else 'Best-fit'} kitchen"))
        elif main and used_walls: tries.append(({"avoid": {main: list(used_walls)}}, f"{layouts.LABEL[main]} on another wall"))
        tries.append(({}, None))
        for extra, note in tries:
            try:
                r = generate(rid, GenerateIn(prompt="", catalogue_filter_in_stock=b.catalogue_filter_in_stock, room_type=b.room_type,
                                             options=LayoutOptions(tier=tier, styles=[style], **extra)), db, user)
            except HTTPException: continue
            if not r["objects"] or not r["validation"]["valid"]: continue
            if _sig(r["objects"]) in seen and extra and note: continue      # same layout as an earlier option — try the next variant
            g, layout_note = r, note
            if kind == "KITCHEN" and extra.get("kitchen_shape") in shapes: shapes.remove(extra["kitchen_shape"])
            break
        if not g:
            if i == 0:
                try: generate(rid, GenerateIn(prompt="", catalogue_filter_in_stock=b.catalogue_filter_in_stock, room_type=b.room_type, options=LayoutOptions()), db, user)
                except HTTPException as e: raise HTTPException(e.status_code, e.detail)
                raise HTTPException(422, "No valid layout fits this room with the catalogue — check the room size, doors and the catalogue items")
            continue
        sig = _sig(g["objects"]); same = sig in seen; seen.append(sig)
        if main:
            mo = next((o for o in g["objects"] if o["id"] == main or o["id"].startswith(main)), None)
            if mo: used_walls.append(layouts.wall_of(layouts.Room(L, W), layouts.Obj(**{k: v for k, v in mo.items() if k in layouts.Obj.__dataclass_fields__})))
        fin = concept.concept(b.room_type or room.room_type, L, W, H, g["objects"], ops, style, outline)
        groups = mats.groups_for(g["objects"], fin)
        mt = {k: v for k, v in mats.defaults(style).items() if k in groups}
        S = concept.STYLES[style]
        options.append({"key": "ABC"[len(options)], "style": style, "style_label": S["label"], "idea": S["idea"], "tier": tier,
                        "palette": {k: S[k] for k in concept.PALETTE_KEYS}, "layout": layout_note or ("Same layout, a different look" if same else "Best-fit layout"),
                        "objects": g["objects"], "finishes": fin, "materials": mt, "schedule": mats.describe(db, mt, groups),
                        "notes": g["notes"], "missing": g["missing"], "validation": g["validation"], "total": g["cost"]["grand_total"]})
    return {"room": {"id": rid, "name": room.name, "room_type": room.room_type, "L": L, "W": W, "H": H}, "options": options}
