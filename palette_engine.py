"""Palette dynamique et quantification perceptuelle, sans dépendance Qt."""

from functools import lru_cache
import re

import cv2
import numpy as np
from PIL import Image

DEFAULT_PALETTE = ("#080C21", "#034A62", "#408BB2", "#858CAA", "#925633", "#F8F3EF")
MAX_COLORS = 16


def normalize_palette(colors):
    """Valeurs HEX valides, uniques, immuables (cache et workers)."""
    if not isinstance(colors, (list, tuple)):
        return DEFAULT_PALETTE
    valid = tuple(dict.fromkeys(
        c.upper() for c in colors
        if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c)
    ))[:MAX_COLORS]
    return valid if len(valid) >= 2 else DEFAULT_PALETTE


def rgb_color(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def shade_rows(colors, levels):
    """Une rampe par couleur : ombre, couleur principale, lumière.

    Les ancres restent éditables indépendamment du nombre de niveaux.
    Les extrêmes ne sont pas systématiquement noir/blanc purs.
    """
    levels = max(2, min(20, int(levels)))
    rows = []
    for color in normalize_palette(colors):
        anchor = np.array(rgb_color(color), dtype=np.float32)
        ts = np.linspace(-0.88, 0.85, levels)
        if levels >= 3:
            ts[1 + np.argmin(np.abs(ts[1:-1]))] = 0.0
        row = []
        for t in ts:
            shade = anchor * (1 + t) if t < 0 else anchor + (255 - anchor) * t
            row.append(tuple(int(x) for x in np.rint(shade)))
        rows.append(tuple(row))
    return tuple(rows)


def generated_palette(colors, levels):
    return tuple(dict.fromkeys(c for row in shade_rows(colors, levels) for c in row))


def extract_palette(image, count=6):
    """Extraction déterministe des couleurs dominantes d'une référence."""
    count = max(2, min(MAX_COLORS, int(count)))
    sample = image.convert("RGB")
    sample.thumbnail((384, 384), Image.Resampling.LANCZOS)
    indexed = sample.quantize(colors=count, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    table = indexed.getpalette()
    colors = []
    for _, idx in sorted(indexed.getcolors(), key=lambda item: (-item[0], item[1])):
        rgb = table[idx * 3:idx * 3 + 3]
        colors.append("#" + "".join(f"{v:02X}" for v in rgb))
    colors = list(dict.fromkeys(colors))
    if len(colors) == 1:
        colors.append("#FFFFFF" if sum(rgb_color(colors[0])) < 383 else "#000000")
    return normalize_palette(colors)


def _lab(rgb):
    rgb = np.asarray(rgb, dtype=np.uint8).reshape(-1, 1, 3)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
    lab[:, 0] *= 100.0 / 255.0
    return lab


@lru_cache(maxsize=12)
def _lookup(colors, levels):
    """LUT RGB 5 bits/canal : recherche Lab sur 32768 cellules.

    Coût indépendant de la résolution source et pas de tenseur
    pixels x couleurs (important pour les photos 4K).
    """
    palette = np.asarray(generated_palette(colors, levels), dtype=np.uint8)
    grid = np.indices((32, 32, 32), dtype=np.uint16).reshape(3, -1).T
    centers = np.minimum(grid * 8 + 4, 255).astype(np.uint8)
    _, indices = cv2.batchDistance(_lab(centers), _lab(palette), cv2.CV_32F,
                                   normType=cv2.NORM_L2SQR, K=1)
    result = palette[indices[:, 0]].reshape(32, 32, 32, 3)
    result.setflags(write=False)
    return result


def posterize_palette(image_np, colors, levels):
    lut = _lookup(normalize_palette(colors), max(2, min(20, int(levels))))
    result = np.empty_like(image_np)
    for top in range(0, image_np.shape[0], 128):
        block = image_np[top:top + 128] >> 3
        result[top:top + 128] = lut[block[..., 0], block[..., 1], block[..., 2]]
    return result
