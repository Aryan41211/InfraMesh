# Phase 9 performance baseline (2026-11-24)

Branch: `main`. This document records a local build measurement only. It is
not a runtime latency, throughput, memory, browser paint or scalability
benchmark, and it does not support a performance-improvement claim.

## Measurement context

- Command: `npx vite build` from `frontend/`.
- Tool versions: Node `v22.17.1`, npm `10.9.2`, Vite `5.4.21`, Python
  `3.12.10` (Python version recorded for environment completeness, not used
  by the build).
- Platform: Windows 11 (`Windows-11-10.0.26300-SP0` from earlier experiment
  provenance).
- Hardware assumptions: uncontrolled local developer machine; CPU, RAM and
  disk characteristics were not captured. Wall-clock build time is therefore
  an observation on this machine, not a comparable benchmark.
- Dataset/config: static production frontend source at commit `3d5c614`;
  no runtime dataset was involved.
- No new packages, bundle splitters, lazy routes or optimisation flags were
  introduced for this measurement.

## Observed output

`2219 modules transformed`, `✓ built in 13.51s`.

| Asset | Minified | Gzip | Source map |
|---|---:|---:|---:|
| `index.html` | 1.17 kB | 0.49 kB | — |
| `assets/index-gy105W5M.css` | 38.82 kB | 6.40 kB | — |
| `assets/vendor-maps-BJEvbb6t.css` | 63.74 kB | 9.06 kB | — |
| `assets/vendor-router-DSwwz5CH.js` | 22.22 kB | 8.22 kB | 361.27 kB |
| `assets/vendor-query-Dwl_zl3j.js` | 41.08 kB | 12.23 kB | 244.10 kB |
| `assets/vendor-zod-DtH17grx.js` | 127.11 kB | 39.08 kB | 765.04 kB |
| `assets/vendor-iQ0-Umps.js` | 142.39 kB | 45.65 kB | 347.27 kB |
| `assets/index-BdpYsfVI.js` | 166.91 kB | 45.40 kB | 601.86 kB |
| `assets/vendor-maps-SxA8mE2s.js` | 761.87 kB | 208.05 kB | 1,633.30 kB |
| `assets/vendor-charts-DtAERwLM.js` | 1,144.10 kB | 385.53 kB | 6,649.24 kB |

Rollup emitted a non-failing warning that `vendor-maps` and `vendor-charts`
exceed 500 kB after minification. Zod's third-party `@__PURE__` comment
annotation generated two non-failing warnings and was removed by Rollup.

## Interpretation

- The current tree is already split into vendor chunks; it is not the single
  2.4 MB monolithic chunk described by the older `PERFORMANCE_AUDIT.md` on a
  historical branch.
- Two vendor chunks still exceed Vite's 500 kB warning threshold. This is a
  measured observation, not evidence of a runtime problem or a regression.
- No optimisation was applied in Phase 9 because no measured runtime bottleneck,
  user-visible timing target or approved architecture change was established.
- Backend latency, throughput, solver wall-clock time and long-simulation
  memory growth were not measured in this baseline; no claim is made about
  them.
- No long-running performance job was added to CI.

## Verification

- The build command above exited 0 and produced the table values.
- `npx tsc --noEmit` and `npx vitest run` were previously verified in Phase 7;
  no frontend source changed in Phase 9, so they were not rerun as part of
  this baseline.

## Next task

Run the targeted backend security/provenance regression suite and record the
Phase 9 completion evidence.
