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

## Shipped

Released versions and their details are recorded in [CHANGELOG.md](CHANGELOG.md).
High-level summary only:

- **v3.1.0** (MAJOR, 2026-12-13) — rebased the bundled ITM onto upstream pyitm-ng 0.3.0 (C++ fidelity, `B_0` clamp fix) and renamed `itm/` → `pyitm_ng/`.
- **v3.0.2** (PATCH, 2026-12-13) — expanded Ruff rule set; mechanical lint fixes repo-wide.
- **v3.0.1** (PATCH, 2026-06-02) — Windows multiprocessing auto-enable, named layer-tree groups, report pointers, message-bar summaries, dialog geometry persistence, per-algorithm help and icons.
- **v3.0.0** (MAJOR, 2026-06-01) — removed the GPL-derived Contour feature and DEM download core; relicensed to MIT.
- **v2.0.0** (MAJOR, 2026-05-31) — replaced the saalos vegetation model with ITU-R P.833-9 §2.1; K-factor preset now sets N0.
- **v1.7.1** (PATCH, 2026-05-30) — K-factor threading into ITM diffraction, `context.project()` post-processing fixes, fail-fast input validation.

---

## v3.1.1 — PATCH: audit remediation

Source: full read-only audit of v3.1.0 on 2026-12-15. All items are PATCH-level
unless explicitly marked. Grouped per the AGENTS.md release shape: security →
resource leaks and lifecycle → correctness → robustness → test/CI/release →
documentation. **Plan:** ship this PATCH before v3.2.0 feature work. Suggested
PR sequence: (1) security and data integrity, (2) lifecycle and cache safety,
(3) correctness, (4) robustness, (5) test/CI/release, (6) docs/scripts. Keep
each PR focused and carry the specified regression test. Items marked
“confirm first” were source-verified but not runtime-confirmed; decide the
policy or reproduce before changing observable results.

### Security and data integrity

#### Harden the per-user DEM/WorldCover cache

`get_temp_dir()`, `_ensure_dir()`, and `safe_create_dir()` trust the predictable
`<tmp>/NoWires-<user>` path. On a shared Linux `/tmp`, a pre-created
symlink/directory can survive the failed cleanup and become the cache; `.tmp`
and `.sha256` writes follow symlinks. The default temp paths on macOS and
Windows are generally per-user. Scope: local multi-user Linux, not
network-reachable.

- Validate owner/mode on any existing cache path. If unsafe, fall back to a
  fresh private directory; prefer QGIS's per-user cache location.
- Create temporary and sidecar files with `O_CREAT|O_EXCL|O_NOFOLLOW`; never
  reuse an existing attacker-plantable `.tmp`.
- Do not treat a sidecar checksum as trust when the cache directory itself is
  not trusted.

**Regression tests:**
- `test_temp_cache_ownership.py` — non-current-uid directory, and the
  symlink-to-directory case where `unlink` raises `PermissionError`; assert the
  unsafe path is never returned.
- `test_tile_tmp_symlink.py` — pre-create `*.tif.tmp` as a symlink; assert its
  target is untouched and the download fails safely.

#### Stop derived Fresnel line output from overwriting undeclared files

`fresnel_lines_path` is derived as `<fresnel_poly_stem>_lines<ext>`, is not a
declared QGIS output, and `write_fresnel_zone` removes any existing path.
`remove_existing_ogr_dataset` also falls back to deleting shapefile sidecars
and the path itself on a `RuntimeError`, even for non-shapefile outputs.

- Write the derived line layer under a unique temporary name, or declare it as
  an explicit output. Restrict destructive deletion to the matching OGR driver
  and path; fail or rename on unexpected existing files.

**Regression tests:**
- `test_p2p_fresnel_lines_no_clobber.py` — pre-create `<stem>_lines.shp`,
  `.dbf`, `.prj` and a sibling shapefile; assert they are untouched or the
  operation refuses explicitly.

### Resource leaks and lifecycle

#### Fix QGIS layer-tree grouping and coverage layer-ID tracking

Confirm first in a QGIS 4 integration test: the task lifecycle runs algorithm
`postProcess` before destination layers are loaded and before layer
post-processors run. Current code therefore creates empty layer groups, reads
P2P post-processor IDs before they are assigned, and stores the ID of a
throw-away validation `QgsRasterLayer` as `last_coverage_layer_id`; the real
auto-loaded layer gets a new ID. Coverage also calls
`QgsProject.writeEntry` from its `ALLOW_THREADING` worker code.

- Move layer-ID capture and grouping into the layer post-processor or a queued
  main-thread callback after the layers exist.
- In `_on_coverage_loaded`, write the actual loaded coverage layer's ID; remove
  the throw-away ID write. Move project metadata writes out of the worker; audit
  the project-file-name read in `_project_or_temp_dir` and, if necessary,
  restructure output-path selection so it does not touch `QgsProject` from the
  worker.
- Fix P2P's use of `_DestinationPostProcessor.layer_id` likewise.

**Regression tests:**
- `test_layer_tree_grouping.py` (`qgis_integration`) — run Coverage and P2P
  through `QgsProcessingContext`; assert every loaded output is a child of the
  expected action group.
- `test_coverage_layer_identity.py` (`qgis_integration`) — after a run, resolve
  `last_coverage_layer_id` to an existing layer and to the newest of two runs;
  assert 3D resolution returns that layer.
- `test_project_writes_on_main_thread.py` — assert project metadata writes do
  not occur from the coverage worker path.

#### Fix hidden dialog leaks and stale close handlers

Opacity and pattern-preview dialogs are only hidden on close (`close()` without
`WA_DeleteOnClose`), so repeated opens accumulate hidden children. The
`destroyed` lambdas unconditionally null the current reference; whether an old
dialog can fire after a replacement is confirmed first with a Qt test.

- Use `WA_DeleteOnClose`/`deleteLater()`, guard `destroyed` callbacks by
  identity, and close/delete dialogs on unload.

**Regression tests:**
- `test_dialog_lifecycle.py` — open/close each dialog twice; assert only one
  live dialog remains and no hidden child accumulates.

#### Make Clear DEM Cache safe and complete

The clear action removes cache files without checking whether a project layer is
using them. It also misses WorldCover merge directories created at
`<cache>/worldcover/nowires_worldcover_*`, because the cache scanner only
inspects the top-level directory and the two worldcover file patterns.

- Skip entries referenced by any project layer's source, report skipped in-use
  entries, and add a nested/recursive pattern for WorldCover merge directories.
- Test on both POSIX (unlink) and Windows (open-file refusal) paths.

**Regression tests:**
- `test_cache_in_use_skip.py` — create a `QgsRasterLayer` on a cache file, call
  `clear_dem_cache`, and assert the file and layer remain.
- `test_worldcover_merge_cache_entries.py` — create a nested merge directory and
  assert it is reported and cleared.

### Correctness and model semantics

#### Align advanced clutter frequency handling with documented validity

- ITU-R P.2108-1 §3.1 is valid 0.03–3 GHz, and the repo dispatch table says
  suburban/urban use it below 0.5 GHz. The code instead skips §3.1 below
  0.5 GHz and returns 0 dB. It also clamps rural §3.1 above 3 GHz and returns a
  nonzero loss, while the table says 0 dB.
- Decide and document one policy for rural `>3 GHz`; preferred minimal fix is
  to follow the table (suburban/urban `<0.5 GHz` uses §3.1; rural `>3 GHz`
  returns 0). If clamping is intentional, update the table and tests instead.
- For P.833, clamp/warn outside the 105.9–2117.5 MHz St. Petersburg validity
  range in this PATCH; a high-frequency fit, if wanted later, is a separate
  MINOR feature.
- Update the existing low-band test that currently asserts 0 dB.

**Regression tests:**
- `test_clutter_advanced_dispatch.py` — at 400 MHz, suburban/urban height-gain
  matches the scalar helper; at 10 GHz, rural loss follows the chosen policy.
- `test_clutter_p833_validity.py` — 20 MHz and 10 GHz produce the documented
  clamp/warning behavior (or the chosen fit).

#### Fix antimeridian coverage export and summary

`coverage_bounds()` returns wrapped west/east with `west > east`.
`summarize_coverage_grid()` computes a negative longitude step and sweeps the
long way around; `write_geotiff()` writes a negative x pixel width and an
approximately 359°-wide raster. A direct 192×192 probe at TX lon 179.9 and
50 km radius produced max summary distance of 19,911 km.

- Keep bounds unwrapped (`east += 360` when `east < west`) for summary cell
  centers and the GeoTIFF geotransform; normalize only at presentation
  boundaries. If output must be split at ±180, write two rasters or a
  documented dateline-aware product.

**Regression tests:**
- `test_coverage_antimeridian_output.py` — synthetic all-valid grid; assert
  max distance is bounded by radius plus one cell and x pixel width is positive
  with an east edge near 180.8°.

#### Fix batch feature-height fallback

`_features_to_points` is called with hardcoded defaults (10 m RX / 30 m TX) and
always writes a concrete height; `_compute_single_link` only falls back to
`params.tx_h`/`params.rx_h` when `height` is `None`. Layers without a `height`
attribute therefore ignore the user's configured TX/RX heights.

- Pass `None` (or the configured heights) as the extraction default so the
  existing parameter fallback is reachable.

**Regression tests:**
- `test_batch_feature_height_fallback.py` — layer without `height`, non-default
  TX/RX heights; assert extracted points use `None`/configured values.

#### Fix Coverage Comparison parameter extraction and clutter inputs

- `collect_panel_params` reads `STREET_WIDTH_M`, but the real registered keys
  are `PANEL_A_STREET_WIDTH`/`PANEL_B_STREET_WIDTH`. QGIS treats a missing
  definition as zero, which makes advanced P.2108 height-gain divide by zero on
  the scalar path; the existing test repeats the wrong key.
- When either panel enables clutter, Comparison always downloads and shares a
  WorldCover grid, silently ignoring per-panel `CLUTTER_RASTER` inputs and
  forcing a network dependency.

- Read `STREET_WIDTH`; add the missing clutter/BEL keys to `_PANEL_KEYS` if
  class attributes are expected. Decide whether per-panel rasters should be
  honored or removed/disabled from the UI; do not silently override them.
  Honoring the existing parameters is the preferred PATCH change; removing a
  public parameter would be a breaking/MAJOR decision.

**Regression tests:**
- `test_comparison_parameter_name_contract.py` — every key read by
  `collect_panel_params` exists in the algorithm's real `parameterDefinitions()`.
- `test_comparison_manual_clutter_raster.py` — set a local raster and advanced
  clutter; assert the raster is used and `ensure_clutter_grid_for_area` is not
  called.

#### Evaluate geodesic terrain-path sampling

Terrain profiles, profile/Fresnel output coordinates, and coverage pixel paths
interpolate lat/lon linearly while distances use great-circle haversine. A
555 km link at 60°N is sampled around 10.5 km off the true great-circle ground
track.

- Confirm first whether linear sampling is an accepted approximation; if not,
  sample great-circle positions and assign cumulative geodesic distances.
  Measure the added coverage/profile cost.

**Regression tests:**
- `test_terrain_profile_great_circle.py` — same-latitude endpoints at 60°N,
  10° longitude apart; assert the sampled midpoint latitude matches the
  great-circle midpoint (~60.094°N).

#### Use effective-earth elevation angle for vertical antenna gain

Vertical gain currently uses `atan2(height difference, distance)` and ignores
the effective-earth curvature term used by the Fresnel/ITM geometry. The missing
angle is ~0.17° at 50 km and ~1.69° at 500 km, which matters for narrow vertical
beams.

- Confirm whether the current simplification is acceptable before changing
  numeric results. If not, use the same effective-earth angle formula in TX/RX
  gain evaluation for P2P, Batch, and Coverage.
- Validate against a flat equal-height long-link test.

**Regression tests:**
- `test_antenna_vertical_gain_curvature.py` — flat equal-height long link
  produces the expected nonzero opposite TX/RX elevation angles.

#### Correct coverage run-summary values

The message-bar summary reads `pct_above_sensitivity`, `tiles`, and
`elapsed_s` from `summarize_coverage_grid()`, which returns none of those; every
run reports 0% above sensitivity and `?` tiles. Use
`report_payload["results"]["pct_above_sensitivity"]` and either implement or
remove the tile/elapsed fields.

**Regression tests:**
- `test_coverage_run_summary.py` — generated `_run_summary["text"]` matches the
  report payload percentage for a synthetic partially-covered grid.

### Robustness

#### Make cancellation clean in P2P, Coverage, and Comparison

P2P has no `feedback.isCanceled()` checks and continues through ITM/output
writing after a canceled DEM download. Coverage returns `None` for both
cancellation and “no valid pixels”, then raises a cancellation exception; a
no-pixels result is mislabeled and cancellation is reported as an error.
Comparison does the same for panels.

- Thread cancellation checks through P2P at major stages; distinguish
  cancellation from no-result in Coverage; return `{}` on cancel in all
  algorithms. Cancel during tile download should abort rather than clip/merge
  partial tiles.

**Regression tests:**
- `test_p2p_cancel_no_outputs.py` — feedback becomes canceled after N polls;
  assert no output files are written.
- `test_coverage_cancel_returns_empty.py` — cancellation returns `{}` without
  raising; no-pixels path produces its own feedback message.

#### Fix the `tile_merge` ComputeStatistics timeout

The timeout is raised inside `future.result`, but leaving the
`with ThreadPoolExecutor(...)` block calls `shutdown(wait=True)`, so the
30-second guard waits for the stuck GDAL call anyway.

- Use a non-waiting shutdown/cancel path or GDAL progress callbacks.

**Regression tests:**
- `test_tile_merge_stats_timeout.py` — make `ComputeStatistics` sleep longer
  than the timeout; assert `clip_and_merge_tiles` returns within a bounded
  time rather than waiting for the thread.

#### Reject non-finite antenna-pattern values and handle UTF-8 BOM

`float()` accepts `nan`/`inf`, which propagate through gain into NaN results;
opening with `utf-8` (not `utf-8-sig`) can drop the first numeric row of an
Excel-exported CSV.

- Require finite angles/gains and at least two numeric rows; open with
  `utf-8-sig`.

**Regression tests:**
- `test_antenna_pattern_nonfinite.py` — NaN/Inf rows raise or are explicitly
  skipped with a warning.
- `test_antenna_pattern_bom.py` — BOM-prefixed CSV preserves its first row.

#### Enforce per-tile download budget and validate Retry-After

The wall-clock budget is checked only between attempts, not inside the read
loop; a slow trickle can exceed it indefinitely. A huge/negative/infinite
`Retry-After` can sleep unbounded or raise outside the retry handler.

- Check the deadline in the streaming loop; clamp/validate `Retry-After` to the
  remaining budget and handle malformed values with bounded backoff.

**Regression tests:**
- `test_tile_download_budget.py` — fake response crossing the budget aborts
  and removes the temporary file.
- `test_retry_after_validation.py` — `-1`, `inf`, and a huge value do not raise
  or sleep unbounded.

#### Keep progress monotonic

Coverage starts at 20 and inner execution reports 0–80; Comparison sets 10
before Panel A, lets it reach 80, then sets 45 before Panel B.

- Map inner progress into each stage's allocated range and assert monotonic
  updates.

**Regression tests:**
- `test_progress_monotonic.py` — fake feedback records `setProgress`; assert
  non-decreasing values for Coverage and Comparison.

### Tests, CI, and release engineering

#### Close the QGIS/GDAL and Windows test gaps

- Mark the QGIS-dependent tests in `test_batch_params.py` and
  `test_comparison_add_params.py` with `qgis_integration`, and the GDAL-only
  geometry tests in `test_tile_download_base_extended.py` with
  `gdal_integration`; or run the full unit suite inside the QGIS container.
  Otherwise those tests skip in the unit job and are never selected by the
  marker-based integration job.
- Replace `test_coverage_pool_extended.py`'s environment-dependent
  `should_use_multiprocessing(os_name="nt") is False` assertion and the stale
  source-grep Windows tests with behavioral tests that monkeypatch interpreter
  discovery. Add a Windows unit-test job.

**Regression tests:**
- `test_ci_gate_markers.py` — meta-test fails if QGIS/GDAL-gated tests are
  skipped in both jobs.
- Parametrized Windows multiprocessing tests for helper-found/helper-absent.

#### Gate manual releases on the requested tag

On `workflow_dispatch`, the reusable `tests.yml`/`integration.yml` calls run at
the caller ref (normally `main`), while the release job checks out `inputs.tag`.
Add a `ref` input to the reusable workflows and pass the resolved tag, or drop
`workflow_dispatch` and rely on tag pushes; alternatively fail unless the tested
SHA equals the tag SHA.

**Regression test:** workflow-lint/CI test that a dispatched tag differing from
the branch commit causes tests/integration to check out the tag.

#### Resolve the versioning, changelog, and SemVer contradictions

- Choose one model: either require `[Unreleased]` entries per PR and determine
  the metadata bump at release time, or make bumpversion/cut-release steps
  explicit and keep `[Unreleased]` present. Update CONTRIBUTING/AGENTS and
  `pyproject.toml` bumpversion replacement accordingly.
- The `itm/` → `pyitm_ng/` rename is labeled BREAKING but shipped in 3.1.0.
  If 3.1.0 is public, add a deprecated `NoWires.itm` compatibility shim in this
  PATCH; otherwise plan the next breaking release as 4.0.0 rather than a minor.
  Reconcile the Shipped summary's `v3.1.0 (MAJOR, ...)` label with the actual
  version number as part of the same policy decision.

**Regression tests:**
- `test_itm_import_shim.py` — `from NoWires.itm import ...` works and emits the
  deprecation warning.
- CI dry-run of the documented contributor sequence; bumpversion dry-run
  asserting `[Unreleased]` remains.

#### Fix the version-check label re-fetch endpoint

`version-check.yml` calls `/pulls/{n}/labels`; GitHub's documented label endpoint
is `/issues/{n}/labels`. Confirm this against the GitHub REST docs, then switch
endpoints, grant the needed read permission, and add `labeled`/`unlabeled` PR
trigger types. The failure is currently hidden by `2>/dev/null || echo`, so
late-applied labels do not affect reruns.

**Regression test:** mocked API/workflow test asserting the current labels are
read and the gate responds to label changes.

### Documentation and scripts

#### Clarify the N0-decouple semantics

The UI label and user guide say the k preset affects “Fresnel display only”
when decoupled, but k is still forwarded to ITM. The changelog describes
decoupling as keeping N0 independent, not making k display-only.

- Decide which is correct. If k still belongs in ITM, fix the label and both
  docs; if display-only is intended, change propagation and document the
  behavior change.

**Regression tests:**
- `test_decouple_n0_contract.py` — locks either unchanged ITM loss for
  decoupled k values or the documented display-only behavior.

#### Bring `Technical_Documentation.md` module paths current

The shipped technical reference still lists `coverage/engine.py`,
`coverage/compute.py`, `coverage/pool.py`, and `coverage_pool`, but the package
is `radio_coverage/`. Replace the old paths and add a documentation-link check.

**Regression test:**
- `test_docs_module_paths.py` — assert referenced plugin module paths exist.

#### Fix or retire `scripts/export_project.py`

The script claims portable relative paths but adds an absolute raster path and
writes the `.qgz` without setting relative-path storage. Copy the raster before
layer creation and set `Paths/Absolute=False`, or remove the legacy script in
favor of the v3.4.0 Export Portable Project feature.

**Regression test:**
- `test_export_project_relative_paths.py` — open the generated `.qgz` and
  assert the raster source is relative and portable; reuse the planned test
  from v3.4.0.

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
