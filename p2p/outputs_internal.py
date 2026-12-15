# Copyright (C) 2026 Bortre Tenamo <tedaks@gmail.com>
# SPDX-License-Identifier: MIT
"""Internal P2P output helpers: vector layer writing and report file output."""

import os
import uuid

from NoWires.p2p.analysis_params import P2PAnalysisParams
from NoWires.p2p.outputs import write_fresnel_zone, write_profile_line
from NoWires.report.export import write_report_csv, write_report_html, write_report_json
from NoWires.report.markers import write_p2p_marker_layer


def _write_p2p_output_layers(srs, paths, params: P2PAnalysisParams,
        dist_m, result, dist_arr, terrain_bulge, los_h, fresnel_r,
        itm_loss_db=None):
    profile_path = (
        paths["profile_dest"] or os.path.join(paths["temp_dir"], "profile_line.shp"))
    write_profile_line(profile_path, srs, params.tx_lat, params.tx_lon,
                       params.rx_lat, params.rx_lon, dist_m, result,
                       itm_loss_db=itm_loss_db)
    fresnel_poly_path = (
        paths["fresnel_dest"] or os.path.join(paths["temp_dir"], "fresnel_zone.shp"))
    markers_path = (
        paths["markers_dest"] or os.path.join(paths["temp_dir"], "p2p_markers.shp"))
    _, _poly_ext = os.path.splitext(fresnel_poly_path)
    fresnel_lines_path = os.path.join(
        paths["temp_dir"],
        f"fresnel_lines_{uuid.uuid4().hex}{_poly_ext or '.shp'}",
    )
    write_fresnel_zone(fresnel_poly_path, fresnel_lines_path, srs,
        params.tx_lat, params.tx_lon, params.rx_lat, params.rx_lon,
        dist_arr, terrain_bulge, los_h, fresnel_r, dist_m)
    write_p2p_marker_layer(markers_path,
        tx_lat=params.tx_lat, tx_lon=params.tx_lon,
        rx_lat=params.rx_lat, rx_lon=params.rx_lon,
        tx_h=params.tx_h, rx_h=params.rx_h, tx_gain=params.tx_gain,
        rx_gain=params.rx_gain, tx_power_dbm=params.tx_power,
        rx_sensitivity_dbm=params.rx_sens)
    return profile_path, fresnel_poly_path, fresnel_lines_path, markers_path


def _write_p2p_reports(report_csv_path, report_json_path, report_html_path,
        report_payload):
    if report_csv_path:
        write_report_csv(report_csv_path, report_payload)
    if report_json_path:
        write_report_json(report_json_path, report_payload)
    if report_html_path:
        write_report_html(report_html_path, report_payload, title="NoWires P2P Report")
