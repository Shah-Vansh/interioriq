"""Optional HD-render assets (free, CC0 licence, from Poly Haven — polyhaven.com): textures, daylight skies and decor models for the Blender
renderer. Nothing here is needed to run InteriorIQ; it only makes HD renders look like a studio's.

    cd apps/api && python -m app.render_assets fetch          # downloads the curated pack into RENDER_ASSETS (default ../../tools/assets)
    cd apps/api && python -m app.render_assets list           # what is there

Every file is checked against Poly Haven's MD5; existing good files are skipped, so it can be re-run."""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

from app.core.config import settings

API = "https://api.polyhaven.com"
UA = {"User-Agent": "InteriorIQ-asset-fetch/1.0"}

# material key used by the renderer → Poly Haven texture id
TEXTURES = {
    "marble_white": "marble_01", "marble_tiles": "marble_tiles", "terrazzo": "terrazzo_tiles", "floor_tiles": "floor_tiles_02",
    "mosaic": "marble_mosaic_tiles", "oak_planks": "oak_wood_planks", "white_oak": "white_oak_veneer", "oak": "oak_veneer_01",
    "grey_oak": "grey_oak_veneer_01", "black_oak": "black_oak_veneer", "walnut": "american_walnut_veneer", "smoked_walnut": "smoked_walnut_veneer",
    "teak": "natural_walnut_veneer", "linen": "rough_linen", "velvet": "velour_velvet", "fabric_pattern": "fabric_pattern_05",
    "fabric_pattern_2": "fabric_pattern_07", "jacquard": "quatrefoil_jacquard_fabric", "leather_white": "leather_white", "leather_brown": "brown_leather",
    "plaster": "painted_plaster_wall", "plaster_grey": "grey_plaster", "brick": "brick_wall_001", "concrete": "concrete_floor_02",
}
HDRIS = {"day": "kloofendal_48d_partly_cloudy_puresky", "clear": "kloofendal_43d_clear_puresky", "evening": "belfast_sunset_puresky"}
MODELS = ["ceiling_fan", "potted_plant_01", "potted_plant_02", "ceramic_vase_01", "ceramic_vase_03", "brass_vase_01", "dry_branches_medium_01",
          "throw_pillows_01", "wooden_bowl_01", "brass_candleholders", "standing_picture_frame_01", "wicker_basket_01",
          "modern_ceiling_lamp_01", "alarm_clock_01",
          # M45: furniture used as defaults when a catalogue item has no model of its own (scaled to the item's exact size)
          "sofa_02", "sofa_03", "Sofa_01", "ArmChair_01", "modern_arm_chair_01", "mid_century_lounge_chair", "GreenChair_01", "Ottoman_01",
          "CoffeeTable_01", "modern_coffee_table_01", "modern_coffee_table_02", "coffee_table_round_01", "side_table_01", "side_table_tall_01",
          "dining_chair_02", "dining_table", "metal_stool_02", "modern_wooden_cabinet", "drawer_cabinet", "Shelf_01", "ClassicNightstand_01",
          "desk_lamp_arm_01", "ceramic_vase_02", "ceramic_vase_04"]


def root() -> Path:
    r = Path(getattr(settings, "RENDER_ASSETS", "") or (Path(__file__).resolve().parents[3] / "tools" / "assets")).resolve()
    r.mkdir(parents=True, exist_ok=True); return r


def _get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r: return r.read()


def _file(url: str, md5: str, dest: Path) -> int:
    if dest.exists() and hashlib.md5(dest.read_bytes()).hexdigest() == md5: return 0
    data = _get(url)
    if hashlib.md5(data).hexdigest() != md5: raise RuntimeError(f"checksum mismatch for {url}")
    dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(data); return len(data)


def fetch(log=print) -> dict:
    r = root(); got = 0; manifest = {"textures": {}, "hdris": {}, "models": {}, "licence": "CC0 (Poly Haven, polyhaven.com)"}
    for key, pid in TEXTURES.items():
        files = json.loads(_get(f"{API}/files/{pid}")); out = {}
        for kind, name in (("Diffuse", "diff"), ("nor_gl", "nor"), ("Rough", "rough")):
            src = files.get(kind) or (files.get("col_01") if kind == "Diffuse" else None)        # patterned fabrics: colour variant 1
            f = (src or {}).get("2k", {}).get("jpg")
            if not f: continue
            dest = r / "textures" / pid / f"{name}.jpg"; got += _file(f["url"], f["md5"], dest); out[name] = str(dest.relative_to(r))
        manifest["textures"][key] = {"id": pid, **out}; log(f"texture {key:16} {pid}")
    for key, pid in HDRIS.items():
        f = json.loads(_get(f"{API}/files/{pid}"))["hdri"]["2k"]["hdr"]
        dest = r / "hdris" / f"{pid}.hdr"; got += _file(f["url"], f["md5"], dest); manifest["hdris"][key] = str(dest.relative_to(r)); log(f"sky     {key:16} {pid}")
    for pid in MODELS:
        g = json.loads(_get(f"{API}/files/{pid}")).get("gltf", {}).get("1k", {}).get("gltf")
        if not g: log(f"model   {pid}: no glTF, skipped"); continue
        base = r / "models" / pid; got += _file(g["url"], g["md5"], base / f"{pid}.gltf")
        for rel, inc in (g.get("include") or {}).items(): got += _file(inc["url"], inc["md5"], base / rel)
        manifest["models"][pid] = str((base / f"{pid}.gltf").relative_to(r)); log(f"model   {pid}")
    manifest["glb"] = convert_all(r, manifest, log)
    (r / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    log(f"done — {got / 1e6:.0f} MB downloaded into {r}")
    return manifest


def convert_all(r: Path, mf: dict, log=print) -> dict:
    """Each glTF model → one normalised GLB (the live 3D loads a single file; the renderer reads it too), with its size in metres."""
    import re, subprocess
    from app.services import hdrender
    b = hdrender.blender(); out = {}
    if not b: log("Blender not found — models kept as glTF only"); return out
    script = str(Path(__file__).resolve().parent / "blender" / "convert_model.py")
    for pid, rel in mf.get("models", {}).items():
        dest = r / "glb" / f"{pid}.glb"; dest.parent.mkdir(parents=True, exist_ok=True)
        dims_f = dest.with_suffix(".dims")
        if not dest.exists() or not dims_f.exists():
            p = subprocess.run([b, "-b", "--factory-startup", "-noaudio", "-P", script, "--", str(r / rel), str(dest)], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=600)
            m = re.search(r"IQ_DIMS ([\d.]+) ([\d.]+) ([\d.]+)", p.stdout or "")
            if not dest.exists() or not m: log(f"convert {pid}: failed"); continue
            dims_f.write_text(" ".join(m.groups()))
        out[pid] = {"glb": str(dest.relative_to(r)), "dims": [float(x) for x in dims_f.read_text().split()]}
    log(f"{len(out)} models converted to GLB")
    return out


def manifest() -> dict | None:
    p = root() / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd == "fetch": fetch()
    else:
        mf = manifest(); print(json.dumps({k: (len(v) if isinstance(v, dict) else v) for k, v in mf.items()}, indent=1) if mf else "No assets yet — run: python -m app.render_assets fetch")
