import bpy, sys, os, math
from mathutils import Vector
argv = sys.argv
rest = argv[argv.index('--')+1:] if '--' in argv else []
blend, out_png, target = rest[0], rest[1], rest[2]
bpy.ops.wm.open_mainfile(filepath=blend)
obj = None
for o in bpy.data.objects:
    if o.type == 'MESH' and o.name.startswith(target):
        obj = o
        break
if obj is None:
    print("TARGET_NOT_FOUND", target); sys.exit(1)
loc = obj.matrix_world.translation.copy()
dims = obj.dimensions
print("TARGET", obj.name, tuple(round(v,2) for v in loc), tuple(round(v,2) for v in dims))
scene = bpy.context.scene
cam_data = bpy.data.cameras.new("CloseCam"); cam = bpy.data.objects.new("CloseCam", cam_data)
scene.collection.objects.link(cam); scene.camera = cam
cam_data.lens = 50; cam_data.clip_start = 0.05; cam_data.clip_end = 20000.0
dist = max(6.0, max(dims) * 2.2)
cam.location = loc + Vector((dist*0.8, dist*0.55, dist*0.8))
look = (loc - cam.location).normalized()
cam.rotation_euler = look.to_track_quat('-Z','Y').to_euler()
for cand in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
    try:
        scene.render.engine = cand
        break
    except Exception:
        continue
scene.view_settings.view_transform = 'Standard'
try: scene.eevee.taa_render_samples = 32
except Exception: pass
for name, energy, off in (("KeySun", 6.5, (1.2,-1.6,2.2)), ("FillSun", 3.0, (-1.4,-0.9,0.8))):
    l = bpy.data.lights.new(name, type='SUN'); l.energy = energy
    lo = bpy.data.objects.new(name, l); scene.collection.objects.link(lo)
    lo.location = loc + Vector(off)*dist
    lo.rotation_euler = (loc - lo.location).normalized().to_track_quat('-Z','Y').to_euler()
    break
fill = bpy.data.lights.new("FillSun", type='SUN'); fill.energy = 3.0
fo = bpy.data.objects.new("FillSun", fill); scene.collection.objects.link(fo)
fo.location = loc + Vector((-1.4,-0.9,0.8))*dist
fo.rotation_euler = (loc - fo.location).normalized().to_track_quat('-Z','Y').to_euler()
scene.world = scene.world or bpy.data.worlds.new("World")
scene.world.use_nodes = True
bg = scene.world.node_tree.nodes.get("Background")
if bg: bg.inputs[0].default_value = (0.18,0.20,0.24,1.0)
scene.render.resolution_x = 1400; scene.render.resolution_y = 900
scene.render.image_settings.file_format = 'PNG'
scene.render.filepath = out_png
bpy.ops.render.render(write_still=True)
print("CLOSE_OK", out_png)
