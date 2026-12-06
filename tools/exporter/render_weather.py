# -*- coding: utf-8 -*-
"""Render using the scene's own weather (sun + world) - no extra lights/world."""
import bpy, sys, os, math
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
blend, out = argv[0], argv[1]
cx = float(argv[2]) if len(argv) > 2 else None
cz = float(argv[3]) if len(argv) > 3 else None
dist = float(argv[4]) if len(argv) > 4 else 60.0

bpy.ops.wm.open_mainfile(filepath=blend)
scene = bpy.context.scene
for eng in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
    try:
        scene.render.engine = eng
        break
    except Exception:
        continue
scene.eevee.taa_render_samples = 32
scene.render.resolution_x = 1600
scene.render.resolution_y = 900
scene.render.film_transparent = False
scene.view_settings.view_transform = 'Standard'

if cx is None or cz is None:
    # center of terrain
    mins = Vector((1e18, 1e18, 1e18)); maxs = -mins
    for ob in scene.objects:
        if ob.type != 'MESH':
            continue
        for c in ob.bound_box:
            p = ob.matrix_world @ Vector(c)
            for i in range(3):
                mins[i] = min(mins[i], p[i]); maxs[i] = max(maxs[i], p[i])
    cx = (mins.x + maxs.x) * 0.5
    cz = (mins.z + maxs.z) * 0.5
    dist = max(dist, max(maxs.x - mins.x, maxs.z - mins.z) * 0.03)

cam_data = bpy.data.cameras.new('WeatherCam')
cam_data.lens = 35
cam_data.clip_start = 0.1
cam_data.clip_end = 100000.0
cam = bpy.data.objects.new('WeatherCam', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
target = Vector((cx, 20.0, cz))
cam.location = target + Vector((0.8, 0.55, 0.8)).normalized() * dist
direction = target - cam.location
cam.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()

scene.render.filepath = out
scene.render.image_settings.file_format = 'PNG'
bpy.ops.render.render(write_still=True)
print('WEATHER_RENDER_OK ' + out)
