# Numerical methods

Diffusion uses cell-centered finite volumes. Internal transmissibility is harmonic mean(a_left,a_right) times face measure divided by center spacing. A prescribed face value uses the half-cell distance. Robin conduction and convection act in series: conductance = face_measure/(half_spacing/a + 1/h). Outward prescribed flux enters the source with a minus sign. Integrated source has cell-measure weighting. Harmonic interfaces preserve constant flux across grid-aligned material discontinuities.

The matrix represents -div(a grad u), and is symmetric positive definite when anchored by Dirichlet or positive Robin data. Pure Neumann systems are rejected rather than assigned an implicit gauge. Direct sparse or unpreconditioned CG solves report dimensions, nonzeros, residual norm, relative residual, iterations and termination. A residual is not a mesh error estimate.

Thermal time integration uses theta=0 (explicit), 1 (implicit Euler), or 1/2 (Crank–Nicolson). The explicit positivity restriction is dt <= cell_capacity/max(diagonal(A)), including boundary conductance. Crank–Nicolson is stable but may oscillate for sharp initial data at large time steps. Initial/boundary values are constant in time. Stored frames contain temperature; derived fluxes are final-time fields. Frame playback never creates additional solved frames.

Transient `diagnostics.outward_boundary_flux` is the last-step theta-weighted old/new boundary integral used in the discrete energy balance. It equals the final-step flux only for implicit Euler. `fields.heat_flux_x/y` are final-time reconstructed fields. The storage rate plus weighted outward flux minus integrated source defines the reported balance error.

Fluids use donor-cell advection, central diffusion and a staggered projection with pressure gauge elimination. This formulation is first-order in time and advective space; second-order Poiseuille error reflects its diffusion-dominated benchmark only. See [fluid method](fluid-method.md). Mechanics uses exact uniform bar stiffness and cubic Hermite beam elements, sparse global assembly and constraint elimination.
