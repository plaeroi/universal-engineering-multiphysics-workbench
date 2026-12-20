# Thermal–structural coupling

One-way steady temperature-to-axial-bar coupling is implemented. First solve actual thermal conduction; stop if its solve fails. Transfer Kelvin cell values directly to identical bar elements on the same line domain. The bar uses thermal eigenstrain alpha*(T-reference_temperature) in its load vector and stress recovery.

Required material values include conductivity, young_modulus, area, thermal_expansion and reference_temperature. The first two temperature parameters are never invented. `equation.structural_boundaries` specifies independent mechanical constraints. Free expansion gives u(L)=alpha DeltaT L with zero stress. A fully restrained uniform bar gives u=0 and stress=-E alpha DeltaT. Both are independently tested. Temperature and mechanical fields retain different sample coordinates in `metadata.field_coordinates`.

The adapter records field dependencies, order, transfer and source diagnostics. Its acyclic one-way graph does not require fixed-point iterations; iterative coupling convergence is not claimed. Failed upstream sources do not produce mechanical fields. No FSI, conjugate heat transfer, electrothermal or dynamic thermoelastic coupling is implemented.
