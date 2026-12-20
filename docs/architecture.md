# Architecture

The application is independent of other repositories. `contracts.py` validates versioned SI JSON; `mesh.py` generates orthogonal grids; `diffusion.py`, `fluids.py`, and `structural.py` implement numerical kernels. `coupling.py` defines the one-way temperature dependency; `sdk.py` dispatches validated models. All numerical results originate in these kernels.

`Engine` defaults to one worker thread and four active/queued slots, with environment-configurable admission budgets. SQLite stores models, lifecycle, diagnostics and array manifests. Compressed NPZ stores numerical arrays, with SHA-256 integrity checks and `allow_pickle=False`. An OS file lock permits one executor per data directory. Read-only CLI status does not recover or alter a running executor. Cancel requests are cooperative, checked between steps/iterations; a direct sparse solve cannot be interrupted in its native call. API cancellation and publication serialize under a lock. Cross-process CLI cancellation atomically changes SQLite state; completion uses a conditional state update so it cannot overwrite cancellation.

`api.py` exposes FastAPI routes. The CLI can serve the production frontend from a trusted directory; Vite proxies `/api` in development. React owns controls, charts and data state; Three Fiber renders sampled arrays in an explicitly labeled representation. No ecosystem project is required.

Future adapters should exchange versioned model/result contracts through separate packages, with declared units and mesh location mappings. No API compatibility with external ecosystem tools is asserted.
