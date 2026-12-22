# Copyright (C) 2026 Bortre Tenamo <tedaks@gmail.com>
# SPDX-License-Identifier: MIT
"""
/***************************************************************************
 NoWires
                     A QGIS plugin
 Radio propagation analysis and terrain tools using ITM with Copernicus GLO-30 DEM
                             -------------------
        begin                : 2026-04-22
        copyright            : (C) 2026 Bortre Tenamo <tedaks@gmail.com>
        email                : tedaks@gmail.com
 ***************************************************************************/

 Licensed under the MIT License; see the LICENSE file for the full text.


File-system utilities for safe directory creation and path handling.
"""

from __future__ import annotations

import contextlib
import logging
import os
import stat
import tempfile

from NoWires.constants import DIR_PERMISSIONS

logger = logging.getLogger(__name__)

_IS_POSIX = os.name == "posix"
_FALLBACK_DIRS: dict[str, str] = {}


def _owned_by_current_user(st):
    if not _IS_POSIX:
        return True
    uid = getattr(st, "st_uid", None)
    geteuid = getattr(os, "geteuid", None)
    if uid is None or geteuid is None:
        return True
    return uid == geteuid()


def _has_private_mode(st):
    if not _IS_POSIX:
        return True
    return (getattr(st, "st_mode", 0) & 0o022) == 0


def _opens_without_following_symlink(target):
    dir_flag = getattr(os, "O_DIRECTORY", None)
    nofollow_flag = getattr(os, "O_NOFOLLOW", None)
    if dir_flag is None or nofollow_flag is None:
        return True
    try:
        fd = os.open(target, os.O_RDONLY | dir_flag | nofollow_flag)
    except OSError:
        return False
    with contextlib.suppress(OSError):
        os.close(fd)
    return True


def _is_private_existing_dir(path):
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return (
        stat.S_ISDIR(st.st_mode)
        and _owned_by_current_user(st)
        and _has_private_mode(st)
    )


def _fallback_private_dir(target):
    cached = _FALLBACK_DIRS.get(target)
    if cached and _is_private_existing_dir(cached):
        return cached
    parent = os.path.dirname(target)
    name = os.path.basename(target.rstrip("\\/")) or "nowires"
    tmp = tempfile.mkdtemp(prefix=name + "-", dir=parent)
    with contextlib.suppress(OSError):
        os.chmod(tmp, DIR_PERMISSIONS)
    _FALLBACK_DIRS[target] = tmp
    return tmp


def ensure_private_dir(target):
    """Create/validate a private directory, rejecting symlinks and unsafe ownership.

    Unsafe existing paths are never reused. A fresh private sibling directory is
    returned instead, cached for the process so repeated calls stay on the same
    path.
    """
    try:
        st = os.lstat(target)
    except FileNotFoundError:
        st = None
    except OSError:
        logger.warning("Could not inspect cache path %s; using fallback", target)
        return _fallback_private_dir(target)

    if st is not None:
        if not stat.S_ISDIR(st.st_mode):
            if not _owned_by_current_user(st):
                return _fallback_private_dir(target)
            logger.warning("Removing unsafe non-directory at %s", target)
            try:
                os.unlink(target)
            except OSError:
                return _fallback_private_dir(target)
            st = None
        else:
            if not _owned_by_current_user(st):
                logger.warning("Refusing cache directory not owned by current user: %s", target)
                return _fallback_private_dir(target)
            if not _has_private_mode(st):
                with contextlib.suppress(OSError):
                    os.chmod(target, DIR_PERMISSIONS)
                try:
                    st = os.lstat(target)
                except OSError:
                    return _fallback_private_dir(target)
                if not _owned_by_current_user(st) or not _has_private_mode(st):
                    return _fallback_private_dir(target)
            if not _opens_without_following_symlink(target):
                return _fallback_private_dir(target)
            try:
                st = os.stat(target)
                if st.st_mode & 0o777 != DIR_PERMISSIONS:
                    os.chmod(target, DIR_PERMISSIONS)
            except OSError:
                pass
            return target

    parent = os.path.dirname(target)
    tmp = tempfile.mkdtemp(dir=parent)
    with contextlib.suppress(OSError):
        os.chmod(tmp, DIR_PERMISSIONS)
    try:
        os.rename(tmp, target)
    except OSError:
        logger.debug("Could not rename %s to %s; using temp path", tmp, target)
        return tmp
    return target


def safe_create_dir(target):
    """Create or validate a directory without dereferencing symlinks."""
    return ensure_private_dir(target)
