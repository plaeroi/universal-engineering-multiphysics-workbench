# Universal Engineering Multiphysics Workbench

Students and engineers checking simplified physical models can start with this **experimental preview**. Explore diffusion, laminar flow, bar and beam mechanics and one-way thermal coupling in a local workbench.

[Release notes](RELEASE_NOTES.md) · [Wider ecosystem and tested integrations](ECOSYSTEM.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)

## First run and checks

From a clean checkout with Python 3.14 in an activated virtual environment, run the following commands. Use a fresh working directory for examples that write results.

~~~shell
python -m pip install -e ".[dev]"
uemw models validate examples/thermal/slab.json
uemw runs start examples/thermal/slab.json
python -m pytest -q
~~~

Use bounded meshes on a trusted host. The workbench does not implement general 3D CFD or two-way coupling. Benchmarks do not establish physical validation.

UEMW 0.1.0 is a local scientific computing workbench. It solves structured thermal and electrostatic diffusion, 2D laminar incompressible flow, and 1D bar/beam mechanics, with one-way thermal expansion coupling.

All displayed fields come from numerical solves. This release is intended for reproducible engineering studies within its documented scope. It makes no industrial accuracy claim.

## Start locally

Requires Python 3.11+ and Node 22.12+ or 24+. Tested versions and actual checks are in [qualification](docs/verification/engineering-report.md).

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
cd frontend
npm ci
npm run build
cd ..
.venv\Scripts\uemw serve
```

Open [the workbench](http://127.0.0.1:8766). On Windows, `START_UEMW.cmd` starts an installed checkout. On Linux/macOS, use `.venv/bin/python`, `.venv/bin/uemw` and the equivalent shell commands. For frontend development, run `npm run dev` in a second terminal; Vite proxies `/api` to port 8766. A Python wheel provides the backend/SDK/CLI; build or retain the separate frontend bundle to use its UI.

![Actual thermal solve](frontend/artifacts/uemw-thermal-desktop.png)

## Implemented scope

| Physics | Numerical method | Scope |
|---|---|---|
| Thermal | Conservative finite volumes, harmonic faces | 1D/2D steady; explicit, implicit Euler and Crank–Nicolson transient |
| Fluids | Staggered MAC projection, donor-cell convection | 2D laminar cavity; periodic Couette/Poiseuille channels |
| Structural | Sparse linear finite elements | Static axial bars and Euler–Bernoulli beams |
| Electrostatics | Conservative finite volumes | 1D/2D potential, electric field and Gauss balance |
| Coupled | One-way computed field transfer | Steady temperature to matching axial-bar thermal strain |

Uniform line/rectangle meshes expose spacing, boundaries and quality. Circle/box/cylinder primitives support geometry inspection only. Curved and 3D numerical meshes are unsupported. The interactive 3D viewport is labeled as a representation of 1D/2D results.

The workbench provides mesh/contour display, field units and legends, automatic/manual color scaling, computed vectors, numerical streamlines, passive tracers, stored-frame playback, deformation exaggeration, point probes, field profiles and solver histories. Final-only derived fields remain at final time. Model settings are available as controls and editable JSON.

## Reproducible inputs and automation

Examples live in `examples/`. For instance:

```powershell
.venv\Scripts\uemw models validate examples/thermal/slab.json
.venv\Scripts\uemw runs start examples/thermal/slab.json
.venv\Scripts\python scripts/verify_science.py
.venv\Scripts\python -m pytest -q
```

Use the [SDK](docs/sdk.md), [CLI](docs/cli.md), [API](docs/api.md) or local [OpenAPI explorer](http://127.0.0.1:8766/docs). Model definitions, lifecycle and provenance persist in SQLite; numerical arrays are checksummed non-pickle NPZ. Public exports include field names, units, frames, diagnostics and metadata.

## Scientific evidence and limits

See the [measured scientific report](docs/verification/v0.1.0-scientific-verification.md), [Ghia cavity comparison](docs/verification/cavity-reference.md), [governing equations](docs/mathematical-models.md), [numerical methods](docs/numerical-methods.md), [boundary conditions](docs/boundary-conditions.md), [mesh studies](docs/mesh-convergence.md), [coupling](docs/multiphysics-coupling.md), and [scientific limitations](docs/scientific-limitations.md).

Pure Neumann diffusion, general CFD inlets/outlets, turbulence, 2D/3D elasticity, nonlinear mechanics, arbitrary mesh transfer and resumable solver checkpoints are not implemented. Keep the unauthenticated service on localhost. [Security design](docs/security.md), [contribution guide](CONTRIBUTING.md), [architecture](docs/architecture.md), and [v0.2 priorities](docs/roadmap.md) describe the boundaries. CI is configured; a local workflow file is not evidence of a remote CI run.

## Public preview

Experimental local release. Release checks used Windows with Python 3.14. Other platforms depend on the tested configurations for each component. Verified examples cover restricted physics and one-way coupling. No general three-dimensional solver or physical validation is claimed.

After installing development dependencies, run `python -m pytest` from the repository root. See [license](LICENSE), [contributing](CONTRIBUTING.md) and [security reporting](SECURITY.md).
