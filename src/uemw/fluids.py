"""Two-dimensional laminar incompressible flow on a staggered MAC grid.

This module implements a first-order velocity projection with donor-cell advection,
central diffusion, and an explicitly gauged pressure Poisson solve. See
``docs/fluid-method.md`` for boundary conventions and qualification limits.
"""

from collections.abc import Callable
from typing import Any, cast

import numpy as np
from numpy.typing import NDArray
from scipy import sparse
from scipy.sparse.linalg import cg

from .limits import MAX_FRAMES

Array = NDArray[np.float64]


def _positive(value: Any, name: str, allow_zero: bool = False) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not np.isfinite(number) or number < 0 or (number == 0 and not allow_zero):
        raise ValueError(f"{name} must be finite and {'nonnegative' if allow_zero else 'positive'}")
    return number


def _integer(value: Any, name: str, lower: int, upper: int) -> int:
    number = _positive(value, name)
    if number != int(number) or not lower <= number <= upper:
        raise ValueError(f"{name} must be an integer from {lower} to {upper}")
    return int(number)


def _finite(value: Any, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be finite") from exc
    if not np.isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def _laplacian(nx: int, ny: int, dx: float, dy: float, periodic: bool) -> Any:
    """Return -D G with homogeneous Neumann walls, before gauge elimination."""
    rows: list[int] = []
    columns: list[int] = []
    data: list[float] = []
    for j in range(ny):
        for i in range(nx):
            here = j * nx + i
            diagonal = 0.0
            for di, dj, scale in (
                (-1, 0, 1 / dx**2),
                (1, 0, 1 / dx**2),
                (0, -1, 1 / dy**2),
                (0, 1, 1 / dy**2),
            ):
                ni, nj = i + di, j + dj
                if periodic and di:
                    ni %= nx
                if 0 <= ni < nx and 0 <= nj < ny:
                    rows.append(here)
                    columns.append(nj * nx + ni)
                    data.append(-scale)
                    diagonal += scale
            rows.append(here)
            columns.append(here)
            data.append(diagonal)
    return sparse.csr_matrix((data, (rows, columns)), shape=(nx * ny, nx * ny))


def _advance(
    u: Array,
    v: Array,
    nu: float,
    dx: float,
    dy: float,
    dt: float,
    lid: float,
    force_x: float,
    force_y: float,
    periodic: bool,
) -> tuple[Array, Array]:
    """Explicit predictor; tangential wall velocities enter reflected ghost faces."""
    un = u.copy()
    vn = v.copy()
    if periodic:
        uc = u[:, :-1]
        left, right = np.roll(uc, 1, axis=1), np.roll(uc, -1, axis=1)
        vb = v[:-1, :] + v[1:, :]
        vc = 0.25 * (vb + np.roll(vb, 1, axis=1))
    else:
        uc = u[:, 1:-1]
        left, right = u[:, :-2], u[:, 2:]
        vc = 0.25 * (v[:-1, :-1] + v[1:, :-1] + v[:-1, 1:] + v[1:, 1:])
    down = np.concatenate((-uc[:1, :], uc[:-1, :]), axis=0)
    up = np.concatenate((uc[1:, :], 2 * lid - uc[-1:, :]), axis=0)
    dudx = np.where(uc >= 0, (uc - left) / dx, (right - uc) / dx)
    dudy = np.where(vc >= 0, (uc - down) / dy, (up - uc) / dy)
    lap = (left - 2 * uc + right) / dx**2 + (down - 2 * uc + up) / dy**2
    prediction = uc + dt * (-uc * dudx - vc * dudy + nu * lap + force_x)
    if periodic:
        un[:, :-1] = prediction
        un[:, -1] = prediction[:, 0]
    else:
        un[:, 1:-1] = prediction

    vc = v[1:-1, :]
    down, up = v[:-2, :], v[2:, :]
    if periodic:
        left, right = np.roll(vc, 1, axis=1), np.roll(vc, -1, axis=1)
    else:
        left = np.concatenate((-vc[:, :1], vc[:, :-1]), axis=1)
        right = np.concatenate((vc[:, 1:], -vc[:, -1:]), axis=1)
    uc = 0.25 * (u[:-1, :-1] + u[:-1, 1:] + u[1:, :-1] + u[1:, 1:])
    dvdx = np.where(uc >= 0, (vc - left) / dx, (right - vc) / dx)
    dvdy = np.where(vc >= 0, (vc - down) / dy, (up - vc) / dy)
    lap = (left - 2 * vc + right) / dx**2 + (down - 2 * vc + up) / dy**2
    vn[1:-1, :] = vc + dt * (-uc * dvdx - vc * dvdy + nu * lap + force_y)
    return un, vn


def _divergence(u: Array, v: Array, dx: float, dy: float) -> Array:
    return (u[:, 1:] - u[:, :-1]) / dx + (v[1:, :] - v[:-1, :]) / dy


def _fields(u: Array, v: Array, pressure: Array, dx: float, dy: float) -> dict[str, Array]:
    ux = 0.5 * (u[:, 1:] + u[:, :-1])
    vy = 0.5 * (v[1:, :] + v[:-1, :])
    return {
        "velocity_x": ux,
        "velocity_y": vy,
        "speed": np.hypot(ux, vy),
        "pressure": pressure.copy(),
        "divergence": _divergence(u, v, dx, dy),
        "vorticity": np.gradient(vy, dx, axis=1) - np.gradient(ux, dy, axis=0),
        "velocity_x_faces": u.copy(),
        "velocity_y_faces": v.copy(),
    }


def solve(model: dict[str, Any], cancel: Callable[[], bool] | None = None) -> dict[str, Any]:
    """Integrate a rectangle to final_time or its explicit step budget.

    Completion is separate from measured steady-state convergence. Pressure
    iteration failure raises RuntimeError instead of returning a nominal result.
    """
    if cancel is not None and cancel():
        raise RuntimeError("cancelled")
    geometry = model.get("geometry", {})
    if geometry.get("kind", "rectangle") != "rectangle":
        raise ValueError("fluids supports rectangular geometry only")
    length = _positive(geometry.get("length", 1), "length")
    height = _positive(geometry.get("height", 1), "height")
    mesh = model.get("mesh", {})
    nx = _integer(mesh.get("nx", 16), "nx", 4, 128)
    ny = _integer(mesh.get("ny", 16), "ny", 4, 128)
    if nx * ny > 16384:
        raise ValueError("fluid mesh exceeds 16384 cells")
    dx, dy = length / nx, height / ny
    _positive(dx * dx, "squared x spacing")
    _positive(dy * dy, "squared y spacing")
    inverse_square_sum = _positive(1 / (dx * dx) + 1 / (dy * dy), "inverse squared spacings")
    material = model.get("material", {})
    rho = _positive(material.get("density", 1), "density")
    viscosity = _positive(material.get("dynamic_viscosity", 0.01), "dynamic_viscosity")
    nu = _positive(viscosity / rho, "kinematic viscosity")
    diffusive_rate = _positive(nu * inverse_square_sum, "diffusive rate")
    equation = model.get("equation", {})
    case = equation.get("case", "cavity")
    if case not in {"cavity", "couette", "poiseuille"}:
        raise ValueError("fluid case must be cavity, couette, or poiseuille; inlet/outlet is unsupported")
    periodic = case != "cavity"
    lid = _finite(equation.get("lid_velocity", 0 if case == "poiseuille" else 1), "lid_velocity")
    pressure_gradient = _finite(
        equation.get("pressure_gradient", -1 if case == "poiseuille" and "body_force" not in equation else 0),
        "pressure_gradient",
    )
    force = equation.get("body_force", [0.0, 0.0])
    if isinstance(force, (int, float)):
        force = [force, 0.0]
    if not isinstance(force, (list, tuple)) or len(force) != 2:
        raise ValueError("body_force must be an x,y acceleration pair (m/s^2)")
    force_x = _finite(force[0], "body_force x") - pressure_gradient / rho
    force_x = _finite(force_x, "combined streamwise acceleration")
    force_y = _finite(force[1], "body_force y")
    # Boundaries are determined by the case. Accept only matching annotations;
    # never silently reinterpret a requested inlet, outlet, slip, or traction.
    for side, boundary in model.get("boundaries", {}).items():
        if side not in {"left", "right", "bottom", "top"}:
            raise ValueError("unknown fluid boundary side")
        kind = boundary.get("kind")
        allowed = {"periodic"} if periodic and side in {"left", "right"} else {"wall", "no_slip"}
        if side == "top":
            allowed.add("moving_wall")
        if kind not in allowed:
            raise ValueError(f"unsupported {side} fluid boundary: {kind}; boundaries are set by case")
        if "value" in boundary and _finite(boundary["value"], "wall value") != (lid if side == "top" else 0):
            raise ValueError("boundary value conflicts with the case wall velocity")
    settings = model.get("solver", {})
    requested_dt = _positive(settings.get("dt", 0.002), "dt")
    final_time = _positive(settings.get("final_time", 1.0), "final_time")
    max_steps = _integer(settings.get("max_steps", 10000), "max_steps", 1, 100000)
    tolerance = _positive(settings.get("tolerance", 1e-7), "tolerance")
    if tolerance >= 1:
        raise ValueError("tolerance must be less than 1")
    max_iterations = _integer(settings.get("max_iterations", 2000), "max_iterations", 1, 20000)
    output_interval = _integer(settings.get("output_interval", 10), "output_interval", 1, 100000)
    sample_interval = output_interval
    initial = model.get("initial", {})
    if any(
        _finite(initial.get(key, 0), f"initial {key}") != 0 for key in ("velocity_x", "velocity_y", "value")
    ):
        raise ValueError("fluids currently supports a quiescent initial state only")
    u = np.zeros((ny, nx + 1), dtype=np.float64)
    v = np.zeros((ny + 1, nx), dtype=np.float64)
    pressure = np.zeros((ny, nx), dtype=np.float64)
    matrix = _laplacian(nx, ny, dx, dy, periodic)
    gauged = matrix[1:, 1:]
    preconditioner = sparse.diags(1.0 / gauged.diagonal())
    pressure_tolerance = min(tolerance * 0.01, 1e-10)
    history: list[dict[str, Any]] = []
    frames: list[dict[str, Any]] = []
    time = 0.0
    change_rate = float("inf")
    total_pressure_iterations = 0
    maximum_cfl = 0.0
    pressure_residual = 0.0
    for step in range(1, max_steps + 1):
        if cancel is not None and cancel():
            raise RuntimeError("cancelled")
        transport_rate = max(float(np.max(np.abs(u))), abs(lid)) / dx + float(np.max(np.abs(v))) / dy
        diffusive_rate = nu * (1 / dx**2 + 1 / dy**2)
        # Combined donor-cell advection/diffusion forward Euler monotonicity bound.
        stable_dt = 0.8 / max(transport_rate + 2 * diffusive_rate, 1e-300)
        dt = min(requested_dt, stable_dt, final_time - time)
        if not np.isfinite(dt) or dt <= 0:
            raise ValueError("physical scales do not permit a finite positive time step")
        predictor_u, predictor_v = _advance(u, v, nu, dx, dy, dt, lid, force_x, force_y, periodic)
        rhs = -rho / dt * _divergence(predictor_u, predictor_v, dx, dy).ravel()
        rhs -= np.mean(rhs)
        iterations = 0

        def on_iteration(_: Array) -> None:
            nonlocal iterations
            iterations += 1
            if cancel is not None and cancel():
                raise RuntimeError("cancelled")

        solution, status = cg(
            gauged,
            rhs[1:],
            x0=(pressure.ravel()[1:] - pressure.flat[0]),
            rtol=pressure_tolerance,
            atol=1e-12,
            maxiter=max_iterations,
            M=preconditioner,
            callback=on_iteration,
        )
        if status != 0:
            raise RuntimeError(
                f"pressure solve did not converge within {max_iterations} iterations (status={status})"
            )
        total_pressure_iterations += iterations
        pressure = np.concatenate(([0.0], solution)).reshape(ny, nx)
        pressure -= np.mean(pressure)
        residual_vector = matrix @ pressure.ravel() - rhs
        scale = cast(float, max(np.linalg.norm(rhs), 1.0))
        pressure_residual = float(np.linalg.norm(residual_vector) / scale)
        un, vn = predictor_u, predictor_v
        un[:, 1:-1] -= dt / rho * (pressure[:, 1:] - pressure[:, :-1]) / dx
        if periodic:
            un[:, 0] -= dt / rho * (pressure[:, 0] - pressure[:, -1]) / dx
            un[:, -1] = un[:, 0]
        vn[1:-1, :] -= dt / rho * (pressure[1:, :] - pressure[:-1, :]) / dy
        change_rate = max(float(np.max(np.abs(un - u))), float(np.max(np.abs(vn - v)))) / dt
        u, v = un, vn
        if not (np.isfinite(u).all() and np.isfinite(v).all() and np.isfinite(pressure).all()):
            raise RuntimeError("flow became non-finite; integration failed")
        time = min(time + dt, final_time)
        maximum_cfl = max(maximum_cfl, dt * transport_rate)
        completed = time >= final_time - 1e-12 * max(final_time, 1.0)
        if step == 1 or step % sample_interval == 0 or completed or step == max_steps:
            fields = _fields(u, v, pressure, dx, dy)
            history.append(
                {
                    "step": step,
                    "time": time,
                    "dt": dt,
                    "residual": change_rate,
                    "velocity_change_rate": change_rate,
                    "pressure_residual": pressure_residual,
                    "pressure_iterations": iterations,
                    "max_divergence": float(np.max(np.abs(fields["divergence"]))),
                }
            )
            frames.append(
                {
                    "time": time,
                    "fields": {key: fields[key] for key in ("velocity_x", "velocity_y", "speed", "pressure")},
                }
            )
            if len(frames)>MAX_FRAMES:
                if MAX_FRAMES==1:
                    frames=frames[-1:]
                    history=history[-1:]
                else:
                    frames=frames[::2] if (len(frames)-1)%2==0 else frames[::2]+frames[-1:]
                    history=history[::2] if (len(history)-1)%2==0 else history[::2]+history[-1:]
                sample_interval*=2
        if completed:
            break
    if cancel is not None and cancel():
        raise RuntimeError("cancelled")
    fields = _fields(u, v, pressure, dx, dy)
    net_flux = float(dy * np.sum(u[:, -1] - u[:, 0]) + dx * np.sum(v[-1, :] - v[0, :]))
    diagnostics = {
        "completed": completed,
        "time_completed": completed,
        "steady_converged": change_rate <= tolerance,
        "converged": change_rate <= tolerance,
        "termination": "final_time" if completed else "max_steps",
        "time": time,
        "steps": step,
        "velocity_change_rate": change_rate,
        "residual": change_rate,
        "pressure_residual": pressure_residual,
        "pressure_iterations": total_pressure_iterations,
        "max_divergence": float(np.max(np.abs(fields["divergence"]))),
        "net_boundary_flux": net_flux,
        "max_cfl": maximum_cfl,
        "kinematic_viscosity": nu,
    }
    return {
        "fields": fields,
        "units": {
            "velocity_x": "m/s",
            "velocity_y": "m/s",
            "speed": "m/s",
            "velocity_x_faces": "m/s",
            "velocity_y_faces": "m/s",
            "pressure": "Pa",
            "divergence": "1/s",
            "vorticity": "1/s",
            "x": "m",
            "y": "m",
        },
        "x": (np.arange(nx) + 0.5) * dx,
        "y": (np.arange(ny) + 0.5) * dy,
        "diagnostics": diagnostics,
        "history": history,
        "frames": frames,
        "metadata": {
            "method": "MAC donor-cell projection",
            "case": case,
            "array_order": "y,x",
            "x_boundary": "periodic" if periodic else "walls",
            "pressure_gauge": "zero mean",
            "pressure_definition": "periodic/dynamic pressure; imposed gradient is a separate forcing",
            "body_force_units": "m/s^2",
            "time_accuracy": "first order",
            "limits": "2D laminar rectangles; periodic channels or closed cavity; no inlet/outlet",
        },
    }
