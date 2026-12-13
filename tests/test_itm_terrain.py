# Copyright (C) 2026 Bortre Tenamo <tedaks@gmail.com>
# SPDX-License-Identifier: MIT
# Licensed under the MIT License. See LICENSE.
"""Regression tests for bundled ITM terrain helpers."""

import numpy as np
import pytest

from NoWires.pyitm_ng.models import TerrainProfile
from NoWires.pyitm_ng.terrain import find_horizons


def test_find_horizons_accepts_two_point_los_profile():
    elevations = np.array([100.0, 101.0], dtype=float)
    resolution = 30.0
    a_e = 8_500_000.0

    theta_hzn, d_hzn = find_horizons(
        elevations=elevations,
        resolution=resolution,
        h__meter=(10.0, 10.0),
        a_e__meter=a_e,
    )

    expected_tx = 1.0 / resolution - resolution / (2.0 * a_e)
    expected_rx = -1.0 / resolution - resolution / (2.0 * a_e)
    assert theta_hzn == pytest.approx([expected_tx, expected_rx])
    assert d_hzn == pytest.approx([resolution, resolution])


def test_truncated_pfl_raises_value_error():
    with pytest.raises(ValueError):
        TerrainProfile.from_pfl([5.0, 30.0, 100.0, 101.0])
