# Solver verification

Each implemented solver has independent analytical tests: linear/heat-generating slabs and transient sine decay; manufactured 2D diffusion; parallel-plate potential; Couette and Poiseuille velocity; axial force/expansion; and cantilever tip/uniform beam loading. Thermal energy, electrostatic charge, fluid discrete divergence and structural reactions provide conservation evidence.

The reproducible [scientific report](verification/v0.1.0-scientific-verification.md) contains actual errors, conservation diagnostics, grid studies and environment. `tests/` also covers malformed contracts, solver failure, cancellation, corruption, lifecycle and API workflows. Frontend tests exercise interpolation and streamline integration; browser tests exercise the connected application. No comparison establishes industrial accuracy for general models.
