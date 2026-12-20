# universal-engineering-multiphysics-workbench v0.1.0

Experimental preview for local use. Explore diffusion, laminar flow, bar and beam mechanics and one-way thermal coupling in a local workbench.

## Try the release

Use Python 3.14 in an activated virtual environment. Start at the root of a fresh source checkout. The commands below target the core example. See the README for additional interfaces and platform requirements.

~~~shell
python -m pip install -e ".[dev]"
uemw models validate examples/thermal/slab.json
uemw runs start examples/thermal/slab.json
~~~

## Verification

86 backend and 19 UI tests passed. Scientific checks covered 43 cases with 126 checks and a restricted Re 100 cavity comparison. These results come from local Windows verification. They exclude hosted CI for this release. No physical validation or security certification is claimed.

## Operating limits and security

Use bounded meshes on a trusted host. The workbench does not implement general 3D CFD or two-way coupling. Benchmarks do not establish physical validation. Follow the private reporting guidance in SECURITY.md. Remove credentials, local paths and proprietary inputs from reproductions.

## Further work

Extend convergence studies beyond the documented regimes.
