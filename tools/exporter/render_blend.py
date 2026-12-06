
import bpy, sys, os, math
from mathutils import Vector

argv = sys.argv
out_png = None
if "--" in argv:
    rest = argv[argv.index("--")+1:]
    if rest:
        out_png = rest[0]

scene = bpy.context.scene
deps = bpy.context.evaluated_depsgraph_get()

mins = Vector((1e18, 1e18, 1e18))
maxs = Vector((-1e18, -1e18, -1e18))
count = 0
for ob in scene.objects:
    if ob.type != 'MESH':
        continue
    count += 1
    for corner in ob.bound_box:
        w = ob.matrix_world @ Vector(corner)
        for i in range(3):
            mins[i] = min(mins[i], w[i])
            maxs[i] = max(maxs[i], w[i])

if count == 0:
    print("NO_MESH")
    sys.exit(1)

center = (mins + maxs) * 0.5
size = maxs - mins
radius = max(size.length * 0.5, 0.001)
print("BBOX", tuple(round(v,3) for v in mins), tuple(round(v,3) for v in maxs), "mesh", count)

focus = os.environ.get("RENDER_FOCUS", "").strip().lower()
if focus:
    fmins = Vector((1e18, 1e18, 1e18)); fmaxs = Vector((-1e18, -1e18, -1e18)); fcount = 0
    for ob in scene.objects:
        if ob.type != 'MESH' or focus not in ob.name.lower():
            continue
        fcount += 1
        for corner in ob.bound_box:
            w = ob.matrix_world @ Vector(corner)
            for i in range(3):
                fmins[i] = min(fmins[i], w[i]); fmaxs[i] = max(fmaxs[i], w[i])
    if fcount:
        center = (fmins + fmaxs) * 0.5
        fsize = fmaxs - fmins
        radius = max(fsize.length * 0.5, 0.001)
        print("FOCUS", focus, fcount, tuple(round(v,2) for v in center), round(radius,2))

cam_data = bpy.data.cameras.new("RenderCam")
cam = bpy.data.objects.new("RenderCam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam_data.lens = 50
cam_data.clip_start = 0.1
cam_data.clip_end = 100000.0

far_view = Vector((center.x, center.y, center.z)).copy()
if radius > 1500.0:
    # large map: top-down orthographic overview
    mode = os.environ.get("RENDER_MAP_VIEW", "top").strip().lower()
    if focus:
        mode = "persp"
    if mode == "persp":
        span = max(size.x, size.y)
        cam_data.lens = 50
        dist = radius * 3.2
        dirv2 = Vector((1.0, -1.4, 0.8)).normalized()
        cam.location = center + dirv2 * dist
        look = (center - cam.location).normalized()
        cam.rotation_euler = look.to_track_quat('-Z', 'Y').to_euler()
    else:
        # Dagor assets are Y-up in Blender: look straight down along -Y
        span = max(size.x, size.z)
        cam_data.type = 'ORTHO'
        cam_data.ortho_scale = span * 1.02
        cam.location = Vector((center.x, maxs.y + span * 0.8, center.z))
        look = Vector((0.0, -1.0, 0.0))
        cam.rotation_euler = look.to_track_quat('-Z', 'Y').to_euler()
else:
    dirv = Vector((1.1, -1.5, 1.0)).normalized()
    cam.location = center + dirv * (radius * 4.6)
    look = (center - cam.location).normalized()
    cam.rotation_euler = look.to_track_quat('-Z', 'Y').to_euler()

scene.render.resolution_x = 1600
scene.render.resolution_y = 900
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
engine = os.environ.get("RENDER_ENGINE", "workbench").strip().lower()
if engine in ("eevee", "ev"):
    for cand in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
        try:
            scene.render.engine = cand
            break
        except Exception:
            continue
    try:
        scene.view_settings.view_transform = 'Standard'
        scene.eevee.taa_render_samples = 32
    except Exception as e:
        print("EEVEE_CFG", e)
    key = bpy.data.lights.new("KeySun", type='SUN')
    key.energy = 6.5
    key.angle = math.radians(8)
    key_ob = bpy.data.objects.new("KeySun", key)
    scene.collection.objects.link(key_ob)
    key_ob.location = center + Vector((1.2, -1.6, 2.2)) * radius
    key_ob.rotation_euler = (Vector((0.0, 0.0, 0.0)) - Vector((1.2, -1.6, 2.2))).to_track_quat('-Z', 'Y').to_euler()
    fill = bpy.data.lights.new("FillSun", type='SUN')
    fill.energy = 3.0
    fill_ob = bpy.data.objects.new("FillSun", fill)
    scene.collection.objects.link(fill_ob)
    fill_ob.location = center + Vector((-1.4, -0.9, 0.8)) * radius
    fill_ob.rotation_euler = (Vector((0.0, 0.0, 0.0)) - Vector((-1.4, -0.9, 0.8))).to_track_quat('-Z', 'Y').to_euler()
else:
    try:
        scene.render.engine = 'BLENDER_WORKBENCH'
        sh = scene.display.shading
        sh.light = 'STUDIO'
        sh.color_type = 'MATERIAL'
        sh.show_shadows = True
        sh.show_cavity = True
    except Exception as e:
        print("WORKBENCH_CFG", e)

# world background
try:
    scene.world = scene.world or bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.20, 0.22, 0.26, 1.0)
except Exception as e:
    print("WORLD_CFG", e)

if not out_png:
    out_png = os.path.join(os.path.dirname(bpy.data.filepath), "preview.png")
scene.render.filepath = out_png
bpy.ops.render.render(write_still=True)
print("RENDER_OK", out_png)