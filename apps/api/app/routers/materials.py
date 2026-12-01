"""M43 material library + room colours & finishes.

Library: laminates, veneers, fabrics, stones, tiles, wallpapers and paint shades — each with an optional sheet / swatch photo that the 3D view
wraps onto the furniture at its real scale (tile_mm). Rooms: which material or colour goes on which part (wardrobe shutters, kitchen,
countertop, bed, sofa, walls, floor…); every change saves a NEW design version, and walls / feature wall / floor / curtain colours flow
into the design concept so drawings, presentation and 3D agree."""
import io

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models import models as m
from app.services import flow, materials as mats, photos

router = APIRouter(tags=["Materials"])
STAFF = tuple(r for r in m.ROLES if r != "CLIENT")
WRITE = ("ADMIN", "PROJECT_MANAGER", "INTERIOR_DESIGNER", "PROCUREMENT_MANAGER")
DESIGN = ("ADMIN", "PROJECT_MANAGER", "INTERIOR_DESIGNER")


class MaterialIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=80)
    code: str | None = Field(None, max_length=40)
    brand: str | None = Field(None, max_length=60)
    kind: str = "LAMINATE"
    finish: str = "MATT"
    colour: str | None = None
    tile_mm: float = Field(600, ge=50, le=5000)


class MaterialPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(None, min_length=2, max_length=80)
    code: str | None = Field(None, max_length=40)
    brand: str | None = Field(None, max_length=60)
    kind: str | None = None
    finish: str | None = None
    colour: str | None = None
    tile_mm: float | None = Field(None, ge=50, le=5000)
    archived: bool | None = None


class AssignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    materials: dict


def _check(d: dict):
    if d.get("kind") is not None and d["kind"].upper() not in mats.KINDS: raise HTTPException(422, f"kind must be one of {', '.join(mats.KINDS)}")
    if d.get("finish") is not None and d["finish"].upper() not in mats.FINISHES: raise HTTPException(422, f"finish must be one of {', '.join(mats.FINISHES)}")
    if d.get("colour") is not None and not mats.HEX.match(d["colour"]): raise HTTPException(422, "colour must look like #a1b2c3")
    for k in ("kind", "finish"):
        if d.get(k): d[k] = d[k].upper()
    if d.get("colour"): d["colour"] = d["colour"].lower()
    for k in ("name", "code", "brand"):
        if isinstance(d.get(k), str): d[k] = d[k].strip() or None
    return d


def _mat(db: Session, mid: str) -> m.FinishMaterial:
    x = db.get(m.FinishMaterial, mid)
    if not x: raise HTTPException(404, "Material not found")
    return x


@router.get("/materials")
def list_materials(kind: str | None = None, archived: bool = False, q: str | None = None, db: Session = Depends(get_db), user: dict = Depends(require_roles(*STAFF))):
    qs = db.query(m.FinishMaterial)
    if not archived: qs = qs.filter(m.FinishMaterial.archived.is_(False))
    if kind: qs = qs.filter(m.FinishMaterial.kind == kind.upper())
    if q: like = f"%{q.strip().lower()}%"; qs = qs.filter(func.lower(m.FinishMaterial.name).like(like) | func.lower(func.coalesce(m.FinishMaterial.code, "")).like(like)
                                                           | func.lower(func.coalesce(m.FinishMaterial.brand, "")).like(like))
    return {"materials": [mats.out(x) for x in qs.order_by(m.FinishMaterial.kind, m.FinishMaterial.name)], "kinds": mats.KINDS, "finishes": mats.FINISHES,
            "groups": {g: {"label": v[0], "part": v[1]} for g, v in mats.GROUPS.items()}}


@router.post("/materials", status_code=201)
def create_material(b: MaterialIn, db: Session = Depends(get_db), user: dict = Depends(require_roles(*WRITE))):
    d = _check(b.model_dump())
    if d["code"] and db.query(m.FinishMaterial).filter(func.lower(m.FinishMaterial.code) == d["code"].lower(), func.lower(func.coalesce(m.FinishMaterial.brand, "")) == (d["brand"] or "").lower()).first():
        raise HTTPException(409, f"{d['brand'] or 'This brand'} {d['code']} is already in the library")
    x = m.FinishMaterial(**{**d, "colour": d["colour"] or "#c8bfb2"}, created_by=user.get("sub"))
    db.add(x); db.commit(); return mats.out(x)


@router.patch("/materials/{mid}")
def patch_material(mid: str, b: MaterialPatch, db: Session = Depends(get_db), user: dict = Depends(require_roles(*WRITE))):
    x = _mat(db, mid); d = _check(b.model_dump(exclude_unset=True))
    if "name" in d and not d["name"]: raise HTTPException(422, "name cannot be empty")
    for k, v in d.items():
        if v is not None or k in ("code", "brand"): setattr(x, k, v)
    db.commit(); return mats.out(x)


@router.post("/materials/{mid}/photo")
async def upload_material_photo(mid: str, file: UploadFile = File(...), keep_colour: bool = False, db: Session = Depends(get_db), user: dict = Depends(require_roles(*WRITE))):
    """Sheet / swatch photo (JPG, PNG, WebP; checked by content). The material's colour becomes the photo's average unless keep_colour."""
    from PIL import Image
    x = _mat(db, mid); data = await file.read(photos.MAX_BYTES + 1)
    try: name = photos.save(f"mat-{x.id}", data)
    except photos.PhotoError as e: raise HTTPException(e.status, e.detail)
    if not keep_colour:
        px = Image.open(photos.path(name, "thumb")).convert("RGB").resize((1, 1), Image.BOX).getpixel((0, 0))
        x.colour = "#%02x%02x%02x" % px
    old = x.photo; x.photo = name; db.commit()
    if old and old != name: photos.remove(old)
    return mats.out(x)


@router.get("/materials/{mid}/photo")
def material_photo(mid: str, size: str = "full", db: Session = Depends(get_db), user: dict = Depends(require_roles(*STAFF))):
    x = _mat(db, mid); p = photos.path(x.photo, size)
    if not p: raise HTTPException(404, "This material has no photo")
    return FileResponse(p, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff"})


# ── rooms ────────────────────────────────────────────────────────────────────
def _latest(db: Session, rid: str) -> m.Design:
    if not db.get(m.Room, rid): raise HTTPException(404, "Room not found")
    d = db.query(m.Design).filter_by(room_id=rid).order_by(m.Design.version.desc()).first()
    if not d: raise HTTPException(409, "Save a design for this room first (AI Designer, design options or the 3D editor)")
    return d


def room_out(db: Session, rid: str) -> dict:
    d = _latest(db, rid); dj = d.design_json; assign = dj.get("materials") or {}
    groups = mats.groups_for(dj.get("objects", []), dj.get("finishes"))
    used = {v["material_id"] for v in assign.values() if v.get("material_id")}
    return {"version": d.version, "groups": [{"group": g, "label": mats.GROUPS[g][0], "part": mats.GROUPS[g][1], **(assign.get(g) or {"material_id": None, "colour": None})} for g in groups],
            "materials": assign, "schedule": mats.describe(db, assign, groups),
            "library": [mats.out(x) for x in db.query(m.FinishMaterial).filter(m.FinishMaterial.id.in_(used))] if used else [],
            "style": (dj.get("finishes") or {}).get("style")}


def save_materials(db: Session, rid: str, assign: dict, user: dict, merge: bool = True) -> m.Design:
    prev = _latest(db, rid); room = db.get(m.Room, rid)
    new = {**(prev.design_json.get("materials") or {}), **assign} if merge else assign
    new = {g: v for g, v in new.items() if v}
    fin = mats.apply_to_finishes(db, prev.design_json.get("finishes"), new)
    nxt = (db.query(func.max(m.Design.version)).filter_by(room_id=rid).scalar() or 0) + 1
    dj = {**prev.design_json, "materials": new}
    if fin: dj["finishes"] = fin
    d = m.Design(room_id=rid, version=nxt, tier=prev.tier, design_json=dj, is_valid=prev.is_valid, created_by=user.get("sub"))
    db.add(d)
    names = ", ".join(r["label"].split(" (")[0] + ": " + (r["material"] + (f" {r['code']}" if r["code"] else "") if r["material"] else r["colour"]) for r in mats.describe(db, assign))
    flow.event(db, room.project_id, "DESIGN", f"{room.name}: colours & finishes — {names or 'cleared'} (design v{nxt})", user)
    return d


@router.get("/rooms/{rid}/materials")
def get_room_materials(rid: str, db: Session = Depends(get_db), user: dict = Depends(require_roles(*STAFF))):
    return room_out(db, rid)


@router.put("/rooms/{rid}/materials")
def put_room_materials(rid: str, b: AssignIn, db: Session = Depends(get_db), user: dict = Depends(require_roles(*DESIGN))):
    try: assign = mats.clean(db, b.materials)
    except mats.MaterialError as e: raise HTTPException(e.status, e.detail)
    cleared = {g: None for g, v in b.materials.items() if v is None and g in mats.GROUPS}
    d = save_materials(db, rid, {**assign, **cleared}, user); db.commit()
    return {**room_out(db, rid), "saved_version": d.version}


@router.put("/projects/{pid}/materials")
def put_project_materials(pid: str, b: AssignIn, db: Session = Depends(get_db), user: dict = Depends(require_roles(*DESIGN))):
    """Same choice for every room that has that part (e.g. one wardrobe laminate for the whole home). Rooms without a design are skipped."""
    if not db.get(m.Project, pid): raise HTTPException(404, "Project not found")
    try: assign = mats.clean(db, b.materials)
    except mats.MaterialError as e: raise HTTPException(e.status, e.detail)
    done, skipped = [], []
    for room in db.query(m.Room).filter_by(project_id=pid).order_by(m.Room.name):
        d = db.query(m.Design).filter_by(room_id=room.id).order_by(m.Design.version.desc()).first()
        if not d: skipped.append(room.name); continue
        here = set(mats.groups_for(d.design_json.get("objects", []), d.design_json.get("finishes")))
        part = {g: v for g, v in assign.items() if g in here}
        if not part: continue
        save_materials(db, room.id, part, user); done.append(room.name)
    db.commit()
    return {"rooms": done, "skipped": skipped}
