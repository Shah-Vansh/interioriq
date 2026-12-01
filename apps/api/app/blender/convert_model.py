"""Normalise an uploaded 3D model to one GLB (run by the API inside Blender):  blender -b --factory-startup -P convert_model.py -- in_file out.glb

Accepts .glb / .gltf / .obj / .fbx / .dae / .blend-free formats Blender imports. The result: Z-up metres, origin at the footprint centre on the
floor, materials + textures embedded. Prints IQ_DIMS <x> <y> <z> (metres) so the server knows the model's own size."""
import os
import sys

import bpy
from mathutils import Vector

src, out = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
ext = os.path.splitext(src)[1].lower()
if ext in (".glb", ".gltf"): bpy.ops.import_scene.gltf(filepath=src)
elif ext == ".obj": bpy.ops.wm.obj_import(filepath=src)
elif ext == ".fbx": bpy.ops.import_scene.fbx(filepath=src)
elif ext == ".dae": bpy.ops.wm.collada_import(filepath=src)
elif ext == ".stl": bpy.ops.wm.stl_import(filepath=src)
else: print("IQ_ERROR unsupported format"); sys.exit(2)

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
if not meshes: print("IQ_ERROR the file has no 3D geometry"); sys.exit(3)
for o in bpy.data.objects:
    if o.type not in ("MESH", "EMPTY"): bpy.data.objects.remove(o, do_unlink=True)     # drop cameras / lights shipped with the model
bpy.context.view_layer.update()
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))); hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
size = hi - lo
if max(size) > 50:                                                                       # exported in millimetres or centimetres
    k = 0.001 if max(size) > 500 else 0.01
    for o in bpy.data.objects:
        if o.parent is None: o.scale = o.scale * k; o.location = o.location * k
    bpy.context.view_layer.update(); lo, hi, size = lo * k, hi * k, size * k
root = bpy.data.objects.new("iq_model", None); bpy.context.scene.collection.objects.link(root)
for o in list(bpy.data.objects):
    if o is not root and o.parent is None: o.parent = root
root.location = (-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z)                          # footprint centre on the floor at the origin
bpy.context.view_layer.update()
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_apply=True, export_yup=True)
print(f"IQ_DIMS {size.x:.4f} {size.y:.4f} {size.z:.4f}")
