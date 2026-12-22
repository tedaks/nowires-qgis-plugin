# Copyright (C) 2026 Bortre Tenamo <tedaks@gmail.com>
# SPDX-License-Identifier: MIT
"""Security regressions for per-user cache directory validation."""

import os
import stat
from types import SimpleNamespace

import pytest


def _stat_with(mode, uid):
    return os.stat_result((mode, 0, 0, 0, uid, 0, 0, 0, 0, 0))


def _patch_lstat(fs_utils, monkeypatch, target, fake_stat):
    real_lstat = os.lstat
    target_abs = os.path.abspath(str(target))

    def lstat(path):
        if os.path.abspath(str(path)) == target_abs:
            return fake_stat
        return real_lstat(path)

    monkeypatch.setattr(fs_utils.os, "lstat", lstat)


def test_unowned_cache_directory_is_not_used(tmp_path, monkeypatch):
    from NoWires import dem_downloader, fs_utils

    target = tmp_path / "NoWires-alice"
    target.mkdir()
    _patch_lstat(fs_utils, monkeypatch, target, _stat_with(stat.S_IFDIR | 0o700, 4242))
    monkeypatch.setattr(fs_utils, "_IS_POSIX", True)
    monkeypatch.setattr(fs_utils.os, "geteuid", lambda: 1000, raising=False)
    monkeypatch.setattr(dem_downloader.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(
        dem_downloader, "getpass", SimpleNamespace(getuser=lambda: "alice")
    )

    result = dem_downloader.get_temp_dir()

    assert result != str(target)
    assert os.path.isdir(result)
    assert os.path.basename(result).startswith("NoWires-alice-")


def test_symlink_whose_unlink_fails_falls_back(tmp_path, monkeypatch):
    from NoWires import dem_downloader, fs_utils

    target = tmp_path / "NoWires-alice"
    target.mkdir()
    _patch_lstat(fs_utils, monkeypatch, target, _stat_with(stat.S_IFLNK | 0o777, 4242))
    monkeypatch.setattr(fs_utils, "_IS_POSIX", False)
    real_unlink = os.unlink
    target_abs = os.path.abspath(str(target))

    def unlink(path):
        if os.path.abspath(str(path)) == target_abs:
            raise PermissionError("denied")
        return real_unlink(path)

    monkeypatch.setattr(fs_utils.os, "unlink", unlink)
    monkeypatch.setattr(dem_downloader.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(
        dem_downloader, "getpass", SimpleNamespace(getuser=lambda: "alice")
    )

    result = dem_downloader.get_temp_dir()

    assert result != str(target)
    assert os.path.isdir(result)
    assert target.is_dir()


def test_worldcover_parent_ownership_failure_falls_back(tmp_path, monkeypatch):
    from NoWires import fs_utils, worldcover_downloader

    parent = tmp_path / "NoWires-alice"
    parent.mkdir()
    _patch_lstat(fs_utils, monkeypatch, parent, _stat_with(stat.S_IFDIR | 0o700, 4242))
    monkeypatch.setattr(fs_utils, "_IS_POSIX", True)
    monkeypatch.setattr(fs_utils.os, "geteuid", lambda: 1000, raising=False)
    monkeypatch.setattr(
        worldcover_downloader.tempfile, "gettempdir", lambda: str(tmp_path)
    )
    monkeypatch.setattr(
        worldcover_downloader, "getpass", SimpleNamespace(getuser=lambda: "alice")
    )

    result = worldcover_downloader.get_worldcover_dir()

    assert result != str(parent / "worldcover")
    assert result.endswith("worldcover")
    assert os.path.isdir(result)


@pytest.mark.skipif(os.name != "posix", reason="POSIX mode semantics")
def test_group_writable_cache_directory_is_repaired(tmp_path, monkeypatch):
    from NoWires import dem_downloader

    target = tmp_path / "NoWires-alice"
    target.mkdir()
    os.chmod(target, 0o777)  # noqa: S103 - deliberately exercise repair logic
    monkeypatch.setattr(dem_downloader.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(
        dem_downloader, "getpass", SimpleNamespace(getuser=lambda: "alice")
    )

    result = dem_downloader.get_temp_dir()

    assert result == str(target)
    assert stat.S_IMODE(os.stat(target).st_mode) == 0o700


@pytest.mark.skipif(os.name != "posix", reason="POSIX mode semantics")
def test_mode_repair_failure_falls_back(tmp_path, monkeypatch):
    from NoWires import dem_downloader, fs_utils

    target = tmp_path / "NoWires-alice"
    target.mkdir()
    os.chmod(target, 0o777)  # noqa: S103 - deliberately exercise repair logic
    monkeypatch.setattr(
        fs_utils.os, "chmod", lambda *_a, **_kw: (_ for _ in ()).throw(OSError("denied"))
    )
    monkeypatch.setattr(dem_downloader.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(
        dem_downloader, "getpass", SimpleNamespace(getuser=lambda: "alice")
    )

    result = dem_downloader.get_temp_dir()

    assert result != str(target)
    assert os.path.isdir(result)
