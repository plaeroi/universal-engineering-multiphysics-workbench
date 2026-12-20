"""Compare UEMW Re=100 cavity centerline velocity with Ghia et al. (1982).

Run: python scripts/verify_cavity.py
Reference values are factual numerical data independently transcribed from
Sandia SIERRA/Fuego Verification Manual Table 22.1-1, cross-checked against
https://gist.github.com/ivan-pi/3e9326d18a366ffe6a8e5bfda6353219 .
"""

from __future__ import annotations

import json
import math
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from uemw.examples import example  # noqa: E402
from uemw.sdk import Simulation  # noqa: E402

REFERENCE_URL = "https://www.osti.gov/servlets/purl/2547076#page=187"
CROSS_CHECK_URL = "https://gist.github.com/ivan-pi/3e9326d18a366ffe6a8e5bfda6353219"
PAPER_DOI = "https://doi.org/10.1016/0021-9991(82)90058-4"
# Increasing y/L and u/U, Re=100 column of Ghia Table I.
REFERENCE = np.array(
    [
        [0.0000, 0.00000],
        [0.0547, -0.03717],
        [0.0625, -0.04192],
        [0.0703, -0.04775],
        [0.1016, -0.06434],
        [0.1719, -0.10150],
        [0.2813, -0.15662],
        [0.4531, -0.21090],
        [0.5000, -0.20581],
        [0.6172, -0.13641],
        [0.7344, 0.00332],
        [0.8516, 0.23151],
        [0.9531, 0.68717],
        [0.9609, 0.73722],
        [0.9688, 0.78871],
        [0.9766, 0.84123],
        [1.0000, 1.00000],
    ],
    dtype=float,
)
GRIDS = (16, 24, 32)
FINAL_TIME = 20.0
STEADY_RATE_TOLERANCE = 1e-5


def sample_centerline(result: dict[str, Any], stations: Any) -> Any:
    """Use native x=.5 MAC faces; interpolate y including exact wall values."""
    faces = np.asarray(result["fields"]["velocity_x_faces"])
    nx = faces.shape[1] - 1
    if nx % 2:
        raise ValueError("benchmark requires even nx so x=.5 is a native MAC face")
    return np.interp(stations, np.r_[0.0, result["y"], 1.0], np.r_[0.0, faces[:, nx // 2], 1.0])


def verify_interpolation() -> None:
    """Independent linear-field test of the exact extraction used below."""
    y = (np.arange(8) + 0.5) / 8
    result = {"y": y, "fields": {"velocity_x_faces": np.tile(y[:, None], (1, 9))}}
    assert REFERENCE.shape == (17, 2)
    assert np.all(np.diff(REFERENCE[:, 0]) > 0)
    assert REFERENCE[8, 0] == 0.5 and REFERENCE[8, 1] == -0.20581
    np.testing.assert_allclose(sample_centerline(result, REFERENCE[:, 0]), REFERENCE[:, 0], atol=1e-15)


def benchmark() -> list[dict[str, Any]]:
    measurements = []
    for n in GRIDS:
        model = example("fluids")
        model["mesh"] = {"nx": n, "ny": n}
        model["material"] = {"density": 1.0, "dynamic_viscosity": 0.01}
        model["equation"] = {"case": "cavity", "lid_velocity": 1.0}
        model["solver"].update(
            dt=0.005,
            final_time=FINAL_TIME,
            max_steps=10000,
            tolerance=STEADY_RATE_TOLERANCE,
            max_iterations=2000,
            output_interval=200,
        )
        print(f"Running Re100 cavity {n}x{n}, t={FINAL_TIME}, dt<=.005...", flush=True)
        started = time.perf_counter()
        result = Simulation(model).solve()
        wall_time = time.perf_counter() - started
        computed = sample_centerline(result, REFERENCE[:, 0])
        difference = computed - REFERENCE[:, 1]
        # The primary reported norms exclude the two exact imposed wall points.
        # All-point norms are retained too, so inclusion cannot mask the interior error.
        row = {
            "nx": n,
            "ny": n,
            "reynolds_number": 100.0,
            "wall_seconds": wall_time,
            "l2_interior": float(np.sqrt(np.mean(difference[1:-1] ** 2))),
            "linf_interior": float(np.max(np.abs(difference[1:-1]))),
            "l2_all 17": float(np.sqrt(np.mean(difference**2))),
            "linf_all 17": float(np.max(np.abs(difference))),
            "observed_reference_error_order_l2": None,
            "observed_reference_error_order_linf": None,
            "diagnostics": result["diagnostics"],
            "solver_settings": model["solver"],
            "history": result["history"],
            "station_comparisons": [
                {
                    "y_over_L": float(y),
                    "u_reference_over_U": float(reference),
                    "u_computed_over_U": float(actual),
                    "signed_error_over_U": float(error),
                }
                for (y, reference), actual, error in zip(REFERENCE, computed, difference, strict=True)
            ],
        }
        measurements.append(row)
        print(
            f"Finished {n}: {wall_time:.2f}s; interior RMS={row['l2_interior']:.6g}, "
            f"Linf={row['linf_interior']:.6g}; velocity change rate="
            f"{result['diagnostics']['velocity_change_rate']:.6g} m/s^2; "
            f"steady={result['diagnostics']['steady_converged']}",
            flush=True,
        )
    for coarse, fine in zip(measurements, measurements[1:]):
        for norm in ("l2", "linf"):
            fine[f"observed_reference_error_order_{norm}"] = math.log(
                coarse[f"{norm}_interior"] / fine[f"{norm}_interior"]
            ) / math.log(fine["nx"] / coarse["nx"])
    return measurements


def save_reports(measurements: list[dict[str, Any]]) -> bool:
    checks = []

    def check(name: str, passed: bool, actual: Any, expected: str) -> None:
        checks.append({"name": name, "passed": bool(passed), "actual": actual, "expected": expected})

    for row in measurements:
        diag = row["diagnostics"]
        n = row["nx"]
        check(f"n={n} final-time completion", diag["time_completed"], diag["time"], f"{FINAL_TIME} s reached")
        check(f"n={n} mass divergence", diag["max_divergence"] <= 1e-7, diag["max_divergence"], "<=1e-7 1/s")
        check(
            f"n={n} zero boundary volume flux",
            abs(diag["net_boundary_flux"]) <= 1e-12,
            diag["net_boundary_flux"],
            "absolute <=1e-12 m2/s per unit depth",
        )
        check(
            f"n={n} measured steady rate",
            diag["velocity_change_rate"] <= STEADY_RATE_TOLERANCE,
            diag["velocity_change_rate"],
            "<=1e-5 m/s2",
        )
    # Coarse donor-cell grids are qualified only at the stated accuracy gate.
    # This is not a high-accuracy or second-order cavity qualification.
    finest = measurements[-1]
    check(
        "finest interior station RMS gate",
        finest["l2_interior"] <= 0.035,
        finest["l2_interior"],
        "<=.035 of lid speed",
    )
    check(
        "finest interior station Linf gate",
        finest["linf_interior"] <= 0.07,
        finest["linf_interior"],
        "<=.07 of lid speed",
    )
    for coarse, fine in zip(measurements, measurements[1:]):
        for norm in ("l2", "linf"):
            check(
                f"n={coarse['nx']}->{fine['nx']} decreasing {norm} reference error",
                fine[f"{norm}_interior"] < coarse[f"{norm}_interior"],
                fine[f"{norm}_interior"],
                f"<{coarse[f'{norm}_interior']}",
            )
    passed = all(item["passed"] for item in checks)
    payload = {
        "schema_version": "1.0",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "reference": {
            "authors": "U. Ghia, K. N. Ghia, C. T. Shin",
            "year": 1982,
            "title": "High-Re solutions for incompressible flow using the Navier-Stokes equations and a multigrid method",
            "doi": PAPER_DOI,
            "table": "Table I, Re=100 u along vertical centerline",
            "verified_reproduction": REFERENCE_URL,
            "reproduction_table": "SIERRA/Fuego Verification Manual Table 22.1-1, printed page 186",
            "independent_transcription": CROSS_CHECK_URL,
            "accessed_utc_date": "2026-12-15",
        },
        "interpolation_self_test_passed": True,
        "passed": passed,
        "norm_definition": "RMS/Linf on15 interior tabulated stations;17-station norms also retained",
        "acceptance_checks": checks,
        "measurements": measurements,
    }
    folder = ROOT / "docs" / "verification"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "cavity-measurements.json").write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    lines = [
        "# Cavity Re100 reference comparison",
        "",
        f"Executed: {payload['created_utc']}",
        "",
        f"Result: **{'PASS' if passed else 'FAIL'}**; {sum(item['passed'] for item in checks)}/{len(checks)} checks passed.",
        "",
        "## Reference and provenance",
        "",
        "The trusted numerical reference is Ghia, Ghia and Shin (1982), "
        f"[High-Re solutions for incompressible flow using the Navier-Stokes equations and a multigrid method]({PAPER_DOI}), "
        "Journal of Computational Physics 48, 387–411, Table I, Re=100. "
        f"The 17 numerical stations were checked against [Sandia SIERRA/Fuego Verification Manual]({REFERENCE_URL}), "
        "Table 22.1-1 on printed page 186, and an "
        f"[independent Table I transcription]({CROSS_CHECK_URL}). "
        "The primary DOI landing page could not be retrieved in this session; the Sandia reproduction "
        "was retrieved and the Re100 column was cross-checked. The reference is a published numerical "
        "benchmark, not an experimental measurement or an exact analytical solution.",
        "",
        "## Executed method",
        "",
        "Run `python scripts/verify_cavity.py`. Each case uses the public SDK and the implemented "
        "MAC projection with donor-cell convection, centered viscosity and explicit time integration. "
        "The unit square has rho=1 kg/m³, mu=.01 Pa s, a 1 m/s moving top, stationary other walls, "
        "and quiescent initial conditions: Re=rho*U*L/mu=100. "
        f"All cases integrate to {FINAL_TIME:g} s, with dt<=.005 s, max_steps=10000, "
        "max pressure iterations=2000 and output_interval=200. The measured steady-rate criterion "
        "is 1e-5 m/s²; pressure CG uses its separate effective relative tolerance of 1e-10. "
        "Final-time completion and steady convergence remain separately reported.",
        "",
        "The x=.5 vertical centerline is a native horizontal-velocity face on each even grid. "
        "There is no interpolation in x. Linear interpolation in y uses the staggered y cell centers "
        "and exact wall points (y,u)=(0,0),(1,1). An independent synthetic linear-profile self-test "
        "checks this extraction at all 17 reference stations. Primary RMS and maximum norms use "
        "the 15 interior stations; exact imposed wall values cannot dilute them. JSON retains all 17 "
        "station values, errors, histories and both norm definitions. Velocities/errors are normalized "
        "by the 1 m/s lid speed.",
        "",
        "## Measured results",
        "",
        "| Grid | Interior RMS | Interior Linf | p RMS vs reference | p Linf vs reference | Change rate m/s² | Steady criterion | Max divergence 1/s | Wall seconds |",
        "|---|---:|---:|---:|---:|---:|---|---:|---:|",
    ]
    for row in measurements:
        diag = row["diagnostics"]
        p2 = (
            "—"
            if row["observed_reference_error_order_l2"] is None
            else f"{row['observed_reference_error_order_l2']:.4f}"
        )
        pi = (
            "—"
            if row["observed_reference_error_order_linf"] is None
            else f"{row['observed_reference_error_order_linf']:.4f}"
        )
        lines.append(
            f"|{row['nx']}×{row['ny']}|{row['l2_interior']:.7g}|{row['linf_interior']:.7g}|{p2}|{pi}|"
            f"{diag['velocity_change_rate']:.7g}|{diag['steady_converged']}|{diag['max_divergence']:.7g}|{row['wall_seconds']:.4f}|"
        )
    lines += [
        "",
        "The reported error orders compare each coarse grid against the same finite-resolution "
        "published reference. They are observed trends, not formal continuum orders or a Richardson "
        "error estimate. First-order donor-cell numerical diffusion, finite time step, centerline "
        "interpolation, coarse spatial resolution and reference rounding all contribute. No second-order "
        "cavity accuracy is claimed.",
        "",
        "## Station values on finest grid",
        "",
        "|y/L|Ghia u/U|UEMW u/U|Signed error/U|",
        "|---:|---:|---:|---:|",
    ]
    for point in finest["station_comparisons"]:
        lines.append(
            f"|{point['y_over_L']:.4f}|{point['u_reference_over_U']:.5f}|{point['u_computed_over_U']:.7f}|{point['signed_error_over_U']:.7f}|"
        )
    lines += [
        "",
        "## Acceptance scope and limitations",
        "",
        "The declared coarse-grid accuracy gates are finest-grid RMS<=.035U and Linf<=.07U, "
        "with both errors decreasing at each refinement. Each run must reach its final time, "
        "satisfy the measured steady-rate criterion, have maximum discrete divergence<=1e-7/s, "
        "and have absolute net boundary volume flux<=1e-12 m²/s per unit depth. These gates are "
        "a limited reference comparison suitable for this first-order coarse solver; they do not "
        "establish high-accuracy CFD, higher-Reynolds-number performance, turbulence or arbitrary "
        "geometry capability. Actual outcomes and every gate are recorded in `cavity-measurements.json`.",
        "",
        "This report supplements the earlier t=.1 s Re=10 mass-only check. It does not relabel that "
        "earlier unsteady result as a steady cavity benchmark. Timings are single-run wall times "
        "including SDK validation and solve, on the recorded local environment.",
    ]
    if not passed:
        lines += ["", "Failed checks:"] + [
            f"- {item['name']}: actual={item['actual']}; expected {item['expected']}"
            for item in checks
            if not item["passed"]
        ]
    (folder / "cavity-reference.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return passed


def main() -> int:
    verify_interpolation()
    passed = save_reports(benchmark())
    print(f"{'PASS' if passed else 'FAIL'}: docs/verification/cavity-reference.md", flush=True)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
