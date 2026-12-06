import bpy, sys, os, math
from mathutils import Vector
argv = sys.argv
rest = argv[argv.index('--')+1:] if '--' in argv else []
blend, out_png = rest[0], rest[1]
cx = float(rest[2]) if len(rest) > 2 else 1000.0
cz = float(rest[3]) if len(rest) > 3 else 1000.0
dist = float(rest[4]) if len(rest) > 4 else 900.0
bpy.ops.wm.open_mainfile(filepath=blend)
scene = bpy.context.scene
target = Vector((cx, 60.0, cz))
cam_data = bpy.data.cameras.new("AreaCam"); cam = bpy.data.objects.new("AreaCam", cam_data)
scene.collection.objects.link(cam); scene.camera = cam
cam_data.lens = 45; cam_data.clip_start = 0.5; cam_data.clip_end = 60000.0
cam.location = target + Vector((dist*0.9, dist*0.75, dist*0.9))
look = (target - cam.location).normalized()
cam.rotation_euler = look.to_track_quat('-Z','Y').to_euler()
for cand in ('BLENDER_EEVEE_NEXT','BLENDER_EEVEE'):
    try:
        scene.render.engine = cand; break
    except Exception: continue
scene.view_settings.view_transform = 'Standard'
try: scene.eevee.taa_render_samples = 48
except Exception: pass
sun = bpy.data.lights.new("Sun", type='SUN'); sun.energy = 5.0
so = bpy.data.objects.new("Sun", sun); scene.collection.objects.link(so)
so.location = (-300.0, 800.0, -400.0)
so.rotation_euler = (Vector((0,0,0)) - Vector((-0.35, 0.8, -0.45))).to_track_quat('-Z','Y').to_euler()
sun2 = bpy.data.lights.new("Sun2", type='SUN'); sun2.energy = 2.0
so2 = bpy.data.objects.new("Sun2", sun2); scene.collection.objects.link(so2)
so2.location = (500.0, 400.0, 600.0)
so2.rotation_euler = (Vector((0,0,0)) - Vector((0.5, 0.4, 0.6))).to_track_quat('-Z','Y').to_euler()
scene.world = scene.world or bpy.data.worlds.new("World")
scene.world.use_nodes = True
bg = scene.world.node_tree.nodes.get("Background")
if bg: bg.inputs[0].default_value = (0.55,0.65,0.80,1.0)
scene.render.resolution_x = 1600; scene.render.resolution_y = 900
scene.render.image_settings.file_format = 'PNG'
scene.render.filepath = out_png
bpy.ops.render.render(write_still=True)
print("AREA_OK", out_png)
