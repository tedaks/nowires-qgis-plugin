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

Display helpers for Point-to-Point radio link analysis results.
"""

__all__ = ["report_p2p_results"]


def report_p2p_results(feedback, dist_m, f_mhz, result, report_payload,
                        k_factor, los_blocked, fresnel_r_max):
    pld = report_payload
    inputs = pld["inputs"]
    results = pld["results"]
    tx_power = inputs["tx_power_dbm"]
    tx_gain = inputs["tx_gain_dbi"]
    cable_loss = inputs["cable_loss_db"]
    eirp_dbm = results["eirp_dbm"]
    fspl_db = results["free_space_loss_db"]
    total_path_loss_db = results["total_path_loss_db"]
    antenna_gain_adjustment_db_total = results["antenna_gain_adjustment_db"]
    rx_gain = inputs["rx_gain_dbi"]
    prx_dbm = results["received_power_dbm"]
    rx_sens = inputs["rx_sensitivity_dbm"]
    margin_db = results["link_margin_db"]
    clutter_tx_db = results["clutter_tx_db"]
    clutter_rx_db = results["clutter_rx_db"]
    mode_name = results["propagation_mode_name"]
    f1_violated = results["fresnel_1_violated"]
    f60_violated = results["fresnel_60_violated"]
    feedback.pushInfo("")
    feedback.pushInfo("=" * 50)
    feedback.pushInfo("P2P ANALYSIS RESULTS")
    feedback.pushInfo("=" * 50)
    feedback.pushInfo(
        f"Distance: {dist_m:.1f} m ({dist_m / 1000:.2f} km)"
    )
    feedback.pushInfo(f"Frequency: {f_mhz:.1f} MHz")
    climate_name = inputs.get("climate", "")
    if climate_name:
        feedback.pushInfo(f"Climate: {climate_name}")
    feedback.pushInfo(
        f"Propagation mode: {result.mode} ({mode_name})"
    )
    feedback.pushInfo("")
    feedback.pushInfo("LINK BUDGET")
    feedback.pushInfo(f"  TX Power:       {tx_power:.2f} dBm")
    feedback.pushInfo(f"  TX Gain:        {tx_gain:.2f} dBi")
    feedback.pushInfo(f"  Cable Loss:     {cable_loss:.2f} dB")
    feedback.pushInfo(f"  EIRP:           {eirp_dbm:.2f} dBm")
    itm_loss_db = results["itm_loss_db"]
    feedback.pushInfo(f"  Free Space Loss:{fspl_db:.2f} dB")
    feedback.pushInfo(f"  ITM Path Loss:  {itm_loss_db:.2f} dB")
    feedback.pushInfo(f"  Clutter TX Loss:{clutter_tx_db:.2f} dB")
    feedback.pushInfo(f"  Clutter RX Loss:{clutter_rx_db:.2f} dB")
    feedback.pushInfo(f"  Total Path Loss:{total_path_loss_db:.2f} dB")
    feedback.pushInfo(f"  Antenna Pattern:{antenna_gain_adjustment_db_total:.2f} dB")
    feedback.pushInfo(
        f"  Excess Loss:    {itm_loss_db - fspl_db:.2f} dB"
    )
    feedback.pushInfo(f"  RX Gain:        {rx_gain:.2f} dBi")
    feedback.pushInfo(f"  Received Power: {prx_dbm:.2f} dBm")
    feedback.pushInfo(f"  RX Sensitivity: {rx_sens:.2f} dBm")
    feedback.pushInfo(f"  Link Margin:    {margin_db:.2f} dB")
    feedback.pushInfo(
        "  Fade Margin Class: {}".format(results["fade_margin_class"])
    )
    feedback.pushInfo(
        "  Reliability:     {}".format(results["reliability_summary"])
    )
    feedback.pushInfo(
        "  Availability Method: {}".format(results["availability_method"])
    )
    if results["availability_estimate_pct"] is not None:
        feedback.pushInfo(
            "  Availability Estimate: {:.2f}%".format(
                results["availability_estimate_pct"]
            )
        )
    feedback.pushInfo("")
    feedback.pushInfo(f"FRESNEL ZONE ANALYSIS (k={k_factor:.3f})")
    feedback.pushInfo(
        "  LOS Blocked:         {}".format("YES" if los_blocked else "NO")
    )
    feedback.pushInfo(
        "  1st Fresnel violated: {}".format("YES" if f1_violated else "NO")
    )
    feedback.pushInfo(
        "  60% Fresnel rule violated: {}".format("YES" if f60_violated else "NO")
    )
    feedback.pushInfo(
        f"  Max 1st Fresnel radius: {fresnel_r_max:.1f} m"
    )
    feedback.pushInfo("")
    if margin_db >= 0:
        feedback.pushInfo(
            f"LINK STATUS: VIABLE (margin {margin_db:.1f} dB above sensitivity)"
        )
    else:
        feedback.pushInfo(
            f"LINK STATUS: NOT VIABLE (margin {margin_db:.1f} dB below sensitivity)"
        )
    feedback.pushInfo("=" * 50)
