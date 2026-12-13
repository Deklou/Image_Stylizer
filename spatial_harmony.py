"""Harmonisation chromatique par correspondances de position, sans segmentation IA."""
from pathlib import Path
import cv2
import numpy as np
from PIL import Image


def reference_version(path):
    if not path:
        return None
    try:
        stat = Path(path).stat()
        return stat.st_size, stat.st_mtime_ns
    except OSError:
        return None


def _lab(rgb):
    return cv2.cvtColor(rgb.astype(np.float32) / 255.0, cv2.COLOR_RGB2LAB)


def _labels(rgb):
    q = rgb.astype(np.int32) >> 4
    return (q[..., 0] << 8) | (q[..., 1] << 4) | q[..., 2]


def _smooth(x, sigma=3):
    return cv2.GaussianBlur(x, (0, 0), sigma)


def _grad(l):
    l = _smooth(l, 1.0)
    return cv2.Sobel(l, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(l, cv2.CV_32F, 0, 1, ksize=3)


def _align(source, reference):
    """Correction optionnelle des petits décalages de cadrage (translation)."""
    a = _lab(source)[..., 0]
    b = _lab(reference)[..., 0]
    a = a - _smooth(a, 5)
    b = b - _smooth(b, 5)
    h, w = a.shape
    valid = np.ones((h, w), np.float32)
    if min(h, w) < 16:
        return reference, valid
    window = cv2.createHanningWindow((w, h), cv2.CV_32F)
    (dx, dy), response = cv2.phaseCorrelate(a, b, window)
    if (np.isfinite([dx, dy, response]).all() and response >= 0.18
            and abs(dx) <= w * .035 and abs(dy) <= h * .035):
        matrix = np.float32([[1, 0, dx], [0, 1, dy]])
        flags = cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP
        reference = cv2.warpAffine(reference, matrix, (w, h), flags=flags,
                                   borderMode=cv2.BORDER_REPLICATE)
        valid = cv2.warpAffine(valid, matrix, (w, h), flags=flags,
                               borderMode=cv2.BORDER_CONSTANT)
    return reference, valid


def _confidence(a, b):
    """Confiance locale sur la structure, pas sur la couleur ou l'exposition."""
    ax, ay = _grad(a[..., 0]); bx, by = _grad(b[..., 0])
    ea = _smooth(ax * ax + ay * ay)
    eb = _smooth(bx * bx + by * by)
    corr = _smooth(ax * bx + ay * by) / np.sqrt(ea * eb + 1e-5)
    # Une zone plane ne permet pas de confirmer la correspondance, mais
    # reste utile. Une arête présente dans une seule image est moins fiable.
    flat = (ea < 18) & (eb < 18)
    both = (ea >= 18) & (eb >= 18)
    score = np.where(flat, 0.65, np.where(both, np.clip(corr, 0, 1) ** 2, 0.0))
    return score.astype(np.float32)


def _local_table(labels, delta, confidence):
    ids = labels.ravel()
    weights = confidence.ravel().astype(np.float64)
    values = delta.reshape(-1, 3)
    def means(w):
        total = np.bincount(ids, weights=w, minlength=4096)
        sums = np.stack([np.bincount(ids, weights=w * values[:, i], minlength=4096)
                         for i in range(3)], axis=-1)
        return total, sums / np.maximum(total[:, None], 1e-8)
    total, center = means(weights)
    residual = np.linalg.norm(values - center[ids], axis=1)
    # Réduire l'influence des correspondances atypiques, p. ex. une porte ouverte.
    total, center = means(weights * np.minimum(1, 18 / np.maximum(residual, 1)))
    support = np.clip(total / 8, 0, 1)
    return (center * support[:, None]).astype(np.float32)


def spatial_harmonize(image_np, reference, strength=75, light=0):
    """Apprendre des corrections Lab locales à partir du rendu et de la référence.

    La couleur source et la position conditionnent la correction. Aucun pixel
    de la référence n'est copié, et la luminance source est conservée à light=0
    dans Lab (sous réserve du gamut RGB). Référence déjà stylisée recommandée.
    """
    strength = float(np.clip(strength, 0, 100)) / 100
    light = float(np.clip(light, 0, 100)) / 100
    if strength == 0:
        return image_np
    h, w = image_np.shape[:2]
    rh, rw = reference.shape[:2]
    if abs((rw / rh) / (w / h) - 1) > 0.03:
        raise ValueError("La référence doit avoir le même format (rapport largeur/hauteur) que l'image.")
    if image_np.shape == reference.shape and np.array_equal(image_np, reference):
        return image_np
    scale = min(1.0, 640 / max(h, w))
    sw, sh = max(1, round(w * scale)), max(1, round(h * scale))
    src = cv2.resize(image_np, (sw, sh), interpolation=cv2.INTER_NEAREST)
    ref = cv2.resize(reference, (sw, sh), interpolation=cv2.INTER_NEAREST)
    ref, valid = _align(src, ref)
    a, b = _lab(src), _lab(ref)
    confidence = _confidence(a, b) * valid
    delta = b - a
    labels = _labels(src)
    # Grille de corrections locales avec zones d'apprentissage chevauchantes.
    nx, ny = min(9, sw), min(7, sh)
    xs = np.linspace(0, sw - 1, nx)
    ys = np.linspace(0, sh - 1, ny)
    rx = max(1, int(np.ceil(sw / max(nx - 1, 1) * 1.25)))
    ry = max(1, int(np.ceil(sh / max(ny - 1, 1) * 1.25)))
    table = np.zeros((ny, nx, 4096, 3), np.float32)
    for j, y in enumerate(ys):
        y = round(y)
        for i, x in enumerate(xs):
            x = round(x)
            region = np.s_[max(0,y-ry):min(sh,y+ry+1), max(0,x-rx):min(sw,x+rx+1)]
            table[j,i] = _local_table(labels[region], delta[region], confidence[region])
    # Interpolation spatiale des corrections, pas des pixels de la référence.
    gx = np.linspace(0, nx - 1, w, dtype=np.float32)
    ix = gx.astype(np.int32); jx = np.minimum(ix + 1, nx - 1); tx = gx - ix
    gy = np.linspace(0, ny - 1, h, dtype=np.float32)
    result = np.empty_like(image_np)
    for top in range(0, h, 96):
        bottom = min(h, top + 96)
        block = image_np[top:bottom]
        ids = _labels(block)
        y = gy[top:bottom]; iy = y.astype(np.int32); jy = np.minimum(iy + 1, ny - 1); ty = y - iy
        d0 = table[iy[:,None], ix[None,:], ids] * (1-tx)[None,:,None] + table[iy[:,None], jx[None,:], ids] * tx[None,:,None]
        d1 = table[jy[:,None], ix[None,:], ids] * (1-tx)[None,:,None] + table[jy[:,None], jx[None,:], ids] * tx[None,:,None]
        d = (d0 * (1-ty)[:,None,None] + d1 * ty[:,None,None]) * strength
        d[...,0] *= light
        lab = _lab(block) + d
        lab[...,0] = np.clip(lab[...,0], 0, 100)
        corrected = np.rint(cv2.cvtColor(lab.astype(np.float32), cv2.COLOR_LAB2RGB) * 255).clip(0,255).astype(np.uint8)
        unchanged = np.max(np.abs(d),axis=-1) < 0.01
        corrected[unchanged] = block[unchanged]
        result[top:bottom] = corrected
    return result


def harmonize_from_file(image_np, path, strength=75, light=0):
    if not path or strength <= 0:
        return image_np
    with Image.open(path) as image:
        # Seule la référence réduite est requise pour apprendre les corrections.
        image = image.convert('RGB')
        image.thumbnail((1280, 1280), Image.Resampling.NEAREST)
        reference = np.asarray(image)
    return spatial_harmonize(image_np, reference, strength, light)
