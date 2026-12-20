"""Independent analytical and conservation evidence for the MAC solver."""

import numpy as np
import pytest

from uemw.fluids import solve


def model(case="couette", n=8, **solver):
    return {
        "physics": "fluids",
        "geometry": {"kind": "rectangle", "length": 1.0, "height": 1.0},
        "mesh": {"nx": n, "ny": n},
        "material": {"density": 1.0, "dynamic_viscosity": 1.0},
        "equation": {
            "case": case,
            "lid_velocity": 0.0 if case == "poiseuille" else 1.0,
            "pressure_gradient": -2.0 if case == "poiseuille" else 0.0,
        },
        "solver": {"dt": 0.05, "final_time": 1.6, "max_steps": 20000, "tolerance": 1e-7, **solver},
    }


@pytest.mark.parametrize("n", [6, 12, 24])
def test_couette_independent_linear_solution(n):
    result = solve(model(n=n))
    exact = result["y"][:, None] * np.ones((1, n))
    assert np.max(np.abs(result["fields"]["velocity_x"] - exact)) < 1e-5
    assert np.max(np.abs(result["fields"]["velocity_y"])) < 1e-12
    assert result["diagnostics"]["max_divergence"] < 1e-10
    assert result["diagnostics"]["completed"]


def test_poiseuille_three_grid_second_order():
    errors = []
    for n in [6, 12, 24]:
        result = solve(model("poiseuille", n=n))
        exact = result["y"][:, None] * (1.0 - result["y"][:, None])
        errors.append(float(np.max(np.abs(result["fields"]["velocity_x"] - exact))))
        assert result["diagnostics"]["max_divergence"] < 1e-10
    assert errors[0] / errors[1] > 3.8
    assert errors[1] / errors[2] > 3.8


def test_cavity_projection_conserves_mass():
    result = solve(model("cavity", n=12, final_time=0.2))
    assert result["diagnostics"]["max_divergence"] < 1e-7
    assert result["diagnostics"]["net_boundary_flux"] == pytest.approx(0.0, abs=1e-12)
    assert np.max(result["fields"]["speed"]) > 0.05
    assert result["metadata"]["x_boundary"] == "walls"
    assert all(np.isfinite(value).all() for value in result["fields"].values())


def test_time_completion_does_not_claim_steady_convergence():
    result = solve(model("cavity", n=8, final_time=0.001))
    assert result["diagnostics"]["completed"]
    assert not result["diagnostics"]["steady_converged"]
    assert result["diagnostics"]["termination"] == "final_time"
    assert result["history"][-1]["velocity_change_rate"] > 1e-7


def test_step_budget_is_reported_and_cfl_reduces_dt():
    result = solve(model(n=12, dt=100.0, final_time=100.0, max_steps=1))
    assert not result["diagnostics"]["completed"]
    assert result["diagnostics"]["termination"] == "max_steps"
    assert result["history"][-1]["dt"] < 0.01


def test_pressure_nonconvergence_is_explicit():
    with pytest.raises(RuntimeError, match="pressure.*converge"):
        solve(model("cavity", n=12, max_iterations=1))


@pytest.mark.parametrize(
    "change",
    [
        {"material": {"density": 0, "dynamic_viscosity": 1}},
        {"material": {"density": 1, "dynamic_viscosity": -1}},
        {"mesh": {"nx": 2, "ny": 8}},
        {"solver": {"dt": float("nan")}},
        {"equation": {"case": "inlet_outlet"}},
        {"boundaries": {"left": {"kind": "inlet", "value": 1}}},
    ],
)
def test_rejects_invalid_or_unsupported_models(change):
    data = model()
    data.update(change)
    with pytest.raises(ValueError):
        solve(data)


def test_cancellation():
    with pytest.raises(RuntimeError, match="cancelled"):
        solve(model(), cancel=lambda: True)


def test_poiseuille_body_acceleration_uses_density_and_no_implicit_gradient():
    data = model("poiseuille", n=12)
    data["geometry"]["length"] = 2.0
    data["material"] = {"density": 2.0, "dynamic_viscosity": 2.0}
    data["equation"] = {"case": "poiseuille", "body_force": [2.0, 0.0]}
    result = solve(data)
    y = result["y"][:, None]
    assert np.max(np.abs(result["fields"]["velocity_x"] - y * (1 - y))) < 0.002
    assert np.mean(result["fields"]["pressure"]) == pytest.approx(0.0, abs=1e-12)


def test_cancellation_during_pressure_iteration():
    calls = 0

    def cancel():
        nonlocal calls
        calls += 1
        return calls > 3

    with pytest.raises(RuntimeError, match="cancelled"):
        solve(model("cavity", n=12), cancel=cancel)
