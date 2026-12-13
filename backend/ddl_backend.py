#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""War Thunder CDK Workbench data backend.

A long lived JSON-lines worker used by the C++/CLI shell.  It re-uses the
battle tested Python exporters (asset catalog, game values, munition index)
instead of duplicating the binary parsing logic in C++/CLI.
"""
from __future__ import annotations

import json
import os
import platform
import re
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT / "tools" / "exporter", ROOT / "tools" / "exporter" / "headless"):
    if p.is_dir():
        sys.path.insert(0, str(p))

try:
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

TYPE_CN = {
    "DynModel": "动态模型",
    "RendInst": "渲染实例",
    "CollisionGeom": "碰撞体",
    "Char": "角色定义",
    "AnimChar": "动画角色",
    "Anim2Data": "动画数据",
    "GeomNodeTree": "骨骼节点",
    "FastPhys": "断件物理",
    "Skeleton": "骨架",
    "DDSxTexture": "DDS 贴图",
    "Texture": "贴图",
    "UnknownResData": "未知资源",
}

COUNTRY_ORDER = [
    "美国", "德国", "苏联", "俄罗斯", "英国", "日本", "中国", "法国", "意大利",
    "瑞典", "以色列", "韩国", "印度尼西亚", "土耳其", "南非", "芬兰", "挪威",
    "荷兰", "瑞士", "罗马尼亚", "捷克斯洛伐克", "匈牙利", "巴西", "阿根廷",
    "希腊", "加拿大", "多国", "通用",
]
COUNTRY_RANK = {c: i for i, c in enumerate(COUNTRY_ORDER)}
KIND_ORDER = ["飞机", "直升机", "坦克", "舰船", "飞行器", "其他"]
KIND_RANK = {k: i for i, k in enumerate(KIND_ORDER)}
DEFAULT_KINDS = {"飞机", "直升机", "坦克", "舰船"}
EXPORTABLE = {"DynModel", "RendInst"}

_cache = {"catalog": None, "catalog_path": "", "catalog_mtime": 0,
          "munitions": None, "munitions_path": "", "munitions_mtime": 0}
_stats_cache: dict[str, dict] = {}


def emit(obj) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def log(msg: str) -> None:
    sys.stderr.write(str(msg) + "\n")
    sys.stderr.flush()


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(name or "x"))[:80]


def _norm(s) -> str:
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", str(s or "").lower())


def _int(v, default=0):
    try:
        return int(v)
    except Exception:
        return default


def _f(v):
    try:
        if v is None or v == "":
            return None
        return float(v)
    except Exception:
        return None


def _game_dir(params) -> str:
    g = (params.get("game_dir") or params.get("gameDir") or "").strip().strip('"')
    if g and (Path(g) / "aces.vromfs.bin").is_file():
        return g
    cdk = (params.get("cdk_dir") or params.get("cdk") or "").strip().strip('"')
    if cdk:
        parent = Path(cdk).parent
        if (parent / "aces.vromfs.bin").is_file():
            return str(parent)
        if (Path(cdk) / "aces.vromfs.bin").is_file():
            return cdk
    return g


def _cdk_dir(params) -> str:
    cdk = (params.get("cdk_dir") or params.get("cdk") or "").strip().strip('"')
    if cdk:
        return cdk
    g = _game_dir(params)
    if g:
        p = Path(g) / "WarThunderCDK"
        if p.is_dir():
            return str(p)
    return ""


# ----------------------------------------------------------------- catalog
def load_catalog(path: str):
    if not path:
        raise RuntimeError("尚未设置 CDK 目录")
    p = Path(path) / "cache" / "asset_catalog.json"
    if not p.is_file():
        raise RuntimeError("资产目录缓存不存在，请先在「设置」中重建资产目录")
    mtime = p.stat().st_mtime
    if _cache["catalog"] is None or _cache["catalog_path"] != str(p) or _cache["catalog_mtime"] != mtime:
        t0 = time.time()
        with p.open("r", encoding="utf-8") as f:
            _cache["catalog"] = json.load(f)
        _cache["catalog_path"] = str(p)
        _cache["catalog_mtime"] = mtime
        log("catalog loaded in %.2fs" % (time.time() - t0))
    return _cache["catalog"]


def catalog_facets(params):
    cdk = _cdk_dir(params)
    data = load_catalog(cdk)
    return {
        "ok": True,
        "count": data.get("count", len(data.get("assets") or [])),
        "kinds": data.get("kinds") or {},
        "countries": data.get("countries") or {},
        "generated": data.get("generated"),
        "roots": data.get("roots") or [],
    }


def catalog_query(params):
    cdk = _cdk_dir(params)
    data = load_catalog(cdk)
    q = str(params.get("q") or params.get("keyword") or "").strip()
    kind = str(params.get("kind") or "").strip()
    country = str(params.get("country") or "").strip()
    typ = str(params.get("type") or params.get("asset_type") or "").strip()
    page = max(1, _int(params.get("page"), 1))
    page_size = min(500, max(10, _int(params.get("page_size"), 120)))
    qn = _norm(q)
    words = [w for w in re.split(r"[\s,;]+", q) if w]
    assets = data.get("assets") or []
    rows = []
    for a in assets:
        t = a.get("t") or ""
        k = a.get("k") or ""
        c = a.get("c") or ""
        if typ and t != typ:
            continue
        if kind and k != kind:
            continue
        if country and c != country:
            continue
        if not qn:
            if not kind and not typ and k not in DEFAULT_KINDS:
                continue
        else:
            n = a.get("n") or ""
            p = a.get("p") or ""
            blob = _norm(n + " " + p + " " + t + " " + k + " " + c)
            if qn not in blob and not all(_norm(w) in blob for w in words):
                continue
        rows.append(a)
    rows.sort(key=lambda a: (COUNTRY_RANK.get(a.get("c") or "", 99),
                             KIND_RANK.get(a.get("k") or "", 99),
                             str(a.get("n") or "").lower()))
    total = len(rows)
    start = (page - 1) * page_size
    out = []
    for a in rows[start:start + page_size]:
        out.append({
            "name": a.get("n"),
            "type": a.get("t"),
            "type_cn": TYPE_CN.get(a.get("t") or "", a.get("t") or ""),
            "pack": a.get("p"),
            "kind": a.get("k"),
            "country": a.get("c"),
            "exportable": (a.get("t") in EXPORTABLE),
        })
    return {"ok": True, "total": total, "page": page, "page_size": page_size,
            "rows": out, "catalog_count": data.get("count", len(assets))}


# ------------------------------------------------------------------ game values
def stats_get(params):
    game = _game_dir(params)
    asset = str(params.get("asset") or params.get("name") or "").strip()
    if not game:
        raise RuntimeError("找不到游戏目录（需要含 aces.vromfs.bin）")
    if not asset:
        raise RuntimeError("缺少资产名")
    key = "|".join([asset, str(params.get("kind") or ""), str(params.get("pack") or ""),
                    str(params.get("country") or ""), str(params.get("unit_file") or "")])
    now = time.time()
    hit = _stats_cache.get(key)
    if hit and now - hit["time"] < 1800:
        return hit["data"]
    import wt_gamedata
    info = wt_gamedata.build_stats(
        game, asset,
        kind=(params.get("kind") or None),
        pack=(params.get("pack") or None),
        unit_file=(params.get("unit_file") or None),
        country=(params.get("country") or None),
    )
    if not info.get("ok"):
        raise RuntimeError(info.get("error") or "读取游戏数值失败")
    _stats_cache[key] = {"time": now, "data": info}
    return info


# ------------------------------------------------------------------ munitions
def load_munitions(cdk: str):
    if not cdk:
        raise RuntimeError("尚未设置 CDK 目录")
    p = Path(cdk) / "cache" / "munition_index.json"
    if not p.is_file():
        raise RuntimeError("弹药索引不存在，请先点击「建立 / 重建索引」（约 2-4 分钟）")
    mtime = p.stat().st_mtime
    if _cache["munitions"] is None or _cache["munitions_path"] != str(p) or _cache["munitions_mtime"] != mtime:
        with p.open("r", encoding="utf-8") as f:
            _cache["munitions"] = json.load(f)
        _cache["munitions_path"] = str(p)
        _cache["munitions_mtime"] = mtime
    return _cache["munitions"]


def munitions_query(params):
    data = load_munitions(_cdk_dir(params))
    q = str(params.get("q") or params.get("keyword") or "").strip()
    country = str(params.get("country") or "").strip()
    kind = str(params.get("kind") or "").strip()
    page = max(1, _int(params.get("page"), 1))
    page_size = min(500, max(10, _int(params.get("page_size"), 120)))
    qn = _norm(q)
    words = [_norm(w) for w in re.split(r"[\s,;]+", q) if w]
    rows = []
    for a in data.get("assets") or []:
        if kind and a.get("kind") != kind:
            continue
        if country and country not in (a.get("countries") or [a.get("country")]):
            continue
        if qn:
            blob = _norm(" ".join(str(a.get(k) or "") for k in (
                "name", "weapon", "weapon_blk", "type_cn", "guidance", "country")))
            if qn not in blob and not all(w in blob for w in words):
                continue
        rows.append(a)
    rows.sort(key=lambda a: (KIND_RANK.get(a.get("kind") or "", 9),
                             COUNTRY_RANK.get(a.get("country") or "", 99),
                             str(a.get("name") or "").lower()))
    total = len(rows)
    start = (page - 1) * page_size
    keys = ["name", "kind", "country", "countries", "weapon", "weapon_blk", "type", "type_cn",
            "guidance", "guidance_mode", "range_min_m", "range_max_m", "warhead_kg",
            "explosive_kg", "blast_radius_m", "mass_kg", "speed_ms", "caliber_mm",
            "penetration_text", "hitpower_text", "gnss", "gnss_text", "mitl", "mitl_text",
            "irccm", "irccm_text", "anti_radiation", "arm_text", "seeker", "seeker_fov"]
    out = [{k: a.get(k) for k in keys if a.get(k) not in (None, "", [], {})} for a in rows[start:start + page_size]]
    return {"ok": True, "total": total, "page": page, "page_size": page_size,
            "generated": data.get("generated"), "counts": data.get("counts") or {},
            "countries": data.get("countries") or [], "rows": out,
            "index_total": data.get("total", len(data.get("assets") or []))}


def munitions_detail(params):
    game = _game_dir(params)
    if not game:
        raise RuntimeError("找不到游戏目录（需要含 aces.vromfs.bin）")
    name = str(params.get("name") or "").strip()
    if not name:
        raise RuntimeError("缺少弹药名")
    import wt_gamedata
    info = wt_gamedata.build_munition_detail(
        game, name, kind=(params.get("kind") or None),
        weapon=(params.get("weapon") or params.get("weapon_blk") or None))
    if not info.get("ok"):
        raise RuntimeError(info.get("error") or "读取弹药详情失败")
    return info


# --------------------------------------------------------------------- levels
def levels_list(params):
    game = _game_dir(params)
    if not game:
        raise RuntimeError("找不到游戏目录（需要含 levels 目录）")
    lv = Path(game) / "levels"
    rows = []
    if lv.is_dir():
        for p in sorted(lv.glob("*.bin")):
            try:
                rows.append({"name": p.stem, "path": str(p), "size": p.stat().st_size})
            except OSError:
                pass
    return {"ok": True, "game": game, "count": len(rows), "levels": rows}


def weather_list(params):
    try:
        import weather
        return {"ok": True, "presets": weather.list_weather()}
    except Exception as exc:
        raise RuntimeError("天气预设读取失败: %s" % exc)


def cache_info(params):
    cdk = _cdk_dir(params)
    out = {"ok": True, "cdk": cdk}
    for key, rel in (("catalog", "cache/asset_catalog.json"),
                     ("munitions", "cache/munition_index.json")):
        p = Path(cdk) / rel if cdk else None
        if p and p.is_file():
            st = p.stat()
            item = {"exists": True, "size": st.st_size, "mtime": int(st.st_mtime)}
            try:
                if key == "catalog":
                    item["count"] = load_catalog(cdk).get("count")
                else:
                    d = load_munitions(cdk)
                    item["count"] = d.get("total")
                    item["generated"] = d.get("generated")
            except Exception as exc:
                item["error"] = str(exc)
            out[key] = item
        else:
            out[key] = {"exists": False}
    return out


def ping(params):
    return {"ok": True, "pong": True, "version": "2.1.1", "python": platform.python_version(), "root": str(ROOT)}



def batch_prepare(params):
    """Write selected asset / level names to temp files for export_dag batch."""
    assets = [str(x).strip() for x in (params.get("assets") or []) if str(x).strip()]
    levels = [str(x).strip() for x in (params.get("levels") or []) if str(x).strip()]
    if not assets and not levels:
        raise RuntimeError("没有选择任何模型或关卡")
    d = ROOT / "cache" / "batch"
    d.mkdir(parents=True, exist_ok=True)
    ap = d / "assets.txt"
    lp = d / "levels.txt"
    ap.write_text("\n".join(assets), encoding="utf-8")
    lp.write_text("\n".join(levels), encoding="utf-8")
    return {"ok": True, "assets_file": str(ap), "levels_file": str(lp),
            "assets": len(assets), "levels": len(levels)}


# --------------------------------------------------------------- tech tree
_TREE_COUNTRIES = [
    ("美国", "country_usa"), ("德国", "country_germany"), ("苏联", "country_ussr"),
    ("英国", "country_britain"), ("日本", "country_japan"), ("中国", "country_china"),
    ("意大利", "country_italy"), ("法国", "country_france"),
    ("瑞典", "country_sweden"), ("以色列", "country_israel"),
]
_TREE_MODES = [("陆军", "army"), ("直升机", "helicopters"), ("航空", "aviation"),
               ("海军", "ships"), ("海防艇", "boats")]
_TREE_COUNTRY_CN = {k: n for n, k in _TREE_COUNTRIES}
_TREE_RANK_ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
_LOC_CACHE = {}
_VROMFS_CACHE = {}
_PREVIEW_MAP_CACHE = {}
_PREVIEW_FOLDERS = ("tanks", "aircrafts", "ships")
_SHOP_IDS_CACHE = {}
_HIDDEN_CACHE = {}
_LOC_LOWER_CACHE = {}
_UNITTAGS_CACHE = {}


def _open_vromfs(game: str, name: str):
    if not game:
        raise RuntimeError("找不到游戏目录")
    key = (os.path.abspath(game), name)
    hit = _VROMFS_CACHE.get(key)
    if hit is not None:
        return hit
    import wt_gamedata
    if wt_gamedata.VROMFs is None:
        raise RuntimeError("VROMFs 解析组件未加载")
    path = os.path.join(game, name)
    t0 = time.time()
    vromfs = wt_gamedata.VROMFs(path)
    _VROMFS_CACHE[key] = vromfs
    log("vromfs %s loaded in %.2fs" % (name, time.time() - t0))
    return vromfs


def _vromfs_file(vromfs, name: str):
    for f in vromfs.get_files():
        if "/".join(f.true_name) == name:
            return f
    raise RuntimeError("VROMFs 中找不到 %s" % name)


def _clean_text(s) -> str:
    s = str(s or "")
    s = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", s)
    # WT's localization uses U+2580..U+259F as inline icon placeholders.
    s = re.sub(r"[\u2580-\u259f]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _load_unit_names(game: str):
    key = os.path.abspath(game)
    hit = _LOC_CACHE.get(key)
    if hit is not None:
        return hit
    import csv
    import io
    vromfs = _open_vromfs(game, "lang.vromfs.bin")
    raw = vromfs.open_file(_vromfs_file(vromfs, "lang/units.csv"))
    if isinstance(raw, (bytes, bytearray)):
        text = raw.decode("utf-8-sig", "replace")
    else:
        text = str(raw)
    names = {}
    try:
        rows = csv.reader(io.StringIO(text), delimiter=";")
        next(rows, None)
        for row in rows:
            if not row:
                continue
            uid = _clean_text(row[0])
            if not uid:
                continue
            en = _clean_text(row[1]) if len(row) > 1 else ""
            zh = _clean_text(row[10]) if len(row) > 10 else ""
            names[uid] = (en or uid, zh or en or uid)
    except Exception as exc:
        log("units.csv parse failed: %s" % exc)
    _LOC_CACHE[key] = names
    return names


def _unit_label(unit: str, names):
    for suffix in ("_shop", "_1", ""):
        hit = names.get(unit + suffix)
        if hit:
            en, zh = hit
            zh = re.sub(r"\s+", " ", zh)
            en = re.sub(r"\s+", " ", en)
            if zh and zh != en:
                return {"zh": zh, "en": en}
            if zh:
                return {"zh": zh, "en": en or zh}
    return {"zh": unit, "en": unit}


def _preview_url(game: str, unit: str, kind: str = ""):
    """Extract the game's AVIF thumbnail and return its cache.local URL."""
    unit = str(unit or "").strip()
    if not unit or not game:
        return ""
    cache_root = ROOT / "cache" / "previews"
    if kind == "坦克":
        folders = ("tanks",)
    elif kind in ("飞机", "直升机"):
        folders = ("aircrafts",)
    elif kind == "舰船":
        folders = ("ships",)
    else:
        folders = _PREVIEW_FOLDERS
    for folder in folders:
        dest = cache_root / folder / (unit + ".avif")
        if dest.is_file() and dest.stat().st_size > 0:
            return "https://warthunderddl-cache.local/previews/%s/%s.avif" % (folder, unit)
    try:
        vromfs = _open_vromfs(game, "ui/tex.vromfs.bin")
        key = os.path.abspath(game)
        lowmap = _PREVIEW_MAP_CACHE.get(key)
        if lowmap is None:
            lowmap = {}
            for f in vromfs.get_files():
                tn = f.true_name
                rel = "/".join(tn) if isinstance(tn, (list, tuple)) else str(tn)
                lowmap[rel.lower()] = f
            _PREVIEW_MAP_CACHE[key] = lowmap
        for folder in folders:
            name = "%s/%s.avif" % (folder, unit)
            f = lowmap.get(name.lower())
            if f is None:
                continue
            raw = vromfs.open_file(f)
            if not isinstance(raw, (bytes, bytearray)) or len(raw) < 32:
                continue
            dest = cache_root / folder / (unit + ".avif")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(bytes(raw))
            return "https://warthunderddl-cache.local/previews/%s/%s.avif" % (folder, unit)
    except Exception as exc:
        log("preview %s failed: %s" % (unit, exc))
    return ""


def _tree_value_node(unit, val, names, game, kind_cn, depth=0):
    if not isinstance(val, dict) or depth > 8:
        return None
    meta = ("image", "rank", "reqAir", "gift", "slaveUnit", "marketplaceItemdefId",
            "event", "rankPosXY", "showOnlyWhenBought", "hidden", "customShopItem")
    children = []
    for k, v in val.items():
        if k in meta or not isinstance(v, dict):
            continue
        child = _tree_value_node(k, v, names, game, kind_cn, depth + 1)
        if child:
            children.append(child)
    rank = _int(val.get("rank"), 0)
    if not rank and children:
        ranks = [c.get("rank") or 0 for c in children if c.get("rank")]
        rank = min(ranks) if ranks else 0
    label = _unit_label(unit, names)
    node = {
        "id": unit,
        "name": label["zh"],
        "name_en": label["en"],
        "rank": rank,
        "rank_label": _TREE_RANK_ROMAN[rank] if 0 <= rank < len(_TREE_RANK_ROMAN) else "",
        "group": bool(children),
    }
    if children:
        if len(children) > 1:
            node["name"] = children[0]["name"] + " 等"
            if label["zh"] != unit:
                node["name"] = label["zh"]
        node["children"] = children
        cover = ""
        for child in children:
            cover = child.get("preview") or _preview_url(game, child["id"], kind_cn)
            if cover:
                break
        node["preview"] = cover
        node["child_count"] = len(children)
    else:
        node["preview"] = _preview_url(game, unit, kind_cn)
    node["gift"] = bool(val.get("gift"))
    node["premium"] = bool(val.get("gift") or val.get("marketplaceItemdefId") or val.get("event"))
    return node


def tree_get(params):
    game = _game_dir(params)
    if not game:
        raise RuntimeError("找不到游戏目录（需要含 char.vromfs.bin）")
    country_cn = str(params.get("country") or "德国").strip()
    mode_cn = str(params.get("mode") or "陆军").strip()
    country_key = dict(_TREE_COUNTRIES).get(country_cn)
    if not country_key:
        country_key = country_cn if country_cn.startswith("country_") else "country_germany"
        country_cn = _TREE_COUNTRY_CN.get(country_key, country_cn)
    mode_key = dict(_TREE_MODES).get(mode_cn)
    if not mode_key:
        mode_key = mode_cn if mode_cn in [m for _, m in _TREE_MODES] else "army"
        mode_cn = next((n for n, m in _TREE_MODES if m == mode_key), mode_cn)
    shop = _open_vromfs(game, "char.vromfs.bin")
    root = shop.open_file(_vromfs_file(shop, "config/shop.blk"))
    root = root.get("root", root)
    names = _load_unit_names(game)
    categories = []
    countries = []
    for cn, key in _TREE_COUNTRIES:
        node = root.get(key) or {}
        modes = []
        for mcn, mkey in _TREE_MODES:
            if isinstance(node.get(mkey), dict) and node.get(mkey).get("range"):
                modes.append(mcn)
        countries.append({"name": cn, "key": key, "modes": modes})
        categories.append(cn)
    country_node = root.get(country_key) or {}
    mode_node = country_node.get(mode_key) or {}
    columns = []
    total = 0
    for ci, col in enumerate(mode_node.get("range") or []):
        if not isinstance(col, dict):
            continue
        nodes = []
        for unit, val in col.items():
            node = _tree_value_node(unit, val, names, game, mode_cn)
            if node:
                nodes.append(node)
        total += len(nodes)
        columns.append({"index": ci, "nodes": nodes, "count": len(nodes)})
    return {
        "ok": True, "country": country_cn, "country_key": country_key,
        "mode": mode_cn, "mode_key": mode_key, "countries": countries,
        "modes": [m for m, _ in _TREE_MODES], "columns": columns,
        "total": total, "unit_count": total,
        "has_preview": sum(1 for c in columns for n in (c.get("nodes") or []) if n.get("preview")),
    }


def preview_get(params):
    game = _game_dir(params)
    unit = str(params.get("unit") or "").strip()
    kind = str(params.get("kind") or "").strip()
    url = _preview_url(game, unit, kind)
    return {"ok": True, "unit": unit, "url": url, "found": bool(url)}


# ----------------------------------------------------- units outside the tech tree
_HIDDEN_BAD = re.compile(
    r"(?:^|_)(dummy|test|killstreak|debris|preset|target|empty|buoy|aaa|spawn|support|default|ai|fake)(?:_|$)")
_HIDDEN_SUFFIX = re.compile(
    r"_(?:destroyed_unit|wreck|burned|tutorial|skeleton|snow(?:ed)?|fallen|race|torpedoes|"
    r"depth_charges|mines|bomb_mortars?|searchlight[^/]*|ec|noguns|damaged|collision)$")
_HIDDEN_TAG_META = {"image", "rank", "reqAir", "gift", "slaveUnit", "marketplaceItemdefId",
                    "event", "rankPosXY", "showOnlyWhenBought", "hidden", "customShopItem"}


def _shop_tree_ids(game: str):
    """Return every unit ID referenced by config/shop.blk (lower case)."""
    key = os.path.abspath(game)
    hit = _SHOP_IDS_CACHE.get(key)
    if hit is not None:
        return hit
    shop = _open_vromfs(game, "char.vromfs.bin")
    root = shop.open_file(_vromfs_file(shop, "config/shop.blk"))
    root = root.get("root", root)
    ids = set()

    def visit(uid, val, depth=0):
        if not isinstance(uid, str) or uid in _HIDDEN_TAG_META or depth > 12:
            return
        ids.add(uid.lower())
        if not isinstance(val, dict):
            return
        for k, v in val.items():
            if k not in _HIDDEN_TAG_META and isinstance(v, dict):
                visit(k, v, depth + 1)

    for _cn, country_key in _TREE_COUNTRIES:
        country_node = root.get(country_key) or {}
        for _mn, mode_key in _TREE_MODES:
            mode_node = country_node.get(mode_key) or {}
            for col in mode_node.get("range") or []:
                if not isinstance(col, dict):
                    continue
                for uid, val in col.items():
                    if uid not in _HIDDEN_TAG_META:
                        visit(uid, val)
    _SHOP_IDS_CACHE[key] = ids
    return ids


def _unit_file_stems(game: str):
    """Map model file stems to a coarse kind for units not necessarily in shop.blk."""
    import wt_gamedata
    gd = wt_gamedata.GameData(game)
    gd.load()
    stems = {}
    for name in gd._names:
        low = str(name).lower()
        if not low.endswith(".blk"):
            continue
        kind = ""
        for prefix, kind_cn in (("gamedata/units/tankmodels/", "坦克"),
                                ("gamedata/units/ships/", "舰船"),
                                ("gamedata/flightmodels/", "飞机")):
            if low.startswith(prefix):
                rest = low[len(prefix):]
                if rest and "/" not in rest:
                    kind = kind_cn
                    break
        if not kind:
            continue
        stem = os.path.splitext(os.path.basename(low))[0]
        if stem:
            stems.setdefault(stem, kind)
    return stems


def _unittags(game: str):
    key = os.path.abspath(game)
    hit = _UNITTAGS_CACHE.get(key)
    if hit is not None:
        return hit
    shop = _open_vromfs(game, "char.vromfs.bin")
    raw = shop.open_file(_vromfs_file(shop, "config/unittags.blk"))
    units = raw.get("root", raw) if isinstance(raw, dict) else {}
    low = {str(k).lower(): v for k, v in units.items() if isinstance(v, dict)}
    _UNITTAGS_CACHE[key] = low
    return low


def _hidden_label(unit: str, names, game: str):
    """Look up a localized name for hidden units, tolerating case, dir prefixes and aliases."""
    key = os.path.abspath(game)
    low = _LOC_LOWER_CACHE.get(key)
    if low is None:
        low = {k.lower(): v for k, v in names.items()}
        _LOC_LOWER_CACHE[key] = low
    bases = [unit]
    dash = unit.replace("-", "_")
    if dash != unit:
        bases.append(dash)
    prefixes = ("", "ships/", "tracked_vehicles/", "wheeled_vehicles/", "air_defence/")
    for base in bases:
        for pre in prefixes:
            for suffix in ("_shop", "_0", "_1", ""):
                hit = low.get((pre + base + suffix).lower())
                if hit:
                    en, zh = hit
                    zh = re.sub(r"\s+", " ", zh).strip() or unit
                    en = re.sub(r"\s+", " ", en).strip() or unit
                    return {"zh": zh, "en": en}
    # Hidden files often use a short alias (mi-35 -> mi_35m_shop, hunter_f9 ->
    # hunter_f9_rhodesia_shop); fall back to the shortest prefixed key.
    for base in bases:
        needle = base.lower() + "_"
        for pre in prefixes:
            cands = [k for k in low if k.startswith(pre + needle)
                     and (k.endswith("_shop") or k.endswith("_0"))]
            if cands:
                hit = low[min(cands, key=len)]
                en, zh = hit
                zh = re.sub(r"\s+", " ", zh).strip() or unit
                en = re.sub(r"\s+", " ", en).strip() or unit
                return {"zh": zh, "en": en}
    return {"zh": unit, "en": unit}


def _hidden_rows(game: str):
    key = os.path.abspath(game)
    hit = _HIDDEN_CACHE.get(key)
    if hit is not None:
        return hit
    tree_ids = _shop_tree_ids(game)
    stems = _unit_file_stems(game)
    tags_low = _unittags(game)
    names = _load_unit_names(game)
    rows = []
    for unit, kind in stems.items():
        if unit in tree_ids:
            continue
        if unit in ("cargo_ship", "fishboat", "barge"):
            continue
        if _HIDDEN_BAD.search(unit) or _HIDDEN_SUFFIX.search(unit):
            continue
        tag = tags_low.get(unit)
        country = ""
        tagged = False
        if tag:
            tagged = True
            tag_type = str(tag.get("type") or "").lower()
            tag_tags = tag.get("tags") or {}
            if tag_type == "human" or tag_tags.get("human"):
                continue
            if tag_type == "helicopter":
                kind = "直升机"
            elif tag_type == "aircraft":
                kind = "飞机"
            elif tag_type == "tank":
                kind = "坦克"
            elif tag_type == "ship":
                kind = "舰船"
            for ck in tag_tags:
                if ck in _TREE_COUNTRY_CN:
                    country = _TREE_COUNTRY_CN[ck]
                    break
        label = _hidden_label(unit, names, game)
        rows.append({
            "id": unit,
            "kind": kind,
            "country": country,
            "name": label["zh"],
            "name_en": label["en"],
            "tagged": tagged,
        })
    rows.sort(key=lambda r: (KIND_RANK.get(r["kind"], 99),
                             COUNTRY_RANK.get(r["country"], 99),
                             r["name"].lower(), r["id"]))
    _HIDDEN_CACHE[key] = rows
    return rows


def hidden_get(params):
    game = _game_dir(params)
    if not game:
        raise RuntimeError("找不到游戏目录（需要含 char.vromfs.bin）")
    rows = _hidden_rows(game)
    q = str(params.get("q") or "").strip().lower()
    kind = str(params.get("kind") or "全部").strip()
    country = str(params.get("country") or "全部").strip()
    filtered = rows
    if kind and kind != "全部":
        filtered = [r for r in filtered if r["kind"] == kind]
    if country and country != "全部":
        if country == "未标注":
            filtered = [r for r in filtered if not r["country"]]
        else:
            filtered = [r for r in filtered if r["country"] == country]
    if q:
        filtered = [r for r in filtered if q in r["id"].lower()
                    or q in str(r["name"]).lower() or q in str(r["name_en"]).lower()]
    try:
        page = max(1, int(params.get("page") or 1))
    except Exception:
        page = 1
    try:
        page_size = int(params.get("page_size") or 36)
    except Exception:
        page_size = 36
    page_size = max(12, min(96, page_size))
    total = len(filtered)
    pages = max(1, (total + page_size - 1) // page_size)
    if page > pages:
        page = pages
    start = (page - 1) * page_size
    out = []
    for row in filtered[start:start + page_size]:
        item = dict(row)
        item["preview"] = _preview_url(game, row["id"], row["kind"])
        out.append(item)
    kind_counts = {}
    country_counts = {}
    for row in rows:
        kind_counts[row["kind"]] = kind_counts.get(row["kind"], 0) + 1
        country_counts[row["country"] or "未标注"] = country_counts.get(row["country"] or "未标注", 0) + 1
    kinds = [{"name": k, "count": kind_counts[k]} for k in KIND_ORDER if kind_counts.get(k)]
    countries = [{"name": c, "count": country_counts[c]} for c in COUNTRY_ORDER if country_counts.get(c)]
    if country_counts.get("未标注"):
        countries.append({"name": "未标注", "count": country_counts["未标注"]})
    return {"ok": True, "rows": out, "total": total, "all_total": len(rows),
            "page": page, "page_size": page_size, "pages": pages,
            "kinds": kinds, "countries": countries}


# ----------------------------------------------------------------- user skins
def _userskins_dir(game: str) -> Path:
    p = Path(game) / "UserSkins"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _safe_skin_root(game: str) -> Path:
    return _userskins_dir(game).resolve()


def _skin_blk_info(p: Path):
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None
    unit = p.stem
    m = re.search(r'name:t\s*=\s*"([^"]*)"', text)
    name = m.group(1) if m else p.stem
    entries = []
    for mm in re.finditer(r"(set_tex|replace_tex|replace_tex_lod)\s*\{(.*?)\}", text, re.S):
        block = mm.group(2)
        fields = dict(re.findall(r'(\w+):t\s*=\s*"([^"]*)"', block))
        if fields:
            fields["_kind"] = mm.group(1)
            entries.append(fields)
    return {"unit": unit, "name": name, "entries": entries}


def skins_list(params):
    game = _game_dir(params)
    if not game:
        raise RuntimeError("找不到游戏目录（需要含 UserSkins）")
    base = _userskins_dir(game)
    rows = []
    for dirpath, _dirs, files in os.walk(base):
        for fn in files:
            if not fn.lower().endswith(".blk"):
                continue
            p = Path(dirpath) / fn
            try:
                info = _skin_blk_info(p)
                if not info:
                    continue
                st = p.stat()
                textures = [x for x in files if x.lower().endswith(
                    (".dds", ".tga", ".png", ".jpg", ".jpeg", ".bmp"))]
                size = 0
                for x in textures:
                    try:
                        size += (Path(dirpath) / x).stat().st_size
                    except OSError:
                        pass
                rel_dir = os.path.relpath(dirpath, base)
                shown = (info["name"] or "").strip()
                if not shown or shown.lower() == "user":
                    shown = os.path.basename(dirpath.rstrip("\\/")) or info["unit"]
                rows.append({
                    "unit": info["unit"], "name": shown,
                    "folder": "" if rel_dir == "." else rel_dir,
                    "path": str(p), "dir": str(dirpath),
                    "blk": fn, "textures": len(textures), "size": size,
                    "mtime": int(st.st_mtime), "entries": len(info["entries"]),
                    "preview": _preview_url(game, info["unit"]),
                })
            except Exception as exc:
                log("skin %s: %s" % (p, exc))
    rows.sort(key=lambda r: (-r["mtime"], r["name"].lower()))
    return {"ok": True, "game": game, "root": str(base), "count": len(rows),
            "total_textures": sum(r["textures"] for r in rows), "skins": rows[:500]}


def skins_detail(params):
    game = _game_dir(params)
    if not game:
        raise RuntimeError("找不到游戏目录")
    path = Path(str(params.get("path") or ""))
    base = _safe_skin_root(game)
    try:
        resolved = path.resolve()
        resolved.relative_to(base)
    except Exception:
        raise RuntimeError("涂装路径不在游戏 UserSkins 目录中")
    if not resolved.is_file():
        raise RuntimeError("涂装文件不存在")
    info = _skin_blk_info(resolved)
    if not info:
        raise RuntimeError("无法解析涂装文件")
    if not info["name"] or info["name"].lower() == "user":
        info["name"] = resolved.parent.name
    files = []
    for f in sorted(resolved.parent.iterdir(), key=lambda x: x.name.lower()):
        if not f.is_file():
            continue
        try:
            st = f.stat()
        except OSError:
            continue
        files.append({"name": f.name, "size": st.st_size,
                      "ext": f.suffix.lower().lstrip("."),
                      "is_blk": f.suffix.lower() == ".blk"})
    info.update({"ok": True, "path": str(resolved), "dir": str(resolved.parent),
                 "files": files, "textures": sum(1 for x in files if x["ext"] in ("dds", "tga", "png", "jpg", "jpeg")),
                 "size": sum(x["size"] for x in files)})
    return info


def skins_import(params):
    game = _game_dir(params)
    if not game:
        raise RuntimeError("找不到游戏目录")
    src = Path(str(params.get("source") or "")).strip()
    if not src.is_dir():
        raise RuntimeError("请选择涂装文件夹")
    name = str(params.get("name") or src.name).strip()
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name) or "custom_skin"
    base = _userskins_dir(game)
    dest = base / name
    if dest.exists():
        i = 2
        while (base / ("%s_%d" % (name, i))).exists():
            i += 1
        dest = base / ("%s_%d" % (name, i))
    import shutil
    shutil.copytree(src, dest)
    blk = next((x for x in dest.rglob("*.blk")), None)
    if not blk:
        shutil.rmtree(dest, ignore_errors=True)
        raise RuntimeError("所选文件夹里没有涂装 .blk 文件")
    return {"ok": True, "dest": str(dest), "name": dest.name, "blk": str(blk)}


def _find_model_asset(params, unit: str):
    cdk = _cdk_dir(params)
    data = load_catalog(cdk)
    assets = [a for a in (data.get("assets") or [])
              if a.get("t") in EXPORTABLE and not str(a.get("n") or "").endswith(("_dmg", "_xray"))]
    low = unit.lower()
    stripped = re.sub(r"^(germ|us|ussr|uk|jp|cn|fr|it|sw|il|bu|ar|fi|hu|ro|tr|za)_", "", low)
    scored = []
    for a in assets:
        n = str(a.get("n") or "").lower()
        p = str(a.get("p") or "").lower().replace("/", "\\")
        score = 0
        if n == low:
            score = 100
        elif n == stripped:
            score = 95
        elif ("\\" + low + ".grp") in p:
            score = 90
        elif low and low in p:
            score = 70
        elif stripped and stripped in n:
            score = 50
        if score:
            scored.append((score, a))
    scored.sort(key=lambda x: -x[0])
    return scored[0][1] if scored else None


def skins_template(params):
    """Export the vehicle's own textures and write an editable WT user-skin .blk."""
    game = _game_dir(params)
    cdk = _cdk_dir(params)
    unit = str(params.get("unit") or "").strip()
    out_dir = Path(str(params.get("out_dir") or "").strip())
    if not game or not cdk:
        raise RuntimeError("需要先设置游戏目录与 CDK 目录")
    if not unit:
        raise RuntimeError("缺少载具 ID")
    if not str(out_dir):
        out_dir = ROOT / "cache" / "skin_templates" / _safe(unit)
    out_dir.mkdir(parents=True, exist_ok=True)
    asset = _find_model_asset(params, unit)
    if not asset:
        raise RuntimeError("在资产目录中找不到载具 %s 的模型" % unit)
    tmp = out_dir / "_base"
    if tmp.exists():
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    script = ROOT / "tools" / "exporter" / "export_dag.py"
    cmd = [sys.executable, str(script), "export", "--cdk", cdk, "--game-dir", game,
           "--asset", asset.get("n"), "--out", str(tmp), "--textures"]
    proc = __import__("subprocess").run(cmd, cwd=str(ROOT), capture_output=True,
                                       text=True, encoding="utf-8", errors="replace", timeout=300)
    log((proc.stdout or "")[-4000:])
    if proc.returncode != 0:
        raise RuntimeError("导出默认贴图失败：%s" % ((proc.stderr or proc.stdout or "")[-500:]))
    textures = []
    tex_dir = tmp / "textures"
    if tex_dir.is_dir():
        textures = sorted([x for x in tex_dir.iterdir() if x.is_file()])
    if not textures:
        textures = sorted([x for x in tmp.rglob("*.dds") if x.is_file()])
    if not textures:
        raise RuntimeError("导出成功但没有找到贴图文件")
    import shutil
    written = []
    for f in textures:
        shutil.copy2(f, out_dir / f.name)
        written.append(f.name)
    lines = ['name:t="user"', "", "# War Thunder user skin template for %s" % unit, ""]
    for fn in written:
        base = Path(fn).stem
        param = '  param:t="camo_skin_tex"\n' if re.search(r"_c($|_)", base, re.I) or base.endswith("_c") else ""
        lines.append('replace_tex{')
        lines.append('  from:t="%s*"' % base)
        lines.append('  to:t="%s"' % fn)
        if param:
            lines.append(param.rstrip("\n"))
        lines.append('}')
        lines.append("")
    blk = out_dir / (unit + ".blk")
    blk.write_text("\n".join(lines), encoding="utf-8")
    (out_dir / "说明.txt").write_text(
        "War Thunder 自定义涂装模板\n\n"
        "1. 修改导出的 DDS/TGA/PNG 贴图（保留文件名与尺寸）。\n"
        "2. 将整个文件夹复制到 游戏目录\\UserSkins\\<皮肤名>\\。\n"
        "3. 在游戏机库 -> 外观 -> 涂装 中选择该用户涂装。\n\n"
        "载具 ID：%s\n模型资产：%s\n贴图数量：%d\n" % (unit, asset.get("n"), len(written)),
        encoding="utf-8")
    return {"ok": True, "unit": unit, "asset": asset.get("n"), "out_dir": str(out_dir),
            "blk": str(blk), "textures": len(written), "files": written[:80]}


def skins_open(params):
    path = str(params.get("path") or "").strip()
    if not path:
        raise RuntimeError("目录为空")
    __import__("subprocess").Popen(["explorer.exe", path])
    return {"ok": True}


HANDLERS = {
    "ping": ping,
    "batch.prepare": batch_prepare,
    "catalog.facets": catalog_facets,
    "catalog.query": catalog_query,
    "stats.get": stats_get,
    "munitions.query": munitions_query,
    "munitions.detail": munitions_detail,
    "levels.list": levels_list,
    "weather.list": weather_list,
    "cache.info": cache_info,
    "tree.get": tree_get,
    "preview.get": preview_get,
    "hidden.get": hidden_get,
    "skins.list": skins_list,
    "skins.detail": skins_detail,
    "skins.import": skins_import,
    "skins.template": skins_template,
    "skins.open": skins_open,
}


def main() -> int:
    emit({"event": "backend.ready", "version": "2.1.1", "python": platform.python_version(), "root": str(ROOT)})
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        mid = None
        try:
            req = json.loads(raw)
            mid = req.get("id")
            method = str(req.get("method") or "")
            params = req.get("params") or {}
            fn = HANDLERS.get(method)
            if fn is None:
                raise RuntimeError("未知后端命令: %s" % method)
            data = fn(params)
            emit({"id": mid, "ok": True, "data": data})
        except Exception as exc:
            log("backend error: %s\n%s" % (exc, traceback.format_exc()))
            emit({"id": mid, "ok": False, "error": str(exc)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
