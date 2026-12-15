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

- **v3.1.0** (MINOR, 2026-12-15) — rebased the bundled ITM onto upstream pyitm-ng 0.3.0 (C++ fidelity, `B_0` clamp fix) and renamed `itm/` → `pyitm_ng/`; a deprecated `NoWires.itm` compatibility shim preserves the old import path.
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

## v3.2.0 — MINOR: foundations

New public functionality (MINOR per SemVer 2.0.0 §7). These items cannot ship
under a PATCH version because they add new processing parameters or change
public function signatures. This release is the foundation for v3.3.0–v3.5.0:
the remaining high-arity migrations, proxy authentication, and a versioned
report contract. Small PATCH-level documentation, release-engineering, and CI
work is bundled here per the AGENTS.md release shape.

Items from this section onward carry **Status**, **Depends on**, and **Scope**
lines. The v3.1.1 section above is unchanged.

### Features

#### Migrate the remaining high-arity functions to dataclass parameters

**Classification:** MINOR · **Status:** planned · **Depends on:** none · **Scope:** one PR per function

**Priority: ship early in this release.** This migration is a prerequisite for
the `run_p2p_analysis` and `compute_coverage` decompositions in v3.3.0 — long
argument lists block meaningful slicing. It also stands alone as a robustness
win (call-site fragility). The dataclass infrastructure already exists
(`radio_coverage/analysis_params.py`, `p2p/analysis_params.py`).

Earlier phases of this migration have already landed:
`build_coverage_report_payload_for_grid` (`radio_coverage/reporting.py`) now
takes `(grids: CoverageGrids, params: CoverageAnalysisParams, …)` — about 5
arguments down from 34 — and `_write_p2p_output_layers`
(`p2p/outputs_internal.py`) already accepts a `P2PAnalysisParams` object.
Three entries remain:

- **`show_profile_chart` (`p2p/chart.py`) and `compute_itm_p2p`
  (`radio_coverage/compute.py`) — 19 arguments each.** Most parameters already
  live in `P2PAnalysisParams`. Pass the params object plus function-specific
  outputs (file paths, computed arrays).
- **`compute_coverage` (`radio_coverage/engine.py`) — 44 parameters.** Extend
  `CoverageAnalysisParams` with the fields it does not carry yet (for example
  `profile_step_m`, `max_profile_pts`, `feedback`, the clutter context and the
  Tx-clutter input), or pass a small context bundle alongside it; update the
  callers in `algorithm/coverage.py` and `comparison/panel.py`. The v3.3.0
  coverage decomposition depends on this migration; it is not covered by the
  two 19-argument functions.

Migrate one function at a time; each migration is mechanical and
behavior-preserving. Update callers, then run the existing test suite (including
the golden-file tests) — no new behavior tests are needed since behavior does
not change. If the pre-flight grep finds external importers, add a compatibility
note or shim.

**Classification:** public signature changes → MINOR per AGENTS.md. One PR per
function; feature PR per AGENTS.md release shape.

Pre-flight: run `grep -r "from NoWires" -- ..` outside the plugin tree per
AGENTS.md; any external importer confirms the MINOR bump.

#### Proxy auth wired into all algorithms

**Classification:** MINOR · **Status:** planned · **Depends on:** none · **Scope:** one PR

`setup_proxy_opener` was previously called only from the now-removed
`algorithm/contour.py` (v3.0.0). After contour removal, Coverage, P2P, Batch,
and Comparison invoke `ensure_dem_for_area` and
`ensure_clutter_grid_for_area` without any proxy, so users behind authenticated
proxies cannot run those four algorithms. Add
`QgsProcessingParameterAuthConfig` to each, thread `proxy_opener` through
`ensure_dem_for_area` (already supported) and through
`ensure_worldcover_for_area` → `download_worldcover_tiles` (parameter needs
adding). The auth configuration must remain optional so existing models and
runs without a proxy stay valid.

Adds new processing parameters → MINOR. One PR.

**Regression tests:**
- `test_proxy_auth_all_algorithms.py` — for each algorithm class (P2P, Coverage,
  Batch, Comparison), assert that `QgsProcessingParameterAuthConfig` is
  present in the parameter list and that a blank auth configuration is valid.
- `test_proxy_auth_threading.py` — assert `proxy_opener` is passed through to
  `ensure_dem_for_area` and `ensure_worldcover_for_area` in all four
  algorithms. Mock the download functions and verify the opener is used.

#### Version the JSON report contract

**Classification:** MINOR · **Status:** planned · **Depends on:** none · **Scope:** one PR

JSON reports are already machine-readable run records: P2P and coverage
payloads carry `report_type`, `generated_by`, `inputs`, `results`, `status` and
`attribution` (see `report/payloads.py` and `radio_coverage/reporting.py`), and
`batch/writer.py` writes a `batch_p2p` JSON payload. Add a top-level
`schema_version` integer next to `report_type`/`generated_by` for every JSON
report payload, and document the contract in `Technical_Documentation.md`:
additive keys are backward-compatible within a schema version; renames,
removals and semantic changes bump the version and get a CHANGELOG note. Apply
it to the P2P, coverage (including the empty-coverage payload) and batch
builders. CSV and HTML are human formats and stay unversioned.

**Regression tests:**
- `test_report_schema_version.py` — every JSON report type carries the field.
- `test_report_json_contract.py` — lock the required top-level keys and types;
  update existing golden JSON expectations.

This must land before the v3.3.0 layer-metadata/replay work and the v3.4.0
P.530 report changes.

### Cleanups, documentation, and release engineering (PATCH — bundled in this MINOR release)

#### Correct availability and algorithm documentation

**Classification:** PATCH · **Status:** planned · **Depends on:** none · **Scope:** one docs PR; merge as soon as ready

`USERS-GUIDE.md` documents `availability_method: formal_p530` as a "formal
availability path", but `reliability.py` emits `heuristic_availability` or
`fallback_margin` and explicitly disclaims ITU-R P.530. Correct the label and
state plainly that availability is heuristic until v3.4.0 lands; the README
already says this, so align all docs.

Also finish the user-facing reference:
- Complete the Batch P2P and Coverage Comparison input/output/report sections.
  Coverage Comparison currently exposes only the HTML report even though the
  guide lists CSV and JSON — decide whether to add those formats later or
  correct the guide now; do not leave the contradiction.
- Add a report-field reference (P2P/coverage/batch fields, `schema_version`)
  and a model-validity/limitations appendix.
- Extend the documentation-link check added in v3.1.1
  (`test_docs_module_paths.py`) with availability-label and report-key
  consistency checks (`test_users_guide_availability_labels.py` if separate).

**Regression tests:** the docs consistency tests above; no runtime behavior
change.

#### Complete plugin metadata and release infrastructure

**Classification:** PATCH · **Status:** planned · **Depends on:** none · **Scope:** one PR

Add the metadata `homepage`, `repository`, and `tracker` fields expected for
distribution (and `discussion` if used); `metadata.txt` currently lacks them.
Stop maintaining the long hand-written `changelog=` block — it duplicates about
270 lines of history and has drifted from `CHANGELOG.md`; generate or trim it
from CHANGELOG in the release workflow and add a consistency check.

Prepare the QGIS Plugin Repository publication for the first release after
v3.1.1 (target v3.2.0): add a submission/release checklist step, confirm the
plugin name is available, and add `.github` issue/PR templates — the bug-report
template mirrors the USERS-GUIDE Support Checklist, and the PR template carries
the manual QGIS UI-test checkbox required by AGENTS.md.

**Regression tests:** `test_metadata_required_fields.py`,
`test_metadata_changelog_matches_changelog.py` (or the equivalent release
script check); workflow lint for the changed workflows.

#### Add roadmap and documentation hygiene checks

**Classification:** PATCH · **Status:** planned · **Depends on:** none · **Scope:** one PR

Add `test_roadmap_hygiene.py` so the drift fixed in this revision cannot return:
- every roadmap item after v3.1.1 declares its classification and regression
  test specification;
- referenced repository paths exist;
- banned stale references (a nonexistent HTML-writer path, or notes about functions removed in v2.0.0)
  are absent — keep a temporary allowlist only for in-flight v3.1.1 text.

Continue the convention adopted above: cite symbols, not line numbers, in
roadmap prose; line references rot as code moves.

**Regression tests:** the new hygiene test and the extended docs checks above.

#### Warn when outputs are written to the machine-local temporary directory

**Classification:** PATCH · **Status:** planned · **Depends on:** none · **Scope:** one PR

When an algorithm runs against an unsaved project, `_project_or_temp_dir`
(`algorithm/_project_paths.py`) falls back to the machine-local temporary
directory silently. Push a clear `feedback.pushWarning` that outputs will not be
portable until the project is saved; `_project_or_temp_dir` already detects the
empty `context.project().fileName()` case. This is the guardrail formerly
bundled with the Export Portable Project item (v3.5.0); it pairs with setting
`Paths/Absolute=False` on project write.

**Regression test:** `test_unsaved_project_warning.py` — mock a
`QgsProcessingContext` with an empty filename; assert `feedback.pushWarning`
was called.

#### Add a tracked performance gate for the ITM microbenchmark

**Classification:** PATCH · **Status:** planned · **Depends on:** none · **Scope:** one CI PR

`benchmark.yml` diffs benchmark output against main but never fails, while the
ITM compile options below are justified by measured speedups. Make the
deterministic `benchmarks/p2p_runtime.py` (no GDAL) a tracked gate using
median-of-N and a variance-tolerant threshold against the latest main baseline
(document the percentage), and record `coverage_runtime` results from the QGIS
container on a schedule/release. Define the acceptance threshold and measurement
protocol together with the compile spike.

**Regression tests:** the benchmark harness/workflow check comparing medians;
start warning-only until the threshold is stable.

---

## v3.3.0 — MINOR: decompositions and usability

Decompositions (pure refactor → PATCH) bundled with the usability features
(MINOR). The decompositions depend on the v3.2.0 dataclass migration landing
first. ITU-R P.530 moved to v3.4.0 to give it its own release.

### Cleanups (PATCH — bundled in this release)

#### Decompose `run_p2p_analysis` into pipeline stages

**Classification:** PATCH · **Status:** planned · **Depends on:** v3.2.0 dataclass migration · **Scope:** one PR

`run_p2p_analysis()` in `p2p/compute.py` is a long straight-line function that
mixes nine distinct stages. It combines high churn with high complexity; it
does not need cleverness — just slicing.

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

**Classification:** PATCH · **Status:** planned · **Depends on:** v3.2.0 dataclass migration (including `compute_coverage`) · **Scope:** one PR

`compute_coverage()` in `radio_coverage/engine.py` orchestrates five distinct
stages in one function body and mirrors the same shape as `run_p2p_analysis()` —
different domain, identical structural problem. It takes the 44 parameters
migrated to `CoverageAnalysisParams` in v3.2.0.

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
build tasks → allocate grids → execute → return `CoverageResult`. Keep
`_allocate_result_grids` isolated: it is the seam the v3.5.0 best-server
feature will need.

`tests/test_coverage_engine.py` and `tests/test_coverage_engine_extended.py`
provide regression coverage; behavior must be byte-identical. Pure refactor
after the dataclass migration → PATCH.

**Regression tests:** existing `test_coverage_engine.py` /
`test_coverage_engine_extended.py` must produce byte-identical output.

#### Decompose remaining large functions

**Classification:** PATCH · **Status:** planned · **Depends on:** the two decomposition items above · **Scope:** one PR per function or tight theme

The ~100-line figure used here is a planning heuristic, not a new hard gate;
AGENTS.md's 300-line file cap remains the only enforceable size limit. After the
targeted decompositions above land, the remaining long functions are
`build_coverage_tasks()`, `show_profile_chart()`, `add_panel_params()`,
`_compute_single_link()`, and `write_fresnel_zone()`. Split each into 2–3
focused helpers; behavior preserved by existing golden-file tests.

**Regression tests:** golden-file tests byte-identical. Each decomposed function
gets 2–3 focused unit tests for the extracted helpers.

### Features (MINOR — this release's new functionality)

#### Local/offline DEM source

**Classification:** MINOR · **Status:** planned · **Depends on:** none · **Scope:** one PR

Every algorithm currently downloads Copernicus GLO-30 from AWS; there is no DEM
input parameter, and `Technical_Documentation.md` lists "DEM access depends on
external network availability" as a known limitation. Add an optional DEM
raster/file parameter to P2P, Coverage, Batch, and Coverage Comparison (and the
future best-server algorithm) with a source choice: Copernicus GLO-30
(auto-download) vs local DEM. Validate CRS, resolution, extent and NoData, and
document/confirm the vertical datum; reuse the shared DEM grid/cache helpers.
Keep the current auto-download behavior as the default so existing models and
projects are unchanged. Record the DEM source in reports and layer metadata.

**Regression tests:**
- `test_local_dem_parameter_registration.py` — all four algorithms expose the
  optional parameter and pass it through.
- `test_local_dem_validation.py` — CRS/extent/NoData rejections.
- `qgis_integration` test — a run with a local synthetic DEM makes no downloader
  call.

**Risks:** vertical-datum/resolution mismatches (document them), memory
footprint, and user-supplied data licensing (the plugin does not redistribute
local DEMs). Pairs with the cache inspector in the backlog.

#### Reopenable P2P profile chart

**Classification:** MINOR · **Status:** planned · **Depends on:** none · **Scope:** one PR

Closing the P2P chart dock destroys the widget and drops all profile data —
the chart can only be recovered by re-running the algorithm. Store the last
`chart_kwargs` on the `show_profile_chart` module and add a "Reopen P2P Chart"
menu action so the graph is reopenable without recomputation.

**Regression test:** `test_p2p_chart_reopen.py` — after `show_profile_chart`
stores `chart_kwargs`, assert the "Reopen P2P Chart" action exists; assert that
reopening uses stored kwargs without recomputation; assert closing and reopening
produces the same visible chart data.

#### Selectable / colorblind-safe coverage palette

**Classification:** MINOR · **Status:** planned · **Depends on:** none · **Scope:** one PR

`radio_coverage/palette.py` hardwires one discrete pseudocolor ramp. Add a
palette-choice processing parameter offering the current ramp plus a
**viridis/colorblind-safe** option and a grayscale option (print/contrast).
Thread the choice through `apply_coverage_style` and the legend
(`radio_coverage/legend.py`) so the raster and its legend stay consistent.
Accessibility + print-quality win. New processing parameter → MINOR; keep the
current ramp as the default so existing projects render unchanged. Legend
threshold values are a separate item below.

**Regression tests:**
- `test_palette_parameter_options.py` — assert the parameter offers exactly
  three options (default, viridis, grayscale); assert default renders
  byte-identical to current output.
- `test_palette_legend_consistency.py` — for each palette, assert the raster
  style and legend reference the same color ramp.

#### User-defined coverage thresholds and legend

**Classification:** MINOR · **Status:** planned · **Depends on:** none (coordinates with the palette item) · **Scope:** one PR

The coverage legend class boundaries and labels are fixed. Add optional
user-defined legend thresholds (dBm) and labels for the coverage legend,
saved via QSettings for repeat workflows. Defaults must render byte-identically.
Keep the legend threshold distinct from RX sensitivity (the usability statistic)
and from the max analysis distance; explain all three in the dialog/help.
Multi-threshold statistics written to reports are the v3.5.0 item and may reuse
the same threshold vocabulary.

**Regression tests:**
- `test_coverage_thresholds.py` — custom thresholds and labels render with the
  expected legend boundaries; default output is byte-identical.
- Extend `test_palette_legend_consistency.py` if the legend code path changes.

#### Embed run parameters as QGIS layer metadata

**Classification:** MINOR · **Status:** planned · **Depends on:** none · **Scope:** one PR

`scripts/package_gpkg.py` embeds rich metadata into its GPKG, but normal output
layers carry none. Write the run inputs (frequency, TX power, climate,
%time/location/situation, DEM/clutter source, plugin version) into
`QgsLayerMetadata` on each output raster/vector, so a layer is self-describing
a year later and the provenance travels inside the Export Portable Project
bundle. Use the same field names that the report contract and replay item rely
on. Additive enrichment with no new parameter or UI → MINOR (could be PATCH at
implementation time; decide then).

**Regression test:** `test_layer_metadata_provenance.py` — after a coverage or
P2P run in the `qgis_integration` container, assert each output layer's
`QgsLayerMetadata` contains frequency, TX power, plugin version, and DEM source
keywords.

#### Replay run parameters from a report JSON

**Classification:** MINOR · **Status:** planned · **Depends on:** v3.2.0 JSON report contract · **Scope:** one PR

Add an optional `RUN_PARAMETERS_JSON` file parameter to the four algorithms so
a prior run's report can be replayed without retyping inputs. The file's
`inputs` section (plus any function-specific fields), validated against the
current parameter definitions, populates the algorithm parameters; a blank
value leaves existing behavior unchanged. Report missing/renamed keys and
schema-version mismatches as clear processing errors, and note that a report
generated by a newer schema may not be replayable by an older plugin. This
makes reports an auditable, reproducible run record and complements layer
metadata and the v3.2.0 `schema_version`.

**Regression tests:**
- `test_report_parameters_roundtrip.py` — run → report JSON → replay produces
  identical inputs and results.
- `test_report_parameters_validation.py` — unknown key, missing input and
  mismatched schema-version errors.

#### Export diagnostics bundle

**Classification:** MINOR · **Status:** planned · **Depends on:** none · **Scope:** one PR

The USERS-GUIDE support checklist asks for OS, QGIS and plugin versions, the
tool, parameters and the error text, but there is no automated collection. Add
a "Save NoWires diagnostics…" menu action (plus a "Copy diagnostics" affordance
in error feedback) that writes a text/zip bundle: plugin version, QGIS/Python/
GDAL/Qt versions, OS, relevant `NOWIRES_*` environment variables, auth-config
presence (never keys or secrets), cache location/size, recent NoWires log lines,
and the latest run's parameters from the report payload when available. Default
to redacting local paths/usernames, with an option to include them.

**Regression tests:** `test_diagnostics_bundle.py` (required contents, no secret
values), a redaction test, and a `qgis_integration` action/dialog lifecycle
test.

**Risks:** leaking paths or credentials; keep secrets out by construction.

---

## v3.4.0 — MINOR: ITU-R P.530 link availability

One flagship feature in its own release. The design note and the P.837
rain-rate data-source/licensing decision below are prerequisites, not parallel
work.

### Features (MINOR)

#### ITU-R P.530 microwave link availability (rain + multipath)

**Classification:** MINOR · **Status:** planned · **Depends on:** v3.2.0 JSON report contract · **Scope:** design note first, then one PR per milestone

`reliability.py` exposes an availability percentage explicitly disclaimed as
"a heuristic blend ... NOT an ITU-R P.530 calculation." This is the core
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

**Design note first.** Before implementation, record: the P.530/P.838/P.837
scope and validity ranges; report field names; and the P.837 rain-rate data
source and licensing decision. Default approach: fetch through the existing
`tile_download_base.py` cache machinery on demand, with a user-supplied rain-map
override; bundle a grid only if its licence explicitly permits redistribution.
Record source, version, attribution and decision in `NOTICE.md` and the report
provenance.

**Implementation milestones (one PR each):**
1. Multipath outage (P.530 §2.3).
2. Rain attenuation (P.838 γ_R, P.837 R₀.₀₁, P.530 effective path length).
3. Combined availability and inverse solve.
4. Report/label/docs integration and validity-range warnings.

Validate P.530/P.838/P.837 input ranges and warn outside them; document the
validity envelope. Lands in `reliability.py` plus a small `p530.py`; pure math,
well specified by the ITU recommendations. Surface the result in the P2P and
Batch reports next to the existing availability fields. Keep the heuristic
reachable behind a flag during transition; golden-file report tests must be
updated, not silently broken. Rename the availability method label only when
the formal chain is live; the documentation corrected in v3.2.0 says
"heuristic" until then.

Replaces a public heuristic with a real calculation and adds report fields →
MINOR.

**Regression tests:**
- `test_p530_multipath_outage.py` — verify P.530 §2.3 calc against ITU reference
  examples (geoclimatic factor, path inclination, fade depth).
- `test_p530_rain_attenuation.py` — verify P.838 γ_R and P.837 R₀.₀₁ against
  ITU reference data sheets.
- `test_p530_combined_availability.py` — verify combined availability and
  inverse solve against known link budgets.
- `test_p530_validity_warnings.py` — out-of-band inputs produce documented
  warnings and the data-source fallback path is exercised.
- Golden-file report tests must be updated (P.530 fields present, heuristic
  fields still present behind flag).

---

## v3.5.0 — MINOR: planning outputs

The outputs professional planners expect once the propagation foundation is in
place. Every item is PR-sized; no item may grow into a second flagship for this
release. Dependencies below are explicit.

### Features (MINOR)

#### Best-server / multi-site composite coverage

**Classification:** MINOR · **Status:** planned · **Depends on:** v3.2.0 dataclass migration, v3.3.0 `compute_coverage` decomposition, and the grid-allocation seam · **Scope:** one PR per milestone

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

`compute_coverage()` currently allocates its own result grids and builds tasks
internally. Add an explicit output-grid/task seam first (or as a prerequisite PR
reusing the v3.3.0 `_allocate_result_grids` helper) rather than assuming a
pre-allocated grid already exists. The reduction is an `np.argmax` /
`np.maximum.reduce` pass. Per-site runs are already parallelized internally, so
the outer loop stays sequential. Cancellation and progress thread through the
existing feedback object.

New processing algorithm → MINOR. Brainstorm the TX-layer schema before code;
manual QGIS UI test required. If scope grows, split into milestone PRs:
best-server raster, max-RSSI, overlap/handoff.

**Regression tests:**
- `test_best_server_reduction.py` — unit tests for `np.argmax` /
  `np.maximum.reduce` reduction with synthetic multi-site grids (2–3 TX,
  tie-handling, all-below-threshold edge case).
- `test_best_server_legend.py` — golden-file test for the best-server legend
  output category mapping.
- `qgis_integration`-marked test: run a 2-TX best-server analysis and verify
  output rasters contain expected pixel values.

#### Export Portable Project (drop-and-open on any OS)

**Classification:** MINOR · **Status:** planned · **Depends on:** v3.2.0 unsaved-project warning and v3.3.0 layer metadata · **Scope:** one PR

Results are portable today only if the user saves the project *before* running
an algorithm: `_project_or_temp_dir` (`algorithm/_project_paths.py`) writes
outputs to `<project_dir>/nowires_<name>/` when the project is saved, but falls
back to `/tmp/NoWires-<user>/…` otherwise — machine-local, user-specific, lost
on reboot, with absolute paths baked into the `.qgz`. There is no one-click way
to bundle a finished analysis for transfer to another PC/Mac/Linux machine. The
one-off `scripts/export_portable.py` and `scripts/package_gpkg.py` prove the
recipe but are hardcoded demos, not supported interfaces.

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

Caveats to document: a QGIS 4.0 (Qt6) `.qgz` may not open in 3.x (open on
same-or-newer QGIS); custom user-defined CRS and external SVG/fonts don't travel
(NoWires styling uses built-in renderers, so this is normally a non-issue).

New processing algorithm → MINOR. Brainstorm the output-folder/zip UX before
code. The unsaved-project warning already ships in v3.2.0. **Test gate:** manual
QGIS round-trip test (export on Linux/macOS, open on Windows + vice versa)
recorded in the PR; add a `qgis_integration`-marked test that verifies the
produced `.qgz` references relative paths and that output GeoTIFFs contain CRS +
NoData.

**Regression tests:**
- `test_export_portable_relative_paths.py` — `qgis_integration`-marked; after
  export, parse the `.qgz` and assert `<Paths>/Absolute` is `False`.
- `test_export_portable_geotiff_crs.py` — `qgis_integration`-marked; assert
  output GeoTIFFs contain EPSG:4326 CRS and NoData value.

#### Coverage threshold statistics

**Classification:** MINOR · **Status:** planned · **Depends on:** the v3.3.0 threshold/legend item (uses the same threshold definitions) · **Scope:** one PR

For a user-supplied list of signal thresholds, compute the percentage of valid
analysis area above each threshold and write a table into the coverage report
(`radio_coverage/reporting.py`). Population-weighted percentages are deferred
to the backlog. This is a pure numpy/report change and is unit-testable without
a QGIS runtime.

**Regression test:** `test_coverage_threshold_statistics.py` — synthetic grid;
assert % above each threshold matches hand-computed values.

#### Served-area vector polygons

**Classification:** MINOR · **Status:** planned · **Depends on:** none · **Scope:** one PR

Polygonize the coverage raster at one or more thresholds (GDAL `Polygonize`)
into a styled vector layer, so coverage can be intersected with other GIS data.
Mostly an additive output on the coverage algorithm → MINOR.

**Regression test:** `test_served_area_polygonize.py` — synthetic grid; assert
polygon count and area match expected.

#### KML / KMZ export

**Classification:** MINOR · **Status:** planned · **Depends on:** none · **Scope:** one PR

Coverage raster → coloured ground-overlay KMZ, and the P2P path/profile → KML,
for Google Earth sharing (a CloudRF / Radio Mobile staple). One-click export of
the same data already loaded into QGIS.

**Regression test:** `test_kmz_export.py` — verify KMZ contains expected
overlays; verify KML contains P2P path coordinates.

#### Manufacturer antenna-pattern parsers (NSMA / MSI)

**Classification:** MINOR · **Status:** planned · **Depends on:** representative redistributable test fixtures (prerequisite) · **Scope:** one PR

`antenna.py::_read_pattern_points` reads a custom azimuth-only CSV. Pro tools
ingest real vendor files. Add parsers for **NSMA (`.adf`)** and **Planet/MSI
(`.msi`)** pattern files alongside the existing CSV reader, sharing the session
cache and the `MAX_PATTERN_ROWS` guard already in `antenna.py`. Parse
horizontal and, where present, vertical cuts into a common internal
representation; applying vertical cuts to gain calculation and synthesizing 3D
patterns is the separate backlog item below. Obtain representative test files
with redistributable licensing and confirm the format documentation before
coding.

New file formats are additive → MINOR. Existing `test_antenna_patterns.py`
(CSV import) must still pass.

**Regression tests:**
- `test_nsma_adf_parser.py` — parse representative `.adf` files; assert gain
  values at cardinal angles match expectations; assert `MAX_PATTERN_ROWS` cap
  applies.
- `test_msi_parser.py` — parse representative `.msi` files; same checks.

#### Diffraction-loss obstruction breakdown (diagnostic) per ITU-R P.526

**Classification:** MINOR · **Status:** planned · **Depends on:** v3.3.0 `run_p2p_analysis` decomposition · **Scope:** one PR

ITM already accounts for diffraction in the predicted loss via its internal
knife-edge + smooth-earth (Vogler 3-radii) blend in `pyitm_ng/propagation.py`,
but that model operates on **smoothed horizon geometry** — it does not identify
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

1. **Obstruction extraction from terrain profile** — `fresnel_profile_analysis()`
   already returns `obstructs_los` boolean arrays (`fresnel.py`). Refine into a
   function `extract_diffraction_obstacles()` that isolates each ridge's
   (distance_km, height_m, peak_idx) from the existing terrain-bulge array,
   using the same `step_m` resolution as the profile.

2. **Single knife-edge diffraction** — per-obstacle loss via `J(ν)` Fresnel
   integral (P.526 §3.1, Eq. 4-6), where ν = h × √(2/λ × (1/d₁ + 1/d₂)). The
   ITM codebase already has `fresnel_integral()` in
   `pyitm_ng/propagation.py` (TN101 approximation); reuse or re-derive from the
   same Abramowitz & Stegun rational approximation that P.526 references.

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

6. **Chart and report surface** — extend `p2p/chart.py` to render per-obstacle
   loss bars below the profile chart and annotate each ridge with its knife-edge
   loss. Add a "Diffraction" section to the P2P HTML report payload
   (`report/payloads.py`) and render it through `report/export.py`
   (`build_html_document`). The chart's existing "Obstructions" toggle
   (`p2p/chart_format.py::build_obstruction_data`) already identifies up to 5
   peak obstructions sorted by Fresnel deficit — extend it to show Deygout loss
   per peak.

The P.526 rounded-obstacle correction (§5) is deferred to the backlog.

**Implementation plan:**
- New module `diffraction/` with `p526.py` (P.526 knife-edge functions),
  `deygout.py` (cascading solver), `bullington.py`, `epstein_peterson.py`.
  Total ~300-500 lines across 4 files.
- Each P.526 method accepts the same input shape: `(distances_km,
  elevations_m, f_mhz, tx_h, rx_h)` and returns `(total_loss_db,
  per_obstacle_losses: list[tuple[str, float, float]])`.
- Expose a single dispatch `compute_p526_breakdown(method="deygout" | "bullington" | "epstein_peterson")`.
- Call from `run_p2p_analysis()` in `p2p/compute.py` after the existing
  `fresnel_profile_analysis()` call; feed results into `chart_kwargs` and
  `report_payload`.
- No new dependencies. Pure geometry + arithmetic on ~100-500 elevation points.
  The Fresnel integral uses the same `sqrt()`, `log10()`, `atan()` functions
  already available via `math` / `numpy`.

**Classification:** additive report/chart content with no change to the ITM
loss prediction → MINOR per AGENTS.md.

**Regression tests:**
- `test_diffraction_breakdown.py` — synthetic terrain profiles (single knife,
  double knife separated by 5 km, triple knife, flat terrain); assert
  Deygout/Bullington/Epstein-Peterson loss matches hand-computed values from
  P.526 reference examples.
- `test_p526_knife_edge.py` — verify single-knife J(ν) against the ITU P.526
  Annex 1 tabulated values (ν = 0, 0.5, 1.0, 2.0, 3.0, 5.0).
- Golden-file P2P report tests must show the new obstruction breakdown section
  with per-obstacle loss values.

---

## Backlog — longer-horizon items

Items not assigned to a specific release. Items have **Status:** backlog unless
noted; they are candidates, not commitments. Sequenced by dependency and impact.

### Performance

#### Evaluate the ITM core performance options (decision spike)

**Classification:** PATCH (Options B/C) or MINOR (Option A) · **Status:** spike · **Depends on:** v3.2.0 tracked microbenchmark gate · **Scope:** timeboxed spike; no implementation committed

Coverage generation time is dominated by the per-pixel ITM computation, not by
the QGIS plumbing. `radio_coverage/_executor.py` maps pixel chunks across a
`ProcessPoolExecutor`; each task samples a terrain line and runs the pure-Python
Longley–Rice port in `pyitm_ng/` (`compute_itm_p2p` →
`pyitm_ng/propagation.py`, `pyitm_ng/variability.py`, `pyitm_ng/terrain.py`). The
interpreted inner loop is the bottleneck; the surrounding multiprocessing,
chunking (`_dynamic_chunk_size`), and shared-memory grid are already efficient.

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

Three approaches below, ordered by ceiling. All behavior-preserving. In every
case, keep a **pure-Python fallback** so the plugin still loads where a compiled
artifact isn't available — the bundled-plugin install model can't assume a C
toolchain on the user's machine — and gate the bundling/packaging decision in
`release.yml` accordingly.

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
the small-array hot functions — `compute_delta_h` in `pyitm_ng/terrain.py` (~23%
of per-call time), `linear_least_squares_fit` in `pyitm_ng/variability.py`,
`find_horizons`, and `smooth_earth_diffraction` — as **pure scalar Python loops**
over the profile (no `np.sum`/`np.dot`/`np.std` on tiny arrays). Interpreted, that
may be a wash or slightly slower; **compiled with mypyc it is the sweet spot** — a
scalar C loop beats numpy's per-call overhead at this size, plausibly reaching the
2–4× range without leaving Python or taking on a native-binary matrix. This is a
real refactor of numeric code, so the bit-stability gate below is mandatory and
the risk is higher than Option B. Best value-to-risk if the benchmark confirms
the ITM loop dominates whole-coverage wall-clock.

**Hard correctness gate (all options):** numeric output must stay bit-stable.
`tests/test_itm_reference_vectors.py` + `tests/test_itm_reference_smoke.py` are
the gate — most critical for Option C, where numeric code is actually rewritten
(not just recompiled). Note a subtlety for Option A: C++ floating-point (libm,
FMA, compiler flags) may differ from the Python port in the last bits, so
validate the binding against the NTIA reference CSVs and decide an explicit
tolerance — the C++ lib is the *more* authoritative reference, so any divergence
is the port's, not the lib's.

**Secondary levers (separate, larger efforts):**

- **Worker/chunk tuning** — `NOWIRES_MAX_WORKERS` and `_dynamic_chunk_size` are
  already reasonable; profile before touching.
- **Shared terrain-profile reuse** — adjacent pixels resample overlapping DEM
  lines from the same TX; a per-run profile cache could cut redundant sampling,
  but it is a real design change with its own correctness surface. Scope
  separately.

**Decision gate:** before implementing any option, re-run the baseline through
the v3.2.0 tracked microbenchmark gate and record in a short design note the
chosen option, expected whole-coverage gain, packaging/build cost, platform
coverage, and maintenance owner. If no option clears the agreed threshold, stop
and leave the pure-Python path as-is. `benchmarks/` and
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

### Propagation models (epics)

#### ITU-R P.1812 as an alternative point-to-area model

**Classification:** MINOR · **Status:** backlog · **Depends on:** ITU-R P.526 diffraction core (v3.5.0) and a full model spec · **Scope:** epic; scope a spec before committing

A second propagation engine lets users cross-check ITM against the modern
European terrestrial/broadcast model (30 MHz – 6 GHz, location-percentage based,
widely used for DTT planning). Would live beside `pyitm_ng/` as an isolated
pure-computation package (same `import-linter` "no qgis" contract as `pyitm_ng/`)
and be selectable per algorithm. **Heavy:** P.1812 pulls in P.526 diffraction,
clutter handling, and troposcatter — a substantial implementation effort.
MINOR, but scope a full spec before committing.

**Regression tests:** `test_p1812_reference_vectors.py` mirroring
`test_itm_reference_vectors.py`.

#### ITU-R P.452 interference / coordination contours

**Classification:** MINOR · **Status:** backlog · **Depends on:** P.1812 establishing the multi-model pattern · **Scope:** separate epic after P.1812

The other half of network planning: carrier-to-interference C/(I+N) between a
victim and one or more interferers, and coordination contours for spectrum
sharing. High value for shared-spectrum and licensing work, but P.452 is a large
model in its own right. Treat as a separate epic after P.1812 establishes the
multi-model pattern. New algorithm + model → MINOR.

**Regression tests:** `test_p452_reference_vectors.py` mirroring
`test_itm_reference_vectors.py`.

### Features (MINOR — unscheduled)

#### 3D antenna pattern synthesis (elevation-plane support)

**Classification:** MINOR · **Status:** backlog · **Depends on:** NSMA/MSI parsers (v3.5.0) · **Scope:** one PR

Accept horizontal *and* vertical cuts and synthesize a 3D gain via
cross-weighted interpolation (e.g., the Gain = f(H, V) bilinear-on-the-sphere
method), so azimuth *and* electrical/mechanical downtilt are modeled correctly
rather than approximated by the current preset front/back + downtilt scalars.
Extend `antenna_pattern_preview.py` to render the vertical cut / 3D pattern so
non-RF users can still sanity-check the file. Verify `antenna_gain_adjustment_db`
callers (P2P, Batch, Coverage) feed the elevation angle they already compute
(`vertical_angle` in `p2p/compute.py`).

**Regression test:** `test_antenna_3d_synthesis.py` — assert 3D gain
interpolation returns azimuth-only gain when elevation is 0°; assert
vertical-only pattern at azimuth 0°; assert pattern preview renders without
error.

#### Rounded-obstacle correction (ITU-R P.526 §5)

**Classification:** MINOR · **Status:** backlog · **Depends on:** P.526 diffraction core (v3.5.0) · **Scope:** one PR

When a ridge has a measurable radius of curvature (estimated from the DEM
elevation profile), apply the Dougherty & Maloney rounded-obstacle correction
that increases loss for smooth hilltops versus sharp knife-edges. Enabled by a
toggle or automatically when the profile has ≤1 sample at the peak.

**Regression test:** `test_p526_rounded_obstacle.py` — verify the rounded-obstacle
correction against the Dougherty & Maloney reference curves for ρ/λ = 10, 100.

#### Optional population-weighted coverage statistics

**Classification:** MINOR · **Status:** backlog · **Depends on:** coverage threshold statistics (v3.5.0) · **Scope:** one PR

If the user supplies a population raster, compute the percentage of population
above each coverage threshold alongside the area percentages. Adds a new input
raster and data-quality/CRS handling; the plugin must not bundle population
data. Report the population dataset source in the run metadata.

**Regression test:** `test_population_weighted_statistics.py` — synthetic
population grid; assert weighted percentages match hand-computed values.

#### Equipment presets (radio library)

**Classification:** MINOR · **Status:** backlog · **Depends on:** coordinate with the v3.3.0 report-replay/preset design · **Scope:** one PR

Antenna presets exist (`ANTENNA_PRESETS`), but link-budget parameters —
frequency, TX power, RX sensitivity, cable loss — are entered raw every run. Add
a small JSON-backed library of named radio profiles (e.g. "RF-7800V — 47 MHz,
10 W, −116 dBm") that populate those fields, editable via a dialog (mirror the
`antenna_pattern_preview.py` dialog lifecycle). Ship a default library, allow
user additions. Design together with the v3.3.0 report-replay parameter concept
so there is one preset story, not two. Mirrors pro-tool equipment libraries and
cuts repetitive, error-prone entry; pairs with the portability theme. New
functionality + likely new parameters → MINOR.

**Regression tests:**
- `test_equipment_presets_load.py` — load default library; assert all presets
  have required fields; assert frequency/power/sensitivity values are valid.
- `test_equipment_presets_dialog.py` — `qgis_integration`-marked; verify dialog
  lifecycle (open, select, apply, close) without leaks.

#### Organize the plugin menu / add a NoWires dock panel

**Classification:** PATCH (option 1) or MINOR (option 2) · **Status:** backlog · **Depends on:** none · **Scope:** option 1 one PR; option 2 separate

`nowires.py` adds eight flat entries to the Plugins menu (P2P, Coverage, Batch,
Comparison, Opacity, 3D, Pattern Preview, Clear Cache). Two options,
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

**Classification:** MINOR · **Status:** backlog · **Depends on:** none · **Scope:** one PR

Today the user types a TX point + radius and learns the actual area only *after*
the run (and the DEM download). Every professional tool shows the footprint as
it is set. Draw a **rubber-band preview** — a circle/extent on the map canvas
that updates as the TX point and radius change — so users see what they are
about to compute before committing. This pairs with the pre-run AOI/tile-size
summary and is the single biggest change to the plugin's feel.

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

#### Output CRS option

**Classification:** MINOR · **Status:** backlog · **Depends on:** none · **Scope:** one PR

Analysis is geographic and outputs are fixed to EPSG:4326. Add an optional
`OUTPUT_CRS` parameter to the four algorithms (default EPSG:4326, with a
convenience "project CRS" choice) and reproject rasters/vectors on write,
keeping layers, legends and reports consistent. Analysis itself remains
geographic. Document the dateline/precision caveats. New parameter → MINOR.

**Regression tests:** `test_output_crs_utm.py` — output CRS/geotransform/pixel
values preserved; default EPSG:4326 golden output unchanged; `qgis_integration`
round-trip.

#### Cache inspector / selective cache management

**Classification:** MINOR · **Status:** backlog · **Depends on:** none · **Scope:** one PR

The only cache control is the all-or-nothing "Clear DEM Cache". Add a "NoWires
Cache" menu dialog listing DEM/WorldCover cache entries with size and last-used,
an "open folder" action, and selective delete; never delete entries referenced
by current project layers. Keep the existing clear-all path. Keep it read-only
first if the custom-Qt surface is too much for one PR.

**Regression tests:** `test_cache_inspector_listing.py`,
`test_cache_inspector_skip_in_use.py`, `qgis_integration` dialog lifecycle
test.

#### Localization and accessibility scaffolding

**Classification:** MINOR · **Status:** backlog · **Depends on:** none · **Scope:** one PR

There is no translation infrastructure (no `.ts` files, no `tr()` wrapping), and
accessibility is only indirectly addressed by the colorblind-safe palette. Add
Qt translation loading/`tr()` wrappers and `.ts` scaffolding following the QGIS
plugin cookbook; review keyboard focus, labels, accessible names and chart
contrast.

**Regression tests:** translation-load smoke test; the manual UI checklist in
the PR template.

### Non-goals for this horizon

- Qt 5 / QGIS 3 compatibility layers (README: no plans to add one).
- Reintroducing the removed GPL-derived Contour Lines/hillshade feature.
- Bundling third-party rain/climate/model data before its licence explicitly
  permits redistribution.
- A native ITM build before the performance spike accepts an option and the
  per-platform release matrix exists.
- Plugin-launched 3D canvases on Windows (the native QGIS 3D view remains the
  documented route).
