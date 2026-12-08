# -*- coding: utf-8 -*-
"""Read War Thunder vehicle and ammunition data from aces.vromfs.bin.

The game values live in BLK files inside aces.vromfs.bin.  We use the vendored
WtFileUtils package (MIT, https://github.com/LivingTheDagor/WtFileUtils) to
unpack the VROMFS, then walk the same files the game itself loads:

  gamedata/units/tankmodels/*.blk        ground vehicles
  gamedata/units/ships/*.blk             ships
  gamedata/flightmodels/*.blk            aircraft / helicopters
  gamedata/weapons/.../*.blk             weapon + bullet parameters

Results are plain dicts so both the CLI and the WinForms GUI can display them.
"""
import itertools
import json
import math
import os
import re
import sys
import time

if not hasattr(itertools, 'batched'):
    def _batched(iterable, n):
        it = iter(iterable)
        while True:
            chunk = tuple(itertools.islice(it, n))
            if not chunk:
                return
            yield chunk
    itertools.batched = _batched

_HERE = os.path.dirname(os.path.abspath(__file__))
_THIRD = os.path.join(_HERE, 'third_party')
if _THIRD not in sys.path:
    sys.path.insert(0, _THIRD)

try:
    from WtFileUtils.vromfs.VROMFs import VROMFs
except Exception:  # pragma: no cover - reported by callers
    VROMFs = None


_DEFAULT_UNIT_DIRS = [
    'gamedata/units/tankmodels',
    'gamedata/units/ships',
    'gamedata/units/structures',
    'gamedata/units/air_defence',
    'gamedata/units/wheeled_vehicles',
    'gamedata/units/tracked_vehicles',
    'gamedata/units/humans',
]


_COUNTRY_TOKENS = (
    'france', 'french', 'italy', 'italian', 'usa', 'us', 'germany', 'german',
    'britain', 'british', 'uk', 'ussr', 'soviet', 'russia', 'japan', 'japanese',
    'china', 'chinese', 'sweden', 'swedish', 'israel', 'israeli',
)

# A few assets use a different country word than the unit BLK
# (e.g. samp_t_france_fcs vs fr_samp_t_fcs).  Buk-M1 only ships as a
# static model in the current build, while its M3 family has full unit data,
# so the family alias lets the value viewer still show Buk data.
_ASSET_UNIT_ALIASES = {
    'samp_t_france_fcs': 'fr_samp_t_fcs',
    'samp_t_france_launcher': 'fr_samp_t_launcher',
    'samp_t_france': 'fr_samp_t_launcher',
    'buk_m1': 'ussr_buk_m3_launcher',
    'ussr_buk_m1': 'ussr_buk_m3_launcher',
    'buk': 'ussr_buk_m3_launcher',
    'buk_m3': 'ussr_buk_m3_launcher',
    'buk_m3_fcs': 'ussr_buk_m3_fcs',
    'buk_m3_launcher': 'ussr_buk_m3_launcher',
}


def _asset_unit_aliases(asset):
    low = str(asset or '').strip().lower()
    out = []
    if low in _ASSET_UNIT_ALIASES:
        out.append(_ASSET_UNIT_ALIASES[low])
    # Generic: drop a country word embedded in the asset name
    # (samp_t_france_fcs -> samp_t_fcs).  Only add it when it changes the name;
    # the normal package-prefix lookup still runs first for exact matches.
    parts = low.split('_')
    stripped = [p for p in parts if p not in _COUNTRY_TOKENS]
    cand = '_'.join(stripped)
    if cand and cand != low and cand not in out:
        out.append(cand)
    return out


def _norm_name(s):
    return re.sub(r'[^a-z0-9]+', '', str(s or '').lower())


# Package names and unit BLKs do not always use the same country token:
# tanks/usa_m1a2_sep3.grp -> us_m1a2_sep3_abrams.blk,
# tanks/se_cv_90105_tml.grp -> sw_cv_90105_tml.blk, ...
_COUNTRY_PREFIX_ALIASES = {
    'usa': 'us', 'us': 'us', 'unitedstates': 'us',
    'germ': 'germ', 'ger': 'germ', 'germany': 'germ', 'german': 'germ',
    'ussr': 'ussr', 'su': 'ussr', 'soviet': 'ussr', 'russia': 'ussr',
    'jp': 'jp', 'jap': 'jp', 'japan': 'jp', 'japanese': 'jp',
    'uk': 'uk', 'gb': 'uk', 'britain': 'uk', 'british': 'uk',
    'cn': 'cn', 'chn': 'cn', 'china': 'cn', 'chinese': 'cn',
    'fr': 'fr', 'fra': 'fr', 'france': 'fr', 'french': 'fr',
    'it': 'it', 'ita': 'it', 'italy': 'it', 'italian': 'it',
    'sw': 'sw', 'se': 'sw', 'swe': 'sw', 'sweden': 'sw', 'swedish': 'sw',
    'il': 'il', 'is': 'il', 'isr': 'il', 'israel': 'il', 'israeli': 'il',
    'pol': 'pol', 'poland': 'pol', 'cz': 'cz', 'czech': 'cz',
    'hu': 'hu', 'hungary': 'hu', 'ro': 'ro', 'romania': 'ro',
}

_COUNTRY_CN_TOKENS = {
    '美国': ('us', 'usa'), '苏联': ('ussr', 'su'), '俄罗斯': ('ussr', 'su'),
    '德国': ('germ', 'ger'), '日本': ('jp', 'jap'), '英国': ('uk', 'gb'),
    '中国': ('cn', 'chn'), '法国': ('fr', 'fra'), '意大利': ('it', 'ita'),
    '瑞典': ('sw', 'se'), '以色列': ('il', 'isr'), '波兰': ('pol',),
    '捷克斯洛伐克': ('cz',), '匈牙利': ('hu',), '罗马尼亚': ('ro',),
}


def _country_prefix_tokens(country=None):
    out = []
    for tok in (_COUNTRY_CN_TOKENS.get(str(country or '').strip()) or ()):
        if tok not in out:
            out.append(tok)
    return out


def _pack_unit_prefix(pack, asset_candidates):
    """Return the country-ish prefix of a .grp name for a given asset."""
    if not pack:
        return ''
    base = os.path.basename(str(pack).replace(chr(92), '/'))
    stem = os.path.splitext(base)[0].lower()
    for cand in asset_candidates:
        c = str(cand or '').lower()
        if c and stem.endswith('_' + c):
            return stem[:-len(c)]
    return ''


def _prefix_variants(prefix, country_tokens):
    out = []
    raw = str(prefix or '').lower().strip('_')
    first = raw.split('_')[0] if raw else ''
    for p in (raw, _COUNTRY_PREFIX_ALIASES.get(first, first)):
        if p and p not in out:
            out.append(p)
    for c in country_tokens:
        if c and c not in out:
            out.append(c)
    return out


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


def _fmt(v, digits=1):
    if v is None:
        return ''
    if isinstance(v, float):
        if digits <= 0:
            return '{:,.0f}'.format(v)
        if abs(v) >= 10000 and abs(v - round(v)) < 0.01:
            return '{:,.0f}'.format(v)
        return ('{:.' + str(digits) + 'f}').format(v).rstrip('0').rstrip('.')
    return str(v)


def _fmt_kg_as_t(v):
    """Format kilograms as tonnes, rounding half-up to one decimal."""
    if v is None:
        return ''
    return _fmt(int(v / 100.0 + 0.5) / 10.0, 1)


class GameData(object):
    def __init__(self, game_dir):
        self.game_dir = os.path.abspath(game_dir)
        self.vromfs_path = self._find_vromfs()
        self.vfs = None
        self._names = []
        self._lower = {}
        self._cache = {}
        self._weapon_files = []
        self._weapon_base = {}
        self._loaded = False
        self.error = None

    def _find_vromfs(self):
        cands = [
            os.path.join(self.game_dir, 'aces.vromfs.bin'),
            os.path.join(os.path.dirname(self.game_dir), 'aces.vromfs.bin'),
            os.path.join(self.game_dir, 'cache', 'aces.vromfs.bin'),
        ]
        try:
            for n in os.listdir(self.game_dir):
                if n.lower() == 'aces.vromfs.bin':
                    cands.append(os.path.join(self.game_dir, n))
        except Exception:
            pass
        for p in cands:
            if p and os.path.isfile(p):
                return p
        # game dir may be the CDK folder: walk up a few levels
        cur = self.game_dir
        for _ in range(4):
            cur = os.path.dirname(cur)
            p = os.path.join(cur, 'aces.vromfs.bin')
            if os.path.isfile(p):
                return p
        return None

    def load(self):
        if self._loaded:
            return self.error is None
        self._loaded = True
        if VROMFs is None:
            self.error = '缺少 WtFileUtils 组件（exporter/third_party/WtFileUtils）'
            return False
        if not self.vromfs_path:
            self.error = '未找到 aces.vromfs.bin：请确认游戏目录/Game folder'
            return False
        try:
            self.vfs = VROMFs(self.vromfs_path)
            files = self.vfs.get_files()
            for f in files:
                tn = f.true_name
                name = '/'.join(tn) if isinstance(tn, (list, tuple)) else str(tn)
                self._names.append(name)
                self._lower[name.lower()] = f
                low = name.lower()
                if low.startswith('gamedata/weapons/') and low.endswith('.blk'):
                    self._weapon_files.append(name)
                    self._weapon_base[os.path.basename(low)] = name
        except Exception as exc:
            self.error = '解析 aces.vromfs.bin 失败: %s' % exc
            return False
        return True

    def exists(self, path):
        return path.lower() in self._lower

    def get_root(self, path):
        if not path:
            return None
        key = path.lower()
        if key in self._cache:
            return self._cache[key]
        f = self._lower.get(key)
        if f is None:
            self._cache[key] = None
            return None
        try:
            data = f.get_data()
        except Exception:
            self._cache[key] = None
            return None
        root = data.get('root') if isinstance(data, dict) else None
        self._cache[key] = root
        return root

    def resolve_weapon(self, name):
        """Resolve a loadout preset name (e.g. aim_9m_wingtip_default) to a weapon BLK."""
        if not name:
            return None
        key = str(name).strip().lower()
        if key in self._weapon_base:
            return self._weapon_base[key]
        for n in self._weapon_files:
            if n.lower().endswith('/' + key + '.blk') or n.lower().endswith('_' + key + '.blk'):
                return n
        base = key
        for suffix in ('_wingtip_default', '_wingtip', '_common', '_default', '_left', '_right', '_inner', '_outer'):
            if base.endswith(suffix):
                base = base[:-len(suffix)]
                break
        if base and base != key:
            hits = [n for n in self._weapon_files if base in os.path.basename(n).lower()]
            if hits:
                hits.sort(key=lambda x: (len(os.path.basename(x)), len(x)))
                return hits[0]
        hits = [n for n in self._weapon_files if key in os.path.basename(n).lower()]
        if hits:
            hits.sort(key=lambda x: (len(os.path.basename(x)), len(x)))
            return hits[0]
        return None

    def find_unit_file(self, asset, kind=None, pack=None, country=None):
        asset = (asset or '').strip()
        if not asset:
            return None
        low = asset.lower()
        candidates = [low]
        for suffix in ('_cockpit', '_char', '_skeleton', '_dmg', '_collision', '_animtree',
                       '_anim', '_fastphys', '_xray', '_dm_skeleton', '_mod'):
            if low.endswith(suffix) and len(low) > len(suffix):
                candidates.append(low[:-len(suffix)])
        # Country/variant aliases (samp_t_france_fcs -> fr_samp_t_fcs,
        # buk_m1 -> ussr_buk_m3_launcher, ...).
        for alias in _asset_unit_aliases(low):
            if alias not in candidates:
                candidates.append(alias)
        # keep order, drop duplicates
        seen_c = set()
        candidates = [c for c in candidates if not (c in seen_c or seen_c.add(c))]
        dirs = []
        if kind == '飞机' or kind == '直升机':
            dirs = ['gamedata/flightmodels']
        elif kind == '坦克':
            dirs = ['gamedata/units/tankmodels', 'gamedata/units/tracked_vehicles',
                    'gamedata/units/wheeled_vehicles']
        elif kind == '舰船':
            dirs = ['gamedata/units/ships']
        else:
            dirs = _DEFAULT_UNIT_DIRS + ['gamedata/flightmodels']

        country_tokens = _country_prefix_tokens(country)
        pack_prefix = _pack_unit_prefix(pack, candidates)
        prefix_vars = _prefix_variants(pack_prefix, country_tokens)

        # Exact stem first (also map _cockpit/_char/_dmg/_xray helper assets).
        for d in dirs:
            for cand in candidates:
                p = d + '/' + cand + '.blk'
                if p in self._lower:
                    return p
                # package prefix (with usa -> us / se -> sw aliases)
                for pre in prefix_vars:
                    p = d + '/' + (pre + '_' + cand).lower() + '.blk'
                    if p in self._lower:
                        return p

        # Fuzzy scan: the unit BLK often has an extra suffix
        # (m1a2_sep3 -> us_m1a2_sep3_abrams, caterpillar_d7 -> us_bulldozer_...).
        dir_prefixes = tuple(d + '/' for d in dirs)
        hits = []
        seen_hits = set()
        pack_norm = _norm_name(pack_prefix)
        country_norms = [_norm_name(t) for t in country_tokens]
        prefix_norms = [_norm_name(p) for p in prefix_vars]
        for cand in candidates:
            nc = _norm_name(cand)
            if not nc:
                continue
            for n in self._names:
                nl = n.lower()
                if not nl.startswith(dir_prefixes) or not nl.endswith('.blk'):
                    continue
                base = os.path.basename(nl)
                nb = _norm_name(os.path.splitext(base)[0])
                if nc not in nb:
                    continue
                key = n.lower()
                if key in seen_hits:
                    continue
                seen_hits.add(key)
                score = len(n)
                if nb == nc:
                    score -= 12000
                if pack_norm and nb.startswith(pack_norm + nc):
                    score -= 8000
                for tn in country_norms:
                    if tn and nb.startswith(tn + nc):
                        score -= 7000
                        break
                    # Same country prefix but a different display/model name
                    # (e100 -> germ_pzkpfw_e_100).
                    if tn and nb.startswith(tn):
                        score -= 3000
                        break
                for pn in prefix_norms:
                    if pn and nb == pn + nc:
                        score -= 9000
                        break
                    if pn and nb.startswith(pn + nc):
                        score -= 8000
                        break
                if base.startswith(('dummy_', 'template_', 'test_')):
                    score += 9000
                if '_dmg' in base or '_xray' in base:
                    score += 5000
                low_asset = low
                if '_fcs' in base and '_fcs' not in low_asset:
                    score += 1000
                if '_launcher' in base and '_fcs' not in low_asset:
                    score -= 200
                hits.append((score, n))
        if hits:
            hits.sort(key=lambda x: (x[0], len(x[1])))
            return hits[0][1]

        # Token fallback: some assets reorder the unit name
        # (94_km_zis_12_1945 -> ussr_zis_12_94km_1945).
        for cand in candidates:
            ctokens = [t for t in re.split(r'[^a-z0-9]+', cand.lower()) if len(t) >= 2]
            if len(ctokens) < 2:
                continue
            for n in self._names:
                nl = n.lower()
                if not nl.startswith(dir_prefixes) or not nl.endswith('.blk'):
                    continue
                base = os.path.basename(nl)
                nb = _norm_name(os.path.splitext(base)[0])
                if not all(t in nb for t in ctokens):
                    continue
                score = len(n) + 5000
                for tn in country_norms:
                    if tn and nb.startswith(tn):
                        score -= 3000
                        break
                for pn in prefix_norms:
                    if pn and nb.startswith(pn):
                        score -= 2000
                        break
                if base.startswith(('dummy_', 'template_', 'test_')):
                    score += 9000
                if '_dmg' in base or '_xray' in base:
                    score += 5000
                hits.append((score, n))
        if hits:
            hits.sort(key=lambda x: (x[0], len(x[1])))
            return hits[0][1]
        return None


def _weapon_list_from_root(root):
    out = []
    if not isinstance(root, dict):
        return out
    cw = root.get('commonWeapons')
    if isinstance(cw, dict):
        w = cw.get('Weapon')
        if isinstance(w, list):
            out.extend([x for x in w if isinstance(x, dict)])
        elif isinstance(w, dict):
            out.append(w)
    return out


def _find_named_dicts(node, key, depth=0):
    """Collect dict values stored under *key* (e.g. rocket / bomb), nested too."""
    out = []
    if depth > 3:
        return out
    if isinstance(node, dict):
        v = node.get(key)
        if isinstance(v, dict):
            out.append(v)
        for k, val in node.items():
            if k == key:
                continue
            if isinstance(val, dict):
                out.extend(_find_named_dicts(val, key, depth + 1))
    elif isinstance(node, list):
        for v in node[:64]:
            out.extend(_find_named_dicts(v, key, depth + 1))
    return out


_RICOCHET_CACHE = {}
_SHATTER_CACHE = {}
_PROX_CACHE = {}


def _probability_points(table):
    """Return sorted [(angle_deg, probability)] from a ricochet table."""
    pts = []
    if not isinstance(table, dict):
        return pts
    for k, v in table.items():
        if not re.match(r'ricochetProbability\d+deg', str(k)):
            continue
        if isinstance(v, list) and len(v) >= 2:
            ang = _num(v[0])
            prob = _num(v[1])
            if ang is not None and prob is not None:
                pts.append((ang, prob))
    pts.sort()
    return pts


def _prob_at(pts, target):
    """Angle at which the table reaches target probability (interpolated)."""
    if not pts:
        return None
    for (a1, p1), (a2, p2) in zip(pts, pts[1:]):
        if (p1 - target) * (p2 - target) <= 0 and abs(p2 - p1) > 1e-6:
            return a1 + (a2 - a1) * (target - p1) / (p2 - p1)
    best = min(pts, key=lambda x: abs(x[1] - target))
    return best[0] if abs(best[1] - target) <= 0.05 else None


def _ricochet_info(gd, preset):
    """Parse a ricochet preset into tables plus a short summary."""
    if not preset:
        return None
    if preset in _RICOCHET_CACHE:
        return _RICOCHET_CACHE[preset]
    info = None
    root = gd.get_root('gamedata/damage_model/ricochet.blk')
    data = root.get(preset) if isinstance(root, dict) else None
    if isinstance(data, dict):
        tables = []
        base = _probability_points(data)
        if base:
            tables.append({'key': 'default', 'label': '默认', 'ca': None, 'points': base})
        for k, v in data.items():
            if not (isinstance(k, str) and k.startswith('t')):
                continue
            pts = _probability_points(v)
            if not pts:
                continue
            ca = _num(v.get('caliberToArmor'))
            tables.append({'key': k, 'label': ('C/A ' + _fmt(ca, 2)) if ca is not None else k,
                           'ca': ca, 'points': pts})
        for t in tables:
            pts = t['points']
            t['zero'] = _prob_at(pts, 0.0)
            t['half'] = _prob_at(pts, 0.5)
            t['points_text'] = ' / '.join('%s°:%s%%' % (_fmt(a, 0), _fmt(p * 100.0, 0)) for a, p in pts)
        zeros = [t['zero'] for t in tables if t.get('zero') is not None]
        halves = [t['half'] for t in tables if t.get('half') is not None]
        if zeros:
            if len(zeros) == 1:
                txt = '0%% @ %s°' % _fmt(zeros[0], 1)
            elif abs(min(zeros) - max(zeros)) < 0.05:
                txt = '0%% @ %s°（%d 档）' % (_fmt(zeros[0], 1), len(zeros))
            else:
                txt = '0%% %s–%s°（%d 档）' % (_fmt(min(zeros), 1), _fmt(max(zeros), 1), len(zeros))
            if halves:
                if len(halves) == 1 or abs(min(halves) - max(halves)) < 0.05:
                    txt += ' · 50%% @ %s°' % _fmt(halves[0], 1)
                else:
                    txt += ' · 50%% %s–%s°' % (_fmt(min(halves), 1), _fmt(max(halves), 1))
            info = {'preset': preset, 'tables': tables, 'text': txt}
    _RICOCHET_CACHE[preset] = info
    return info


def _shatter_info(gd, preset):
    """Parse a secondary-shatter preset into section rows plus a summary."""
    if not preset:
        return None
    if preset in _SHATTER_CACHE:
        return _SHATTER_CACHE[preset]
    info = None
    root = gd.get_root('gamedata/damage_model/secondary_shatter_presets.blk')
    data = root.get(preset) if isinstance(root, dict) else None
    if isinstance(data, dict):
        sections = []
        for sn in sorted([k for k in data.keys() if str(k).startswith('section')],
                         key=lambda x: int(re.sub(r'\D', '', str(x)) or 0)):
            sec = data.get(sn)
            sh = sec.get('shatter') if isinstance(sec, dict) else None
            if not isinstance(sh, dict):
                continue
            row = {
                'name': str(sn),
                'angles': sec.get('angles') if isinstance(sec, dict) else None,
                'count': _num(sh.get('count')),
                'penetration': sh.get('penetration') if isinstance(sh.get('penetration'), list) else None,
                'damage': sh.get('damage') if isinstance(sh.get('damage'), list) else None,
                'distance_m': _num(sh.get('distance')),
                'size_m': _num(sh.get('size')),
                'fire_chance': _num(sh.get('onHitChanceMultFire')),
            }
            sections.append(row)
        if sections:
            parts = []
            for i, s in enumerate(sections):
                pen = s['penetration'] or []
                dmg = s['damage'] or []
                bits = ['S%d' % i, (('%s片' % _fmt(s['count'], 0)) if s.get('count') is not None else '片数未知')]
                if pen:
                    bits.append('穿%s→%s' % (_fmt(pen[0], 0), _fmt(pen[1], 0) if len(pen) > 1 else '?'))
                if dmg:
                    bits.append('伤%s→%s' % (_fmt(dmg[0], 0), _fmt(dmg[1], 0) if len(dmg) > 1 else '?'))
                parts.append(' '.join(bits))
            info = {'preset': preset, 'sections': sections, 'text': '二次破片 ' + ' · '.join(parts)}
    _SHATTER_CACHE[preset] = info
    return info


def _truthy(v):
    if isinstance(v, bool):
        return v
    if v is None:
        return False
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, str):
        return v.lower() not in ('', 'false', 'none', '0')
    if isinstance(v, (list, dict)):
        return bool(v)
    return False


_BULLET_TYPE_CN = {
    'ap': '穿甲弹',
    'ap_ball': '穿甲弹',
    't_ball': '曳光弹',
    'he': '高爆弹',
    'he_frag': '高爆榴弹',
    'he_frag_tank': '高爆榴弹',
    'he_frag_dist_fuse': '高爆距离/时间引信弹',
    'he_frag_radio_fuse': '高爆无线电近炸弹',
    'he_frag_fs_tank': '高爆尾翼稳定弹',
    'heat': '破甲弹',
    'heat_fs': '尾翼稳定破甲弹',
    'heat_fs_tank': '尾翼稳定破甲弹',
    'hesh_tank': '碎甲弹 (HESH)',
    'sapcbc_tank': '半穿甲风帽被帽弹 (SAPCBC)',
    'apds': '脱壳穿甲弹',
    'apds_fs': '尾翼稳定脱壳穿甲弹',
    'apds_fs_long': '长杆尾翼稳定脱壳穿甲弹',
    'atgm_tank': '反坦克导弹',
    'atgm_tandem_tank': '串联战斗部反坦克导弹',
    'smoke_tank': '烟雾弹',
    'he_frag_dist_fuse': '高爆距离/时间引信弹',
    'he_frag_radio_fuse': '高爆无线电近炸弹',
    'he_frag_fs_tank': '高爆尾翼稳定弹',
    'heat_fs_long': '尾翼稳定破甲弹',
}


def _bullet_type_cn(t):
    t = str(t or '')
    if t in _BULLET_TYPE_CN:
        return _BULLET_TYPE_CN[t]
    low = t.lower()
    for key in sorted(_BULLET_TYPE_CN.keys(), key=len, reverse=True):
        if low.startswith(key):
            return _BULLET_TYPE_CN[key]
    if 'heat' in low:
        return '破甲弹'
    if 'hesh' in low:
        return '碎甲弹'
    if 'apds' in low or 'apfsds' in low:
        return '脱壳穿甲弹'
    if 'ap' in low:
        return '穿甲弹'
    if 'he' in low:
        return '高爆弹'
    return t


def _armorpower_rows(b):
    ap = b.get('armorpower')
    if not isinstance(ap, dict):
        return []
    rows = []
    for k, v in ap.items():
        m = re.match(r'ArmorPower(\d+)m', str(k))
        if m and isinstance(v, list) and v:
            mm = _num(v[0])
            dist = _num(v[1])
            if mm is not None:
                rows.append({'distance_m': dist if dist is not None else float(m.group(1)),
                             'armor_mm': mm})
    rows.sort(key=lambda x: x['distance_m'])
    return rows


def _proximity_fuse_info(b):
    pf = b.get('proximityFuse')
    has = _truthy(b.get('hasProximityFuse')) or isinstance(pf, dict)
    if not has:
        return None
    out = {'present': True, 'radius_m': None, 'arm_distance_m': None,
           'detect_air': False, 'detect_ground': False, 'detect_shells': False,
           'shell_caliber_range_mm': None, 'text': '无线电近炸引信'}
    if isinstance(pf, dict):
        out['radius_m'] = _num(pf.get('radius'))
        out['arm_distance_m'] = _num(pf.get('armDistance'))
        out['detect_air'] = _truthy(pf.get('detectAirUnits'))
        out['detect_ground'] = _truthy(pf.get('detectGroundUnits')) or _truthy(pf.get('detectGround'))
        out['detect_shells'] = _truthy(pf.get('detectShells'))
        cr = pf.get('shellCaliberRange')
        if isinstance(cr, list) and len(cr) >= 2:
            out['shell_caliber_range_mm'] = [_fmt((_num(cr[0]) or 0.0) * 1000.0, 0),
                                             _fmt((_num(cr[1]) or 0.0) * 1000.0, 0)]
        bits = []
        if out['radius_m'] is not None:
            bits.append('起爆半径 %s m' % _fmt(out['radius_m'], 1))
        if out['arm_distance_m'] is not None:
            bits.append('解锁距离 %s m' % _fmt(out['arm_distance_m'], 0))
        if out['detect_air']:
            bits.append('对空')
        if out['detect_ground']:
            bits.append('对地')
        if out['detect_shells']:
            bits.append('反弹药')
        if bits:
            out['text'] = '无线电近炸引信（' + '，'.join(bits) + '）'
    return out


def _fuse_info(b, prox):
    flags = []
    if _truthy(b.get('canChangeFuseMode')):
        flags.append('可编程/可切换模式')
    if _truthy(b.get('explosionInAir')):
        flags.append('空爆')
    if _truthy(b.get('distanceFuse')):
        flags.append('距离引信')
    if prox:
        flags.append(prox.get('text') or '无线电近炸引信')
    t_err = _num(b.get('timeFuseDistanceError'))
    if t_err is not None and t_err > 0.001:
        flags.append('时间引信（误差 ±%s m）' % _fmt(t_err, 1))
    if _num(b.get('fuseDelayDist')) is not None:
        flags.append('延迟 %s m' % _fmt(_num(b.get('fuseDelayDist')), 2))
    if _truthy(b.get('fuseOnWater')):
        flags.append('可水面起爆')
    special = _truthy(b.get('canChangeFuseMode')) or _truthy(b.get('explosionInAir')) or _truthy(b.get('distanceFuse')) or prox is not None or (t_err is not None and t_err > 0.001)
    if not special:
        flags.insert(0, '触发引信')
    if not flags:
        flags.append('触发引信')
    return {'text': ' + '.join(flags), 'can_change': _truthy(b.get('canChangeFuseMode')),
            'airburst': _truthy(b.get('explosionInAir')),
            'distance': _truthy(b.get('distanceFuse')),
            'time_error_m': t_err,
            'delay_m': _num(b.get('fuseDelayDist')),
            'on_water': _truthy(b.get('fuseOnWater'))}


def _penetration_mode(b, armor_rows):
    low = str(b.get('bulletType') or '').lower()
    if 'atgm' in low:
        return '反坦克导弹（化学能/串联战斗部）'
    if 'hesh' in low:
        return '碎甲 (HESH)'
    if 'heat' in low or isinstance(b.get('cumulativeDamage'), dict):
        return '化学能破甲（射流）'
    if 'smoke' in low:
        return '烟雾弹（非穿甲）'
    if 'sap' in low:
        return '半穿甲（延迟引信）'
    is_ap = any(k in low for k in ('ap', 'apds', 'apfsds', 'apcr', 'aphe'))
    if is_ap or armor_rows:
        return '动能穿甲'
    if 'he' in low:
        return '高爆/破片（非穿甲）'
    return '其他'


def _effect_info(b, fused, prox, secondary):
    parts = []
    ex_mass = _num(b.get('explosiveMass'))
    if ex_mass is not None and ex_mass > 0:
        typ = str(b.get('explosiveType') or '')
        parts.append('装药 %s g%s' % (_fmt(ex_mass * 1000.0, 0), (' ' + typ) if typ else ''))
    dmg = b.get('damage') if isinstance(b.get('damage'), dict) else {}
    ex = dmg.get('explosive') if isinstance(dmg.get('explosive'), dict) else {}
    radius = _num(ex.get('radius'))
    if radius is not None:
        parts.append('爆径 %s m' % _fmt(radius, 2))
    if _truthy(b.get('pressureDamage')):
        parts.append('超压伤害')
    sh = dmg.get('shatter') if isinstance(dmg.get('shatter'), dict) else {}
    seg = sh.get('segment') if isinstance(sh.get('segment'), list) else []
    if seg:
        parts.append('自然破片 %d 段（比例 %s）' % (len(seg), _fmt(_num(sh.get('countPortion')), 2)))
    sd = b.get('shatterDamage') if isinstance(b.get('shatterDamage'), dict) else {}
    cone = _num(sd.get('breachConeAngle'))
    if cone is not None:
        parts.append('破片锥角 %s°' % _fmt(cone, 0))
    if secondary:
        parts.append(secondary.get('text') or '二次破片')
    if not parts:
        parts.append('无装药/无破片')
    return {'text': ' · '.join(parts), 'explosive_mass_g': (ex_mass * 1000.0) if ex_mass is not None else None,
            'radius_m': radius, 'pressure': _truthy(b.get('pressureDamage')),
            'breach_cone_deg': cone, 'natural_segments': len(seg), 'secondary_text': secondary.get('text') if secondary else ''}



def _seeker_info(guidance):
    if not isinstance(guidance, dict):
        return None
    for k, v in guidance.items():
        if isinstance(v, dict) and k.lower().endswith('seeker'):
            d = dict(v)
            d['seeker_type'] = k[:-6] if k.lower().endswith('seeker') else k
            return d
    return None


def _guidance_info(guidance):
    if not isinstance(guidance, dict):
        return {}
    seeker = _seeker_info(guidance) or {}
    ap = guidance.get('guidanceAutopilot')
    if not isinstance(ap, dict):
        ap = guidance.get('lineOfSightAutopilot')
    if not isinstance(ap, dict):
        ap = {}
    def _pos(v):
        n = _num(v)
        return n if (n is not None and n > 0) else None

    out = {
        'seeker_type': seeker.get('seeker_type') or '',
        'seeker_fov': _pos(seeker.get('fov')),
        'seeker_range': _pos(seeker.get('range')),
        'seeker_range_max': _pos(seeker.get('rangeMax')),
        'seeker_lock_angle': _num(seeker.get('lockAngleMax')),
        'seeker_angle_max': _num(seeker.get('angleMax')),
        'seeker_rate': _num(seeker.get('rateMax')),
        'seeker_band': _num(seeker.get('band')),
        'seeker_active': seeker.get('active'),
        'seeker_range_band0': _num(seeker.get('rangeBand0')),
        'seeker_target_radius': _num(seeker.get('targetRadiusMin')),
        'lock_mode': guidance.get('lockMode') or '',
        'warm_up_s': _num(guidance.get('warmUpTime')),
        'work_time_s': _num(guidance.get('workTime')),
        'break_lock_s': _num(guidance.get('breakLockMaxTime')),
        'launch_angle_max': guidance.get('launchAngleMax'),
        'launch_distance': guidance.get('launchDistanceRange'),
        'control_cone_fov': _num(guidance.get('controlConeFov')),
        'launch_sector': _num(guidance.get('launchSector')),
        'beam_rider': guidance.get('beamRider'),
        'inertial': guidance.get('inertialNavigation'),
        'datalink': (guidance.get('inertialGuidance') or {}).get('datalink')
                    if isinstance(guidance.get('inertialGuidance'), dict) else None,
        'prop_nav_mult': _num(ap.get('propNavMult')),
        'req_accel_max': _num(ap.get('reqAccelMax')),
        'loft': ap.get('loftEnabled'),
        'loft_elevation': _num(ap.get('loftElevation')),
        'base_ind_speed': _num(ap.get('baseIndSpeed')),
        'aoa_max': _num(ap.get('aoaMax')),
        'pid': [k for k in ap.keys() if k.startswith('pid')],
        'seeker': seeker,
    }
    return out


def _band_text(value):
    """Render War Thunder band/channel numbers (int, list or dict) compactly."""
    if value is None:
        return ''
    vals = []
    if isinstance(value, dict):
        for k in ('band', 'bands', 'channel', 'channels'):
            if k in value:
                value = value.get(k)
                break
        else:
            vals = list(value.values())
    if isinstance(value, (list, tuple)):
        for v in value:
            n = _num(v)
            if n is not None and n not in vals:
                vals.append(int(n))
    else:
        n = _num(value)
        if n is not None:
            vals = [int(n)]
    if not vals:
        return ''
    if len(vals) >= 3 and vals == list(range(vals[0], vals[-1] + 1)):
        return '%d–%d' % (vals[0], vals[-1])
    return ', '.join(str(v) for v in vals)


def _arm_info(guidance, name=''):
    """Anti-radiation homing (ARM) details: passive radar seeker band/channel."""
    seeker = _seeker_info(guidance) if isinstance(guidance, dict) else {}
    if not isinstance(seeker, dict):
        seeker = {}
    target = str(seeker.get('targetSignatureType') or '')
    src = seeker.get('designationSourceType')
    if isinstance(src, (list, tuple)):
        src_text = ', '.join(str(x) for x in src)
    else:
        src_text = str(src or '')
    band = _band_text(seeker.get('band'))
    lname = str(name or '').lower()
    hints = ('agm_88', 'kh_31', 'kh_58', 'ld10', 'alarm', 'armat', 'delilah',
             'martel', 'as_37', 'agm_45', 'agm_122', 'agm_78', 'kh_25')
    is_arm = bool(('radarintercept' in target.lower()) or
                  ('esm' in src_text.lower()) or
                  any(h in lname for h in hints))
    if not is_arm:
        return {'is_arm': False, 'text': '', 'channels': '', 'mode': '', 'rows': []}
    mode = '被动雷达寻的（反辐射）'
    if 'esm' in src_text.lower():
        mode = 'ESM 被动雷达寻的（反辐射）'
    recv = seeker.get('receiver') if isinstance(seeker.get('receiver'), dict) else {}
    rng = _num(recv.get('range')) or _num(recv.get('rangeMax'))
    rng_max = _num(recv.get('rangeMax'))
    rows = [
        {'label': '反辐射模式 / ARM mode', 'value': mode},
        {'label': '寻的频段 / ARM band (game channels)', 'value': band or '未标注 / not set'},
        {'label': '目标信号类型 / Target signature', 'value': target or 'radarIntercept'},
        {'label': '引导来源 / Designation source', 'value': src_text or 'esm'},
    ]
    if rng is not None:
        rows.append({'label': '接收机距离 / Receiver range', 'value': _fmt(rng / 1000.0, 1) + ' km' +
                     (('（最大 %s km）' % _fmt(rng_max / 1000.0, 1)) if rng_max and rng_max > rng else '')})
    rows.append({'label': '导引头 / Seeker', 'value': '被动雷达 / passive radar'})
    text = mode + (' · 频段 ' + band if band else '') + (' · 接收 ' + _fmt(rng / 1000.0, 1) + ' km' if rng else '')
    return {'is_arm': True, 'text': text, 'channels': band, 'mode': mode, 'rows': rows}


def _ecm_info(gd, root):
    """Read counterMeasures/counterMeasure BLKs (strategic bomber ECM etc.)."""
    if not isinstance(root, dict):
        return {'present': False, 'text': '', 'rows': [], 'blk': '', 'source': ''}
    blks = []

    def walk(node, depth=0):
        if depth > 4:
            return
        if isinstance(node, dict):
            for k, v in node.items():
                lk = str(k).lower()
                if lk in ('blk', 'file') and isinstance(v, str) and 'countermeasure' in v.lower():
                    if v not in blks:
                        blks.append(v)
                walk(v, depth + 1)
        elif isinstance(node, list):
            for v in node:
                walk(v, depth + 1)

    for key in ('counterMeasures', 'countermeasures', 'ecm'):
        if key in root:
            walk(root.get(key))
    rows = []
    ecm_blk = blks[0] if blks else ''
    az = el = band = vis_range = None
    for path in blks:
        data = gd.get_root(path)
        if not isinstance(data, dict):
            continue
        az = _num(data.get('azimuthSector'))
        el = _num(data.get('elevationSector'))
        vis = data.get('visibilityBands') if isinstance(data.get('visibilityBands'), dict) else {}
        band = _band_text(vis.get('band'))
        vis_range = _num(vis.get('visibility'))
        if az is not None or el is not None:
            rows.append({'label': '干扰扇区 / Jammer sector',
                         'value': '方位 %s° / 俯仰 %s°' % (_fmt(az, 0), _fmt(el, 0))})
        if band:
            rows.append({'label': '干扰频段 / Jammer band (game channels)', 'value': band})
        if vis_range is not None:
            rows.append({'label': '可见距离 / Visibility range', 'value': _fmt(vis_range / 1000.0, 1) + ' km'})
        prog = data.get('program')
        if isinstance(prog, list) and prog:
            eff = []
            for p in prog:
                if not isinstance(p, dict):
                    continue
                eb = p.get('efficiencyBands')
                if isinstance(eb, dict):
                    b = _band_text(eb.get('band'))
                    ef = _num(eb.get('efficiency'))
                    if b:
                        eff.append('%s（效率 %s）' % (b, _fmt(ef, 2)))
            if eff:
                rows.append({'label': '干扰程序 / Jammer program', 'value': '；'.join(eff[:4])})
            noise = []
            p0 = prog[0] if isinstance(prog[0], dict) else {}
            for key, label, unit, scale in (
                    ('distance', '距离噪声', 'km', 0.001), ('dopplerSpeed', '速度噪声', 'm/s', 1.0),
                    ('angle', '角度噪声', '°', 1.0)):
                sec = p0.get(key) if isinstance(p0.get(key), dict) else {}
                ns = sec.get('noise') if isinstance(sec.get('noise'), dict) else {}
                amp = _num(ns.get('amplitude'))
                if amp is not None:
                    noise.append('%s %s %s' % (label, _fmt(amp * scale, 1), unit))
            if noise:
                rows.append({'label': '干扰噪声 / Noise amplitudes', 'value': ' · '.join(noise)})
    mods = root.get('modifications') if isinstance(root.get('modifications'), dict) else {}
    cm_mods = [str(k) for k in mods.keys() if 'countermeasure' in str(k).lower() or 'chaff' in str(k).lower()]
    if not rows and cm_mods:
        rows.append({'label': '对抗措施 / Countermeasures',
                     'value': '箔条/红外干扰弹（改装件：%s）' % ', '.join(cm_mods[:3])})
    if not rows:
        return {'present': False, 'text': '', 'rows': [], 'blk': ecm_blk, 'source': ''}
    text = '电子对抗（ECM）'
    if az is not None and el is not None:
        text += ' · 方位 %s° / 俯仰 %s°' % (_fmt(az, 0), _fmt(el, 0))
    if band:
        text += ' · 频段 ' + band
    if vis_range is not None:
        text += ' · 可见 ' + _fmt(vis_range / 1000.0, 1) + ' km'
    return {'present': True, 'text': text, 'rows': rows, 'blk': ecm_blk, 'source': ''}


def _event_variant(gd, file_path, root):
    """Nuclear Thunder variants (nt_*) carry ECM not present on the base unit."""
    if not isinstance(root, dict) or root.get('counterMeasures') or root.get('countermeasures'):
        return None
    stem = os.path.splitext(os.path.basename(file_path))[0]
    if stem.lower().startswith('nt_'):
        return None
    nt_path = 'gamedata/flightmodels/nt_%s.blk' % stem
    nt_root = gd.get_root(nt_path)
    if isinstance(nt_root, dict) and (nt_root.get('counterMeasures') or nt_root.get('countermeasures')):
        return {'path': nt_path, 'root': nt_root}
    return None


def _gnss_info(blk, name=''):
    """Infer GNSS / satellite navigation support from a weapon BLK.

    War Thunder has no explicit 'gnss' key.  Pure satellite weapons use
    guidanceType='sns'; laser+INS/GPS weapons keep guidanceType='laser' but
    set guidance.inertialNavigation and list 'ins' in laserSeeker
    designationSourceType.  Some modern missiles (AIM-120D, PL-12A, PL-15) are
    modelled with satellite/INS correction even though their BLK only exposes
    INS + datalink, so a narrow name whitelist covers them.  Older AIM-120
    variants (B/C-5) must stay 'INS (no GNSS)'.
    """
    if not isinstance(blk, dict):
        return False, '无', ''
    gt = str(blk.get('guidanceType') or '').lower()
    g = blk.get('guidance') if isinstance(blk.get('guidance'), dict) else {}
    sources = []

    def _walk(v):
        if isinstance(v, dict):
            for k, x in v.items():
                if 'designationSourceType' in str(k) and isinstance(x, list):
                    sources.extend(str(i).lower() for i in x)
                else:
                    _walk(x)
        elif isinstance(v, list):
            for x in v:
                _walk(x)
    _walk(g)
    ins = bool(g.get('inertialNavigation')) or bool(g.get('inertialGuidance'))
    sat = any(t in gt for t in ('sns', 'gps', 'gnss', 'satellite'))
    lname = str(name or '').lower()
    gps_hint = any(t in lname for t in ('jdam', 'ljdam', 'gps', 'gnss', 'gbu_54', 'gbu_62',
                                        'jsow', 'aasm', 'gbu_31', 'gbu_32', 'gbu_38', 'gbu_39',
                                        'slam', 'agm_84h'))
    # Some modern missiles carry INS + datalink in the BLK but no explicit
    # satellite key.  These are modelled in game with satellite/INS correction
    # (AIM-120D AMRAAM, PL-12A, PL-15).  Keep the list narrow: AIM-120C-5 and
    # older AIM-120 variants must stay 'INS (no GNSS)'.
    # Do not add AIM-260 here: the current game data has no AIM-260 asset at all.
    sat_name_hint = any(t in lname for t in ('aim_120d', 'aim120d', 'pl12a', 'pl_12a',
                                             'pl15', 'pl_15'))
    # A name hint is reliable enough to override a generic guidanceType='laser'
    # (LJDAM / SLAM-ER keep laser/optical as the primary mode while also using GPS).
    if gps_hint or sat_name_hint:
        sat = True
    if sat and ins:
        return True, '复合制导（INS/GNSS + 卫星）', '卫星导航 + 惯性'
    if sat:
        return True, '卫星制导（SNS/GNSS）', '卫星导航'
    if ins:
        return False, '惯性导航（INS，无卫星）', '惯性'
    return False, '无', ''


def _fmt_opt(v, digits=1, unit=''):
    if v is None or v == '':
        return ''
    return _fmt(v, digits) + ((' ' + unit) if unit else '')


def _guidance_rows(prefix, g):
    rows = []
    if not isinstance(g, dict):
        return rows
    labels = [
        ('seeker_type', '导引头 / Seeker', ''), ('seeker_fov', '导引头视场 / Seeker FOV', '°'),
        ('seeker_range', '导引头距离 / Seeker range', 'm'),
        ('seeker_range_max', '导引头最大距离 / Seeker range max', 'm'),
        ('seeker_lock_angle', '锁定角 / Lock angle', '°'),
        ('seeker_angle_max', '导引头角度上限 / Angle max', '°'),
        ('seeker_rate', '导引头跟踪速率 / Rate', '°/s'),
        ('seeker_band', '雷达波段 / Band', ''),
        ('seeker_active', '主动导引头 / Active', ''),
        ('seeker_range_band0', '导引头距离档0 / Range band 0', 'm'),
        ('seeker_target_radius', '目标最小半径 / Min target radius', 'm'),
        ('lock_mode', '锁定模式 / Lock mode', ''),
        ('warm_up_s', '预热 / Warm-up', 's'), ('work_time_s', '工作时间 / Work time', 's'),
        ('break_lock_s', '脱锁时间 / Break lock', 's'),
        ('control_cone_fov', '控制锥视场 / Control cone', '°'),
        ('launch_sector', '发射扇区 / Launch sector', '°'),
        ('launch_angle_max', '最大发射角 / Launch angle', ''),
        ('launch_distance', '发射距离范围 / Launch distance', 'm'),
        ('beam_rider', '驾束制导 / Beam rider', ''),
        ('inertial', '惯性导航 / Inertial', ''), ('datalink', '数据链 / Datalink', ''),
        ('prop_nav_mult', '比例导引系数 / Prop nav', ''),
        ('req_accel_max', '需用加速度 / Required accel', 'G'),
        ('loft', '高抛弹道 / Loft', ''), ('loft_elevation', '高抛角 / Loft elevation', '°'),
        ('base_ind_speed', '指示速度基准 / Base ind. speed', 'm/s'),
        ('aoa_max', '最大攻角 / AoA max', '°'),
    ]
    for key, label, unit in labels:
        v = g.get(key)
        if v is None or v == '' or v == []:
            continue
        if isinstance(v, list):
            txt = ', '.join(str(x) for x in v)
        elif isinstance(v, bool):
            txt = '是 / Yes' if v else '否 / No'
        else:
            txt = _fmt(v, 2) if isinstance(v, float) else str(v)
        rows.append({'label': prefix + label, 'value': txt})
    return rows


_ARMOR_CLASS_CN = {
    'none': '无装甲',
    'RHA_tank': '轧制均质装甲钢（RHA）',
    'RHA_tank_modern': '现代轧制均质装甲钢（RHA）',
    'RHAHH_tank': '高硬度轧制均质装甲钢（RHAHH）',
    'RHAHH_tank_modern': '现代高硬度轧制均质装甲钢（RHAHH）',
    'RHA_tiger_II': '虎王轧制均质装甲钢',
    'RHA_is_3': 'IS-3 轧制均质装甲钢',
    'CHA_tank': '铸造均质装甲钢（CHA）',
    'CHA_tank_modern': '现代铸造均质装甲钢（CHA）',
    'ship_RHA': '舰用轧制均质装甲钢（RHA）',
    'ship_STS': '舰用特殊处理钢（STS）',
    'ship_RGA': '舰用铸造装甲钢（RGA）',
    'tank_structural_steel': '坦克结构钢',
    'ship_structural_steel': '舰船结构钢',
    'grille_structural_steel': '格栅结构钢',
    'tank_barrel': '炮管钢',
    'tank_traks': '履带钢',
    'tank_steel_wheels': '负重轮钢',
    'optics_tank': '光学设备',
    'armor_tank_engine': '发动机装甲',
    'aluminium': '铝合金',
    'dural': '硬铝',
    'titanium_alloy_tank': '钛合金',
    'armored_glass': '防弹玻璃',
    'glass': '玻璃',
    'glass_fibre': '玻璃纤维',
    'rubber': '橡胶',
    't_90_rubber_fabric_screens': 'T-90 橡胶织物屏蔽',
    'armour_aramide_fabric': '芳纶纤维装甲',
    'nbc_liner_tank': '三防衬层',
    'tank_textolite': '层压板（textolite）',
    'wood': '木材',
    'ship_wood': '舰用木材',
    'ships_oil_fuel_tank': '燃油舱',
    'ships_coal_bunker': '煤舱',
    'spaced_armor_air': '间隔装甲（空气）',
    'hull_side_special_armor': '车体侧面特种装甲',
    'side_pro_additional_armor': '侧面附加装甲',
    'roof_pro_additional_armor': '顶部附加装甲',
    'sand': '沙土',
    'ERA_tank': '通用爆炸反应装甲',
    'ERA_K_I': '接触-1（Kontakt-1）爆炸反应装甲',
    'ERA_K_V': '接触-5（Kontakt-5）爆炸反应装甲',
    'ERA_Relict': '遗物（Relict）爆炸反应装甲',
    'ERA_Nizh': '尼日（Nizh）爆炸反应装甲',
    'ERA_Duplet': '双联（Duplet）爆炸反应装甲',
    'ERA_FY_1D1': 'FY-1D1 爆炸反应装甲',
    'ERA_FY_2': 'FY-2 爆炸反应装甲',
    'ERA_FY_4': 'FY-4 爆炸反应装甲',
    'ERA_FY_5': 'FY-5 爆炸反应装甲',
    'ERA_ARAT': 'ARAT 爆炸反应装甲',
    'ERA_ARAT_2': 'ARAT-2 爆炸反应装甲',
    'ERA_AZUR': 'AZUR 爆炸反应装甲',
    'ERA_Blazer': 'Blazer 爆炸反应装甲',
    'ERA_DYNAS': 'DYNAS 爆炸反应装甲',
    'us_era_m_60': 'M60 爆炸反应装甲',
    'uk_era_romor_a': 'ROMOR-A 爆炸反应装甲',
    'cn_era_type_59d_hull': '59D 车体爆炸反应装甲',
    'cn_era_type_59d_turret': '59D 炮塔爆炸反应装甲',
    'fcv_light_era': '轻型爆炸反应装甲',
    'leopard_2a5_turret_nera': '豹2A5 炮塔 NERA',
    'space_composite_armour': '间隔复合装甲',
    't_72b_turrert_composite_armor': 'T-72B 炮塔复合装甲',
    't_80u_turret_composite_armor': 'T-80U 炮塔复合装甲',
    't_80b_turret_composite_armor': 'T-80B 炮塔复合装甲',
    't_62m_turret_composite_armor': 'T-62M 炮塔复合装甲',
    'composite_uhh_tank': 'UH 复合装甲',
    'fireproof_composite': '防火复合装甲',
    'mexas_2': 'MEXAS-2 复合装甲',
    'ABT-101': 'ABT-101 铝合金装甲',
    'abt_102': 'ABT-102 铝合金装甲',
    'new_armor_glass44': '防弹玻璃 44',
    'armor10': '装甲钢板 10',
    'armor_jet_engine': '喷气发动机装甲 5',
    'armor_spar': '翼梁装甲 14',
    'dural5': '硬铝 5',
    'dural30': '硬铝 30',
    'titan38': '钛合金 38',
    'c_dural3': '硬铝复合 3',
    'c_dural7': '硬铝复合 7',
}

_ARMOR_CLASS_TOKEN = {
    'RHA': '轧制均质装甲钢', 'RHAHH': '高硬度轧制均质装甲钢', 'CHA': '铸造均质装甲钢',
    'ERA': '爆炸反应装甲', 'NERA': '非爆炸反应装甲', 'STS': '舰用特殊处理钢',
    'RGA': '舰用铸造装甲钢', 'HHA': '高硬度装甲', 'RHA_tank': '轧制均质装甲钢',
    'composite': '复合', 'armor': '装甲', 'armour': '装甲', 'steel': '钢',
    'structural': '结构', 'ship': '舰用', 'tank': '坦克', 'turret': '炮塔',
    'hull': '车体', 'modern': '现代', 'spaced': '间隔', 'air': '空气',
    'ceramic': '陶瓷', 'aluminium': '铝合金', 'aluminum': '铝合金',
    'titanium': '钛合金', 'glass': '玻璃', 'armored': '防弹', 'rubber': '橡胶',
    'fabric': '织物', 'aramide': '芳纶', 'liner': '衬层', 'wood': '木材',
    'fuel': '燃油', 'coal': '煤', 'bunker': '舱', 'sand': '沙土',
    'barrel': '炮管', 'traks': '履带', 'tracks': '履带', 'wheels': '轮',
    'optics': '光学', 'engine': '发动机', 'textolite': '层压板',
    'fireproof': '防火', 'mexas': 'MEXAS', 'uhh': 'UH', 'light': '轻型',
    'hull_side_special_armor': '车体侧面特种装甲',
}

_ARMOR_SEG_CN = {
    'hull_front_composite_armor': '车体前部复合装甲',
    'turret_composite_armor': '炮塔复合装甲',
    'era_hull_front': '车体前部爆炸反应装甲',
    'era_hull_side': '车体侧面爆炸反应装甲',
    'era_turret_front': '炮塔前部爆炸反应装甲',
    'era_turret_top': '炮塔顶部爆炸反应装甲',
    'ex_armor_era_hull_turret': '外部爆炸反应装甲（车体 / 炮塔）',
    'heavy_body_screens': '重型车体屏蔽',
    'heavy_ufp_screens': '重型首下装甲屏蔽',
    'screens_armor': '屏蔽装甲',
    'tank_structural_steel_elements': '坦克结构钢部件',
    'aps_sensors': '主动防御传感器',
    'aps_launchers': '主动防御发射器',
    'body_front_dm': '车体前部损伤部件',
    'body_side_dm': '车体侧面损伤部件',
    'body_back_dm': '车体后部损伤部件',
    'body_top_dm': '车体顶部损伤部件',
    'body_bottom_dm': '车体底部损伤部件',
    'gun_mask': '炮盾',
    'gun_mask_dm': '炮盾损伤部件',
    'gun_barrel': '炮管',
    'gun_barrel_dm': '炮管损伤部件',
    'gun_trunnion_dm': '炮耳轴损伤部件',
    'cannon_breech': '炮闩',
    'commander_panoramic_sight': '车长周视镜',
    'commander_panoramic_sight_dm': '车长周视镜损伤部件',
    'crew_compartments': '乘员舱',
    'control_compartments': '控制舱',
    'hull_construction': '船体结构',
    'hull_armor': '船体装甲',
    'turret_armor': '炮塔装甲',
    'belt_armor': '舷侧装甲',
    'belt_armor_plates': '舷侧装甲板',
    'superstructures': '上层建筑',
    'bulkheads': '舱壁',
    'boiler_rooms': '锅炉舱',
    'engine_rooms': '轮机舱',
    'steering_gear': '操舵装置',
    'fuel_tanks': '油箱',
    'fuel_tanks_exterior': '外部油箱',
    'coal_bunkers': '煤舱',
    'ammo_storages': '弹药库',
    'ammo_storages_shells': '炮弹库',
    'ammo_storages_charges': '发射药库',
    'ammo_first_stage': '一级弹药架',
    'turrets_main_caliber': '主炮塔',
    'turrets_aux_caliber': '副炮塔',
    'turrets_aa_caliber': '防空炮塔',
    'gun_main_caliber': '主炮',
    'gun_aux_caliber': '副炮',
    'gun_aa_caliber': '防空炮',
    'gun_masks': '炮盾',
    'gun_barrels': '炮管',
    'torpedo_tubes': '鱼雷发射管',
    'depth_charges': '深水炸弹',
    'asw_mounts': '反潜武器座',
    'fire_control': '火控',
    'radiolocation': '雷达',
    'armor10': '装甲 10',
    'armor_jet_engine': '喷气发动机装甲 5',
    'armor_spar': '翼梁装甲 14',
    'new_armor_glass44': '防弹玻璃 44',
    'steel_pilot': '飞行员装甲钢',
    'steel_tank': '油箱钢',
    'steel_tank_armor': '油箱装甲钢',
    'c_dural3': '硬铝 3',
    'c_dural5': '硬铝 5',
    'c_dural7': '硬铝 7',
    'protected_controls': '受保护操纵系统',
    'titan38': '钛合金 38',
    'dural30': '硬铝 30',
}

_ARMOR_SEG_TOKEN = {
    'hull': '车体', 'turret': '炮塔', 'superstructure': '上层结构', 'body': '车体',
    'chassis': '底盘', 'front': '前部', 'rear': '后部', 'back': '后部',
    'side': '侧面', 'top': '顶部', 'bottom': '底部', 'left': '左侧', 'right': '右侧',
    'upper': '上部', 'lower': '下部', 'middle': '中部', 'center': '中部',
    'composite': '复合', 'armor': '装甲', 'armour': '装甲', 'era': '爆炸反应装甲',
    'nera': '非爆炸反应装甲', 'screens': '屏蔽', 'screen': '屏蔽', 'spall': '破片',
    'liner': '衬层', 'ammo': '弹药', 'storage': '储存', 'storages': '储存',
    'first': '一级', 'stage': '架', 'fuel': '燃油', 'tank': '箱', 'tanks': '箱',
    'crew': '乘员', 'compartment': '舱', 'compartments': '舱', 'control': '控制',
    'cover': '护罩', 'deck': '甲板', 'belt': '舷侧', 'bulkhead': '舱壁',
    'bulkheads': '舱壁', 'mast': '桅杆', 'masts': '桅杆', 'boiler': '锅炉',
    'engine': '发动机', 'room': '舱', 'rooms': '舱', 'shaft': '轴', 'shafts': '轴',
    'funnel': '烟囱', 'funnels': '烟囱', 'steering': '操舵', 'gear': '装置',
    'rudder': '舵', 'main': '主', 'aux': '副', 'auxiliary': '副', 'aa': '防空',
    'caliber': '口径', 'gun': '火炮', 'mask': '护盾', 'barrel': '炮管',
    'barrels': '炮管', 'breech': '炮闩', 'trunnion': '耳轴', 'elevator': '升降机',
    'elevators': '升降机', 'torpedo': '鱼雷', 'torpedos': '鱼雷', 'tube': '发射管',
    'tubes': '发射管', 'mine': '水雷', 'mines': '水雷', 'depth': '深水',
    'charge': '炸弹', 'charges': '炸弹', 'radar': '雷达', 'radio': '无线电',
    'location': '定位', 'fire': '火力', 'pump': '泵', 'pumps': '泵', 'asw': '反潜',
    'mount': '武器座', 'mounts': '武器座', 'optic': '光学', 'optics': '光学',
    'sensor': '传感器', 'sensors': '传感器', 'commander': '车长',
    'panoramic': '周视', 'sight': '镜', 'power': '动力', 'block': '舱',
    'transmission': '传动', 'wheel': '轮', 'wheels': '轮', 'track': '履带',
    'tracks': '履带', 'traks': '履带', 'armor': '装甲', 'steel': '钢',
    'structural': '结构', 'elements': '部件', 'ex': '外部', 'heavy': '重型',
    'ufp': '首下装甲', 'external': '外部', 'special': '特种', 'additional': '附加',
    'aps': '主动防御', 'launcher': '发射器', 'launchers': '发射器',
    'damage': '损伤', 'part': '部件', 'dm': '损伤部件', 'cannon': '火炮',
    'dural': '硬铝', 'titan': '钛合金', 'protected': '受保护', 'controls': '操纵系统',
    'armored': '防弹', 'glass': '玻璃', 'rubber': '橡胶', 'fabric': '织物',
    'aramide': '芳纶', 'nbc': '三防', 'wood': '木材', 'coal': '煤', 'bunker': '舱',
    'sand': '沙土', 'spaced': '间隔', 'air': '空气', 'ceramic': '陶瓷',
    'apu': '辅助动力', 'aileron': '副翼', 'fin': '垂尾', 'flap': '襟翼',
    'tail': '尾翼', 'fuse': '引信', 'wing': '机翼', 'fuselage': '机身',
    'spar': '翼梁', 'cockpit': '座舱', 'electronic': '电子', 'countrol': '控制',
    'engine1': '发动机 1', 'engine2': '发动机 2', 'cannon1': '火炮 1',
    'cannon2': '火炮 2', 'cannon3': '火炮 3', 'mgun1': '机枪 1', 'mgun2': '机枪 2',
}


def _armor_class_map(gd):
    if gd is None:
        return {}
    cached = getattr(gd, '_armor_class_map', None)
    if isinstance(cached, dict) and cached:
        return cached
    out = {}
    for p in ('gamedata/damage_model/armor_classes.blk',
              'gamedata/flightmodels/dm/armorclasses.blk'):
        try:
            r = gd.get_root(p)
        except Exception:
            r = None
        if isinstance(r, dict) and r:
            out = r
            break
    try:
        gd._armor_class_map = out
    except Exception:
        pass
    return out


def _armor_part_cn(part):
    low = str(part or '').lower()
    if low in _ARMOR_SEG_TOKEN:
        return _ARMOR_SEG_TOKEN[low]
    m = re.match(r'^(.*?)(\d+)$', low)
    if m and m.group(1) in _ARMOR_SEG_TOKEN:
        return _ARMOR_SEG_TOKEN[m.group(1)] + ' ' + m.group(2)
    return part


def _armor_tokens_cn(text):
    parts = [p for p in re.split(r'[_\s]+', str(text or '')) if p]
    out = []
    for p in parts:
        low = p.lower()
        if p.isdigit():
            out.append(p)
        else:
            out.append(_armor_part_cn(low))
    return ' '.join(out)


def _armor_class_cn(name):
    name = str(name or '').strip()
    if not name:
        return '未指定'
    if name in _ARMOR_CLASS_CN:
        return _ARMOR_CLASS_CN[name]
    low = name.lower()
    if low.startswith('era') or low.startswith('us_era') or low.endswith('_era') or '_era_' in low:
        return _armor_tokens_cn(name) + ' 爆炸反应装甲'
    if 'nera' in low:
        return _armor_tokens_cn(name) + ' NERA'
    if 'composite' in low:
        return _armor_tokens_cn(name) + ' 复合装甲'
    if 'structural' in low:
        return _armor_tokens_cn(name) + ' 结构钢'
    if 'rha' in low:
        return _armor_tokens_cn(name) + ' 装甲钢'
    if 'cha' in low:
        return _armor_tokens_cn(name) + ' 装甲钢'
    return _armor_tokens_cn(name)


def _armor_category(name):
    """Return (category, structural/armour steel label, is_armour_steel, material)."""
    low = str(name or '').lower()
    if not low or low == 'none':
        return ('无装甲', '无', False, '无')
    if 'nera' in low:
        return ('非爆炸反应装甲（NERA）', '复合结构（非钢）', False, 'NERA')
    if low.startswith('era') or low.startswith('us_era') or low.endswith('_era') or '_era_' in low:
        return ('爆炸反应装甲（ERA）', '反应装甲（非结构钢）', False, 'ERA')
    if ('composite' in low or 'mexas' in low or 'textolite' in low or
            low in ('spaced_armor_air', 'fireproof_composite')):
        return ('复合装甲', '复合结构（非钢）', False, '复合')
    if 'structural' in low or low in ('tank_barrel', 'tank_traks', 'tank_steel_wheels',
                                       'grille_structural_steel', 'armor_tank_engine'):
        return ('结构钢', '结构钢', False, '钢')
    if 'rha' in low or 'cha' in low or low in ('ship_sts', 'ship_rga'):
        return ('装甲钢', '装甲钢', True, '钢')
    if low in ('aluminium', 'aluminum_armor', 'dural') or 'alumin' in low or low.startswith('abt'):
        return ('铝合金', '铝合金（非钢）', False, '铝')
    if 'titanium' in low or low.startswith('titan'):
        return ('钛合金', '钛合金（非钢）', False, '钛')
    if 'dural' in low:
        return ('铝合金', '铝合金（非钢）', False, '铝')
    if 'polyurethane' in low:
        return ('橡胶 / 织物', '织物/橡胶（非钢）', False, '织物')
    if low.startswith('steel'):
        return ('结构钢', '结构钢', False, '钢')
    if low == 'armor_spar' or low.startswith('armor_') and 'glass' not in low:
        return ('装甲钢', '装甲钢', True, '钢')
    if low.startswith('armor') and low[5:].isdigit():
        return ('装甲钢', '装甲钢', True, '钢')
    if 'glass' in low or 'optic' in low:
        return ('防弹玻璃 / 光学', '玻璃/光学（非钢）', False, '玻璃')
    if 'rubber' in low or 'fabric' in low or 'aramide' in low or 'nbc_liner' in low:
        return ('橡胶 / 织物', '织物/橡胶（非钢）', False, '织物')
    if 'wood' in low:
        return ('木材', '木材（非钢）', False, '木材')
    if 'fuel_tank' in low:
        return ('燃油舱', '燃油舱（非装甲）', False, '燃油')
    if 'coal' in low:
        return ('煤舱', '煤舱（非装甲）', False, '煤')
    if 'sand' in low:
        return ('沙土', '沙土（非装甲）', False, '沙')
    if 'side_pro_additional' in low or 'roof_pro_additional' in low or 'special_armor' in low:
        return ('附加装甲', '附加装甲（非钢）', False, '附加装甲')
    if low == 'steel':
        return ('普通钢', '普通钢', False, '钢')
    return ('其他装甲材料', '其他', False, '其他')


def _armor_hardness(name, cls_def, merged, category):
    q = _num(merged.get('armorQuality'))
    if q is None and category == '装甲钢':
        q = 1.0
    low = str(name or '').lower()
    ref = '游戏未存布氏硬度；按装甲类型参考'
    if 'rhahh' in low:
        ref = '约 350–400 HBW（参考值，非游戏字段）'
    elif 'rha' in low:
        ref = '约 250–300 HBW（参考值，非游戏字段）'
    elif 'cha' in low:
        ref = '约 220–260 HBW（参考值，非游戏字段）'
    elif 'ship_sts' in low:
        ref = '约 200–250 HBW（参考值，非游戏字段）'
    elif 'structural' in low or low in ('tank_barrel', 'tank_traks', 'tank_steel_wheels'):
        ref = '约 120–180 HBW（结构钢，非装甲钢）'
    elif category == '铝合金':
        ref = '约 100–150 HBW（铝合金）'
    elif category == '钛合金':
        ref = '约 300–350 HBW（钛合金）'
    elif category in ('爆炸反应装甲（ERA）', '非爆炸反应装甲（NERA）', '复合装甲'):
        ref = '不适用（反应/复合结构）'
    elif category in ('防弹玻璃 / 光学', '橡胶 / 织物', '木材', '燃油舱', '煤舱', '沙土'):
        ref = '不适用（非装甲钢）'
    if q is None:
        return None, '不适用', ref
    return q, ('%.2f（RHA = 1.00）' % q), ref


def _armor_seg_cn(seg):
    low = str(seg or '').strip()
    if not low:
        return ''
    low = re.sub(r'_dm$', '', low)
    if low in _ARMOR_SEG_CN:
        return _ARMOR_SEG_CN[low]
    for pre, cn in (('era_', '爆炸反应装甲'), ('nera_', '非爆炸反应装甲'),
                    ('composite_armor', '复合装甲'), ('gun_mask', '炮盾'),
                    ('gun_barrel', '炮管'), ('gun_trunnion', '炮耳轴'),
                    ('cannon_breech', '炮闩'), ('ex_armor', '外部装甲'),
                    ('aps_sensors', '主动防御传感器'), ('aps_launchers', '主动防御发射器')):
        if low == pre or low.startswith(pre + '_'):
            rest = low[len(pre):].lstrip('_')
            if pre in ('era_', 'nera_'):
                return _armor_tokens_cn(rest) + cn
            return cn + ((' ' + _armor_tokens_cn(rest)) if rest else '')
    parts = [p for p in re.split(r'_+', low) if p]
    out = []
    for p in parts:
        if p.isdigit():
            out.append(p)
        elif p in _ARMOR_SEG_TOKEN:
            out.append(_ARMOR_SEG_TOKEN[p])
        elif p in _ARMOR_CLASS_TOKEN:
            out.append(_ARMOR_CLASS_TOKEN[p])
        else:
            out.append(_armor_part_cn(p))
    return ' '.join(out)


def _armor_path_cn(path):
    return ' / '.join(_armor_seg_cn(p) for p in path[-4:]) if path else '装甲'


def _armor_value(row, en=False):
    if en:
        p = []
        if row.get('thickness_mm') is not None:
            p.append('%s mm' % _fmt(row.get('thickness_mm'), 0))
        else:
            p.append('thickness n/a')
        if row.get('ke_mm') is not None:
            p.append('KE %s mm' % _fmt(row['ke_mm'], 0))
        if row.get('ce_mm') is not None:
            p.append('CE %s mm' % _fmt(row['ce_mm'], 0))
        p.append(row.get('category_en') or row.get('category') or '')
        return ' · '.join(p)
    p = []
    if row.get('thickness_mm') is not None:
        p.append('%s mm' % _fmt(row.get('thickness_mm'), 0))
    else:
        p.append('厚度未标注')
    if row.get('ke_mm') is not None:
        p.append('KE 等效 %s mm' % _fmt(row['ke_mm'], 0))
    if row.get('ce_mm') is not None:
        p.append('CE 等效 %s mm' % _fmt(row['ce_mm'], 0))
    p.append(row.get('category') or '')
    return ' · '.join(p)


def _armour_rows(root, gd=None):
    dp = root.get('DamageParts') if isinstance(root, dict) else None
    classes = _armor_class_map(gd)
    out = []

    def walk(node, path, inherited_cls):
        if not isinstance(node, dict):
            return
        cls = str(node.get('armorClass') or inherited_cls or '')
        cls_def = classes.get(cls, {}) if cls else {}
        merged = dict(cls_def) if isinstance(cls_def, dict) else {}
        merged.update(node)
        thick = _num(merged.get('armorThickness'))
        part_hp = _num(merged.get('hp'))
        direct = any(k in node for k in ('hp', 'genericDamageMult', 'armorThickness',
                                         'armorThrough', 'fireProtectionHp'))
        if thick is not None or (cls and (part_hp is not None or direct)):
            gq = _num(merged.get('genericArmorQuality'))
            if gq is None:
                gq = _num(merged.get('armorQuality'))
            cq = _num(merged.get('cumulativeArmorQuality'))
            if cq is None:
                cq = gq
            ke_prot = _num(merged.get('kineticProtectionEquivalent'))
            ce_prot = _num(merged.get('cumulativeProtectionEquivalent'))
            ke = None
            ce = None
            try:
                if gq is not None:
                    ke = thick * gq + (ke_prot or 0.0)
                elif ke_prot is not None:
                    ke = thick + ke_prot
                cap = _num(merged.get('genericEffectiveThicknessMax'))
                if ke is not None and cap is not None:
                    ke = min(ke, cap)
                if cq is not None:
                    ce = thick * cq + (ce_prot or 0.0)
                elif ce_prot is not None:
                    ce = thick + ce_prot
                capc = _num(merged.get('cumulativeEffectiveThicknessMax'))
                if ce is not None and capc is not None:
                    ce = min(ce, capc)
                capa = _num(merged.get('armorEffectiveThicknessMax'))
                if capa is not None:
                    if ke is not None:
                        ke = min(ke, capa)
                    if ce is not None:
                        ce = min(ce, capa)
            except Exception:
                pass
            cn = _armor_path_cn(path)
            en = ' / '.join(path[-4:]) if path else 'armour'
            category, steel_kind, is_steel, material = _armor_category(cls)
            category_en = {
                '爆炸反应装甲（ERA）': 'ERA', '非爆炸反应装甲（NERA）': 'NERA',
                '复合装甲': 'Composite', '装甲钢': 'Armour steel', '结构钢': 'Structural steel',
                '铝合金': 'Aluminium alloy', '钛合金': 'Titanium alloy',
                '防弹玻璃 / 光学': 'Armour glass / optics', '橡胶 / 织物': 'Rubber / fabric',
                '木材': 'Wood', '燃油舱': 'Fuel tank', '煤舱': 'Coal bunker',
                '沙土': 'Sand', '附加装甲': 'Add-on armour', '普通钢': 'Steel',
                '无装甲': 'None', '其他装甲材料': 'Other',
            }.get(category, category)
            hardness, hardness_text, hardness_ref = _armor_hardness(cls, cls_def, merged, category)
            class_cn = _armor_class_cn(cls) if cls else '未指定'
            thickness = thick
            row = {
                'label': cn,
                'label_en': en,
                'class_name': cls,
                'class_cn': class_cn,
                'category': category,
                'category_en': category_en,
                'steel_kind': steel_kind,
                'is_armour_steel': is_steel,
                'material': material,
                'hardness': hardness,
                'hardness_text': hardness_text,
                'hardness_ref': hardness_ref,
                'thickness_mm': thickness,
                'ke_mm': ke,
                'ce_mm': ce,
                'ke_protection_mm': ke_prot,
                'ce_protection_mm': ce_prot,
                'armor_through': _num(merged.get('armorThrough')),
                'restrain_damage': _num(merged.get('restrainDamage')),
                'ricochet_angle': _num(merged.get('ricochetAngle')),
                'ricochet_damage': _num(merged.get('ricochetDamage')),
                'allow_ricochet': _truthy(merged.get('allowRicochet')),
                'generic_quality': gq,
                'cumulative_quality': cq,
                'explosion_quality': _num(merged.get('explosionArmorQuality')),
                'shatter_quality': _num(merged.get('shatterArmorQuality')),
                'longrod_quality': _num(merged.get('genericLongRodArmorQuality')),
                'tandem_quality': _num(merged.get('tandemPrechargeArmorQuality')),
                'efp_quality': _num(merged.get('explosiveFormedProjectileArmorQuality')),
                'generic_damage_mult': _num(merged.get('genericDamageMult')),
                'cumulative_damage_mult': _num(merged.get('cumulativeDamageMult')),
                'explosion_damage_mult': _num(merged.get('explosionDamageMult')),
                'shatter_damage_mult': _num(merged.get('shatterDamageMult')),
                'secondary_shatter_damage_mult': _num(merged.get('secondaryShatterDamageMult')),
                'variable_thickness': _truthy(merged.get('variableThickness')),
                'one_sided': _truthy(merged.get('oneSided')),
                'hp': _num(merged.get('hp')),
                'fire_protection_hp': _num(merged.get('fireProtectionHp')),
                'physical_material': str(merged.get('physMaterial') or ''),
                '_t': thickness,
            }
            row['value'] = _armor_value(row, False)
            row['value_en'] = _armor_value(row, True)
            details = []
            sec = '装甲: ' + cn
            def add(zh, en_label, val):
                if val is None or val == '':
                    return
                details.append({'section': sec, 'label': zh + ' / ' + en_label, 'value': str(val)})
            add('装甲名称', 'Armour class', (cls + '（' + class_cn + '）') if cls else '未指定')
            add('装甲类型', 'Armour type', category)
            add('结构钢 / 装甲钢', 'Structural / armour steel', steel_kind)
            add('相对硬度系数', 'Relative hardness', hardness_text)
            add('参考硬度', 'Reference hardness', hardness_ref)
            add('标称厚度', 'Nominal thickness',
                ('%s mm' % _fmt(thickness, 0)) if thickness is not None else '未标注 / n/a')
            add('动能等效', 'KE effective', ('%s mm' % _fmt(ke, 0)) if ke is not None else None)
            add('化学能等效', 'CE effective', ('%s mm' % _fmt(ce, 0)) if ce is not None else None)
            if ke_prot is not None:
                add('反应装甲动能防护', 'ERA KE protection', '+%s mm' % _fmt(ke_prot, 0))
            if ce_prot is not None:
                add('反应装甲化学能防护', 'ERA CE protection', '+%s mm' % _fmt(ce_prot, 0))
            add('穿透/伤害阈值', 'Penetration / damage threshold', _fmt(row['armor_through'], 2) if row['armor_through'] is not None else None)
            add('残余伤害系数', 'Residual damage', ('%s（0 = 完全吸收，1 = 无衰减）' % _fmt(row['restrain_damage'], 4)) if row['restrain_damage'] is not None else None)
            add('跳弹角', 'Ricochet angle', ('%s°' % _fmt(row['ricochet_angle'], 0)) if row['ricochet_angle'] is not None else None)
            add('跳弹伤害系数', 'Ricochet damage', _fmt(row['ricochet_damage'], 3) if row['ricochet_damage'] is not None else None)
            add('允许跳弹', 'Allow ricochet', '是 / Yes' if row['allow_ricochet'] else '否 / No')
            add('通用装甲质量系数', 'Generic armour quality', _fmt(gq, 3) if gq is not None else None)
            add('累积质量系数（化学能）', 'Cumulative armour quality', _fmt(cq, 3) if cq is not None else None)
            add('爆炸抗性系数', 'Explosion armour quality', _fmt(row['explosion_quality'], 3) if row['explosion_quality'] is not None else None)
            add('破片抗性系数', 'Shatter armour quality', _fmt(row['shatter_quality'], 3) if row['shatter_quality'] is not None else None)
            add('长杆弹质量系数', 'Long-rod armour quality', _fmt(row['longrod_quality'], 3) if row['longrod_quality'] is not None else None)
            add('串联战斗部质量系数', 'Tandem precharge quality', _fmt(row['tandem_quality'], 3) if row['tandem_quality'] is not None else None)
            add('EFP 质量系数', 'EFP armour quality', _fmt(row['efp_quality'], 3) if row['efp_quality'] is not None else None)
            add('通用伤害倍率', 'Generic damage multiplier', _fmt(row['generic_damage_mult'], 3) if row['generic_damage_mult'] is not None else None)
            add('累积伤害倍率', 'Cumulative damage multiplier', _fmt(row['cumulative_damage_mult'], 3) if row['cumulative_damage_mult'] is not None else None)
            add('爆炸伤害倍率', 'Explosion damage multiplier', _fmt(row['explosion_damage_mult'], 3) if row['explosion_damage_mult'] is not None else None)
            add('破片伤害倍率', 'Shatter damage multiplier', _fmt(row['shatter_damage_mult'], 3) if row['shatter_damage_mult'] is not None else None)
            add('二次破片伤害倍率', 'Secondary shatter multiplier', _fmt(row['secondary_shatter_damage_mult'], 5) if row['secondary_shatter_damage_mult'] is not None else None)
            add('变厚度', 'Variable thickness', '是 / Yes' if row['variable_thickness'] else '否 / No')
            add('单面装甲', 'One-sided', '是 / Yes' if row['one_sided'] else '否 / No')
            add('部件结构值', 'Part HP', _fmt(row['hp'], 0) if row['hp'] is not None else None)
            add('防火值', 'Fire protection HP', _fmt(row['fire_protection_hp'], 0) if row['fire_protection_hp'] is not None else None)
            add('物理材质', 'Physical material', row['physical_material'] or None)
            if category == '爆炸反应装甲（ERA）':
                add('ERA 适配', 'ERA handling', '按装甲等级与附加防护等效计算；已计入动能/化学能防护')
            elif category == '非爆炸反应装甲（NERA）':
                add('NERA 适配', 'NERA handling', '非爆炸反应装甲；按累积质量系数计算化学能等效')
            row['details'] = details
            out.append(row)
        for k, v in node.items():
            if not isinstance(v, dict):
                continue
            key = str(k)
            if key in classes and not any(not isinstance(x, dict) for x in v.values()):
                for ck, cv in v.items():
                    if isinstance(cv, dict):
                        walk(cv, path + [key, str(ck)], key)
                continue
            walk(v, path + [key], cls)
    walk(dp, [], '')
    out.sort(key=lambda r: -float(r.get('_t') or 0))
    for item in out:
        item.pop('_t', None)
    return out


def _flatten_rows(node, section, out, prefix='', depth=0, max_depth=4):
    if depth > max_depth:
        if prefix:
            out.append({'section': section, 'label': _cn_key(prefix), 'value': '…（层级过深已省略）'})
        return
    if isinstance(node, dict):
        for k, v in node.items():
            p = (prefix + '.' + str(k)) if prefix else str(k)
            _flatten_rows(v, section, out, p, depth + 1, max_depth)
    elif isinstance(node, list):
        if not node:
            out.append({'section': section, 'label': _cn_key(prefix), 'value': '[]'})
        elif all(not isinstance(x, (dict, list)) for x in node) and len(node) <= 8:
            out.append({'section': section, 'label': _cn_key(prefix),
                        'value': ', '.join(_fmt(x) if isinstance(x, float) else str(x) for x in node)})
        else:
            out.append({'section': section, 'label': _cn_key(prefix), 'value': '[%d 项]' % len(node)})
            for i, v in enumerate(node[:4]):
                _flatten_rows(v, section, out, prefix + '[%d]' % i, depth + 1, max_depth)
    elif node is not None:
        out.append({'section': section, 'label': _cn_key(prefix),
                    'value': _fmt(node, 2) if isinstance(node, float) else str(node)})


_FIELD_CN = {
    'bulletName': '弹药名', 'bulletType': '弹种', 'mass': '质量', 'speed': '初速',
    'maxDistance': '最大距离', 'caliber': '口径', 'length': '长度',
    'wingAreaMult': '翼面积系数', 'warheadMass': '战斗部质量',
    'maxSpeed': '最大速度', 'minSpeed': '最小速度', 'explosiveType': '炸药类型',
    'explosiveMass': '装药质量', 'Cx': '阻力系数', 'normalizationPreset': '转正预设',
    'ricochetPreset': '跳弹预设', 'groundRicochetPreset': '地面跳弹预设',
    'secondaryShattersPreset': '二次破片预设', 'slopeEffectPreset': '倾斜效应预设',
    'stabilityThreshold': '稳定阈值', 'stabilityCaliberToArmorThreshold': '稳定口径装甲阈值',
    'stabilityReductionAfterRicochet': '跳弹后稳定衰减',
    'stabilityReductionAfterPenetration': '穿甲后稳定衰减',
    'fuseDelayDist': '引信延迟距离', 'explodeTreshold': '爆炸阈值',
    'explosionPatchRadius': '爆炸半径', 'rendinstDamageRadius': '建筑毁伤半径',
    'explodeOnRendinst': '对建筑爆炸', 'hitPowerMult': '伤害倍率',
    'timeFuseDistanceError': '时间引信误差', 'timeFuseDistanceOffset': '时间引信偏移',
    'explosionInAir': '空中爆炸', 'canChangeFuseMode': '可切换引信',
    'relativeVelHitShift': '相对速度伤害偏移', 'selfDestructionFx': '自毁特效',
    'groundCollisionEffect': '地面碰撞特效', 'ricochetEffect': '跳弹特效',
    'waterCollisionEffect': '水面碰撞特效', 'waterRicochetEffect': '水面跳弹特效',
    'groundRicochetEffect': '地面跳弹特效', 'stabilityRicochetModifier': '跳弹稳定修正',
    'cartridgeCaseModelName': '弹壳模型', 'gbufferModelName': 'GBuffer 模型',
    'shellAnimation': '弹壳动画', 'explodeArmorPower': '爆炸穿深',
    'explodeRadius': '爆炸半径', 'nearArmorPower': '近距穿深',
    'midArmorPower': '中距穿深', 'farArmorPower': '远距穿深',
    'nearHitPower': '近距伤害', 'midHitPower': '中距伤害', 'farHitPower': '远距伤害',
    'guidanceType': '制导类型', 'warmUpTime': '预热时间', 'workTime': '工作时间',
    'breakLockMaxTime': '脱锁时间', 'lockMode': '锁定模式',
    'uncageBeforeLaunch': '发射前解锁', 'permanentlyActivated': '导引头常开',
    'inertialNavigation': '惯性导航', 'inertialNavigationMandatory': '强制惯性导航',
    'useTargetVel': '使用目标速度', 'lockDistance': '锁定距离',
    'afterLaunchSpeedUp': '发射后加速', 'lockAfterLaunch': '发射后锁定',
    'reacquireTarget': '重新捕获', 'inertialGuidance': '惯性制导',
    'orientationAutopilot': '姿态自动驾驶', 'guidanceAutopilot': '制导自动驾驶',
    'loftEnabled': '高抛弹道', 'loftElevation': '高抛角',
    'loftTargetElevation': '高抛目标仰角', 'baseIndSpeed': '指示速度基准',
    'propNavMult': '比例导引系数', 'reqAccelMax': '需用加速度',
    'targetSignatureType': '目标特征类型', 'rangeMax': '最大距离',
    'minAngleToSun': '最小太阳角', 'allowOffsetAim': '允许偏移瞄准',
    'prolongationTimeMax': '抗干扰保持/闭眼时间', 'fov': '视场',
    'gateWidth': '缩圈门宽', 'bandMaskToReject': '波段掩蔽排除（闭眼）',
    'surfaceAsTarget': '地面目标', 'targetsResolution': '目标分辨（格栅抗干扰）',
    'lockAngleMax': '最大锁定角', 'angleMax': '最大离轴角',
    'rateMax': '最大跟踪角速度', 'designationSourceType': '指示来源',
    'constantDesignationSourceType': '固定指示来源',
    'signalRelRejectedTreshold': '信号拒绝阈值',
    'rejectionReactionTime': '干扰拒绝反应时间',
    'filterAlpha': '滤波 Alpha', 'filterBetta': '滤波 Beta',
    'backGroundFactor': '背景系数', 'active': '主动', 'semiActive': '半主动',
    'passive': '被动', 'band': '波段', 'sideLobesAttenuation': '旁瓣衰减',
    'multipathEffect': '多径效应', 'dopplerSpeed': '多普勒速度',
    'dopplerSpeedGate': '多普勒速度门', 'distGate': '距离门',
    'angleGateRate': '角度门速率', 'mainBeamNotchWidth': '主波束盲区宽度',
    'mainBeamNotchMaxElevation': '主波束盲区最大俯仰', 'groundClutter': '地杂波',
    'scanHalfSector': '扫描半扇区', 'scanPeriod': '扫描周期',
    'lockTime': '锁定时间', 'designationAngle': '指示角',
    'rangeBand0': '距离档 0', 'rangeBand1': '距离档 1', 'rangeBand2': '距离档 2',
    'rangeBand3': '距离档 3', 'rangeBand4': '距离档 4', 'rangeBand5': '距离档 5',
    'rangeBand6': '距离档 6', 'rangeBand7': '距离档 7', 'rangeBand8': '距离档 8',
    'chartShootElevation': '射表仰角', 'chartStaticElevation': '射表固定仰角',
    'useStartSpeed': '使用初速', 'price': '价格', 'statType': '统计类型',
    'maxDeltaAngle': '最大偏差角', 'shellAnimChar': '弹壳动画角色',
    'offsetForDemonstration': '展示偏移', 'CxK': '阻力系数 CxK',
    'finsAoaHor': '水平尾翼迎角', 'finsAoaVer': '垂直尾翼迎角',
    'finsLatAccel': '尾翼横向加速度', 'distFromCmToStab': '质心到稳定面距离',
    'massEnd': '末端质量', 'timeFire': '燃烧时间', 'fireDelay': '发射延迟',
    'timeLife': '寿命', 'startSpeed': '起始速度', 'endSpeed': '末端速度',
    'machMax': '最大马赫数', 'force': '推力', 'force1': '二级推力',
    'thrustVectoringAngle': '矢量喷口角', 'dragCx': '阻力系数',
    'opticSightFov': '光学瞄具视场', 'isHasLaserChannel': '激光通道',
    'isHasTVChannel': '电视通道', 'hasProximityFuse': '近炸引信',
    'nearArmorPower': '近距穿深', 'midArmorPower': '中距穿深',
    'farArmorPower': '远距穿深', 'nearHitPower': '近距伤害',
    'midHitPower': '中距伤害', 'farHitPower': '远距伤害',
    'explosionPatchRadius': '爆炸半径', 'rendinstDamageRadius': '建筑毁伤半径',
    'guidance': '制导段', 'seeker': '导引头', 'mesh': '模型',
    'collisions': '碰撞效果', 'fx': '特效', 'sound': '音效',
    'model': '模型', 'animation': '动画', 'skin': '涂装',
    'damage': '伤害', 'armor': '装甲', 'ammo': '弹药',
    'bullet': '炮弹', 'rocket': '火箭', 'bomb': '炸弹',
    'hitFx': '命中特效', 'pierceFx': '穿透特效', 'ricochetFx': '跳弹特效',
    'groundFx': '地面特效', 'waterFx': '水面特效', 'explosionFx': '爆炸特效',
    'traceFx': '弹道特效', 'fireFx': '开火特效', 'muzzleFx': '炮口特效',
    'weapon': '武器', 'weapon_presets': '武器预设', 'loadout': '挂载',
    'slot': '挂点', 'trigger': '触发', 'triggerGroup': '触发组',
    'bullets': '携弹量', 'shotFreq': '射速', 'fireRate': '射速',
    'hp': '生命值', 'armorThickness': '装甲厚度', 'armorThrough': '穿透阈值',
    'armorClass': '装甲类型', 'fireProtectionHp': '防火抑爆生命值',
    'genericDamageMult': '通用伤害倍率', 'restrainDamage': '抑制伤害',
    'stopChanceOnDeadPart': '部件击毁停转概率', 'ratio': '比例',
    'onHit': '命中时', 'onKill': '击毁时', 'time': '时间',
    'prop': '属性', 'intg': '积分项', 'diff': '微分项', 'intgLim': '积分限幅',
    'createSecondaryShatters': '生成二次破片', 'countPortion': '破片比例',
    'radius': '半径', 'radiusScale': '半径系数', 'timeOut': '超时',
    'useRealShatters': '真实破片模型', 'realShattersSplicing': '真实破片拼接',
    'damageType': '伤害类型', 'minDistance': '最小距离', 'loadFactorMax': '最大过载',
    'shellCollision': '弹壳碰撞', 'distanceFuse': '距离引信',
    'explosionEffect': '爆炸效果', 'visualShattersWaterOffset': '水面破片视觉偏移',
    'visualShattersGroundOffset': '地面破片视觉偏移', 'fireEffect': '开火效果',
    'smokeEffect': '烟雾效果', 'smokeEffect2': '二级烟雾效果', 'hazeEffect': '热霾效果',
    'endSmokeViscosity': '末端烟雾黏度', 'effectOffset': '特效偏移',
    'guidanceSfx': '制导音效', 'Empty': '空重', 'Fuel': '燃料',
    'blk': '文件', 'name': '名称', 'image': '图像', 'sound_pathStudio': '录音棚音效',
    'sound_inside': '车内音效', 'hidableInViewer': '查看器可隐藏',
    'ignoreSolidDimension': '忽略实体尺寸', 'fireParamsPreset': '开火参数预设',
    'mod1': '改装 1', 'mod2': '改装 2', 'mod3': '改装 3',
}

_FIELD_CN.update({
    'tier': '等级',
    'amountPerTier': '每级数量',
    'penetrationScale': '穿深系数',
    'damageScale': '伤害系数',
    'angles': '角度',
    'velRange': '速度范围',
    'altRange': '高度范围',
    'distRange': '距离范围',
    'recoilMultiplier': '后坐力倍率',
    'isUnit': '是否单位',
    'priority': '优先级',
    'relativeVelArmorShift': '相对速度装甲偏移',
    'genericArmorQuality': '通用装甲质量',
    'cumulativeArmorQuality': '累计装甲质量',
    'groundRangeRange': '地面距离范围',
    'modClass': '改装类别',
    'preset_cost': '预设费用',
    'tracer': '曳光',
    'pnt': '点',
    'source_preset': '来源预设',
    'HitPower0m': '伤害倍率 0m',
    'HitPower1000m': '伤害倍率 1000m',
    'HitPower10000m': '伤害倍率 10000m',
    'defaultYaw': '默认偏航',
    'defaultPitch': '默认俯仰',
    'speedYaw': '偏航速度',
    'speedPitch': '俯仰速度',
    'yaw': '偏航',
    'pitch': '俯仰',
    'deviation': '偏差',
    'pressureDamage': '超压伤害',
    'RPM': '转速',
    'WaterTemperature': '水温',
    'OilTemperature': '油温',
    'minTime': '最短时间',
    'maxTime': '最长时间',
    'fromRPM': '起始转速',
    'toRPM': '结束转速',
    'fromSuperchargerRPM': '增压器起始转速',
    'toSuperchargerRPM': '增压器结束转速',
    'Flaps': '襟翼',
    'bombGun': '炸弹挂架',
    'cannon': '机炮',
    'weaponType': '武器类型',
    'bUseHookAsRel': '使用挂钩作为释放点',
    'emitColor': '发射颜色',
    'emitI': '发射强度',
    'emitR': '发射半径',
    'emitTime': '发射时间',
    'aimMinDist': '最小瞄准距离',
    'aimMaxDist': '最大瞄准距离',
    'bEnablePause': '启用暂停',
    'bulletsCluster': '弹丸散布',
    'fxMultipleSpawn': '多重特效生成',
    'demarrePenetrationK': '德马尔穿透系数 K',
    'demarreSpeedPow': '德马尔速度指数',
    'demarreMassPow': '德马尔质量指数',
    'demarreCaliberPow': '德马尔口径指数',
    'Type': '类型',
    'cumulativeDamageMult': '累计伤害倍率',
    'shouldCollideWithRendinsts': '与场景物件碰撞',
    'isBulletBelt': '弹链',
    'isAam': '空空导弹',
    'reqModification': '需要改装',
    'antiTankBomb': '反坦克炸弹',
    'gunnerDm': '炮手伤害模型',
    'verDriveDm': '垂直驱动伤害模型',
    'horDriveDm': '水平驱动伤害模型',
    'resolution': '分辨率',
    'noiseFactor': '噪声系数',
    'maxDeltaAngleVertical': '垂直最大偏差角',
    'reloadTime': '装填时间',
    'bulletsCartridge': '弹壳数',
    'fxType': '特效类型',
    'fxGroundDust': '地面尘土特效',
    'fxGrassDust': '草地尘土特效',
    'fxSandDust': '沙地尘土特效',
    'fxSnowDust': '雪地尘土特效',
    'fxConcreteDust': '混凝土尘土特效',
    'fxWaterShockWave': '水面冲击波特效',
    'CenterOfGravity': '重心',
    'AdvancedMass': '高级质量',
    'ChainfireTime': '连发时间',
    'DelayAfterShoot': '射击后延迟',
    'accuracyAir': '对空精度',
    'accuracyGnd': '对地精度',
    'errMeasureVel': '测速误差',
    'errMeasureVelFast': '快速测速误差',
    'errMeasureVelFwdShift': '前向测速偏移误差',
    'errMeasureVelDir': '测速方向误差',
    'errTargettingOn100kmph': '100km/h 目标误差',
    'errTargetting': '目标误差',
    'attackMaxDist': '最大攻击距离',
    'trail': '尾迹',
    'bulletCount': '弹数',
    'onHitChanceMultExplFuel': '命中爆炸燃料概率倍率',
    'Throttle': '油门',
    'emitter': '发射器',
    'fresnel': '菲涅尔',
    'useEmitter': '使用发射器',
    'traceFreq': '跟踪频率',
    'container': '容器',
    'head': '头部',
    'gun': '火炮',
    'node': '节点',
    'preset': '预设',
    'barrelDP': '炮管伤害模型',
    'fireConeAngle': '射界锥角',
    'mod1': '改装 1',
    'mod2': '改装 2',
    'mod3': '改装 3',
})


def _cn_key(path):
    key = re.sub(r'\[\d+\]$', '', str(path).split('.')[-1])
    cn = _FIELD_CN.get(key)
    return (cn + ' / ' + key) if cn else key


def _deep_rows(node, section, out, prefix='', depth=0, max_depth=15,
               max_items=16, max_rows=500, start=None):
    """Flatten nested BLK data for detail pages, keeping deep fields.

    The regular _flatten_rows() is deliberately shallow so table cells stay
    readable.  Detail pages want everything, including fields such as
    bullet.cartridgeCaseModelName, seeker IRCCM parameters and nested tables.
    """
    if start is None:
        start = len(out)
    if len(out) - start >= max_rows:
        return
    if depth > max_depth:
        if prefix:
            out.append({'section': section, 'label': _cn_key(prefix), 'value': '…（超过最大深度）'})
        return
    if isinstance(node, dict):
        for k, v in node.items():
            if len(out) - start >= max_rows:
                return
            p = (prefix + '.' + str(k)) if prefix else str(k)
            _deep_rows(v, section, out, p, depth + 1, max_depth,
                       max_items, max_rows, start)
    elif isinstance(node, list):
        if not node:
            out.append({'section': section, 'label': _cn_key(prefix), 'value': '[]'})
        elif all(not isinstance(x, (dict, list)) for x in node) and len(node) <= max_items:
            out.append({'section': section, 'label': _cn_key(prefix),
                        'value': ', '.join(_fmt(x) if isinstance(x, float) else str(x) for x in node)})
        else:
            out.append({'section': section, 'label': _cn_key(prefix), 'value': '[%d 项]' % len(node)})
            for i, v in enumerate(node[:max_items]):
                if len(out) - start >= max_rows:
                    return
                _deep_rows(v, section, out, prefix + '[%d]' % i, depth + 1,
                           max_depth, max_items, max_rows, start)
    elif node is not None:
        out.append({'section': section, 'label': _cn_key(prefix),
                    'value': _fmt(node, 2) if isinstance(node, float) else str(node)})


def _irccm_info(guidance):
    """Extract IR/optical seeker counter-countermeasure (IRCCM) fields.

    War Thunder does not store an explicit "IRCCM" node; the behaviour is
    driven by the opticalSeeker fields below.  gateWidth is the shrinking
    field-of-view gate, targetsResolution is the gate/grid target resolution
    mode, bandMaskToReject is the seeker "closing its eyes" band mask, and
    prolongationTimeMax limits how long the seeker can stay in that state.
    """
    seeker = _seeker_info(guidance)
    if not seeker:
        return None
    type_key = str(seeker.get('seeker_type') or '')
    sig = str(seeker.get('targetSignatureType') or '').lower()
    is_ir = ('infra' in sig) or ('ir' in type_key.lower()) or ('optical' in type_key.lower())

    def val(k):
        v = seeker.get(k)
        if v is None or v == '' or v == []:
            return None
        if isinstance(v, bool):
            return '是 / Yes' if v else '否 / No'
        if isinstance(v, float):
            return _fmt(v, 2)
        return str(v)

    rows = []
    add = lambda label, k: rows.append({'label': label, 'value': val(k)}) if val(k) is not None else None
    if is_ir:
        add('红外特征 / IR signature', 'targetSignatureType')
        add('导引头视场 / Seeker FOV', 'fov')
        add('缩圈门宽 / Gate width', 'gateWidth')
        add('目标分辨（格栅）/ Targets resolution', 'targetsResolution')
        add('波段掩蔽（闭眼）/ Band mask', 'bandMaskToReject')
        add('抗干扰保持/闭眼时间 / Prolongation', 'prolongationTimeMax')
        add('信号拒绝阈值 / Rejection threshold', 'signalRelRejectedTreshold')
        add('干扰拒绝反应 / Rejection reaction', 'rejectionReactionTime')
        add('最小太阳角 / Min sun angle', 'minAngleToSun')
        add('最大锁定角 / Lock angle max', 'lockAngleMax')
        add('最大离轴角 / Angle max', 'angleMax')
        add('最大跟踪角速度 / Rate max', 'rateMax')
        add('地面目标 / Surface target', 'surfaceAsTarget')
        add('地面载具目标 / Ground vehicles', 'groundVehiclesAsTarget')
        add('允许偏移瞄准 / Offset aim', 'allowOffsetAim')
    else:
        add('雷达波段 / Band', 'band')
        add('主动 / Active', 'active')
        add('半主动 / Semi-active', 'semiActive')
        add('旁瓣衰减 / Side lobes', 'sideLobesAttenuation')
        add('多径效应 / Multipath', 'multipathEffect')
        add('多普勒速度门 / Doppler gate', 'dopplerSpeedGate')
        add('距离门 / Distance gate', 'distGate')
        add('角度门速率 / Angle gate rate', 'angleGateRate')
        add('主波束盲区 / Main beam notch', 'mainBeamNotchWidth')
        add('地杂波 / Ground clutter', 'groundClutter')
        add('锁定时间 / Lock time', 'lockTime')

    modes = []
    if seeker.get('fov') is not None:
        modes.append('导引头视场 %s°' % val('fov'))
    if seeker.get('gateWidth') is not None:
        modes.append('缩圈/视场门收紧（%s°）' % val('gateWidth'))
    if _truthy(seeker.get('targetsResolution')):
        modes.append('格栅目标分辨抗干扰')
    if seeker.get('bandMaskToReject') not in (None, 0, 0.0):
        modes.append('闭眼/波段遮蔽（%s）' % val('bandMaskToReject'))
    if seeker.get('prolongationTimeMax') is not None:
        modes.append('抗干扰保持 %s' % val('prolongationTimeMax'))
    if seeker.get('rejectionReactionTime') is not None:
        modes.append('干扰反应 %s s' % val('rejectionReactionTime'))
    if seeker.get('rateMax') is not None:
        modes.append('缩圈/跟踪角速度上限 %s°/s' % val('rateMax'))
    return {'is_ir': is_ir, 'seeker': type_key, 'rows': rows,
            'text': ' · '.join(modes) if modes else '无显式抗干扰字段'}


def _weapon_slot_map(unit_root):
    """Map low-level WeaponPreset names (slot presets) to their weapon entries.

    Aircraft high-level loadouts only store slot + preset names; the actual
    weapon BLK paths live in WeaponSlots.WeaponSlot[].WeaponPreset.
    """
    slots = None
    if isinstance(unit_root, dict):
        ws = unit_root.get('WeaponSlots')
        if isinstance(ws, dict):
            slots = ws.get('WeaponSlot')
    if isinstance(slots, dict):
        slots = [slots]
    out = {}
    for s in (slots or []):
        if not isinstance(s, dict):
            continue
        wp = s.get('WeaponPreset')
        if isinstance(wp, list):
            plist = wp
        elif isinstance(wp, dict):
            plist = [wp]
        else:
            plist = []
        for pr in plist:
            if not isinstance(pr, dict):
                continue
            name = str(pr.get('name') or '')
            items = pr.get('Weapon')
            if isinstance(items, dict):
                items = [items]
            elif not isinstance(items, list):
                items = []
            slot_index = s.get('index', s.get('slot'))
            if name:
                out[name] = {'slot': slot_index, 'icon': pr.get('iconType'),
                             'items': [dict(it) for it in items if isinstance(it, dict)]}
    return out


def _preset_entries(gd, unit_root):
    """Yield entries for every weapon preset of a unit.

    Aircraft presets reference other presets by name (slot + preset); ground
    vehicle presets usually carry a direct blk path (or are empty, with all
    weapons already listed in commonWeapons).
    """
    wp = unit_root.get('weapon_presets') if isinstance(unit_root, dict) else None
    presets = wp.get('preset') if isinstance(wp, dict) else None
    if isinstance(presets, dict):
        presets = [presets]
    out = []
    for p in (presets or []):
        if not isinstance(p, dict):
            continue
        name = str(p.get('name') or '')
        proot = gd.get_root(p.get('blk'))
        if not isinstance(proot, dict):
            continue
        items = proot.get('Weapon')
        if isinstance(items, dict):
            items = [items]
        elif not isinstance(items, list):
            items = []
        for it in items:
            if not isinstance(it, dict):
                continue
            e = dict(it)
            e['source_preset'] = name
            out.append(e)
    return out


def _find_common_weapon_entries(node, out, depth=0):
    """Recursively collect commonWeapons.Weapon blocks from modifications."""
    if depth > 12:
        return
    if isinstance(node, dict):
        cw = node.get('commonWeapons')
        if isinstance(cw, dict):
            for w in _weapon_list_from_root({'commonWeapons': cw}):
                out.append(w)
        for v in node.values():
            _find_common_weapon_entries(v, out, depth + 1)
    elif isinstance(node, list):
        for v in node:
            _find_common_weapon_entries(v, out, depth + 1)


def _collect_weapons(gd, unit_root, include_modifications=False):
    """Return (weapon entries, preset names, loadouts).

    Aircraft use two levels of presets: a high-level loadout file names
    (slot, preset) pairs, and the actual weapons are defined inside
    WeaponSlots.WeaponSlot[].WeaponPreset.  Expand both levels so that all
    AIM-9/AIM-120/AGM/bomb variants show up, not only the default preset.
    """
    slot_map = _weapon_slot_map(unit_root)
    entries = _weapon_list_from_root(unit_root)
    for e in entries:
        e.setdefault('source_preset', 'common')
    preset_names = []
    loadouts = []
    wp = unit_root.get('weapon_presets') if isinstance(unit_root, dict) else None
    presets = wp.get('preset') if isinstance(wp, dict) else None
    if isinstance(presets, dict):
        presets = [presets]
    for p in (presets or []):
        if not isinstance(p, dict):
            continue
        nm = str(p.get('name') or '')
        if nm:
            preset_names.append(nm)

    def slot_items(preset_name, source_preset, slot_hint=None):
        sp = slot_map.get(str(preset_name or ''))
        if not sp:
            return []
        out = []
        for it in sp.get('items') or []:
            x = dict(it)
            x['source_preset'] = source_preset
            x['preset'] = str(preset_name)
            if slot_hint is not None:
                x['slot'] = slot_hint
            elif x.get('slot') is None:
                x['slot'] = sp.get('slot')
            out.append(x)
        return out

    for e in _preset_entries(gd, unit_root):
        if str(e.get('blk') or ''):
            entries.append(e)
        else:
            entries.extend(slot_items(e.get('preset'), e.get('source_preset'), e.get('slot')))

    if include_modifications:
        mods = unit_root.get('modifications') if isinstance(unit_root, dict) else None
        if isinstance(mods, dict):
            for mod_name, mod_val in mods.items():
                found = []
                _find_common_weapon_entries(mod_val, found)
                for w in found:
                    x = dict(w)
                    x['source_preset'] = 'modification:' + str(mod_name)
                    x.setdefault('preset', '')
                    entries.append(x)

    by_preset = {}
    for e in entries:
        nm = str(e.get('source_preset') or '')
        if not nm or nm == 'common':
            continue
        by_preset.setdefault(nm, []).append(e)

    def describe(e):
        wname = str(e.get('blk') or '')
        ref = str(e.get('preset') or '')
        if not wname and ref:
            sp = slot_map.get(ref)
            if sp and sp.get('items'):
                wname = str(sp['items'][0].get('blk') or '')
        resolved = gd.resolve_weapon(wname) or wname
        kind = ''
        if resolved:
            wr = gd.get_root(resolved)
            if isinstance(wr, dict):
                kind = {'missile': '导弹', 'bomb': '炸弹', 'gun': '机炮/火炮'}[_weapon_kind(wr)]
        return resolved, kind

    for nm in preset_names:
        items = []
        for e in by_preset.get(nm, []):
            ref = str(e.get('preset') or '')
            group = [e]
            if not str(e.get('blk') or '') and ref in slot_map:
                group = slot_items(ref, nm, e.get('slot'))
            for w in group:
                resolved, kind = describe(w)
                items.append({'slot': w.get('slot'), 'preset': str(w.get('preset') or ''),
                              'weapon': os.path.splitext(os.path.basename(resolved))[0] if resolved else '',
                              'weapon_blk': resolved, 'kind': kind})
        if items:
            loadouts.append({'name': nm, 'items': items})

    seen = set()
    uniq = []
    for e in entries:
        wblk = str(e.get('blk') or '')
        if not wblk:
            wblk = gd.resolve_weapon(e.get('preset')) or ''
        key = wblk + '|' + str(e.get('trigger') or '')
        if not wblk or key in seen:
            continue
        seen.add(key)
        e = dict(e)
        e['blk'] = wblk
        uniq.append(e)
    return uniq, preset_names, loadouts


def _bullet_from_dict(b, gd=None, light=False):
    if not isinstance(b, dict):
        return None
    # Gun-launched ATGMs keep their warhead/motor data in a nested rocket dict.
    if isinstance(b.get('rocket'), dict):
        for _rk, _rv in b['rocket'].items():
            b.setdefault(_rk, _rv)
    name = b.get('bulletName') or b.get('bulletType') or 'bullet'
    cal = _num(b.get('caliber'))
    d = {
        'name': str(name),
        'type': str(b.get('bulletType') or ''),
        'type_cn': _bullet_type_cn(b.get('bulletType')),
        'mass_kg': _num(b.get('mass')),
        'speed_ms': _num(b.get('speed')),
        'caliber_mm': (cal * 1000.0) if cal is not None else None,
        'explosive_mass_g': ((_num(b.get('explosiveMass')) or 0.0) * 1000.0)
                            if _num(b.get('explosiveMass')) is not None else None,
        'explosive_type': str(b.get('explosiveType') or ''),
        'hit_power': _num(b.get('hitPower')),
        'max_distance_m': _num(b.get('maxDistance')),
        'bullet_count': _num(b.get('bulletCount')),
        'cx': _num(b.get('Cx')),
        'normalization_preset': str(b.get('normalizationPreset') or ''),
        'ricochet_preset': str(b.get('ricochetPreset') or ''),
        'ground_ricochet_preset': str(b.get('groundRicochetPreset') or ''),
        'secondary_shatter_preset': str(b.get('secondaryShattersPreset') or ''),
        'cumulative_shatter_preset': str(b.get('cumulativeSecondaryShattersPreset') or ''),
        'slope_effect_preset': str(b.get('slopeEffectPreset') or ''),
        'stability_threshold': _num(b.get('stabilityThreshold')),
        'stability_ca_threshold': _num(b.get('stabilityCaliberToArmorThreshold')),
        'stability_reduction_ricochet': _num(b.get('stabilityReductionAfterRicochet')),
        'stability_reduction_penetration': _num(b.get('stabilityReductionAfterPenetration')),
        'fuse_delay_m': _num(b.get('fuseDelayDist')),
        'explode_threshold': _num(b.get('explodeTreshold')),
        'explosion_patch_radius_m': _num(b.get('explosionPatchRadius')),
        'rendinst_damage_radius_m': _num(b.get('rendinstDamageRadius')),
        'explode_on_rendinst': _truthy(b.get('explodeOnRendinst')),
    }
    # --- distance armour table (AP / APDS / APFSDS / SAP) -----------------
    ap_rows = _armorpower_rows(b)
    if ap_rows:
        d['armorpower_table'] = ap_rows
        d['armorpower_text'] = ' · '.join('%sm:%smm' % (_fmt(r['distance_m'], 0), _fmt(r['armor_mm'], 1))
                                          for r in ap_rows)
        d['armor_at_0m_mm'] = ap_rows[0]['armor_mm'] if abs(ap_rows[0]['distance_m']) < 0.01 else None
        d['armor_first_mm'] = ap_rows[0]['armor_mm']
        d['armor_first_distance_m'] = ap_rows[0]['distance_m']
    cum = b.get('cumulativeDamage')
    if isinstance(cum, dict):
        d['armor_power_mm'] = _num(cum.get('armorPower'))
        d['damage'] = _num(cum.get('damage'))
        d['cumulative_distance_m'] = _num(cum.get('distance'))
        if d.get('armor_power_mm') is not None:
            d['penetration_kind'] = 'chemical'
    dmg = b.get('damage')
    if isinstance(dmg, dict):
        ex = dmg.get('explosive')
        if isinstance(ex, dict):
            d['explosive_radius_m'] = _num(ex.get('radius'))
            d['explosive_offset_m'] = _num(ex.get('offset'))
        sh = dmg.get('shatter')
        if isinstance(sh, dict):
            d['shatter_use_real'] = _truthy(sh.get('useRealShatters'))
            d['shatter_count_portion'] = _num(sh.get('countPortion'))
            seg = sh.get('segment')
            if isinstance(seg, list):
                d['shatter_segments'] = len(seg)
                d['shatter_segment_detail'] = []
                for s in seg:
                    if not isinstance(s, dict):
                        continue
                    d['shatter_segment_detail'].append({
                        'angles': s.get('angles'),
                        'count_portion': _num(s.get('countPortion')),
                        'penetration_scale': _num(s.get('penetrationScale')),
                        'damage_scale': _num(s.get('damageScale')),
                        'radius_scale': _num(s.get('radiusScale')),
                    })
                d['shatter_segment_angles'] = [s.get('angles') for s in seg[:8] if isinstance(s, dict)]
        kin = dmg.get('kinetic')
        if isinstance(kin, dict):
            work = _num(kin.get('lanzOdermattWorkingLength'))
            dens = _num(kin.get('lanzOdermattDensity'))
            dcal = _num(b.get('damageCaliber')) or _num(b.get('ballisticCaliber'))
            if work is not None:
                d['penetrator_length_mm'] = work
                d['penetration_kind'] = 'kinetic'
            if dens is not None:
                d['penetrator_density_kgm3'] = dens
            if dcal is not None:
                d['penetrator_diameter_mm'] = dcal * 1000.0
            if kin.get('lanzOdermattMaterial'):
                d['penetrator_material'] = str(kin.get('lanzOdermattMaterial'))
            for k in ('demarrePenetrationK', 'demarreSpeedPow', 'demarreMassPow', 'demarreCaliberPow'):
                if _num(kin.get(k)) is not None:
                    d[k] = _num(kin.get(k))
    st = b.get('stability')
    if isinstance(st, dict):
        pr = st.get('penetrationReduction')
        if isinstance(pr, dict) and isinstance(pr.get('pnt'), list):
            parts = []
            for item in pr['pnt']:
                if isinstance(item, list) and len(item) >= 2 and _num(item[0]) is not None:
                    parts.append('%s°→%s' % (_fmt(_num(item[0]), 0), _fmt(_num(item[1]), 2)))
            if parts:
                d['penetration_reduction'] = '穿深衰减 ' + ', '.join(parts)
        if _num(st.get('precessionDamping')) is not None:
            d['precession_damping'] = _num(st.get('precessionDamping'))
    hp = b.get('hitpower')
    if isinstance(hp, dict):
        d['hitpower'] = hp
        pairs = []
        for k, v in hp.items():
            m = re.match(r'HitPower(\d+)m', str(k))
            if m and isinstance(v, list) and v:
                pairs.append((_num(v[1]) if len(v) > 1 else _num(m.group(1)), _num(v[0])))
        pairs.sort(key=lambda x: x[0] if x[0] is not None else 0)
        if pairs:
            d['hitpower_text'] = ' · '.join('%sm:%s' % (_fmt(dist, 0), _fmt(mult, 2)) for dist, mult in pairs)
    sab = b.get('sabot')
    if isinstance(sab, dict):
        d['sabot'] = {
            'name': str(sab.get('bulletName') or ''),
            'mass_kg': _num(sab.get('mass')),
            'caliber_mm': (_num(sab.get('caliber')) or 0.0) * 1000.0 if _num(sab.get('caliber')) is not None else None,
            'speed_ms': _num(sab.get('speed')),
            'max_distance_m': _num(sab.get('maxDistance')),
            'segment_count': _num(sab.get('segmentCount')),
        }
    if light:
        return d
    # --- fuses / proximity / post-penetration effects ---------------------
    prox = _proximity_fuse_info(b)
    fused = _fuse_info(b, prox)
    secondary = _shatter_info(gd, d.get('secondary_shatter_preset')) if gd else None
    effect = _effect_info(b, fused, prox, secondary)
    d['fuse_text'] = fused['text']
    d['fuse'] = fused
    d['proximity_fuse'] = prox
    d['effect_text'] = effect['text']
    d['effect'] = effect
    d['breach_cone_deg'] = effect.get('breach_cone_deg')
    d['pressure'] = effect.get('pressure')
    d['penetration_mode'] = _penetration_mode(b, ap_rows)
    if secondary:
        d['secondary_shatter_text'] = secondary.get('text') or ''
        d['secondary_shatter_sections'] = secondary.get('sections') or []
    # ricochet tables (main + ground)
    if gd:
        ri = _ricochet_info(gd, d.get('ricochet_preset'))
        rgi = _ricochet_info(gd, d.get('ground_ricochet_preset'))
        if ri:
            d['ricochet_text'] = ri.get('text') or ''
            d['ricochet_tables'] = ri.get('tables') or []
        if rgi:
            d['ground_ricochet_text'] = rgi.get('text') or ''
    # readable penetration summary
    pen_bits = []
    if d.get('armor_power_mm') is not None:
        pen_bits.append('化学能 %s mm' % _fmt(d['armor_power_mm'], 0))
    if d.get('armor_first_mm') is not None and d.get('armor_power_mm') is None:
        pen_bits.append('%sm 穿深 %s mm' % (_fmt(d.get('armor_first_distance_m'), 0), _fmt(d['armor_first_mm'], 1)))
    if d.get('penetrator_length_mm') is not None:
        pen_bits.append('动能穿甲体 %s mm%s' % (
            _fmt(d['penetrator_length_mm'], 0),
            (' / Ø%s mm' % _fmt(d['penetrator_diameter_mm'], 1)) if d.get('penetrator_diameter_mm') is not None else ''))
    if not pen_bits:
        mode = d.get('penetration_mode') or ''
        if mode == '动能穿甲':
            pen_bits.append('动能穿甲（穿甲体/公式参数见详情）')
        elif mode:
            pen_bits.append(mode)
    d['penetration_text'] = ' · '.join(pen_bits)
    # --- flat details for the detail page --------------------------------
    details = []
    section = '弹药: ' + str(name)

    def add(label, value):
        if value is None or value == '':
            return
        details.append({'section': section, 'label': label, 'value': str(value)})

    add('弹种 / 类型', '%s（%s）' % (d.get('type_cn') or d.get('type'), d.get('type')))
    add('穿甲方式', d.get('penetration_mode'))
    add('初速 / 质量 / 口径', '%s m/s · %s kg · %s mm' % (
        _fmt(d.get('speed_ms'), 0), _fmt(d.get('mass_kg'), 2), _fmt(d.get('caliber_mm'), 0)))
    if d.get('armorpower_text'):
        add('穿深距离表', d['armorpower_text'])
    if d.get('armor_power_mm') is not None:
        add('化学能穿深', '%s mm（距离 %s m）' % (_fmt(d['armor_power_mm'], 0),
                                                _fmt(d.get('cumulative_distance_m'), 1)))
    if d.get('penetrator_length_mm') is not None:
        add('动能穿甲体', '工作长度 %s mm · Ø%s mm · 密度 %s kg/m³ · %s' % (
            _fmt(d['penetrator_length_mm'], 0), _fmt(d.get('penetrator_diameter_mm'), 1),
            _fmt(d.get('penetrator_density_kgm3'), 0), d.get('penetrator_material') or ''))
    if d.get('penetration_reduction'):
        add('倾斜穿深衰减', d['penetration_reduction'])
    add('引信', d.get('fuse_text'))
    if prox:
        add('近炸引信参数', prox.get('text'))
    if d.get('explosive_mass_g') is not None:
        add('装药', '%s g %s' % (_fmt(d.get('explosive_mass_g'), 0), d.get('explosive_type') or ''))
    if d.get('explosive_radius_m') is not None:
        add('装药爆炸半径', '%s m' % _fmt(d.get('explosive_radius_m'), 2))
    if d.get('pressure') or d.get('effect', {}).get('pressure'):
        add('超压伤害', '有')
    if d.get('effect_text'):
        add('后效 / 破片', d['effect_text'])
    if d.get('breach_cone_deg') is not None:
        add('破片锥角', '%s°' % _fmt(d['breach_cone_deg'], 0))
    if d.get('shatter_segment_detail'):
        add('自然破片段', '%d 段（比例 %s）' % (len(d['shatter_segment_detail']), _fmt(d.get('shatter_count_portion'), 2)))
    if secondary:
        add('二次破片预设', '%s：%s' % (d.get('secondary_shatter_preset'), secondary.get('text')))
        for i, s in enumerate(secondary.get('sections') or []):
            add('二次破片 S%d' % i, '角度 %s · %s · 穿 %s→%s · 伤 %s→%s · 距离 %s m' % (
                s.get('angles'), (('%s 片' % _fmt(s.get('count'), 0)) if s.get('count') is not None else '片数未知'),
                _fmt((s.get('penetration') or [None])[0], 0),
                _fmt((s.get('penetration') or [None, None])[1], 0),
                _fmt((s.get('damage') or [None])[0], 0),
                _fmt((s.get('damage') or [None, None])[1], 0),
                _fmt(s.get('distance_m'), 1)))
    if d.get('ricochet_text'):
        add('跳弹角（主）', d['ricochet_text'])
    if d.get('ground_ricochet_text'):
        add('跳弹角（地面）', d['ground_ricochet_text'])
    if d.get('hitpower_text'):
        add('命中伤害倍率', d['hitpower_text'])
    add('最大射程 / 爆炸阈值', '%s m / %s' % (_fmt(d.get('max_distance_m'), 0), _fmt(d.get('explode_threshold'), 2)))
    # Model / animation references are stored deep inside the bullet block; show
    # them explicitly so the detail page answers "which model does this round use".
    for label, key in (('弹壳模型 / Cartridge case model', 'cartridgeCaseModelName'),
                       ('弹体模型 / GBuffer model', 'gbufferModelName'),
                       ('弹壳动画 / Shell animation', 'shellAnimation'),
                       ('弹壳动画角色 / Shell anim char', 'shellAnimChar')):
        if b.get(key):
            add(label, b.get(key))
    # Keep the original bullet block visible as well: the game stores a lot of
    # deep fields here (cartridgeCaseModelName, gbufferModelName, fuse tables,
    # burst parameters, ...) which the curated rows above do not cover.
    _deep_rows(b, '弹药原始字段: ' + str(name), details, '', 0, 15, 16, 500)
    d['details'] = details
    # hitpower is a damage multiplier table, NOT penetration.  Do not show
    # [1.0, ...] as armour penetration for APFSDS rounds with no armourpower block.
    return d


def _ammo_from_weapon(gd, wblk, light=False):
    """Read all bullet variants from a weapon BLK."""
    wroot = gd.get_root(wblk)
    if not isinstance(wroot, dict):
        return []
    ammo = []
    seen = set()

    def add_item(b, variant):
        item = _bullet_from_dict(b, gd, light=light)
        if item is None:
            return
        item['variant'] = str(variant)
        key = item['name'] + '|' + item['type'] + '|' + str(item.get('speed_ms'))
        if key in seen:
            return
        seen.add(key)
        ammo.append(item)

    for k, v in wroot.items():
        if isinstance(v, list):
            # e.g. gunType97 bullet: [ {...}, {...} ] (belt with several bullet types)
            for i, b in enumerate(v):
                if isinstance(b, dict):
                    add_item(b, k if len(v) == 1 else '%s #%d' % (k, i + 1))
            continue
        if not isinstance(v, dict):
            continue
        bullets = v.get('bullet')
        if isinstance(bullets, list):
            for i, b in enumerate(bullets):
                if isinstance(b, dict):
                    add_item(b, k if len(bullets) == 1 else '%s #%d' % (k, i + 1))
        elif isinstance(bullets, dict):
            add_item(bullets, k)
        elif k == 'bullet' and ('bulletType' in v or 'mass' in v or 'speed' in v):
            add_item(v, k)
    return ammo


def _crew_count(root):
    crew = root.get('tank_crew') if isinstance(root, dict) else None
    if isinstance(crew, dict):
        return len([k for k in crew.keys() if k != 'changeTimeMult'])
    return None


_SENSOR_ROLES = {
    'radar': '雷达',
    'rwr': '雷达告警 (RWR)',
    'mlws': '导弹逼近告警 (MAW)',
    'lws': '激光告警 (LWS)',
    'lds': '激光测距/照射',
    'irst': '红外搜索跟踪 (IRST)',
    'irst_tracker': '红外搜索跟踪 (IRST)',
}


def _km(v, digits=1):
    n = _num(v)
    if n is None:
        return ''
    if abs(n) >= 1000.0:
        return _fmt(n / 1000.0, digits) + ' km'
    return _fmt(n, 0) + ' m'


def _limit_text(v, suffix='°'):
    if isinstance(v, list) and len(v) >= 2:
        return _fmt(_num(v[0]), 0) + ' … ' + _fmt(_num(v[1]), 0) + suffix
    n = _num(v)
    return (_fmt(n, 0) + suffix) if n is not None else ''


def _receiver_coverage(root):
    """Return (count, azimuth coverage, elevation coverage) from receivers."""
    rec = root.get('receivers') if isinstance(root, dict) else None
    items = rec.get('receiver') if isinstance(rec, dict) else None
    if isinstance(items, dict):
        items = [items]
    if not isinstance(items, list) or not items:
        return 0, None, None
    az = 0.0
    el = 0.0
    for it in items:
        if not isinstance(it, dict):
            continue
        az += _num(it.get('azimuthWidth')) or 0.0
        el = max(el, _num(it.get('elevationWidth')) or 0.0)
    return len(items), min(az, 360.0), el


def _sensor_rows(gd, unit_root):
    """Parse the unit's sensors (radar / RWR / MAW / LWS / IRST / laser)."""
    sensors = []
    if not isinstance(unit_root, dict):
        return sensors
    holder = unit_root.get('sensors')
    items = holder.get('sensor') if isinstance(holder, dict) else None
    if isinstance(items, dict):
        items = [items]
    referenced = set()
    for it in (items or []):
        if not isinstance(it, dict):
            continue
        blk = it.get('blk')
        if not blk:
            continue
        # AI-only search radars duplicate the player radar with placeholder ranges.
        if str(blk).lower().endswith('_ai.blk'):
            continue
        referenced.add(str(blk))
        root = gd.get_root(blk)
        if not isinstance(root, dict):
            continue
        typ = str(root.get('type') or '').lower()
        name = str(root.get('name') or os.path.splitext(os.path.basename(str(blk)))[0])
        role = _SENSOR_ROLES.get(typ, typ or '传感器')
        rows = []
        add = lambda label, value: rows.append({'label': label, 'value': value}) if value not in (None, '') else None
        add('类型 / Type', role + ((' · ' + typ) if typ and typ not in role else ''))
        add('文件 / BLK', str(blk))
        if it.get('external'):
            add('安装 / Mount', '外挂吊舱 / external pod')
        if it.get('node'):
            add('挂点 / Node', str(it.get('node')))

        if typ == 'radar':
            add('同时引导目标 / Weapon channels', _num(root.get('weaponTargetsMax')))
            add('导弹数据链通道 / Missile datalink channels', _num(root.get('launchedMissilesPredictedPositionsMax')))
            trans = root.get('transivers')
            if isinstance(trans, dict):
                for mode, tv in trans.items():
                    if not isinstance(tv, dict):
                        continue
                    ant = tv.get('antenna') if isinstance(tv.get('antenna'), dict) else {}
                    parts = []
                    if _num(tv.get('range')) is not None:
                        parts.append('探测 ' + _km(tv.get('range')))
                    if _num(tv.get('rangeMax')) is not None:
                        parts.append('最大 ' + _km(tv.get('rangeMax')))
                    if _num(tv.get('band')) is not None:
                        parts.append('波段 ' + _fmt(_num(tv.get('band')), 0))
                    if _num(ant.get('angleHalfSens')) is not None:
                        parts.append('波束半角 ' + _fmt(_num(ant.get('angleHalfSens')), 1) + '°')
                    if _num(tv.get('power')) is not None:
                        parts.append('功率 ' + _fmt(_num(tv.get('power')), 0) + ' W')
                    add('发射模式 / Transmitter: ' + str(mode), ' · '.join(parts))
            sig = root.get('signals')
            if isinstance(sig, dict):
                for mode in ('mprfSearch', 'hprfSearch', 'hprfVelocitySearch',
                             'mprfTrack', 'hprfTrack', 'mprfAcm', 'mprfTwsTrack', 'hprfTwsTrack',
                             'GTMSearch', 'GTMTrack', 'seaSearch'):
                    sv = sig.get(mode)
                    if not isinstance(sv, dict):
                        continue
                    parts = []
                    d = sv.get('distance') if isinstance(sv.get('distance'), dict) else None
                    if d:
                        parts.append('距离 ' + _km(d.get('minValue')) + '…' + _km(d.get('maxValue')) +
                                     ' 门宽 ' + _km(d.get('width')))
                    ds = sv.get('dopplerSpeed') if isinstance(sv.get('dopplerSpeed'), dict) else None
                    if ds:
                        parts.append('速度门 ' + _fmt(_num(ds.get('minValue')), 0) + '…' +
                                     _fmt(_num(ds.get('maxValue')), 0) + ' m/s，宽 ' +
                                     _fmt(_num(ds.get('width')), 0) + ' m/s')
                    if sv.get('mainBeamNotchWidth') is not None:
                        parts.append('主瓣缺口 ' + _fmt(_num(sv.get('mainBeamNotchWidth')), 0) + '°')
                    if parts:
                        add('信号 / Signal: ' + str(mode), ' · '.join(parts))
            pats = root.get('scanPatterns')
            if isinstance(pats, dict):
                for pname, pv in pats.items():
                    if not isinstance(pv, dict):
                        continue
                    parts = []
                    period = _num(pv.get('period'))
                    if period:
                        parts.append('周期 ' + _fmt(period, 3) + ' s（' + _fmt(1.0 / period, 2) + ' 次/s）')
                    if pv.get('width') is not None:
                        parts.append('扫描宽度 ' + _fmt(_num(pv.get('width')), 1) + '°')
                    if pv.get('barHeight') is not None:
                        parts.append('每条高度 ' + _fmt(_num(pv.get('barHeight')), 1) + '°')
                    if pv.get('barsCount') is not None:
                        parts.append('条数 ' + _fmt(_num(pv.get('barsCount')), 0))
                    if pv.get('azimuthLimits') is not None:
                        parts.append('方位 ' + _limit_text(pv.get('azimuthLimits')))
                    if pv.get('elevationLimits') is not None:
                        parts.append('俯仰 ' + _limit_text(pv.get('elevationLimits')))
                    flags = []
                    if pv.get('tws'):
                        flags.append('TWS')
                    if pv.get('indicate'):
                        flags.append('指示')
                    if flags:
                        parts.append(' '.join(flags))
                    add('扫描模式 / Scan: ' + str(pname), ' · '.join(parts))
            sets = root.get('scanPatternSets')
            if isinstance(sets, dict):
                for sname, sv in sets.items():
                    if isinstance(sv, dict):
                        add('扫描模式组 / Pattern set: ' + str(sname), ', '.join(
                            str(x) for x in sv.values() if not isinstance(x, (dict, list))))
            scopes = root.get('scopeRangeSets')
            if isinstance(scopes, dict):
                for sname, sv in scopes.items():
                    if isinstance(sv, dict):
                        add('显示量程 / Scope range: ' + str(sname), ', '.join(
                            _km(x) for x in sv.values() if _num(x) is not None))
            acm = [n for n in (pats or {}) if 'boresight' in str(n).lower() or 'acm' in str(n).lower()]
            hmd = [n for n in (pats or {}) if 'hmd' in str(n).lower()]
            add('格斗/近距模式 / Dogfight modes', ', '.join(acm))
            add('头瞄模式 / HMD modes', ', '.join(hmd))
            ill = root.get('illuminationTransmitter')
            if isinstance(ill, dict):
                ant = ill.get('antenna') if isinstance(ill.get('antenna'), dict) else {}
                add('连续波照射 / Illumination', '功率 ' + _fmt(_num(ill.get('power')), 0) + ' W' +
                    (' · 波束半角 ' + _fmt(_num(ant.get('angleHalfSens')), 1) + '°'
                     if _num(ant.get('angleHalfSens')) is not None else ''))

        elif typ in ('rwr', 'mlws', 'lws', 'lds'):
            det = (_km(root.get('range')) or _km(root.get('rangeTargetToSpot')) or
                   _km(root.get('rangeOwnerToSpot')))
            det_label = {
                'rwr': '接收/探测距离 / Detection range',
                'mlws': '告警距离 / Warning range',
                'lws': '告警距离 / Warning range',
            }.get(typ, '探测/接收距离 / Detection range')
            add(det_label, det)
            tr = root.get('targetRange')
            if isinstance(tr, list) and len(tr) >= 2:
                add('目标测距范围 / Target range', _km(tr[0]) + ' … ' + _km(tr[1]))
            if root.get('targetRangeFinder') is not None:
                add('测距机 / Range finder', '是' if root.get('targetRangeFinder') else '否')
            dt = root.get('detectTracking')
            if dt is not None:
                if dt:
                    if isinstance(tr, list) and len(tr) >= 2:
                        add('雷达锁定告警距离 / Lock warning range',
                            _km(tr[0]) + ' … ' + _km(tr[1]))
                    elif det:
                        add('雷达锁定告警距离 / Lock warning range', det + '（按接收距离）')
                    else:
                        add('雷达锁定告警距离 / Lock warning range', '是（未配置距离）')
                else:
                    add('雷达锁定告警距离 / Lock warning range', '否')
            add('导弹发射告警 / Launch warning',
                '是' if root.get('detectLaunch') else ('否' if root.get('detectLaunch') is not None else ''))
            add('同时跟踪 / Tracked targets max', _num(root.get('trackedTargetsMax')))
            rx = root.get('rxAngle')
            if isinstance(rx, list) and len(rx) >= 2:
                fov = '方位 ±' + _fmt(_num(rx[0]), 0) + '° · 俯仰 ±' + _fmt(_num(rx[1]), 0) + '°'
                if (_num(rx[0]) or 0) >= 179.0 and (_num(rx[1]) or 0) >= 89.0:
                    fov += '（全向 / all-round）'
                add('接收视场 / Receive FOV', fov)
            cnt, az, el = _receiver_coverage(root)
            if cnt:
                cov = '%d 个 · 方位覆盖 %s° · 俯仰覆盖 %s°' % (cnt, _fmt(az, 0), _fmt(el, 0))
                if az and el and az >= 359.0 and el >= 179.0:
                    cov += '（全向 / all-round）'
                add('接收机 / Receivers', cov)
            bands = [k for k in root.keys() if re.match(r'band\d+$', str(k))]
            if bands:
                add('接收频段 / Bands', '%d 个（%s）' % (len(bands), ', '.join(sorted(bands))))
            gp = root.get('groups')
            if isinstance(gp, dict):
                gl = gp.get('group')
                if isinstance(gl, list):
                    add('威胁库 / Threat library', '%d 组' % len(gl))
            add('信号保持 / Signal hold', _fmt_opt(_num(root.get('signalHoldTime')), 2, 's'))

        elif typ in ('irst', 'irst_tracker') or 'tracker' in name.lower():
            add('探测距离 / Detection range', _km(root.get('range')))
            add('视场 / FOV', _limit_text(root.get('fov')))

        if not rows:
            add('说明 / Note', '该传感器无可直接读取的参数')
        sensors.append({'role': role, 'name': name, 'type': typ, 'blk': str(blk), 'rows': rows})

    # cockpit avionics / helmet-mounted display (not a sensor BLK)
    av = []
    add = lambda label, value: av.append({'label': label, 'value': value}) if value not in (None, '') else None
    add('RWR 显示器 / RWR indicator', unit_root.get('rwrIndicator'))
    if unit_root.get('hasHelmetDesignator'):
        add('头瞄 / Helmet designator', '是')
    hmds = [str(k) for k in unit_root.keys() if str(k).lower().startswith('hmd') and unit_root.get(k)]
    if hmds:
        add('头瞄型号 / HMD', ', '.join(hmds))
    zones = [k for k in unit_root.keys() if str(k).startswith('helmetDesignatorZone')]
    if zones:
        add('头瞄离轴范围 / HMD zones', '%d 档（%s）' % (len(zones), ', '.join(_limit_text(unit_root.get(k)) for k in sorted(zones))))
    if av:
        sensors.append({'role': '航电', 'name': '座舱 / 头瞄航电', 'type': 'avionics',
                        'blk': '', 'rows': av})

    # Some units (for example the Typhoon) do not reference their MAW block
    # directly in the sensors list.  Fall back to the sibling MAW/MLWS block of
    # the same sensor family so the missile-approach warning range is visible.
    have_maw = any(s.get('role') == '导弹逼近告警 (MAW)' for s in sensors)
    if not have_maw:
        rwr = next((s for s in sensors if s.get('role') == '雷达告警 (RWR)'), None)
        if rwr:
            base = os.path.basename(str(rwr.get('blk') or '')).lower()
            prefix = base.split('_rwr')[0] if '_rwr' in base else ''
            if prefix:
                names = getattr(gd, '_names', None) or []
                cands = [n for n in names
                         if str(n).lower().startswith('gamedata/sensors/' + prefix)
                         and ('mlws' in str(n).lower() or 'maw' in str(n).lower())
                         and str(n) not in referenced]
                cands.sort(key=lambda n: (0 if 'mlws' in str(n).lower() else 1, str(n)))
                for cand in cands[:1]:
                    mroot = gd.get_root(cand)
                    if not isinstance(mroot, dict):
                        continue
                    mrows = []
                    mtype = str(mroot.get('type') or '').lower()
                    mrows.append({'label': '类型 / Type', 'value': '导弹逼近告警 (MAW) · ' + mtype})
                    mrows.append({'label': '文件 / BLK', 'value': str(cand)})
                    mrows.append({'label': '引用 / Reference',
                                  'value': '同系列传感器 BLK（本机 unit 未直接引用）'})
                    mdet = (_km(mroot.get('range')) or _km(mroot.get('rangeOwnerToSpot')) or
                            _km(mroot.get('rangeTargetToSpot')))
                    if mdet:
                        mrows.append({'label': '告警距离 / Warning range', 'value': mdet})
                    mtr = mroot.get('targetRange')
                    if isinstance(mtr, list) and len(mtr) >= 2:
                        mrows.append({'label': '目标测距范围 / Target range',
                                      'value': _km(mtr[0]) + ' … ' + _km(mtr[1])})
                    mcnt, maz, mel = _receiver_coverage(mroot)
                    if mcnt:
                        mcov = '%d 个 · 方位覆盖 %s° · 俯仰覆盖 %s°' % (
                            mcnt, _fmt(maz, 0), _fmt(mel, 0))
                        if maz and mel and maz >= 359.0 and mel >= 179.0:
                            mcov += '（全向 / all-round）'
                        mrows.append({'label': '接收机 / Receivers', 'value': mcov})
                    sensors.append({'role': '导弹逼近告警 (MAW)',
                                    'name': str(mroot.get('name') or os.path.splitext(os.path.basename(str(cand)))[0]) + '（同系列参考）',
                                    'type': mtype, 'blk': str(cand), 'rows': mrows})
                    break

    # A short overview block so the most important warning ranges are visible
    # without scrolling through the full radar detail list.
    if sensors:
        def pick(sensor, *needles):
            for row in sensor.get('rows') or []:
                label = str(row.get('label') or '')
                if any(n in label for n in needles):
                    return str(row.get('value') or '')
            return ''

        summary = []
        def _max_km(text):
            vals = [float(x) for x in re.findall(r'([\d.]+)\s*km', str(text))]
            return max(vals) if vals else 0.0

        def _max_rate(text):
            vals = [float(x) for x in re.findall(r'([\d.]+)\s*次/s', str(text))]
            return max(vals) if vals else 0.0

        for s in sensors:
            if s.get('role') != '雷达':
                continue
            nm = s.get('name') or ''
            if 'tracker' in nm.lower() or nm.upper().endswith('HAS'):
                continue
            rows = s.get('rows') or []
            values = [str(r.get('value') or '') for r in rows]
            best = max([_max_km(v) for v in values] or [0.0])
            track = 0.0
            for row in rows:
                if 'radarTrack' in str(row.get('label') or ''):
                    track = max(track, _max_km(row.get('value')))
            radar_scan_vals = []
            irst_rate = 0.0
            for row in rows:
                label = str(row.get('label') or '')
                text = str(row.get('value') or '')
                if '扫描模式' in label and 'irst' not in label.lower():
                    radar_scan_vals.append(text)
                if 'irst' in label.lower():
                    irst_rate = max(irst_rate, _max_rate(text))
            fastest = max([_max_rate(v) for v in radar_scan_vals] or [0.0])
            az_text = ''
            el_text = ''
            best_span = -1.0
            for text in radar_scan_vals:
                az = re.search(r'方位\s*([-\d.]+)\s*…\s*([-\d.]+)°', text)
                el = re.search(r'俯仰\s*([-\d.]+)\s*…\s*([-\d.]+)°', text)
                if az:
                    span = abs(float(az.group(2)) - float(az.group(1)))
                    if span > best_span:
                        best_span = span
                        az_text = '方位 ' + az.group(1) + ' … ' + az.group(2) + '°'
                        if el:
                            el_text = '俯仰 ' + el.group(1) + ' … ' + el.group(2) + '°'
            parts = []
            if best:
                parts.append('最大探测 ' + _fmt(best, 0) + ' km')
            if track:
                parts.append('跟踪 ' + _fmt(track, 0) + ' km')
            ch = pick(s, '同时引导目标')
            if ch:
                parts.append('同时引导 ' + ch + ' 个')
            if irst_rate:
                parts.append('IRST 扫描 ' + _fmt(irst_rate, 1) + ' 次/s')
            if fastest:
                parts.append('雷达扫描 ' + _fmt(fastest, 1) + ' 次/s')
            if az_text:
                parts.append(az_text)
            if el_text:
                parts.append(el_text)
            if parts:
                summary.append({'label': '雷达 / Radar: ' + nm, 'value': ' · '.join(parts)})
        for role in ('雷达告警 (RWR)', '导弹逼近告警 (MAW)', '激光告警 (LWS)'):
            for s in sensors:
                if s.get('role') != role:
                    continue
                parts = []
                det = pick(s, '探测距离', '告警距离', '接收距离')
                lock = pick(s, '锁定告警距离')
                recv = pick(s, '接收机')
                if det:
                    parts.append(det)
                if lock:
                    parts.append('锁定告警 ' + lock)
                if recv:
                    parts.append(recv)
                summary.append({'label': role + ': ' + (s.get('name') or ''),
                                'value': ' · '.join(parts) if parts else '已装备（详见下方明细）'})
        if not any(s.get('role') == '导弹逼近告警 (MAW)' for s in sensors):
            summary.append({'label': '导弹逼近告警 (MAW): 未装备',
                            'value': '本机 BLK 未配置 / not configured'})
        hmd_names = [str(k) for k in unit_root.keys()
                     if str(k).lower().startswith('hmd') and unit_root.get(k)]
        if hmd_names:
            summary.append({'label': '头瞄 / HMD', 'value': ', '.join(hmd_names)})
        if summary:
            sensors.insert(0, {'role': '告警汇总', 'name': '雷达 / RWR / MAW / LWS 总览',
                               'type': 'summary', 'blk': '', 'rows': summary})
    return sensors


def _ground_mobility(vp):
    """Return (forward, reverse) RB speed in km/h from engine + gearbox.

    The maxFwdSpeed / maxRevSpeed fields on a ground unit are AI/limit hints.
    For example Leopard 2AV stores 75/10 there while its actual RB top speed
    is 68/31 km/h.  The latter is derived from the tallest forward / reverse
    gear, engine RPM and final drive, which is what the in-game stat card uses.
    """
    if not isinstance(vp, dict):
        return None, None
    eng = vp.get('engine') if isinstance(vp.get('engine'), dict) else {}
    mech = vp.get('mechanics') if isinstance(vp.get('mechanics'), dict) else {}
    rpm = _num(eng.get('maxRPM'))
    main = _num(mech.get('mainGearRatio'))
    side = _num(mech.get('sideGearRatio')) or 1.0
    radius = _num(mech.get('driveGearRadius')) or _num(mech.get('defaultGearRadius'))
    gr = mech.get('gearRatios')
    ratios = gr.get('ratio') if isinstance(gr, dict) else gr
    if not rpm or not main or not radius or not isinstance(ratios, list):
        return None, None
    pos = [v for v in (_num(x) for x in ratios) if v is not None and v > 0]
    neg = [abs(v) for v in (_num(x) for x in ratios) if v is not None and v < 0]

    def kph(ratio):
        if not ratio:
            return None
        wheel_rps = (rpm / 60.0) / (main * side * ratio)
        return int(round(wheel_rps * (2.0 * math.pi * radius) * 3.6))

    return (kph(min(pos)) if pos else None,
            kph(min(neg)) if neg else None)


def _vehicle_rows(kind, root, perf_root, fm_root=None):
    rows = []
    add = rows.append

    def row(label, value, unit=''):
        if value is None or value == '':
            return
        add({'label': label, 'value': value, 'unit': unit})

    typ = root.get('type') or root.get('subclass')
    row('类型 / Type', str(typ) if typ else None)
    mass = _num(root.get('mass'))
    vp = root.get('VehiclePhys') if isinstance(root, dict) else None
    if mass is None and isinstance(vp, dict):
        m = vp.get('Mass')
        if isinstance(m, dict):
            mass = _num(m.get('TakeOff')) or _num(m.get('Empty'))
    if mass is None:
        sp = root.get('ShipPhys')
        if isinstance(sp, dict):
            m = sp.get('mass')
            if isinstance(m, dict):
                mass = _num(m.get('Empty'))
    empty_mass = None
    if isinstance(vp, dict):
        m = vp.get('Mass')
        if isinstance(m, dict):
            empty_mass = _num(m.get('Empty'))
    if empty_mass is None:
        sp0 = root.get('ShipPhys')
        if isinstance(sp0, dict):
            m = sp0.get('mass')
            if isinstance(m, dict):
                empty_mass = _num(m.get('Empty'))
    fm_mass = fm_root.get('Mass') if isinstance(fm_root, dict) else None
    max_mass = mass
    fuel_mass = None
    if isinstance(fm_mass, dict):
        empty_mass = _num(fm_mass.get('EmptyMass')) or empty_mass
        max_mass = _num(fm_mass.get('Takeoff')) or max_mass
        fuel_mass = _num(fm_mass.get('MaxFuelMass0')) or _num(fm_mass.get('MaxFuelMassExternal0'))
    is_air = kind in ('飞机', '直升机')
    is_ground = kind == '坦克'
    root_mass = _num(root.get('mass'))
    if is_ground:
        # Ground unit root 'mass' is a gameplay/AI hint (often a round 47/50 t
        # placeholder), not the stat-card weight: T-80U has root mass=50 t
        # while Wiki/stat card show 46 t.  The card weight is Empty + Fuel.
        if isinstance(vp, dict):
            m = vp.get('Mass')
            if isinstance(m, dict):
                g_empty = _num(m.get('Empty'))
                g_fuel = _num(m.get('Fuel'))
                if g_empty is not None:
                    max_mass = g_empty + (g_fuel or 0.0)
                else:
                    takeoff = _num(m.get('TakeOff'))
                    if takeoff is not None:
                        max_mass = takeoff
        if max_mass is None:
            max_mass = root_mass
        if max_mass is not None and empty_mass is not None and max_mass < empty_mass:
            max_mass = empty_mass
    # A "standard" loaded weight (empty + internal fuel) is used for ratios.
    if is_air:
        standard_mass = (empty_mass + fuel_mass) if (empty_mass and fuel_mass) else (empty_mass or max_mass)
    else:
        standard_mass = None
    if is_air:
        if max_mass is not None:
            row('最大重量（含最大挂载） / Max weight (max loadout)', '%s' % _fmt(max_mass / 1000.0, 2), 't')
        if empty_mass is not None:
            row('空重 / Empty mass', '%s' % _fmt(empty_mass / 1000.0, 2), 't')
        if standard_mass is not None and (max_mass is None or abs(standard_mass - max_mass) > 1.0):
            row('标准重量（空重+内油） / Standard weight', '%s' % _fmt(standard_mass / 1000.0, 2), 't')
    elif is_ground:
        if max_mass is not None:
            row('最大重量（战斗全重） / Max weight (combat)', '%s' % _fmt_kg_as_t(max_mass), 't')
        if empty_mass is not None and (max_mass is None or abs(empty_mass - max_mass) > 1.0):
            row('空重 / Empty mass', '%s' % _fmt_kg_as_t(empty_mass), 't')
    else:
        if max_mass is not None:
            row('最大重量（含最大挂载） / Max weight (max loadout)', '%s' % _fmt(max_mass / 1000.0, 2), 't')
        if empty_mass is not None:
            row('空重 / Empty mass', '%s' % _fmt(empty_mass / 1000.0, 2), 't')
    mass = max_mass
    ratio_mass = (standard_mass or empty_mass or max_mass) if is_air else (max_mass or empty_mass or standard_mass)

    speed = _num(root.get('maxFwdSpeed'))
    rev = _num(root.get('maxRevSpeed'))
    sp = root.get('ShipPhys')
    if isinstance(sp, dict):
        eng = sp.get('engines')
        if isinstance(eng, dict):
            ms = _num(eng.get('maxSpeed'))
            if ms is not None:
                speed = ms * 3.6
            rs = _num(eng.get('maxReverseSpeed'))
            if rs is not None:
                rev = rs * 3.6
            hpw = _num(eng.get('horsePowers'))
            if hpw is not None:
                row('主机功率 / Engines', '%s' % _fmt(hpw), 'hp')
                if ratio_mass:
                    row('功重比（标准重量） / Power-to-weight (standard)', '%s' % _fmt(hpw / (ratio_mass / 1000.0), 1), 'hp/t')
    if is_ground and isinstance(vp, dict):
        gfwd, grev = _ground_mobility(vp)
        if gfwd is not None:
            speed = gfwd
        if grev is not None:
            rev = grev
    if is_air:
        if isinstance(perf_root, dict):
            alts = perf_root.get('altSpecs')
            if isinstance(alts, dict):
                a0 = alts.get('altSpecs0')
                if isinstance(a0, dict):
                    ms = _num(a0.get('maxSpeed'))
                    if ms is not None:
                        speed = ms * 3.6
                    climb = _num(a0.get('maxClimb'))
                    if climb is not None:
                        row('最大爬升率 / Climb (0 m)', '%s' % _fmt(climb), 'm/s')
                    opt = _num(a0.get('optSpeed'))
                    if opt is not None:
                        row('最佳爬升速度 / Opt climb speed', '%s' % _fmt(opt), 'm/s')
            td = _num(perf_root.get('takeoffDistance'))
            ld = _num(perf_root.get('landingDistance'))
            if td is not None:
                row('起飞距离 / Takeoff', '%s' % _fmt(td), 'm')
            if ld is not None:
                row('着陆距离 / Landing', '%s' % _fmt(ld), 'm')
        par = root.get('Params')
        if isinstance(par, dict):
            rng = _num(par.get('Range'))
            if rng is not None:
                row('航程参数 / Range', '%s' % _fmt(rng), '')
    if speed is not None:
        row('最大速度 / Max speed', '%s' % _fmt(speed), 'km/h')
    if rev is not None:
        row('倒车速度 / Reverse', '%s' % _fmt(rev), 'km/h')
    ang = _num(root.get('maxAngSpeed'))
    if ang is not None:
        row('最大转速 / Hull traverse', '%s' % _fmt(ang), 'deg/s')
    acc = _num(root.get('maxAccel'))
    if acc is not None:
        row('最大加速度 / Accel', '%s' % _fmt(acc), 'm/s2')
        if acc > 0:
            row('0-100 km/h 理论 / 0-100 (max accel)', '%s' % _fmt((100.0 / 3.6) / acc, 1), 's')
    crew = _crew_count(root)
    if crew is not None:
        row('乘员 / Crew', '%s' % crew, '人')

    # Ground vehicle engine / gearbox details
    if isinstance(vp, dict):
        eng = vp.get('engine')
        if isinstance(eng, dict):
            hp = _num(eng.get('horsePowers'))
            if hp is not None:
                row('发动机功率 / Engine power', '%s' % _fmt(hp), 'hp')
                if ratio_mass:
                    kw = hp * 0.7457
                    row('功重比 / Power-to-weight', '%s hp/t · %s kW/t' % (
                        _fmt(hp / (ratio_mass / 1000.0), 1), _fmt(kw / (ratio_mass / 1000.0), 1)), '')
                rpm = _num(eng.get('maxRPM'))
                if rpm is not None:
                    row('最大转速 / Max RPM', '%s' % _fmt(rpm), 'rpm')
            model = eng.get('model')
            if model:
                row('发动机型号 / Engine model', str(model))
        mech = vp.get('mechanics')
        if isinstance(mech, dict):
            gr = mech.get('gearRatios')
            ratios = gr.get('ratio') if isinstance(gr, dict) else None
            if isinstance(ratios, list):
                row('档位 / Gears', '%d 个' % len(ratios))
            steer = mech.get('steerType')
            if steer:
                row('转向方式 / Steering', str(steer))
            brake = _num(mech.get('maxBrakeForce'))
            if brake is not None:
                row('最大制动力 / Max brake', '%s' % _fmt(brake, 0), 'N')
        tr = vp.get('tracks')
        if isinstance(tr, dict):
            tw = _num(tr.get('width'))
            tc = _num(tr.get('trackCount'))
            if tw is not None:
                row('履带宽度 / Track width', '%s' % _fmt(tw * 1000.0, 0), 'mm')
            if tc is not None:
                row('履带板数 / Track links', '%s' % _fmt(tc, 0), '')

    # Aircraft propulsion / aerodynamics
    if (kind == '飞机' or kind == '直升机') and isinstance(fm_root, dict):
        eng_types = [k for k in fm_root.keys() if re.match(r'EngineType\d+$', str(k))]
        # Engine0..N are the installed engine instances; EngineTypeN describes
        # the type.  B-52H/Tu-95M use 8/4 instances of one type, so counting
        # only EngineTypeN used to report 1 engine and 1/8 thrust.
        engine_nodes = [k for k in fm_root.keys()
                        if re.match(r'Engine\d+$', str(k)) and isinstance(fm_root.get(k), dict)]
        type_count = max(1, len(eng_types))
        engine_count = len(engine_nodes) or type_count
        per_type = max(1, int(round(float(engine_count) / type_count)))
        thrust_sum = 0.0
        ab_sum = 0.0
        ab_present = False
        power_sum = 0.0
        rpm_max = None
        eng_type = None
        for ek in eng_types:
            et = fm_root.get(ek)
            if not isinstance(et, dict):
                continue
            main = et.get('Main')
            if not isinstance(main, dict):
                continue
            eng_type = main.get('Type') or eng_type
            th = _num(main.get('Thrust'))
            tm = main.get('ThrustMax')
            if isinstance(tm, dict):
                th = _num(tm.get('ThrustMax0')) or th
            boost = _num(main.get('AfterburnerBoost')) or 1.0
            if boost > 1.0001:
                ab_present = True
            if th is not None:
                # Dagor stores jet thrust in kgf in these files
                th_n = th * 9.80665
                thrust_sum += th_n * per_type
                if boost > 1.0001:
                    ab_sum += th_n * boost * per_type
            pw = _num(main.get('Power')) or _num(main.get('ShaftPower'))
            if pw is not None and 'prop' in str(eng_type or '').lower():
                power_sum += pw * per_type
            rpm = _num(main.get('RPMMax'))
            if rpm is not None:
                rpm_max = rpm if rpm_max is None else max(rpm_max, rpm)
        if engine_count:
            row('发动机数量 / Engines', '%d' % engine_count, '台')
            if eng_type:
                row('发动机类型 / Engine type', str(eng_type))
            if thrust_sum:
                row('军用推力 / Dry thrust', '%s' % _fmt(thrust_sum / 1000.0, 1), 'kN')
                tw_thrust = thrust_sum
                if ab_present and ab_sum > thrust_sum:
                    row('加力推力 / Afterburner thrust', '%s' % _fmt(ab_sum / 1000.0, 1), 'kN')
                    tw_thrust = ab_sum
                if ratio_mass:
                    row('推重比（标准重量） / Thrust-to-weight (standard)', '%s' % _fmt(tw_thrust / (ratio_mass * 9.81), 2), '')
            if power_sum:
                row('总功率 / Total power', '%s' % _fmt(power_sum, 0), 'hp')
                if ratio_mass:
                    row('功重比（标准重量） / Power-to-weight (standard)', '%s' % _fmt(power_sum / (ratio_mass / 1000.0), 1), 'hp/t')
            if rpm_max is not None:
                row('最大 RPM / Max RPM', '%s' % _fmt(rpm_max, 0), 'rpm')
        # vector nozzle / thrust deflection
        vec_parts = []
        for nk, nv in fm_root.items():
            if not str(nk).startswith('Nozzle') and not str(nk).startswith('Engine'):
                continue
            if not isinstance(nv, dict):
                continue
            for defk in ('ElevatorToThrustDeflection', 'RudderToThrustDeflection',
                         'AileronsToThrustDeflection', 'VtolToThrustDeflection'):
                dv = nv.get(defk)
                if isinstance(dv, list) and any((_num(x) or 0) != 0 for x in dv):
                    vec_parts.append('%s=%s' % (defk, dv))
        row('矢量喷口 / Thrust vectoring', '支持 / Yes' if vec_parts else '无 / No')
        if vec_parts:
            row('喷口偏转 / Nozzle deflection', '; '.join(vec_parts[:3]))
        # mass / wing loading
        if isinstance(fm_mass, dict):
            mf = _num(fm_mass.get('MaxFuelMass0'))
            if mf is not None:
                row('最大内油 / Max fuel', '%s' % _fmt(mf / 1000.0, 2), 't')
        aero = fm_root.get('Aerodynamics')
        area = None
        if isinstance(aero, dict):
            wing = aero.get('WingPlane')
            if isinstance(wing, dict):
                areas = wing.get('Areas')
                if isinstance(areas, dict):
                    vals = [_num(v) for v in areas.values()]
                    area = sum(v for v in vals if v is not None) or None
                span = _num(wing.get('Span'))
                if span is not None:
                    row('翼展 / Wing span', '%s' % _fmt(span, 2), 'm')
                strength = wing.get('Strength')
                if isinstance(strength, dict):
                    vne = _num(strength.get('VNE'))
                    mne = _num(strength.get('MNE'))
                    if vne is not None:
                        row('结构限速 VNE', '%s' % _fmt(vne), 'km/h')
                    if mne is not None:
                        row('结构马赫 / MNE', '%s' % _fmt(mne, 2), 'Mach')
        if area:
            row('机翼面积 / Wing area', '%s' % _fmt(area, 2), 'm2')
            if ratio_mass:
                row('翼载（标准重量） / Wing loading (standard)', '%s' % _fmt((ratio_mass / 1000.0) / area, 1), 't/m2')
        pas = fm_root.get('Passport')
        alt = pas.get('Alt') if isinstance(pas, dict) else None
        if isinstance(alt, dict):
            def pair(label, key, unit='', scale=1.0):
                v = alt.get(key)
                if isinstance(v, list) and len(v) >= 2:
                    num = _num(v[1])
                    if num is not None:
                        row(label, '%s' % _fmt(num * scale, 2), unit)
            pair('失速速度 / Stall speed', 'stallSpeed', 'km/h', 3.6)
            pair('着陆失速 / Stall (landing)', 'stallSpeedLanding', 'km/h', 3.6)
            pair('最大平飞速度 / Max speed (nom)', 'maxSpeedNom', 'km/h', 3.6)
            pair('最大 WEP 速度 / Max speed (WEP)', 'maxSpeedWep', 'km/h', 3.6)
            pair('最大爬升率 / Max climb rate', 'maxClimbRateNom', 'm/s')
            pair('最小爬升时间 / Min climb time', 'minClimbTimeNom', 's')
            pair('最小盘旋时间 / Min turn time', 'minTurnTimeNom', 's')
            pair('最小盘旋时间 (WEP) / Min turn time WEP', 'minTurnTimeWep', 's')
        ias = pas.get('IAS') if isinstance(pas, dict) else None
        if isinstance(ias, dict):
            for key, label in (('maxRollRateLeft', '最大滚转率 左 / Roll rate L'),
                               ('maxRollRateRight', '最大滚转率 右 / Roll rate R')):
                v = ias.get(key)
                if isinstance(v, list):
                    vals = [_num(x) for x in v]
                    nums = [x for x in vals if x is not None]
                    if nums:
                        row(label, '%s' % _fmt(max(nums), 1), 'deg/s')
        instr = fm_root.get('Instructor')
        if isinstance(instr, dict):
            lf = instr.get('loadFactorLimit')
            if isinstance(lf, list) and len(lf) >= 2:
                row('过载限制 / Load factor limit', '%s … %s' % (_fmt(_num(lf[0]), 1), _fmt(_num(lf[1]), 1)), 'G')
        near = _num(fm_root.get('MaxSpeedNearGround'))
        if near is not None:
            row('海平面最大速度 / Max speed near ground', '%s' % _fmt(near, 0), 'km/h')
        crit = _num(fm_root.get('CriticalSpeed'))
        if crit is not None:
            row('临界速度 / Critical speed', '%s' % _fmt(crit), 'km/h')

    dp = root.get('DamageParts')
    if isinstance(dp, dict):
        ac = dp.get('armorClass')
        hp = _num(dp.get('hp'))
        if ac:
            row('装甲类型 / Armor class', str(ac))
        if hp is not None:
            row('结构耐久 / Structure HP', '%s' % _fmt(hp))
    # turret / gun handling from the first weapon entry
    ws = _weapon_list_from_root(root)
    if ws:
        w0 = ws[0]
        yaw = _num(w0.get('speedYaw'))
        pitch = _num(w0.get('speedPitch'))
        lim = w0.get('limits')
        if yaw is not None:
            row('炮塔转速 / Turret traverse', '%s' % _fmt(yaw), 'deg/s')
        if pitch is not None:
            row('火炮俯仰速度 / Gun elevation speed', '%s' % _fmt(pitch), 'deg/s')
        if isinstance(lim, dict):
            yy = lim.get('yaw')
            pp = lim.get('pitch')
            if isinstance(yy, list) and len(yy) >= 2:
                row('炮塔射界 / Turret limits', '%s … %s' % (_fmt(_num(yy[0]), 0), _fmt(_num(yy[1]), 0)), '°')
            if isinstance(pp, list) and len(pp) >= 2:
                row('火炮俯仰 / Gun elevation', '%s … %s' % (_fmt(_num(pp[0]), 1), _fmt(_num(pp[1]), 1)), '°')
        stab = w0.get('gunStabilizer')
        if isinstance(stab, dict):
            row('垂直稳定器 / Vertical stabilizer', '有 / Yes' if stab.get('hasVertical') else '无 / No')
            row('水平稳定器 / Horizontal stabilizer', '有 / Yes' if stab.get('hasHorizontal') else '无 / No')
    mods = root.get('modifications')
    if isinstance(mods, dict):
        row('改装件 / Modifications', '%s' % len(mods), '个')
    return rows


def _weapon_kind(wroot):
    if not isinstance(wroot, dict):
        return 'gun'
    if _find_named_dicts(wroot, 'rocket'):
        return 'missile'
    if _find_named_dicts(wroot, 'bomb'):
        return 'bomb'
    return 'gun'


def _deg(rad):
    v = _num(rad)
    return v * 57.29577951308232 if v is not None else None


def _pair_text(v):
    if isinstance(v, list) and len(v) >= 2:
        return '%s @ %s m' % (_fmt(_num(v[0]), 1), _fmt(_num(v[1]), 0))
    if v is None:
        return ''
    return str(v)


def _mitl_info(blk, name=''):
    """Man-in-the-loop (MITL) detection from a rocket/bomb BLK.

    MCLOS/SACLOS weapons are flagged by the operated flag (Bullpup) or a
    command/radio/wire guidance type.  Early TV-guided weapons (Walleye, HOBOS)
    are flagged by isHasTVChannel; late fire-and-forget TV/IR missiles such as
    AGM-65 do not set that flag and stay autonomous.
    """
    if not isinstance(blk, dict):
        return False, ''
    gt = str(blk.get('guidanceType') or '').lower()
    operated = _truthy(blk.get('operated')) or _truthy(blk.get('hasMissileCommandLine'))
    command = any(k in gt for k in ('manual', 'command', 'radio', 'wire', 'mclos', 'saclos'))
    if operated or command:
        return True, '人在回路（MCLOS/人工指令）'
    if _truthy(blk.get('isHasTVChannel')) and 'optical' in gt:
        return True, '电视人在回路（TV command）'
    return False, '非人在回路（发射后自主）'


def _rocket_row(rocket, weapon_name, light=False):
    if not isinstance(rocket, dict):
        return None
    name = str(rocket.get('bulletName') or weapon_name or 'missile')
    mass = _num(rocket.get('mass'))
    mass_end = _num(rocket.get('massEnd')) or _num(rocket.get('massEnd1'))
    force = _num(rocket.get('force'))
    force1 = _num(rocket.get('force1'))
    accel = (force / mass) if (force is not None and mass) else None
    twr = (force / (mass * 9.81)) if (force is not None and mass) else None
    # burn time: boost + sustain
    burn_parts = []
    tf = _num(rocket.get('timeFire'))
    if tf is not None:
        burn_parts.append(_fmt(tf, 2))
    tf1 = _num(rocket.get('timeFire1'))
    if tf1 is not None:
        burn_parts.append(_fmt(tf1, 2))
    burn = ' + '.join(burn_parts) if burn_parts else None
    g = _guidance_info(rocket.get('guidance'))
    max_speed = _num(rocket.get('maxSpeed'))
    start_speed = _num(rocket.get('startSpeed')) or _num(rocket.get('speed'))
    if (max_speed is None or max_speed <= 0) and start_speed and start_speed > 0:
        max_speed = start_speed
    if max_speed is not None and max_speed <= 0:
        max_speed = None
    row = {
        'name': name,
        'weapon': weapon_name,
        'guidance': str(rocket.get('guidanceType') or g.get('seeker_type') or ''),
        'mass_kg': mass,
        'mass_end_kg': mass_end,
        'caliber_mm': (_num(rocket.get('caliber')) or 0) * 1000.0 if _num(rocket.get('caliber')) is not None else None,
        'length_m': _num(rocket.get('length')),
        'max_speed_ms': max_speed,
        'mach_max': _num(rocket.get('machMax')),
        'thrust_n': force,
        'thrust2_n': force1,
        'accel_ms2': accel,
        'twr': twr,
        'burn_s': burn,
        'life_s': _num(rocket.get('timeLife')),
        'range_min_m': _num(rocket.get('minDistance')) or _num(rocket.get('operatedDist')),
        'range_max_m': _num(rocket.get('maxDistance')) or _num(rocket.get('rangeMax')) or _num(rocket.get('guaranteedRange')),
        'max_g': _num(rocket.get('loadFactorMax')),
        'warhead_kg': _num(rocket.get('warheadMass')),
        'explosive_kg': _num(rocket.get('explosiveMass')),
        'explosive_type': str(rocket.get('explosiveType') or ''),
        'proximity_fuse': rocket.get('hasProximityFuse'),
        'blast_radius_m': _num(rocket.get('explosionPatchRadius')),
        'rendinst_radius_m': _num(rocket.get('rendinstDamageRadius')),
        'vector_deg': _deg(rocket.get('thrustVectoringAngle')),
        'seeker': g.get('seeker_type') or '',
        'seeker_fov': g.get('seeker_fov'),
        'seeker_range_m': g.get('seeker_range') or g.get('seeker_range_max'),
        'seeker_lock_angle': g.get('seeker_lock_angle'),
        'gnss': _gnss_info(rocket, name)[0],
        'gnss_text': _gnss_info(rocket, name)[1],
        'mitl': _mitl_info(rocket, name)[0],
        'mitl_text': _mitl_info(rocket, name)[1],
    }
    arm = _arm_info(rocket.get('guidance'), name)
    row['anti_radiation'] = arm.get('is_arm')
    row['arm_text'] = arm.get('text') or ''
    row['arm_channels'] = arm.get('channels') or ''
    row['guidance_mode'] = arm.get('mode') or str(rocket.get('guidanceType') or '')
    if light:
        _ir = _irccm_info(rocket.get('guidance'))
        row['irccm'] = bool(_ir and _ir.get('is_ir'))
        row['irccm_text'] = (_ir or {}).get('text') or ''
        row['details'] = []
        return row
    details = []
    for k, v in rocket.items():
        if k in ('guidance', 'mesh', 'collisions'):
            continue
        _flatten_rows(v, '导弹: ' + name, details, k, 1, 3)
    for r in _guidance_rows('导弹: %s · ' % name, g):
        details.append({'section': '制导', 'label': r['label'], 'value': r['value']})
    _g, _gt, _gd = _gnss_info(rocket, name)
    details.append({'section': '制导', 'label': 'GNSS / 卫星导航', 'value': _gt + ('（' + _gd + '）' if _gd else '')})
    details.append({'section': '制导', 'label': '人在回路 / MITL', 'value': _mitl_info(rocket, name)[1]})
    if arm.get('is_arm'):
        for ar in arm.get('rows') or []:
            details.append({'section': '反辐射 / ARM', 'label': ar['label'], 'value': ar['value']})
    irccm = _irccm_info(rocket.get('guidance'))
    if irccm:
        row['irccm'] = irccm.get('is_ir')
        row['irccm_text'] = irccm.get('text') or ''
        details.append({'section': '抗干扰 / IRCCM', 'label': '抗干扰模式',
                        'value': irccm.get('text') or ''})
        for ir in irccm.get('rows') or []:
            details.append({'section': '抗干扰 / IRCCM', 'label': ir['label'],
                            'value': ir['value']})
    else:
        row['irccm'] = False
        row['irccm_text'] = ''
    # Preserve raw missile fields (including nested guidance/seeker tables).
    _deep_rows(rocket, '导弹原始字段: ' + str(name), details, '', 0, 15, 16, 600)
    row['details'] = details
    row['guidance_info'] = g
    return row


def _bomb_row(bomb, weapon_name, light=False):
    if not isinstance(bomb, dict):
        return None
    name = str(bomb.get('bulletName') or weapon_name or 'bomb')
    g = _guidance_info(bomb.get('guidance'))
    row = {
        'name': name,
        'weapon': weapon_name,
        'guidance': str(bomb.get('guidanceType') or g.get('seeker_type') or ''),
        'mass_kg': _num(bomb.get('mass')),
        'caliber_mm': (_num(bomb.get('caliber')) or 0) * 1000.0 if _num(bomb.get('caliber')) is not None else None,
        'length_m': _num(bomb.get('length')),
        'cx': _num(bomb.get('dragCx')),
        'wing_area_mult': _num(bomb.get('wingAreaMult')),
        'explosive_kg': _num(bomb.get('explosiveMass')),
        'explosive_type': str(bomb.get('explosiveType') or ''),
        'laser_channel': bomb.get('isHasLaserChannel'),
        'tv_channel': bomb.get('isHasTVChannel'),
        'optic_fov': bomb.get('opticSightFov'),
        'armor_near': _pair_text(bomb.get('nearArmorPower')),
        'armor_mid': _pair_text(bomb.get('midArmorPower')),
        'armor_far': _pair_text(bomb.get('farArmorPower')),
        'hit_near': _pair_text(bomb.get('nearHitPower')),
        'hit_mid': _pair_text(bomb.get('midHitPower')),
        'hit_far': _pair_text(bomb.get('farHitPower')),
        'blast_radius': bomb.get('explosionPatchRadius'),
        'rendinst_radius_m': _num(bomb.get('rendinstDamageRadius')),
        'time_life_s': _num(bomb.get('timeLife')),
        'seeker': g.get('seeker_type') or '',
        'seeker_fov': g.get('seeker_fov'),
        'seeker_range_m': g.get('seeker_range') or g.get('seeker_range_max'),
        'gnss': _gnss_info(bomb, name)[0],
        'gnss_text': _gnss_info(bomb, name)[1],
        'mitl': _mitl_info(bomb, name)[0],
        'mitl_text': _mitl_info(bomb, name)[1],
    }
    if light:
        _ir = _irccm_info(bomb.get('guidance'))
        row['irccm'] = bool(_ir and _ir.get('is_ir'))
        row['irccm_text'] = (_ir or {}).get('text') or ''
        row['details'] = []
        return row
    details = []
    for k, v in bomb.items():
        if k in ('guidance', 'mesh', 'collisions'):
            continue
        _flatten_rows(v, '炸弹: ' + name, details, k, 1, 3)
    for r in _guidance_rows('炸弹: %s · ' % name, g):
        details.append({'section': '制导', 'label': r['label'], 'value': r['value']})
    _g, _gt, _gd = _gnss_info(bomb, name)
    details.append({'section': '制导', 'label': 'GNSS / 卫星导航', 'value': _gt + ('（' + _gd + '）' if _gd else '')})
    details.append({'section': '制导', 'label': '人在回路 / MITL', 'value': _mitl_info(bomb, name)[1]})
    irccm = _irccm_info(bomb.get('guidance'))
    if irccm:
        row['irccm'] = irccm.get('is_ir')
        row['irccm_text'] = irccm.get('text') or ''
        details.append({'section': '抗干扰 / IRCCM', 'label': '抗干扰模式',
                        'value': irccm.get('text') or ''})
        for ir in irccm.get('rows') or []:
            details.append({'section': '抗干扰 / IRCCM', 'label': ir['label'],
                            'value': ir['value']})
    else:
        row['irccm'] = False
        row['irccm_text'] = ''
    _deep_rows(bomb, '炸弹原始字段: ' + str(name), details, '', 0, 15, 16, 600)
    row['details'] = details
    row['guidance_info'] = g
    return row


def _candidate_names(wroot, key):
    names = []
    if not isinstance(wroot, dict):
        return names
    for k, v in wroot.items():
        if str(k).lower() in ('bullet', 'bullets', 'bomb', 'bombs', 'rocket', 'rockets',
                              'commonweapons', 'weapon', 'weapon_presets'):
            continue
        if _find_named_dicts({str(k): v}, key):
            names.append(str(k))
    return names


def _missile_rows(wroot, weapon_name, light=False):
    out = []
    rockets = _find_named_dicts(wroot, 'rocket')
    names = _candidate_names(wroot, 'rocket')
    for i, rocket in enumerate(rockets):
        if len(names) == len(rockets):
            nm = names[i]
        elif len(rockets) == 1 and names:
            nm = names[0]
        else:
            nm = weapon_name
        if str(nm).lower() in ('bullet', 'rocket', 'bomb'):
            nm = weapon_name
        row = _rocket_row(rocket, nm, light=light)
        if row is not None:
            out.append(row)
    return out


def _bomb_rows(wroot, weapon_name, light=False):
    out = []
    bombs = _find_named_dicts(wroot, 'bomb')
    names = _candidate_names(wroot, 'bomb')
    for i, bomb in enumerate(bombs):
        if len(names) == len(bombs):
            nm = names[i]
        elif len(bombs) == 1 and names:
            nm = names[0]
        else:
            nm = weapon_name
        if str(nm).lower() in ('bullet', 'rocket', 'bomb'):
            nm = weapon_name
        row = _bomb_row(bomb, nm, light=light)
        if row is not None:
            out.append(row)
    return out


_UNIT_COUNTRY_CACHE = {}

_COUNTRY_TAG_CN = {
    'country_usa': '美国',
    'country_germany': '德国',
    'country_ussr': '苏联',
    'country_britain': '英国',
    'country_japan': '日本',
    'country_italy': '意大利',
    'country_france': '法国',
    'country_china': '中国',
    'country_sweden': '瑞典',
    'country_israel': '以色列',
    'country_south_africa': '南非',
    'country_netherlands': '荷兰',
    'country_indonesia': '印度尼西亚',
    'country_romania': '罗马尼亚',
    'country_czechoslovakia': '捷克斯洛伐克',
    'country_hungary': '匈牙利',
    'country_pakistan': '巴基斯坦',
}


class UnitCountries(object):
    """Asset name -> country, built from config/unittags.blk."""

    def __init__(self, exact, suffix):
        self.exact = exact
        self.suffix = suffix

    def country(self, asset):
        low = (asset or '').lower()
        if not low:
            return None
        c = self.exact.get(low)
        if c:
            return c
        base = low
        for sfx in ('_cockpit', '_char', '_skeleton', '_dmg', '_collision', '_animtree',
                    '_anim', '_fastphys', '_xray', '_dm_skeleton'):
            if base.endswith(sfx) and len(base) > len(sfx):
                base = base[:-len(sfx)]
                break
        c = self.exact.get(base)
        if c:
            return c
        parts = base.split('_')
        for n in (3, 2, 1):
            if len(parts) >= n:
                c = self.suffix.get('_'.join(parts[-n:]))
                if c:
                    return c
        return None


def _find_char_vromfs(game_dir):
    cands = [os.path.join(game_dir, 'char.vromfs.bin'),
             os.path.join(os.path.dirname(game_dir), 'char.vromfs.bin'),
             os.path.join(game_dir, 'cache', 'char.vromfs.bin')]
    for p in cands:
        if p and os.path.isfile(p):
            return p
    cur = game_dir
    for _ in range(4):
        cur = os.path.dirname(cur)
        p = os.path.join(cur, 'char.vromfs.bin')
        if os.path.isfile(p):
            return p
    return None


def load_unit_countries(game_dir):
    """Read config/unittags.blk from char.vromfs.bin and build a lookup."""
    if not game_dir:
        return None
    key = os.path.abspath(game_dir).lower()
    if key in _UNIT_COUNTRY_CACHE:
        return _UNIT_COUNTRY_CACHE[key]
    result = None
    try:
        path = _find_char_vromfs(key)
        if path and VROMFs is not None:
            vfs = VROMFs(path)
            target = None
            for f in vfs.get_files():
                tn = f.true_name
                name = '/'.join(tn) if isinstance(tn, (list, tuple)) else str(tn)
                if name.lower().endswith('config/unittags.blk'):
                    target = f
                    break
            if target is not None:
                data = target.get_data()
                root = data.get('root') if isinstance(data, dict) else None
                if isinstance(root, dict):
                    exact = {}
                    suffix = {}
                    for unit, node in root.items():
                        if not isinstance(node, dict):
                            continue
                        tags = node.get('tags') if isinstance(node.get('tags'), dict) else {}
                        country = None
                        for tag, cn in _COUNTRY_TAG_CN.items():
                            if _truthy(tags.get(tag)):
                                country = cn
                                break
                        if not country:
                            continue
                        u = str(unit).lower()
                        exact[u] = country
                        parts = u.split('_')
                        for n in (3, 2, 1):
                            if len(parts) >= n:
                                s = '_'.join(parts[-n:])
                                if s not in suffix:
                                    suffix[s] = country
                                elif suffix[s] != country:
                                    suffix[s] = None
                    result = UnitCountries(exact, suffix)
    except Exception:
        result = None
    _UNIT_COUNTRY_CACHE[key] = result
    return result


_SPLIT_SUFFIXES = (
    '_search_radar', '_tracking_radar', '_launcher_vehicle', '_radar_vehicle',
    '_command_vehicle', '_fire_control', '_command_post', '_engagement',
    '_launcher', '_tracking', '_search', '_sensor', '_command', '_battery',
    '_carrier', '_vehicle', '_spawn', '_radar', '_fcs', '_soc', '_telo',
    '_cmd', '_cp',
)
# The suffixes that represent the two halves of a split SAM.  When one of
# these is present the plain <base> combined BLK is redundant.
_SPLIT_HALF_SUFFIXES = ('_fcs', '_launcher', '_search_radar', '_tracking_radar')

_SPLIT_SKIP_SUFFIXES = (
    '_dm', '_collision', '_skeleton', '_char', '_dmg', '_fastphys', '_xray',
    '_default', '_support', '_spawn',
)
_SPLIT_UNIT_DIRS = (
    'gamedata/units/tankmodels',
    'gamedata/units/tracked_vehicles',
    'gamedata/units/wheeled_vehicles',
)


def _split_base(name):
    low = str(name or '').lower()
    for suf in sorted(_SPLIT_SUFFIXES, key=len, reverse=True):
        if low.endswith(suf) and len(low) > len(suf) + 2:
            return low[:-len(suf)]
    return None


def _unit_sensor_list(root):
    node = root.get('sensors') if isinstance(root, dict) else None
    if isinstance(node, dict):
        arr = node.get('sensor')
        if isinstance(arr, list):
            return [x for x in arr if isinstance(x, dict)]
        if isinstance(arr, dict):
            return [arr]
    if isinstance(node, list):
        return [x for x in node if isinstance(x, dict)]
    return []


def _unit_has_real_weapon(root):
    if not isinstance(root, dict):
        return False
    for w in _weapon_list_from_root(root):
        blk = str(w.get('blk') or '').lower()
        if not blk:
            continue
        base = os.path.splitext(os.path.basename(blk))[0]
        if 'dummy' not in base:
            return True
    return False


def _unit_role(root):
    has_sensor = bool(_unit_sensor_list(root))
    has_weapon = _unit_has_real_weapon(root)
    if has_sensor and has_weapon:
        return '综合 / Combined'
    if has_sensor:
        return '雷达/火控 / Radar & FCS'
    if has_weapon:
        return '发射车 / Launcher'
    return '支援 / Support'


def _companion_units(gd, unit_file):
    """Find all other halves of a split air-defence system.

    War Thunder ships most modern SAM batteries as two or three unit BLKs:
    a launcher, an FCS/search-radar vehicle, and sometimes a combined/support
    variant.  The names share a base (germ_iris_slm_fcs +
    germ_iris_slm_launcher) but the base itself can also be the combined BLK
    (jp_type_81_tansam), so both the stripped and the full stem are tried as
    bases.

    Returns meaningful combat vehicles only: support/default/spawn helpers are
    skipped, and when a real FCS/launcher pair exists the redundant plain
    combined BLK is not added twice.
    """
    stem = os.path.splitext(os.path.basename(str(unit_file)))[0].lower()
    bases = []
    base = _split_base(stem)
    if base:
        bases.append(base)
    if stem not in bases:
        bases.append(stem)

    out = []
    seen = set()
    for name in gd._names:
        low = name.lower()
        if not low.endswith('.blk'):
            continue
        if not any(low.startswith(d + '/') for d in _SPLIT_UNIT_DIRS):
            continue
        b = os.path.splitext(os.path.basename(low))[0]
        if b == stem or b in seen:
            continue
        if b.endswith(_SPLIT_SKIP_SUFFIXES):
            continue
        matched = None
        suffix = ''
        for cand_base in bases:
            if b == cand_base:
                matched = cand_base
                suffix = ''
                break
            if b.startswith(cand_base + '_'):
                suf = b[len(cand_base):]
                if suf in _SPLIT_SUFFIXES:
                    matched = cand_base
                    suffix = suf
                    break
        if matched is None:
            continue
        root = gd.get_root(name)
        if not isinstance(root, dict):
            continue
        role = _unit_role(root)
        if role == '支援 / Support':
            continue
        sensors = len(_unit_sensor_list(root))
        weapons = len([w for w in _weapon_list_from_root(root)
                       if 'dummy' not in str(w.get('blk') or '').lower()])
        if not sensors and not weapons:
            continue
        seen.add(b)
        out.append({'name': b, 'file': name, 'root': root, 'role': role,
                    'sensors': sensors, 'weapons': weapons, 'suffix': suffix})

    # Prefer the real FCS + launcher pair over the legacy combined BLK.
    if any(x['suffix'] in _SPLIT_HALF_SUFFIXES for x in out):
        out = [x for x in out if x['suffix'] != '']
    return out


_APS_MODEL_CN = {
    'trophy_hv': 'Trophy HV 硬杀伤主动防御',
    'trophy': 'Trophy 硬杀伤主动防御',
    'iron_fist': 'Iron Fist 硬杀伤主动防御',
    'iron_fist_ld': 'Iron Fist LD 硬杀伤主动防御',
    'amap_ads': 'AMAP-ADS 硬杀伤主动防御',
    'drozd': 'Drozd 硬杀伤主动防御',
    'arena_e': 'Arena-E 硬杀伤主动防御',
    'arena_m': 'Arena-M 硬杀伤主动防御',
    'muss': 'MUSS 软杀伤主动防御',
    'gl_6': 'GL-6 硬杀伤主动防御',
}

_APS_MODULE_CN = {
    'leftmodule': '左侧模块', 'rightmodule': '右侧模块',
    'leftmodule_1': '左侧模块 1', 'rightmodule_1': '右侧模块 1',
    'leftmodule_2': '左侧模块 2', 'rightmodule_2': '右侧模块 2',
    'frontright': '右前模块', 'frontright0': '右前模块 0', 'frontright1': '右前模块 1',
    'frontleft': '左前模块', 'frontleft0': '左前模块 0', 'frontleft1': '左前模块 1',
    'rearright': '右后模块', 'rearleft': '左后模块',
    'module': '模块', 'modules': '模块组',
}

_APS_TARGET_CN = {
    'fpv': 'FPV 无人机', 'lowspeed': '低速目标', 'mediumspeed': '中速目标',
    'highspeed': '高速目标', 'shells': '炮弹 / 火箭弹', 'all': '全部目标',
    'missiles': '导弹', 'atgm': '反坦克导弹', 'rocket': '火箭弹',
}


def _aps_num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _aps_rng(v, unit='', scale=1.0, digits=1):
    if not isinstance(v, (list, tuple)) or len(v) < 2:
        return ''
    a, b = _aps_num(v[0]), _aps_num(v[1])
    if a is None or b is None:
        return ''
    a *= scale
    b *= scale
    return '%s – %s%s' % (_fmt(a, digits), _fmt(b, digits), unit)


def _aps_deg(v):
    return _aps_rng(v, '°', 1.0, 1)


def _aps_time(v):
    x = _aps_num(v)
    if x is None:
        return ''
    if x >= 1.0:
        return '%s s' % _fmt(x, 2)
    return '%s s（%s ms）' % (_fmt(x, 4), _fmt(x * 1000.0, 2))


def _aps_targets_text(targets):
    if not isinstance(targets, dict):
        return ''
    parts = []
    for k, v in targets.items():
        if not isinstance(v, dict):
            continue
        label = _APS_TARGET_CN.get(str(k).lower(), str(k))
        sp = _aps_rng(v.get('speed'), ' m/s', 1.0, 0)
        sz = _aps_rng(v.get('size'), ' m', 1.0, 2)
        seg = label
        if sp:
            seg += ' 速度 ' + sp
        if sz:
            seg += ' · 尺寸 ' + sz
        parts.append(seg)
    return '；'.join(parts)


def _aps_modules(aps):
    if not isinstance(aps, dict):
        return []
    out = []
    for k, v in aps.items():
        if not isinstance(v, dict):
            continue
        low = str(k).lower()
        if low in ('targets', 'ammo', 'damage', 'mesh', 'collisions'):
            continue
        if not any(x in v for x in ('sensorPos', 'dmPart', 'launcherDmPart',
                                    'sensorDistance', 'distance', 'targets',
                                    'shotCount', 'horAngles', 'verAngles')):
            continue
        name = _APS_MODULE_CN.get(low, str(k))
        out.append({'key': str(k), 'name': name, 'data': v})
    if not out and isinstance(aps.get('Modules'), list):
        for i, v in enumerate(aps.get('Modules') or []):
            if isinstance(v, dict):
                out.append({'key': 'Module_%d' % (i + 1), 'name': '模块 %d' % (i + 1), 'data': v})
    return out


def _aps_info(root):
    if not isinstance(root, dict):
        return {'present': False}
    aps = root.get('ActiveProtectionSystem')
    if not isinstance(aps, dict) or not aps:
        return {'present': False}
    model = str(aps.get('model') or '').strip()
    low_model = model.lower()
    model_cn = _APS_MODEL_CN.get(low_model, model or '主动防御系统')
    modules = _aps_modules(aps)
    shot_total = _aps_num(aps.get('shotCount'))
    soft = ('muss' in low_model or low_model.endswith('_soft')
            or (shot_total is not None and shot_total <= 0
                and not any(m['data'].get('launcherDmPart') for m in modules)))
    system_type = '软杀伤（Soft-kill）' if soft else '硬杀伤（Hard-kill）'
    if any('muss' in low_model for _ in [0]) and any(m['data'].get('launcherDmPart') for m in modules):
        system_type = '软硬复合（Soft + Hard-kill）'
    rows = []
    details = []
    sec = '主动防御: ' + model_cn

    def add(system, zh, en, val):
        if val is None or val == '':
            return
        label = zh + ' / ' + en
        rows.append({'system': system, 'label': label, 'value': str(val)})
        details.append({'section': sec, 'label': label, 'value': str(val)})

    add('系统 / APS', '型号', 'Model', model_cn + (('（%s）' % model) if model else ''))
    add('系统 / APS', '系统类型', 'System type', system_type)
    add('系统 / APS', '模块数量', 'Modules', len(modules))
    add('系统 / APS', '总备弹', 'Total rounds', '%s 发' % _fmt(shot_total, 0) if shot_total is not None else '')
    add('系统 / APS', '拦截角度（水平）', 'Intercept azimuth', _aps_deg(aps.get('horAngles')))
    add('系统 / APS', '拦截角度（俯仰）', 'Intercept elevation', _aps_deg(aps.get('verAngles')))
    spd_val = aps.get('targetSpeed')
    spd_text = _aps_rng(spd_val, ' m/s', 1.0, 0)
    if isinstance(spd_val, (list, tuple)) and len(spd_val) >= 2:
        lo = _aps_num(spd_val[0])
        hi = _aps_num(spd_val[1])
        if lo is not None and hi is not None:
            spd_text += '（%s – %s km/h）' % (_fmt(lo * 3.6, 0), _fmt(hi * 3.6, 0))
    add('系统 / APS', '目标速度范围', 'Target speed', spd_text)
    add('系统 / APS', '反应时间', 'Reaction time', _aps_time(aps.get('reactionTime')))
    add('系统 / APS', '单发再装填', 'Reload per shot', _aps_time(aps.get('reloadTime')))
    add('系统 / APS', '弹药再装填', 'Rearm time', _aps_time(aps.get('rearmTime')))
    add('系统 / APS', '目标保持时间', 'Target hold time', _aps_time(aps.get('targetHoldTime')))
    add('系统 / APS', '搜索 / 探测方式', 'Detection method',
        '模块化传感器探测 + 计算拦截点' if not soft else '模块化传感器探测 + 软杀伤干扰')
    target_summary = []
    for m in modules:
        d = m['data']
        target_summary.append('%s：%s' % (m['name'], _aps_targets_text(d.get('targets')) or '未配置'))
    add('系统 / APS', '可拦截目标', 'Interceptable targets', '；'.join(target_summary))

    module_out = []
    for m in modules:
        d = m['data']
        name = m['name']
        msys = '模块 · ' + name
        add(msys, '拦截距离', 'Intercept distance',
            ('%s m' % _fmt(_aps_num(d.get('distance')), 1)) if _aps_num(d.get('distance')) is not None else '')
        add(msys, '探测距离', 'Detection range',
            ('%s m' % _fmt(_aps_num(d.get('sensorDistance')), 0)) if _aps_num(d.get('sensorDistance')) is not None else '')
        add(msys, '拦截角度（水平）', 'Azimuth sector', _aps_deg(d.get('horAngles')))
        add(msys, '拦截角度（俯仰）', 'Elevation sector', _aps_deg(d.get('verAngles')))
        add(msys, '备弹', 'Rounds', ('%s 发' % _fmt(_aps_num(d.get('shotCount')), 0))
            if _aps_num(d.get('shotCount')) is not None else '')
        add(msys, '反应时间', 'Reaction time', _aps_time(d.get('reactionTime')))
        add(msys, '单发装填', 'Reload per shot', _aps_time(d.get('reloadTime')))
        add(msys, '爆炸距离', 'Blast distance',
            ('%s m' % _fmt(_aps_num(d.get('blastDistance')), 2)) if _aps_num(d.get('blastDistance')) is not None else '')
        add(msys, '角速度上限', 'Max angular rate',
            ('%s °/s' % _fmt(_aps_num(d.get('angularRateMax')), 2)) if _aps_num(d.get('angularRateMax')) is not None else '')
        add(msys, '瞄准 / 引爆', 'Aiming / detonation',
            ('瞄准拦截 · ' if d.get('aiming') else '') + ('爆炸瞄准' if d.get('explosiveAiming') else ''))
        add(msys, '传感器部件', 'Sensor part', d.get('dmPart'))
        add(msys, '发射器部件', 'Launcher part', d.get('launcherDmPart'))
        add(msys, '发射 / 干扰器', 'Emitter', d.get('emitter') or d.get('emitterGenFmt'))
        add(msys, '安装节点', 'Mount node', d.get('mountNode'))
        add(msys, '需要传感器探测', 'Requires sensor', '是 / Yes' if d.get('requireSensorDetection') else '')
        add(msys, '目标类型', 'Target types', _aps_targets_text(d.get('targets')))
        ammo = d.get('ammo')
        if isinstance(ammo, dict):
            add(msys, '拦截弹质量', 'Interceptor mass',
                ('%s kg' % _fmt(_aps_num(ammo.get('mass')), 2)) if _aps_num(ammo.get('mass')) is not None else '')
            add(msys, '拦截弹装药', 'Interceptor explosive',
                ('%s g %s' % (_fmt((_aps_num(ammo.get('explosiveMass')) or 0) * 1000.0, 0),
                              str(ammo.get('explosiveType') or ''))).strip()
                if _aps_num(ammo.get('explosiveMass')) is not None else '')
            dmg = ammo.get('damage') if isinstance(ammo.get('damage'), dict) else {}
            sh = dmg.get('shatter') if isinstance(dmg.get('shatter'), dict) else {}
            if sh:
                add(msys, '破片后效', 'Fragmentation',
                    '真实破片' if sh.get('useRealShatters') else '概率破片')
        module_out.append({'key': m['key'], 'name': name, 'rows': [], 'targets': _aps_targets_text(d.get('targets'))})
    text = '%s · %s · 备弹 %s 发 · 拦截 %s m · 反应 %s · 目标 %s' % (
        model_cn, system_type,
        _fmt(shot_total, 0) if shot_total is not None else '?',
        _fmt(_aps_num((modules[0]['data'].get('distance') if modules else aps.get('distance'))), 0)
        if _aps_num((modules[0]['data'].get('distance') if modules else aps.get('distance'))) is not None else '?',
        _fmt((_aps_num(aps.get('reactionTime')) or 0) * 1000.0, 1) + ' ms',
        (_aps_rng(aps.get('targetSpeed'), ' m/s', 1.0, 0) or '?'))
    return {'present': True, 'model': model, 'model_cn': model_cn, 'system_type': system_type,
            'soft_kill': soft, 'modules': module_out, 'rows': rows, 'details': details,
            'text': text}



# ---------------------------------------------------------------------------
# Munition browser: a flat, country-aware index of every shell / missile / bomb.
# The full parse of all 4,600 weapon BLKs takes ~100 s, so the result is cached
# as <CDK>/cache/munition_index.json and the GUI loads it instantly.
# ---------------------------------------------------------------------------
_MUNITION_KIND_CN = {'gun': '炮弹', 'missile': '导弹', 'bomb': '炸弹'}

_MUNITION_COUNTRY_TOKEN_CN = {
    'us': '美国', 'usa': '美国', 'ussr': '苏联', 'su': '苏联', 'rus': '苏联',
    'germ': '德国', 'ger': '德国', 'jp': '日本', 'jap': '日本', 'uk': '英国',
    'gb': '英国', 'cn': '中国', 'chn': '中国', 'fr': '法国', 'fra': '法国',
    'it': '意大利', 'ita': '意大利', 'sw': '瑞典', 'se': '瑞典', 'il': '以色列',
    'isr': '以色列', 'pol': '波兰', 'cz': '捷克斯洛伐克', 'hu': '匈牙利',
    'ro': '罗马尼亚', 'fi': '芬兰', 'ar': '阿根廷', 'tr': '土耳其',
    'be': '比利时', 'nl': '荷兰', 'au': '澳大利亚', 'ca': '加拿大',
    'nz': '新西兰', 'br': '巴西', 'kr': '韩国', 'es': '西班牙', 'gr': '希腊',
    'pt': '葡萄牙', 'yu': '南斯拉夫', 'dk': '丹麦', 'no': '挪威', 'ch': '瑞士',
}

_MUNIT_SCAN_DIRS = (
    'gamedata/units/tankmodels/',
    'gamedata/units/tracked_vehicles/',
    'gamedata/units/wheeled_vehicles/',
    'gamedata/units/ships/',
    'gamedata/flightmodels/',
)
_MUNIT_SCAN_SKIP = ('/fm/', '/weaponpresets/', '/performance/', '/dm/', '/damage_model/')


def _country_from_munition_name(name):
    base = os.path.basename(str(name or '').replace('\\', '/')).lower()
    if base.endswith('.blk'):
        base = base[:-4]
    tok = base.split('_')[0] if base else ''
    canon = _COUNTRY_PREFIX_ALIASES.get(tok, tok)
    return _MUNITION_COUNTRY_TOKEN_CN.get(canon) or _MUNITION_COUNTRY_TOKEN_CN.get(tok)


def _scan_weapon_refs(node, out, depth=0):
    """Collect gamedata/weapons/*.blk references from a unit BLK."""
    if depth > 20:
        return
    if isinstance(node, dict):
        for k, v in node.items():
            kl = str(k).lower()
            if kl in ('damageparts', 'sensors', 'collisions', 'collision',
                      'visual', 'fx', 'effects', 'armor', 'armour', 'dm'):
                continue
            _scan_weapon_refs(v, out, depth + 1)
    elif isinstance(node, list):
        for v in node:
            _scan_weapon_refs(v, out, depth + 1)
    elif isinstance(node, str):
        low = node.lower()
        if low.startswith('gamedata/weapons/') and low.endswith('.blk'):
            out.append(low)


def _weapon_country_map(gd, countries, progress=None):
    """weapon BLK path -> set(country), derived from the units that use it."""
    units = []
    for name in gd._names:
        low = name.lower()
        if not low.endswith('.blk'):
            continue
        if not any(low.startswith(d) for d in _MUNIT_SCAN_DIRS):
            continue
        if any(s in low for s in _MUNIT_SCAN_SKIP):
            continue
        units.append(name)
    total = len(units) or 1
    mapping = {}
    for i, path in enumerate(units, 1):
        root = gd.get_root(path)
        if isinstance(root, dict):
            stem = os.path.splitext(os.path.basename(path))[0]
            country = countries.country(stem) if countries else None
            if not country:
                country = _country_from_munition_name(stem)
            if country:
                refs = []
                _scan_weapon_refs(root, refs)
                for ref in refs:
                    mapping.setdefault(ref, set()).add(country)
        if progress and (i % 100 == 0 or i == total):
            try:
                progress(i, total, 'country')
            except Exception:
                pass
    return mapping


def _merge_country_list(old, new):
    out = []
    for c in list(old or []) + list(new or []):
        if c and c not in out:
            out.append(c)
    return out


def build_munition_index(game_dir, cache_path=None, force=False, progress=None):
    """Build / load the country-aware shell, missile and bomb index."""
    if cache_path and os.path.isfile(cache_path) and not force:
        try:
            with open(cache_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get('assets') is not None:
                data['cached'] = True
                return data
        except Exception:
            pass
    gd = GameData(game_dir)
    if not gd.load():
        return {'ok': False, 'error': gd.error, 'game_dir': gd.game_dir}
    if progress:
        try:
            progress(0, 1, 'units')
        except Exception:
            pass
    countries = load_unit_countries(gd.game_dir)
    country_map = _weapon_country_map(gd, countries, progress)
    total = len(gd._weapon_files) or 1
    rows = {}
    counts = {'炮弹': 0, '导弹': 0, '炸弹': 0}
    for i, wpath in enumerate(gd._weapon_files, 1):
        root = gd.get_root(wpath)
        if isinstance(root, dict):
            kind = _weapon_kind(root)
            kind_cn = _MUNITION_KIND_CN.get(kind, '炮弹')
            stem = os.path.splitext(os.path.basename(wpath))[0]
            refs = country_map.get(wpath.lower()) or set()
            fallback = _country_from_munition_name(wpath)
            if fallback:
                refs = set(refs) | {fallback}
            if kind == 'missile':
                items = _missile_rows(root, stem, light=True)
            elif kind == 'bomb':
                items = _bomb_rows(root, stem, light=True)
            else:
                items = _ammo_from_weapon(gd, wpath, light=True)
            for raw in items:
                if not isinstance(raw, dict):
                    continue
                name = str(raw.get('name') or '').strip()
                if not name:
                    continue
                clist = sorted(refs, key=lambda c: (c == '通用', c))
                nong = [c for c in clist if c != '通用']
                if fallback and fallback in nong:
                    primary = fallback
                elif len(nong) == 1:
                    primary = nong[0]
                elif len(nong) > 1:
                    primary = '多国'
                else:
                    primary = '通用'
                row = {k: v for k, v in raw.items() if k != 'details'}
                row['kind'] = kind_cn
                row['country'] = primary
                row['countries'] = clist or ['通用']
                row['origin'] = fallback or ''
                row['weapon'] = stem
                row['weapon_blk'] = wpath
                key = kind_cn + '|' + name.lower()
                if key in rows:
                    ent = rows[key]
                    ent['countries'] = _merge_country_list(ent.get('countries'), clist)
                    ent['weapons'] = _merge_country_list(ent.get('weapons'), [stem])
                    if not ent.get('origin') and fallback:
                        ent['origin'] = fallback
                    continue
                row['weapons'] = [stem]
                rows[key] = row
                counts[kind_cn] = counts.get(kind_cn, 0) + 1
        if progress and (i % 50 == 0 or i == total):
            try:
                progress(i, total, 'weapons')
            except Exception:
                pass
    for r in rows.values():
        nong = [c for c in (r.get('countries') or []) if c and c != '通用']
        origin = str(r.get('origin') or '')
        if origin and origin in nong:
            r['country'] = origin
        elif len(nong) == 1:
            r['country'] = nong[0]
        elif len(nong) > 1:
            r['country'] = '多国'
        else:
            r['country'] = '通用'
    assets = sorted(rows.values(), key=lambda r: (r.get('kind', ''), str(r.get('name', '')).lower()))
    all_countries = set()
    for r in assets:
        if r.get('country') == '多国':
            all_countries.add('多国')
        for c in r.get('countries') or []:
            if c and c != '通用':
                all_countries.add(c)
    payload = {
        'ok': True,
        'generated': time.strftime('%Y-%m-%d %H:%M:%S'),
        'game_dir': gd.game_dir,
        'vromfs': gd.vromfs_path,
        'total': len(assets),
        'counts': counts,
        'countries': sorted(all_countries),
        'assets': assets,
    }
    if cache_path:
        try:
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump(payload, f, ensure_ascii=False, separators=(',', ':'))
            payload['cache_path'] = cache_path
        except Exception as exc:
            payload['cache_error'] = str(exc)
    return payload


def build_munition_detail(game_dir, name, kind=None, weapon=None):
    """Parse one weapon BLK on demand and return the full details for one item."""
    gd = GameData(game_dir)
    if not gd.load():
        return {'ok': False, 'error': gd.error, 'game_dir': gd.game_dir}
    wpath = weapon or ''
    if wpath and not gd.exists(wpath):
        resolved = gd.resolve_weapon(os.path.splitext(os.path.basename(wpath))[0])
        wpath = resolved or wpath
    if not wpath:
        return {'ok': False, 'error': '缺少 weapon BLK，无法加载弹药详情'}
    root = gd.get_root(wpath)
    if not isinstance(root, dict):
        return {'ok': False, 'error': '武器文件解析失败: %s' % wpath}
    wk = _weapon_kind(root)
    kind_cn = _MUNITION_KIND_CN.get(wk, '炮弹')
    stem = os.path.splitext(os.path.basename(wpath))[0]
    if wk == 'missile':
        items = _missile_rows(root, stem, light=False)
    elif wk == 'bomb':
        items = _bomb_rows(root, stem, light=False)
    else:
        items = _ammo_from_weapon(gd, wpath, light=False)
    target = str(name or '').strip().lower()
    for row in items:
        if not isinstance(row, dict):
            continue
        if str(row.get('name') or '').strip().lower() == target:
            out = dict(row)
            out['kind'] = kind_cn
            out['weapon'] = stem
            out['weapon_blk'] = wpath
            country = _country_from_munition_name(wpath)
            if country:
                out.setdefault('country', country)
                out['countries'] = [country]
            return {'ok': True, 'kind': kind_cn, 'name': row.get('name'), 'row': out,
                    'weapon_blk': wpath}
    return {'ok': False, 'error': '在 %s 中找不到弹药: %s' % (wpath, name), 'kind': kind_cn}


def build_stats(game_dir, asset, kind=None, pack=None, unit_file=None, country=None):
    gd = GameData(game_dir)
    if not gd.load():
        return {'ok': False, 'error': gd.error, 'game_dir': gd.game_dir}
    file_path = unit_file or gd.find_unit_file(asset, kind, pack, country=country)
    if not file_path:
        return {'ok': False, 'error': '在游戏数据里找不到单位文件: %s' % asset,
                'game_dir': gd.game_dir, 'vromfs': gd.vromfs_path}
    root = gd.get_root(file_path)
    if not isinstance(root, dict):
        return {'ok': False, 'error': '单位文件解析失败: %s' % file_path}
    real_kind = kind
    low_file = file_path.lower()
    # The asset catalogue may class a static Buk model as a scene object even
    # though its unit BLK lives in tankmodels.  Derive the data family from the
    # unit file instead of trusting the asset kind for ground systems.
    if (not real_kind) or real_kind not in ('飞机', '直升机', '舰船'):
        if '/flightmodels/' in low_file:
            real_kind = '飞机'
        elif '/ships/' in low_file:
            real_kind = '舰船'
        elif ('/tankmodels/' in low_file or '/tracked_vehicles/' in low_file
              or '/wheeled_vehicles/' in low_file or '/air_defence/' in low_file):
            real_kind = '坦克'
    # Split air-defence systems (IRIS-T SLM, etc.) ship a radar/FCS vehicle
    # and a launcher vehicle as separate unit files.  Merge their sensors and
    # weapons so one asset view shows the complete system.
    split_companions = []
    if real_kind == '坦克':
        try:
            split_companions = _companion_units(gd, file_path)
        except Exception:
            split_companions = []
    perf_root = None
    fm_root = None
    fm_path = None
    perf_asset = os.path.splitext(os.path.basename(file_path))[0].lower()
    if real_kind in ('飞机', '直升机'):
        perf_path = 'gamedata/flightmodels/performance/%s.blk' % perf_asset
        perf_root = gd.get_root(perf_path)
        fm_file = root.get('fmFile')
        if fm_file:
            fm_path = str(fm_file)
            if not fm_path.lower().startswith('gamedata/'):
                fm_path = 'gamedata/flightmodels/' + fm_path.lstrip('/')
            fm_root = gd.get_root(fm_path)

    include_mods = (real_kind == '坦克')
    weapons, preset_names, loadouts = _collect_weapons(gd, root, include_modifications=include_mods)
    own_weapons = list(weapons)
    for cp in split_companions:
        if not _unit_has_real_weapon(cp.get('root')):
            continue
        cw, cpn, clo = _collect_weapons(gd, cp['root'], include_modifications=True)
        for w in cw:
            w = dict(w)
            w['source_unit'] = cp['name']
            weapons.append(w)
        preset_names = list(preset_names or []) + list(cpn or [])
        loadouts = list(loadouts or []) + list(clo or [])
    weapon_rows = []
    ammo_rows = []
    missile_rows = []
    bomb_rows = []
    weapon_details = []
    for w in weapons:
        wblk = str(w.get('blk') or '')
        if not wblk:
            continue
        wname = os.path.splitext(os.path.basename(wblk))[0]
        if 'dummy' in wname.lower():
            continue
        wroot = gd.get_root(wblk)
        item_root = wroot
        item_blk = wblk
        item_name = wname
        # B-52H / Tornado clips are "container" weapons whose real projectile
        # BLK is in .blk (e.g. b_52h_clip_* -> us_500lb_mk_82_ldgp.blk).  Follow
        # that pointer so their bombs/missiles are not lost as empty pods.
        if isinstance(wroot, dict) and wroot.get('container'):
            ref = wroot.get('blk')
            if isinstance(ref, str) and ref.lower().endswith('.blk'):
                rr = gd.get_root(ref)
                if isinstance(rr, dict):
                    item_root = rr
                    item_blk = ref
                    item_name = os.path.splitext(os.path.basename(ref))[0]
        wkind = _weapon_kind(item_root)
        if wkind == 'missile':
            items = _missile_rows(item_root, item_name)
            missile_rows.extend(items)
            count = len(items)
        elif wkind == 'bomb':
            items = _bomb_rows(item_root, item_name)
            bomb_rows.extend(items)
            count = len(items)
        else:
            items = _ammo_from_weapon(gd, item_blk)
            for a in items:
                a['weapon'] = wname
                a['weapon_blk'] = item_blk
                ammo_rows.append(a)
            count = len(items)
        kind_label = {'missile': '导弹', 'bomb': '炸弹', 'gun': '火炮/机枪'}.get(wkind, wkind)
        low_blk = wblk.lower()
        if wkind == 'gun' and ('/containers/' in low_blk or wname.lower().startswith(('lau_', 'bru_')) or
                               wname.lower().endswith('_pod')):
            kind_label = '挂载/吊舱'
        weapon_rows.append({
            'name': wname,
            'blk': wblk,
            'weapon_kind': kind_label,
            'trigger': str(w.get('trigger') or ''),
            'trigger_group': str(w.get('triggerGroup') or ''),
            'slot': w.get('slot'),
            'preset': str(w.get('preset') or ''),
            'source_preset': str(w.get('source_preset') or ''),
            'source_unit': str(w.get('source_unit') or ''),
            'capacity': _num(w.get('bullets')),
            'shot_freq': _num(w.get('shotFreq')) or _num(w.get('fireRate')),
            'ammo_count': count,
        })
        if isinstance(wroot, dict):
            for k, v in wroot.items():
                if k in ('rocket', 'bomb', 'mesh', 'bullet', 'bullets', 'collisions'):
                    continue
                _flatten_rows(v, '武器: ' + wname, weapon_details, k, 1, 2)
    # dedup ammo by shell identity (name/type/velocity); the same shell can be
    # exposed by several weapon entries (e.g. 2S6 base + upgraded guns).
    seen = set()
    uniq_ammo = []
    for a in ammo_rows:
        key = a['name'] + '|' + str(a.get('type') or '') + '|' + str(a.get('speed_ms') or '')
        if key in seen:
            continue
        seen.add(key)
        uniq_ammo.append(a)

    def _dedup_name(rows):
        seen_names = set()
        out = []
        for row in rows:
            nm = str(row.get('name') or '')
            if nm in seen_names:
                continue
            seen_names.add(nm)
            out.append(row)
        return out

    weapon_rows = _dedup_name(weapon_rows)
    missile_rows = _dedup_name(missile_rows)
    bomb_rows = _dedup_name(bomb_rows)

    event = _event_variant(gd, file_path, root) if real_kind in ('飞机', '直升机') else None
    vehicle = _vehicle_rows(real_kind, root, perf_root, fm_root)
    ecm = _ecm_info(gd, root)
    if event and (not ecm.get('present') or not ecm.get('blk')):
        base_rows = list(ecm.get('rows') or [])
        event_ecm = _ecm_info(gd, event.get('root'))
        if event_ecm.get('present'):
            event_ecm['rows'] = base_rows + list(event_ecm.get('rows') or [])
            event_ecm['source'] = '核子雷霆变体 / Nuclear Thunder variant: ' + event.get('path', '')
            ecm = event_ecm
    if ecm.get('present'):
        ecm_text = ecm.get('text') or '电子对抗（ECM）'
        if ecm.get('source'):
            ecm_text += '（来源：%s）' % ecm.get('source')
        vehicle.insert(0, {'label': '电子对抗 / ECM', 'value': ecm_text})
    if event:
        vehicle.insert(0, {'label': '核子雷霆变体 / Nuclear Thunder variant',
                           'value': event.get('path', '') + '（基础单位未直接配置 ECM，已合并核子雷霆电子对抗）'})
    armour = _armour_rows(root, gd)
    aps = _aps_info(root)
    sensors = _sensor_rows(gd, root)
    seen_sensors = set((str(s.get('blk') or ''), str(s.get('role') or '')) for s in sensors)
    for cp in split_companions:
        for s in _sensor_rows(gd, cp['root']):
            key = (str(s.get('blk') or ''), str(s.get('role') or ''))
            if key in seen_sensors:
                continue
            seen_sensors.add(key)
            s['source_unit'] = cp['name']
            sensors.append(s)

    systems = []
    own_role = _unit_role(root)
    systems.append({'name': os.path.splitext(os.path.basename(file_path))[0],
                    'file': file_path, 'role': own_role, 'own': True,
                    'sensors': len(_unit_sensor_list(root)),
                    'weapons': len([w for w in own_weapons if 'dummy' not in str(w.get('blk') or '').lower()])})
    for cp in split_companions:
        systems.append({'name': cp['name'], 'file': cp['file'], 'role': cp['role'],
                        'own': False, 'sensors': len(_unit_sensor_list(cp['root'])),
                        'weapons': len([w for w in _weapon_list_from_root(cp['root'])
                                        if 'dummy' not in str(w.get('blk') or '').lower()])})
    if len(systems) > 1:
        vehicle[0:0] = [
            {'label': '系统角色 / System role', 'value': own_role},
            {'label': '系统构成 / System', 'value': ' + '.join(
                '%s（%s）' % (s['name'], s['role']) for s in systems)},
            {'label': '配套车辆 / Companion units',
             'value': '；'.join('%s（%s）' % (s['name'], s['role']) for s in systems[1:])},
        ]

    details = []
    unit_sections = ('VehiclePhys', 'ShipPhys', 'Params', 'DamageParts', 'commonWeapons',
                     'weapon_presets', 'modifications')
    for sec in unit_sections:
        if isinstance(root.get(sec), (dict, list)):
            _flatten_rows(root.get(sec), '单位: ' + sec, details)
    if isinstance(fm_root, dict):
        for sec in ('Mass', 'EngineType0', 'EngineType1', 'EngineType2', 'Engine0',
                    'Passport', 'Aerodynamics', 'FlightModel', 'Instructor', 'Gear'):
            if isinstance(fm_root.get(sec), (dict, list)):
                _flatten_rows(fm_root.get(sec), '飞行模型: ' + sec, details)
    if isinstance(perf_root, dict):
        _flatten_rows(perf_root, '性能表', details)
    if len(systems) > 1:
        details.append({'section': '分体防空系统', 'label': '系统构成 / System',
                        'value': ' + '.join('%s（%s）' % (s['name'], s['role']) for s in systems)})
        details.append({'section': '分体防空系统', 'label': '雷达/火控车 / Radar & FCS',
                        'value': '；'.join('%s (%d sensors)' % (s['name'], s['sensors'])
                                          for s in systems if '雷达' in s['role'] or '综合' in s['role'])})
        details.append({'section': '分体防空系统', 'label': '发射车 / Launcher',
                        'value': '；'.join('%s (%d weapons)' % (s['name'], s['weapons'])
                                          for s in systems if '发射' in s['role'] or '综合' in s['role'])})
    details.extend(weapon_details)
    for s in sensors:
        for r in s.get('rows') or []:
            details.append({'section': '传感器: ' + s.get('name', ''), 'label': r.get('label', ''),
                            'value': r.get('value', '')})
    for a in uniq_ammo:
        details.extend(a.get('details') or [])
    if isinstance(aps, dict) and aps.get('present'):
        details.extend(aps.get('details') or [])
    if ecm.get('present'):
        for er in ecm.get('rows') or []:
            details.append({'section': '电子对抗 / ECM', 'label': er.get('label', ''),
                            'value': er.get('value', '')})

    return {
        'ok': True,
        'asset': asset,
        'kind': real_kind,
        'pack': pack,
        'game_dir': gd.game_dir,
        'vromfs': gd.vromfs_path,
        'unit_file': file_path,
        'flight_model_file': fm_path,
        'performance_file': ('gamedata/flightmodels/performance/%s.blk' % perf_asset)
        if perf_root is not None else None,
        'presets': preset_names,
        'loadouts': loadouts,
        'vehicle': vehicle,
        'armour': armour,
        'aps': aps,
        'ecm': ecm,
        'event_variant': event.get('path') if event else None,
        'sensors': sensors,
        'systems': systems,
        'weapons': weapon_rows,
        'ammo': uniq_ammo,
        'missiles': missile_rows,
        'bombs': bomb_rows,
        'details': details,
    }


if __name__ == '__main__':
    print(json.dumps(build_stats(sys.argv[1], sys.argv[2],
                                 sys.argv[3] if len(sys.argv) > 3 else None),
                     ensure_ascii=False, indent=2))
