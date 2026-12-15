# Copyright (C) 2026 Bortre Tenamo <tedaks@gmail.com>
# SPDX-License-Identifier: MIT
"""P2P derived Fresnel line layers must not overwrite undeclared files."""

from types import SimpleNamespace

import pytest

from NoWires.p2p import outputs, outputs_internal


def test_write_fresnel_zone_refuses_existing_lines_path(tmp_path, monkeypatch):
    lines_path = tmp_path / "fresnel_lines.shp"
    lines_path.write_text("user data", encoding="utf-8")
    dbf_path = tmp_path / "fresnel_lines.dbf"
    prj_path = tmp_path / "fresnel_lines.prj"
    dbf_path.write_text("user dbf", encoding="utf-8")
    prj_path.write_text("user prj", encoding="utf-8")
    sibling_path = tmp_path / "other.shp"
    sibling_path.write_text("sibling", encoding="utf-8")
    poly_path = tmp_path / "fresnel.shp"
    poly_path.write_text("existing polygon", encoding="utf-8")
    monkeypatch.setattr(outputs, "_require_ogr_driver", lambda _path: object())

    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        outputs.write_fresnel_zone(
            str(poly_path), str(lines_path), None,
            0.0, 0.0, 0.0, 0.0,
            [0.0, 1.0], [0.0, 0.0], [0.0, 0.0], [0.0, 0.0], 1.0,
        )

    assert lines_path.read_text(encoding="utf-8") == "user data"
    assert dbf_path.read_text(encoding="utf-8") == "user dbf"
    assert prj_path.read_text(encoding="utf-8") == "user prj"
    assert sibling_path.read_text(encoding="utf-8") == "sibling"
    assert poly_path.read_text(encoding="utf-8") == "existing polygon"


def test_derived_fresnel_lines_use_temp_path_and_do_not_clobber(tmp_path, monkeypatch):
    output_dir = tmp_path / "user"
    output_dir.mkdir()
    fresnel_dest = output_dir / "fresnel.shp"
    old_derived = output_dir / "fresnel_lines.shp"
    old_derived.write_text("user data", encoding="utf-8")
    temp_dir = tmp_path / "tmp"
    temp_dir.mkdir()
    captured = []

    monkeypatch.setattr(outputs_internal, "write_profile_line", lambda *a, **kw: None)
    monkeypatch.setattr(outputs_internal, "write_p2p_marker_layer", lambda *a, **kw: None)
    monkeypatch.setattr(
        outputs_internal,
        "write_fresnel_zone",
        lambda poly, lines, *args, **kwargs: captured.append((poly, lines)),
    )
    params = SimpleNamespace(
        tx_lat=0.0, tx_lon=0.0, rx_lat=0.0, rx_lon=0.0,
        tx_h=10.0, rx_h=10.0, tx_gain=0.0, rx_gain=0.0,
        tx_power=1.0, rx_sens=-100.0,
    )
    paths = {
        "profile_dest": str(output_dir / "profile.shp"),
        "fresnel_dest": str(fresnel_dest),
        "markers_dest": str(output_dir / "markers.shp"),
        "temp_dir": str(temp_dir),
    }

    result = outputs_internal._write_p2p_output_layers(
        None, paths, params, 1.0, object(),
        [0.0, 1.0], [0.0, 0.0], [0.0, 0.0], [0.0, 0.0],
    )

    lines_path = result[2]
    assert lines_path.startswith(str(temp_dir))
    assert lines_path != str(old_derived)
    assert captured == [(str(fresnel_dest), lines_path)]
    assert old_derived.read_text(encoding="utf-8") == "user data"
