# Mathematical models

Thermal: div(k grad T) + Q = rho cp dT/dt, with positive conductivity, capacity, SI temperature in Kelvin, and volumetric generation Q. Steady mode sets the time derivative to zero. Scalar capacity and scalar or cellwise isotropic conductivity are supported.

Electrostatics: div(epsilon grad phi) = -rho_e; E = -grad phi. Scalar or cellwise positive permittivity, prescribed potential/normal electric displacement, and insulation are supported. This is electrostatics, with no waves, induction, magnetic fields, or FDTD.

Fluids: div u=0 and du/dt + u dot grad u = -grad p/rho + nu Laplacian(u) + f/rho. Constant density, Newtonian viscosity, 2D rectangles, no-slip cavity or periodic channels. Pressure is gauge-relative; forcing pressure gradient in channels is represented by an equivalent body force. See [fluid formulation](fluid-method.md).

Mechanics: axial bar N=EA(u'-alpha DeltaT), N'+q=0; Euler–Bernoulli beam EI w''''=q under a consistent sign convention. Small-strain linear static uniform sections only. Beam shear deformation, geometric nonlinearities and 2D elasticity are excluded. See [mechanics formulation](structural-method.md).

The SDK reports equivalent von Mises stress as the absolute uniaxial stress at the stated bar element or beam fiber. It does not imply a multidimensional stress solution. Fluid pressure-gradient fields differentiate the reported dynamic pressure; a separately imposed channel driving gradient is not added to these fields.
