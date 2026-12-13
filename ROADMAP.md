# Roadmap

SPDX-License-Identifier: MIT

Planned work not yet implemented. Items move to [CHANGELOG.md](CHANGELOG.md)
once landed. Classification and ordering follow the
[AGENTS.md Release Process](AGENTS.md#release-process):

- **PATCH** — bug fixes (security, leak, correctness, robustness) and refactors
  with zero behavior change. Within PATCH, bugfixes are ordered
  security → resource leaks → correctness → robustness; cleanups are ordered
  dead-code → decomposition → polish.
- **MINOR** — new additive functionality and public-signature changes.
- **MAJOR** — removed symbols, default changes, breaking renames.

A few entries have multiple options whose classification differs; each option's
bump level is noted inline.

Releases are grouped by next version number; within each, items are ordered by
the AGENTS.md release shape convention (security → leaks → correctness →
robustness → dead-code cleanup → decomposition → polish → features). Each
item includes its regression test specification per the TDD convention
(§Regression Test Naming Convention).

---

## v1.7.1 — PATCH: bugfixes and dead-code cleanup ✅ Shipped 2026-05-30

All items below have landed and moved to CHANGELOG.md. Kept for historical
reference; see CHANGELOG.md §[1.7.1] for the shipped entries.

Bug fixes ordered security → leaks → correctness → robustness, then
dead-code cleanup. Each fix lands with a named regression test that fails
without the patch.

### Correctness

#### Post-processing uses `QgsProject.instance()` instead of `context.project()` ✅

Fixed in v1.7.1. `base_algorithm.py`, `contour.py` `postProcessAlgorithm`, and
`processing_utils.queue_layer_for_loading` now use `context.project()` with
fallback to `QgsProject.instance()`. `three_d.py` functions accept an optional
`project` parameter.

Regression test: `test_project_context_layer_placement.py`

#### K-factor threading: batch `itm_p2p_loss` missing `k_factor` ✅

Fixed in v1.7.1. `batch/outputs.py:_compute_single_link` now forwards
`k_factor=params.k_factor` to `itm_p2p_loss`.

Regression test: `test_batch_k_factor_forwarding.py`

### Robustness

#### Thread P2P and Contour off the main thread (and restore cancellability) ✅

Fixed in v1.7.1. Both `P2PAlgorithm` and `ContourLinesAlgorithm` now set
`ALLOW_THREADING = True`. Chart creation (`show_profile_chart`) is deferred
to `postProcessAlgorithm` which runs on the context's affinity thread.

Regression tests: `test_p2p_contour_threading.py`, `test_algorithm_threading_optin.py`

#### Fail-fast input validation before DEM download ✅

Fixed in v1.7.1. `validate_itm_input_ranges` now validates time/location/situation
percentages, k-factor, and epsilon in addition to the existing checks.
Coverage algorithm now calls `validate_itm_input_ranges` before
`ensure_dem_for_area`.

Regression tests: `test_fail_fast_input_validation.py`, `test_coverage_validate_before_dem.py`

#### Pre-run AOI + download-size summary ✅

Fixed in v1.7.1. `ensure_dem_for_area` pushes a summary message with AOI
dimensions, tile count, estimated size, and pixel count before downloading.

Regression test: `test_aoi_feedback_summary.py`

### Cleanups

#### K-factor parameter: remaining open options ✅ Resolved in v2.0.0

The interim label-clarification shipped in v1.7.0. Both full fixes have now
landed together in v2.0.0: option 1 (preset→N0 coupling, MAJOR default change)
and option 2 (the opt-in `DECOUPLE_N0` checkbox, MINOR). See the v2.0.0 entry
above.

---

## v2.0.0 — MAJOR: saalos replacement and k-factor N0 coupling

This release ships immediately after v1.7.1, prioritised by licence risk. The
saalos → P.833-9 §2.1 replacement removes `clutter_loss_saalos` and
`clutter_loss_saalos_vec` from the public API and changes the default numeric
output for the vegetation clutter category (removed symbols + default change →
MAJOR). The k-factor N0 coupling (option 1) is bundled here if chosen; option 2
(opt-in checkbox) is MINOR and targets v3.2.0+.

### Replace saalos vegetation model with ITU-R P.833-9 §2.1 (default change)  ✅ Shipped in v2.0.0

Removes `clutter/saalos.py`, `clutter/_saalos_vec.py`, `MAX_CLUTTER_LOSS` from
`clutter/constants.py`, three dead `ClutterLossContext` fields (`polarization`,
`rx_ground_elevation_m`, `tx_ground_elevation_m`), `_build_rx_ground_grid` from
`radio_coverage/engine.py`, and six saalos-specific test files. Replaces with
`clutter/p833.py` implementing Am from P.833-9 §2.1 Equation 2
(`Am = A1 · f^α`, St. Petersburg fit A1=1.37, α=0.42).

**Numeric change:** saalos was frequency-independent in practice — it always
returned `MAX_CLUTTER_LOSS = 22 dB` at any practical link distance. P.833-9 Am
is frequency-dependent: 17 dB at 450 MHz, 23 dB at 900 MHz, 31 dB at 1800 MHz,
37 dB at 2600 MHz. Users below ~850 MHz see less vegetation loss; users above
1 GHz see more.

**Pipeline clean-up included:** removing `_build_rx_ground_grid` eliminates an
O(grid²) DEM sample pass from advanced-mode coverage analysis; removing the
three dead context fields simplifies per-pixel context construction in
`radio_coverage/tasks.py`.
Golden-file tests for the vegetation clutter category must be re-baselined.

### K-factor preset coupled to N0 (default change)  ✅ Shipped in v2.0.0

Each `K_FACTOR_PRESET` now maps to a representative N0 (0.67→250, 1.00→280,
1.33→301, 2.00→350, 4.00→400 N-units; full-range spread) so changing the preset
changes the ITM propagation prediction, not only the Fresnel/LOS display. The
standard 1.33 preset is pinned to `DEFAULT_N0=301`, so default-preset runs are
numerically unchanged. The mapping and resolvers live in the new
`k_factor_presets.py` (`K_FACTOR_PRESET_N0`, `resolve_n0`), re-exported from
`radio`. Coupling is applied in the P2P and Batch algorithm readers, which push
a feedback note when the preset overrides the user's N0.

Both options landed together: option 1 (coupling, MAJOR — default change) and
option 2 (the opt-in `DECOUPLE_N0` checkbox, MINOR) so users who need k
independent of N0 can still work. The Custom preset also leaves N0 free.

**Regression tests (landed):**
- `test_k_factor_n0_coupling.py` — verifies the coupled N0 for each preset, the
  Custom-preset pass-through, and that the coupled N0 changes ITM loss.
- `test_k_factor_preset_backward_compat.py` — verifies the `DECOUPLE_N0`
  checkbox restores the old behavior (preset affects Fresnel only, N0 stays as
  entered) and that the control is wired through P2P/Batch.
- Golden-file report tests are unaffected: they exercise the report writers
  with fixed payloads, not the algorithm readers where coupling happens, and
  the default-preset path is byte-identical. No re-baseline was needed.

---

## v3.0.0 — MAJOR: contour removal and MIT relicense

This release removes the GPL-derived Contour feature and the GPL-derived DEM
download core, then relicenses the entire repository from GPL-3.0-or-later to
MIT. The technical plan with full file inventories, clean-room firewalls, and
verification gates lives in this roadmap entry.
The steps are classified per the AGENTS.md release shape convention.

### Context

The project is GPL-3.0-or-later for one reason only: it incorporates and adapts
GPL-licensed code from the ContourLines plugin (`NOTICE.md §3`). Every other
component (nowires-derived code, ITM, clutter, WorldCover downloader) is already
MIT-compatible. Removing the GPL-derived code is therefore necessary and
sufficient to make the repo's own source MIT.

Two GPL surfaces exist:

- **Surface A — the Contour feature.** The `contour/` package and
  `algorithm/contour.py` are self-contained. Mechanical to remove.
- **Surface B — `dem_downloader.py` and `tile_download_base.py` (THE BLOCKER).**
  These are imported by *every* algorithm (P2P, Coverage, Batch, Comparison,
  Contour). Deleting them without replacement breaks the entire plugin, and they
  cannot be header-flipped because the bodies are derived from GPL code. They
  must be clean-room reimplemented.

### Phases

#### Phase 0 — Clean-room rewrite the DEM download core (PREREQUISITE)

Scope: clean-room `dem_downloader.py` and (conservatively) `tile_download_base.py`.
The MIT `worldcover_downloader.py` serves as the structural template — it already
follows the same shape: tile-id → tile-name → tile-url → required-tiles loop →
download → merge. The new downloaders are written from public specs only:
the Copernicus GLO-30 AWS bucket layout, the 1°×1° tile-naming convention,
GDAL's public API (`BuildVRT` / `Warp` / `Translate`), and standard HTTP-client
behaviour (`Retry-After`, `Content-Length`, chunked writes).

**Forbidden:** reading or paraphrasing the bodies of the GPL
`dem_downloader.py` / `tile_download_base.py`. Only public signatures and
documented AWS/GDAL specs are consulted.

**Design constraints:**
- Public signatures byte-identical → all callers pass untouched
- `required_dem_tiles` enumerates the same tile set for a given bbox
- Clipped DEMs are numerically identical (verified by band checksums)
- Preserve the v1.7.1 AOI-size summary and proxy-threading behaviours
- Preserve the existing per-tile budget, `max_bytes` cap, cache integrity
  verification, and `_can_spawn` macOS/Windows multiprocessing compat

Correctness gate: `gdal_integration` and `qgis_integration` DEM tests pass;
signatures match byte-for-byte; same-tile-set validation against known
coordinates; `gdalinfo -stats` checksums match before vs after.

**Classification:** pure refactor with zero user-visible behaviour change → PATCH
on its own. Shipped as a prerelease before the rest of v3.0.0 so the clean
downloader is battle-tested before the contour removal.

**Regression tests:** existing `test_dem_downloader.py`, `test_elevation_*.py`,
and all `gdal_integration`/`qgis_integration` DEM tests must produce
byte-identical output. New test `test_required_dem_tiles_parity.py` validates
tile-set equivalence against known coordinate pairs.

#### Phase 1 — Remove the Contour feature (correctness)

Delete the GPL-derived Contour feature and all its integration points:

- `contour/` package (6 modules + `__init__.py`) and `algorithm/contour.py`
- `provider.py`: remove `("algorithm.contour", "ContourLinesAlgorithm")` registration
- `nowires.py`: remove menu entry, `run_contour` method, and dialog call
- `three_d.py`: drop contour-layer tracking (keep the coverage 3D path)
- `tests/`: remove 14 contour-specific test files; trim contour half of
  `test_p2p_contour_threading.py`; remove `EXPECTED_CONTOUR_PARAMS` and
  `TestContourParameterRegistration` from
  `test_algorithm_parameter_registration.py`
- `.github/workflows/release.yml`: remove `contour` from `include_dirs` and
  verify list
- `grep -rinE "contour"` straggler sweep across all `.py` and `.yml` files

Classifier: removes a public feature (`ContourLinesAlgorithm`, the `contour`
package) and public symbols → **MAJOR** per AGENTS.md.

**Regression tests:** `find . -name '*.py' -exec grep -l 'contour' {} +` must
return zero non-test files. All remaining tests pass. Provider registration
enumeration updated (`test_algorithm_registration.py`). No `ImportError` on
plugin load.

#### Phase 2 — Flip license headers

After Phase 0 and Phase 1 land (so no GPL-derived source remains):

- Replace `SPDX-License-Identifier: MIT` → `MIT` in all remaining
  `.py` files (~380 minus deleted contour files)
- Update the per-file copyright boilerplate to the MIT notice
- **Do not touch** the 7 `pyitm_ng/` files (`LicenseRef-NTIA-Software-Disclaimer`)
- Flip SPDX headers in all `.md` docs and `metadata.txt`

**Classification:** license header change with no code behaviour change → PATCH,
but bundled under the MAJOR bump.

**Regression test:** `grep -rln "GPL-3.0-or-later" --include=*.py . | grep -v '.venv\|.ci-venv'`
→ empty. `mypy` and `import-linter` still green.

#### Phase 3 — LICENSE, NOTICE, metadata

- `LICENSE`: replace GPLv3 text with MIT License
- `NOTICE.md`: delete §3 (ContourLines); rewrite §8/intro to drop "GPL because
  of ContourLines" rationale; keep all other sections
- `metadata.txt`: drop "adapts code from … ContourLines" and contour feature
  sentence from `about=`; confirm MIT license field
- Confirm no GPL-style `LICENSE` file lingers

#### Phase 4 — Documentation

- `README.md`: remove Contour Lines and contour-related 3D bullets; drop the
  ContourLines adaptation sentence; update repository layout
- `USERS-GUIDE.md`: remove the Contour workflow section
- `Technical_Documentation.md`: remove contour architecture section
- `AGENTS.md`: adjust contour references in release/include notes

#### Phase 5 — Verification gate

- `grep -rinE "GPL|GNU General Public|ContourLines" . | grep -v '.venv\|.ci-venv\|pyitm_ng/'`
  → only intended historical mentions remain
- No `import` of `dem_downloader` resolves to GPL-derived code
- Provider loads 4 algorithms (no contour): ruff + mypy + import-linter green
- Full unit suite green; `gdal_integration` and `qgis_integration` suites green
- Plugin zip built and smoke-tested in QGIS (4 algorithms, DEM download via new
  downloader)
- `metadata.txt` version bumped to 3.0.0; `CHANGELOG.md` `[Unreleased]` entries
  moved to `## [3.0.0]`

### Classification

Removing a public feature (Contour) and public symbols
(`ContourLinesAlgorithm`, the `contour` package) is a **MAJOR** change per
AGENTS.md. The license change is independently release-significant. Bundled as a
single deliberate MAJOR release.

### Fallback options (if clean-room rewrite is not chosen)

- **Port from MIT `nowires`** — if tedaks/nowires (MIT) ships equivalent DEM
  acquisition, adapt it and attribute under `NOTICE §1` instead.
- **Author relicense** — written MIT permission from Daniel Hulshof Saint Martin
  for the derived portions; lowest code effort, external dependency. Renders
  Phase 0 and Phase 1 unnecessary; only Phase 2–5 remain.

---

## v3.0.1 — PATCH: bugfixes and UX polish

PATCH-level bug fixes and UX improvements that can ship before MINOR features
(dataclass migration, proxy auth). Per SemVer 2.0.0, the version must reflect
the highest change level in the release; PATCH-only content ships as 3.0.x.
When the first MINOR feature lands, the next release becomes 3.2.0.

### Bug fixes (PATCH — bundled in this release)

#### Group each run's outputs into a named layer-tree group

No `QgsLayerTreeGroup` usage exists anywhere. A coverage or P2P run drops 3–6
loose layers (raster + markers + Fresnel + legend …) flat into the layer panel,
and repeated runs pile up unmanageably. In `postProcessAlgorithm` (which already
manipulates the layer tree — see the `context.project()` correctness fix above)
create or find a named group like `"NoWires — Coverage 900 MHz 50 km"` and move
the run's output nodes into it. Use `context.project()`, not the singleton.

Visible behavior change (output placement), no new parameter → PATCH. Highest
daily-ergonomics win for the least code.

**Regression tests:**
- `test_layer_tree_group_naming.py` — unit test for the group naming function
  (algorithm name + frequency + radius template).
- `qgis_integration`-marked test: run a P2P algorithm in the QGIS container and
  verify the output layer-tree contains a named group with all output layers
  inside it.

#### Clickable "open report" pointer after a run

HTML/PDF/CSV reports are declared file outputs, but nothing points the user at
them. Push a clickable `file://` path via `feedback` (and `QDesktopServices.openUrl`
in the menu-driven flows) so the report opens in one click rather than being
hunted down. Wire near `algorithm/_coverage_helpers.py:160` and the P2P report
write in `p2p/compute.py`. Polish → PATCH.

**Regression test:** `test_open_report_pointer.py` — after a P2P/coverage
algorithm run in the QGIS integration container, assert `feedback.pushInfo`
was called with a `file://` URI pointing at the generated HTML report.

#### Result summary in the QGIS message bar with a "View report" action

Completion feedback currently lives only in the Processing log. After a run,
push a one-line summary to `iface.messageBar()` (e.g. "Coverage: 62% above
sensitivity · 4 tiles · 12 s") with an inline action button that opens the HTML
report — far more visible than log text, and the message-bar-native companion to
the "open report" pointer above. The menu-driven launchers in `nowires.py`
already hold an `iface` reference; thread a concise summary back from the
algorithm result. Feedback/UX only → PATCH.

**Regression test:** `test_message_bar_summary.py` — mock `iface.messageBar()`;
assert the summary string contains percentage, tile count, and elapsed time.

#### Progress ETA / throughput in long runs

Coverage and Batch already call `feedback.setProgress`, but give no sense of how
long a run will take. Add a throughput (pixels/sec) and estimated-time-remaining
line to the periodic progress update in `radio_coverage/_executor.py` and
`batch/outputs.py`. Feedback only → PATCH.

**Regression test:** `test_progress_eta_feedback.py` — mock `feedback` and run
a small synthetic coverage; assert `pushInfo` was called with a message
containing both throughput (pixels/sec) and ETA.

#### Persist custom-dialog geometry/state

The custom `QDialog`s (`AntennaPatternPreviewDialog` in
`antenna_pattern_preview.py`, `CoverageOpacityDialog` in
`radio_coverage/opacity.py`) open at a default size/position every time.
Save/restore via `QSettings` on show/close so they reopen where the user left
them. Touch carefully: this is the same custom-Qt layer where dialog-lifecycle
leaks have occurred — the existing `destroyed.connect(...)` ref-nulling in
`nowires.py` must be preserved. Polish → PATCH.

**Regression test:** `test_dialog_geometry_persistence.py` — mock `QSettings`;
assert the dialog writes geometry on close and reads it on show. Verify the
`destroyed` signal ref-nulling is preserved (existing
`test_pattern_preview_dialog_leak.py` covers the lifecycle).

#### Provide in-dialog help on every algorithm

`shortHelpString()` is implemented only on `BatchAnalysisAlgorithm`
(`algorithm/batch.py:270`) and `CoverageComparisonAlgorithm`
(`algorithm/coverage_comparison.py:244`). P2P and Coverage show an
empty help panel in their Processing dialogs. Add `shortHelpString()` — and
optionally `helpUrl()` deep-linking to the hosted `USERS-GUIDE.md` — to all
four, ideally a `NoWiresAlgorithm` base default plus per-algorithm overrides.
Both are standard `QgsProcessingAlgorithm` overrides
([reference](https://qgis.org/pyqgis/3.44/core/QgsProcessingAlgorithm.html)).
Additive help text, no behavior change → PATCH.

**Regression test:** `test_algorithm_help_strings.py` — iterate all registered
`NoWiresAlgorithm` subclasses; assert each returns a non-empty
`shortHelpString()`. Assert the string contains the algorithm display name.

#### Brand each algorithm with `icon()`

`NoWiresProvider.icon()` (`provider.py:79`) sets the toolbox group icon, but the
algorithms themselves define no `icon()`, so each shows the default gear in the
Processing toolbox. Add a one-line `icon()` on `NoWiresAlgorithm` reusing
`logo.png`. Cosmetic → PATCH.

**Regression test:** `test_algorithm_icon.py` — assert each registered
`NoWiresAlgorithm` subclass returns a non-null `QIcon` from `icon()`.

### Cleanups (PATCH — bundled in this release)

#### Add unit tests for `_compute_single_link` and `ElevationGrid`

Two pure-logic hotspots are reachable by the unit job (no QGIS runtime) but
under-covered:

- `batch/outputs.py::_compute_single_link` (~58%) — the repo's worst health
  biomarker. Mockable with a synthetic terrain profile plus a fake clutter
  context; tests would lock down the EIRP/`prx_dbm`/`margin_db`/`clearance_pct`
  math and the terminal-height out-of-range skip branches (`outputs.py:72-79`).
- `elevation.py::ElevationGrid` (~67%) — pure numpy. The uncovered south-up
  row-flip path (`elevation.py:130-144`) and the short-distance branch of
  `terrain_profile` (`elevation.py:190-191`) are exactly the edge logic that
  fails silently.

Both also widen the currently-thin coverage margin (66.9% unit vs. 64% gate).
Follow the `tests/test_dataclass_params.py` / `tests/_qgis_mocks.py` patterns;
pairs with the existing `batch/params.py` test entry above and the
`_compute_single_link` decomposition under Decomposition. Tests only → PATCH.

**Regression tests:**
- `test_compute_single_link_edges.py` — parametrized EIRP/`prx_dbm`/`margin_db`
  assertions; terminal-height out-of-range skip path.
- `test_elevation_south_up_flip.py` — south-up DEM flip path produces a
  contiguous array with correct values; short-distance `terrain_profile` edge
  case.

#### Add type hints to `antenna.py`, `nowires.py`, and `radio.py`

`nowires.py` and `radio.py` are now fully typed (landed in v2.0.0). One
function remains untyped: `clear_pattern_cache()` in `antenna.py:177` — the
only function in the repo without annotations. Closing this gap enables
`mypy --strict` on the full project. Pure refactor → PATCH.

**Regression test:** `mypy --strict` passes on `antenna.py` after the fix.
No new runtime tests needed; typecheck is the gate.

---

## v3.1.0 — MAJOR: bundled `pyitm_ng/` fidelity sync and rename ✅ Shipped 2026-12-13

> ✅ Shipped 2026-12-13 — the bundle was rebased onto upstream `pyitm_ng/` 0.3.0 and
> renamed `itm/` → `pyitm_ng/`. See CHANGELOG.md §[3.1.0].

The bundled `pyitm_ng/` package is a fork of [tedaks/pyitm](https://github.com/tedaks/pyitm)
(pyitm-ng): its `pyitm_ng/` package directory as of the 2026-04-19 upstream commits, before
the Oct-2026 rename to `pyitm_ng/`, plus local plugin patches. Verified 2026-10-07
against that upstream: 23 of the shared functions have diverged (4 `terrain`, 13
`propagation`, 6 `variability`), and one local guard is measurably wrong against the
NTIA C++ reference. Bug fixes → PATCH.

### Correctness

#### `smooth_earth_diffraction`: the `B_0` clamp is wrong for Vogler's `B_0 < 0`

**Measured defect.** `pyitm_ng/propagation.py:152` clamps
`B_0 = [max(1.607 - K[i], 1e-12) for i in range(3)]`. Vogler's `1.607 - K < 0` is
reachable on valid input (high antennas, small `|Z_g|` — the regime pyitm-ng documents
as a legitimate C++ case, not an error). Clamping it to `1e-12` drives `x__km ≈ 0` and
inflates `A_se`. On a 3000-case random p2p differential the bundled copy differs from
pyitm-ng HEAD on 3 cases (max **+7.54 dB**), and the built NTIA/itm C++ reference
(`183ad95`) sides with pyitm-ng on all three:

| case | C++ reference | bundled `pyitm_ng/` | pyitm-ng |
|------|---------------|----------------|----------|
| 1185 | 127.5967 | 135.1334 | 127.5967 |
| 1526 | 77.8117 | 78.5867 | 77.8117 |
| 2292 | 116.7034 | 117.4529 | 116.7034 |

Transplanting pyitm-ng's `smooth_earth_diffraction` alone resolves all three cases; no
other function has any effect. On case 1185, `1.607 - K[1] = -1.254` → clamped
`B_0[1] = 1e-12` → `x__km[1] = 7.05e-10` → `A_se = 278.91 dB`, against the C++'s
`222.05 dB`. Removing the clamp alone is *worse* (`-26.5 dB` on that case) because the
paired `x__km[0] <= 0` fallback then fires: the function needs pyitm-ng's arithmetic
wholesale, not a patched guard. pyitm-ng handles the same degenerate geometry by
reproducing the C++ exactly and flagging it with its `REFERENCE_ATTENUATION_NAN` warning
bit — adopt that in place of a clamp.

The current suite locks only the crash fix: `tests/test_itm_reference_vectors.py`
asserts `math.isfinite(result)` and `> 0` for this regime, never a value, so a
value-level regression is invisible today.

**Regression test:** `test_smooth_earth_b0_negative.py` — the three cases above as
reference vectors, with the C++ invocation and the pyitm-ng revision that produced them
recorded in the test docstring. Extend `test_itm_reference_vectors.py` so the `B_0 < 0`
regime asserts a value rather than finiteness.

**Classification:** PATCH (correctness).

#### Sync bundled `pyitm_ng/` with pyitm-ng 0.3.x

The copy is five months and ~20 upstream commits behind. Upstream has since landed the
bit-exact-C++ layer (`pyitm_ng/_cfloat.py`: `c_log`/`c_log10`/`c_pow`/`sq`/`c_min`/`c_max`/
`c_csqrt` and `ieee_div` at every division that can hit `0.0`), input validation for
values the C++ turns into undefined behaviour, and the horizon-accumulation fix.

Rebase `pyitm_ng/` onto pyitm-ng 0.3.x and re-apply the plugin's deliberate deviations on
top, keeping only the ones that are wanted:

- **`k_factor` parameter** on `smooth_earth_diffraction` / `longley_rice` (the plugin
  exposes K-factor presets and threads them through) — keep; the default 4/3 equals the
  value upstream hardcodes, so it is only observable when a non-default preset is
  passed. Record it as a deliberate deviation in `NOTICE.md` and the module headers.
- **NaN / `x__km <= 0` guards** — replace with the upstream behaviour (see the item
  above), which reproduces the C++ exactly rather than substituting a finite value.
- **Docstring/attribution headers, `py.typed`, import-path adjustments** — keep.

Two measurements from the 2026-10-07 comparison that must not regress: the p2p
differential (23 functions differ today; the target is pyitm-ng's own result set) and
area mode (3000/3000 cases bit-identical, so any change there is a red flag). The
`indices * xi` horizon accumulation that upstream replaced with sequential accumulation
did **not** produce a difference in 20,000 random p2p cases in this copy — do not assume
damage there without measuring.

**Classification:** PATCH while it only changes edge-case results; MINOR if the adopted
input validation starts raising where the plugin previously returned a value (new
`ValueError`/`TypeError` on inputs the algorithms currently accept). Note the bump level
chosen here governs the release.

### Licensing / attribution

#### `pyitm_ng/` is `MIT AND NTIA-PD`, not NTIA-PD alone

pyitm-ng carries two notices: the Python port is MIT (© 2026 tedaks), the model,
constants and reference data are NTIA-PD. `NOTICE.md` §2 and `LICENSE` currently
describe `pyitm_ng/` as US-Government public domain only, and the per-file headers carry
`SPDX-License-Identifier: LicenseRef-NTIA-Software-Disclaimer` — tedaks' MIT notice,
which MIT requires be carried with copies or substantial portions, appears nowhere. The
notice also names the upstream repositories but no revision, unlike pyitm-ng, which pins
`NTIA/itm` by commit.

**Regression test:** extend `test_license_notice_contract.py` — NOTICE.md §2 declares
`MIT AND NTIA-PD`, carries the MIT permission notice for the port, and names the upstream
revision the copy came from; the `pyitm_ng/` SPDX headers agree with that declaration.

**Classification:** PATCH (documentation and headers only; no runtime change).

---

## v3.2.0 — MINOR: dataclass migration and proxy auth

New public functionality (MINOR per SemVer 2.0.0 §7). These items cannot ship
under a PATCH version because they add new processing parameters or change
public function signatures.

### Features

#### Migrate high-arity functions to dataclass parameters

**Priority: ship early in this release.** This migration is a prerequisite for
the `run_p2p_analysis` and `compute_coverage` decompositions planned for later
(v3.3.0 cleanups) — the 19-arg helper calls block meaningful slicing. It also
stands alone as a robustness win (call-site fragility).

Two functions still take 19 positional/keyword arguments, well past the point
where call sites become fragile to argument-order mistakes. The dataclass
infrastructure already exists (`radio_coverage/analysis_params.py`,
`p2p/analysis_params.py`).

> Earlier phases of this migration have already landed:
> `build_coverage_report_payload_for_grid` (`radio_coverage/reporting.py`) now
> takes `(grids: CoverageGrids, params: CoverageAnalysisParams, …)` — ~5 args
> down from 34 — and `_write_p2p_output_layers` (`p2p/outputs_internal.py`)
> already accepts a `P2PAnalysisParams` object. The two functions below are
> what remains.

**`show_profile_chart` (`p2p/chart.py`), `compute_itm_p2p`
(`radio_coverage/compute.py`) — 19 each.** Most parameters already live in
`P2PAnalysisParams`. Pass the params object plus function-specific outputs
(file paths, computed arrays).

Migrate one function at a time; each migration is mechanical and
behavior-preserving. Update callers, then run the existing test suite — no new
tests needed since behavior does not change.

**Classification:** both functions are public — signature change escalates to
MINOR per AGENTS.md. One PR per function; feature PR per AGENTS.md release
shape.

Pre-flight: run `grep -r "from NoWires" -- ..` outside the plugin tree per
AGENTS.md; any external importer confirms the MINOR bump.

#### Proxy auth wired into all algorithms

`setup_proxy_opener` was previously called only from the now-removed
`algorithm/contour.py` (v3.0.0). After contour removal, Coverage, P2P,
Batch, and Comparison invoke `ensure_dem_for_area` and `ensure_clutter_grid_for_area`
without any proxy, so users behind authenticated proxies cannot run those four
algorithms. Add `QgsProcessingParameterAuthConfig` to each, thread `proxy_opener`
through `ensure_dem_for_area` (already supported) and through
`ensure_worldcover_for_area` → `download_worldcover_tiles` (parameter needs adding).

Adds new processing parameters → MINOR. One PR.

**Regression tests:**
- `test_proxy_auth_all_algorithms.py` — for each algorithm class (P2P, Coverage,
  Batch, Comparison), assert that `QgsProcessingParameterAuthConfig` is
  present in the parameter list.
- `test_proxy_auth_threading.py` — assert `proxy_opener` is passed through to
  `ensure_dem_for_area` and `ensure_worldcover_for_area` in all four
  algorithms. Mock the download functions and verify the opener is used.

---

## v3.3.0 — MINOR: decompositions, coverage UX, and P.530

Decompositions (pure refactor → PATCH) bundled with the P.530 feature (MINOR)
and coverage/palette UX (MINOR). The decompositions depend on the v3.2.0
dataclass migration landing first.

### Cleanups (PATCH — bundled in this release)

#### Decompose `run_p2p_analysis` into pipeline stages

**Depends on:** v3.2.0 dataclass migration (the 19-arg `_write_p2p_output_layers`
call becomes a one-liner once `P2PAnalysisParams` is passed).

`p2p/compute.py:86-260` is 174 lines of straight-line code that mixes nine
distinct stages. It combines high churn (20 commits, 10× the repo's p80) with
high complexity (CCN 20, nesting 4). It does not need cleverness — just
slicing.

**Stage split:**

```
_validate_and_compute_geometry(p)               -> bounds, dist_m, pad
_acquire_clutter_grid(p, bounds)                -> (clutter_grid, owns)
_load_terrain_profile(p, bounds)                -> (distances, elevations, pfl)
_compute_propagation(p, pfl)                    -> (result, loss_db)
_compute_fresnel(distances, elevations, p)      -> fresnel data tuple
_compute_link_budget(p, loss_db, fresnel, cl)   -> (prx_dbm, margin_db, ant_adj)
_write_output_layers(p, srs, tmp_mgr, ...)      -> paths tuple
_build_and_write_reports(p, payload_inputs)     -> report_payload
_publish_to_qgis(p, paths, chart_kwargs)
```

`run_p2p_analysis` becomes ~30 lines: a sequence of these calls with the outer
`try/finally` retained for `tmp_mgr.cleanup()` and `clutter_grid.close()`. The
`feedback.setProgress(5/30/50/70/90/100)` calls remain in the orchestrator —
they are sequencing markers, not logic.

Behavior must be byte-identical; golden-file tests
(`tests/test_report_export_golden.py` and the P2P contract tests) verify this.

All extracted helpers are underscore-prefixed (private); `run_p2p_analysis`
keeps its existing public signature. Pure refactor → PATCH.

**Regression tests:** existing golden-file tests must produce byte-identical
output. No new tests needed — decomposition preserves the public signature.

#### Decompose `compute_coverage` into pipeline stages

**Depends on:** v3.2.0 dataclass migration (the 30+ positional/keyword arguments
bundle into `CoverageAnalysisParams` first).

**Affected by v2.0.0:** `_build_rx_ground_grid` (lines 37–65) is removed in the
saalos replacement. Do not reference or split this function; it will not exist
when this decomposition lands.

`radio_coverage/engine.py:101-207` is one of only two functions in the repo
flagged as a brain method (81 NLOC, CCN 10, 8 dependents). It takes 30+
parameters and orchestrates five distinct stages in a single function body,
mirroring the same shape as `run_p2p_analysis` — different domain, identical
structural problem.

**Stage split:**

```
_compute_coverage_axes(tx_lat, tx_lon, radius_km, grid_size)
    -> (bounds, lats, lons)
_build_antenna_and_clutter_context(params, elev_grid, ...)
    -> (antenna_config, clutter_context, tx_clutter_loss)
_emit_simple_clutter_warning(params, feedback)               # the percentile warning
_allocate_result_grids(grid_size)
    -> (prx, loss, itm_loss, clutter_loss, clutter_rx_db, bel_rx_db, grid_meta)
_execute_and_aggregate(tasks, grid_data, grid_meta, grids, feedback)
    -> (cancelled, failed, done)
```

`compute_coverage` becomes a ~25-line orchestrator: build axes → build context →
build tasks → allocate grids → execute → return `CoverageResult`.

`tests/test_coverage_engine.py` and `tests/test_coverage_engine_extended.py`
provide regression coverage; behavior must be byte-identical. Pure refactor
after the dataclass migration → PATCH.

**Regression tests:** existing `test_coverage_engine.py` /
`test_coverage_engine_extended.py` must produce byte-identical output.

#### Decompose remaining functions over 100 lines

Five functions still exceed the 100-line single-responsibility threshold after
the targeted decompositions above land:
`build_coverage_tasks()` (189), `show_profile_chart()` (172),
`add_panel_params()` (156), `_compute_single_link()` (145),
`write_fresnel_zone()` (117).
(`clutter_loss_saalos()` was also on this list but is removed entirely in v2.0.0.)

Each should split into 2-3 focused helpers per the 300-line file gate convention.
Behavior preserved by the existing golden-file tests.

**Regression tests:** golden-file tests byte-identical. Each decomposed function
gets 2-3 focused unit tests for the extracted helpers.

### Features (MINOR — this release's new functionality)

#### Reopenable P2P profile chart

Closing the P2P chart dock destroys the widget and drops all profile data —
the chart can only be recovered by re-running the algorithm. Store the last
`chart_kwargs` on the `show_profile_chart` module and add a "Reopen P2P Chart"
menu action so the graph is reopenable without recomputation.

**Regression test:** `test_p2p_chart_reopen.py` — after `show_profile_chart`
stores `chart_kwargs`, assert the "Reopen P2P Chart" action exists; assert that
reopening uses stored kwargs without recomputation; assert closing and reopening
produces the same visible chart data.

#### Selectable / colorblind-safe coverage palette

`radio_coverage/palette.py` hardwires one discrete pseudocolor ramp. Add a
palette-choice processing parameter offering the current ramp plus a
**viridis/colorblind-safe** option and a grayscale option (print/contrast).
Thread the choice through `apply_coverage_style` and the legend
(`radio_coverage/legend.py`) so the raster and its legend stay consistent.
Accessibility + print-quality win. New processing parameter → MINOR; keep the
current ramp as the default so existing projects render unchanged.

**Regression tests:**
- `test_palette_parameter_options.py` — assert the parameter offers exactly
  three options (default, viridis, grayscale); assert default renders
  byte-identical to current output.
- `test_palette_legend_consistency.py` — for each palette, assert the raster
  style and legend reference the same color ramp.

#### ITU-R P.530 microwave link availability (rain + multipath)

`reliability.py:27-72` exposes an availability percentage explicitly disclaimed
as "a heuristic blend ... NOT an ITU-R P.530 calculation." This is the core
workflow of Pathloss 5/6 and the headline number microwave/backhaul engineers
sign off on. Replace the heuristic with a genuine P.530 chain:

- **Multipath outage** — P.530 §2.3 (geoclimatic factor, path inclination, fade
  depth → outage probability).
- **Rain attenuation** — P.838 specific attenuation γ_R from frequency,
  polarization and rain rate; P.837 rain-rate R₀.₀₁ at the path location; P.530
  effective-path-length reduction → attenuation exceeded for 0.01% of time, then
  scaled to the target availability.
- **Combined availability** and the inverse solve: *fade margin required for a
  target availability* (the "five nines" design question).

Lands in `reliability.py` plus a small `p530.py`; pure math, well-specified by
the ITU recommendations. Only new data dependency is the ITU-R P.837 rain-rate
global grid — bundle the coarse grid or fetch on demand through the existing
tile-download/cache machinery (`tile_download_base.py`). Surface the result in
the P2P and Batch reports next to the existing availability fields
(`radio_coverage/reporting.py:189-206`).

Replaces a public heuristic with a real calculation and adds report fields →
MINOR. Keep the heuristic reachable behind a flag during transition; golden-file
report tests must be updated, not silently broken.

**Regression tests:**
- `test_p530_multipath_outage.py` — verify P.530 §2.3 calc against ITU reference
  examples (geoclimatic factor, path inclination, fade depth).
- `test_p530_rain_attenuation.py` — verify P.838 γ_R and P.837 R₀.₀₁ against
  ITU reference data sheets.
- `test_p530_combined_availability.py` — verify combined availability and
  inverse solve against known link budgets.
- Golden-file report tests must be updated (P.530 fields present, heuristic
  fields still present behind flag).

#### Embed run parameters as QGIS layer metadata

`scripts/package_gpkg.py` embeds rich metadata into its GPKG, but normal output
layers carry none. Write the run inputs (frequency, TX power, climate,
%time/location/situation, DEM/clutter source, plugin version) into
`QgsLayerMetadata` on each output raster/vector, so a layer is self-describing a
year later and the provenance travels inside the Export Portable Project bundle.
Additive enrichment with no new parameter or UI → MINOR (could be PATCH at
implementation time; decide then).

**Regression test:** `test_layer_metadata_provenance.py` — after a coverage or
P2P run in the `qgis_integration` container, assert each output layer's
`QgsLayerMetadata` contains frequency, TX power, plugin version, and DEM source
keywords.

---

## v3.4.0 — MINOR: best-server, export, antenna patterns, P.526 diffraction

Four high-impact features that share the "new algorithm + new output" pattern,
plus a standards-grade P.526 diffraction diagnostic.

### Features (MINOR)

#### Best-server / multi-site composite coverage

The single largest functional gap for anyone planning more than one
transmitter. Forsk Atoll, ATDI ICS Telecom, Radio Mobile (network mode) and
CloudRF all compute, per pixel, *which* of N sites serves best. NoWires already
produces a single-TX `CoverageResult` (`radio_coverage/pool.py`) holding
`prx_grid` / `loss_grid` over a shared lat/lon grid — this feature stacks N such
runs onto a common grid and reduces across the stack.

**New algorithm** (`algorithm/best_server.py`, registered in `provider.py`)
taking a point layer of transmitters (reuse the Batch candidate-TX ingestion in
`batch/params.py`) and emitting:

- **Best-server raster** — per pixel, the index of the strongest TX (categorized
  raster + matching legend, reuse `radio_coverage/legend.py`).
- **Max-RSSI raster** — per pixel, the strongest received power across all sites
  (feeds straight into the existing coverage palette/opacity styling).
- **Overlap / handoff raster** — count of sites above threshold per pixel, or the
  margin between best and second-best server (handoff zones).

Implementation reuses `compute_coverage` per site onto one pre-allocated grid;
the reduction is an `np.argmax` / `np.maximum.reduce` pass. Per-site runs are
already parallelized internally, so the outer loop stays sequential.
Cancellation and progress thread through the existing feedback object.

New processing algorithm → MINOR. Brainstorm the TX-layer schema before code;
manual QGIS UI test required.

**Regression tests:**
- `test_best_server_reduction.py` — unit tests for `np.argmax` /
  `np.maximum.reduce` reduction with synthetic multi-site grids (2–3 TX,
  tie-handling, all-below-threshold edge case).
- `test_best_server_legend.py` — golden-file test for the best-server legend
  output category mapping.
- `qgis_integration`-marked test: run a 2-TX best-server analysis and verify
  output rasters contain expected pixel values.

#### Manufacturer antenna-pattern import (NSMA / MSI) and 3D patterns

`antenna.py:150 _read_pattern_points` reads a custom azimuth-only CSV. Pro tools
ingest real vendor files and model the full sphere. Add:

- **Parsers for NSMA (`.adf`) and Planet/MSI (`.msi`)** pattern files alongside
  the existing CSV reader, sharing the session cache and the
  `MAX_PATTERN_ROWS` guard already in `antenna.py`.
- **Elevation-plane support and 3D synthesis** — accept horizontal *and*
  vertical cuts and synthesize a 3D gain via cross-weighted interpolation
  (e.g., the Gain = f(H, V) bilinear-on-the-sphere method), so azimuth *and*
  electrical/mechanical downtilt are modeled correctly rather than approximated
  by the current preset front/back + downtilt scalars.
- Extend `antenna_pattern_preview.py` to render the vertical cut / 3D pattern so
  non-RF users can still sanity-check the file.

Big accuracy win for sectorized sites; fully contained in `antenna.py` and the
preview dialog. New file formats + elevation dimension are additive → MINOR.
Verify `antenna_gain_adjustment_db` callers (P2P, Batch, Coverage) feed the
elevation angle they already compute (`vertical_angle` in `p2p/compute.py:170`).

**Regression tests:**
- `test_nsma_adf_parser.py` — parse representative `.adf` files; assert gain
  values at cardinal angles match expectations; assert `MAX_PATTERN_ROWS` cap
  applies.
- `test_msi_parser.py` — parse representative `.msi` files; same checks.
- `test_antenna_3d_synthesis.py` — assert 3D gain interpolation returns
  azimuth-only gain when elevation is 0°; assert vertical-only pattern at
  azimuth 0°; assert pattern preview renders without error.
- Existing `test_antenna_patterns.py` must still pass (CSV import unchanged).

#### Export Portable Project (drop-and-open on any OS)

Results are portable today only if the user saves the project *before* running an
algorithm: `_project_or_temp_dir` (`algorithm/_project_paths.py`) writes outputs
to `<project_dir>/nowires_<name>/` when the project is saved, but falls back to
`/tmp/NoWires-<user>/…` otherwise — machine-local, user-specific, lost on reboot,
with absolute paths baked into the `.qgz`. There is no one-click way to bundle a
finished analysis for transfer to another PC/Mac/Linux machine. The one-off
`scripts/export_portable.py` and `scripts/package_gpkg.py` prove the recipe but
are hardcoded demos, not a feature.

Add an **"Export Portable Project"** processing algorithm that bundles every
NoWires layer + report into a chosen folder that opens unchanged on any OS:

- Copy all output rasters as **GeoTIFF Float32** (ideally COG: tiled + LZW/DEFLATE
  + internal overviews) — lossless for dBm/elevation, with CRS (EPSG:4326) and
  explicit NoData already embedded. **Do not** push rasters into a GeoPackage
  raster table: GPKG raster is a byte/PNG tile pyramid (see `package_gpkg.py`
  rescaling Float32 dBm → byte 0–250), which *loses* precision. GPKG raster is a
  display format, not lossless storage.
- Consolidate **vectors** (TX/RX markers, Fresnel, boundaries) into one
  GeoPackage — lossless and portable, unlike Shapefile (10-char field
  truncation, multi-file).
- Write a **relative-path `.qgz`** (`writeEntry("Paths", "/Absolute", False)`)
  with NoWires **styles embedded**, plus optional `.qml` sidecars for QGIS↔QGIS
  fidelity (avoid SLD for the colour-ramp coverage style — lossy).
- Copy the CSV/JSON/HTML reports alongside, and optionally zip the folder.

**Bundled guardrail (robustness, PATCH on its own):** when an algorithm runs
against an **unsaved** project, push a clear `feedback.pushWarning` that outputs
are going to a machine-local temp dir and will not be portable until the project
is saved — `_project_or_temp_dir` already detects this case (empty
`context.project().fileName()`); it just needs to warn instead of silently
falling back to `/tmp`. Pairs naturally with also setting
`Paths/Absolute=False` on project write.

Caveats to document: a QGIS 4.0 (Qt6) `.qgz` may not open in 3.x (open on
same-or-newer QGIS); custom user-defined CRS and external SVG/fonts don't travel
(NoWires styling uses built-in renderers, so this is normally a non-issue).

New processing algorithm → MINOR; the unsaved-project warning is a small
robustness fix that can ship first. Brainstorm the output-folder/zip UX before
code. **Test gate:** manual QGIS round-trip test (export on Linux/macOS, open
on Windows + vice versa) recorded in the PR; add a `qgis_integration`-marked
test that verifies the produced `.qgz` references relative paths and that
output GeoTIFFs contain CRS + NoData. The unsaved-project warning must also
have a unit test (`feedback.pushWarning` spy).

**Regression tests:**
- `test_export_portable_relative_paths.py` — `qgis_integration`-marked; after
  export, parse the `.qgz` and assert `<Paths>/Absolute` is `False`.
- `test_export_portable_geotiff_crs.py` — `qgis_integration`-marked; assert
  output GeoTIFFs contain EPSG:4326 CRS and NoData value.
- `test_unsaved_project_warning.py` — mock `QgsProcessingContext` with empty
  filename; assert `feedback.pushWarning` was called.

#### Coverage statistics, served-area polygons, and KMZ export

Three small, high-leverage outputs every professional tool ships, all built on
grids NoWires already computes:

- **Threshold statistics** — % of analysis area above each signal threshold (and
  % population if the user supplies a population raster), written into the
  coverage report (`radio_coverage/reporting.py`).
- **Served-area vector polygons** — polygonize the coverage raster at one or more
  thresholds (GDAL `Polygonize`) into a styled vector layer, so coverage can be
  intersected with other GIS data.
- **KML / KMZ export** — coverage raster → coloured ground-overlay KMZ and the
  P2P path/profile → KML, for Google Earth sharing (a CloudRF / Radio Mobile
  staple). One-click export of the same data already loaded into QGIS.

Low effort, high visibility; mostly additive output parameters on existing
algorithms → MINOR. The served-area and statistics passes are pure numpy/GDAL
and unit-testable without a QGIS runtime.

**Regression tests:**
- `test_coverage_threshold_statistics.py` — synthetic grid; assert % above
  threshold matches hand-computed values.
- `test_served_area_polygonize.py` — synthetic grid; assert polygon count and
  area match expected.
- `test_kmz_export.py` — verify KMZ contains expected overlays; verify KML
  contains P2P path coordinates.

#### Diffraction-loss obstruction breakdown (diagnostic) per ITU-R P.526

ITM already accounts for diffraction in the predicted loss via its internal
knife-edge + smooth-earth (Vogler 3-radii) blend in `pyitm_ng/propagation.py`, but
that model operates on **smoothed horizon geometry** — it does not identify
individual terrain peaks. Pathloss, Radio Mobile, and professional RF-planning
tools (Atoll, ICS Telecom) show the per-obstacle breakdown as a diagnostic
overlay: which ridge dominates, individual knife-edge loss contributions, and
whether the path qualifies as Deygout (cascading), Epstein-Peterson
(single-sum), or Bullington (equivalent single-knife).

This feature adds a diffraction breakdown to the P2P profile chart and HTML
report, implementing the obstruction-identification and knife-edge-diffraction
methods of **ITU-R P.526** (Propagation by Diffraction) alongside the simpler
Deygout/Bullington/Epstein-Peterson heuristics — explanatory depth that does
**not** change the predicted loss number (the ITM result stays authoritative).

**Scope (in implementation order):**

1. **Obstruction extraction from terrain profile** — already partially done:
   `fresnel_profile_analysis()` returns `obstructs_los` boolean arrays
   (`fresnel.py:90-106`). Refine into a function `extract_diffraction_obstacles()`
   that isolates each ridge's (distance_km, height_m, peak_idx) from the existing
   terrain-bulge array, using the same `step_m` resolution as the profile.

2. **Single knife-edge diffraction** — per-obstacle loss via `J(ν)` Fresnel
   integral (P.526 §3.1, Eq. 4-6), where ν = h × √(2/λ × (1/d₁ + 1/d₂)). The
   ITM codebase already has `fresnel_integral()` in `pyitm_ng/propagation.py:49`
   (TN101 approximation); reuse or re-derive from the same Abramowitz & Stegun
   rational approximation that P.526 references.

3. **Deygout cascading method** (P.526 §4.1) — the primary algorithm for
   multiple obstacles. Find the dominant obstacle that maximizes per-knife
   ν, split the path at that peak, recurse on both sub-paths, sum losses with
   an empirical correction `C = 12 − 20 log₁₀(1 − α/π)` where α is the
   sub-path separation angle. Converges in 1-3 levels for typical paths.

4. **Bullington equivalent** (P.526 §4.2) — replace all obstructions with a
   single equivalent knife-edge at the intersection of the horizon rays from TX
   and RX. Fast upper bound; useful as a sanity check against Deygout.

5. **Epstein-Peterson method** — sum individual knife-edge losses treating each
   obstacle as the "RX" for the next. Less accurate than Deygout for tight
   obstacle spacing but historically widespread and referenced in P.526
   Attachment 1.

6. **Rounded-obstacle correction** (P.526 §5) — when a ridge has a measurable
   radius of curvature (estimated from DEM elevation profile), apply the
   Dougherty & Maloney rounded-obstacle correction that increases loss for
   smooth hilltops vs. sharp knife-edges. Moderate extra effort; enabled by a
   toggle or automatic when the profile has ≤1 sample at the peak.

7. **Chart and report surface** — extend `p2p/chart.py` to render per-obstacle
   loss bars below the profile chart and annotate each ridge with its knife-edge
   loss. Add a "Diffraction" section to the P2P HTML report payload
   (`report/payloads.py`) and render it in `report/p2p_html.py`. The chart's
   existing "Obstructions" toggle (`chart_format.py:29-58`) already identifies
   up to 5 peak obstructions sorted by Fresnel deficit — extend it to show
   Deygout loss per peak.

**Implementation plan:**
- New module `diffraction/` with `p526.py` (P.526 knife-edge + rounded-obstacle
  functions), `deygout.py` (cascading solver), `bullington.py`,
  `epstein_peterson.py`. Total ~400-600 lines across 4 files.
- Each P.526 method accepts the same input shape: `(distances_km,
  elevations_m, f_mhz, tx_h, rx_h)` and returns `(total_loss_db,
  per_obstacle_losses: list[tuple[str, float, float]])`.
- Expose a single dispatch `compute_p526_breakdown(method="deygout" | "bullington" | "epstein_peterson")`.
- Call from `run_p2p_analysis()` in `p2p/compute.py` after the existing
  `fresnel_profile_analysis()` call at line 162; feed results into
  `chart_kwargs` and `report_payload`.
- No new dependencies. Pure geometry + arithmetic on a list of ~100-500
  elevation points. The Fresnel integral uses the same `sqrt()`, `log10()`,
  `atan()` functions already available via `math` / `numpy`.

**Classification:** additive report/chart content with no change to the ITM
loss prediction → MINOR per AGENTS.md. Shipped in v3.4.0 alongside the other
diagnostic/polish features.

**Regression tests:**
- `test_diffraction_breakdown.py` — synthetic terrain profiles (single knife,
  double knife separated by 5 km, triple knife, flat terrain, single rounded
  obstacle); assert Deygout/Bullington/Epstein-Peterson loss matches
  hand-computed values from P.526 reference examples.
- `test_p526_knife_edge.py` — verify single-knife J(ν) against the ITU P.526
  Annex 1 tabulated values (ν = 0, 0.5, 1.0, 2.0, 3.0, 5.0).
- `test_p526_rounded_obstacle.py` — verify rounded-obstacle correction against
  the Dou-gherty & Maloney reference curves for ρ/λ = 10, 100.
- Golden-file P2P report tests must show the new obstruction breakdown section
  with per-obstacle loss values.

---

## Backlog — longer-horizon items

Items not assigned to a specific release. Sequenced by dependency and impact.

### Performance

#### Speed up coverage compute: compile the ITM core

**Note:** v2.0.0 (saalos replacement) already removes `_build_rx_ground_grid`
from `radio_coverage/engine.py`, eliminating an O(grid²) DEM sample pass that
ran before every advanced-mode coverage analysis. That win ships before this
item; the bottleneck addressed here is the per-pixel ITM loop, which remains.

Coverage generation time is dominated by the per-pixel ITM computation, not by
the QGIS plumbing. `radio_coverage/_executor.py` maps pixel chunks across a
`ProcessPoolExecutor`; each task samples a terrain line and runs the pure-Python
Longley–Rice port in `pyitm_ng/` (`compute_itm_p2p` →
`pyitm_ng/propagation.py`, `pyitm_ng/variability.py`, `pyitm_ng/terrain.py`). The interpreted
inner loop is the bottleneck; the surrounding multiprocessing, chunking
(`_dynamic_chunk_size`), and shared-memory grid are already efficient.

**Measured baseline (don't assume — this was profiled).** A microbenchmark of
`predict_p2p` on a representative 101-sample profile (CPython 3.12, best-of-N):
interpreted ≈ **76 µs/call**, mypyc-compiled with zero source changes ≈
**66 µs/call** — only **~1.15× (≈15%)**, *not* the 2–4× mypyc rule-of-thumb.
A `cProfile` breakdown shows why: the per-call time is dominated by functions
running **numpy on tiny (101-element) arrays** — `compute_delta_h` alone is
~23% of total time, plus `linear_least_squares_fit`, `find_horizons`,
`smooth_earth_diffraction`. mypyc removes interpreter/dispatch overhead from the
scalar arithmetic but **cannot speed up the numpy calls**, and on arrays this
small the numpy per-call overhead (array setup, scalar boxing) dominates the
actual math. So bare compilation of the code *as written* hits a ~15% ceiling,
and because per-pixel work also includes terrain sampling, antenna/clutter, and
multiprocessing/IPC, the whole-coverage gain is single-digit percent. The
compile itself was clean: all 7 modules built to `.so`, output bit-identical.

Three approaches below, ordered by ceiling. All behavior-preserving. In every case, keep a **pure-Python
fallback** so the plugin still loads where a compiled artifact isn't available
— the bundled-plugin install model can't assume a C toolchain on the user's
machine — and gate the bundling/packaging decision in `release.yml` accordingly.

**Option A — bind to the NTIA/itm C++ reference (fastest, most authoritative).** *(MINOR — new native build dependency, per-platform binary matrix, and golden-test re-baseline.)*
The bundled `pyitm_ng/` is a pure-Python port whose documented upstream is the NTIA
ITM C++ implementation (see `NOTICE.md`: NTIA/itm → tedaks/itm → tedaks/pyitm).
That reference exposes a clean `extern "C"` ABI — `ITM_P2P_TLS(h_tx, h_rx,
pfl[], climate, N_0, f__mhz, pol, epsilon, sigma, mdvar, time, location,
situation, &A__db, &warnings)` is exactly the per-pixel call NoWires makes — so
a **ctypes/cffi binding needs no pybind11**. License is clean: NTIA works are
US-Government public domain with an explicit worldwide derivative/redistribution
grant (already acknowledged in `NOTICE.md`), GPL-compatible. Native C++ sidesteps
the bottleneck found above — it does this math as scalar `double` loops with **no
numpy boundary** — so the ITM call itself runs far faster than either Python
path. The reference also ships its own validation vectors (`p2p.csv`, `area.csv`,
`pfls.csv`).

**Measured (Linux prototype, since removed).** A ctypes binding built from the
vendored NTIA source was benchmarked against the Python port:

- **ITM call alone: ~12×** (6.1 µs vs 74 µs/call), vs mypyc's ~1.15×.
- **End-to-end coverage compute: only ~3.1×.** ITM is just ~73% of per-pixel
  work (sampling, `build_pfl`, antenna, interpolation are the rest), so a 12× ITM
  gain collapses under Amdahl: `1 / (0.27 + 0.73/12.2) ≈ 3.0×`, matching the
  measured 3.10×. Total wall-clock is somewhat lower still after the
  multiprocessing/IPC overhead common to both backends.
- **Parity: bit-exact in 1194/1200 randomized cases.** The 6 divergences
  (≤ 1.66 dB) are confined to a 50 MHz / sub-km / few-sample edge regime and are
  the *port* deviating from the authoritative reference, not the binding — so
  adopting C++ would slightly *correct* the port there, but the reference-vector
  goldens would need re-baselining for those cases.
- **Next bottleneck:** once ITM is native, bilinear terrain sampling
  (`_bilinear.py`, ~16% of per-pixel time) dominates the remainder. Only the
  shared-profile-reuse lever below pushes past ~3×; the C++ ITM alone will not.

So the realistic payoff is **~3× compute** (less in wall-clock) for the full
per-platform native-binary matrix + maintenance cost — a measured trade-off, not
the headline 12×.

*Caveats:* the upstream header guards exports with `__declspec(dllexport)`
(Windows-only) — a cross-platform build needs an export-macro guard for
gcc/clang `.so`/`.dylib`. And shipping native code means a **per-platform/arch
prebuilt-binary matrix** in `release.yml` (or an opt-in download), heavier than
Option B. This adds a build dependency the project does not currently have.

**Option B — mypyc-compile the existing Python port as-is (lowest effort, ~15%).**
`pyitm_ng/` compiles cleanly with zero source changes (verified: all 7 modules → `.so`,
bit-identical output), keeps one implementation (no FFI, no second language), and
`mypyc` is already in the toolchain. But the **measured gain is only ~1.15×**
(see baseline above) because the numpy-on-small-arrays hot spots are untouched,
and it still needs per-platform, per-Python-version compiled wheels (mypyc output
is tied to the CPython ABI — narrower than Option A's version-independent C ABI).
Low effort, low ceiling — worth it only if a clean ~15% with a trivial build step
is judged sufficient.

**Option C — de-numpy the hot spots, then mypyc-compile (higher ceiling, no FFI).**
The reason Option B caps at ~15% is numpy overhead on 101-element arrays. Rewrite
the small-array hot functions — `compute_delta_h` (`pyitm_ng/terrain.py:73`, ~23% of
per-call time), `linear_least_squares_fit` (`pyitm_ng/variability.py:83`),
`find_horizons`, `smooth_earth_diffraction` — as **pure scalar Python loops** over
the profile (no `np.sum`/`np.dot`/`np.std` on tiny arrays). Interpreted, that may
be a wash or slightly slower; **compiled with mypyc it is the sweet spot** — a
scalar C loop beats numpy's per-call overhead at this size, plausibly reaching the
2–4× range without leaving Python or taking on a native-binary matrix. This is a
real refactor of numeric code, so the bit-stability gate below is mandatory and
the risk is higher than Option B. Best value-to-risk if the benchmark (below)
confirms the ITM loop dominates whole-coverage wall-clock.

**Hard correctness gate (all options):** numeric output must stay bit-stable.
`tests/test_itm_reference_vectors.py` + `tests/test_itm_reference_smoke.py` are
the gate — most critical for Option C, where numeric code is actually rewritten
(not just recompiled). Note a subtlety for Option A: C++ floating-point (libm, FMA, compiler
flags) may differ from the Python port in the last bits, so validate the binding
against the NTIA reference CSVs and decide an explicit tolerance — the C++ lib is
the *more* authoritative reference, so any divergence is the port's, not the
lib's.

**Secondary levers (separate, larger efforts):**

- **Worker/chunk tuning** — `NOWIRES_MAX_WORKERS` and `_dynamic_chunk_size` are
  already reasonable; profile before touching.
- **Shared terrain-profile reuse** — adjacent pixels resample overlapping DEM
  lines from the same TX; a per-run profile cache could cut redundant sampling,
  but it is a real design change with its own correctness surface. Scope
  separately.

**Sequencing:** benchmark first. `benchmarks/` and
`tests/test_coverage_engine_perf.py` already exist — capture a baseline
coverage-run profile to confirm the ITM loop is the dominant cost before
investing in the compile/packaging work, then re-measure to quantify the gain.

**Classification:** Option B and C produce zero-behavior-change optimizations →
PATCH (per AGENTS.md). Option A is **MINOR** because it adds a native build
dependency, a per-platform/arch binary matrix in `release.yml`, and re-baselines
the 6 divergent golden-test edge cases against the C++ reference — this is
additive packaging and test-surface work, not a pure optimization.

**Regression tests (per option):**
- All options: `test_itm_reference_vectors.py` and `test_itm_reference_smoke.py`
  must pass (Option A: re-baseline 6 divergent cases; Option B/C: byte-identical).
- Option A: add `test_itm_ctypes_binding.py` — verify ctypes binding loads,
  verify parity with Python port within tolerance (≤ 1.66 dB for the 6 known
  edge cases, exact for the rest).
- Option C: add `test_itm_scalar_hotspots.py` — compare de-numpified functions
  against numpy originals element-by-element on representative profiles.

#### P.1812 and P.452 propagation models

- **ITU-R P.1812 as an alternative point-to-area model** — a second propagation
  engine lets users cross-check ITM against the modern European
  terrestrial/broadcast model (30 MHz – 6 GHz, location-percentage based, widely
  used for DTT planning). Would live beside `pyitm_ng/` as an isolated
  pure-computation package (same `import-linter` "no qgis" contract as `pyitm_ng/`)
  and be selectable per algorithm. **Heavy:** P.1812 pulls in P.526 diffraction,
  clutter handling, and troposcatter — a substantial implementation effort.
  MINOR, but scope a full spec before committing.

- **ITU-R P.452 interference / coordination contours** — the other half of
  network planning: carrier-to-interference C/(I+N) between a victim and one or
  more interferers, and coordination contours for spectrum sharing. High value
  for shared-spectrum and licensing work, but P.452 is a large model in its own
  right. Treat as a separate epic after P.1812 establishes the multi-model
  pattern. New algorithm + model → MINOR.

**Regression tests:** each new model gets its own reference-vector test suite
mirroring `test_itm_reference_vectors.py`. P.1812: `test_p1812_reference_vectors.py`.
P.452: `test_p452_reference_vectors.py`.

### Features (MINOR — unscheduled)

#### Equipment presets (radio library)

Antenna presets exist (`ANTENNA_PRESETS`), but link-budget parameters —
frequency, TX power, RX sensitivity, cable loss — are entered raw every run. Add
a small JSON-backed library of named radio profiles
(e.g. "RF-7800V — 47 MHz, 10 W, −116 dBm") that populate those fields, editable
via a dialog (mirror the `antenna_pattern_preview.py` dialog lifecycle). Ship a
default library, allow user additions. Mirrors pro-tool equipment libraries and
cuts repetitive, error-prone entry; pairs with the portability theme. New
functionality + likely new parameters → MINOR.

**Regression tests:**
- `test_equipment_presets_load.py` — load default library; assert all presets have
  required fields; assert frequency/power/sensitivity values are valid.
- `test_equipment_presets_dialog.py` — `qgis_integration`-marked; verify dialog
  lifecycle (open, select, apply, close) without leaks.

#### Organize the plugin menu / add a NoWires dock panel

`nowires.py` adds eight flat entries to the Plugins menu (P2P, Coverage,
Batch, Comparison, Opacity, 3D, Pattern Preview, Clear Cache). Two options,
escalating:

1. **Submenu grouping** *(small, PATCH on its own)*: split into **Analysis ▸**
   (P2P/Coverage/Comparison/Batch), **Visualize ▸**
   (Opacity/Legend/3D/Pattern Preview), **Tools ▸** (Clear Cache). Pure menu
   wiring in `initGui`; declutters the Plugins menu.
2. **Dockable NoWires panel** *(MINOR)*: consolidate the visualize/tools actions
   into one `QgsDockWidget` so the post-run controls live next to the layers
   they act on, instead of being hunted in the Plugins menu. Adds custom-Qt
   surface (manual UI test before tagging); keep the menu actions too for
   discoverability.

Start with option 1 (cheap win); option 2 only if the panel earns its
maintenance cost.

**Regression tests (option 1):** `test_menu_subgroups.py` — assert each
algorithm's action is registered under the correct submenu (Analysis /
Visualize / Tools). **Regression tests (option 2):** `qgis_integration`-marked
test for dock widget lifecycle.

#### Live AOI / coverage-footprint preview on the canvas

Today the user types a TX point + radius and learns the actual area only *after*
the run (and the DEM download). Every professional tool shows the footprint as
it is set. Draw a **rubber-band preview** — a circle/extent on the map canvas
that updates as the TX point and radius change — so users see what they are
about to compute before committing. This pairs with the pre-run AOI/tile-size
summary (v1.7.1) and is the single biggest change to the plugin's feel.

This is the legitimate case for a **custom Processing parameter widget** (via
`createCustomParametersWidget` / a parameter widget wrapper) — the one thing the
plugin deliberately avoids today, since all current dialogs are framework-
generated — or a lightweight pre-run map tool launched from the menu. Higher
effort and it adds custom-Qt surface that CI can't validate
(`test_qt_widgets.py` is in the excluded `qgis_integration` set), so it needs a
manual QGIS UI test before tagging. New interactive UI → MINOR.

**Regression tests:** `test_aoi_preview_geometry.py` — unit test for the preview
geometry calculation (radius → canvas extent with CRS reprojection); the
custom-Qt widget itself must be manually tested in QGIS (not CI-validateable).
