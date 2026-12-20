# UEMW frontend

React 19 + TypeScript + Three Fiber 9. Actual backend fields drive the viewport, probes, charts, vector paths and stored-frame playback.

Run the backend on `127.0.0.1:8766`, then:

```powershell
npm ci
npm run dev
```

Vite serves `http://127.0.0.1:5173` and proxies `/api`. Production output is `dist/` (`npm run build`) and is served by the Python application when built.

```powershell
npm test
npm run build
npx playwright install chromium
npm run test:e2e
```

Browser tests require both local servers. If Chromium is installed outside your current process profile, set `PLAYWRIGHT_BROWSERS_PATH` to that existing installation. Screenshots and measured browser frame timings are written into `artifacts/`; Playwright evidence goes into `test-results/`.

The viewport is a labeled 2D representation. The camera supports orbit, pan, zoom, top and isometric views. Line fields use a ribbon. Colors between samples are interpolated, while edge colors extend the nearest stored sample; probes never extrapolate outside stored coordinates. Staggered MAC face arrays remain available in exported results and are omitted from scalar inspection. Mixed-grid coupled fields use per-field coordinates from metadata.

Vectors use an explicit length multiplier. Streamlines use normalized RK2 spatial integration with bilinear interpolation, bounded steps, controlled seed counts and stagnation termination. Passive tracers integrate the numerical velocity in physical seconds and reinject when they leave the domain. Playback advances stored frames and labels the frame speed separately from physical time. Deformation exaggeration is labeled; numerical values retain SI units.

Both scientific charts can show residuals, a horizontal profile, stored-frame time history, or a mesh refinement trend. Time history plots the spatial mean of the selected field against actual stored times; final-only derived fields have no invented history. The mean integrates the displayed interpolation using physical cell/nodal weights and constant extension to domain boundaries. Mesh refinement retains at most 128 scalar records in the current tab, replacing repeated identical resolutions. A SHA-256 fingerprint includes the full model configuration except mesh, id and provenance, so changed material, boundary and solver inputs remain separate. The resulting trend is not an error estimate or proof of convergence.

Boundary inspection reads the solver's integrated numerical boundary flux diagnostics directly, with positive outward convention. Thermal units are W/m in 2D per unit depth or W/m² in 1D per unit cross-section; electric units are C/m or C/m² respectively. Steady values are instantaneous; transient diagnostics use the solver's last-step theta weighting. They are labeled balance fluxes and are not interpolated boundary-condition samples.
