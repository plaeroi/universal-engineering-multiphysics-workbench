"""Sparse, small-strain axial bar and Euler--Bernoulli beam finite elements."""

from collections.abc import Callable
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.sparse import coo_matrix, csr_matrix
from scipy.sparse.linalg import spsolve

Array = NDArray[np.float64]
Model = dict[str, Any]
MAX_ELEMENTS = 10_000


def _number(value: Any, name: str, positive: bool = False) -> float:
    if isinstance(value, (bool, str)):
        raise ValueError(f"{name} must be a finite number")
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not np.isfinite(result) or (positive and result <= 0):
        raise ValueError(f"{name} must be finite" + (" and positive" if positive else ""))
    return result


def _config(model: Model) -> tuple[int, float, float, float, str]:
    geometry = model.get("geometry", {})
    mesh = model.get("mesh", {})
    material = model.get("material", {})
    if geometry.get("kind", "line") != "line" or mesh.get("ny", 1) != 1:
        raise ValueError("structural mechanics supports line geometry only")
    length = _number(geometry.get("length"), "length", True)
    nx = mesh.get("nx", 20)
    if isinstance(nx, bool) or not isinstance(nx, (int, np.integer)) or not 1 <= nx <= MAX_ELEMENTS:
        raise ValueError(f"nx must be an integer between 1 and {MAX_ELEMENTS}")
    young = _number(material.get("young_modulus"), "young_modulus", True)
    area = _number(material.get("area"), "area", True)
    kind = model.get("equation", {}).get("kind", "bar")
    if kind not in ("bar", "beam"):
        raise ValueError("structural equation.kind must be bar or beam")
    if kind == "beam":
        _number(material.get("second_moment"), "second_moment", True)
        if "temperature" in model.get("equation", {}):
            raise ValueError("beam thermal bending is unsupported; thermal coupling requires a bar")
    return int(nx), length, young, area, kind


def _element_stiffness(length: float, young: float, section: float, kind: str) -> Array:
    if kind == "bar":
        return young * section / length * np.array([[1., -1.], [-1., 1.]])
    h = length
    return young * section / h**3 * np.array([
        [12, 6*h, -12, 6*h], [6*h, 4*h*h, -6*h, 2*h*h],
        [-12, -6*h, 12, -6*h], [6*h, 2*h*h, -6*h, 4*h*h],
    ])


def _assemble(nx: int, element: Array, dofs_per_node: int) -> csr_matrix:
    width = 2 * dofs_per_node
    dofs = np.arange(nx)[:, None] * dofs_per_node + np.arange(width)[None, :]
    rows = np.repeat(dofs, width, axis=1).ravel()
    cols = np.tile(dofs, (1, width)).ravel()
    values = np.tile(element.ravel(), nx)
    size = (nx + 1) * dofs_per_node
    return coo_matrix((values, (rows, cols)), shape=(size, size)).tocsr()


def assemble_stiffness(model: Model) -> csr_matrix:
    """Assemble the unconstrained symmetric stiffness in SI, without dense storage."""
    nx, length, young, area, kind = _config(model)
    section = area if kind == "bar" else float(model["material"]["second_moment"])
    return _assemble(nx, _element_stiffness(length / nx, young, section, kind), 1 if kind == "bar" else 2)


def _thermal_strain(model: Model, nx: int) -> Array:
    material = model.get("material", {})
    equation = model.get("equation", {})
    alpha = _number(material.get("thermal_expansion", 0), "thermal_expansion")
    reference = _number(material.get("reference_temperature", 293.15), "reference_temperature")
    try:
        temperature = np.asarray(equation.get("temperature", reference), dtype=float)
    except (ValueError, TypeError) as exc:
        raise ValueError("temperature must be scalar or an element/nodal array") from exc
    if not np.isfinite(temperature).all():
        raise ValueError("temperature must be finite")
    if temperature.ndim == 0:
        temperature = np.full(nx, float(temperature))
    elif temperature.shape == (nx + 1,):
        temperature = 0.5 * (temperature[:-1] + temperature[1:])
    elif temperature.shape != (nx,):
        raise ValueError("temperature must contain nx element values or nx+1 nodal values")
    return np.asarray(alpha * (temperature - reference), dtype=float)


def _boundaries(model: Model, kind: str, nx: int, length: float, force: Array) -> dict[int, float]:
    boundaries = model.get("boundaries", {})
    if set(boundaries) - {"left", "right"}:
        raise ValueError("line mechanics accepts left/right boundaries only")
    fixed: dict[int, float] = {}
    modes = []
    for side, node in (("left", 0), ("right", nx)):
        bc = boundaries.get(side, {"kind": "force", "value": 0})
        mode = bc.get("kind")
        dof = node * (1 if kind == "bar" else 2)
        if mode == "fixed":
            fixed[dof] = 0.0
            modes.append([1.0, length if node else 0.0])
            if kind == "beam":
                fixed[dof + 1] = 0.0
                modes.append([0.0, 1.0])
        elif mode == "displacement":
            fixed[dof] = _number(bc.get("value", 0), "boundary displacement")
            modes.append([1.0, length if node else 0.0])
            if "rotation" in bc:
                if kind != "beam":
                    raise ValueError("rotation is only valid for a beam")
                fixed[dof + 1] = _number(bc["rotation"], "boundary rotation")
                modes.append([0.0, 1.0])
        elif mode == "force":
            force[dof] += _number(bc.get("value", 0), "boundary force")
            if "moment" in bc:
                if kind != "beam":
                    raise ValueError("moment is only valid for a beam")
                force[dof + 1] += _number(bc["moment"], "boundary moment")
        else:
            raise ValueError("boundary kind must be fixed, displacement, or force")
    if not fixed or (kind == "beam" and np.linalg.matrix_rank(np.asarray(modes)) < 2):
        raise ValueError("underconstrained structural model: constrain all rigid body modes")
    return fixed


def solve(model: Model, cancel: Callable[[], bool] | None = None) -> Model:
    """Solve a static uniform-section line model. See docs/structural-method.md."""
    def check_cancel() -> None:
        if cancel is not None and cancel():
            raise RuntimeError("cancelled")

    check_cancel()
    nx, length, young, area, kind = _config(model)
    material = model.get("material", {})
    h = length / nx
    dofs_per_node = 1 if kind == "bar" else 2
    section = area if kind == "bar" else float(material["second_moment"])
    element = _element_stiffness(h, young, section, kind)
    stiffness = _assemble(nx, element, dofs_per_node)
    force = np.zeros((nx + 1) * dofs_per_node)
    q = _number(model.get("equation", {}).get("distributed_load", 0), "distributed_load")
    eigenstrain = _thermal_strain(model, nx) if kind == "bar" else np.zeros(nx)
    element_load = q * h * (np.array([0.5, 0.5]) if kind == "bar"
                            else np.array([0.5, h / 12, 0.5, -h / 12]))
    for i in range(nx):
        if i % 256 == 0:
            check_cancel()
        start = i * dofs_per_node
        force[start:start + 2 * dofs_per_node] += element_load
        if kind == "bar":
            force[start:start + 2] += young * area * eigenstrain[i] * np.array([-1., 1.])
    fixed = _boundaries(model, kind, nx, length, force)
    constrained = np.array(sorted(fixed), dtype=int)
    free = np.setdiff1d(np.arange(len(force)), constrained)
    displacement = np.zeros_like(force)
    displacement[constrained] = [fixed[i] for i in constrained]
    rhs = force[free] - stiffness[free][:, constrained] @ displacement[constrained]
    check_cancel()
    if len(free):
        displacement[free] = spsolve(stiffness[free][:, free], rhs)
    check_cancel()
    imbalance = stiffness @ displacement - force
    reaction = np.zeros_like(force)
    reaction[constrained] = imbalance[constrained]
    residual = float(np.linalg.norm(imbalance[free]))
    scale = max(float(np.linalg.norm(force)), float(np.linalg.norm(stiffness @ displacement)), 1e-30)
    fields: dict[str, Array] = {
        "displacement": displacement[::dofs_per_node],
        "reaction": reaction[::dofs_per_node],
    }
    units = {"displacement": "m", "strain": "1", "stress": "Pa", "reaction": "N"}
    if kind == "bar":
        fields["strain"] = np.diff(displacement) / h
        fields["stress"] = young * (fields["strain"] - eigenstrain)
        fields["thermal_strain"] = eigenstrain
        units["thermal_strain"] = "1"
    else:
        moments = np.empty(nx)
        shears = np.empty(nx)
        for i in range(nx):
            end_forces = element @ displacement[2*i:2*i+4] - element_load
            moments[i] = -end_forces[1] + end_forces[0] * h / 2 + q * h*h / 8
            shears[i] = -end_forces[0] - q * h / 2
        fields["rotation"] = displacement[1::2]
        fields["reaction_moment"] = reaction[1::2]
        fields["bending_moment"] = moments
        fields["shear_force"] = shears
        fields["curvature"] = moments / (young * section)
        fiber = _number(material.get("fiber_distance", 0), "fiber_distance")
        fields["strain"] = -fiber * fields["curvature"]
        fields["stress"] = young * fields["strain"]
        units.update(rotation="rad", reaction_moment="N m", bending_moment="N m",
                     shear_force="N", curvature="1/m")
    if not all(np.isfinite(value).all() for value in fields.values()):
        raise ValueError("non-finite structural solution; check material scales and constraints")
    check_cancel()
    applied_force = q * length + sum(
        _number(bc.get("value", 0), "boundary force")
        for bc in model.get("boundaries", {}).values() if bc.get("kind") == "force"
    )
    return {
        "fields": fields, "units": units, "x": np.linspace(0, length, nx + 1), "y": np.array([0.0]),
        "diagnostics": {"relative_residual": residual / scale, "residual_norm": residual,
                        "force_balance": float(sum(fields["reaction"]) + applied_force),
                        "degrees_of_freedom": len(force), "iterations": 1, "converged": True},
        "history": [{"iteration": 1, "residual": residual / scale}], "frames": [],
        "metadata": {"method": "linear axial bar FE" if kind == "bar" else "Euler-Bernoulli Hermite FE",
                     "field_locations": {key: "node" if len(value) == nx + 1 else "element"
                                         for key, value in fields.items()},
                     "dimension": 1, "element_count": nx, "unit_system": "SI",
                     "limits": "static, linear elastic, uniform section; no 2D elasticity or buckling",
                     "stress_fiber_distance": material.get("fiber_distance", 0) if kind == "beam" else None},
    }
