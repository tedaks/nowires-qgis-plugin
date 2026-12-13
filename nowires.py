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

NoWires QGIS plugin entry point and initialisation.
"""

import contextlib
import logging
import os
import sys
import tempfile
from typing import Any

from qgis.core import QgsApplication
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtGui import QAction, QIcon, QPixmap
from qgis.PyQt.QtWidgets import QInputDialog

from NoWires.cache_manager import clear_dem_cache, format_cache_size, get_cache_size
from NoWires.constants import BYTES_PER_MEBIBYTE
from NoWires.provider import NoWiresProvider
from NoWires.radio_coverage.legend import remove_coverage_legend
from NoWires.radio_coverage.opacity import CoverageOpacityDialog, find_latest_coverage_layer
from NoWires.three_d import SCENE_MODE_GLOBE, SCENE_MODE_LOCAL, open_nowires_3d_view

logger = logging.getLogger(__name__)

cmd_folder = os.path.dirname(__file__)

_MENU_NAME = "NoWires" if sys.platform == "darwin" else "&NoWires"


def _stale_temp_dir_count(max_entries: int = 1000) -> int:
    temp_base = tempfile.gettempdir()
    prefixes = ("nowires_",)
    entries: list[str] = []
    for base in (temp_base,):
        try:
            entries.extend(
                e for e in os.listdir(base)
                if any(e.startswith(p) for p in prefixes)
            )
            if len(entries) >= max_entries:
                return len(entries)
        except OSError:
            pass
    try:
        from NoWires.dem_downloader import get_temp_dir
        user_dir = get_temp_dir()
        for e in os.listdir(user_dir):
            if any(e.startswith(p) for p in prefixes) and e not in entries:
                entries.append(e)
        if len(entries) >= max_entries:
            return len(entries)
    except OSError as exc:
        logger.debug("stale temp dir scan (user dir): %s", exc)
    return len(entries)


class NoWiresPlugin:
    """Main NoWires plugin class.

    Registers the processing provider and adds toolbar/menu entries.
    All functionality is exposed via QGIS Processing algorithms.
    """

    def __init__(self, iface: Any) -> None:
        self.provider: Any = None
        self.iface = iface
        self._toolbar_actions: list = []
        self._menu_actions: list = []
        self._opacity_dialog: Any = None
        self._pattern_preview_dialog: Any = None
        self._deferred_timers: list = []

    def initProcessing(self) -> None:
        """Register the processing provider."""
        registry = QgsApplication.processingRegistry()
        if self.provider is not None:
            try:
                registry.removeProvider(self.provider)
            except Exception as exc:
                logger.debug("provider removal: %s", exc)
        self.provider = NoWiresProvider()
        registry.addProvider(self.provider)

    def initGui(self) -> None:
        """Initialize GUI elements."""
        self.initProcessing()

        icon_path = os.path.join(cmd_folder, "logo.png")
        retina_path = os.path.join(cmd_folder, "logo@2x.png")
        if sys.platform == "darwin" and os.path.exists(retina_path):
            icon = QIcon(QPixmap(retina_path))
            icon.addFile(icon_path)
        else:
            icon = QIcon(QPixmap(icon_path)) if os.path.exists(icon_path) else QIcon(icon_path)
        self._toolbar_actions = []
        self._menu_actions = []
        # (label, slot, on_toolbar)
        action_specs = [
            ("Point-to-Point Analysis", self.run_p2p, True),
            ("Coverage Analysis", self.run_coverage, False),
            ("Coverage Opacity", self.run_coverage_opacity, False),
            ("Open 3D View", self.run_open_3d_view, False),
            ("Coverage Comparison", self.run_comparison, True),
            ("Batch P2P Analysis", self.run_batch, True),
            ("Preview Antenna Pattern", self.run_pattern_preview, False),
            ("Clear DEM Cache", self.run_clear_cache, False),
        ]
        for label, slot, on_toolbar in action_specs:
            act = QAction(QIcon(icon), label, self.iface.mainWindow())
            act.triggered.connect(slot)
            self.iface.addPluginToMenu(_MENU_NAME, act)
            self._menu_actions.append(act)
            if on_toolbar:
                self._toolbar_actions.append(act)
                self.iface.addToolBarIcon(act)

        warn_timer = QTimer()
        warn_timer.setSingleShot(True)
        warn_timer.timeout.connect(self._warn_stale_temp_dirs)
        warn_timer.start(5000)
        shm_timer = QTimer()
        shm_timer.setSingleShot(True)
        shm_timer.timeout.connect(self._cleanup_stale_shared_memory)
        shm_timer.start(5000)
        self._deferred_timers = [warn_timer, shm_timer]

    def _warn_stale_temp_dirs(self) -> None:
        """Log a warning about stale temporary directories (deferred from initGui)."""
        stale = _stale_temp_dir_count()
        if stale > 0:
            from qgis.core import QgsMessageLog
            QgsMessageLog.logMessage(
                f"NoWires: {stale} stale temporary director(y/ies) in {tempfile.gettempdir()}. "
                "These are left for QGIS layer loading and can be "
                "safely deleted when QGIS is closed.",
                "NoWires")

    @staticmethod
    def _cleanup_stale_shared_memory():
        if not hasattr(os, "geteuid"):
            return
        try:
            from NoWires.shared_dem_grid import cleanup_stale_shm_entries
            cleanup_stale_shm_entries("/dev/shm", os.geteuid())  # noqa: S108 - POSIX shm dir constant
        except OSError as exc:
            logger.debug("shared memory cleanup: %s", exc)

    def run_clear_cache(self) -> None:
        """Show current cache size and clear DEM/WorldCover tiles on confirmation."""
        try:
            count, size_bytes = get_cache_size()
            if count == 0:
                self.iface.messageBar().pushInfo("NoWires", "Cache is empty.")
                return
            from qgis.PyQt.QtWidgets import QMessageBox
            sb = QMessageBox.StandardButton
            msg = format_cache_size(count, size_bytes) + "\n\nDelete all cached tiles?"
            if QMessageBox.question(
                self.iface.mainWindow(), "NoWires — Clear cache",
                msg, sb.Yes | sb.No, sb.No) != sb.Yes:
                return
            removed, freed = clear_dem_cache()
            self.iface.messageBar().pushSuccess(
                "NoWires",
                f"Removed {removed} cached tile(s) "
                f"(~{freed / BYTES_PER_MEBIBYTE:.1f} MB freed).")
        except Exception as exc:
            self.iface.messageBar().pushWarning(
                "NoWires", f"Cache cleanup failed: {exc}")

    def unload(self) -> None:
        """Remove plugin elements."""
        for timer in self._deferred_timers:
            timer.stop()
        self._deferred_timers = []
        if self._opacity_dialog is not None:
            self._opacity_dialog.close()
            self._opacity_dialog = None
        if self._pattern_preview_dialog is not None:
            self._pattern_preview_dialog.close()
        self._pattern_preview_dialog = None
        remove_coverage_legend()
        if self.provider is not None:
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None
        for action in getattr(self, "_menu_actions", []):
            with contextlib.suppress(TypeError, RuntimeError):
                action.triggered.disconnect()
            self.iface.removePluginMenu(_MENU_NAME, action)
        for action in getattr(self, "_toolbar_actions", []):
            self.iface.removeToolBarIcon(action)
        self._menu_actions = []
        self._toolbar_actions = []

    def run_p2p(self) -> None:
        import processing
        processing.execAlgorithmDialog("nowires:p2p_analysis")

    def run_coverage(self) -> None:
        import processing
        processing.execAlgorithmDialog("nowires:coverage_analysis")

    def run_coverage_opacity(self) -> None:
        layer = find_latest_coverage_layer()
        if layer is None:
            self.iface.messageBar().pushWarning(
                "NoWires",
                "No coverage layer found. Run Coverage Analysis first.",
            )
            return
        if self._opacity_dialog is not None:
            self._opacity_dialog.close()
        parent = self.iface.mainWindow()
        self._opacity_dialog = CoverageOpacityDialog(
            layer, parent=parent
        )
        self._opacity_dialog.destroyed.connect(lambda: setattr(self, '_opacity_dialog', None))
        self._opacity_dialog.show()

    def run_open_3d_view(self) -> None:
        parent = self.iface.mainWindow()
        mode_label, ok = QInputDialog.getItem(
            parent,
            "NoWires 3D View",
            "Scene mode",
            ["Local terrain", "Globe"],
            0,
            False,
        )
        if not ok:
            return

        scene_mode = SCENE_MODE_GLOBE if mode_label == "Globe" else SCENE_MODE_LOCAL
        QTimer.singleShot(
            0, lambda mode=scene_mode: open_nowires_3d_view(self.iface, scene_mode=mode)
        )

    def run_comparison(self) -> None:
        import processing
        processing.execAlgorithmDialog("nowires:coverage_comparison")

    def run_batch(self) -> None:
        import processing
        processing.execAlgorithmDialog("nowires:batch_p2p_analysis")

    def run_pattern_preview(self) -> None:
        from NoWires.antenna_pattern_preview import AntennaPatternPreviewDialog
        if self._pattern_preview_dialog is not None:
            self._pattern_preview_dialog.close()
        dlg = AntennaPatternPreviewDialog(parent=self.iface.mainWindow())
        dlg.destroyed.connect(lambda: setattr(self, '_pattern_preview_dialog', None))
        dlg.show()
        self._pattern_preview_dialog = dlg
