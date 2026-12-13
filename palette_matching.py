"""Correction du RGB classique et palette exacte issue d'une référence."""
from functools import lru_cache
import re
import cv2
import numpy as np

RGB_ANCHORS = ("#000000", "#0000FF", "#00FF00", "#00FFFF", "#FF0000", "#FF00FF", "#FFFF00", "#FFFFFF")
ANCHOR_NAMES = ("Noir", "Bleu", "Vert", "Cyan", "Rouge", "Magenta", "Jaune", "Blanc")
MAX_REFERENCE_COLORS = 256


def _valid(value):
    return isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) is not None


def normalize_anchors(colors):
    if not isinstance(colors, (tuple, list)) or len(colors) != 8:
        return RGB_ANCHORS
    return tuple(value.upper() if _valid(value) else original for value, original in zip(colors, RGB_ANCHORS))


def normalize_reference(colors):
    if not isinstance(colors, (tuple, list)):
        return ()
    return tuple(dict.fromkeys(value.upper() for value in colors if _valid(value)))[:MAX_REFERENCE_COLORS]


def _rgb(colors):
    return np.array([[int(c[i:i+2],16) for i in (1,3,5)] for c in colors], dtype=np.uint8)


def _lab(rgb):
    a = np.ascontiguousarray(rgb, dtype=np.uint8).reshape(-1,1,3)
    lab = cv2.cvtColor(a, cv2.COLOR_RGB2LAB).reshape(-1,3).astype(np.float32)
    lab[:,0] *= 100.0/255.0
    return lab


def remap_rgb(image_np, colors):
    """Interpolation des 8 sommets du cube RGB, identité exacte par défaut."""
    colors = normalize_anchors(colors)
    if colors == RGB_ANCHORS:
        return image_np
    delta = _rgb(colors).astype(np.float32) - _rgb(RGB_ANCHORS).astype(np.float32)
    changed = np.flatnonzero(np.any(delta != 0, axis=1))
    result = np.empty_like(image_np)
    for top in range(0,image_np.shape[0],128):
        block = image_np[top:top+128].astype(np.float32)
        t = block / 255.0
        for i in changed:
            weight = np.ones(block.shape[:2], dtype=np.float32)
            for channel, bit in enumerate((4,2,1)):
                x = t[...,channel]
                weight *= x if i & bit else 1.0-x
            block += weight[...,None] * delta[i]
        result[top:top+128] = np.clip(np.rint(block),0,255).astype(np.uint8)
    return result


def _pack(a):
    return (a[...,0].astype(np.uint32)<<16) | (a[...,1].astype(np.uint32)<<8) | a[...,2].astype(np.uint32)


def _unpack(values):
    return np.stack((values>>16, (values>>8)&255, values&255),axis=-1).astype(np.uint8)


def extract_reference(image, maximum=128):
    """Couleurs réellement présentes; pas de moyenne ni de nouvelles nuances.

    Pour une image compressée, regroupe les variations perceptuellement
    proches et conserve le pixel exact le plus fréquent de chaque groupe.
    """
    maximum = max(1,min(MAX_REFERENCE_COLORS,int(maximum)))
    arr = np.asarray(image.convert('RGB'))
    values, counts = np.unique(_pack(arr), return_counts=True)
    order = np.argsort(-counts, kind='stable')
    if len(values) <= maximum:
        return tuple(f'#{int(v):06X}' for v in values[order])
    # Ignore les pixels isolés de compression, mais accepte les petits détails.
    candidates = order[counts[order] >= max(2, arr.shape[0]*arr.shape[1]*0.00005)][:4096]
    if not len(candidates):
        candidates = order[:maximum]
    values = values[candidates]
    lab = _lab(_unpack(values))
    selected = []
    for i, color in enumerate(lab):
        if not selected or np.min(np.sum((lab[selected] - color)**2,axis=1)) >= 25.0:
            selected.append(i)
            if len(selected) == maximum:
                break
    return tuple(f'#{int(values[i]):06X}' for i in selected)


@lru_cache(maxsize=8)
def _reference_lut(colors):
    palette = _rgb(colors)
    grid = np.indices((32,32,32),dtype=np.uint16).reshape(3,-1).T
    centers = (grid*8+4).astype(np.uint8)
    _, indices = cv2.batchDistance(_lab(centers),_lab(palette),cv2.CV_32F,normType=cv2.NORM_L2SQR,K=1)
    lut = palette[indices[:,0]].reshape(32,32,32,3)
    lut.setflags(write=False)
    return lut, np.sort(_pack(palette))


def match_reference(image_np, colors):
    colors = normalize_reference(colors)
    if not colors:
        return image_np
    lut, exact = _reference_lut(colors)
    result = np.empty_like(image_np)
    for top in range(0,image_np.shape[0],128):
        source = image_np[top:top+128]
        block = source >> 3
        dest = lut[block[...,0],block[...,1],block[...,2]]
        packed = _pack(source)
        positions = np.minimum(np.searchsorted(exact,packed),len(exact)-1)
        same = exact[positions] == packed
        dest[same] = source[same]
        result[top:top+128] = dest
    return result
