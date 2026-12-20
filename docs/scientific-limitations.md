# Scientific limitations

This is a bounded verification-oriented release, not an industrial solver qualification.

- Uniform line/rectangle numerical grids only. No CAD meshing, curved numerical cells, 3D physics, adaptive refinement, external mesh import or anisotropic diffusion tensors.
- Thermal capacity is spatially uniform; conductivity may vary cellwise. No radiation, phase change, nonlinear materials, time-dependent boundaries or full thermal checkpoint resume. Pure Neumann diffusion is rejected.
- Flow is constant-density laminar 2D. Cavity and x-periodic Couette/Poiseuille channels only; no general inlet/outlet, turbulence, compressibility or nonzero user initial flow. Pressure is relative. Donor-cell advection is first-order and diffusive. Cavity mass conservation and Ghia Re100 centerline profiles are checked on three coarse grids; the finest maximum reference error is about 2.36% of lid speed. This does not qualify arbitrary flow predictions.
- Mechanics is static uniform-section 1D bars and Euler–Bernoulli beams. No plane stress/strain, nonlinear materials, buckling, plasticity, large deformation, beam thermal bending or dynamics. Fiber stress requires the requested distance from neutral axis; area and second moment alone do not define an extreme fiber.
- One-way steady thermal-to-bar coupling only. No arbitrary graph coupling, mesh interpolation or two-way convergence loop.
- Color maps/probes interpolate stored samples; vector lengths and deformation factors are visualization scales. Streamlines/tracers integrate the computed field for display and are not coupled particle physics. An extruded view is not a true 3D solution.
- One bounded worker, cooperative cancellation and phase progress. Native direct solves are not interruptible mid-call. Limits are admission/array-storage safeguards, not an OS memory/CPU sandbox. Results persist; interrupted running jobs become FAILED. No resume checkpoints.
- Local single-user service only. No authentication, cloud deployment, external security audit, or remote integration is qualified.
