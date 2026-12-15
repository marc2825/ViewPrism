# SPDX-FileCopyrightText: 2026 marc2825
# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimal OpenEXR scanline encoder (stdlib zlib + NumPy, no bpy).

Writes single-part scanline files with FLOAT / UINT channels and NONE, ZIPS or ZIP
compression (the lossless codecs every OpenEXR reader supports). Arrays are top-left
row order, which matches EXR's INCREASING_Y line order with y = row.
"""
import struct
import zlib

import numpy as np

MAGIC = 20000630
NO_COMPRESSION, ZIPS_COMPRESSION, ZIP_COMPRESSION = 0, 2, 3
_LINES_PER_BLOCK = {NO_COMPRESSION: 1, ZIPS_COMPRESSION: 1, ZIP_COMPRESSION: 16}
_COMPRESSION_NAMES = {'NONE': NO_COMPRESSION, 'ZIPS': ZIPS_COMPRESSION, 'ZIP': ZIP_COMPRESSION}
UINT, FLOAT = 0, 2
ZLIB_LEVEL = 4      # speed/size balance for float data (lossless at any level)


class ExrError(ValueError):
    pass


def _attr(name, kind, value):
    return name.encode() + b'\0' + kind.encode() + b'\0' + struct.pack('<i', len(value)) + value


def _zip_pack(raw):
    t = np.frombuffer(raw, dtype=np.uint8)
    n = t.size
    half = (n + 1) // 2
    tmp = np.empty(n, dtype=np.uint8)
    tmp[:half] = t[0::2]
    tmp[half:] = t[1::2]
    d = np.empty_like(tmp)
    d[0] = tmp[0]
    np.subtract(tmp[1:], tmp[:-1], out=d[1:])     # uint8 arithmetic wraps mod 256
    d[1:] += 128
    return zlib.compress(d.tobytes(), ZLIB_LEVEL)


def encode(channels, compression='ZIP'):
    """channels: dict name -> (H,W) array; float arrays are stored as FLOAT, unsigned
    integer arrays as UINT. Returns EXR file bytes."""
    if compression not in _COMPRESSION_NAMES:
        raise ExrError(f'unsupported compression {compression!r}')
    comp = _COMPRESSION_NAMES[compression]
    if not channels:
        raise ExrError('no channels')
    names = sorted(channels, key=lambda s: s.encode())   # EXR stores channels sorted by name
    arrays, types = [], []
    shape = None
    for nm in names:
        if not nm or '\0' in nm or len(nm.encode()) > 255:
            raise ExrError(f'invalid channel name {nm!r}')
        a = np.asarray(channels[nm])
        if a.ndim != 2:
            raise ExrError(f'channel {nm!r} must be 2-D')
        shape = shape or a.shape
        if a.shape != shape:
            raise ExrError('all channels must have the same shape')
        if a.dtype.kind == 'f':
            types.append(FLOAT)
            arrays.append(np.asarray(a, dtype='<f4'))
        elif a.dtype.kind in 'ub':
            if a.dtype.kind == 'u' and a.dtype.itemsize > 4:
                raise ExrError('UINT channels are limited to 32 bits')
            types.append(UINT)
            arrays.append(np.asarray(a, dtype='<u4'))
        else:
            raise ExrError(f'channel {nm!r}: unsupported dtype {a.dtype}')
    h, w = shape
    if h < 1 or w < 1:
        raise ExrError('empty image')
    chlist = b''.join(nm.encode() + b'\0' + struct.pack('<iB3xii', t, 0, 1, 1)
                      for nm, t in zip(names, types)) + b'\0'
    box = struct.pack('<iiii', 0, 0, w - 1, h - 1)
    header = (struct.pack('<ii', MAGIC, 2)
              + _attr('channels', 'chlist', chlist)
              + _attr('compression', 'compression', struct.pack('<B', comp))
              + _attr('dataWindow', 'box2i', box)
              + _attr('displayWindow', 'box2i', box)
              + _attr('lineOrder', 'lineOrder', struct.pack('<B', 0))
              + _attr('pixelAspectRatio', 'float', struct.pack('<f', 1.0))
              + _attr('screenWindowCenter', 'v2f', struct.pack('<ff', 0.0, 0.0))
              + _attr('screenWindowWidth', 'float', struct.pack('<f', 1.0))
              + b'\0')
    lpb = _LINES_PER_BLOCK[comp]
    nblocks = (h + lpb - 1) // lpb
    # Interleave per scanline ([ch0 row][ch1 row]...), one block at a time (bounded memory).
    blocks = []
    for b in range(nblocks):
        y0 = b * lpb
        # Pack strided channels (e.g. RGB slices) directly into the scanline block. Viewing
        # as 32-bit words keeps signed floats, NaN payloads and UINT IDs bit-exact.
        raw = np.concatenate([a[y0:y0 + lpb].view('<u4') for a in arrays], axis=1).tobytes()
        if comp == NO_COMPRESSION:
            payload = raw
        else:
            packed = _zip_pack(raw)
            payload = packed if len(packed) < len(raw) else raw
        blocks.append(struct.pack('<ii', y0, len(payload)) + payload)
    offsets = []
    pos = len(header) + 8 * nblocks
    for blk in blocks:
        offsets.append(pos)
        pos += len(blk)
    return header + struct.pack(f'<{nblocks}Q', *offsets) + b''.join(blocks)
