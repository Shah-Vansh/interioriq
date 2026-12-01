"""M44 HD renders: queue a Blender (Cycles) render of a room's saved design; the image lands in Design → Renders and the presentation."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models import models as m
from app.services import hdrender

router = APIRouter(tags=["Design"])
STAFF = tuple(r for r in m.ROLES if r != "CLIENT")
DESIGN = ("ADMIN", "PROJECT_MANAGER", "INTERIOR_DESIGNER")


class RenderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    view: str = "front"
    quality: str = "draft"
    hour: float = Field(11.0, ge=6, le=22)
    lights: bool = True
    version: int | None = Field(None, ge=1)


@router.get("/hd-render/status")
def renderer_status(user: dict = Depends(require_roles(*STAFF))):
    s = hdrender.status()
    return {**s, "qualities": {k: f"{v['w']}x{v['h']}" for k, v in hdrender.QUALITY.items()}, "views": list(hdrender.VIEWS),
            "message": None if s["ready"] else "HD renders need the free Blender (blender.org): unzip it into the tools folder or set BLENDER_PATH."}


@router.post("/rooms/{rid}/hd-render", status_code=201)
def queue_render(rid: str, b: RenderIn, db: Session = Depends(get_db), user: dict = Depends(require_roles(*DESIGN))):
    room = db.get(m.Room, rid)
    if not room: raise HTTPException(404, "Room not found")
    if b.view not in hdrender.VIEWS: raise HTTPException(422, f"view must be one of {', '.join(hdrender.VIEWS)}")
    if b.quality not in hdrender.QUALITY: raise HTTPException(422, f"quality must be one of {', '.join(hdrender.QUALITY)}")
    if not hdrender.blender(): raise HTTPException(409, "HD renders need the free Blender (blender.org) - unzip it into the tools folder or set BLENDER_PATH")
    q = db.query(m.Design).filter_by(room_id=rid)
    d = q.filter_by(version=b.version).first() if b.version else q.order_by(m.Design.version.desc()).first()
    if not d: raise HTTPException(409, "Save a design for this room first")
    try: hdrender.spec(db, rid, d.version, b.view, b.quality, b.hour, b.lights)          # fail now (e.g. no room size) rather than in the background
    except ValueError as e: raise HTTPException(409, str(e))
    j = m.RenderJob(project_id=room.project_id, room_id=rid, version=d.version, view=b.view, quality=b.quality, hour=b.hour, lights=b.lights,
                    status="QUEUED", progress="Waiting for the renderer", requested_by=user.get("sub"))
    db.add(j); db.commit()
    ahead = db.query(m.RenderJob).filter(m.RenderJob.status.in_(("QUEUED", "RUNNING")), m.RenderJob.created_at < j.created_at).count()
    return {**hdrender.job_out(j, room.name), "ahead": ahead}


@router.get("/rooms/{rid}/hd-renders")
def room_renders(rid: str, db: Session = Depends(get_db), user: dict = Depends(require_roles(*STAFF))):
    room = db.get(m.Room, rid)
    if not room: raise HTTPException(404, "Room not found")
    return [hdrender.job_out(j, room.name) for j in db.query(m.RenderJob).filter_by(room_id=rid).order_by(m.RenderJob.created_at.desc()).limit(20)]


@router.get("/projects/{pid}/hd-renders")
def project_renders(pid: str, db: Session = Depends(get_db), user: dict = Depends(require_roles(*STAFF))):
    names = {r.id: r.name for r in db.query(m.Room).filter_by(project_id=pid)}
    return [hdrender.job_out(j, names.get(j.room_id)) for j in db.query(m.RenderJob).filter_by(project_id=pid).order_by(m.RenderJob.created_at.desc()).limit(50)]


@router.post("/render-jobs/{jid}/cancel")
def cancel(jid: str, db: Session = Depends(get_db), user: dict = Depends(require_roles(*DESIGN))):
    j = db.get(m.RenderJob, jid)
    if not j: raise HTTPException(404, "Render not found")
    if j.status != "QUEUED": raise HTTPException(409, "Only a render that has not started can be cancelled")
    j.status = "CANCELLED"; j.progress = "Cancelled"; db.commit(); return hdrender.job_out(j)


# ── M45 default real models for the live 3D (the same free CC0 files the HD renderer uses) ──
@router.get("/render-assets/defaults")
def default_models(user: dict = Depends(require_roles(*STAFF))):
    """category → {id, turn} for the free default models that are installed (python -m app.render_assets fetch)."""
    from app import render_assets
    glbs = (render_assets.manifest() or {}).get("glb") or {}
    out: dict = {}
    for style, table in hdrender.DEFAULTS.items():
        for cat, ids in table.items():
            pid = next((i for i in ids if i in glbs), None)
            if pid: out.setdefault(style, {})[cat] = {"id": pid, "turn": hdrender.DEFAULT_TURN.get(pid, 0), "auto_turn": True}
    return out                                                    # {style: {category: {id, turn, auto_turn}}}


@router.get("/render-assets/glb/{pid}")
def default_model_file(pid: str, user: dict = Depends(require_roles(*STAFF))):
    import re
    from fastapi.responses import FileResponse
    from app import render_assets
    g = ((render_assets.manifest() or {}).get("glb") or {}).get(pid)
    if not g or not re.fullmatch(r"[A-Za-z0-9_]+", pid): raise HTTPException(404, "No such model")
    p = (render_assets.root() / g["glb"]).resolve()
    if render_assets.root() not in p.parents or not p.exists(): raise HTTPException(404, "No such model")
    return FileResponse(p, media_type="model/gltf-binary", headers={"Cache-Control": "private, max-age=86400"})
