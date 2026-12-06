#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Export War Thunder CDK game assets (models) to OBJ.

Standalone CLI that reuses the Dagor-Asset-Explorer parsers, so the Chinese
workbench (and the animation editor) can open real game assets without the
original GUI.

Usage:
    python export_dag.py list   --cdk <WarThunderCDK> [--search cockpit] [--limit 200]
    python export_dag.py export --cdk <WarThunderCDK> --asset a5m4_cockpit [--lod 0] [--out <dir>]
    python export_dag.py info   --cdk <WarThunderCDK> --asset a5m4_cockpit

Every command prints one JSON object on the last stdout line (prefixed with
"RESULT ") so a GUI parent process can parse it reliably.
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

# Force UTF-8 on redirected stdout/stderr: Windows default (GBK) cannot encode
# asset names / errors coming back from child processes.
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass
HERE = os.path.dirname(os.path.abspath(__file__))
# Dagor DMF vertex data is already in metres; the Blender importer converts the
# Y-up game axes to Blender Z-up without changing the unit scale.
MODEL_SCALE = 1.0
DAE_SRC = os.path.join(HERE, 'third_party', 'Dagor-Asset-Explorer', 'src', 'dae')
if not os.path.isdir(DAE_SRC):
    DAE_SRC = os.path.join(HERE, '..', 'third_party', 'Dagor-Asset-Explorer', 'src', 'dae')

# Keep the parser importable without PyQt5 / Pillow / pylzma installations.
sys.path.insert(0, os.path.join(HERE, 'headless'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(DAE_SRC))

import weather as wtweather  # noqa: E402
import wt_gamedata  # noqa: E402
import util.log as _log  # noqa: E402

_log.log = lambda *a, **k: None  # silence the very chatty DAE parser

from parse.gameres import GameResDesc, GameResourcePack  # noqa: E402
from util.assetcacher import AssetCacher  # noqa: E402


def emit(payload):
    sys.stdout.write('RESULT ' + json.dumps(payload, ensure_ascii=False) + '\n')
    sys.stdout.flush()


COUNTRY_ALIASES = {
    'germ': '德国', 'ger': '德国', 'deu': '德国',
    'ussr': '苏联', 'su': '苏联', 'rus': '苏联',
    'us': '美国', 'usa': '美国',
    'jp': '日本', 'jpn': '日本', 'jap': '日本',
    'ger': '德国', 'germany': '德国',
    'uk': '英国', 'gbr': '英国',
    'cn': '中国', 'chn': '中国', 'roc': '中国', 'tw': '中国',
    'fr': '法国', 'fra': '法国', 'fn': '法国',
    'it': '意大利', 'ita': '意大利',
    'sw': '瑞典', 'se': '瑞典', 'swe': '瑞典',
    'il': '以色列', 'isr': '以色列', 'is': '以色列',
    'ar': '阿根廷', 'arg': '阿根廷',
    'che': '瑞士', 'ch': '瑞士',
    'cz': '捷克斯洛伐克', 'czech': '捷克斯洛伐克',
    'fi': '芬兰', 'fin': '芬兰',
    'hu': '匈牙利', 'hun': '匈牙利',
    'rom': '罗马尼亚', 'ro': '罗马尼亚',
    'pol': '波兰',
    'tr': '土耳其', 'tur': '土耳其',
    'be': '比利时', 'bel': '比利时',
    'nl': '荷兰', 'nld': '荷兰',
    'au': '澳大利亚', 'aus': '澳大利亚',
    'ca': '加拿大', 'can': '加拿大',
    'nz': '新西兰',
    'ph': '菲律宾',
    'br': '巴西', 'bra': '巴西',
    'kr': '韩国', 'kor': '韩国',
    've': '委内瑞拉',
    'es': '西班牙', 'esp': '西班牙',
    'gr': '希腊', 'grc': '希腊',
    'pt': '葡萄牙',
    'yu': '南斯拉夫',
    'lat': '拉脱维亚', 'lit': '立陶宛', 'est': '爱沙尼亚',
    'bul': '保加利亚', 'croat': '克罗地亚', 'slo': '斯洛伐克', 'svk': '斯洛伐克',
    'dk': '丹麦', 'no': '挪威',
}
COUNTRY_ORDER = list(dict.fromkeys(COUNTRY_ALIASES.values()))

# Helicopters live in one big pack (heliaircrafts.grp) without country group
# packs, so their country has to come from a curated model table.
HELI_COUNTRY = {
    'a_109_eoa2': '意大利', 'a_129_a': '意大利', 'a_129_cbt': '意大利', 'a_129_d': '意大利',
    't_129_atak': '意大利', 'aw_159': '意大利', 'aw_249': '意大利', 'ab_205a_1': '意大利',
    'ah_1f': '美国', 'ah_1g': '美国', 'ah_1s': '美国', 'ah_1s_late': '美国',
    'ah_1z': '美国', 'ah_1e': '美国', 'ah_1w': '美国', 'ah_56a': '美国', 'ah_6m': '美国',
    'ah_64a': '美国', 'ah_64d_usa': '美国', 'ah_64e': '美国', 'ahs': '美国',
    'yah_64': '美国', 'oh_58d': '美国', 'rah_66_comanche': '美国',
    'uh_1b': '美国', 'uh_1c': '美国', 'uh_1c_xm_30': '美国', 'uh_1d': '美国',
    'mh_60l_dap': '美国', 'md_500_tow_late': '日本',
    'ah_1f_iaf': '以色列', 'ah_1g_iaf': '以色列', 'ah_1q_iaf': '以色列',
    'ah_64a_iaf': '以色列', 'ah_64d_i_saraph': '以色列', 'ah_60_iaf': '以色列',
    'ah_64d_japan': '日本', 'ah_64d_lightweight_japan': '日本',
    'ah_64e_china': '中国', 'sa_342l_china': '中国',
    'z_10': '中国', 'z_10a': '中国', 'z_10me': '中国', 'z_11wa': '中国',
    'z_19': '中国', 'z_19e': '中国', 'z_9w': '中国', 'z_9wa': '中国',
    'ah_mk1': '英国', 'ah_64e_uk': '英国', 'g_lynx': '英国', 'lynx_ah_mk1': '英国',
    'scout_ah_mk1': '英国', 'wasp_has_mk1': '英国', 'wessex_mk5': '英国',
    'super_hind_mk3': '英国',
    'ah_64d_netherlands': '荷兰', 'ah_64e_netherlands': '荷兰',
    'ah_64e_indonesia': '印度尼西亚', 'mi_35p_indonesia': '印度尼西亚',
    'mi_35m_pakistan': '巴基斯坦',
    'ka_29': '苏联', 'ka_50': '苏联', 'ka_52': '苏联',
    'mi_24a': '苏联', 'mi_24d': '苏联', 'mi_24p': '苏联', 'mi_24v': '苏联',
    'mi_35m': '苏联', 'mi_35p': '苏联', 'mi_28n': '苏联', 'mi_28a': '苏联',
    'mi_28nm': '苏联', 'mi_4av': '苏联', 'mi_8amtsh': '苏联', 'mi_8amtsh_vn': '苏联',
    'mi_8tb': '苏联', 'mi_8tv': '苏联', 'mi_24p_german': '德国',
    'mi_24p_hungaria': '匈牙利',
    'bo_105cb2': '德国', 'bo_105pah1': '德国', 'bo_105pah1_a1': '德国',
    'tiger_uht': '德国', 'h145m': '德国',
    'tiger_had_france': '法国', 'tiger_hap_france': '法国', 'tiger_hac_france': '法国',
    'tiger_had_block2_france': '法国', 'sa_313b': '法国', 'sa_316b': '法国',
    'sa_341f': '法国', 'sa_342m': '法国', 'h_34': '法国',
    'hkp9a_cb2': '瑞典', 'hkp9a_cb3_fc': '瑞典', 'hkp2': '瑞典', 'hkp3c': '瑞典',
    'iar_316b': '罗马尼亚', 'ah_2_rooivalk': '南非',
}
HELI_NAME_HINTS = (
    ('_japan', '日本'), ('_china', '中国'), ('_uk', '英国'), ('_france', '法国'),
    ('_german', '德国'), ('_hungaria', '匈牙利'), ('_indonesia', '印度尼西亚'),
    ('_netherlands', '荷兰'), ('_pakistan', '巴基斯坦'), ('_iaf', '以色列'),
    ('_vn', '越南'), ('_usa', '美国'), ('_sweden', '瑞典'), ('_italy', '意大利'),
)

KIND_ORDER = ['直升机', '坦克', '飞机', '舰船', '角色', '武器', '特效', '场景物件']
TYPE_CN = {
    'DynModel': '动态模型', 'RendInst': '场景物件', 'CollisionGeom': '碰撞体',
    'Char': '角色定义', 'AnimChar': '动画角色', 'Anim2Data': '动画数据',
    'GeomNodeTree': '骨骼节点', 'FastPhys': '断件物理', 'Skeleton': '骨架',
    'DDSxTexture': '贴图', 'Texture': '贴图', 'UnknownResData': '未知资源',
}


def res_root_candidates(cdk):
    """Candidate resource roots for a CDK install (base first, then extras)."""
    cdk = os.path.abspath(cdk)
    bases = [cdk, os.path.dirname(cdk), os.path.dirname(os.path.dirname(cdk))]
    for base in bases:
        roots = []
        for rel in (os.path.join('content', 'base', 'res'),
                    os.path.join('content', 'pkg_infantry', 'res'),
                    os.path.join('content', 'pkg_local', 'res')):
            p = os.path.join(base, rel)
            if os.path.isdir(p):
                roots.append(p)
        hq = os.path.join(base, 'content.hq')
        if os.path.isdir(hq):
            for sub in sorted(os.listdir(hq)):
                p = os.path.join(hq, sub, 'res')
                if os.path.isdir(p):
                    roots.append(p)
        if roots:
            return [os.path.abspath(p) for p in roots]
    return []


UE_PROJECT_DEFAULT = 'D:/ue5/WarThunderCDK/WarThunderCDK.uproject'
UE_ROOT_DEFAULT = 'D:/ue5'
UE_PLUGINS = ['PythonScriptPlugin', 'EditorScriptingUtilities', 'ModelingToolsEditorMode']


def find_ue_editor(ue_root=None, explicit=None):
    """Locate UnrealEditor-Cmd.exe under a UE5 install root."""
    candidates = []
    if explicit:
        candidates.append(explicit)
    roots = []
    if ue_root:
        roots.append(ue_root)
    roots += [UE_ROOT_DEFAULT, 'C:/Program Files/Epic Games']
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        try:
            names = sorted(os.listdir(root), reverse=True)
        except Exception:
            continue
        for name in names:
            if not name.upper().startswith('UE_'):
                continue
            exe = os.path.join(root, name, 'Engine', 'Binaries', 'Win64', 'UnrealEditor-Cmd.exe')
            if os.path.isfile(exe):
                candidates.append(exe)
    seen = set()
    for c in candidates:
        c = os.path.abspath(c)
        if c in seen:
            continue
        seen.add(c)
        if os.path.isfile(c):
            return c
    return None


def _write_minimal_uproject(path):
    data = {
        'FileVersion': 3,
        'EngineAssociation': '5.8',
        'Category': '',
        'Description': 'War Thunder CDK 中文工作台自动创建的 UE5 工程',
        'Plugins': [{'Name': name, 'Enabled': True} for name in UE_PLUGINS],
    }
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def ensure_ue_project(project_path, editor):
    """Create the dedicated UE5 project if it does not exist yet."""
    project_path = os.path.abspath(project_path)
    if os.path.isfile(project_path):
        return project_path, None
    try:
        os.makedirs(os.path.dirname(project_path), exist_ok=True)
        engine_root = os.path.dirname(os.path.dirname(os.path.dirname(editor)))
        template = os.path.join(os.path.dirname(engine_root), 'Templates', 'TP_BlankBP', 'Config')
        if not os.path.isdir(template):
            template = os.path.join(engine_root, 'Templates', 'TP_BlankBP', 'Config')
        cfg_dst = os.path.join(os.path.dirname(project_path), 'Config')
        if os.path.isdir(template):
            if os.path.isdir(cfg_dst):
                shutil.rmtree(cfg_dst)
            shutil.copytree(template, cfg_dst)
        else:
            os.makedirs(cfg_dst, exist_ok=True)
            for fn in ('DefaultEngine.ini', 'DefaultGame.ini', 'DefaultEditor.ini'):
                p = os.path.join(cfg_dst, fn)
                if not os.path.isfile(p):
                    with open(p, 'w', encoding='utf-8') as f:
                        f.write('')
        _write_minimal_uproject(project_path)
        sys.stderr.write('已创建 UE5 工程: %s\n' % project_path)
        return project_path, None
    except Exception as exc:
        return None, '创建 UE5 工程失败: %s' % exc


def _normalize_ue_target(value, asset):
    p = (value or '').strip().replace('\\', '/')
    if not p:
        p = '/Game/WarThunder/' + asset
    if p.startswith('/Game'):
        return p.rstrip('/')
    if p.startswith('Game/'):
        return ('/Game/' + p[len('Game/'):]).rstrip('/')
    p = p.lstrip('/')
    if not p.startswith('WarThunder/'):
        p = 'WarThunder/' + p
    return ('/Game/' + p).rstrip('/')


def _normalize_ue_level(value, asset):
    if value is None:
        value = 'auto'
    value = str(value).strip()
    if value.lower() in ('', 'none', 'off', 'false', '0'):
        return None
    if value.lower() == 'auto':
        return '/Game/WarThunder/Maps/' + asset
    value = value.replace('\\', '/')
    if not value.startswith('/Game'):
        value = '/Game/WarThunder/Maps/' + value.strip('/')
    return value.rstrip('/')


def prepare_ue_import(args):
    """Resolve editor/project/targets for --ue5; returns (ctx, error)."""
    want = bool(getattr(args, 'ue5', False) or getattr(args, 'ue_project', None))
    if not want:
        return None, None
    editor = find_ue_editor(getattr(args, 'ue_root', None), getattr(args, 'ue_editor', None))
    if not editor:
        return None, '找不到 UnrealEditor-Cmd.exe，请确认 UE5 安装目录（默认 D:/ue5/UE_5.8）'
    project = os.path.abspath(getattr(args, 'ue_project', None) or UE_PROJECT_DEFAULT)
    project, err = ensure_ue_project(project, editor)
    if err:
        return None, err
    asset = getattr(args, 'asset', 'model') or 'model'
    target = _normalize_ue_target(getattr(args, 'ue_target', None), asset)
    level = _normalize_ue_level(getattr(args, 'ue_level', 'auto'), asset)
    return {'editor': editor, 'project': project, 'target': target, 'level': level}, None


def write_ue_wrapper(out_dir, fbx, target, level, title):
    script = os.path.join(out_dir, 'ue_import.py')
    lib = os.path.join(HERE, 'ue_import_lib.py')
    code = '''# -*- coding: utf-8 -*-
import os
import sys
sys.path.insert(0, %r)
from ue_import_lib import run
run(%r, %r, %r, %r)
''' % (os.path.dirname(lib), fbx, target, level or '', title or '')
    with open(script, 'w', encoding='utf-8') as f:
        f.write(code)
    return script


def run_ue_import(ctx, fbx, out_dir, title, timeout=900):
    """Run UnrealEditor-Cmd with a generated wrapper; parse UE_IMPORT_OK."""
    if not fbx or not os.path.isfile(fbx):
        return {'ok': False, 'error': 'UE5 导入失败：FBX 文件不存在'}
    wrapper = write_ue_wrapper(out_dir, fbx, ctx['target'], ctx.get('level'), title)
    cmd = [ctx['editor'], ctx['project'], '-run=pythonscript', '-script=' + wrapper,
           '-unattended', '-nosplash', '-nop4', '-NullRHI', '-stdout', '-FullStdOutLogOutput']
    log_path = os.path.join(out_dir, 'ue_stdout.log')
    try:
        with open(log_path, 'w', encoding='utf-8', errors='replace') as logf:
            proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=logf,
                                  stderr=subprocess.STDOUT, timeout=timeout)
        with open(log_path, 'r', encoding='utf-8', errors='replace') as lf:
            out = lf.read()
        err = ''
    except subprocess.TimeoutExpired:
        return {'ok': False, 'error': 'UE5 导入超时（%d 秒）' % timeout,
                'project': ctx['project'], 'target': ctx['target']}
    info = None
    for line in out.splitlines():
        line = line.strip()
        # UnrealEditor-Cmd prefixes Python output with [time][frame]LogPython:,
        # so search for the marker anywhere in the line instead of startswith().
        if 'UE_IMPORT_OK ' in line:
            try:
                payload = line.split('UE_IMPORT_OK ', 1)[1].strip()
                info = json.loads(payload)
            except Exception:
                pass
        elif 'UE_IMPORT_FAILED ' in line:
            try:
                payload = line.split('UE_IMPORT_FAILED ', 1)[1].strip()
                info = {'ok': False, 'error': json.loads(payload)}
            except Exception:
                info = {'ok': False, 'error': line.split('UE_IMPORT_FAILED ', 1)[1].strip()}
    if info is None:
        tail = (out[-5000:] + '\n' + err[-2000:]).strip()
        return {'ok': False, 'error': 'UE5 导入没有返回结果（退出码 %s）' % proc.returncode,
                'log': tail, 'project': ctx['project'], 'target': ctx['target']}
    info['project'] = ctx['project']
    info['target'] = ctx['target']
    info['level'] = ctx.get('level')
    if not info.get('ok') and not info.get('log'):
        info['log'] = (out[-3000:] + '\n' + err[-1000:]).strip()
    return info


def find_res_dirs(cdk, game_dir=None):
    """Locate every resource root (content/base/res, content.hq/*/res, ...).

    A user-configured game directory takes priority over the CDK directory, so
    the tool still works when the CDK was installed outside the game folder.
    """
    if game_dir:
        roots = res_root_candidates(game_dir)
        if roots:
            return roots
    roots = res_root_candidates(cdk)
    if roots:
        return roots
    # the user may have pointed at the res folder directly
    cdk = os.path.abspath(cdk)
    if os.path.isdir(os.path.join(cdk, 'aircrafts')) or any(
            f.endswith('.grp') for f in os.listdir(cdk) if os.path.isfile(os.path.join(cdk, f))):
        return [cdk]
    return []


def find_res_dir(cdk):
    """Locate content/base/res under a CDK install (first / main root)."""
    roots = find_res_dirs(cdk)
    return roots[0] if roots else None


def root_tag(root):
    base = os.path.basename(os.path.dirname(root)).lower()
    if base == 'base':
        return ''
    if os.path.basename(os.path.dirname(os.path.dirname(root))).lower() == 'content.hq':
        return os.path.basename(os.path.dirname(root)).upper() + ':'
    return os.path.basename(os.path.dirname(root)) + ':'


def pack_relpath(pack_path, roots):
    for root in roots:
        try:
            if os.path.commonpath([os.path.abspath(pack_path), root]) == root:
                return root_tag(root) + os.path.relpath(pack_path, root)
        except Exception:
            continue
    return os.path.basename(pack_path)


def pack_kind(pack_path):
    base = os.path.basename(pack_path).lower()
    if base.startswith('heliaircrafts'):
        return '直升机'
    parent = os.path.basename(os.path.dirname(pack_path)).lower()
    if parent == 'aircrafts':
        return '飞机'
    if parent == 'tanks':
        return '坦克'
    if parent == 'ships':
        return '舰船'
    if parent in ('characters', 'pkg_infantry_characters'):
        return '角色'
    if parent in ('equipment', 'pkg_infantry_equipment', 'weapons'):
        return '武器'
    if parent in ('effects', 'fx', 'particles'):
        return '特效'
    return '场景物件'


def pack_country(pack_path):
    stem = os.path.splitext(os.path.basename(pack_path))[0].lower()
    head = stem.split('_')[0]
    return COUNTRY_ALIASES.get(head)


def country_from_name(name):
    """Country hint hidden inside an asset name (ah_64d_japan, mi_24p_german...)."""
    low = name.lower()
    for suffix, country in HELI_NAME_HINTS:
        if low.endswith(suffix) or low.endswith(suffix + '_'):
            return country
    for prefix, country in (('us_', '美国'), ('uk_', '英国'), ('su_', '苏联'),
                            ('ro_', '罗马尼亚'), ('xm_', '美国'),
                            ('jp_', '日本'), ('cn_', '中国'), ('germ_', '德国')):
        if low.startswith(prefix):
            return country
    return None


def _match_score(name, body):
    n = name.lower().replace('_', '').replace('.', '')
    b = body.lower().replace('_', '').replace('.', '')
    if not n or not b:
        return 0
    best = 0
    for i in range(1, min(len(n), len(b)) + 1):
        if n.startswith(b[:i]):
            best = i
        else:
            break
    if b in n:
        best = max(best, len(b))
    return best


def classify_asset(name, hits):
    """Return (kind, country) for one asset, using all packs that contain it."""
    kind = None
    countries = {}
    for pack_path, _cls in hits:
        k = pack_kind(pack_path)
        if kind is None or KIND_ORDER.index(k) < KIND_ORDER.index(kind):
            kind = k
        c = pack_country(pack_path)
        if c:
            stem = os.path.splitext(os.path.basename(pack_path))[0].lower()
            head = stem.split('_')[0]
            body = stem[len(head) + 1:] if '_' in stem else ''
            score = _match_score(name, body)
            if score > countries.get(c, -1):
                countries[c] = score
    if kind == '直升机':
        country = HELI_COUNTRY.get(name) or country_from_name(name)
        if not country:
            for cand, score in sorted(countries.items(), key=lambda kv: -kv[1]):
                country = cand
                break
        return kind, country or '其他'
    if kind not in ('飞机', '坦克', '舰船'):
        # Map props / weapons / effects are not tied to a playable nation.
        return kind or '场景物件', '其他'
    if not countries:
        country = country_from_name(name)
        return kind or '场景物件', country or '其他'
    country = sorted(countries.items(), key=lambda kv: (-kv[1], COUNTRY_ORDER.index(kv[0])
                                                       if kv[0] in COUNTRY_ORDER else 999))[0][0]
    return kind or '场景物件', country


def type_cn(class_name):
    return TYPE_CN.get(class_name, class_name or '未知')


def _as_roots(res_dirs):
    if isinstance(res_dirs, (list, tuple)):
        return list(res_dirs)
    return [res_dirs] if res_dirs else []


def load_descs(res_dir):
    if isinstance(res_dir, (list, tuple)):
        for r in res_dir:
            load_descs(r)
        return
    for name in ('dynModelDesc.bin', 'riDesc.bin'):
        p = os.path.join(res_dir, name)
        if os.path.exists(p):
            grd = GameResDesc(p)
            AssetCacher.appendGameResDesc(grd)
            grd.loadDataBlock()


def iter_packs(res_dir):
    for root, _dirs, files in os.walk(res_dir):
        for fn in files:
            if fn.lower().endswith('.grp'):
                yield os.path.join(root, fn)


def iter_all_packs(roots):
    for root in roots:
        for pack_path in sorted(iter_packs(root)):
            yield pack_path


def scan_packs_multi(roots, progress=None):
    """Return {asset_name: [(pack_path, class_name), ...]} across all res roots."""
    roots = [os.path.abspath(r) for r in roots]
    index = {}
    packs = list(iter_all_packs(roots))
    t0 = time.time()
    for i, pack_path in enumerate(packs):
        try:
            grp = GameResourcePack(pack_path)
            entries = grp.getPackedFiles()
        except Exception:
            continue
        for e in entries:
            index.setdefault(e.name, []).append((pack_path, type(e).__name__))
        if progress and (i % 100 == 0):
            progress(i + 1, len(packs), time.time() - t0)
    return index


def scan_packs(res_dir, limit_packs=None, progress=None):
    """Return {asset_name: [(pack_path, class_name), ...]} (single root compat)."""
    if isinstance(res_dir, (list, tuple)):
        return scan_packs_multi(res_dir, progress)
    index = {}
    packs = list(iter_packs(res_dir))
    packs.sort()
    if limit_packs:
        packs = packs[:limit_packs]
    t0 = time.time()
    for i, pack_path in enumerate(packs):
        try:
            grp = GameResourcePack(pack_path)
            entries = grp.getPackedFiles()
        except Exception:
            continue
        for e in entries:
            index.setdefault(e.name, []).append((pack_path, type(e).__name__))
        if progress and (i % 25 == 0):
            progress(i + 1, len(packs), time.time() - t0)
    return index


def _pack_priority(pack_path, roots):
    """Lower is better: base res first, then pkg_*, then content.hq roots."""
    ap = os.path.abspath(pack_path)
    for i, root in enumerate(roots):
        if ap.startswith(os.path.abspath(root) + os.sep):
            return i
    return len(roots)


def ordered_hits(hits, roots):
    return sorted(hits, key=lambda h: _pack_priority(h[0], roots))


def find_asset(res_dirs, index, name, need_get_model=False):
    """Return the packed asset object called *name* from the resource index."""
    roots = _as_roots(res_dirs)
    hits = index.get(name) or []
    if not hits:
        return None
    load_descs(roots)
    for pack_path, _cls in ordered_hits(hits, roots):
        try:
            grp = GameResourcePack(pack_path)
            for e in grp.getPackedFiles():
                if e.name == name and (hasattr(e, 'getModel') or not need_get_model):
                    return e
        except Exception:
            continue
    return None


def load_asset(res_dirs, index, name):
    return find_asset(res_dirs, index, name, need_get_model=True)


def load_skeleton_asset(res_dirs, index, asset):
    """Cache the GeomNodeTree that belongs to a DynModel before getModel().

    DAE looks the skeleton up through AssetCacher ("<model>_skeleton").  When it
    is missing, DynModel builds the DMF without a skeleton section: the vertex
    data then stays in per-node local space, so every part of the model ends up
    piled around the origin in Blender.  Pre-caching the sibling asset makes
    getModel() embed the node transforms.
    """
    name = getattr(asset, 'name', None)
    if not res_dirs or not index or not name:
        return None
    skel = find_asset(res_dirs, index, name + '_skeleton')
    if skel is None:
        return None
    try:
        AssetCacher.cacheAsset(skel)
    except Exception:
        return None
    return skel


def catalog_rows(roots, index, unit_countries=None):
    """Build the full searchable asset catalog (name/type/kind/country/pack).

    unit_countries comes from char.vromfs.bin config/unittags.blk and is the
    authoritative country source for playable vehicles; the pack-name heuristic
    remains a fallback for props and for assets missing from unittags.
    """
    rows = []
    for name in sorted(index):
        hits = index[name]
        kind, country = classify_asset(name, hits)
        if unit_countries is not None and kind not in ('场景物件', '特效', '武器'):
            uc = unit_countries.country(name)
            if uc:
                country = uc
        best = ordered_hits(hits, roots)[0]
        rows.append({'n': name, 't': best[1], 'p': pack_relpath(best[0], roots),
                     'k': kind, 'c': country})
    return rows


# ---------------------------------------------------------------------------
# Textures (DDSx packs -> .dds next to the DMF, Blender loads them directly)
# ---------------------------------------------------------------------------
TEX_CACHE_DIR = os.path.join(HERE, 'tex_cache')
_tex_index_mem = None
_ddsx_pack_cache = {}


def _dxp_files(res_dir):
    out = []
    for root, _dirs, files in os.walk(res_dir):
        for fn in files:
            if fn.lower().endswith('.dxp.bin'):
                p = os.path.join(root, fn)
                try:
                    if os.path.getsize(p) >= 1024:  # tiny files are empty stubs
                        out.append(p)
                except OSError:
                    pass
    return out


def _tex_cache_file(res_dir):
    import hashlib
    tag = hashlib.md5(res_dir.lower().encode('utf-8')).hexdigest()[:12]
    return os.path.join(TEX_CACHE_DIR, 'tex_index_%s.json' % tag)


def load_tex_index(res_dir, force=False):
    """Build {texture_name: [pack paths relative to res_dir]} by reading dxp headers.

    Cost is ~2 s for the full game (856 packs); the result is cached on disk.
    """
    global _tex_index_mem
    if _tex_index_mem is not None and not force:
        return _tex_index_mem
    packs = _dxp_files(res_dir)
    sig = '%d|%d|%d' % (len(packs),
                        sum(os.path.getsize(p) for p in packs),
                        int(max([os.path.getmtime(p) for p in packs] or [0])))
    cache = _tex_cache_file(res_dir)
    if not force and os.path.isfile(cache):
        try:
            with open(cache, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if data.get('sig') == sig and data.get('res', '').lower() == res_dir.lower():
                _tex_index_mem = data['index']
                return _tex_index_mem
        except Exception:
            pass
    from parse.material import DDSxTexturePack2
    index = {}
    for p in packs:
        try:
            pk = DDSxTexturePack2(p)
            for e in pk.getPackedFiles():
                n = getattr(e, 'name', None)
                if n:
                    index.setdefault(n, []).append(os.path.relpath(p, res_dir))
        except Exception:
            continue
    try:
        os.makedirs(TEX_CACHE_DIR, exist_ok=True)
        with open(cache, 'w', encoding='utf-8') as f:
            json.dump({'res': res_dir, 'sig': sig, 'index': index}, f)
    except Exception:
        pass
    _tex_index_mem = index
    return index


def _pref_tex_packs(cands):
    """Prefer high quality packs, skip the zzz-* test pack."""
    def score(rel):
        r = rel.lower()
        s = 0
        if 'zzz' in r:
            s += 100          # tiny placeholder textures
        if '-hq' in r or 'hq_' in os.path.basename(r):
            s -= 10           # high resolution pack
        if 'bq' in r:
            s += 1
        return s
    return sorted(cands, key=score)


def _open_tex_pack(path):
    if path not in _ddsx_pack_cache:
        from parse.material import DDSxTexturePack2
        _ddsx_pack_cache[path] = DDSxTexturePack2(path)
    return _ddsx_pack_cache[path]


def cache_model_textures(model, res_dir, index):
    """Register the DDSx objects used by the model's materials with AssetCacher.

    MaterialData.exportTexture() then writes the .dds files into <out>/textures.
    """
    names = set()
    for mat in (getattr(model, 'materials', None) or []):
        for tex in (getattr(mat, 'textures', None) or []):
            n = str(tex).split('*')[0]
            if n:
                names.add(n)
    cached, missing = [], []
    for n in sorted(names):
        ok = False
        for rel in _pref_tex_packs(index.get(n) or []):
            try:
                pk = _open_tex_pack(os.path.join(res_dir, rel))
            except Exception:
                continue
            for e in pk.getPackedFiles():
                if e.name == n:
                    AssetCacher.cacheAsset(e)
                    cached.append(n)
                    ok = True
                    break
            if ok:
                break
        if not ok:
            missing.append(n)
    return cached, missing


def count_textures(dir_path):
    tex_dir = os.path.join(dir_path, 'textures')
    if not os.path.isdir(tex_dir):
        return 0, 0
    files = [f for f in os.listdir(tex_dir) if f.lower().endswith('.dds')]
    return len(files), sum(os.path.getsize(os.path.join(tex_dir, f)) for f in files)


def _asset_row(name, hits, roots, unit_countries=None):
    kind, country = classify_asset(name, hits)
    if unit_countries is not None and kind not in ('场景物件', '特效', '武器'):
        uc = unit_countries.country(name)
        if uc:
            country = uc
    best = ordered_hits(hits, roots)[0]
    return {'name': name, 'type': best[1], 'type_cn': type_cn(best[1]),
            'pack': pack_relpath(best[0], roots), 'kind': kind, 'country': country}


def cmd_list(args):
    roots = find_res_dirs(args.cdk, getattr(args, 'game_dir', None))
    if not roots:
        emit({'ok': False, 'error': '找不到 content/base/res，请确认 CDK 目录'})
        return 2
    index = scan_packs_multi(roots)
    game_dir = find_game_dir(args.cdk, getattr(args, 'game_dir', None))
    unit_countries = wt_gamedata.load_unit_countries(game_dir) if game_dir else None
    needle = (args.search or '').lower()
    kind_filter = getattr(args, 'kind', None) or ''
    country_filter = getattr(args, 'country', None) or ''
    rows = []
    for name in sorted(index):
        if needle and needle not in name.lower():
            continue
        row = _asset_row(name, index[name], roots, unit_countries)
        if kind_filter and row['kind'] != kind_filter:
            continue
        if country_filter and row['country'] != country_filter:
            continue
        rows.append(row)
        if args.limit and len(rows) >= args.limit:
            break
    for r in rows:
        sys.stdout.write('%s\t%s\t%s\t%s\t%s\n' % (
            r['name'], r['type_cn'], r['pack'], r['kind'], r['country']))
    emit({'ok': True, 'res': roots[0], 'roots': roots, 'count': len(index),
          'shown': len(rows), 'assets': rows})
    return 0


def cmd_catalog(args):
    """Scan every resource root once and write the searchable asset catalog."""
    roots = find_res_dirs(args.cdk, getattr(args, 'game_dir', None))
    if not roots:
        emit({'ok': False, 'error': '找不到 content/base/res，请确认 CDK 目录'})
        return 2
    t0 = time.time()
    index = scan_packs_multi(roots)
    game_dir = find_game_dir(args.cdk, getattr(args, 'game_dir', None))
    unit_countries = wt_gamedata.load_unit_countries(game_dir) if game_dir else None
    rows = catalog_rows(roots, index, unit_countries)
    kinds = {}
    countries = {}
    for r in rows:
        kinds[r['k']] = kinds.get(r['k'], 0) + 1
        countries[r['c']] = countries.get(r['c'], 0) + 1
    out = args.out
    if not out:
        out = os.path.join(args.cdk, 'cache', 'asset_catalog.json')
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    payload = {'ok': True, 'generated': time.time(), 'roots': roots,
               'count': len(rows), 'kinds': kinds, 'countries': countries,
               'assets': rows}
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False, separators=(',', ':'))
    sys.stderr.write('资产目录: %s 个资产 / %s 个资源根 / %.1f 秒 -> %s\n' % (
        len(rows), len(roots), time.time() - t0, out))
    emit({'ok': True, 'out': out, 'count': len(rows), 'roots': roots,
          'seconds': round(time.time() - t0, 1), 'kinds': kinds, 'countries': countries,
          'size': os.path.getsize(out)})
    return 0


def cmd_info(args):
    roots = find_res_dirs(args.cdk, getattr(args, 'game_dir', None))
    if not roots:
        emit({'ok': False, 'error': '找不到 content/base/res，请确认 CDK 目录'})
        return 2
    index = scan_packs_multi(roots)
    hits = index.get(args.asset) or []
    if not hits:
        emit({'ok': False, 'error': '未找到资产: %s' % args.asset})
        return 1
    game_dir = find_game_dir(args.cdk, getattr(args, 'game_dir', None))
    unit_countries = wt_gamedata.load_unit_countries(game_dir) if game_dir else None
    row = _asset_row(args.asset, hits, roots, unit_countries)
    asset = load_asset(roots, index, args.asset)
    lods = getattr(asset, 'lodCount', None) if asset is not None else None
    emit({'ok': True, 'asset': args.asset, 'type': row['type'], 'type_cn': row['type_cn'],
          'pack': row['pack'], 'kind': row['kind'], 'country': row['country'], 'lods': lods})
    return 0


def cmd_export(args):
    roots = find_res_dirs(args.cdk, getattr(args, 'game_dir', None))
    if not roots:
        emit({'ok': False, 'error': '找不到 content/base/res，请确认 CDK 目录'})
        return 2
    res_dir = roots[0]

    index = scan_packs_multi(roots)
    asset = load_asset(roots, index, args.asset)
    if asset is None:
        emit({'ok': False, 'error': '未找到可导出的模型资产: %s' % args.asset})
        return 1

    out_dir = args.out or os.path.join(os.path.dirname(res_dir), '..', '..', '导出模型', args.asset)
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)

    lods = _asset_lods(asset, getattr(args, 'lod', None))
    load_skeleton_asset(roots, index, asset)

    want_tex = bool(getattr(args, 'textures', False))
    tex_index = load_tex_index(res_dir) if want_tex else None
    written = []
    for lod in lods:
        try:
            model = asset.getModel(lod)
        except Exception as ex:
            sys.stderr.write('LOD %s 解析失败: %s\n' % (lod, ex))
            continue
        if want_tex:
            try:
                cache_model_textures(model, res_dir, tex_index)
            except Exception as ex:
                sys.stderr.write('贴图索引失败: %s\n' % ex)
        try:
            model.exportObj(out_dir, want_tex)
        except Exception as ex:
            sys.stderr.write('LOD %s 导出失败: %s\n' % (lod, ex))
            continue
        for fn in os.listdir(out_dir):
            if fn.lower().endswith(('.obj', '.mtl')):
                p = os.path.join(out_dir, fn)
                if p not in written:
                    written.append(p)

    tex_files, tex_bytes = count_textures(out_dir) if want_tex else (0, 0)
    emit({'ok': bool(written), 'asset': args.asset, 'out': out_dir,
          'lods': lods, 'files': written, 'textures': tex_files, 'texture_bytes': tex_bytes,
          'error': None if written else '导出失败'})
    return 0 if written else 1



# ---------------------------------------------------------------------------
# Blender export (models / whole level)
# ---------------------------------------------------------------------------

def find_blender(explicit=None):
    candidates = []
    if explicit:
        candidates.append(explicit)
    env = os.environ.get('WARTHUNDER_BLENDER')
    if env:
        candidates.append(env)
    candidates += [
        r'D:\blander\blender.exe',
        r'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe',
        r'C:\Program Files\Blender Foundation\Blender 4.5\blender.exe',
        r'C:\Program Files\Blender Foundation\Blender 4.2\blender.exe',
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    for d in os.environ.get('PATH', '').split(os.pathsep):
        c = os.path.join(d, 'blender.exe')
        if os.path.isfile(c):
            return c
    return None


def find_game_dir(cdk, game_dir=None):
    if game_dir:
        g = os.path.abspath(game_dir)
        if os.path.isdir(os.path.join(g, 'levels')):
            return g
    cdk = os.path.abspath(cdk)
    cands = [
        os.path.dirname(cdk),          # <game>\WarThunderCDK  -> <game>
        os.path.dirname(os.path.dirname(cdk)),
        cdk,
    ]
    for c in cands:
        if os.path.isdir(os.path.join(c, 'levels')):
            return c
    return None


def iter_levels(game_dir):
    lv = os.path.join(game_dir, 'levels')
    if not os.path.isdir(lv):
        return []
    return sorted(os.path.join(lv, f) for f in os.listdir(lv) if f.lower().endswith('.bin'))


def export_dmf_files(asset, out_dir, lods, res_dir=None, textures=False, index=None,
                      pack_index=None, tex_root=None):
    """Write DMF files (and .dds textures when requested) for the given LODs.

    ``res_dir`` may be a single root or the full list of resource roots.
    ``index`` is the texture index (when textures are wanted); ``pack_index`` is
    the packed-resource index used to pre-cache the model skeleton asset.

    Returns (written_paths, texture_count, missing_texture_count).
    """
    written = []
    tex_cached = 0
    tex_missing = 0
    aname = getattr(asset, 'name', None) or '?'
    os.makedirs(out_dir, exist_ok=True)
    roots = _as_roots(res_dir)
    tex_root = tex_root or (roots[0] if roots else None)
    use_tex = bool(textures and tex_root)
    if use_tex and index is None:
        index = load_tex_index(tex_root)
    if roots and pack_index:
        load_skeleton_asset(roots, pack_index, asset)
    for lod in lods:
        try:
            model = asset.getModel(lod)
        except Exception as ex:
            sys.stderr.write('跳过 %s LOD %s：该模型格式当前版本暂不支持（%s）\n' % (aname, lod, ex))
            continue
        if use_tex:
            try:
                cached, missing = cache_model_textures(model, tex_root, index)
                tex_cached = max(tex_cached, len(cached))
                tex_missing = max(tex_missing, len(missing))
            except Exception as ex:
                sys.stderr.write('贴图索引失败: %s\n' % ex)
        try:
            model.exportDmf(out_dir, use_tex)
        except Exception as ex:
            sys.stderr.write('跳过 %s LOD %s：DMF 导出失败（%s）\n' % (aname, lod, ex))
            continue
        name = getattr(model, 'exportName', None) or '%s_%s' % (getattr(asset, 'name', 'model'), lod)
        p = os.path.join(out_dir, name + '.dmf')
        if os.path.isfile(p):
            written.append(p)
    return written, tex_cached, tex_missing


IMAGE_EXTENSIONS = ('.dds', '.png', '.tga', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff')


def import_external_textures(tex_dir, out_dir):
    """Copy user supplied textures into <out_dir>/textures (custom skins)."""
    if not tex_dir or not os.path.isdir(tex_dir):
        return 0
    dst_dir = os.path.join(out_dir, 'textures')
    os.makedirs(dst_dir, exist_ok=True)
    count = 0
    for root, _dirs, files in os.walk(tex_dir):
        for fn in files:
            if not fn.lower().endswith(IMAGE_EXTENSIONS):
                continue
            src = os.path.join(root, fn)
            dst = os.path.join(dst_dir, fn)
            try:
                if os.path.abspath(src) == os.path.abspath(dst):
                    continue
                shutil.copyfile(src, dst)
                count += 1
            except Exception as exc:
                sys.stderr.write('外部贴图复制失败 %s: %s\n' % (fn, exc))
    return count


def run_blender(job_path, blend_out, blender_exe, timeout=1800):
    """Run blender_build.py; Blender 5.2 occasionally crashes on DDS preloads.

    A crashed run leaves no .blend behind, so simply retry (the same job usually
    succeeds on the second attempt).  Three attempts keep batch exports reliable.
    """
    build_script = os.path.join(HERE, 'blender_build.py')
    cmd = [blender_exe, '-b', '--factory-startup', '--python', build_script, '--', job_path]
    import subprocess
    detail = ''

    def _attempt(extra_attempts):
        nonlocal detail
        for attempt in range(1, extra_attempts + 1):
            try:
                if os.path.isfile(blend_out):
                    try:
                        os.remove(blend_out)
                    except Exception:
                        pass
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                                      encoding='utf-8', errors='replace')
                detail = (proc.stdout or '')[-4000:] + (proc.stderr or '')[-2000:]
            except subprocess.TimeoutExpired:
                detail = 'Blender 超时（%d 秒）' % timeout
                continue
            if os.path.isfile(blend_out):
                return True
            sys.stderr.write('Blender 第 %d 次导出失败，重试…\n' % attempt)
            time.sleep(1.0)
        return False

    if _attempt(4):
        return True, detail, False
    # Blender 5.2 sometimes keeps crashing while loading a pack of DDS files.
    # Retry once more without textures so the user still gets geometry instead of
    # a hard failure (they can re-run later or drop the texture option).
    try:
        with open(job_path, 'r', encoding='utf-8') as f:
            fallback_job = json.load(f)
        if fallback_job.get('textures'):
            fallback_job['textures'] = False
            fallback_path = job_path + '.notexture.json'
            with open(fallback_path, 'w', encoding='utf-8') as f:
                json.dump(fallback_job, f, ensure_ascii=False, indent=1)
            fb_cmd = [blender_exe, '-b', '--factory-startup', '--python', build_script, '--', fallback_path]
            for attempt in range(1, 3):
                try:
                    proc = subprocess.run(fb_cmd, capture_output=True, text=True, timeout=timeout,
                                          encoding='utf-8', errors='replace')
                    detail += '\n[无贴图重试] ' + ((proc.stdout or '')[-1500:] + (proc.stderr or '')[-800:])
                except subprocess.TimeoutExpired:
                    detail += '\n[无贴图重试] 超时'
                    continue
                if os.path.isfile(blend_out):
                    sys.stderr.write('贴图版导出崩溃，已回退为无贴图导出。\n')
                    return True, detail, True
                time.sleep(1.0)
    except Exception as exc:
        detail += '\n[无贴图重试失败] %s' % exc
    return False, detail, False


def _asset_lods(asset, lod_arg):
    lods = [lod_arg or 0]
    try:
        count = asset.lodCount
        if count and lod_arg is None:
            lods = [0]
    except Exception:
        pass
    return lods


def _resolve_weather(cdk, level, spec):
    """Resolve the weather description used by the blender job.

    spec == None / "" / "auto": auto-detect from the level configuration, otherwise
    fall back to a clear sky.  A concrete preset name forces that preset.
    """
    try:
        if level:
            level_short = os.path.splitext(os.path.basename(level))[0]
        else:
            level_short = None
    except Exception:
        level_short = None
    try:
        if spec and spec != "auto":
            return wtweather.build_weather(cdk, level_short, spec)
        return wtweather.build_weather(cdk, level_short, None)
    except Exception as exc:
        sys.stderr.write("天气解析失败（回退晴朗）: %s\n" % exc)
        try:
            return wtweather.build_weather(cdk, None, "clear")
        except Exception:
            return {"preset": "clear", "label": "晴朗", "sun": {"color": [1, 1, 1], "energy": 3.0},
                    "sky": {"color": [0.45, 0.6, 0.85], "strength": 1.0}, "fog": {"density": 0.0}}


def cmd_blender_model(args):
    roots = find_res_dirs(args.cdk, getattr(args, 'game_dir', None))
    if not roots:
        emit({'ok': False, 'error': '找不到 content/base/res，请确认 CDK 目录'})
        return 2
    res_dir = roots[0]
    blender = find_blender(args.blender)
    if not blender:
        emit({'ok': False, 'error': '未找到 blender.exe，可在设置里指定路径'})
        return 2

    index = scan_packs_multi(roots)
    asset = load_asset(roots, index, args.asset)
    if asset is None:
        emit({'ok': False, 'error': '未找到可导出的模型资产: %s' % args.asset})
        return 1

    ue_ctx, ue_err = prepare_ue_import(args)
    if ue_err:
        emit({'ok': False, 'asset': args.asset, 'error': ue_err})
        return 2

    out_dir = os.path.abspath(args.out or os.path.join(os.path.dirname(res_dir), '..', '..', '导出模型', args.asset))
    dmf_dir = os.path.join(out_dir, 'dmf')
    lods = _asset_lods(asset, args.lod)
    want_tex = not getattr(args, 'no_textures', False)
    tex_index = load_tex_index(res_dir) if want_tex else None
    files, tex_cnt, tex_missing = export_dmf_files(asset, dmf_dir, lods, roots, want_tex, tex_index,
                                                 pack_index=index, tex_root=res_dir)
    if not files:
        emit({'ok': False, 'asset': args.asset,
              'error': 'DMF 导出失败：该模型格式当前版本暂不支持（顶点/资源版本不兼容）；可换用同系列的其它 LOD/资产'})
        return 1
    xray_files = []
    xray_warn = None
    if getattr(args, 'complete', False):
        xname = args.asset + '_xray'
        xasset = load_asset(roots, index, xname)
        if xasset is None:
            xray_warn = '未找到内构资产: %s' % xname
            sys.stderr.write('⚠ ' + xray_warn + '\n')
        else:
            xray_files, _xt, _xm = export_dmf_files(xasset, dmf_dir, [0], roots, want_tex, tex_index,
                                                    pack_index=index, tex_root=res_dir)
            if not xray_files:
                xray_warn = '内构资产导出失败: %s' % xname
                sys.stderr.write('⚠ ' + xray_warn + '\n')
            else:
                sys.stderr.write('内构: %s\n' % os.path.basename(xray_files[0]))
    custom_tex = import_external_textures(getattr(args, 'tex_dir', None), dmf_dir)
    tex_files, tex_bytes = count_textures(dmf_dir)

    blend_path = args.blend or os.path.join(out_dir, args.asset + '.blend')
    fbx_path = os.path.join(out_dir, 'ue5', args.asset + '.fbx') if ue_ctx else None
    wthr = _resolve_weather(os.path.abspath(args.cdk), None, getattr(args, 'weather', None))
    job = {
        'blend_out': blend_path,
        'models': [{'path': f, 'collection': '载具模型'} for f in files],
        'textures': want_tex,
        'scale': MODEL_SCALE,
        'weather': wthr,
        'title': args.asset,
    }
    if xray_files:
        job['xray_dmf'] = xray_files[0]
        job['xray_textures'] = bool(want_tex)
    if fbx_path:
        job['fbx_out'] = fbx_path
    job_path = os.path.join(out_dir, 'blender_job.json')
    with open(job_path, 'w', encoding='utf-8') as f:
        json.dump(job, f, ensure_ascii=False, indent=2)

    ok, detail, untextured = run_blender(job_path, blend_path, blender)
    try:
        with open(os.path.join(out_dir, 'weather.json'), 'w', encoding='utf-8') as wf:
            json.dump(wthr, wf, ensure_ascii=False, indent=2)
    except Exception:
        pass

    xray_info = None
    if xray_files:
        m = re.search(r'XRAY_OK (\{.*\})', detail or '')
        if m:
            try:
                xray_info = json.loads(m.group(1))
            except Exception:
                xray_info = None
        if xray_info is None:
            xray_warn = xray_warn or '内构合并失败，详见 Blender 日志'
    ue_info = None
    fbx_info = None
    if ue_ctx and ok:
        m = re.search(r'FBX_OK (\{.*\})', detail or '')
        if m:
            try:
                fbx_info = json.loads(m.group(1))
            except Exception:
                fbx_info = None
        if fbx_info is None and os.path.isfile(fbx_path):
            fbx_info = {'fbx': fbx_path, 'bytes': os.path.getsize(fbx_path)}
        if fbx_info:
            sys.stderr.write('FBX 完成: %s\n' % fbx_path)
            ue_info = run_ue_import(ue_ctx, fbx_path, out_dir, args.asset)
        else:
            ue_info = {'ok': False, 'error': 'FBX 导出失败：未能生成 UE5 用 FBX（详见 Blender 日志）',
                       'project': ue_ctx['project'], 'target': ue_ctx['target']}
    elif ue_ctx and not ok:
        ue_info = {'ok': False, 'error': 'Blender 导出失败，未进行 UE5 导入',
                   'project': ue_ctx['project'], 'target': ue_ctx['target']}

    emit({'ok': ok, 'asset': args.asset, 'blend': blend_path, 'dmf': files,
          'textures': tex_files, 'texture_bytes': tex_bytes, 'texture_missing': tex_missing,
          'custom_textures': custom_tex, 'untextured': bool(untextured),
          'complete': bool(xray_files), 'xray_dmf': xray_files[0] if xray_files else None,
          'xray': xray_info, 'xray_warn': xray_warn,
          'weather': {k: wthr.get(k) for k in ('preset', 'label', 'weatherType', 'enviName', 'source')},
          'blender': blender, 'ue_fbx': fbx_path, 'ue5': ue_info,
          'log': detail if not ok else '', 'error': None if ok else 'Blender 导出失败'})
    return 0 if ok else 1


def cmd_blender_map(args):
    roots = find_res_dirs(args.cdk, getattr(args, 'game_dir', None))
    if not roots:
        emit({'ok': False, 'error': '找不到 content/base/res，请确认 CDK 目录'})
        return 2
    res_dir = roots[0]
    blender = find_blender(args.blender)
    if not blender:
        emit({'ok': False, 'error': '未找到 blender.exe'})
        return 2

    game_dir = find_game_dir(args.cdk, getattr(args, 'game_dir', None))
    if not game_dir:
        emit({'ok': False, 'error': '找不到游戏目录（levels 目录），请确认 CDK 位于游戏根目录下'})
        return 2

    level = args.level
    if not os.path.isabs(level):
        level = os.path.join(game_dir, 'levels', level)
    if not os.path.isfile(level) and not level.lower().endswith('.bin'):
        cand = level + '.bin'
        if os.path.isfile(cand):
            level = cand
    if not os.path.isfile(level):
        emit({'ok': False, 'error': '关卡不存在: %s' % level})
        return 1

    level_name = os.path.splitext(os.path.basename(level))[0]
    out_dir = os.path.abspath(args.out or os.path.join(os.path.dirname(res_dir), '..', '..', '导出地图', level_name))
    os.makedirs(out_dir, exist_ok=True)

    sys.stderr.write('解析关卡地形…\n')
    sys.path.insert(0, HERE)
    import maplevel
    terrain_obj = os.path.join(out_dir, level_name + '_terrain.obj')
    tinfo = maplevel.export_terrain_obj(level, terrain_obj)
    sys.stderr.write('地形完成: %s 个 cell / %s 顶点 / %s 面\n' % (
        tinfo['cells'], tinfo['verts'], tinfo['faces']))

    models = []
    placed = 0
    want_tex = not getattr(args, 'no_textures', False)
    tex_index = None
    props_dir = os.path.join(out_dir, 'props')
    if not args.no_props:
        sys.stderr.write('收集关卡物件…\n')
        t = maplevel.LevelTerrain(level)
        placements = {}
        try:
            if hasattr(t, "collect_instances_v2"):
                placements = t.collect_instances_v2()
                st = getattr(t, "instance_stats", {}) or {}
                sys.stderr.write('实例解析: %s 个 cell 成功 / %s 失败, %s 个实例 (%s tm16, %s tm32), 跳过植被 %s\n' % (
                    st.get('ok', 0), st.get('fail', 0), st.get('instances', 0),
                    st.get('tm16', 0), st.get('tm32', 0), st.get('veg_skipped', 0)))
            else:
                placements = t.collect_instances()
        except Exception as exc:
            sys.stderr.write('实例解析失败，改用旧解析: %s\n' % exc)
            try:
                placements = t.collect_instances()
            except Exception:
                placements = {}
        if placements:
            ranked = sorted(((len(v), k) for k, v in placements.items()), reverse=True)
            names = [k for _n, k in ranked]
        else:
            names = t.all_pregen_instances()
        min_inst = int(getattr(args, 'props_min_instances', 1) or 1)
        if placements and min_inst > 1:
            names = [n for n in names if len(placements.get(n) or []) >= min_inst]
        if args.props_limit:
            names = names[:args.props_limit]
        index = scan_packs_multi(roots)
        tex_index = load_tex_index(res_dir) if want_tex else None
        inst_cap = int(getattr(args, 'props_instances', 200) or 0)
        skipped = []
        for i, name in enumerate(names):
            asset = load_asset(roots, index, name)
            if asset is None:
                skipped.append(name + '（资源未找到）')
                continue
            try:
                files, _tc, _tm = export_dmf_files(asset, props_dir, [0], roots, want_tex, tex_index,
                                                   pack_index=index, tex_root=res_dir)
            except Exception:
                files = []
            if not files:
                skipped.append(name + '（格式暂不支持）')
                continue
            items = []
            ents = placements.get(name) or []
            for (pos, mat) in ents[:inst_cap] if inst_cap else ents:
                try:
                    # The instance matrix is Y-up: its X basis vector is
                    # (cos, 0, -sin) because the terrain scene is not converted.
                    # atan2(col0.y, col0.x) always returned 0/180 on flat ground;
                    # -m02 is the correct sine term.
                    yaw = math.degrees(math.atan2(-mat[0][2], mat[0][0]))
                except Exception:
                    yaw = 0.0
                # maplevel gives (X, Z, height_up); the map scene is Y-up, so
                # Blender (x, y, z) = (X, height, Z).
                items.append({'pos': [round(pos[0], 2), round(pos[2], 2), round(pos[1], 2)],
                              'yaw': round(yaw, 2)})
            entry = {'path': files[0], 'collection': '地图物件库'}
            if items:
                entry['instances'] = items
                placed += len(items)
            models.append(entry)
            if (i + 1) % 10 == 0:
                sys.stderr.write('物件 %s/%s…\n' % (i + 1, len(names)))
        sys.stderr.write('物件完成: %s 个模型 / %s 个实例（跳过 %s 个不支持的模型）\n' % (
            len(models), placed, len(skipped)))
    else:
        skipped = []

    blend_path = args.blend or os.path.join(out_dir, level_name + '.blend')
    custom_tex = import_external_textures(getattr(args, 'tex_dir', None), props_dir) if models else 0
    prop_tex, prop_tex_bytes = count_textures(props_dir) if models else (0, 0)
    wthr = _resolve_weather(os.path.abspath(args.cdk), level_name, getattr(args, 'weather', None))
    # The terrain OBJ is imported 1:1 (game X / Y-up / game Z), so map props must
    # stay in the raw Y-up space instead of being rotated to Blender Z-up.
    job = {'blend_out': blend_path, 'terrain_obj': terrain_obj, 'models': models,
           'textures': bool(models) and want_tex, 'scale': MODEL_SCALE, 'y_up': True,
           'weather': wthr, 'title': level_name}
    job_path = os.path.join(out_dir, 'blender_job.json')
    with open(job_path, 'w', encoding='utf-8') as f:
        json.dump(job, f, ensure_ascii=False, indent=2)

    ok, detail, untextured = run_blender(job_path, blend_path, blender, timeout=max(1800, len(models) * 10))
    with open(os.path.join(out_dir, 'weather.json'), 'w', encoding='utf-8') as wf:
        json.dump(wthr, wf, ensure_ascii=False, indent=2)
    emit({'ok': ok, 'level': level, 'blend': blend_path, 'terrain': terrain_obj,
          'terrain_info': tinfo, 'props': len(models), 'instances': placed,
          'skipped': len(skipped), 'skipped_names': skipped[:20],
          'custom_textures': custom_tex,
          'textures': prop_tex, 'texture_bytes': prop_tex_bytes,
          'untextured': bool(untextured),
          'weather': {k: wthr.get(k) for k in ('preset', 'label', 'weatherType', 'enviName', 'source')},
          'blender': blender,
          'log': detail if not ok else '', 'error': None if ok else 'Blender 导出失败'})
    return 0 if ok else 1



def _read_name_file(path):
    items = []
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    items.append(line)
    except Exception as exc:
        sys.stderr.write("读取列表文件失败 %s: %s\n" % (path, exc))
    return items


def _run_self(sub_args, timeout):
    """Run this script as a child process and return its RESULT payload."""
    cmd = [sys.executable, os.path.abspath(__file__)] + list(sub_args)
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "超时（%s 秒）" % timeout
    out = proc.stdout.decode("utf-8", "replace")
    err = proc.stderr.decode("utf-8", "replace")
    for line in reversed(out.splitlines()):
        if line.startswith("RESULT "):
            try:
                return json.loads(line[7:]), None
            except Exception as exc:
                return None, "结果解析失败: %s" % exc
    tail = [l for l in (err or out).strip().splitlines() if l.strip()][-4:]
    return None, ("\n".join(tail) or ("退出码 %s" % proc.returncode))


def cmd_weather(args):
    cdk = os.path.abspath(args.cdk)
    if not os.path.isdir(cdk):
        emit({"ok": False, "error": "CDK 目录不存在: %s" % cdk})
        return 2
    if args.list or not args.level:
        info = wtweather.build_weather(cdk, args.level, args.weather)
        rows = wtweather.list_weather()
        for r in rows:
            sys.stdout.write("%s\t%s\n" % (r["name"], r["label"]))
        info["presets"] = rows
        info["envi_presets"] = sorted(wtweather.envi_presets(cdk).keys())
        if args.level:
            emit({"ok": True, "weather": info})
        else:
            emit({"ok": True, "presets": rows, "envi_presets": sorted(wtweather.envi_presets(cdk).keys())})
        return 0
    info = wtweather.build_weather(cdk, args.level, args.weather)
    if args.out:
        out = os.path.abspath(args.out)
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, "weather.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
        info["json"] = os.path.join(out, "weather.json")
    emit({"ok": True, "weather": info})
    return 0


def cmd_stats(args):
    """Read vehicle / ammunition values from the game's aces.vromfs.bin."""
    cdk = os.path.abspath(args.cdk)
    game_dir = find_game_dir(cdk, getattr(args, 'game_dir', None))
    if not game_dir:
        emit({'ok': False, 'error': '找不到游戏目录（aces.vromfs.bin），请确认游戏目录'})
        return 2
    info = wt_gamedata.build_stats(game_dir, args.asset, kind=getattr(args, 'kind', None),
                                   pack=getattr(args, 'pack', None),
                                   unit_file=getattr(args, 'unit_file', None),
                                   country=getattr(args, 'country', None))
    if not info.get('ok'):
        emit(info)
        return 1
    out = args.out
    if not out:
        cache = os.path.join(cdk, 'cache')
        try:
            os.makedirs(cache, exist_ok=True)
        except Exception:
            cache = os.path.join(tempfile.gettempdir(), 'wt_cdk_cache')
            os.makedirs(cache, exist_ok=True)
        safe = re.sub(r'[^A-Za-z0-9_.-]+', '_', args.asset)
        out = os.path.join(cache, 'stats_%s.json' % safe)
    try:
        with open(out, 'w', encoding='utf-8') as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
    except Exception as exc:
        emit({'ok': False, 'error': '写出数值文件失败: %s' % exc})
        return 1
    sys.stderr.write('游戏数值: %s -> %s\n' % (args.asset, out))
    emit({'ok': True, 'asset': args.asset, 'kind': info.get('kind'), 'unit_file': info.get('unit_file'),
          'out': out, 'vehicle': len(info.get('vehicle') or []), 'weapons': len(info.get('weapons') or []),
          'ammo': len(info.get('ammo') or []), 'missiles': len(info.get('missiles') or []),
          'bombs': len(info.get('bombs') or []), 'armour': len(info.get('armour') or []),
          'loadouts': len(info.get('loadouts') or []), 'stats': info})
    return 0



def cmd_munitions(args):
    """Build / refresh the country-aware munition index."""
    cdk = os.path.abspath(args.cdk)
    game_dir = find_game_dir(cdk, getattr(args, 'game_dir', None))
    if not game_dir:
        emit({'ok': False, 'error': '找不到游戏目录（aces.vromfs.bin），请确认游戏目录'})
        return 2
    cache = args.out or os.path.join(cdk, 'cache', 'munition_index.json')
    cache = os.path.abspath(cache)

    def progress(done, total, stage):
        if stage == 'units' and done == 0:
            sys.stderr.write('扫描单位国家信息…\n')
        elif total:
            sys.stderr.write('\r[%s] %d/%d' % ('单位' if stage == 'country' else '武器', done, total))
            if done == total:
                sys.stderr.write('\n')
            sys.stderr.flush()

    info = wt_gamedata.build_munition_index(game_dir, cache_path=cache,
                                            force=bool(getattr(args, 'force', False)),
                                            progress=progress)
    if not info.get('ok'):
        emit(info)
        return 1
    emit({'ok': True, 'total': info.get('total'), 'counts': info.get('counts'),
          'countries': info.get('countries'), 'out': info.get('cache_path') or cache,
          'cached': bool(info.get('cached')), 'generated': info.get('generated')})
    return 0


def cmd_munition_detail(args):
    """Load the complete detail table for one shell / missile / bomb."""
    cdk = os.path.abspath(args.cdk)
    game_dir = find_game_dir(cdk, getattr(args, 'game_dir', None))
    if not game_dir:
        emit({'ok': False, 'error': '找不到游戏目录（aces.vromfs.bin），请确认游戏目录'})
        return 2
    info = wt_gamedata.build_munition_detail(game_dir, args.name, kind=getattr(args, 'kind', None),
                                             weapon=getattr(args, 'weapon', None))
    if not info.get('ok'):
        emit(info)
        return 1
    out = args.out
    if not out:
        cache = os.path.join(cdk, 'cache')
        try:
            os.makedirs(cache, exist_ok=True)
        except Exception:
            cache = tempfile.gettempdir()
        safe = re.sub(r'[^A-Za-z0-9_.-]+', '_', str(args.name))
        out = os.path.join(cache, 'munition_%s.json' % safe)
    try:
        with open(out, 'w', encoding='utf-8') as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
    except Exception as exc:
        emit({'ok': False, 'error': '写出弹药详情失败: %s' % exc})
        return 1
    emit({'ok': True, 'name': info.get('name'), 'kind': info.get('kind'),
          'weapon_blk': info.get('weapon_blk'), 'out': out, 'stats': info})
    return 0


def cmd_batch(args):
    """Batch export: several models and/or levels in one go."""
    assets = list(getattr(args, "assets", None) or [])
    if getattr(args, "assets_file", None):
        assets += _read_name_file(args.assets_file)
    levels = list(getattr(args, "levels", None) or [])
    if getattr(args, "levels_file", None):
        levels += _read_name_file(args.levels_file)
    game_dir = find_game_dir(args.cdk, getattr(args, 'game_dir', None))
    if getattr(args, "all_levels", False):
        if not game_dir:
            emit({"ok": False, "error": "找不到游戏目录，无法列出全部关卡"})
            return 2
        levels += [os.path.splitext(os.path.basename(p))[0] for p in iter_levels(game_dir)]

    def uniq(seq):
        seen = set()
        out = []
        for v in seq:
            if v and v not in seen:
                seen.add(v)
                out.append(v)
        return out

    assets = uniq(assets)
    levels = uniq(levels)
    if not assets and not levels:
        emit({"ok": False, "error": "没有要导出的项目（--assets / --levels 为空）"})
        return 2

    out_root = os.path.abspath(args.out or os.path.join(
        os.path.dirname(find_res_dir(args.cdk) or args.cdk), "..", "..", "导出批量"))
    os.makedirs(out_root, exist_ok=True)
    jobs = [("model", a) for a in assets] + [("map", l) for l in levels]
    total = len(jobs)
    sys.stderr.write("批量导出 %d 项 -> %s\n" % (total, out_root))

    done = failed = 0
    items = []
    t0 = time.time()
    for i, (kind, name) in enumerate(jobs, 1):
        sys.stderr.write("[%d/%d] %s %s\n" % (i, total, "模型" if kind == "model" else "地图", name))
        sys.stderr.flush()
        if kind == "model":
            item_out = os.path.join(out_root, "模型", name)
            sub = ["blender-model", "--cdk", args.cdk, "--asset", name, "--out", item_out]
            if args.lod is not None:
                sub += ["--lod", str(args.lod)]
            if getattr(args, "no_textures", False):
                sub.append("--no-textures")
            if getattr(args, "weather", None):
                sub += ["--weather", args.weather]
            if getattr(args, "blender", None):
                sub += ["--blender", args.blender]
            if getattr(args, "tex_dir", None):
                sub += ["--tex-dir", args.tex_dir]
            if getattr(args, "complete", False):
                sub.append('--complete')
            res, err = _run_self(sub, 900)
        else:
            item_out = os.path.join(out_root, "地图", name)
            sub = ["blender-map", "--cdk", args.cdk, "--level", name, "--out", item_out,
                   "--props-limit", str(args.props_limit), "--props-instances", str(args.props_instances),
                   "--props-min-instances", str(getattr(args, "props_min_instances", 1))]
            if getattr(args, "no_textures", False):
                sub.append("--no-textures")
            if getattr(args, "weather", None):
                sub += ["--weather", args.weather]
            if getattr(args, "blender", None):
                sub += ["--blender", args.blender]
            if getattr(args, "tex_dir", None):
                sub += ["--tex-dir", args.tex_dir]
            res, err = _run_self(sub, 3600)
        ok = bool(res and res.get("ok"))
        if ok:
            done += 1
        else:
            failed += 1
            if not err and res:
                err = res.get("error") or "导出失败"
        row = {"kind": kind, "name": name, "ok": ok, "out": item_out,
               "blend": (res or {}).get("blend"), "error": err}
        items.append(row)
        sys.stdout.write("ITEM " + json.dumps(row, ensure_ascii=False) + "\n")
        sys.stdout.flush()
        sys.stderr.write("      %s\n" % ("成功 " + str(row.get("blend")) if ok else "失败 " + str(err)))

    emit({"ok": failed == 0, "out": out_root, "total": total, "done": done, "failed": failed,
          "seconds": round(time.time() - t0, 1), "items": items})
    return 0 if failed == 0 else 1


def cmd_levels(args):
    game_dir = find_game_dir(args.cdk, getattr(args, 'game_dir', None))
    if not game_dir:
        emit({'ok': False, 'error': '找不到游戏目录（需 CDK 位于游戏根目录下）'})
        return 2
    levels = iter_levels(game_dir)
    rows = [{'name': os.path.splitext(os.path.basename(p))[0],
             'path': p,
             'size': os.path.getsize(p)} for p in levels]
    for r in rows:
        sys.stdout.write('%s\t%s\n' % (r['name'], r['path']))
    emit({'ok': True, 'game': game_dir, 'count': len(rows), 'levels': rows})
    return 0

def main(argv=None):
    ap = argparse.ArgumentParser(description='War Thunder CDK asset exporter')
    sub = ap.add_subparsers(dest='cmd', required=True)

    p_list = sub.add_parser('list', help='列出资产')
    p_list.add_argument('--cdk', required=True)
    p_list.add_argument('--game-dir', default=None, help='游戏根目录（含 levels/content），可选；CDK 不在游戏目录下时用')
    p_list.add_argument('--search', default='')
    p_list.add_argument('--kind', default=None, help='按类别过滤：飞机/直升机/坦克/舰船/角色/武器/特效/场景物件')
    p_list.add_argument('--country', default=None, help='按国家过滤：德国/苏联/美国/日本/英国/中国/…')
    p_list.add_argument('--limit', type=int, default=0)
    p_list.set_defaults(func=cmd_list)

    p_cat = sub.add_parser('catalog', help='扫描全部资源根并写出资产目录（含类别/国家/类型汉化）')
    p_cat.add_argument('--cdk', required=True)
    p_cat.add_argument('--game-dir', default=None, help='游戏根目录（含 levels/content），可选；CDK 不在游戏目录下时用')
    p_cat.add_argument('--out', default=None, help='目录 JSON 输出路径（默认 <CDK>/cache/asset_catalog.json）')
    p_cat.set_defaults(func=cmd_catalog)

    p_info = sub.add_parser('info', help='查看资产信息')
    p_info.add_argument('--cdk', required=True)
    p_info.add_argument('--game-dir', default=None, help='游戏根目录（含 levels/content），可选；CDK 不在游戏目录下时用')
    p_info.add_argument('--asset', required=True)
    p_info.set_defaults(func=cmd_info)

    p_exp = sub.add_parser('export', help='导出模型为 OBJ')
    p_exp.add_argument('--cdk', required=True)
    p_exp.add_argument('--game-dir', default=None, help='游戏根目录（含 levels/content），可选；CDK 不在游戏目录下时用')
    p_exp.add_argument('--asset', required=True)
    p_exp.add_argument('--lod', type=int, default=None)
    p_exp.add_argument('--out', default=None)
    p_exp.add_argument('--textures', action='store_true', help='同时导出贴图（较慢）')
    p_exp.set_defaults(func=cmd_export)

    p_bmodel = sub.add_parser('blender-model', help='导出模型为 Blender 素材')
    p_bmodel.add_argument('--cdk', required=True)
    p_bmodel.add_argument('--game-dir', default=None, help='游戏根目录（含 levels/content），可选；CDK 不在游戏目录下时用')
    p_bmodel.add_argument('--asset', required=True)
    p_bmodel.add_argument('--lod', type=int, default=None)
    p_bmodel.add_argument('--out', default=None)
    p_bmodel.add_argument('--blend', default=None)
    p_bmodel.add_argument('--blender', default=None)
    p_bmodel.add_argument('--no-textures', action='store_true', help='不导出贴图')
    p_bmodel.add_argument('--weather', default=None, help='天气预设（clear/rain/snow/night/...）或 auto')
    p_bmodel.add_argument('--tex-dir', default=None, help='外部贴图目录（覆盖/补齐游戏贴图）')
    p_bmodel.add_argument('--complete', action='store_true', help='同时合并内构 X-Ray 与骨骼，导出含内构的完全体')
    p_bmodel.add_argument('--ue5', action='store_true', help='额外导出 FBX 并导入 UE5（需要 UnrealEditor-Cmd.exe）')
    p_bmodel.add_argument('--ue-root', default=None, help='UE5 安装根目录（默认 D:/ue5）')
    p_bmodel.add_argument('--ue-editor', default=None, help='UnrealEditor-Cmd.exe 完整路径（可选）')
    p_bmodel.add_argument('--ue-project', default=None, help='目标 UE5 工程 .uproject（不存在会自动创建）')
    p_bmodel.add_argument('--ue-target', default=None, help='UE5 内容目录，默认 /Game/WarThunder/<资产名>')
    p_bmodel.add_argument('--ue-level', default='auto', help='导入后生成的关卡（auto=按资产名；none=不建关卡）')
    p_bmodel.set_defaults(func=cmd_blender_model)

    p_bmap = sub.add_parser('blender-map', help='导出地图（地形+物件库）为 Blender 素材')
    p_bmap.add_argument('--cdk', required=True)
    p_bmap.add_argument('--game-dir', default=None, help='游戏根目录（含 levels/content），可选；CDK 不在游戏目录下时用')
    p_bmap.add_argument('--level', required=True)
    p_bmap.add_argument('--out', default=None)
    p_bmap.add_argument('--blend', default=None)
    p_bmap.add_argument('--blender', default=None)
    p_bmap.add_argument('--no-props', action='store_true')
    p_bmap.add_argument('--props-limit', type=int, default=0,
                        help='最多导出多少种物件模型（0=全部，按实例数排序）')
    p_bmap.add_argument('--props-instances', type=int, default=200,
                        help='每种物件最多放置多少个实例（0=不限）')
    p_bmap.add_argument('--props-min-instances', type=int, default=1,
                        help='只导出至少出现 N 次的物件类型（默认 1）')
    p_bmap.add_argument('--no-textures', action='store_true', help='不导出物件贴图')
    p_bmap.add_argument('--weather', default=None, help='天气预设（clear/rain/snow/night/...）；auto=从关卡配置检测')
    p_bmap.add_argument('--tex-dir', default=None, help='外部贴图目录（覆盖/补齐游戏贴图）')
    p_bmap.set_defaults(func=cmd_blender_map)


    p_weather = sub.add_parser('weather', help='解析战雷天气系统（预设 + 关卡检测）')
    p_weather.add_argument('--cdk', required=True)
    p_weather.add_argument('--game-dir', default=None, help='游戏根目录（含 levels/content），可选；CDK 不在游戏目录下时用')
    p_weather.add_argument('--level', default=None, help='关卡名（读取 CDK 文本关卡配置）')
    p_weather.add_argument('--weather', default=None, help='强制天气预设名')
    p_weather.add_argument('--list', action='store_true', help='列出全部天气预设')
    p_weather.add_argument('--out', default=None, help='写出 weather.json 的目录')
    p_weather.set_defaults(func=cmd_weather)

    p_stats = sub.add_parser('stats', help='查看载具与弹药的游戏包内数值')
    p_stats.add_argument('--cdk', required=True)
    p_stats.add_argument('--game-dir', default=None, help='游戏根目录（含 aces.vromfs.bin）')
    p_stats.add_argument('--asset', required=True)
    p_stats.add_argument('--kind', default=None, help='类别：飞机/直升机/坦克/舰船')
    p_stats.add_argument('--pack', default=None, help='资产所在包（用于区分同名单位）')
    p_stats.add_argument('--country', default=None, help='资产国家（用于区分同名单位，如 美国/德国）')
    p_stats.add_argument('--unit-file', default=None, help='直接指定 aces 内的单位 BLK 路径')
    p_stats.add_argument('--out', default=None, help='JSON 输出路径（默认 <CDK>/cache/stats_<asset>.json）')
    p_stats.set_defaults(func=cmd_stats)


    p_mun = sub.add_parser('munitions', help='建立/刷新弹药与导弹索引（按国家/名字查询）')
    p_mun.add_argument('--cdk', required=True)
    p_mun.add_argument('--game-dir', default=None, help='游戏根目录（含 aces.vromfs.bin）')
    p_mun.add_argument('--force', action='store_true', help='强制重建（默认复用缓存）')
    p_mun.add_argument('--out', default=None, help='索引 JSON 输出路径（默认 <CDK>/cache/munition_index.json）')
    p_mun.set_defaults(func=cmd_munitions)

    p_mdet = sub.add_parser('munition-detail', help='查看单个弹药/导弹的完整字段')
    p_mdet.add_argument('--cdk', required=True)
    p_mdet.add_argument('--game-dir', default=None, help='游戏根目录（含 aces.vromfs.bin）')
    p_mdet.add_argument('--name', required=True, help='弹药名（如 120mm_dm43 / us_aim_120d）')
    p_mdet.add_argument('--kind', default=None, help='炮弹/导弹/炸弹')
    p_mdet.add_argument('--weapon', default=None, help='武器 BLK 路径（索引中保存的 weapon_blk）')
    p_mdet.add_argument('--out', default=None, help='JSON 输出路径')
    p_mdet.set_defaults(func=cmd_munition_detail)

    p_batch = sub.add_parser('batch', help='批量导出：多个模型/地图')
    p_batch.add_argument('--cdk', required=True)
    p_batch.add_argument('--game-dir', default=None, help='游戏根目录（含 levels/content），可选；CDK 不在游戏目录下时用')
    p_batch.add_argument('--assets', nargs='*', default=[], help='模型资产名（空格分隔）')
    p_batch.add_argument('--assets-file', default=None, help='模型名列表文件（每行一个）')
    p_batch.add_argument('--levels', nargs='*', default=[], help='关卡名（如 avg_normandy，可带 .bin）')
    p_batch.add_argument('--levels-file', default=None, help='关卡名列表文件（每行一个）')
    p_batch.add_argument('--all-levels', action='store_true', help='导出全部关卡（较慢）')
    p_batch.add_argument('--out', default=None)
    p_batch.add_argument('--lod', type=int, default=None)
    p_batch.add_argument('--props-limit', type=int, default=0)
    p_batch.add_argument('--props-instances', type=int, default=200)
    p_batch.add_argument('--props-min-instances', type=int, default=1)
    p_batch.add_argument('--no-textures', action='store_true')
    p_batch.add_argument('--blender', default=None)
    p_batch.add_argument('--weather', default=None)
    p_batch.add_argument('--tex-dir', default=None)
    p_batch.add_argument('--complete', action='store_true', help='模型导出为含内构的完全体')
    p_batch.set_defaults(func=cmd_batch)

    p_levels = sub.add_parser('levels', help='列出游戏关卡')
    p_levels.add_argument('--cdk', required=True)
    p_levels.add_argument('--game-dir', default=None, help='游戏根目录（含 levels/content），可选；CDK 不在游戏目录下时用')
    p_levels.set_defaults(func=cmd_levels)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())