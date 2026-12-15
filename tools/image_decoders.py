# SPDX-FileCopyrightText: 2026 marc2825
# SPDX-License-Identifier: GPL-3.0-or-later
"""PNG and OpenEXR decoders for verification (tests and tools; not part of the extension package).

They read back what ViewPrism wrote, and files written by Blender (Cycles multi-part EXR), without any
image library. PNG: 8/16-bit gray, gray+alpha, RGB, RGBA, non-interlaced. EXR: single- and multi-part
scanline files with NONE, ZIPS or ZIP compression and UINT, HALF or FLOAT channels. Arrays are
top-left row order. Every malformed input raises DecodeError.
"""
import functools
import struct
import zlib

import numpy as np

MAX_PIXELS = 1 << 28             # sanity limit (16384 x 16384)
MAX_EXR_CHANNELS = 64

_PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
_PNG_CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}          # PNG colour type -> channels
_EXR_MAGIC = 20000630
_EXR_NONE = 0
_EXR_LINES_PER_BLOCK = {0: 1, 2: 1, 3: 16}        # compression id (NONE, ZIPS, ZIP) -> scanlines per block
_EXR_TYPES = {0: np.dtype('<u4'), 1: np.dtype('<f2'), 2: np.dtype('<f4')}       # UINT, HALF, FLOAT


class DecodeError(ValueError):
    pass


def _malformed_input(fn):
    """Report parser errors (short reads, missing header attributes) as DecodeError."""
    @functools.wraps(fn)
    def wrapper(data):
        try:
            return fn(data)
        except DecodeError:
            raise
        except (struct.error, ValueError, KeyError, IndexError) as exc:
            raise DecodeError(f'malformed file: {type(exc).__name__}: {exc}') from exc
    return wrapper


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


@_malformed_input
def decode_png(data):
    """Decode PNG bytes -> (array (H,W,C) uint8/uint16, info dict)."""
    if not data.startswith(_PNG_SIGNATURE):
        raise DecodeError('not a PNG file')
    pos = len(_PNG_SIGNATURE)
    idat = []
    ihdr = None
    chunks = []
    while pos < len(data):
        if pos + 8 > len(data):
            raise DecodeError('truncated chunk header')
        (length,) = struct.unpack('>I', data[pos:pos + 4])
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        (crc,) = struct.unpack('>I', data[pos + 8 + length:pos + 12 + length])
        if zlib.crc32(kind + body) & 0xFFFFFFFF != crc:
            raise DecodeError(f'CRC mismatch in {kind!r}')
        chunks.append(kind.decode('latin-1'))
        if kind == b'IHDR':
            ihdr = struct.unpack('>IIBBBBB', body)
        elif kind == b'IDAT':
            idat.append(body)
        elif kind == b'IEND':
            break
        pos += 12 + length
    if ihdr is None or 'IEND' not in chunks:
        raise DecodeError('missing IHDR or IEND')
    w, h, bits, ctype, _comp, _filt, interlace = ihdr
    if interlace or bits not in (8, 16) or ctype not in _PNG_CHANNELS:
        raise DecodeError(f'unsupported PNG (bits={bits}, colour type={ctype}, interlace={interlace})')
    if not (0 < w and 0 < h and w * h <= MAX_PIXELS):
        raise DecodeError(f'image size {w}x{h} outside the decoder limit')
    c = _PNG_CHANNELS[ctype]
    bpp = c * bits // 8
    stride = w * bpp
    expected = h * (stride + 1)
    z = zlib.decompressobj()
    try:
        raw = z.decompress(b''.join(idat), expected + 1)      # never inflate more than the image needs
    except zlib.error as exc:
        raise DecodeError(f'corrupt image data: {exc}') from exc
    if len(raw) != expected or not z.eof or z.unused_data or z.unconsumed_tail:
        raise DecodeError('unexpected decompressed size')
    buf = np.frombuffer(raw, dtype=np.uint8)
    buf = buf.reshape(h, stride + 1)
    out = np.zeros((h, stride), dtype=np.uint8)
    prev = np.zeros(stride, dtype=np.int64)
    for y in range(h):
        f = int(buf[y, 0])
        line = buf[y, 1:].astype(np.int64)
        if f == 0:
            rec = line
        elif f == 1:
            rec = np.empty_like(line)
            for k in range(bpp):
                rec[k::bpp] = np.cumsum(line[k::bpp]) & 255
        elif f == 2:
            rec = (line + prev) & 255
        elif f in (3, 4):
            rec = np.zeros_like(line)
            ln, pv = line.tolist(), prev.tolist()
            rl = [0] * stride
            for x in range(stride):
                a = rl[x - bpp] if x >= bpp else 0
                b = pv[x]
                if f == 3:
                    rl[x] = (ln[x] + ((a + b) >> 1)) & 255
                else:
                    cc = pv[x - bpp] if x >= bpp else 0
                    rl[x] = (ln[x] + _paeth(a, b, cc)) & 255
            rec = np.array(rl, dtype=np.int64)
        else:
            raise DecodeError(f'bad filter type {f}')
        out[y] = rec
        prev = rec
    if bits == 16:
        arr = out.reshape(h, w * c * 2).view('>u2').astype(np.uint16).reshape(h, w, c)
    else:
        arr = out.reshape(h, w, c)
    return arr, dict(width=w, height=h, bit_depth=bits, channels=c, chunks=chunks)


def _zip_unpack(data, expected):
    z = zlib.decompressobj()
    try:
        raw = z.decompress(data, expected + 1)               # never inflate more than the block needs
    except zlib.error as exc:
        raise DecodeError(f'corrupt ZIP block: {exc}') from exc
    d = np.frombuffer(raw, dtype=np.uint8)
    if d.size != expected or not z.eof or z.unused_data or z.unconsumed_tail:
        raise DecodeError('ZIP block has unexpected size')
    acc = np.cumsum(np.concatenate([d[:1].astype(np.int64), d[1:].astype(np.int64) - 128]))
    t = (acc & 255).astype(np.uint8)
    half = (expected + 1) // 2
    out = np.empty(expected, dtype=np.uint8)
    out[0::2] = t[:half]
    out[1::2] = t[half:]
    return out.tobytes()


def _read_str(data, pos):
    end = data.index(b'\0', pos)
    return data[pos:end].decode('latin-1'), end + 1


def _read_header(data, pos):
    header = {}
    while True:
        name, pos = _read_str(data, pos)
        if not name:
            return header, pos
        kind, pos = _read_str(data, pos)
        (size,) = struct.unpack('<i', data[pos:pos + 4])
        pos += 4
        if not 0 <= size <= len(data) - pos:          # a negative size would step back and loop forever
            raise DecodeError(f'attribute {name!r} has an invalid size')
        if name in header:
            raise DecodeError(f'duplicate attribute {name!r}')
        header[name] = (kind, data[pos:pos + size])
        pos += size


def _part_layout(header):
    chans = []
    raw = header['channels'][1]
    p = 0
    while raw[p:p + 1] != b'\0':
        nm, p = _read_str(raw, p)
        t, _lin, xs, ys = struct.unpack('<iB3xii', raw[p:p + 16])
        p += 16
        if xs != 1 or ys != 1:
            raise DecodeError('subsampled channels not supported')
        if t not in _EXR_TYPES:
            raise DecodeError(f'unknown pixel type {t}')
        if len(chans) >= MAX_EXR_CHANNELS or any(existing == nm for existing, _ in chans):
            raise DecodeError('too many or duplicate EXR channels')
        chans.append((nm, t))
    comp = header['compression'][1][0]
    if comp not in _EXR_LINES_PER_BLOCK:
        raise DecodeError(f'unsupported compression id {comp} (only NONE, ZIPS, ZIP)')
    if 'type' in header and header['type'][1].rstrip(b'\0') != b'scanlineimage':
        raise DecodeError(f"unsupported part type {header['type'][1]!r}")
    x0, y0, x1, y1 = struct.unpack('<iiii', header['dataWindow'][1])
    w, h = x1 - x0 + 1, y1 - y0 + 1
    if not (0 < w and 0 < h and w * h <= MAX_PIXELS) or not 0 < len(chans) <= MAX_EXR_CHANNELS:
        raise DecodeError(f'image size {w}x{h} with {len(chans)} channels outside the decoder limits')
    lpb = _EXR_LINES_PER_BLOCK[comp]
    return dict(chans=chans, comp=comp, x0=x0, y0=y0, x1=x1, y1=y1, w=w, h=h, lpb=lpb,
                nblocks=(h + lpb - 1) // lpb, line_bytes=sum(w * _EXR_TYPES[t].itemsize for _nm, t in chans))


def _read_chunk(data, off, lay, out, part_number, expected_y):
    if part_number is not None:
        if struct.unpack_from('<i', data, off)[0] != part_number:
            raise DecodeError('incorrect EXR part number')
        off += 4
    if not 0 <= off <= len(data) - 8:
        raise DecodeError('block offset outside the file')
    y, size = struct.unpack('<ii', data[off:off + 8])
    payload = data[off + 8:off + 8 + size]
    if size < 0 or len(payload) != size or y != expected_y:
        raise DecodeError('corrupt block header')
    nlines = min(lay['lpb'], lay['y1'] - y + 1)
    expected = nlines * lay['line_bytes']
    block = payload if (lay['comp'] == _EXR_NONE or size == expected) else _zip_unpack(payload, expected)
    if len(block) != expected:
        raise DecodeError('block has unexpected size')
    buf = np.frombuffer(block, dtype=np.uint8).reshape(nlines, lay['line_bytes'])
    col = 0
    w = lay['w']
    for nm, t in lay['chans']:
        nb = w * _EXR_TYPES[t].itemsize
        out[nm][y - lay['y0']:y - lay['y0'] + nlines] = buf[:, col:col + nb].copy().view(_EXR_TYPES[t]).reshape(nlines, w)
        col += nb


@_malformed_input
def decode_exr(data):
    """Decode EXR bytes -> (dict name -> (H,W) array, info dict).

    Supports single-part and multi-part scanline files (NONE/ZIPS/ZIP). In multi-part files
    channel names are returned as '<part name>.<channel>'.
    """
    if len(data) < 8:
        raise DecodeError('truncated file')
    magic, version = struct.unpack('<ii', data[:8])
    if magic != _EXR_MAGIC:
        raise DecodeError('not an OpenEXR file')
    if version & 0xFF != 2 or version & 0x0A00:   # tiled 0x200, deep 0x800
        raise DecodeError(f'unsupported EXR version/flags 0x{version:x} (tiled or deep)')
    multipart = bool(version & 0x1000)
    pos = 8
    headers = []
    while True:
        header, pos = _read_header(data, pos)
        if not header:
            break
        headers.append(header)
        if not multipart:
            break
    if not headers:
        raise DecodeError('no header')
    layouts = [_part_layout(hd) for hd in headers]
    data_start = pos + 8 * sum(lay['nblocks'] for lay in layouts)
    if data_start > len(data):
        raise DecodeError('truncated offset table')
    out, types, attrs = {}, {}, set()
    for part_number, (hd, lay) in enumerate(zip(headers, layouts)):
        attrs.update(hd)
        offsets = struct.unpack(f"<{lay['nblocks']}Q", data[pos:pos + 8 * lay['nblocks']])
        pos += 8 * lay['nblocks']
        part = {nm: np.empty((lay['h'], lay['w']), dtype=_EXR_TYPES[t].newbyteorder('=')) for nm, t in lay['chans']}
        for index, off in enumerate(offsets):
            if not data_start <= off <= len(data) - 8:
                raise DecodeError('block offset outside the pixel data')
            # The offset table is in increasing Y order, even for decreasing-Y storage.
            # A duplicate block would otherwise leave rows of np.empty() uninitialized.
            _read_chunk(data, off, lay, part, part_number if multipart else None, lay['y0'] + index * lay['lpb'])
        prefix = hd['name'][1].rstrip(b'\0').decode('utf-8', 'replace') + '.' if (multipart and 'name' in hd) else ''
        for nm, t in lay['chans']:
            key = nm if (not prefix or nm.startswith(prefix)) else prefix + nm
            out[key] = part[nm]
            types[key] = t
    lay0 = layouts[0]
    info = dict(width=lay0['w'], height=lay0['h'], compression=lay0['comp'], channels=list(out),
                types=types, attributes=sorted(attrs), parts=len(headers), multipart=multipart)
    return out, info
