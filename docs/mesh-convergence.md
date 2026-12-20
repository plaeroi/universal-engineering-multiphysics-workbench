# Mesh and time convergence

Run `python scripts/verify_science.py` for measured three-grid comparisons. The [verification report](verification/v0.1.0-scientific-verification.md) records errors and observed log(error_coarse/error_fine)/log(h_coarse/h_fine). Smooth manufactured diffusion solutions and Poiseuille flow demonstrate the measured order for those cases. Linear bar and Couette solutions may be exact in space; roundoff or residual transient error does not define an asymptotic order.

Separate mesh refinement from linear tolerance and time-step refinement. A converged linear solve still has discretization error. Cavity final-time completion does not establish a steady solution. Transient tests compare an independently derived decaying sine mode; backward Euler and Crank–Nicolson have their documented temporal orders, but do not claim measured universal orders beyond report evidence.

Only uniform 1D and 2D rectangular grids are numerical meshes. Inspection primitives include circle, box and cylinder; these have no associated curved/3D solver. Mesh quality reports measure, spacing, aspect ratio, connectivity and boundary consistency. Extreme aspect ratio reduces conditioning even when cells remain nondegenerate.

`tests/test_time_convergence.py` isolates time truncation error using the independently derived eigenvalue `4 alpha/dx² sin²(pi/(2n))` of the discrete half-cell Dirichlet Laplacian. Three time steps demonstrate >0.9 order for implicit Euler and >1.99 for Crank–Nicolson. This is a semidiscrete temporal check; the separate continuum sine-mode comparisons validate the PDE solution.
