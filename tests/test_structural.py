"""Independent mechanics benchmarks in SI; each expected result is analytical."""

from copy import deepcopy

import numpy as np
import pytest

from uemw.structural import assemble_stiffness, solve


def bar(nx=8):
    return {
        "physics": "structural", "geometry": {"kind": "line", "length": 2.0},
        "mesh": {"nx": nx}, "material": {"young_modulus": 200.0, "area": 3.0},
        "equation": {"kind": "bar"},
        "boundaries": {"left": {"kind": "fixed"}, "right": {"kind": "force", "value": 12.0}},
    }


def beam(nx=8):
    model = bar(nx)
    model["equation"]["kind"] = "beam"
    model["material"]["second_moment"] = 0.5
    model["material"]["fiber_distance"] = 0.2
    return model


def test_axial_tip_force_displacement_stress_and_reaction():
    result = solve(bar())
    np.testing.assert_allclose(result["fields"]["displacement"], 0.02 * result["x"], atol=1e-13)
    np.testing.assert_allclose(result["fields"]["stress"], 4.0, atol=1e-12)
    assert result["fields"]["reaction"][0] == pytest.approx(-12.0)
    assert result["diagnostics"]["relative_residual"] < 1e-10


def test_axial_uniform_load_and_force_equilibrium():
    model = bar()
    model["boundaries"].pop("right")
    model["equation"]["distributed_load"] = 6.0
    result = solve(model)
    x = result["x"]
    np.testing.assert_allclose(result["fields"]["displacement"], 6.0 * x * (4.0 - x) / 1200.0)
    assert sum(result["fields"]["reaction"]) == pytest.approx(-12.0)


def test_prescribed_bar_displacement():
    model = bar()
    model["boundaries"]["right"] = {"kind": "displacement", "value": 0.1}
    result = solve(model)
    np.testing.assert_allclose(result["fields"]["displacement"], result["x"] * 0.05)
    np.testing.assert_allclose(result["fields"]["reaction"][[0, -1]], [-30.0, 30.0])


@pytest.mark.parametrize("nodal", [False, True])
def test_free_thermal_expansion(nodal):
    model = bar()
    model["boundaries"].pop("right")
    model["material"].update(thermal_expansion=0.001, reference_temperature=20.0)
    model["equation"]["temperature"] = [70.0] * (9 if nodal else 8)
    result = solve(model)
    np.testing.assert_allclose(result["fields"]["displacement"], 0.05 * result["x"], atol=1e-13)
    np.testing.assert_allclose(result["fields"]["stress"], 0.0, atol=1e-12)
    np.testing.assert_allclose(result["fields"]["reaction"], 0.0, atol=1e-12)


def test_restrained_thermal_expansion():
    model = bar()
    model["boundaries"]["right"] = {"kind": "fixed"}
    model["material"].update(thermal_expansion=0.001, reference_temperature=20.0)
    model["equation"]["temperature"] = 70.0
    result = solve(model)
    np.testing.assert_allclose(result["fields"]["displacement"], 0.0, atol=1e-14)
    np.testing.assert_allclose(result["fields"]["stress"], -10.0, atol=1e-12)
    np.testing.assert_allclose(result["fields"]["reaction"][[0, -1]], [30.0, -30.0])


def test_cantilever_beam_tip_load():
    result = solve(beam())
    x = result["x"]
    np.testing.assert_allclose(result["fields"]["displacement"], 12 * x**2 * (6 - x) / 600, atol=1e-11)
    np.testing.assert_allclose(result["fields"]["rotation"], 12 * x * (4 - x) / 200, atol=1e-11)
    mids = (x[:-1] + x[1:]) / 2
    np.testing.assert_allclose(result["fields"]["bending_moment"], 12 * (2 - mids), atol=1e-9)
    np.testing.assert_allclose(result["fields"]["shear_force"], 12, atol=1e-9)
    assert result["fields"]["reaction"][0] == pytest.approx(-12)
    assert result["fields"]["reaction_moment"][0] == pytest.approx(-24)


def test_cantilever_beam_uniform_load():
    model = beam()
    model["boundaries"].pop("right")
    model["equation"]["distributed_load"] = 6.0
    result = solve(model)
    x = result["x"]
    np.testing.assert_allclose(result["fields"]["displacement"], x**2 * (24 - 8*x + x**2) / 400, atol=1e-11)
    mids = (x[:-1] + x[1:]) / 2
    np.testing.assert_allclose(result["fields"]["bending_moment"], 3 * (2 - mids)**2, atol=1e-9)
    np.testing.assert_allclose(result["fields"]["shear_force"], 6 * (2 - mids), atol=1e-9)
    assert sum(result["fields"]["reaction"]) == pytest.approx(-12)
    assert result["fields"]["reaction_moment"][0] == pytest.approx(-12)


def test_simply_supported_beam_and_tip_moment():
    model = beam()
    model["boundaries"] = {"left": {"kind": "displacement", "value": 0},
                           "right": {"kind": "displacement", "value": 0}}
    model["equation"]["distributed_load"] = 6.0
    result = solve(model)
    assert result["fields"]["displacement"][4] == pytest.approx(5 * 6 * 2**4 / (384 * 100))
    np.testing.assert_allclose(result["fields"]["reaction"][[0, -1]], [-6, -6], atol=1e-9)
    model = beam()
    model["boundaries"]["right"] = {"kind": "force", "value": 0, "moment": 10}
    result = solve(model)
    np.testing.assert_allclose(result["fields"]["displacement"], result["x"]**2 / 20, atol=1e-11)


@pytest.mark.parametrize("factory", [bar, beam])
def test_sparse_stiffness_is_symmetric_and_has_rigid_translation(factory):
    matrix = assemble_stiffness(factory())
    np.testing.assert_allclose(matrix.toarray(), matrix.toarray().T, atol=1e-12)
    rigid = np.ones(matrix.shape[0])
    if factory is beam:
        rigid[1::2] = 0
    np.testing.assert_allclose(matrix @ rigid, 0.0, atol=1e-10)


@pytest.mark.parametrize("change", [
    {"geometry": {"kind": "rectangle", "length": 2}},
    {"mesh": {"nx": 0}}, {"mesh": {"nx": 2.5}}, {"mesh": {"nx": 100001}},
    {"material": {"young_modulus": -1, "area": 3}},
    {"boundaries": {}}, {"equation": {"kind": "plane_stress"}},
    {"equation": {"kind": "bar", "temperature": [1, 2]}},
    {"boundaries": {"left": {"kind": "fixed"}, "right": {"kind": "garbage"}}},
])
def test_invalid_or_unsupported_models_are_rejected(change):
    model = deepcopy(bar())
    model.update(change)
    with pytest.raises(ValueError):
        solve(model)


def test_beam_underconstraint_and_thermal_bending_are_rejected():
    model = beam()
    model["boundaries"] = {"left": {"kind": "displacement", "value": 0}}
    with pytest.raises(ValueError, match="underconstrained"):
        solve(model)
    model = beam()
    model["equation"]["temperature"] = 100
    with pytest.raises(ValueError, match="thermal"):
        solve(model)


def test_cancellation_and_finite_contract():
    with pytest.raises(RuntimeError, match="cancelled"):
        solve(bar(), cancel=lambda: True)
    result = solve(beam())
    for value in result["fields"].values():
        assert np.isfinite(value).all()
    assert result["y"].tolist() == [0.0]
    assert result["units"]["stress"] == "Pa"
