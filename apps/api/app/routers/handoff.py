"""M46 whole-home hand-off in one step: every designed room's CAD drawings + the house plan + the working drawing set in ONE zip,
and HD renders queued for every designed room at once (rooms already rendered for their latest version are skipped)."""
import io
import re
import zipfile
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models import models as m
from app.services import hdrender

router = APIRouter(tags=["Design"])
STAFF = tuple(r for r in m.ROLES if r not in ("CLIENT", "SUPER_ADMIN"))
DESIGN = ("ADMIN", "PROJECT_MANAGER", "INTERIOR_DESIGNER")
ROOM_DXF = [("plan", None), ("ceiling", None), ("electrical", None)] + [("elevation", w) for w in ("NORTH", "EAST", "SOUTH", "WEST")]


def _project(db: Session, pid: str) -> m.Project:
    p = db.get(m.Project, pid)
    if not p: raise HTTPException(404, "Project not found")
    return p


def _latest(db: Session, rid: str) -> m.Design | None:
    return db.query(m.Design).filter_by(room_id=rid).order_by(m.Design.version.desc()).first()


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_") or "room"


@router.get("/projects/{pid}/cad-pack.zip")
def cad_pack(pid: str, units: str | None = None, db: Session = Depends(get_db), user: dict = Depends(require_roles(*STAFF))):
    """One zip for the site team / workshop: <room>/plan|ceiling|electrical|4 elevations (+ a notch's inner walls) .dxf for every room with a saved design,
    home-plan.dxf (when the rooms are placed), working-drawings.pdf and an index listing what is inside and what was left out and why."""
    from app.routers.drawings import dxf_file
    from app.services import drawingset, homeplan
    p = _project(db, pid)
    if units not in (None, "ftin", "mm"): raise HTTPException(422, "units must be ftin or mm")
    rooms = db.query(m.Room).filter_by(project_id=pid).order_by(m.Room.name).all()
    designed = [(r, d) for r in rooms if (d := _latest(db, r.id))]
    if not designed: raise HTTPException(409, "No room has a saved design yet - design the rooms first")
    buf = io.BytesIO(); index = [f"CAD pack - {p.project_number} {p.name}", f"Made {datetime.now().strftime('%d %b %Y %H:%M')}", ""]
    left_out: list[str] = []; used: set[str] = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for r, d in designed:
            folder = _safe(r.name); n = 2
            while folder in used: folder = f"{_safe(r.name)}_{n}"; n += 1
            used.add(folder); files = []
            from app.routers.api import _room_dims, room_openings, room_shape
            from app.services import mep
            try:
                L, W, H = _room_dims(db, r.id)
                extra = [("elevation", e["wall"]) for e in mep.elevations(L, W, H, d.design_json.get("objects", []), room_openings(db, r.id), room_shape(db, r.id)) if e.get("inner")]
            except Exception: extra = []
            for kind, wall in ROOM_DXF + extra:
                try:
                    name, body = dxf_file(db, r.id, kind, d.version, wall or "NORTH")
                    z.writestr(f"{folder}/{name}", body); files.append(name)
                except HTTPException as e: left_out.append(f"{r.name} {kind} {wall or ''}: {e.detail}".replace("  ", " "))
                except Exception as e: left_out.append(f"{r.name} {kind} {wall or ''}: {e}".replace("  ", " "))
            index.append(f"{folder}/  design v{d.version}{'' if d.is_valid else ' (has validation issues)'}: {len(files)} DXF")
        for r in rooms:
            if all(r.id != x.id for x, _ in designed): left_out.append(f"{r.name}: no saved design")
        if any(b["placed"] and b["L"] for b in homeplan.boxes(db, pid)):
            z.writestr("home-plan.dxf", homeplan.house_dxf(db, pid, p.name)); index.append("home-plan.dxf  whole home, every room in place")
        else: left_out.append("home-plan.dxf: place the rooms on the home plan first (Design -> Home design -> Home plan)")
        try:
            z.writestr("working-drawings.pdf", drawingset.build(db, pid, None, units=units)); index.append("working-drawings.pdf  A3 sheets for the site team")
        except Exception as e: left_out.append(f"working-drawings.pdf: {e}")
        if left_out: index += ["", "Not included:"] + [f"  - {x}" for x in left_out]
        z.writestr("INDEX.txt", "\r\n".join(index) + "\r\n")
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="cad-pack-{_safe(p.project_number)}.zip"'})


class RenderAllIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    views: list[str] = Field(default_factory=lambda: ["front"], min_length=1, max_length=3)
    quality: str = "draft"
    hour: float = Field(11.0, ge=6, le=22)
    lights: bool = True
    again: bool = False                      # true = render even rooms that already have this view for their latest version


@router.post("/projects/{pid}/hd-render-all", status_code=201)
def render_all(pid: str, b: RenderAllIn, db: Session = Depends(get_db), user: dict = Depends(require_roles(*DESIGN))):
    """Queue an HD render of every designed room (each chosen view). A room whose latest version already has that view queued, running or
    done at this quality is skipped (unless again); a room that can't be rendered (no size…) is reported, never guessed."""
    _project(db, pid)
    bad = [v for v in b.views if v not in hdrender.VIEWS]
    if bad or len(set(b.views)) != len(b.views): raise HTTPException(422, f"views must be different values from {', '.join(hdrender.VIEWS)}")
    if b.quality not in hdrender.QUALITY: raise HTTPException(422, f"quality must be one of {', '.join(hdrender.QUALITY)}")
    if not hdrender.blender(): raise HTTPException(409, "HD renders need the free Blender (blender.org) - unzip it into the tools folder or set BLENDER_PATH")
    queued, skipped = [], []
    for r in db.query(m.Room).filter_by(project_id=pid).order_by(m.Room.name):
        d = _latest(db, r.id)
        if not d: skipped.append({"room": r.name, "reason": "no saved design"}); continue
        try: hdrender.spec(db, r.id, d.version, b.views[0], b.quality, b.hour, b.lights)
        except ValueError as e: skipped.append({"room": r.name, "reason": str(e)}); continue
        for v in b.views:
            have = db.query(m.RenderJob).filter(m.RenderJob.room_id == r.id, m.RenderJob.version == d.version, m.RenderJob.view == v,
                                                m.RenderJob.quality == b.quality, m.RenderJob.status.in_(("QUEUED", "RUNNING", "DONE"))).first()
            if have and not b.again: skipped.append({"room": r.name, "view": v, "reason": f"already {have.status.lower()} for v{d.version}"}); continue
            j = m.RenderJob(project_id=pid, room_id=r.id, version=d.version, view=v, quality=b.quality, hour=b.hour, lights=b.lights,
                            status="QUEUED", progress="Waiting for the renderer", requested_by=user.get("sub"))
            db.add(j); db.flush(); queued.append(hdrender.job_out(j, r.name))
    db.commit()
    return {"queued": queued, "skipped": skipped}
