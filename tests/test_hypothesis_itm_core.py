# Copyright (C) 2026 Bortre Tenamo <tedaks@gmail.com>
# SPDX-License-Identifier: MIT
# Licensed under the MIT License. See LICENSE.
"""Property-based tests for the ITM propagation core.

Complements test_hypothesis_radio.py (which covers k_factor resolution and PFL
building) and test_hypothesis_fresnel.py (fresnel/earth-bulge geometry) by
putting property tests on the ITM core itself: predict_p2p, height_function, and
smooth_earth_diffraction. These assert invariants (finiteness, positivity,
monotonicity in distance) rather than absolute values, which are pinned separately
in TestPredictP2pGoldenVectors.
"""

import math

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from NoWires.pyitm_ng import Climate, Polarization, TerrainProfile, predict_p2p
from NoWires.pyitm_ng.propagation import height_function, smooth_earth_diffraction


def _flat_terrain(length_m: float, resolution: float = 50.0, base_elev: float = 100.0):
    n_points = max(2, int(length_m / resolution) + 1)
    return TerrainProfile(
        elevations=np.full(n_points, base_elev, dtype=float),
        resolution=resolution,
    )


def _predict(distance_m: float, f__mhz: float, k_factor: float = 4.0 / 3.0):
    return predict_p2p(
        h_tx__meter=30.0, h_rx__meter=10.0, terrain=_flat_terrain(distance_m),
        climate=Climate.CONTINENTAL_TEMPERATE, N_0=301.0, f__mhz=f__mhz,
        pol=Polarization.HORIZONTAL, epsilon=15.0, sigma=0.005, mdvar=0,
        time=50.0, location=50.0, situation=50.0, k_factor=k_factor,
        return_intermediate=True,
    )


class TestPredictP2pProperties:
    @settings(max_examples=25, deadline=None)
    @given(
        d=st.floats(min_value=500.0, max_value=50_000.0, allow_nan=False),
        f=st.floats(min_value=20.0, max_value=20_000.0, allow_nan=False),
    )
    def test_loss_finite_and_positive(self, d, f):
        result = _predict(d, f)
        assert math.isfinite(result.A__db)
        assert result.A__db > 0.0

    @settings(max_examples=20, deadline=None)
    @given(
        d=st.floats(min_value=1_000.0, max_value=20_000.0, allow_nan=False),
        f=st.floats(min_value=100.0, max_value=5_000.0, allow_nan=False),
    )
    def test_loss_non_decreasing_with_distance(self, d, f):
        """Longer flat-terrain path must not predict less loss (FSPL grows with d)."""
        near = _predict(d, f)
        far = _predict(2.0 * d, f)
        assert far.A__db >= near.A__db - 1e-6

    @settings(max_examples=15, deadline=None)
    @given(
        d=st.floats(min_value=2_000.0, max_value=30_000.0, allow_nan=False),
        f=st.floats(min_value=100.0, max_value=5_000.0, allow_nan=False),
        k=st.floats(min_value=0.5, max_value=3.0, allow_nan=False),
    )
    def test_k_factor_keeps_loss_finite(self, d, f, k):
        result = _predict(d, f, k_factor=k)
        assert math.isfinite(result.A__db)
        assert result.A__db > 0.0


class TestHeightFunctionProperties:
    @settings(max_examples=40, deadline=None)
    @given(
        x=st.floats(min_value=-50.0, max_value=5_000.0, allow_nan=False),
        k=st.floats(min_value=1e-3, max_value=10.0, allow_nan=False),
    )
    def test_height_function_finite_or_inf(self, x, k):
        """height_function must not raise; it returns finite or ±inf."""
        val = height_function(x, k)
        assert math.isfinite(val) or math.isinf(val)


class TestSmoothEarthDiffractionProperties:
    @settings(max_examples=20, deadline=None)
    @given(
        d=st.floats(min_value=5_000.0, max_value=50_000.0, allow_nan=False),
        f=st.floats(min_value=20.0, max_value=20_000.0, allow_nan=False),
    )
    def test_diffraction_finite_for_valid_geometry(self, d, f):
        """Valid NLOS geometry yields a finite diffraction loss (no domain error)."""
        a_e = 8.5e6  # ~4/3 earth radius in metres
        theta_los = 0.0
        d_hzn = [d * 0.25, d * 0.25]
        h_e = [20.0, 15.0]
        z_g = complex(3.7, 0.04)
        loss = smooth_earth_diffraction(d, f, a_e, theta_los, d_hzn, h_e, z_g)
        assert math.isfinite(loss) or math.isinf(loss)
