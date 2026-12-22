# Copyright (C) 2026 Bortre Tenamo <tedaks@gmail.com>
# SPDX-License-Identifier: MIT
"""SHA-256 cache integrity helpers for tile download verification.

Used by tile_download_base to validate cached tiles and write integrity
sidecars after successful downloads.
"""

import contextlib
import hashlib
import logging
import os
import stat

logger = logging.getLogger(__name__)
_SHA256_EXT = ".sha256"


def sidecar_path(tif_path):
    return tif_path + _SHA256_EXT


def cleanup_sidecar(tif_path):
    sidecar = sidecar_path(tif_path)
    with contextlib.suppress(OSError):
        os.unlink(sidecar)


def _remove_stale_sidecar(tif_path):
    sidecar = sidecar_path(tif_path)
    try:
        st = os.lstat(sidecar)
    except OSError:
        return
    if stat.S_ISREG(st.st_mode):
        with contextlib.suppress(OSError):
            os.unlink(sidecar)


def verify_checksum(tif_path):
    sidecar = sidecar_path(tif_path)
    if not os.path.exists(sidecar):
        return False
    try:
        with open(sidecar) as f:
            expected = f.read().strip()
    except OSError:
        return False
    sha256 = hashlib.sha256()
    try:
        with open(tif_path, "rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                sha256.update(chunk)
    except OSError:
        return False
    return sha256.hexdigest() == expected


def write_checksum(tif_path):
    sha256 = hashlib.sha256()
    with open(tif_path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            sha256.update(chunk)
    _remove_stale_sidecar(tif_path)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    flags |= getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_BINARY", 0)
    fd = os.open(sidecar_path(tif_path), flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(sha256.hexdigest())


def reject_oversized_content_length(expected_size, max_bytes, base_name_label, feedback):
    """Log and optionally push a warning; return True if the tile is too large."""
    if max_bytes is None or expected_size <= max_bytes:
        return False
    logger.warning("Content-Length %d exceeds max_bytes %d for %s",
                   expected_size, max_bytes, base_name_label)
    if feedback:
        feedback.pushWarning(
            f"Tile too large ({expected_size} > {max_bytes} bytes): {base_name_label}")
    return True


def cap_exceeded(bytes_received, chunk_len, max_bytes, label, file_handle, tmp_path):
    """Flush, unlink tmp, and return True if download cap is exceeded."""
    if max_bytes is None or bytes_received + chunk_len <= max_bytes:
        return False
    logger.warning("Download cap exceeded for %s (%d > %d)",
                   label, bytes_received + chunk_len, max_bytes)
    file_handle.flush()
    with contextlib.suppress(OSError):
        os.unlink(tmp_path)
    return True
