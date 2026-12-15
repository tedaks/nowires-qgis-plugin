# Copyright (C) 2026 Bortre Tenamo <tedaks@gmail.com>
# SPDX-License-Identifier: MIT AND NTIA-PD
"""Deprecated compatibility shim for the former ``NoWires.itm`` package.

New code should import from :mod:`NoWires.pyitm_ng`. This package re-exports
the bundled pyitm-ng implementation so pre-3.1.0 import paths keep working
during the 3.1.x line.
"""
from __future__ import annotations

import warnings

from NoWires import pyitm_ng as _pyitm_ng
from NoWires.itm import (  # noqa: F401 - import-time submodule compatibility
    _constants,
    itm,
    models,
    propagation,
    terrain,
    variability,
)
from NoWires.pyitm_ng import *  # noqa: F403 - compatibility re-export

warnings.warn(
    "NoWires.itm is deprecated; import from NoWires.pyitm_ng instead.",
    DeprecationWarning,
    stacklevel=2,
)

__all__ = list(_pyitm_ng.__all__)
