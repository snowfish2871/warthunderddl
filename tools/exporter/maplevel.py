# -*- coding: utf-8 -*-
"""War Thunder level (.bin) terrain extraction for Blender import.

The level format is a Dagor bank file.  We reuse Dagor-Asset-Explorer's
LandMesh parser after two local patches (version-string alignment and
optional land-class parsing); the land-class block of current builds no
longer matches DAE, but terrain geometry does not need it.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DAE_SRC = os.path.join(HERE, "third_party", "Dagor-Asset-Explorer", "src", "dae")
if not os.path.isdir(DAE_SRC):
    DAE_SRC = os.path.abspath(os.path.join(HERE, "..", "third_party", "Dagor-Asset-Explorer", "src", "dae"))

for p in (os.path.join(HERE, "headless"), HERE, DAE_SRC):
    if p not in sys.path:
        sys.path.insert(0, p)

from util.fileread import BinFile  # noqa: E402
from util.decompression import CompressedData  # noqa: E402
from parse.dbld import DagorBinaryLevelData  # noqa: E402


def _silence_dae():
    try:
        import util.log as daelog
        daelog.log = lambda *a, **k: None
    except Exception:
        pass


_silence_dae()


def scan_blocks(raw):
    """Return {block_name: payload_offset} for a DBLD bank file."""
    if raw[:8] != b"DBLD3x64":
        raise ValueError("not a Dagor level file (bad magic)")
    meta_sz = struct.unpack_from("I", raw, 12)[0]
    p = meta_sz + 0x10
    blocks = {}
    while p + 8 <= len(raw):
        size = struct.unpack_from("I", raw, p)[0]
        if size == 0:
            break
        name = raw[p + 4:p + 8].replace(b"\x00", b"").decode("latin-1")
        blocks[name] = p + 8
        if name == "END":
            break
        p += size + 4
    return blocks


class LevelTerrain:
    def __init__(self, level_path):
        self.level_path = level_path
        with open(level_path, "rb") as f:
            self.raw = f.read()
        self.blocks = scan_blocks(self.raw)

        self.level = DagorBinaryLevelData(level_path)
        self.level.computeData()

        self._load_land_mesh()

    def _load_land_mesh(self):
        if "lmap" not in self.blocks:
            raise ValueError("level has no lmap block (no landscape)")
        bf = BinFile(self.raw)
        bf.seek(self.blocks["lmap"], 0)
        self.level.processBin("lmap", bf, self.blocks["lmap"])
        self.lmesh = self.level.lmap.lmesh
        self.mvd = self.lmesh.matVData
        self.mvd.computeData()

        self.vdatas = {}
        for idx in range(self.mvd.getVDCount()):
            try:
                self.vdatas[idx] = self.mvd.getVertexData(idx)
            except Exception:
                pass
        self.flat_indices = {}
        for idx, vd in self.vdatas.items():
            self.flat_indices[idx] = [i for f in vd.getFaces() for i in f]

        self.map_size = tuple(self.level.lmap.mapSize)
        self.land_cell_size = self.level.lmap.landCellSize

    def cell_world_bounds(self, cell_idx):
        bmin, bmax = self.lmesh.cellBounds[cell_idx]
        return bmin, bmax

    def terrain_elems(self):
        """Yield (cell_idx, verts_world, faces) for valid terrain elements."""
        for cell_idx, cell in enumerate(self.lmesh.cells):
            bmin, bmax = self.cell_world_bounds(cell_idx)
            span = [bmax[i] - bmin[i] for i in range(3)]
            for _ofs, shader_mesh in cell.land:
                for el in shader_mesh.elems:
                    vd = self.vdatas.get(el.vData)
                    if vd is None:
                        continue
                    flat = self.flat_indices[el.vData]
                    start = el.startI
                    count = 3 * el.numFace
                    if start + count > len(flat):
                        continue
                    seg = flat[start:start + count]
                    lo, hi = el.startV, el.startV + el.numV
                    if not all(lo <= i < hi for i in seg):
                        continue

                    verts = vd.getVertices()[lo:hi]
                    world = []
                    for v in verts:
                        world.append(tuple(
                            bmin[i] + (v[i] + 1.0) * 0.5 * span[i] for i in range(3)
                        ))
                    faces = []
                    for k in range(0, count, 3):
                        faces.append((seg[k] - lo, seg[k + 1] - lo, seg[k + 2] - lo))
                    yield cell_idx, world, faces

    # ---------------------------------------------------------------
    # Engine-accurate rendinst (RIGz pregen) decoding.
    #
    # The cell streams are written by daEditorX exportGenEntities():
    # for every layer a *struct* block (RendInstGenData: cells tab,
    # entCnt tab, pregen pools) is followed by a *cdata* raw block that
    # holds one compressed block per cell, at cdata-relative offsets
    # stored in Cell.riDataRelOfs.  Every cell block is a flat sequence
    # of instance records (subcell by subcell):
    #   tm16 : 12 int16   (matrix/256, pos*32767/cell_size)
    #   tm32 : 12 int32   (matrix/16777216, pos*65536)
    #   pos  :  4 int16   (x, y, z, scale*256)
    # followed by perInstDataDwords * int32 when !zeroInstSeeds.
    # ---------------------------------------------------------------
    def _rigz_regions(self):
        """Return raw cdata regions (one per RIGz layer)."""
        raw = self.raw
        off = self.blocks.get("RIGz")
        if off is None:
            return []
        regions = []
        layers = getattr(self.level, "riGenLayers", []) or []
        cur = off
        for _ in range(max(1, len(layers))):
            try:
                bf = BinFile(raw)
                bf.seek(cur, 0)
                cd = CompressedData(bf)
                cd.decompress()
                nxt = cur + 4 + cd.cSz
            except Exception:
                break
            if nxt + 4 > len(raw):
                break
            sz = raw[nxt] | (raw[nxt + 1] << 8) | (raw[nxt + 2] << 16)
            if raw[nxt + 3] != 0:
                break
            regions.append(raw[nxt + 4:nxt + 4 + sz])
            cur = nxt + 4 + sz
        return regions

    @staticmethod
    def _cell_data(region, offset):
        bf = BinFile(region)
        bf.seek(offset, 0)
        cd = CompressedData(bf)
        return cd.decompress()

    @staticmethod
    def _cell_plan(layer, cell):
        """[(pool_index, count), ...] in stream order, or None on bad data."""
        plan = []
        for s in range(64):
            a = cell.entCnt[s]
            b = cell.entCnt[s + 1]
            if b <= a:
                continue
            if a < 0 or b > len(layer.entCnt):
                return None
            for idx in range(a, b):
                cen = layer.entCnt[idx]
                ri = cen.riResIdxLow | (cen.riResIdxHigh << 10)
                if ri >= len(layer.pregenEnts):
                    return None
                plan.append((ri, cen.riCount))
        return plan

    @staticmethod
    def _plan_size(layer, plan, tm32):
        dwords = layer.perInstDataDwords
        total = 0
        for ri, cnt in plan:
            pool = layer.pregenEnts[ri]
            stride = 8 if pool.posInst else (48 if tm32 else 24)
            if not getattr(pool, "zeroInstSeeds", 0):
                stride += 4 * dwords
            total += stride * cnt
        return total

    def collect_instances_v2(self, include_vegetation=False):
        """Engine-accurate {name: [((X, Z, height), matrix4x4), ...]}.

        matrix rows are transform columns scaled by 1/256 (tm16), so yaw in
        game space is atan2(matrix[0][1], matrix[0][0]).
        Vegetation (posInst pools: trees/bushes) is skipped unless requested.
        """
        out = {}
        regions = self._rigz_regions()
        layers = getattr(self.level, "riGenLayers", []) or []
        stats = {"layers": len(layers), "cells": 0, "ok": 0, "fail": 0, "instances": 0,
                 "tm16": 0, "tm32": 0, "pos": 0, "unplaced": 0, "veg_skipped": 0}
        for li, layer in enumerate(layers):
            if li >= len(regions):
                break
            region = regions[li]
            dwords = layer.perInstDataDwords
            cell_xz = float(layer.cellSz) * float(layer.grid2world)
            if cell_xz <= 0:
                continue
            num_w = max(1, int(layer.numCellW))
            v_xz = cell_xz / 32767.0
            for cid, cell in enumerate(layer.cells):
                ofs = cell.riDataRelOfs & 0xFFFFFFFF
                if ofs == 0xFFFFFFFF or ofs >= len(region):
                    continue
                stats["cells"] += 1
                try:
                    data = self._cell_data(region, ofs)
                except Exception:
                    stats["fail"] += 1
                    continue
                if data is None:
                    stats["fail"] += 1
                    continue
                plan = self._cell_plan(layer, cell)
                if plan is None:
                    stats["fail"] += 1
                    continue
                tm32 = None
                if self._plan_size(layer, plan, False) == len(data):
                    tm32 = False
                elif self._plan_size(layer, plan, True) == len(data):
                    tm32 = True
                if tm32 is None:
                    stats["fail"] += 1
                    continue
                stats["ok"] += 1

                col = cid % num_w
                row = cid // num_w
                ox = self.level.riGenLayers[li].world0Vxz[0] + col * cell_xz
                oz = self.level.riGenLayers[li].world0Vxz[1] + row * cell_xz
                ht_delta = cell.htDelta if cell.htDelta else 0x2000
                oy = cell.htMin
                sy = ht_delta / 32767.0
                pos_scale = 65536.0 if tm32 else 1.0

                off = 0
                for ri, cnt in plan:
                    pool = layer.pregenEnts[ri]
                    name = getattr(pool, "riName", None)
                    pos_inst = bool(pool.posInst)
                    zero = bool(getattr(pool, "zeroInstSeeds", 0))
                    if pos_inst:
                        rec, stride = 8, 8
                    elif tm32:
                        rec, stride = 48, 48
                    else:
                        rec, stride = 24, 24
                    if not zero:
                        stride += 4 * dwords
                    if pos_inst and not include_vegetation:
                        stats["veg_skipped"] += cnt
                        off += stride * cnt
                        continue
                    for _ in range(cnt):
                        if pos_inst:
                            a0, a1, a2, a3 = struct.unpack_from("<4h", data, off)
                            px = ox + a0 * v_xz
                            py = oy + a1 * sy
                            pz = oz + a2 * v_xz
                            scale = a3 / 256.0
                            matrix = ((scale, 0.0, 0.0, 0.0), (0.0, scale, 0.0, 0.0),
                                      (0.0, 0.0, scale, 0.0), (0.0, 0.0, 0.0, 1.0))
                            stats["pos"] += 1
                        elif tm32:
                            v = struct.unpack_from("<12i", data, off)
                            div = 256.0 * 65536.0
                            px = ox + v[3] * (v_xz / 65536.0)
                            py = oy + v[7] * (sy / 65536.0)
                            pz = oz + v[11] * (v_xz / 65536.0)
                            matrix = ((v[0] / div, v[1] / div, v[2] / div, 0.0),
                                      (v[4] / div, v[5] / div, v[6] / div, 0.0),
                                      (v[8] / div, v[9] / div, v[10] / div, 0.0),
                                      (0.0, 0.0, 0.0, 1.0))
                            stats["tm32"] += 1
                        else:
                            v = struct.unpack_from("<12h", data, off)
                            px = ox + v[3] * v_xz
                            py = oy + v[7] * sy
                            pz = oz + v[11] * v_xz
                            matrix = ((v[0] / 256.0, v[1] / 256.0, v[2] / 256.0, 0.0),
                                      (v[4] / 256.0, v[5] / 256.0, v[6] / 256.0, 0.0),
                                      (v[8] / 256.0, v[9] / 256.0, v[10] / 256.0, 0.0),
                                      (0.0, 0.0, 0.0, 1.0))
                            stats["tm16"] += 1
                        off += stride
                        if not name:
                            stats["unplaced"] += 1
                            continue
                        # game (X, Y-up, Z) -> ((X, Z, height), matrix)
                        out.setdefault(name, []).append(((px, pz, py), matrix))
                        stats["instances"] += 1
        self.instance_stats = stats
        return out

    def collect_instances(self, layer_idx=0, max_cells=None):
        """Best-effort {name: [((x, z, height), matrix), ...]} of placed rendinsts.

        Dagor's rendinst cell stream is not fully understood by DAE for every
        level build, so cells that fail are skipped and the rest is kept.
        """
        out = {}
        layers = getattr(self.level, "riGenLayers", []) or []
        if not layers:
            return out
        layer = layers[min(layer_idx, len(layers) - 1)]
        cells = getattr(layer, "cells", []) or []
        for cid in range(len(cells)):
            try:
                layer.getCellEntities(cid, out, enlisted=False, vegetation=False, vegetationOnly=False)
            except Exception:
                continue
            if max_cells and cid + 1 >= max_cells:
                break
        return out

    def all_pregen_instances(self):
        """Names of every rendinst/dynmodel type referenced by the level."""
        names = set()
        try:
            layers = getattr(self.level, "riGenLayers", []) or []
            for layer in layers:
                for res in getattr(layer, "pregenEnts", []) or []:
                    nm = getattr(res, "riName", None) or (res if isinstance(res, str) else None)
                    if nm:
                        names.add(nm)
        except Exception:
            pass
        return sorted(names)

    def cell_object_names(self):
        try:
            layers = getattr(self.level, "riGenLayers", []) or []
            out = []
            for layer in layers:
                for res in getattr(layer, "pregenEnts", []) or []:
                    nm = getattr(res, "riName", None) or (res if isinstance(res, str) else None)
                    if nm:
                        out.append(nm)
            return out
        except Exception:
            return []


def export_terrain_obj(level_path, out_path, max_cells=None):
    terrain = LevelTerrain(level_path)
    verts = []
    faces = []
    groups = []
    cells = 0
    for cell_idx, cell_verts, cell_faces in terrain.terrain_elems():
        base = len(verts)
        verts.extend(cell_verts)
        for a, b, c in cell_faces:
            faces.append((base + a, base + b, base + c))
        groups.append((cell_idx, base, len(cell_verts), len(cell_faces)))
        cells += 1
        if max_cells and cells >= max_cells:
            break

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    name = os.path.splitext(os.path.basename(out_path))[0]
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("# War Thunder terrain exported by CDK Chinese Workbench\n")
        f.write(f"# level: {os.path.basename(level_path)}\n")
        f.write(f"# map size: {terrain.map_size} land cell: {terrain.land_cell_size} m\n")
        for v in verts:
            f.write(f"v {v[0]:.3f} {v[1]:.3f} {v[2]:.3f}\n")
        f.write(f"o {name}\n")
        for cell_idx, base, vcnt, fcnt in groups:
            f.write(f"g cell_{cell_idx:03d}\n")
            for k in range(fcnt):
                a, b, c = faces[len(faces) - sum(g[3] for g in groups) + 0][0] * 0 if False else (0, 0, 0)
        # rewrite faces sequentially with group headers
        fi = 0
        for cell_idx, base, vcnt, fcnt in groups:
            f.write(f"g cell_{cell_idx:03d}\n")
            for _ in range(fcnt):
                a, b, c = faces[fi]
                fi += 1
                f.write(f"f {a + 1} {b + 1} {c + 1}\n")
    return {
        "level": level_path,
        "out": out_path,
        "cells": cells,
        "verts": len(verts),
        "faces": len(faces),
        "map_size": terrain.map_size,
        "land_cell_size": terrain.land_cell_size,
    }


def list_levels(game_dir):
    lv = os.path.join(game_dir, "levels")
    if not os.path.isdir(lv):
        return []
    return sorted(
        os.path.join(lv, f) for f in os.listdir(lv) if f.lower().endswith(".bin")
    )


if __name__ == "__main__":
    import json

    mode = sys.argv[1] if len(sys.argv) > 1 else "test"
    if mode == "test":
        res = export_terrain_obj(sys.argv[2], sys.argv[3])
        print("TERRAIN", json.dumps(res, ensure_ascii=False))
    elif mode == "props":
        t = LevelTerrain(sys.argv[2])
        names = t.all_pregen_instances()
        print(json.dumps({"count": len(names), "names": names[:300]}, ensure_ascii=False))
