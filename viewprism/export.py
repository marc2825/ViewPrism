# SPDX-FileCopyrightText: 2026 marc2825
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure export planning and safe file writing (no bpy).

* Output names are ``<stem>_<suffix>.<ext>`` inside one user-chosen directory.
* The whole batch is checked for collisions *before* anything is written; existing
  files are never overwritten unless the caller explicitly allows it.
* Every file is written to a temporary sibling and then published atomically: without
  overwrite through ``os.rename`` (Windows, never replaces) or a hard link (elsewhere); both
  fail if anything exists at the name, so a file created by another writer in the meantime is
  never replaced. File systems without hard links (FAT/exFAT, some network shares) use an
  exclusive placeholder instead. With overwrite: ``os.replace``.
* Automatic numbering reserves its number with an exclusive lock file, so concurrent exports
  (also from other Blender processes) never pick the same name.
* Failures are reported per file with a stable error code and a path-free message for
  shareable metadata; the detailed exception text stays local.
"""
import errno
import json
import os
import re
import secrets
import stat
import time
from concurrent.futures import ThreadPoolExecutor

from .encode import EncodeError, IdOverflowError

SUFFIX = {'depth': 'depth', 'normal': 'normal', 'object_id': 'id', 'mask': 'mask'}
FORMATS = {
    'depth': ('PNG8', 'PNG16', 'EXR'),
    'normal': ('PNG8', 'PNG16', 'EXR'),
    'object_id': ('PNG16', 'EXR'),
    'mask': ('PNG8',),
}
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
MAX_INDEX = 99999
TMP_SUFFIX = '.viewprism-tmp'
LOCK_SUFFIX = '.viewprism-lock'
STALE_LOCK_SECONDS = 15 * 60   # an export takes seconds; an older lock was left by a crash


class ExportError(Exception):
    pass


class NameError_(ExportError):
    pass


class CollisionError(ExportError):
    def __init__(self, names):
        self.names = list(names)
        super().__init__('files already exist: ' + ', '.join(self.names))


def sanitize_stem(stem):
    """Validate a user-provided base name. Returns it stripped; raises NameError_."""
    if not isinstance(stem, str):
        raise NameError_('name must be text')
    s = stem.strip()
    if not s:
        raise NameError_('name is empty')
    if _BAD_CHARS.search(s):
        raise NameError_('name contains characters that are not allowed in file names (<>:"/\\|?* or control)')
    if s in ('.', '..') or s.startswith('.'):
        raise NameError_('name must not start with a dot')
    if s.split('.')[0].upper() in _RESERVED:
        raise NameError_(f'"{s}" is a reserved file name on Windows')
    # Longest file name: the stem with the highest AUTO number and the longest suffix, written first
    # under a temporary sibling name; it must fit into the usual 255-byte name limit.
    if len(_temp_name(f'{s}_{MAX_INDEX}_normal.png').encode('utf-8')) > 255:
        raise NameError_('name is too long')
    return s


def output_items(passes):
    """passes: dict pass -> iterable of formats. Returns [(key, suffix, ext)] in a stable order.
    key is e.g. 'depth:PNG8'. Raises ExportError for unsupported formats or two PNG formats
    of the same pass (they would share a file name)."""
    unknown = [p for p in passes if p not in FORMATS]
    if unknown:
        raise ExportError(f'unknown passes: {unknown}')
    items = []
    for p in FORMATS:
        fmts = list(passes.get(p, ()))
        for f in fmts:
            if f not in FORMATS[p]:
                raise ExportError(f'{p}: unsupported format {f}')
        if sum(f.startswith('PNG') for f in fmts) > 1:
            raise ExportError(f'{p}: choose one PNG bit depth')
        for f in FORMATS[p]:
            if f in fmts:
                items.append((f'{p}:{f}', SUFFIX[p], 'exr' if f == 'EXR' else 'png'))
    return items


def file_names(stem, items, meta=True):
    names = [(key, f'{stem}_{suffix}.{ext}') for key, suffix, ext in items]
    if meta:
        names.append(('meta', f'{stem}_meta.json'))
    return names


def _ensure_directory(directory):
    try:
        os.makedirs(directory, exist_ok=True)
    except FileExistsError as exc:
        # This error concerns the folder itself, not a collision with an exported pass.
        raise NotADirectoryError(errno.ENOTDIR, 'output path is not a directory', directory) from exc


def plan(directory, base, items, *, numbering='AUTO', overwrite=False, meta=True,
         exists=os.path.lexists, start=1, reserve=False):
    """Choose the final stem and paths. Returns dict(stem, files=[(key, name, path)], overwrite, lock).

    numbering 'AUTO': stem = f'{base}_{n:04d}' with the smallest n >= start for which no output file
    (nor a reservation of another export) exists; it never overwrites. With reserve=True the number is
    reserved by creating `.<stem>.viewprism-lock` exclusively, so concurrent exports (threads or other
    Blender processes) cannot pick the same stem; call release(plan) afterwards. A lock older than
    STALE_LOCK_SECONDS whose files do not exist was left by a crash: that number is used again (with
    reserve=True the stale lock is replaced; exclusive creation still decides between racing exports).
    'NONE': stem = base; existing files raise CollisionError unless overwrite=True.
    Existence uses lexists, so dangling symlinks count as existing.
    """
    base = sanitize_stem(base)
    if not items and not meta:
        raise ExportError('nothing to export')
    directory = os.path.abspath(directory)

    def build(stem):
        files = [(k, n, os.path.join(directory, n)) for k, n in file_names(stem, items, meta)]
        lowered = [n.casefold() for _k, n, _p in files]
        if len(set(lowered)) != len(lowered):
            raise ExportError('duplicate output names in one batch')
        return files

    if numbering == 'NONE':
        files = build(base)
        clash = [n for _k, n, p in files if exists(p)]
        if clash and not overwrite:
            raise CollisionError(clash)
        return dict(stem=base, files=files, overwrite=bool(overwrite), lock=None)
    if numbering != 'AUTO':
        raise ExportError(f'unknown numbering mode {numbering!r}')
    if reserve:
        _ensure_directory(directory)
    for n in range(max(1, int(start)), MAX_INDEX + 1):
        stem = f'{base}_{n:04d}'
        files = build(stem)
        lock = os.path.join(directory, f'.{stem}{LOCK_SUFFIX}')
        if any(exists(p) for _k, _n, p in files):
            continue
        if exists(lock):
            if not _lock_is_stale(lock):
                continue                      # reserved by an export in progress
            if reserve and not _reclaim(lock):
                continue
        owner = None
        if reserve:
            try:
                with open(lock, 'xb') as stream:
                    owner = os.fstat(stream.fileno())
            except FileExistsError:
                continue                      # another export reserved this number just now
            if any(exists(p) for _k, _n, p in files):
                release(dict(lock=lock, owner=owner))
                continue
        return dict(stem=stem, files=files, overwrite=False, lock=lock if reserve else None, owner=owner)
    raise ExportError('no free file number left')


def _lock_is_stale(lock):
    try:
        info = os.lstat(lock)
        return (stat.S_ISREG(info.st_mode) and info.st_size == 0
                and time.time() - info.st_mtime > STALE_LOCK_SECONDS)
    except OSError:
        return False


def _reclaim(lock):
    """Serialize stale-lock removal. A second exporter must not remove a fresh reservation."""
    guard = lock + '.reclaim'
    try:
        with open(guard, 'xb') as stream:
            owner = os.fstat(stream.fileno())
    except OSError:
        return False
    try:
        if not _lock_is_stale(lock):
            return False
        os.remove(lock)
        return True
    except OSError:
        return False
    finally:
        release(dict(lock=guard, owner=owner))


def release(the_plan):
    lock = the_plan.get('lock')
    if lock:
        try:
            current = os.lstat(lock)
            if current.st_size == 0 and os.path.samestat(current, the_plan['owner']):
                os.remove(lock)
        except OSError:
            pass


def _inside(directory, path):
    d = os.path.realpath(directory)
    p = os.path.realpath(path)
    return os.path.dirname(p) == d


def _temp_name(name):
    return f'.{name}.{"0" * 8}{TMP_SUFFIX}'


def _publish_no_clobber(tmp, path):
    """Move tmp to path only if nothing exists at path. Returns once the file is published.

    * Windows: ``os.rename`` (MoveFileEx without REPLACE_EXISTING) is atomic and fails if anything,
      even a dangling link, is at `path`. One step, so nothing is left behind.
    * Elsewhere: a hard link fails the same way; the temporary name is then removed. Once the link
      exists the file is published, so a failure to remove the temporary name is not an export error.
    * File systems without hard links (FAT/exFAT, some network shares): an exclusive placeholder (see
      _publish_via_placeholder). Files that already exist and other ViewPrism exports are still never
      replaced; the remaining gap is a program that itself *replaces* the empty placeholder in the
      microseconds before it is swapped.
    """
    name = os.path.basename(path)
    if os.name == 'nt':
        try:
            os.rename(tmp, path)
        except FileExistsError:
            raise CollisionError([name])
        return
    try:
        os.link(tmp, path)
    except FileExistsError:
        raise CollisionError([name])
    except (OSError, NotImplementedError, AttributeError):
        _publish_via_placeholder(tmp, path)
        return
    try:
        os.remove(tmp)
    except OSError:
        pass                                  # published; at worst a second name for the same data stays


def _publish_via_placeholder(tmp, path, _before_replace=None):
    """Publication without hard links: create an empty placeholder exclusively (fails if anything exists), check right before the swap that the placeholder is still ours (same
    file, still empty) and then replace it atomically. `_before_replace` is a test seam."""
    name = os.path.basename(path)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0), 0o644)
    except FileExistsError:
        raise CollisionError([name])
    try:
        mine = os.fstat(fd)
    finally:
        os.close(fd)
    try:
        if _before_replace is not None:
            _before_replace()
        now = os.lstat(path)
        if (now.st_dev, now.st_ino) != (mine.st_dev, mine.st_ino) or now.st_size != 0:
            raise CollisionError([name])       # someone else replaced our placeholder: leave theirs
        os.replace(tmp, path)
    except CollisionError:
        raise
    except BaseException:
        try:
            now = os.lstat(path)
            if (now.st_dev, now.st_ino) == (mine.st_dev, mine.st_ino) and now.st_size == 0:
                os.remove(path)               # our own empty placeholder
        except OSError:
            pass
        raise


def atomic_write(path, data, *, overwrite=False, _before_publish=None):
    """Write bytes to `path` through a temporary file in the same directory.

    overwrite=False never replaces anything at `path`, even if another writer creates it between the
    checks and the publication (see _publish_no_clobber). overwrite=True uses os.replace. The
    temporary file is removed on every failure. `_before_publish` is a test seam.
    """
    directory = os.path.dirname(path)
    # Anything already at the name (file, link, dangling link) is a collision first: on Windows the
    # real path of a dangling link can keep 8.3 short names and would otherwise look "outside".
    if not overwrite and os.path.lexists(path):
        raise CollisionError([os.path.basename(path)])
    if not _inside(directory, path):
        raise ExportError('refusing to write outside the output directory')
    tmp = os.path.join(directory, f'.{os.path.basename(path)}.{secrets.token_hex(4)}{TMP_SUFFIX}')
    # Only clean up a file we actually created. An exclusive-open collision belongs to another writer.
    stream = open(tmp, 'xb')
    try:
        with stream as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        if _before_publish is not None:
            _before_publish()
        if overwrite:
            os.replace(tmp, path)
        else:
            _publish_no_clobber(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


# Stable, path-free error codes for shareable metadata (details stay in the local UI report).
_MESSAGES = {
    'exists': 'a file with this name already exists',
    'permission_denied': 'permission denied by the operating system',
    'not_found': 'the folder does not exist or was removed',
    'bad_path': 'the output path is not a usable folder',
    'no_space': 'not enough disk space',
    'no_memory': 'not enough memory to encode the image',
    'id_overflow': 'object id too large for this format',
    'encode_failed': 'the image could not be encoded',
    'export_failed': 'the file could not be exported',
    'os_error': 'operating system error',
    'internal_error': 'internal error',
}


def error_code(exc):
    if isinstance(exc, MemoryError):
        return 'no_memory'
    if isinstance(exc, (CollisionError, FileExistsError)):
        return 'exists'
    if isinstance(exc, IdOverflowError):
        return 'id_overflow'
    if isinstance(exc, EncodeError):
        return 'encode_failed'
    if isinstance(exc, ExportError):
        return 'export_failed'
    if isinstance(exc, PermissionError):
        return 'permission_denied'
    if isinstance(exc, FileNotFoundError):
        return 'not_found'
    if isinstance(exc, (IsADirectoryError, NotADirectoryError)):
        return 'bad_path'
    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
        return 'no_space'
    if isinstance(exc, OSError):
        return 'os_error'
    return 'internal_error'


def safe_message(code):
    return _MESSAGES.get(code, _MESSAGES['internal_error'])


# Absolute paths in free text: Windows drive (not the "s:/" of a URL), UNC, POSIX and home-relative.
_PATH_START = r'(?:(?<![A-Za-z])[A-Za-z]:[\\/]|\\\\|(?<![\w.~:/-])/(?=[^\s/])|~[\\/])'
_WORD = r'[^\s"\'<>]*'                          # a path up to the first space or quote
_NAME = r'[^\\/\n"\'<>|*?,;:]*'                 # more of the same path after a space
_ABS_PATHS = [
    # In quotes (how Python reports file names): everything between them, whatever it contains.
    (re.compile(rf'(["\']){_PATH_START}.*?\1'), r'\1<path>\1'),
    # Bare: a space continues the path when another separator follows, and the last name runs to its
    # file extension ("/a b/c d.png is locked"); otherwise the path ends at the space.
    (re.compile(rf'{_PATH_START}{_WORD}(?: {_NAME}[\\/]{_WORD})*(?: {_NAME}\.\w{{1,8}}\b)?'), '<path>'),
]


def redact_paths(text):
    """Replace absolute file system paths in free text with <path>. When a name with spaces leaves the
    end of a path unclear, more is removed rather than less."""
    for rx, replacement in _ABS_PATHS:
        text = rx.sub(replacement, text)
    return text


class Failure:
    """A failed file: `code` and `message` are safe to share; `detail` is for the local report only."""
    __slots__ = ('name', 'code', 'message', 'detail')

    def __init__(self, name, exc):
        self.name = name
        self.code = error_code(exc)
        self.message = safe_message(self.code)
        self.detail = f'{type(exc).__name__}: {exc}'

    def as_dict(self):
        return dict(file=self.name, code=self.code, message=self.message)

    def __iter__(self):                      # (name, detail) for callers that unpack pairs
        return iter((self.name, self.detail))


def write_batch(the_plan, producers, workers=4):
    """producers: dict key -> zero-argument callable returning bytes.

    Writes every planned file, continuing after individual failures.
    Returns dict(written=[name], failed=[Failure]).

    Files are encoded in worker threads because zlib and NumPy release the GIL (about twice as fast).
    This is safe inside Blender: the calling thread blocks until the pool has shut down, so no thread
    runs concurrently with Blender or outlives the operator, and the workers only see NumPy arrays and
    file paths, never bpy.
    """
    written, failed = [], []
    directory = os.path.dirname(the_plan['files'][0][2]) if the_plan['files'] else None
    if directory:
        try:
            _ensure_directory(directory)
        except OSError as exc:
            return dict(written=[], failed=[Failure(n, exc) for _k, n, _p in the_plan['files']])

    def one(item):
        key, name, path = item
        try:
            data = producers[key]()
            atomic_write(path, data, overwrite=the_plan.get('overwrite', False))
            return name, None
        except Exception as exc:  # report per file, keep going
            return name, Failure(name, exc)

    files = the_plan['files']
    if len(files) > 1 and workers > 1:
        with ThreadPoolExecutor(max_workers=min(workers, len(files))) as pool:
            results = list(pool.map(one, files))
    else:
        results = [one(f) for f in files]
    for name, err in results:            # keep the planned order in reports
        if err is None:
            written.append(name)
        else:
            failed.append(err)
    return dict(written=written, failed=failed)


def to_json_bytes(obj):
    def default(o):
        try:
            import numpy as np
            if isinstance(o, np.generic):
                return o.item()
            if isinstance(o, np.ndarray):
                return o.tolist()
        except ImportError:
            pass
        raise TypeError(f'not JSON serialisable: {type(o).__name__}')

    def clean(o):
        if isinstance(o, float) and (o != o or o in (float('inf'), float('-inf'))):
            return None if o != o else ('inf' if o > 0 else '-inf')
        if isinstance(o, dict):
            return {str(k): clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        return o
    return (json.dumps(clean(obj), indent=2, ensure_ascii=False, default=default, allow_nan=False) + '\n').encode('utf-8')
