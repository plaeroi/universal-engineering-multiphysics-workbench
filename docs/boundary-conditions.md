# Boundary conditions

Diffusion requires exactly left/right for a line, and left/right/bottom/top for a rectangle. Each side gets one of `dirichlet` with `value`, `flux` with `value`, `insulated`, or thermal `robin` with positive `h` and `ambient`. `flux` is positive outward: q_n=-k grad(T) dot n for heat; D_n=-epsilon grad(phi) dot n for electricity. A positive source increases total outward flux in steady state. Dirichlet temperature and Robin ambient use Kelvin. SI source units are W/m3 and C/m3. Line integrations assume unit cross-section; 2D integrations assume unit out-of-plane depth.

Corner conditions apply independently to cell faces, avoiding conflicting nodal values. At least one Dirichlet/Robin anchor is required. Pure Neumann data are unsupported even when compatible. No arbitrary time/spatial expressions are evaluated; source and coefficient arrays must match the grid.

Mechanics supports endpoint fixed, prescribed displacement, or force. Beams optionally prescribe rotation or apply moment; distributed load is per length. Underconstraint is rejected. Coupled models use diffusion boundaries at top level and `equation.structural_boundaries` for the bar. Fluid boundaries are selected by `equation.case`; arbitrary inlets/outlets are unsupported and rejected. See domain method documents.
