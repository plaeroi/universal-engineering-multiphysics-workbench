"""Reproduce independent analytical verification through the public UEMW SDK.

Run from the checkout: python scripts/verify_science.py
Only this script's Markdown/JSON reports are written. A failed criterion causes
an exit code of one after both reports have been saved for inspection.
"""

from __future__ import annotations

import json
import math
import os
import platform
import sys
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import scipy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from uemw.examples import example  # noqa: E402
from uemw.sdk import Simulation  # noqa: E402

GRIDS = (8, 16, 32)
ROWS: list[dict[str, Any]] = []
CHECKS: list[dict[str, Any]] = []


def criterion(name: str, actual: float, limit: float, minimum: bool = False) -> None:
    CHECKS.append(
        {
            "name": name,
            "actual": actual,
            "limit": limit,
            "comparison": ">=" if minimum else "<=",
            "passed": bool(np.isfinite(actual) and (actual >= limit if minimum else actual <= limit)),
        }
    )


def errors(actual: Any, exact: Any) -> dict[str, float]:
    difference = np.asarray(actual) - np.asarray(exact)
    return {"l2": float(np.sqrt(np.mean(difference**2))), "linf": float(np.max(np.abs(difference)))}


def run(
    model: dict[str, Any], case: str, field: str, exact: Any, profile_memory: bool = False
) -> tuple[dict[str, Any], dict[str, Any]]:
    if profile_memory:
        tracemalloc.start()
    started = time.perf_counter()
    try:
        result = Simulation(model).solve()
        elapsed = time.perf_counter() - started
        peak = tracemalloc.get_traced_memory()[1] if profile_memory else None
    finally:
        if profile_memory:
            tracemalloc.stop()
    expected = exact(result) if callable(exact) else exact
    row = {
        "physics": model["physics"],
        "case": case,
        "nx": model["mesh"]["nx"],
        "ny": model["mesh"].get("ny", 1),
        "field": field,
        "units": result["units"][field],
        **errors(result["fields"][field], expected),
        "observed_order_l2": None,
        "observed_order_linf": None,
        "wall_seconds": elapsed,
        "python_tracked_peak_bytes": peak,
        "metrics": {},
    }
    ROWS.append(row)
    return result, row


def record_balance(result: dict[str, Any], row: dict[str, Any], tolerance: float = 1e-8) -> None:
    diag = result["diagnostics"]
    metrics = row["metrics"]
    metrics.update(
        balance_error=float(diag["balance_error"]),
        integrated_source=float(diag["integrated_source"]),
        outward_flux_sum=float(sum(diag["outward_boundary_flux"].values())),
        outward_boundary_flux=diag["outward_boundary_flux"],
        storage_rate=float(diag["storage_rate"]),
        relative_linear_residual=float(diag["relative_residual"]),
    )
    criterion(f"{row['case']} n={row['nx']} discrete balance", abs(diag["balance_error"]), tolerance)


def line_model(physics: str, n: int) -> dict[str, Any]:
    model = example(physics)
    model["geometry"] = {"kind": "line", "length": 1.0}
    model["mesh"] = {"nx": n, "ny": 1}
    model["solver"].update(method="steady", linear_method="direct", tolerance=1e-10)
    model["boundaries"] = {side: {"kind": "dirichlet", "value": 0.0} for side in ("left", "right")}
    return model


def diffusion_benchmarks() -> None:
    for n in GRIDS:
        model = line_model("thermal", n)
        model["material"] = {"conductivity": 2.0, "density": 1.0, "specific_heat": 1.0}
        model["boundaries"]["left"]["value"] = 300.0
        model["boundaries"]["right"]["value"] = 400.0
        result, row = run(model, "thermal_linear_slab", "temperature", lambda r: 300 + 100 * r["x"][None, :])
        record_balance(result, row)
        criterion(f"thermal linear n={n} Linf", row["linf"], 1e-9)
        model["equation"]["source"] = 20.0
        result, row = run(
            model,
            "thermal_source_slab",
            "temperature",
            lambda r: 300 + 100 * r["x"][None, :] + 5 * r["x"][None, :] * (1 - r["x"][None, :]),
        )
        record_balance(result, row)
        model = line_model("thermal", n)
        model["material"] = {"conductivity": 1.0, "density": 1.0, "specific_heat": 1.0}
        x = (np.arange(n) + 0.5) / n
        model["initial"] = {"value": np.sin(np.pi * x)[None, :].tolist()}
        model["solver"].update(method="crank_nicolson", dt=0.0005, final_time=0.02, output_interval=10)
        result, row = run(
            model,
            "thermal_transient_sine",
            "temperature",
            lambda r: np.exp(-(np.pi**2) * 0.02) * np.sin(np.pi * r["x"])[None, :],
        )
        record_balance(result, row)
        row["metrics"].update(final_time=result["diagnostics"]["final_time"], dt=0.0005)
        criterion(f"thermal transient n={n} final time", abs(result["frames"][-1]["time"] - 0.02), 1e-12)
        model = line_model("electrostatics", n)
        model["material"] = {"permittivity": 8.8541878128e-12}
        model["boundaries"]["left"]["value"] = 100.0
        result, row = run(
            model, "electric_parallel_plate", "potential", lambda r: 100 * (1 - r["x"])[None, :]
        )
        record_balance(result, row, 1e-17)
        row["metrics"]["electric_field_linf"] = errors(result["fields"]["electric_field_x"], 100)["linf"]
        criterion(f"parallel plate n={n} potential Linf", row["linf"], 1e-9)
        criterion(f"parallel plate n={n} field Linf", row["metrics"]["electric_field_linf"], 1e-8)
        model["boundaries"]["left"]["value"] = 0.0
        model["equation"]["charge_density"] = 2 * model["material"]["permittivity"]
        result, row = run(
            model, "electric_charged_slab_gauss", "potential", lambda r: (r["x"] * (1 - r["x"]))[None, :]
        )
        record_balance(result, row, 1e-20)
        expected_charge = 2 * model["material"]["permittivity"]
        row["metrics"]["analytic_total_charge"] = expected_charge
        row["metrics"]["gauss_continuum_charge_error"] = abs(
            row["metrics"]["outward_flux_sum"] - expected_charge
        )
        row["metrics"]["electric_field_linf"] = errors(
            result["fields"]["electric_field_x"], (2 * result["x"] - 1)[None, :]
        )["linf"]
        criterion(f"charged slab n={n} Gauss law", row["metrics"]["gauss_continuum_charge_error"], 1e-20)
        for physics in ("thermal", "electrostatics"):
            model = example(physics)
            model["mesh"] = {"nx": n, "ny": n}
            model["material"] = {"conductivity" if physics == "thermal" else "permittivity": 1.0}
            xx, yy = np.meshgrid(x, x)
            reference = np.sin(np.pi * xx) * np.sin(np.pi * yy)
            model["equation"] = {
                "source" if physics == "thermal" else "charge_density": (2 * np.pi**2 * reference).tolist()
            }
            model["boundaries"] = {
                side: {"kind": "dirichlet", "value": 0.0} for side in ("left", "right", "bottom", "top")
            }
            field = "temperature" if physics == "thermal" else "potential"
            result, row = run(model, f"{physics}_mms_2d", field, reference, profile_memory=n == 32)
            record_balance(result, row)
            row["metrics"]["continuum_total_source"] = 8.0
            row["metrics"]["source_quadrature_error"] = abs(row["metrics"]["integrated_source"] - 8.0)


def structural_benchmarks() -> None:
    young, area, inertia, length, tip, distributed = 200e9, 0.003, 5e-6, 2.0, 1200.0, 600.0
    for n in GRIDS:
        for case in ("bar_tip", "beam_tip", "beam_uniform"):
            model = example("structural")
            model["geometry"] = {"kind": "line", "length": length}
            model["mesh"] = {"nx": n, "ny": 1}
            model["material"] = {"young_modulus": young, "area": area, "second_moment": inertia}
            model["equation"] = {"kind": "bar" if case == "bar_tip" else "beam"}
            model["boundaries"] = {"left": {"kind": "fixed"}, "right": {"kind": "force", "value": tip}}
            if case == "beam_uniform":
                model["boundaries"].pop("right")
                model["equation"]["distributed_load"] = distributed

                def reference(r):
                    return (
                        distributed
                        * r["x"] ** 2
                        * (6 * length**2 - 4 * length * r["x"] + r["x"] ** 2)
                        / (24 * young * inertia)
                    )

                total_force, total_moment = distributed * length, distributed * length**2 / 2
            elif case == "beam_tip":

                def reference(r):
                    return tip * r["x"] ** 2 * (3 * length - r["x"]) / (6 * young * inertia)

                total_force, total_moment = tip, tip * length
            else:

                def reference(r):
                    return tip * r["x"] / (young * area)

                total_force, total_moment = tip, 0.0
            result, row = run(
                model, case, "displacement", reference, profile_memory=case == "beam_uniform" and n == 32
            )
            row["metrics"].update(
                force_balance=float(np.sum(result["fields"]["reaction"]) + total_force),
                tip_displacement=float(result["fields"]["displacement"][-1]),
                relative_linear_residual=result["diagnostics"]["relative_residual"],
            )
            criterion(f"{case} n={n} displacement Linf", row["linf"], 1e-10)
            criterion(f"{case} n={n} force equilibrium", abs(row["metrics"]["force_balance"]), 1e-3)
            if case != "bar_tip":
                moment_balance = float(
                    np.sum(result["fields"]["reaction_moment"])
                    + np.sum(result["fields"]["reaction"] * result["x"])
                    + total_moment
                )
                row["metrics"]["moment_balance"] = moment_balance
                mids = 0.5 * (result["x"][:-1] + result["x"][1:])
                moment_exact = (
                    tip * (length - mids) if case == "beam_tip" else distributed * (length - mids) ** 2 / 2
                )
                row["metrics"]["bending_moment_linf"] = errors(
                    result["fields"]["bending_moment"], moment_exact
                )["linf"]
                criterion(f"{case} n={n} moment equilibrium", abs(moment_balance), 1e-3)
            else:
                row["metrics"]["stress_linf"] = errors(result["fields"]["stress"], tip / area)["linf"]


def coupled_benchmarks() -> None:
    young, alpha, delta = 200e9, 12e-6, 50.0
    for n in GRIDS:
        for restrained in (False, True):
            model = example("coupled")
            model["mesh"] = {"nx": n, "ny": 1}
            model["geometry"] = {"kind": "line", "length": 2.0}
            model["material"].update(
                young_modulus=young, thermal_expansion=alpha, reference_temperature=300.0, area=0.003
            )
            model["boundaries"] = {side: {"kind": "dirichlet", "value": 350.0} for side in ("left", "right")}
            model["equation"]["structural_boundaries"] = {
                "left": {"kind": "fixed"},
                "right": {"kind": "fixed"} if restrained else {"kind": "force", "value": 0.0},
            }
            case = "coupled_restrained" if restrained else "coupled_free"
            result, row = run(
                model,
                case,
                "displacement",
                lambda r: 0 * r["x"] if restrained else alpha * delta * r["x"],
                profile_memory=restrained and n == 32,
            )
            row["metrics"].update(
                stress_linf=errors(result["fields"]["stress"], -young * alpha * delta if restrained else 0.0)[
                    "linf"
                ],
                force_balance=float(np.sum(result["fields"]["reaction"])),
                left_reaction=float(result["fields"]["reaction"][0]),
                right_reaction=float(result["fields"]["reaction"][-1]),
                temperature_linf=errors(result["fields"]["temperature"], 350.0)["linf"],
                thermal_balance_error=result["diagnostics"]["thermal"]["balance_error"],
            )
            criterion(f"{case} n={n} displacement Linf", row["linf"], 1e-10)
            criterion(f"{case} n={n} stress Linf Pa", row["metrics"]["stress_linf"], 1e-2)
            criterion(f"{case} n={n} force equilibrium", abs(row["metrics"]["force_balance"]), 1e-5)
            criterion(f"{case} n={n} heat balance", abs(row["metrics"]["thermal_balance_error"]), 1e-7)


def fluid_benchmarks() -> None:
    for n in (6, 12, 24):
        for case in ("couette", "poiseuille"):
            model = example("fluids")
            model["mesh"] = {"nx": n, "ny": n}
            model["material"] = {"density": 1.0, "dynamic_viscosity": 1.0}
            model["equation"] = {
                "case": case,
                "lid_velocity": 0.0 if case == "poiseuille" else 1.0,
                "pressure_gradient": -2.0 if case == "poiseuille" else 0.0,
            }
            model["solver"].update(dt=0.05, final_time=1.6, max_steps=20000, tolerance=1e-7)

            def reference(r):
                return r["y"][:, None] * (1 - r["y"][:, None]) if case == "poiseuille" else r["y"][:, None]

            result, row = run(model, case, "velocity_x", reference)
            row["metrics"].update(
                {
                    key: result["diagnostics"][key]
                    for key in (
                        "max_divergence",
                        "net_boundary_flux",
                        "pressure_residual",
                        "steps",
                        "time",
                        "steady_converged",
                        "velocity_change_rate",
                        "time_completed",
                        "termination",
                        "max_cfl",
                    )
                }
            )
            criterion(f"{case} n={n} mass divergence", result["diagnostics"]["max_divergence"], 1e-8)
            criterion(f"{case} n={n} completed", float(not result["diagnostics"]["time_completed"]), 0)
            if case == "couette":
                criterion(f"couette n={n} Linf", row["linf"], 1e-5)
    model = example("fluids")
    # This checks conservation only. No independent cavity velocity reference is claimed.
    result, row = run(model, "cavity_low_re_mass_only", "divergence", 0.0, profile_memory=True)
    row["metrics"].update(
        {
            key: result["diagnostics"][key]
            for key in (
                "max_divergence",
                "net_boundary_flux",
                "pressure_residual",
                "steps",
                "time",
                "steady_converged",
                "velocity_change_rate",
                "time_completed",
                "termination",
                "max_cfl",
            )
        }
    )
    row["metrics"]["reynolds_number_lid_height"] = 10.0
    criterion("cavity max divergence", result["diagnostics"]["max_divergence"], 1e-7)
    criterion("cavity boundary volume flux", abs(result["diagnostics"]["net_boundary_flux"]), 1e-12)
    criterion("cavity completed", float(not result["diagnostics"]["time_completed"]), 0)


def compute_orders() -> None:
    convergent = {
        "thermal_source_slab",
        "thermal_transient_sine",
        "thermal_mms_2d",
        "electrostatics_mms_2d",
        "electric_charged_slab_gauss",
        "poiseuille",
    }
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in ROWS:
        groups.setdefault(row["case"], []).append(row)
    for case, group in groups.items():
        if case not in convergent:
            continue
        for old, new in zip(group, group[1:]):
            for norm in ("l2", "linf"):
                order = math.log(old[norm] / new[norm]) / math.log(new["nx"] / old["nx"])
                new[f"observed_order_{norm}"] = order
                criterion(f"{case} n={old['nx']}->{new['nx']} {norm} order", order, 1.85, minimum=True)


def number(value: Any) -> str:
    return "—" if value is None else f"{value:.6g}"


def reports(environment: dict[str, Any]) -> dict[str, Any]:
    passed = all(check["passed"] for check in CHECKS)
    payload = {
        "schema_version": "1.0",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "environment": environment,
        "passed": passed,
        "case_count": len(ROWS),
        "checks": CHECKS,
        "measurements": ROWS,
        "notes": [
            "L2 is RMS over sampled cell centers or nodes; Linf is maximum absolute error.",
            "Orders omitted for roundoff-limited exact nodal/linear fields and the finite-time Couette transient.",
            "Python tracemalloc peaks are not process RSS or full native-library memory.",
            "Single-run instrumented timings are descriptive, not comparative performance claims.",
            "Cavity errors are divergence versus zero, not velocity validation against a benchmark.",
        ],
    }
    report_dir = ROOT / "docs" / "verification"
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "measurements.json").write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    lines = [
        "# UEMW 0.1.0 scientific verification",
        "",
        f"Generated: {payload['created_utc']}",
        "",
        f"Result: **{'PASS' if passed else 'FAIL'}**; {len(ROWS)} executed cases, "
        f"{sum(c['passed'] for c in CHECKS)}/{len(CHECKS)} acceptance checks passed.",
        "",
        "Run `python scripts/verify_science.py` from the checkout. The script uses the public "
        "`Simulation` SDK with newly constructed inputs and independent analytical formulae. "
        "It saves this report and `measurements.json`, and exits unsuccessfully if a criterion fails.",
        "",
        "## Environment and measurement scope",
        "",
        f"- OS: {environment['platform']}",
        f"- Python: {environment['python']}",
        f"- CPU identifier: {environment['cpu_identifier']}; logical processors: {environment['logical_cpu_count']}",
        f"- NumPy: {environment['numpy']}; SciPy: {environment['scipy']}",
        "",
        "Wall times include SDK validation and complete solve/result construction. Imports occur before "
        "timing. Each case runs once; representative memory cases run with tracemalloc enabled, which "
        "adds timing overhead. Peak values measure Python-tracked allocations, including allocations "
        "reported by NumPy; they exclude untracked native allocations and are not total resident memory. "
        "No other operating systems or hardware were executed by this script.",
        "",
        "## Independent references and interpretation",
        "",
        "All grids are uniform. L2 is the square root of the mean squared error over sampled points; "
        "Linf is the largest absolute error. Observed order is log(error coarse/error fine)/log(h coarse/h fine). "
        "It is omitted where exact discrete reproduction/roundoff or residual finite-time transients make it misleading.",
        "",
        "- Thermal linear slab: T=300+100x K. Uniform-source slab: T=300+100x+5x(1-x) K, "
        "k=2 W/(m K), source=20 W/m³. Both have L=1 m and prescribed endpoint temperatures.",
        "- Thermal transient: T=exp(-pi²t)sin(pi x), alpha=1 m²/s, zero endpoint temperatures, "
        "t=0.02 s; Crank–Nicolson dt=0.0005 s is fixed for all three grids. Observed refinement "
        "therefore measures combined space/time error, with time error small at these grids.",
        "- Thermal/electric 2D manufactured field: sin(pi x)sin(pi y), unit coefficient, source "
        "2pi² sin(pi x)sin(pi y), unit square, zero boundary values. Its continuum integrated "
        "source is 8; the discrete center-quadrature source differs and is reported separately.",
        "- Parallel plate: phi=100(1-x) V, E_x=100 V/m, epsilon=8.8541878128e-12 F/m. "
        "Charged slab: phi=x(1-x) V, E_x=2x-1 V/m, rho=2epsilon C/m³, so total outward "
        "electric flux equals 2epsilon per unit cross-section. Gauss checks use the solver's "
        "boundary integrals and independently known total charge.",
        "- Axial bar: u=Fx/(EA). Cantilever tip load: w=Fx²(3L-x)/(6EI). Uniform cantilever "
        "load: w=qx²(6L²-4Lx+x²)/(24EI). E=200 GPa, A=.003 m², I=5e-6 m⁴, L=2 m, "
        "F=1200 N, q=600 N/m. Displacement errors use nodes; these polynomial nodal values are "
        "exactly reproduced to floating-point precision, which does not prove continuum beam accuracy "
        "for arbitrary geometry. Force and moment equilibrium are independently summed.",
        "- Coupled uniform heating: 350 K from the thermal solve, reference 300 K, alpha=12e-6/K. "
        "Free bar: u=alpha*50*x and stress=0. Two-end restraint: u=0 and stress=-E*alpha*50=-120 MPa. "
        "Thermal balance, stresses and support force equilibrium are checked.",
        "- Couette: u=y at t=1.6 s, compared with its infinite-time linear reference; residual startup "
        "transient remains about 1e-7 m/s and does not demonstrate a spatial convergence order. "
        "Poiseuille: u=y(1-y), mu=rho=1, dp/dx=-2 Pa/m; t=1.6 s, grids 6/12/24. "
        "Both use periodic x and stationary bottom; Couette has a moving top. The remaining "
        "startup transient is small compared with Poiseuille discretization error.",
        "- Cavity: Re=10, 24x24, lid speed=1 m/s, rho=1 kg/m³, mu=.1 Pa s, dt=.001 s, "
        "final time=.1 s. This is an unsteady conservation check; no independent cavity velocity "
        "reference or steady-state convergence is claimed.",
        "",
        "## Error and timing measurements",
        "",
        "| Case | nx×ny | Field | L2 | Linf | p(L2) | p(Linf) | Wall s | Tracked peak MiB |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in ROWS:
        peak = row["python_tracked_peak_bytes"]
        lines.append(
            f"| {row['case']} | {row['nx']}×{row['ny']} | {row['field']} ({row['units']}) | "
            f"{number(row['l2'])} | {number(row['linf'])} | {number(row['observed_order_l2'])} | "
            f"{number(row['observed_order_linf'])} | {number(row['wall_seconds'])} | "
            f"{number(peak / 2**20 if peak is not None else None)} |"
        )
    lines += [
        "",
        "## Conservation and equilibrium",
        "",
        "`balance_error = outward boundary flux - integrated source + storage_rate`. "
        "In 1D the thermal/electric integrals are W/m² and C/m² (unit cross-sectional area); "
        "in 2D they are W/m and C/m (unit depth). "
        "Fluid divergence is 1/s; net boundary volume flux is m²/s per unit depth. "
        "Structural force and moment balances are N and N m. Full boundary/source/storage values "
        "and all checks appear in the JSON file.",
        "",
        "| Case | n | Diffusion balance | Force balance | Moment balance | Max divergence | Net volume flux |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in ROWS:
        metrics = row["metrics"]
        lines.append(
            f"| {row['case']} | {row['nx']} | {number(metrics.get('balance_error', metrics.get('thermal_balance_error')))} | "
            f"{number(metrics.get('force_balance'))} | {number(metrics.get('moment_balance'))} | "
            f"{number(metrics.get('max_divergence'))} | {number(metrics.get('net_boundary_flux'))} |"
        )
    cavity = next(row for row in ROWS if row["case"] == "cavity_low_re_mass_only")
    lines += [
        "",
        f"Cavity final status: time_completed={cavity['metrics']['time_completed']}, "
        f"steady_converged={cavity['metrics']['steady_converged']}, "
        f"velocity change rate={number(cavity['metrics']['velocity_change_rate'])} m/s²; "
        f"pressure residual={number(cavity['metrics']['pressure_residual'])}. "
        "Final-time completion is separate from steady convergence.",
        "",
        "## Acceptance and limitations",
        "",
        "Thresholds are explicit in the script and every actual value, comparison and outcome is saved in "
        "`measurements.json`. Refining source/MMS/transient/Poiseuille cases require both L2 and Linf "
        "orders >=1.85. Linear/exact nodal cases require absolute error bounds; conservation and "
        "equilibrium use dimensional absolute tolerances. These numerical checks qualify the listed "
        "constant-property structured cases. They are not experimental validation, a general CFD "
        "qualification, curved geometry verification, 2D elasticity verification, buckling or turbulence "
        "evidence. No unsupported solver capability is inferred.",
    ]
    failures = [check for check in CHECKS if not check["passed"]]
    if failures:
        lines += ["", "Failed checks:"] + [
            f"- {check['name']}: {check['actual']} {check['comparison']} {check['limit']} failed"
            for check in failures
        ]
    (report_dir / "v0.1.0-scientific-verification.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return payload


def cpu_identifier() -> str:
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        ) as key:
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
    except (ImportError, OSError):
        return platform.processor() or os.environ.get("PROCESSOR_IDENTIFIER", "unavailable")


def main() -> int:
    # Import each solver before timing to exclude one-time module import costs.
    import uemw.coupling  # noqa: F401
    import uemw.diffusion  # noqa: F401
    import uemw.fluids  # noqa: F401
    import uemw.structural  # noqa: F401

    ROWS.clear()
    CHECKS.clear()
    environment = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "cpu_identifier": cpu_identifier(),
        "logical_cpu_count": os.cpu_count(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
    }
    for name, benchmark in (
        ("diffusion", diffusion_benchmarks),
        ("structural", structural_benchmarks),
        ("coupled", coupled_benchmarks),
        ("fluids", fluid_benchmarks),
    ):
        print(f"Running {name} analytical cases...", flush=True)
        benchmark()
    compute_orders()
    payload = reports(environment)
    print(
        f"{'PASS' if payload['passed'] else 'FAIL'}: {len(ROWS)} cases, {len(CHECKS)} checks. "
        "Reports: docs/verification/v0.1.0-scientific-verification.md and measurements.json",
        flush=True,
    )
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
