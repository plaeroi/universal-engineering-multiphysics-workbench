# Contributing

Use Python 3.11+ and Node 22.12+ or 24+. Create a local virtual environment and install `pip install -e ".[dev]"`. In `frontend`, use `npm ci`.

Run `python -m pytest`, `ruff check src tests scripts`, `mypy src`, then `npm test` and `npm run build` in the frontend. The scientific report is reproducible with `python scripts/verify_science.py`. Browser workflows require both local servers and a Playwright Chromium installation.

New numerical capabilities need an independent analytical or trusted reference, boundary/conservation tests, and measured refinement evidence. State field locations, units and modeling assumptions. Never add preset output fields as simulations. Keep changes focused, add a changelog entry, and document unsupported cases.
