# -*- coding: utf-8 -*-
"""Blender-side builder used by the CDK Chinese workbench.

Runs inside Blender:
    blender.exe -b --factory-startup --python blender_build.py -- <job.json>

job.json:
{
  "blend_out": "D:/.../out.blend",
  "terrain_obj": "D:/.../terrain.obj",           # optional
  "models": [ {"path": "...dmf", "collection": "载具模型"} , ... ],
  "title": "..."
}
"""
import json
import math
import os
import sys
import traceback

import bpy
from mathutils import Matrix, Quaternion, Vector

ADDON_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "blender_addon")
if ADDON_DIR not in sys.path:
    sys.path.insert(0, ADDON_DIR)

import io_scene_daet  # noqa: E402
from io_scene_daet import import_dmf  # noqa: E402


def ensure_registered():
    try:
        io_scene_daet.register()
    except Exception:
        pass


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_collection(name, parent=None):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(col)
    return col


def import_terrain(obj_path, collection):
    before = set(bpy.context.scene.objects)
    bpy.ops.wm.obj_import(filepath=obj_path, forward_axis='Y', up_axis='Z')
    imported = [o for o in bpy.context.scene.objects if o not in before]
    for ob in imported:
        if ob.name not in collection.objects:
            try:
                collection.objects.link(ob)
            except Exception:
                pass
        for c in list(ob.users_collection):
            if c != collection:
                c.objects.unlink(ob)
        # Terrain OBJ has no material; give it a muted grass tone so the map
        # does not read as a white void inside Blender.
        try:
            mat = bpy.data.materials.get("地图地形_草地")
            if mat is None:
                mat = bpy.data.materials.new("地图地形_草地")
                mat.use_nodes = True
                bsdf = mat.node_tree.nodes.get("Principled BSDF")
                if bsdf:
                    bsdf.inputs["Base Color"].default_value = (0.26, 0.31, 0.20, 1.0)
                    bsdf.inputs["Roughness"].default_value = 0.95
                mat.diffuse_color = (0.26, 0.31, 0.20, 1.0)
            if ob.type == 'MESH':
                ob.data.materials.clear()
                ob.data.materials.append(mat)
        except Exception:
            pass
    return imported


_PRELOADED_DIRS = set()


def preload_textures(dmf_path):
    """Load every texture of this model up front.

    Blender 5.2 crashes randomly (EXCEPTION_ACCESS_VIOLATION in
    mesh_set_custom_normals_from_verts) when DDS images are loaded lazily while
    the material/node graph is being created. Loading all of them before the
    DMF import makes get_texture() hit the bpy.data.images cache and is stable.
    """
    tex_dir = os.path.join(os.path.dirname(dmf_path), "textures")
    ok = 0
    bad = 0
    if tex_dir in _PRELOADED_DIRS:
        return ok, bad
    _PRELOADED_DIRS.add(tex_dir)
    if not os.path.isdir(tex_dir):
        return ok, bad
    for name in sorted(os.listdir(tex_dir)):
        if not name.lower().endswith((".dds", ".png", ".tga", ".jpg")):
            continue
        tex_path = os.path.join(tex_dir, name)
        try:
            img = bpy.data.images.get(name)
            if img is None:
                img = bpy.data.images.load(tex_path)
            if img is not None and img.size[0] > 0 and img.size[1] > 0:
                ok += 1
            else:
                bad += 1
        except Exception:
            bad += 1
    return ok, bad


MODEL_SCALE = 1.0  # job.json "scale"; Dagor DMF vertex data is already metres

# Dagor scenes are Y-up, Blender is Z-up.  The 180 deg yaw keeps the exact same
# facing convention the old (-40 baked) path used, so existing map instance yaw
# values still line up.
DAGOR_TO_BLENDER = (Matrix.Rotation(math.radians(180), 4, 'Z')
                    @ Matrix.Rotation(math.radians(90), 4, 'X'))


def convert_imported(imported, scale=1.0):
    """Stand the imported model up in Blender (Y-up -> Z-up) and apply scale.

    The importer parents every mesh to its skeleton armature, so only hierarchy
    roots (the armature plus any parentless mesh) need the transform.
    """
    factor = Matrix.Scale(scale, 4) if abs(scale - 1.0) > 1e-9 else None
    for ob in imported:
        if ob.parent is not None:
            continue
        try:
            m = ob.matrix_world.copy()
            ob.matrix_world = (factor @ DAGOR_TO_BLENDER @ m) if factor else (DAGOR_TO_BLENDER @ m)
        except Exception:
            pass


def import_model(dmf_path, collection, textures=True, scale=1.0, convert=True):
    if textures:
        preload_textures(dmf_path)
    before = set(bpy.context.scene.objects)
    try:
        # apply_scale=False keeps the DMF node transforms intact: with the
        # skeleton section present they place every part correctly.  Scaling is
        # applied once to the hierarchy roots below instead of per object.
        import_dmf.load(dmf_path, import_textures=textures, apply_scale=False)
    except Exception:
        traceback.print_exc()
        return []
    imported = [o for o in bpy.context.scene.objects if o not in before]
    if convert:
        convert_imported(imported, scale)
    try:
        # dimensions are read later for the prop size filter; they only reflect
        # the fresh scale after a depsgraph update.
        bpy.context.view_layer.update()
    except Exception:
        pass
    for ob in imported:
        try:
            collection.objects.link(ob)
        except Exception:
            pass
        for c in list(ob.users_collection):
            if c != collection:
                try:
                    c.objects.unlink(ob)
                except Exception:
                    pass
    return imported


def merge_xray_model(dmf_path, main_collection, armature, textures=False):
    """Import an X-Ray interior DMF and splice it into the main model armature.

    The X-Ray model has its own skeleton, but most of its parent bones are the
    same control bones as the exterior (Bone / bone_turret / bone_gun / ...).
    Each interior mesh is re-parented to the first ancestor bone that exists in
    the main armature, so turning the turret also turns the interior parts.
    The X-Ray armature is deleted afterwards; the result is one complete model.
    """
    xcol_name = "内构 (X-Ray)"
    xcol = bpy.data.collections.get(xcol_name)
    if xcol is None:
        xcol = bpy.data.collections.new(xcol_name)
    try:
        if main_collection is not None and xcol.name not in [c.name for c in main_collection.children]:
            main_collection.children.link(xcol)
    except Exception:
        pass
    imported = import_model(dmf_path, xcol, textures=textures, scale=MODEL_SCALE, convert=True)
    if not imported:
        return {"meshes": 0, "mapped": 0, "unmapped": 0}
    xarm = next((o for o in imported if o.type == 'ARMATURE'), None)
    main_bones = {b.name for b in armature.data.bones} if armature is not None else set()
    fallback = 'Bone' if 'Bone' in main_bones else (next(iter(main_bones), None) if main_bones else None)
    xbones = xarm.data.bones if xarm is not None else None
    meshes = [o for o in imported if o.type == 'MESH']
    mapped = 0
    unmapped = 0
    for ob in meshes:
        try:
            world = ob.matrix_world.copy()
        except Exception:
            world = None
        target = None
        if xbones is not None:
            cur = xbones.get(ob.parent_bone)
            while cur is not None:
                if cur.name in main_bones:
                    target = cur.name
                    break
                cur = cur.parent
        if target is None:
            target = fallback
        try:
            ob.parent = armature
            ob.parent_type = 'BONE'
            ob.parent_bone = target
            if world is not None:
                ob.matrix_world = world
        except Exception:
            pass
        if target:
            mapped += 1
        else:
            unmapped += 1
    # delete the temporary X-Ray armature (and any non-mesh helper objects)
    for ob in list(imported):
        if ob.type != 'MESH':
            try:
                bpy.data.objects.remove(ob, do_unlink=True)
            except Exception:
                pass
    try:
        bpy.context.view_layer.update()
    except Exception:
        pass
    return {"meshes": len(meshes), "mapped": mapped, "unmapped": unmapped,
            "collection": xcol.name}


def place_instances(objs, collection, instances, scale):
    """Duplicate one imported model to every placement of its rendinst type.

    Map jobs import DMFs raw (game Y-up, metres), so the placement matrix is
    simply Translation((X, height, Z)) @ Rotation(yaw, Y) @ base-orientation.
    """
    if not objs or not instances:
        return 0
    # Keep the whole rotation+scale of the imported object and only replace the
    # translation: import_model scales the objects (DMF units are 40x metres)
    # and the importer leaves a Z-up -> Y-up rotation. Keeping just the
    # quaternion used to drop that scale and blow the props up to 40x.
    base_rots = []
    for src in objs:
        try:
            m = src.matrix_world.copy()
        except Exception:
            m = Matrix.Identity(4)
        try:
            m.translation = Vector((0.0, 0.0, 0.0))
        except Exception:
            pass
        base_rots.append(m)
    placed = 0
    for idx, inst in enumerate(instances):
        pos = inst.get("pos") or [0.0, 0.0, 0.0]
        yaw = float(inst.get("yaw") or 0.0)
        spin = Matrix.Rotation(yaw, 4, 'Y')
        shift = Matrix.Translation((pos[0], pos[1], pos[2]))
        if idx == 0:
            targets = list(zip(objs, base_rots))
        else:
            targets = []
            for src, base in zip(objs, base_rots):
                try:
                    dup = src.copy()
                    dup.data = src.data
                    collection.objects.link(dup)
                    targets.append((dup, base))
                except Exception:
                    pass
        for ob, base in targets:
            ob.matrix_world = shift @ spin @ base
        placed += 1
    return placed


def apply_weather(w):
    """Create the sun/atmosphere for the exported scene from weather.py data."""
    if not w:
        return {}
    import math
    sun = w.get("sun") or {}
    sky = w.get("sky") or {}
    fog = w.get("fog") or {}
    scene = bpy.context.scene

    col = make_collection("天气")
    light_data = bpy.data.lights.new(name="天气太阳", type='SUN')
    col_rgb = (sun.get("color") or [1.0, 1.0, 1.0])[:3]
    light_data.color = col_rgb
    light_data.energy = float(sun.get("energy") or 3.0)
    light_data.angle = math.radians(3.0)
    sun_ob = bpy.data.objects.new("天气太阳", light_data)
    col.objects.link(sun_ob)
    elev = math.radians(float(sun.get("elevation_deg") or 45.0))
    azim = math.radians(float(sun.get("azimuth_deg") or 135.0))
    # Sun shines along its -Z axis: from the sky towards the ground.
    sun_ob.rotation_euler = (math.radians(90.0) - elev, 0.0, azim - math.radians(90.0))

    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg is not None:
        sc = (sky.get("color") or [0.3, 0.45, 0.7])[:3]
        bg.inputs[0].default_value = (sc[0], sc[1], sc[2], 1.0)
        bg.inputs[1].default_value = float(sky.get("strength") or 1.0)
    world.color = tuple((sky.get("color") or [0.3, 0.45, 0.7])[:3])

    density = float(fog.get("density") or 0.0)
    if density > 0.0:
        # cheap volumetric-looking haze: huge emissive-ish sphere is overkill, so
        # only tint the world background and rely on render_blend.py for fog.
        world.mist_settings.start = 0.0
        world.mist_settings.depth = max(20.0, 200.0 * (1.0 - min(density, 0.9)))
        world.mist_settings.falloff = 'LINEAR'

    scene.view_settings.look = 'None'
    return {"preset": w.get("preset"), "label": w.get("label"),
            "sun_energy": light_data.energy, "sun_color": list(col_rgb),
            "sky": list((sky.get("color") or [])[:3]), "fog_density": density}


def export_ue_fbx(out_path, scene, summary):
    # type: (str, object, dict) -> dict
    """Export a world-baked, texture-converted FBX for Unreal Engine 5.

    UE 5.8's Interchange DDS translator rejects the BC3 DDS files produced by
    the CDK, so every DDS is converted to PNG first.  Meshes are detached from
    the imported armature and their world transform is baked into the vertex
    data: the UE importer then receives one assembled model in metres.
    """
    import json as _json
    import os as _os

    fbx_dir = _os.path.dirname(out_path)
    _os.makedirs(fbx_dir, exist_ok=True)
    png_dir = _os.path.join(fbx_dir, 'textures_png')
    _os.makedirs(png_dir, exist_ok=True)

    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.image_settings.color_depth = '8'
    try:
        scene.view_settings.view_transform = 'Standard'
    except Exception:
        pass

    converted = []
    skipped_tex = []
    seen = set()
    for img in list(bpy.data.images):
        if img.source != 'FILE':
            continue
        try:
            src = bpy.path.abspath(img.filepath)
        except Exception:
            src = ''
        if not src or not src.lower().endswith('.dds'):
            continue
        key = _os.path.normcase(src)
        if key in seen:
            continue
        seen.add(key)
        base = _os.path.splitext(_os.path.basename(src))[0]
        png = _os.path.join(png_dir, base + '.png')
        # Some CDK DDS files (usually BC5 normal maps) have no decodable image
        # data in Blender; skip them instead of failing the whole FBX export.
        try:
            if not img.has_data or not img.size[0] or not img.size[1]:
                skipped_tex.append(src)
                continue
            img.save_render(png, scene=scene)
            if not _os.path.isfile(png):
                skipped_tex.append(src)
                continue
        except Exception:
            skipped_tex.append(src)
            continue
        img.filepath = png
        img.file_format = 'PNG'
        try:
            img.reload()
        except Exception:
            pass
        converted.append(png)

    meshes = [o for o in scene.objects if o.type == 'MESH']
    if not meshes:
        raise RuntimeError('场景里没有可导出的网格')
    for ob in meshes:
        mw = ob.matrix_world.copy()
        try:
            ob.parent = None
        except Exception:
            pass
        ob.matrix_world = mw
    bpy.ops.object.select_all(action='DESELECT')
    for ob in meshes:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    bpy.ops.export_scene.fbx(
        filepath=out_path,
        use_selection=True,
        object_types={'MESH'},
        apply_scale_options='FBX_SCALE_ALL',
        axis_forward='-Z',
        axis_up='Y',
        bake_space_transform=False,
        path_mode='COPY',
        embed_textures=False,
        mesh_smooth_type='FACE',
        use_mesh_modifiers=True,
        add_leaf_bones=False,
    )

    parts = []
    for ob in meshes:
        parts.append({
            'name': ob.name,
            'materials': [m.name for m in ob.data.materials if m],
            'vertices': len(ob.data.vertices),
            'polygons': len(ob.data.polygons),
        })
    manifest = _os.path.join(fbx_dir, _os.path.basename(out_path) + '.parts.json')
    with open(manifest, 'w', encoding='utf-8') as f:
        _json.dump({'fbx': out_path, 'meshes': parts, 'texture_png': converted,
                    'texture_skipped': skipped_tex},
                   f, ensure_ascii=False, indent=1)
    info = {
        'fbx': out_path,
        'bytes': _os.path.getsize(out_path),
        'meshes': len(meshes),
        'textures_png': len(converted),
        'textures_skipped': len(skipped_tex),
        'parts_json': manifest,
        'png_dir': png_dir,
    }
    try:
        summary['fbx'] = info
    except Exception:
        pass
    return info


def main():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    job_path = argv[0]
    with open(job_path, "r", encoding="utf-8") as f:
        job = json.load(f)

    ensure_registered()
    reset_scene()

    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    root = make_collection(job.get("title") or "War Thunder 素材")

    want_textures = bool(job.get("textures", True))
    summary = {"terrain_objects": 0, "model_files": 0, "model_objects": 0,
               "textures": want_textures, "images": 0, "collections": []}

    terrain = job.get("terrain_obj")
    if terrain and os.path.exists(terrain):
        col = make_collection("地图地形", root)
        objs = import_terrain(terrain, col)
        summary["terrain_objects"] = len(objs)
        summary["collections"].append(("地图地形", len(objs)))

    model_scale = float(job.get("scale") or 1.0)
    # Map jobs keep the whole scene in the game's Y-up space (the terrain OBJ is
    # imported 1:1), so their props must not be rotated to Blender Z-up.
    convert_props = not bool(job.get("y_up"))
    prop_max_dim = float(job.get("prop_max_dim") or 500.0)
    summary["instances"] = 0
    groups = {}
    for item in job.get("models") or []:
        path = item.get("path")
        if not path or not os.path.exists(path):
            continue
        col_name = item.get("collection") or "载具模型"
        if col_name not in groups:
            groups[col_name] = make_collection(col_name, root)
        objs = import_model(path, groups[col_name], want_textures, model_scale,
                            convert=convert_props)
        instances = item.get("instances") or []
        if instances and objs:
            # Some rendinst DMFs carry odd units/offsets; drop only models that
            # are clearly broken (large buildings are legitimate map content).
            try:
                max_dim = max(max(ob.dimensions) for ob in objs if ob.type == 'MESH')
            except Exception:
                max_dim = 0.0
            if max_dim > prop_max_dim:
                print("SKIP_PROP %s dim=%.1f" % (os.path.basename(path), max_dim))
                for ob in list(objs):
                    try:
                        bpy.data.objects.remove(ob, do_unlink=True)
                    except Exception:
                        pass
                continue
            summary["instances"] += place_instances(objs, groups[col_name], instances, model_scale)
        summary["model_files"] += 1
        summary["model_objects"] += len(objs)
        summary["collections"].append((col_name, max(len(objs), len(instances))))

    xray_dmf = job.get("xray_dmf")
    if xray_dmf and os.path.exists(xray_dmf):
        try:
            armature = next((o for o in bpy.context.scene.objects if o.type == 'ARMATURE'), None)
            main_col = groups.get("载具模型")
            if main_col is None and groups:
                main_col = list(groups.values())[0]
            info = merge_xray_model(xray_dmf, main_col, armature,
                                    textures=bool(job.get("xray_textures", False)))
            summary["xray"] = info
            print("XRAY_OK " + json.dumps(info, ensure_ascii=False))
        except Exception:
            traceback.print_exc()
            print("XRAY_FAIL")
    elif xray_dmf:
        summary["xray"] = {"meshes": 0, "mapped": 0, "unmapped": 0,
                           "error": "xray dmf missing: %s" % xray_dmf}

    summary["weather"] = apply_weather(job.get("weather"))
    summary["images"] = len([i for i in bpy.data.images if i.source == 'FILE'])
    summary["images_bad"] = len([i for i in bpy.data.images if i.size[0] == 0])
    summary["images_uv"] = sum(1 for ob in bpy.context.scene.objects
                               if ob.type == 'MESH' and ob.data.uv_layers)
    summary["materials"] = len(bpy.data.materials)

    # frame everything
    try:
        for ob in bpy.context.scene.objects:
            ob.select_set(True)
        if bpy.context.selected_objects:
            bpy.ops.view3d.camera_to_view_selected()
    except Exception:
        pass

    out = job["blend_out"]
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out)
    print("BLEND_OK " + json.dumps(summary, ensure_ascii=False))

    # Optional second output for Unreal Engine 5.  This must run after the
    # .blend is saved because it detaches the meshes from the armature and
    # bakes their world transforms into the mesh data.
    fbx_out = job.get("fbx_out")
    if fbx_out:
        try:
            info = export_ue_fbx(os.path.abspath(fbx_out), scene, summary)
            print("FBX_OK " + json.dumps(info, ensure_ascii=False))
        except Exception:
            traceback.print_exc()
            print("FBX_FAIL")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
