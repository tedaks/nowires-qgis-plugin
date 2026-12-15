# Copyright (C) 2026 Bortre Tenamo <tedaks@gmail.com>
# SPDX-License-Identifier: MIT
# Licensed under the MIT License. See LICENSE.
"""Compatibility tests for the deprecated ``NoWires.itm`` import path."""

import importlib
import sys

import pytest


def _clear_shim_modules():
    """Force a fresh import of the deprecated shim."""
    for name in list(sys.modules):
        if name == "NoWires.itm" or name.startswith("NoWires.itm."):
            del sys.modules[name]
    parent = sys.modules.get("NoWires")
    if parent is not None and hasattr(parent, "itm"):
        delattr(parent, "itm")


def test_import_shim_emits_deprecation_warning():
    from NoWires import pyitm_ng
    from NoWires.pyitm_ng import models as new_models

    _clear_shim_modules()
    with pytest.warns(DeprecationWarning, match="NoWires.itm is deprecated"):
        shim = importlib.import_module("NoWires.itm")

    assert shim.predict_p2p is pyitm_ng.predict_p2p
    assert shim.__version__ == pyitm_ng.__version__
    assert set(pyitm_ng.__all__) <= set(shim.__all__)
    assert shim.models.TerrainProfile is new_models.TerrainProfile


def test_shim_submodules_resolve_to_pyitm_ng():
    from NoWires import pyitm_ng
    from NoWires.itm.models import TerrainProfile
    from NoWires.pyitm_ng import _constants as new_constants
    from NoWires.pyitm_ng import itm as new_itm
    from NoWires.pyitm_ng import models as new_models
    from NoWires.pyitm_ng import propagation as new_propagation
    from NoWires.pyitm_ng import terrain as new_terrain
    from NoWires.pyitm_ng import variability as new_variability

    compat_models = importlib.import_module("NoWires.itm.models")
    compat_propagation = importlib.import_module("NoWires.itm.propagation")
    compat_constants = importlib.import_module("NoWires.itm._constants")
    compat_itm = importlib.import_module("NoWires.itm.itm")
    compat_terrain = importlib.import_module("NoWires.itm.terrain")
    compat_variability = importlib.import_module("NoWires.itm.variability")

    assert TerrainProfile is new_models.TerrainProfile
    assert compat_models.TerrainProfile is new_models.TerrainProfile
    assert compat_propagation.free_space_loss is new_propagation.free_space_loss
    assert compat_constants.K_FACTOR == new_constants.K_FACTOR
    assert compat_itm.predict_p2p is new_itm.predict_p2p
    assert compat_terrain.compute_delta_h is new_terrain.compute_delta_h
    assert compat_variability.variability is new_variability.variability
    assert pyitm_ng.predict_p2p is new_itm.predict_p2p
