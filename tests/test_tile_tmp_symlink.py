# Copyright (C) 2026 Bortre Tenamo <tedaks@gmail.com>
# SPDX-License-Identifier: MIT
"""Security regressions for tile temp and checksum file creation."""

import os

import pytest

import tile_cache_integrity as tci
import tile_download_base as tdb


class _Response:
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def geturl(self):
        return "https://example.test/tile.tif"

    def read(self, _size):
        return b""


class _Opener:
    def open(self, _url, timeout):
        return _Response()


def test_open_secure_tmp_uses_exclusive_nofollow_flags(tmp_path, monkeypatch):
    flags_seen = {}

    def open_raise(path, flags, mode):
        flags_seen["flags"] = flags
        flags_seen["mode"] = mode
        raise FileExistsError(path)

    monkeypatch.setattr(tdb.os, "open", open_raise)

    with pytest.raises(FileExistsError):
        tdb._open_secure_tmp(str(tmp_path / "tile.tif.tmp"))

    flags = flags_seen["flags"]
    assert flags & os.O_CREAT
    assert flags & os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        assert flags & os.O_NOFOLLOW
    assert flags_seen["mode"] == 0o600


def _symlink_or_skip(link, target):
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"symlinks unavailable: {exc}")


def test_tmp_symlink_is_not_followed(tmp_path):
    sentinel = tmp_path / "sentinel.bin"
    sentinel.write_bytes(b"do not overwrite")
    local_tif = tmp_path / "tile.tif"
    _symlink_or_skip(tmp_path / "tile.tif.tmp", sentinel)

    result = tdb.download_tile_with_retry(
        tile_url="https://example.test/tile.tif",
        local_tif=str(local_tif),
        base_name_label="tile",
        max_retries=1,
        wall_clock_budget=None,
        opener=_Opener(),
    )

    assert result is None
    assert sentinel.read_bytes() == b"do not overwrite"


def test_checksum_sidecar_symlink_is_not_followed(tmp_path):
    tif = tmp_path / "tile.tif"
    tif.write_bytes(b"tile bytes")
    sentinel = tmp_path / "sentinel.txt"
    sentinel.write_text("do not overwrite", encoding="utf-8")
    _symlink_or_skip(tmp_path / "tile.tif.sha256", sentinel)

    with pytest.raises(FileExistsError):
        tci.write_checksum(str(tif))

    assert sentinel.read_text(encoding="utf-8") == "do not overwrite"


def test_checksum_replaces_stale_regular_sidecar(tmp_path):
    tif = tmp_path / "tile.tif"
    tif.write_bytes(b"first")
    tci.write_checksum(str(tif))
    tif.write_bytes(b"second")

    tci.write_checksum(str(tif))

    assert tci.verify_checksum(str(tif))
