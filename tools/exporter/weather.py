#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""War Thunder weather model for the Blender exporter.

The shipped weather presets (gamedata/environments/*.blk inside aces.vromfs.bin)
are compiled, nameless binary blobs, so their exact numbers cannot be decoded.
What we CAN read is real engine data:

  * dagor_cdk/commonData/isoLightEnvi/<preset>/envi.blk  -- sun color / light dir
  * levels/<level>/environment/environment.plugin.blk    -- weatherType / enviName / weatherPreset

On top of that we map War Thunder's weather types to physical values (sun
elevation/azimuth/energy, sky and fog colour) so the exported Blender scene gets
a believable light setup.
"""
import os
import re

# Preset table: name -> physical values for Blender.
# key: sun colour is a *tint* applied on top of the engine's isoLightEnvi colour.
WEATHER = {
    "clear": dict(label="晴朗", cn="晴朗", elev=55.0, azim=135.0,
                  tint=(1.00, 0.97, 0.90), energy=4.0,
                  sky=(0.28, 0.45, 0.78), sky_strength=1.0,
                  fog=(0.55, 0.68, 0.85), fog_density=0.0, cloud=0.05,
                  envi="D65", temp="T6500K"),
    "partly_cloudy": dict(label="局部多云", cn="局部多云", elev=42.0, azim=120.0,
                  tint=(1.00, 0.96, 0.88), energy=3.2,
                  sky=(0.45, 0.55, 0.70), sky_strength=1.0,
                  fog=(0.62, 0.68, 0.78), fog_density=0.0, cloud=0.45,
                  envi="D65", temp="T6000K"),
    "cloudy": dict(label="阴天", cn="阴天", elev=35.0, azim=110.0,
                  tint=(0.90, 0.92, 0.95), energy=1.6,
                  sky=(0.60, 0.64, 0.69), sky_strength=1.0,
                  fog=(0.66, 0.69, 0.73), fog_density=0.0, cloud=0.8,
                  envi="D65", temp="T5500K"),
    "overcast": dict(label="乌云密布", cn="乌云密布", elev=30.0, azim=100.0,
                  tint=(0.72, 0.75, 0.80), energy=1.0,
                  sky=(0.42, 0.45, 0.50), sky_strength=1.0,
                  fog=(0.48, 0.51, 0.55), fog_density=0.0, cloud=0.95,
                  envi="D60", temp="T5000K"),
    "rain": dict(label="小雨", cn="小雨", elev=28.0, azim=95.0,
                  tint=(0.80, 0.84, 0.90), energy=1.2,
                  sky=(0.45, 0.50, 0.56), sky_strength=1.0,
                  fog=(0.55, 0.60, 0.66), fog_density=0.02, cloud=0.9,
                  envi="D60", temp="T5500K"),
    "thunderstorm": dict(label="雷暴雨", cn="雷暴雨", elev=20.0, azim=90.0,
                  tint=(0.62, 0.66, 0.76), energy=0.8,
                  sky=(0.30, 0.33, 0.40), sky_strength=1.0,
                  fog=(0.38, 0.41, 0.47), fog_density=0.05, cloud=1.0,
                  envi="D55", temp="T4500K"),
    "snow": dict(label="降雪", cn="降雪", elev=25.0, azim=105.0,
                  tint=(0.95, 0.97, 1.00), energy=1.4,
                  sky=(0.68, 0.72, 0.78), sky_strength=1.0,
                  fog=(0.78, 0.82, 0.87), fog_density=0.03, cloud=0.85,
                  envi="D65", temp="T7000K"),
    "fog": dict(label="大雾", cn="大雾", elev=30.0, azim=120.0,
                  tint=(0.92, 0.94, 0.96), energy=1.2,
                  sky=(0.68, 0.71, 0.74), sky_strength=1.0,
                  fog=(0.74, 0.77, 0.80), fog_density=0.15, cloud=0.6,
                  envi="D65", temp="T6000K"),
    "sandstorm": dict(label="沙尘暴", cn="沙尘暴", elev=35.0, azim=110.0,
                  tint=(1.00, 0.78, 0.50), energy=2.0,
                  sky=(0.72, 0.58, 0.38), sky_strength=1.0,
                  fog=(0.78, 0.62, 0.40), fog_density=0.20, cloud=0.35,
                  envi="D50", temp="T4000K"),
    "dawn": dict(label="黎明", cn="黎明", elev=8.0, azim=90.0,
                  tint=(1.00, 0.70, 0.45), energy=1.2,
                  sky=(0.38, 0.38, 0.52), sky_strength=1.0,
                  fog=(0.55, 0.50, 0.52), fog_density=0.02, cloud=0.25,
                  envi="D45", temp="T4000K"),
    "sunset": dict(label="黄昏", cn="黄昏", elev=12.0, azim=270.0,
                  tint=(1.00, 0.62, 0.35), energy=1.6,
                  sky=(0.45, 0.35, 0.42), sky_strength=1.0,
                  fog=(0.60, 0.48, 0.45), fog_density=0.02, cloud=0.30,
                  envi="D45", temp="T4000K"),
    "night": dict(label="夜晚", cn="夜晚", elev=45.0, azim=200.0,
                  tint=(0.35, 0.45, 0.75), energy=0.25,
                  sky=(0.03, 0.05, 0.11), sky_strength=1.0,
                  fog=(0.05, 0.07, 0.12), fog_density=0.01, cloud=0.2,
                  envi="D40", temp="T4000K"),
    "noon": dict(label="正午", cn="正午", elev=80.0, azim=180.0,
                  tint=(1.00, 0.99, 0.96), energy=5.0,
                  sky=(0.22, 0.42, 0.80), sky_strength=1.0,
                  fog=(0.60, 0.72, 0.88), fog_density=0.0, cloud=0.0,
                  envi="D65", temp="T6500K"),
}

# Level enviName (from environment.plugin.blk) -> preset name.
ENVI_NAME_MAP = {
    "morning": "clear", "day": "clear", "noon": "noon", "evening": "sunset",
    "sunset": "sunset", "dusk": "sunset", "dawn": "dawn", "sunrise": "dawn",
    "night": "night", "clear": "clear",
}

# War Thunder weatherType keywords -> preset name.
TYPE_MAP = [
    ("thunder", "thunderstorm"), ("storm", "thunderstorm"), ("lightning", "thunderstorm"),
    ("rain", "rain"), ("drizzle", "rain"), ("shower", "rain"),
    ("snow", "snow"), ("blizzard", "snow"), ("winter", "snow"),
    ("fog", "fog"), ("mist", "fog"), ("haze", "haze" if False else "fog"),
    ("sand", "sandstorm"), ("dust", "sandstorm"),
    ("overcast", "overcast"), ("cloud", "cloudy"), ("overcloud", "cloudy"),
    ("clear", "clear"), ("sun", "clear"), ("fair", "clear"),
]

_RE_T = re.compile(r'([A-Za-z0-9_.]+)\s*[:=]\s*"([^"]*)"')


def list_weather():
    out = []
    for name, w in WEATHER.items():
        out.append({"name": name, "label": w["label"], "cn": w["cn"],
                    "sun_elev": w["elev"], "sun_azim": w["azim"],
                    "sun_energy": w["energy"], "cloud": w["cloud"]})
    return out


def parse_envi_blk(path):
    """Parse a text isoLightEnvi/envi.blk into {key: [floats]}."""
    data = {}
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("//"):
                    continue
                m = _RE_T.match(line)
                if not m and ":" in line:
                    key, _, val = line.partition(":")
                    vals = []
                    for part in re.split(r"[, ]+", val.strip()):
                        part = part.replace("p2=", "").replace("p3=", "").replace("p4=", "")
                        try:
                            vals.append(float(part))
                        except ValueError:
                            pass
                    if vals:
                        data[key.strip()] = vals
    except Exception:
        pass
    return data


def envi_presets(cdk_dir):
    base = os.path.join(cdk_dir, "dagor_cdk", "commonData", "isoLightEnvi")
    out = {}
    if not os.path.isdir(base):
        return out
    for name in sorted(os.listdir(base)):
        f = os.path.join(base, name, "envi.blk")
        if os.path.isfile(f):
            out[name] = parse_envi_blk(f)
    return out


def detect_level_weather(cdk_dir, level):
    """Read level text config (CDK ships text levels) and pick a preset."""
    level = os.path.splitext(os.path.basename(level))[0]
    cands = [
        os.path.join(cdk_dir, "levels", level, "environment", "environment.plugin.blk"),
        os.path.join(cdk_dir, "levels", level + ".blk"),
        os.path.join(cdk_dir, "levels", level + ".bin.blk"),
    ]
    info = {"level": level, "weatherType": None, "enviName": None,
            "weatherPreset": None, "source": None, "preset": "clear"}
    for c in cands:
        if not os.path.isfile(c):
            continue
        try:
            with open(c, "r", encoding="utf-8", errors="replace") as f:
                txt = f.read()
        except Exception:
            continue
        info["source"] = c
        for key in ("weatherType", "enviName", "weatherPreset"):
            m = re.search(key + r'\s*[:=]\s*"([^"]*)"', txt)
            if m:
                info[key] = m.group(1)
        if info["weatherType"] or info["enviName"]:
            break
    preset = "clear"
    env = (info.get("enviName") or "").lower()
    wt = (info.get("weatherType") or "").lower()
    if wt:
        for kw, name in TYPE_MAP:
            if kw in wt:
                preset = name
                break
    if env and env in ENVI_NAME_MAP:
        # time of day wins over a plain "clear" weather type
        if preset == "clear" or ENVI_NAME_MAP[env] in ("night", "dawn", "sunset", "noon"):
            preset = ENVI_NAME_MAP[env]
    info["preset"] = preset
    return info


def build_weather(cdk_dir, level=None, name=None):
    """Return a JSON-ready dict describing the Blender light setup."""
    info = detect_level_weather(cdk_dir, level) if level else {"preset": "clear", "level": None}
    if name:
        info["preset"] = name if name in WEATHER else "clear"
        info["forced"] = bool(name)
    key = info["preset"]
    w = dict(WEATHER[key])
    # Blend in the engine's real sun colour (isoLightEnvi) when available.
    env = envi_presets(cdk_dir)
    sun_col = None
    for en in (w.get("envi"), w.get("temp")):
        blk = env.get(en) or {}
        col = blk.get("sun_color_0")
        if col and len(col) >= 3:
            norm = max(col[0], col[1], col[2], 1e-6)
            c = [col[0] / norm, col[1] / norm, col[2] / norm]
            sun_col = c if sun_col is None else [(a + b) * 0.5 for a, b in zip(sun_col, c)]
    tint = w.pop("tint")
    if sun_col:
        sun = [sun_col[i] * tint[i] for i in range(3)]
    else:
        sun = list(tint)
    mx = max(sun) or 1.0
    sun = [round(v / mx, 4) for v in sun]
    out = {
        "preset": key,
        "label": w["label"],
        "level": info.get("level"),
        "weatherType": info.get("weatherType"),
        "enviName": info.get("enviName"),
        "weatherPreset": info.get("weatherPreset"),
        "source": info.get("source"),
        "sun": {"color": sun, "energy": w["energy"],
                "elevation_deg": w["elev"], "azimuth_deg": w["azim"]},
        "sky": {"color": list(w["sky"]), "strength": w["sky_strength"]},
        "fog": {"color": list(w["fog"]), "density": w["fog_density"]},
        "cloud_cover": w["cloud"],
        "engine_envi": w.get("envi"),
        "engine_temp": w.get("temp"),
    }
    out["sun"]["engine_source"] = "isoLightEnvi/" + str(w.get("envi") or "") if sun_col else None
    return out
