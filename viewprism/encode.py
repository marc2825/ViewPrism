# SPDX-FileCopyrightText: 2026 marc2825
# SPDX-License-Identifier: GPL-3.0-or-later
"""Display encodings of the raw passes (NumPy only). Inputs are never modified."""
import math

import numpy as np

ID_PNG_MAX = 65535            # 16-bit grayscale PNG, value == object id, 0 == background
ID_GPU_MAX = (1 << 24) - 1    # ids travel through a float32 render target (exact up to 2**24)
CHUNK_PIXELS = 1 << 20        # pixels per chunk in chunked encoders (bounded temporaries)


class EncodeError(ValueError):
    pass


class IdOverflowError(EncodeError):
    pass


# --------------------------------------------------------------------------- depth

def depth_range(depth, mask, mode='AUTO', near=None, far=None):
    """The display range: dict(mode, lo, hi, flat, empty).

    AUTO uses the visible min/max. FIXED uses (near, far); near > far flips the ramp, near == far fails."""
    mask = np.asarray(mask, dtype=bool)
    depth = np.asarray(depth)
    if depth.shape != mask.shape:
        raise EncodeError('depth/mask shape mismatch')
    # A boolean validity map avoids two full-size float copies for dense images.
    valid = np.isfinite(depth)
    valid &= mask
    empty = not valid.any()
    if mode == 'AUTO':
        if empty:
            return dict(mode=mode, lo=None, hi=None, flat=False, empty=True)
        initial = depth.flat[valid.argmax()]
        lo = float(np.min(depth, where=valid, initial=initial))
        hi = float(np.max(depth, where=valid, initial=initial))
        return dict(mode=mode, lo=lo, hi=hi, flat=(hi - lo) <= 0.0, empty=False)
    if mode == 'FIXED':
        if near is None or far is None or not (math.isfinite(near) and math.isfinite(far)):
            raise EncodeError('fixed depth range needs finite Near and Far values')
        if near == far:
            raise EncodeError('fixed depth range: Near and Far must differ')
        return dict(mode=mode, lo=float(near), hi=float(far), flat=False, empty=empty)
    raise EncodeError(f'unknown depth range mode {mode!r}')


def background_value(background, near_white):
    """Resolve the depth display background ('FAR', 'NEAR' or a value in [0, 1])."""
    near_value, far_value = (1.0, 0.0) if near_white else (0.0, 1.0)
    if background == 'FAR':
        return far_value
    if background == 'NEAR':
        return near_value
    bg = float(background)
    if not (0.0 <= bg <= 1.0):
        raise EncodeError('background value must be within [0, 1]')
    return bg


def normalize_depth(depth, mask, mode='AUTO', near=None, far=None, near_white=True, background='FAR',
                    dtype=np.float32, _range=None):
    """Map depth linearly to [0, 1] for display. Returns (image, info on the range used).

    near_white puts the nearest surface at 1; values outside a FIXED range clamp. background is 'FAR',
    'NEAR' or a value in [0, 1]. A flat foreground gets the near colour, and foreground pixels without a
    finite depth count as background."""
    depth = np.asarray(depth, dtype=np.float64)
    mask = np.asarray(mask, dtype=bool)
    if depth.shape != mask.shape:
        raise EncodeError('depth/mask shape mismatch')
    info = dict(_range) if _range is not None else depth_range(depth, mask, mode, near, far)
    bg = background_value(background, near_white)
    valid = mask & np.isfinite(depth)
    info['invalid_foreground'] = int(np.count_nonzero(mask) - np.count_nonzero(valid))
    if info['empty']:
        out = np.full(depth.shape, bg, dtype=dtype)
    elif info['flat']:
        out = np.where(valid, background_value('NEAR', near_white), bg).astype(dtype)
    else:
        with np.errstate(invalid='ignore'):
            t = (depth - info['lo']) * (1.0 / (info['hi'] - info['lo']))   # 0 at lo (near), 1 at hi (far)
        np.clip(t, 0.0, 1.0, out=t)
        if near_white:
            np.subtract(1.0, t, out=t)
        out = np.where(valid, t, bg).astype(dtype)
    info.update(near_white=bool(near_white), background=float(bg))
    return out, info


# --------------------------------------------------------------------------- normal / mask / id

def normal_to_rgb(normal, mask, background=(0.0, 0.0, 0.0), dtype=np.float32):
    """Signed camera-space normals -> RGB in [0, 1] using n * 0.5 + 0.5 (no colour management)."""
    normal = np.asarray(normal, dtype=np.float64)
    mask = np.asarray(mask, dtype=bool)
    out = np.empty(normal.shape, dtype=np.float64)
    out[...] = np.asarray(background, dtype=np.float64)
    out[mask] = np.clip(normal[mask] * 0.5 + 0.5, 0.0, 1.0)
    return out.astype(dtype)


def quantize(img01, bits):
    """[0, 1] float -> uint8/uint16 with round-to-nearest (0 and 1 map exactly)."""
    if bits not in (8, 16):
        raise EncodeError('bit depth must be 8 or 16')
    maxv = (1 << bits) - 1
    a = np.asarray(img01, dtype=np.float64)
    if not np.isfinite(a).all():
        raise EncodeError('cannot quantize non-finite values')
    q = np.floor(np.clip(a, 0.0, 1.0) * maxv + 0.5)
    return q.astype(np.uint8 if bits == 8 else np.uint16)


def quantize_normal(normal, mask, bits, background=(0.0, 0.0, 0.0), *, flip_x=False, flip_y=False):
    """Chunked, exact equivalent of quantize(normal_to_rgb(...), bits).

    round((n * 0.5 + 0.5) * M) == floor(n * M/2 + (M + 1)/2), exact in float64 for float32 n."""
    if bits not in (8, 16):
        raise EncodeError('bit depth must be 8 or 16')
    maxv = (1 << bits) - 1
    normal = np.asarray(normal, dtype=np.float32)
    mask = np.asarray(mask, dtype=bool)
    dt = np.uint8 if bits == 8 else np.uint16
    out = np.empty(normal.shape, dtype=dt)
    bg = quantize(np.asarray(background, dtype=np.float64), bits)
    rows = max(1, CHUNK_PIXELS // max(1, normal.shape[1]))      # bounded float64 temporaries
    for y0 in range(0, normal.shape[0], rows):
        q = normal[y0:y0 + rows].astype(np.float64)
        if flip_x:
            q[..., 0] *= -1
        if flip_y:
            q[..., 1] *= -1
        q *= maxv / 2.0
        q += (maxv + 1) / 2.0
        np.floor(q, out=q)
        np.clip(q, 0, maxv, out=q)
        chunk = q.astype(dt)
        chunk[~mask[y0:y0 + rows]] = bg
        out[y0:y0 + rows] = chunk
    return out


def quantize_depth(depth, mask, bits, mode='AUTO', near=None, far=None, near_white=True, background='FAR',
                   *, _range=None):
    """Chunked, bit-identical equivalent of quantize(normalize_depth(..., dtype=float64), bits).
    Returns (image, info); the range is resolved once for the whole image."""
    if bits not in (8, 16):
        raise EncodeError('bit depth must be 8 or 16')
    depth = np.asarray(depth)
    mask = np.asarray(mask, dtype=bool)
    if depth.shape != mask.shape or depth.ndim != 2:
        raise EncodeError('depth/mask must be 2-D arrays of the same shape')
    full = _range if _range is not None else depth_range(depth, mask, mode, near, far)
    out = np.empty(depth.shape, dtype=np.uint8 if bits == 8 else np.uint16)
    rows = max(1, CHUNK_PIXELS // max(1, depth.shape[1]))
    info = None
    invalid = 0
    for y0 in range(0, depth.shape[0], rows):
        img, part = normalize_depth(depth[y0:y0 + rows], mask[y0:y0 + rows], mode, near, far, near_white,
                                    background, dtype=np.float64, _range=full)
        out[y0:y0 + rows] = quantize(img, bits)
        info = info or part
        invalid += part['invalid_foreground']
    if info is None:                                   # zero-height image
        _img, info = normalize_depth(depth, mask, mode, near, far, near_white, background, _range=full)
    info['invalid_foreground'] = invalid
    return out, info


def mask_to_u8(mask):
    return np.multiply(np.asarray(mask, dtype=bool), 255, dtype=np.uint8)


def encode_id_u16(ids):
    """Lossless 16-bit encoding: pixel value == object id, 0 == background."""
    ids = np.asarray(ids)
    if ids.size and int(ids.max()) > ID_PNG_MAX:
        raise IdOverflowError(f'object id {int(ids.max())} exceeds the 16-bit PNG limit '
                              f'{ID_PNG_MAX}; export the ID pass as EXR instead')
    if ids.size and int(ids.min()) < 0:
        raise IdOverflowError('negative object id')
    return ids.astype(np.uint16)


def id_colors(ids, mask=None):
    """Deterministic pseudo-colours for *display only* (never written as ID data)."""
    ids = np.asarray(ids, dtype=np.uint64)
    h = (ids * np.uint64(2654435761)) & np.uint64(0xFFFFFFFF)
    r = ((h >> np.uint64(0)) & np.uint64(255)).astype(np.float32)
    g = ((h >> np.uint64(8)) & np.uint64(255)).astype(np.float32)
    b = ((h >> np.uint64(16)) & np.uint64(255)).astype(np.float32)
    rgb = np.stack([r, g, b], axis=-1) / 255.0 * 0.75 + 0.25
    bg = (ids == 0) if mask is None else ~np.asarray(mask, dtype=bool)
    rgb[bg] = 0.0
    return rgb


def to_rgba(img, alpha=None):
    """Gray (H,W) or RGB (H,W,3) float -> RGBA float32 (for previews)."""
    img = np.asarray(img, dtype=np.float32)
    if img.ndim == 2:
        img = np.repeat(img[..., None], 3, axis=-1)
    a = np.ones(img.shape[:2], np.float32) if alpha is None else np.asarray(alpha, np.float32)
    return np.concatenate([img, a[..., None]], axis=-1)
