# API

Default base `http://127.0.0.1:8766`. Interactive OpenAPI at `/docs`; schema at `/api/schema`. All model-based POST endpoints accept the complete versioned model JSON, avoiding partial/inconsistent material or boundary updates.

| Route | Meaning |
|---|---|
| GET /api/health, /api/physics, /api/examples | Health, implemented physics and full input examples |
| GET /api/schema | Versioned model JSON Schema |
| POST /api/models, /api/models/validate | Store or validate full model |
| GET /api/models?limit=100&offset=0, /api/models/{id} | Paginated saved inputs |
| POST /api/geometry | Inspect primitive geometry; body is geometry object |
| POST /api/mesh, /api/mesh/inspect | Generate/inspect model mesh |
| POST /api/materials/validate, /api/boundaries/validate, /api/solver/validate | Validate full model context |
| POST /api/runs | Submit full model; returns UUID and lifecycle |
| GET /api/runs/{id} | State, phase progress, transitions, errors |
| POST /api/runs/{id}/cancel | Cooperative cancellation; terminal state is immutable |
| GET /api/runs/{id}/results | Computed arrays, units, coordinates, frames, diagnostics, provenance |
| GET /api/runs/{id}/diagnostics, /history, /statistics | Numerical diagnostics, history and actual statistics |
| GET /api/runs/{id}/fields, /fields/{field} | Array metadata or one field |
| GET /api/runs/{id}/probe?field=temperature&x=.5&y=.5 | Linear interpolation within stored support |
| GET /api/runs/{id}/export | Checksummed internal NPZ archive |

Exports are standalone non-pickle NPZ files with named fields, x/y coordinates, frame_times, frame_NNN_field arrays, and a Unicode metadata_json value containing units, diagnostics, history and provenance. Load with `numpy.load(path, allow_pickle=False)`. Internal storage artifacts use a private manifest; public exports do not require SQLite. Default payload limit is 2 MB. Model/mesh/step/run/array limits are conservative. Failed or cancelled runs have no public result. Error status is 422 for invalid data, 404 for missing identifiers, 413 for excessive payload, and 403 for rejected origin.
