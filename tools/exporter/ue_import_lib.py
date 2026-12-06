# -*- coding: utf-8 -*-
"""Import a world-baked War Thunder FBX into Unreal Engine 5.

This module runs inside UnrealEditor-Cmd.exe via PythonScriptPlugin.  It is
called by a generated wrapper from export_dag.py:

    UnrealEditor-Cmd.exe <project.uproject> -run=pythonscript -script=<wrapper> ...

It imports all FBX meshes/materials/textures into /Game/WarThunder/<asset>,
optionally builds a level with every part placed at its original world position,
and prints a machine-readable marker for the desktop workbench.
"""
import json
import os
import traceback

try:
    import unreal
except Exception:  # allows py_compile / static checks outside the editor
    unreal = None


def _list_assets(dest):
    try:
        return list(unreal.EditorAssetLibrary.list_assets(dest, recursive=True, include_folder=False))
    except Exception:
        return []


def _asset_path(obj):
    try:
        return obj.get_path_name()
    except Exception:
        return ''


def _delete_existing_level(level_path):
    try:
        if unreal.EditorAssetLibrary.does_asset_exist(level_path):
            unreal.EditorAssetLibrary.delete_asset(level_path)
            return True
    except Exception:
        pass
    return False


def _new_level(level_path):
    errors = []
    try:
        les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
        if les:
            if les.new_level(level_path):
                return True, ''
            errors.append('LevelEditorSubsystem.new_level returned false')
    except Exception as exc:
        errors.append('LevelEditorSubsystem: %s' % exc)
    try:
        if unreal.EditorLevelLibrary.new_level(level_path):
            return True, ''
        errors.append('EditorLevelLibrary.new_level returned false')
    except Exception as exc:
        errors.append('EditorLevelLibrary: %s' % exc)
    return False, '; '.join(errors)


def _load_level(level_path):
    errors = []
    try:
        les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
        if les:
            if les.load_level(level_path):
                return True, ''
            errors.append('LevelEditorSubsystem.load_level returned false')
    except Exception as exc:
        errors.append('LevelEditorSubsystem.load: %s' % exc)
    try:
        if unreal.EditorLevelLibrary.load_level(level_path):
            return True, ''
        errors.append('EditorLevelLibrary.load_level returned false')
    except Exception as exc:
        errors.append('EditorLevelLibrary.load: %s' % exc)
    return False, '; '.join(errors)


def _clear_generated_actors():
    try:
        actors = list(unreal.EditorLevelLibrary.get_all_level_actors())
    except Exception:
        return 0
    keep = ('WorldSettings', 'Brush', 'LevelScriptActor', 'WorldDataLayers',
            'WorldPartitionHLOD', 'AtmosphericFog', 'SkyAtmosphere')
    removed = 0
    for a in actors:
        try:
            cls = a.get_class().get_name()
            if cls in keep:
                continue
            a.destroy_actor()
            removed += 1
        except Exception:
            continue
    return removed


def _set_actor_mesh(actor, mesh):
    try:
        comp = actor.get_editor_property('static_mesh_component')
        comp.set_editor_property('static_mesh', mesh)
        return True
    except Exception:
        pass
    try:
        actor.static_mesh_component.set_static_mesh(mesh)
        return True
    except Exception:
        return False


def _spawn_part(mesh, title, index):
    loc = unreal.Vector(0.0, 0.0, 0.0)
    rot = unreal.Rotator(0.0, 0.0, 0.0)
    actor = None
    try:
        eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
        if eas:
            actor = eas.spawn_actor_from_class(unreal.StaticMeshActor, loc, rot)
    except Exception:
        actor = None
    if actor is None:
        try:
            actor = unreal.EditorLevelLibrary.spawn_actor_from_class(unreal.StaticMeshActor, loc, rot)
        except Exception:
            actor = None
    if actor is None:
        try:
            actor = unreal.EditorLevelLibrary.spawn_actor_from_object(mesh, loc, rot)
        except Exception:
            actor = None
    if actor is None:
        return None
    if not _set_actor_mesh(actor, mesh):
        try:
            actor.destroy_actor()
        except Exception:
            pass
        return None
    try:
        name = _asset_path(mesh).split('/')[-1].split('.')[0]
        actor.set_actor_label('%03d_%s' % (index, name))
    except Exception:
        pass
    try:
        actor.set_folder_path('WarThunder/' + (title or '模型'))
    except Exception:
        pass
    return actor


def _save_level():
    try:
        les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
        if les and les.save_current_level():
            return True
    except Exception:
        pass
    try:
        return bool(unreal.EditorLevelLibrary.save_current_level())
    except Exception:
        return False


def _build_level(level_path, asset_paths, title):
    if not level_path:
        return {'ok': True, 'level': None, 'actors': 0, 'message': '未请求关卡'}
    _delete_existing_level(level_path)
    ok, err = _new_level(level_path)
    reused = False
    if not ok:
        # A previously generated .umap may be locked or not deletable from the
        # commandlet; open it and replace its actors instead of failing.
        ok, load_err = _load_level(level_path)
        if ok:
            reused = True
            removed = _clear_generated_actors()
        else:
            return {'ok': False, 'level': level_path, 'actors': 0,
                    'message': err + '; ' + load_err}
    actors = 0
    for i, ap in enumerate(asset_paths, 1):
        try:
            obj = unreal.EditorAssetLibrary.load_asset(ap)
            if obj is None or obj.get_class().get_name() != 'StaticMesh':
                continue
            if _spawn_part(obj, title, i) is not None:
                actors += 1
        except Exception:
            traceback.print_exc()
    saved = _save_level()
    return {'ok': True, 'level': level_path, 'actors': actors,
            'saved': saved, 'message': ''}


def run(fbx, dest, level='', title=''):
    result = {
        'ok': False,
        'fbx': fbx,
        'dest': dest,
        'level': level or None,
        'assets': 0,
        'static_meshes': 0,
        'materials': 0,
        'textures': 0,
        'classes': {},
        'elapsed': 0.0,
    }
    try:
        import time
        t0 = time.time()
        fbx = os.path.abspath(fbx)
        if not os.path.isfile(fbx):
            raise RuntimeError('FBX not found: %s' % fbx)
        dest = (dest or '/Game/WarThunder/Imported').replace('\\', '/')
        if not dest.startswith('/Game'):
            dest = '/Game/' + dest.lstrip('/')

        task = unreal.AssetImportTask()
        task.set_editor_property('filename', fbx)
        task.set_editor_property('destination_path', dest)
        task.set_editor_property('destination_name', title or 'model')
        task.set_editor_property('automated', True)
        task.set_editor_property('replace_existing', True)
        task.set_editor_property('save', True)
        opt = unreal.FbxImportUI()
        opt.set_editor_property('import_mesh', True)
        opt.set_editor_property('import_textures', True)
        opt.set_editor_property('import_materials', True)
        opt.set_editor_property('import_as_skeletal', False)
        try:
            smd = opt.get_editor_property('static_mesh_import_data')
            smd.set_editor_property('combine_meshes', False)
        except Exception:
            pass
        task.set_editor_property('options', opt)
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])

        assets = _list_assets(dest)
        result['assets'] = len(assets)
        classes = {}
        mesh_paths = []
        for ap in assets:
            try:
                obj = unreal.EditorAssetLibrary.load_asset(ap)
                if obj is None:
                    continue
                cls = obj.get_class().get_name()
                classes[cls] = classes.get(cls, 0) + 1
                if cls == 'StaticMesh':
                    mesh_paths.append(ap)
            except Exception:
                continue
        result['classes'] = classes
        result['static_meshes'] = len(mesh_paths)
        result['materials'] = classes.get('MaterialInstanceConstant', 0) + classes.get('Material', 0)
        result['textures'] = classes.get('Texture2D', 0)
        result['elapsed'] = round(time.time() - t0, 1)

        if level:
            lv = _build_level(level, mesh_paths, title)
            result['level_info'] = lv
            if not lv.get('ok'):
                result['level_error'] = lv.get('message') or '创建关卡失败'
        result['ok'] = True
        print('UE_IMPORT_OK ' + json.dumps(result, ensure_ascii=False))
        return result
    except Exception as exc:
        result['error'] = '%s: %s' % (type(exc).__name__, exc)
        print('UE_IMPORT_FAILED ' + json.dumps(result.get('error'), ensure_ascii=False))
        traceback.print_exc()
        return result
