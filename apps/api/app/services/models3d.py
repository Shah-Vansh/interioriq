"""M45 real 3D models for catalogue items (furniture brands / suppliers usually provide them; a designer's SketchUp library exports to them).

Upload a .glb, or a .zip holding one .gltf / .obj / .fbx / .dae with its textures. The content is checked (not the name), a zip is unpacked
safely (no absolute / '..' paths, size and file-count limits), and Blender converts it to ONE normalised .glb (Z-up metres, origin at the
footprint centre on the floor, textures embedded) stored under STORAGE_PATH/models — so backups include it. Without Blender only a .glb is
accepted, as is. The HD renderer and the live 3D both use the stored file, scaled to the item's exact catalogue size."""
import hashlib
import io
import os
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

from app.core.config import settings

MAX_BYTES = 80 * 1024 * 1024
MAX_UNZIPPED = 250 * 1024 * 1024
MAX_FILES = 400
MAIN_EXT = (".gltf", ".glb", ".obj", ".fbx", ".dae")


class ModelError(Exception):
    def __init__(self, status: int, detail: str): self.status, self.detail = status, detail


def root() -> Path:
    r = (Path(settings.STORAGE_PATH) / "models").resolve(); r.mkdir(parents=True, exist_ok=True); return r


def path(name: str | None) -> Path | None:
    if not name or not re.fullmatch(r"[A-Za-z0-9_-]+", name): return None
    p = (root() / f"{name}.glb").resolve()
    return p if p.parent == root() and p.exists() else None


def remove(name: str | None):
    p = path(name)
    if p: p.unlink(missing_ok=True)


def _is_glb(data: bytes) -> bool: return data[:4] == b"glTF" and int.from_bytes(data[4:8], "little") == 2


def _unzip(data: bytes, dest: Path) -> Path:
    try: z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile: raise ModelError(415, "That zip file is damaged")
    infos = [i for i in z.infolist() if not i.is_dir()]
    if len(infos) > MAX_FILES: raise ModelError(413, f"The zip has more than {MAX_FILES} files")
    if sum(i.file_size for i in infos) > MAX_UNZIPPED: raise ModelError(413, "The zip unpacks to more than 250 MB")
    for i in infos:
        n = i.filename.replace("\\", "/")
        if n.startswith("/") or ".." in n.split("/") or re.match(r"^[A-Za-z]:", n): raise ModelError(422, "The zip contains unsafe paths")
        t = (dest / n).resolve()
        if dest.resolve() not in t.parents: raise ModelError(422, "The zip contains unsafe paths")
        t.parent.mkdir(parents=True, exist_ok=True); t.write_bytes(z.read(i))
    mains = sorted([p for p in dest.rglob("*") if p.suffix.lower() in MAIN_EXT], key=lambda p: (MAIN_EXT.index(p.suffix.lower()), len(p.parts)))
    if not mains: raise ModelError(422, "No 3D model in the zip — it needs a .gltf, .glb, .obj, .fbx or .dae file (with its textures)")
    return mains[0]


def save(item_id: str, filename: str, data: bytes) -> tuple[str, list[float] | None]:
    """Validate, convert, store; returns (stored name, model size [x, y, z] in metres or None when it could not be measured)."""
    from app.services import hdrender
    if not data: raise ModelError(422, "The file is empty")
    if len(data) > MAX_BYTES: raise ModelError(413, "The model is larger than 80 MB")
    is_zip = data[:4] == b"PK\x03\x04"
    if not _is_glb(data) and not is_zip:
        raise ModelError(415, "Upload a .glb, or a .zip with a .gltf / .obj / .fbx / .dae model and its textures")
    name = f"{item_id}-{hashlib.sha256(data).hexdigest()[:12]}"; out = root() / f"{name}.glb"
    b = hdrender.blender()
    if not b:
        if not _is_glb(data): raise ModelError(409, "Converting a zip needs Blender (free, blender.org) in the tools folder — or upload a .glb")
        out.write_bytes(data); return name, None
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        if _is_glb(data): src = t / "model.glb"; src.write_bytes(data)
        else: src = _unzip(data, t / "in")
        script = str(Path(__file__).resolve().parents[1] / "blender" / "convert_model.py")
        try:
            p = subprocess.run([b, "-b", "--factory-startup", "-noaudio", "-P", script, "--", str(src), str(t / "out.glb")], capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=600)
        except subprocess.TimeoutExpired: raise ModelError(422, "The model took too long to read")
        err = re.search(r"IQ_ERROR (.+)", p.stdout or "")
        if err: raise ModelError(422, err.group(1).strip())
        dims = re.search(r"IQ_DIMS ([\d.]+) ([\d.]+) ([\d.]+)", p.stdout or "")
        if p.returncode != 0 or not (t / "out.glb").exists(): raise ModelError(422, "Blender could not read this model — try exporting it as .glb or .obj")
        out.write_bytes((t / "out.glb").read_bytes())
        return name, [float(dims.group(i)) for i in (1, 2, 3)] if dims else None
