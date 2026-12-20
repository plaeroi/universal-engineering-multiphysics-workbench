# Cavity Re100 reference comparison

Executed: 2026-12-15T14:35:10.998515+00:00

Result: **PASS**; 18/18 checks passed.

## Reference and provenance

The trusted numerical reference is Ghia, Ghia and Shin (1982), [High-Re solutions for incompressible flow using the Navier-Stokes equations and a multigrid method](https://doi.org/10.1016/0021-9991(82)90058-4), Journal of Computational Physics 48, 387–411, Table I, Re=100. The 17 numerical stations were checked against [Sandia SIERRA/Fuego Verification Manual](https://www.osti.gov/servlets/purl/2547076#page=187), Table 22.1-1 on printed page 186, and an [independent Table I transcription](https://gist.github.com/ivan-pi/3e9326d18a366ffe6a8e5bfda6353219). The primary DOI landing page could not be retrieved in this session; the Sandia reproduction was retrieved and the Re100 column was cross-checked. The reference is a published numerical benchmark, not an experimental measurement or an exact analytical solution.

## Executed method

Run `python scripts/verify_cavity.py`. Each case uses the public SDK and the implemented MAC projection with donor-cell convection, centered viscosity and explicit time integration. The unit square has rho=1 kg/m³, mu=.01 Pa s, a 1 m/s moving top, stationary other walls, and quiescent initial conditions: Re=rho*U*L/mu=100. All cases integrate to 20 s, with dt<=.005 s, max_steps=10000, max pressure iterations=2000 and output_interval=200. The measured steady-rate criterion is 1e-5 m/s²; pressure CG uses its separate effective relative tolerance of 1e-10. Final-time completion and steady convergence remain separately reported.

The x=.5 vertical centerline is a native horizontal-velocity face on each even grid. There is no interpolation in x. Linear interpolation in y uses the staggered y cell centers and exact wall points (y,u)=(0,0),(1,1). An independent synthetic linear-profile self-test checks this extraction at all 17 reference stations. Primary RMS and maximum norms use the 15 interior stations; exact imposed wall values cannot dilute them. JSON retains all 17 station values, errors, histories and both norm definitions. Velocities/errors are normalized by the 1 m/s lid speed.

## Measured results

| Grid | Interior RMS | Interior Linf | p RMS vs reference | p Linf vs reference | Change rate m/s² | Steady criterion | Max divergence 1/s | Wall seconds |
|---|---:|---:|---:|---:|---:|---|---:|---:|
|16×16|0.02451556|0.03843071|—|—|1.243227e-07|True|5.603705e-10|17.9052|
|24×24|0.01529457|0.02765811|1.1636|0.8113|2.807977e-07|True|1.557385e-09|46.1857|
|32×32|0.01158892|0.02356541|0.9644|0.5567|4.611556e-07|True|3.844869e-09|43.9778|

The reported error orders compare each coarse grid against the same finite-resolution published reference. They are observed trends, not formal continuum orders or a Richardson error estimate. First-order donor-cell numerical diffusion, finite time step, centerline interpolation, coarse spatial resolution and reference rounding all contribute. No second-order cavity accuracy is claimed.

## Station values on finest grid

|y/L|Ghia u/U|UEMW u/U|Signed error/U|
|---:|---:|---:|---:|
|0.0000|0.00000|0.0000000|0.0000000|
|0.0547|-0.03717|-0.0353451|0.0018249|
|0.0625|-0.04192|-0.0396992|0.0022208|
|0.0703|-0.04775|-0.0440533|0.0036967|
|0.1016|-0.06434|-0.0603541|0.0039859|
|0.1719|-0.10150|-0.0933013|0.0081987|
|0.2813|-0.15662|-0.1401024|0.0165176|
|0.4531|-0.21090|-0.1918370|0.0190630|
|0.5000|-0.20581|-0.1916441|0.0141659|
|0.6172|-0.13641|-0.1449592|-0.0085492|
|0.7344|0.00332|-0.0202454|-0.0235654|
|0.8516|0.23151|0.2177658|-0.0137442|
|0.9531|0.68717|0.6757150|-0.0114550|
|0.9609|0.73722|0.7290062|-0.0082138|
|0.9688|0.78871|0.7830065|-0.0057035|
|0.9766|0.84123|0.8363233|-0.0049067|
|1.0000|1.00000|1.0000000|0.0000000|

## Acceptance scope and limitations

The declared coarse-grid accuracy gates are finest-grid RMS<=.035U and Linf<=.07U, with both errors decreasing at each refinement. Each run must reach its final time, satisfy the measured steady-rate criterion, have maximum discrete divergence<=1e-7/s, and have absolute net boundary volume flux<=1e-12 m²/s per unit depth. These gates are a limited reference comparison suitable for this first-order coarse solver; they do not establish high-accuracy CFD, higher-Reynolds-number performance, turbulence or arbitrary geometry capability. Actual outcomes and every gate are recorded in `cavity-measurements.json`.

This report supplements the earlier t=.1 s Re=10 mass-only check. It does not relabel that earlier unsteady result as a steady cavity benchmark. Timings are single-run wall times including SDK validation and solve, on the recorded local environment.
