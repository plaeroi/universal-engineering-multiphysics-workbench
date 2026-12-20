# Line structural mechanics

The structural solver uses sparse finite elements on a uniform line of length
`geometry.length` in metres. `mesh.nx` is the number of elements (1 to 10,000);
the result has `nx+1` nodes. `geometry.kind` must be `line`, with `mesh.ny=1`.
These methods describe static, small-displacement, linear elastic mechanics of
a uniform section. They do not solve plane stress, plane strain, solid mechanics,
shear deformation, geometric nonlinearity, vibration, buckling, or plasticity.

## Axial bar

Set `equation.kind="bar"`, `material.young_modulus` in Pa and `material.area`
in square metres. Linear two-node elements solve

`-(E A (u' - alpha (T-Tref)))' = q`.

`equation.distributed_load` is a uniform axial load in N/m, positive along the
line coordinate. Consistent element loads are `q h [1/2, 1/2]`. Positive stress
means tension. Displacement is nodal, while strain, thermal strain and stress
are element averages. Mechanical stress is `E (strain-thermal_strain)`.

Thermal expansion uses `material.thermal_expansion` in 1/K (default 0),
`material.reference_temperature` in K (default 293.15), and
`equation.temperature` in K. Temperature may be a scalar, an array of `nx`
computed cell/element temperatures, or an array of `nx+1` nodal temperatures.
Nodal temperatures are averaged over each element, which exactly integrates a
linearly varying temperature eigenstrain. Thermal equivalent nodal loads are
`E A alpha (T-Tref) [-1, 1]`. Supplying Celsius with a matching Celsius reference
gives the same difference, but the common application convention is SI kelvin.

## Euler–Bernoulli beam

Set `equation.kind="beam"` and supply positive `material.second_moment` in m^4,
as well as Young's modulus and area. Each node has transverse displacement
`w` and rotation `theta=dw/dx`. Cubic Hermite elements solve `E I w''''=q`.
Positive loads, transverse displacement and rotations follow the positive
transverse axis and its derivative. Distributed load is uniform in N/m, with
consistent element load vector `q h [1/2, h/12, 1/2, -h/12]`.

Displacement, rotation, force reaction and moment reaction are nodal. Bending
moment, shear force and curvature are evaluated at element midpoints. Internal
forces are recovered using element equilibrium with the distributed load:
if `s=ke de-fe`, then at local position `z`,
`M(z)=-s[1]+s[0] z+q z^2/2`, `V(z)=-s[0]-q z`.
This convention gives positive `M=EI w''` for a positive cantilever tip load.
The recovered field respects element load equilibrium, including the quadratic
moment contribution from a uniform load.

Beam strain and stress refer to the longitudinal fiber at signed transverse
distance `material.fiber_distance` in metres from the neutral axis:
`strain=-fiber_distance*M/(EI)`, `stress=E*strain`.
The default is zero, meaning the neutral axis. Area and second moment do not
determine the outer fiber distance for an arbitrary cross section, so these
fields must not be interpreted as peak section stress without supplying that
distance. Beam thermal loading is rejected: a single temperature along the
line does not provide the through-section thermal gradient needed for bending.

## Boundary conditions

Only `boundaries.left` and `.right` are accepted. Missing endpoints are natural
zero-force boundaries, and all force values are signed in the global positive
axis, on either endpoint; there is no outward-normal sign conversion.

| Kind | Bar | Beam |
| --- | --- | --- |
| `fixed` | `u=0` | `w=0, theta=0` (clamp) |
| `displacement` | `u=value` | `w=value`, optionally `theta=rotation`; otherwise rotation is free (pin/roller) |
| `force` | endpoint axial force `value` in N | endpoint transverse force `value` in N and optional `moment` in N m |

Nonzero prescribed displacement is imposed by partitioning the original
stiffness; reactions use the original unmodified system `K d-f`. Only
constrained degrees of freedom have reaction values. A bar needs at least one
prescribed displacement. Beam constraints must remove both rigid translation
and rigid rotation, verified by the rank of constrained rigid-body modes before
the sparse solve. Thus one pinned endpoint alone is rejected, while a clamp or
two endpoint pins is sufficient. Thermal expansion also requires a reference
displacement; a stress-free expanding bar is represented by one fixed endpoint
and one free endpoint.

## Evidence and output

`tests/test_structural.py` compares displacement, rotation, stress, reactions
and internal forces against closed-form axial tip-load, uniform-load,
prescribed displacement, free/restrained thermal expansion, cantilever and
simply supported beam solutions. It also checks sparse stiffness symmetry,
rigid translation, finite outputs, cancellation and unsupported configurations.
These are line-element benchmarks, not evidence for multidimensional solids.

The result follows the common solver contract: `fields`, `units`, nodal `x`,
`y=[0]`, `diagnostics`, `history`, `frames`, and `metadata`. A static solve has
no time frames. `metadata.field_locations` identifies nodal and element arrays;
elements lie halfway between adjacent `x` coordinates. `relative_residual`
uses only unconstrained equilibrium equations and scales their Euclidean norm
by the larger norm of the applied equivalent load and `K d`. `force_balance`
is the sum of support force reactions and actual external forces; thermal
equivalent nodal forces are internal and cancel globally. Diagnostics describe
the computed sparse direct solve, with no synthetic iteration curve. Resource
limits and cancellation are checked before and after the direct solve; a
running SciPy factorization is not interruptible in its interior.
