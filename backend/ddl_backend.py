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
    return {"ok": True, "pong": True, "version": "2.0.3", "python": platform.python_version(), "root": str(ROOT)}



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
}


def main() -> int:
    emit({"event": "backend.ready", "version": "2.0.3", "python": platform.python_version(), "root": str(ROOT)})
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
