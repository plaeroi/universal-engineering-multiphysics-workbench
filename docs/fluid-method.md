# Fluid method and scope

The fluid module independently implements a two-dimensional incompressible MAC
projection on a uniform Cartesian rectangle. Scalar arrays have shape `(ny,nx)`;
`x` and `y` are cell centers. The horizontal velocity faces have shape
`(ny,nx+1)` and vertical faces `(ny+1,nx)`. Coordinates and inputs use SI units.

## Equations and discretization

The equations are `du/dt + u.grad(u) = -grad(p)/rho + nu laplacian(u) + f`
and `div(u)=0`, with 
u=dynamic_viscosity/density`. Density and dynamic viscosity
are positive constants. `equation.body_force` is either horizontal acceleration
or `[ax,ay]`, in m/s². `equation.pressure_gradient` is the imposed constant
streamwise pressure gradient in Pa/m; it contributes `-pressure_gradient/rho`
to acceleration. If both are supplied their effects add.

Each step uses donor-cell upwind convection, centered viscous diffusion and
forward Euler time integration, followed by the pressure projection. Velocity
components are interpolated to the other component's faces for convection.
Tangential wall velocities use reflected ghost values. Normal wall fluxes are
exactly zero. The pressure operator is assembled as the negative product of the
same discrete divergence and pressure gradient used by the projection.

The Neumann/periodic pressure nullspace is removed by eliminating one degree of
freedom. Jacobi-preconditioned conjugate gradients solve this symmetric positive
definite system. The reported pressure is subsequently shifted to zero mean.
The pressure iteration limit is `solver.max_iterations`. Failure to reach the
linear tolerance raises an error; it is never reported as convergence. Pressure
residuals are measured on the full ungauged operator, including the eliminated
equation. The CG relative tolerance is `min(0.01*solver.tolerance,1e-10)` with an
absolute floor of 1e-12. Cancellation is checked before each time step and each
pressure iteration, and before returning the result.

`solver.dt` is an upper bound. The actual step is also bounded by
`0.8/(max|u|/dx + max|v|/dy + 2*nu*(1/dx²+1/dy²))`; the maximum horizontal
speed includes the moving lid. The final step lands at `final_time`. This is a
conservative forward Euler advection/diffusion bound, not a guarantee of accuracy
at arbitrary Reynolds number. Output records include the actual step size.

## Supported cases

- `cavity`: a closed rectangle, stationary left/right/bottom walls and a moving
  upper wall. `lid_velocity` defaults to 1 m/s. The discontinuous corner wall
  velocities are represented at the staggered tangential ghost faces; corner
  stress singularities are not resolved.
- `couette`: periodic in x, stationary bottom wall and a moving upper wall.
  `lid_velocity` defaults to 1 m/s.
- `poiseuille`: periodic in x, stationary bottom and top walls by default,
  driven by a default pressure gradient of -1 Pa/m when neither a gradient nor
  body force is supplied. A specified `lid_velocity`
  adds Couette flow.

An explicitly supplied boundary annotation must match its case. Inlet/outlet,
slip, open, traction and arbitrary prescribed wall profiles are rejected.
A zero initial velocity is currently required. This is not a three-dimensional,
turbulent, compressible, free-surface, curved-domain or general CFD solver.
The numerical pressure is the dynamic/periodic pressure. The imposed linear
streamwise pressure drop is represented by forcing and is not included in the
returned pressure array. Vorticity is the cell-centered diagnostic
`d(velocity_y)/dx - d(velocity_x)/dy`, computed from centered cell velocities
(with one-sided derivatives at outer cells).

## Completion and evidence

`completed` means the integration reached `final_time`. `steady_converged`
means the final measured maximum face-velocity change divided by the actual
time step is at most `solver.tolerance` (in m/s²). These are separate claims;
time completion does not establish a steady solution. The generic `converged`
flag denotes successful time completion. `max_steps` exhaustion returns a
finite partial result with `completed=false` and `termination=max_steps`.
History `residual` is this measured velocity-change rate, not a fabricated
pressure or Navier-Stokes residual. The pressure residual is separately
reported, as are maximum discrete divergence and net boundary volume flux per
unit depth. Up to 100 sampled frames are retained; output cadence may be
coarsened to meet that bound. The last state is always present.

`tests/test_fluids.py` compares Couette velocity against `U*y/H` at three grids
and Poiseuille velocity against `(-dp/dx)*y*(H-y)/(2*mu)` at three grids, with
independent expected values. The Poiseuille wall treatment has a second-order
cell-center error; the test checks the observed refinement ratios. Tests also
check a low-Reynolds-number moving cavity's discrete divergence, zero boundary
flux, cancellation, pressure iteration failure, rejected unsupported inputs,
CFL reduction and honest incomplete/steady status. These checks qualify the
listed canonical cases; they do not constitute general CFD validation.


