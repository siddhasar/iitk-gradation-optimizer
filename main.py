from typing import List, Optional

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from scipy.optimize import minimize


class Specification(BaseModel):
    sieves: List[float]
    target: List[Optional[float]]
    upper: List[Optional[float]]
    lower: List[Optional[float]]


class OptimizeRequest(BaseModel):
    gradation: str
    stockpiles: List[List[float]]
    included: List[bool]
    asaPercentage: float = 0
    asaGradation: Optional[List[float]] = None
    customTarget: Optional[List[float]] = None
    specification: Specification
    randomSeed: int = 42


app = FastAPI(title="IIT Kanpur Bituminous Gradation Optimizer")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001", "http://localhost:3002"],
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "optimizer": "SciPy SLSQP"}


@app.post("/optimize")
def optimize_mix(request: OptimizeRequest):
    stockpiles = np.asarray(request.stockpiles, dtype=float)
    included = np.asarray(request.included, dtype=bool)
    sieves = np.asarray(request.specification.sieves, dtype=float)
    target = np.asarray(
        request.customTarget if request.customTarget is not None else
        [np.nan if value is None else value for value in request.specification.target],
        dtype=float,
    )
    upper = np.asarray([np.nan if value is None else value for value in request.specification.upper], dtype=float)
    lower = np.asarray([np.nan if value is None else value for value in request.specification.lower], dtype=float)
    m = len(sieves)
    if stockpiles.ndim != 2 or stockpiles.shape[1] != m:
        raise HTTPException(400, "Each stockpile must contain one value per sieve.")
    if len(included) != m or not included.any():
        raise HTTPException(400, "Select at least one sieve for analysis.")

    asa_pct = request.asaPercentage / 100.0
    if asa_pct < 0 or asa_pct >= 1:
        raise HTTPException(400, "ASA percentage must be between 0 and less than 100.")
    aggregate_fraction = 1.0 - asa_pct
    asa_gradation = np.asarray(request.asaGradation or [0.0] * m, dtype=float)

    def compute_blend(x):
        return np.dot(x, stockpiles) + asa_pct * asa_gradation

    def objective(x):
        blend = compute_blend(x)
        valid_target = included & ~np.isnan(target)
        target_error = np.sum((blend[valid_target] - target[valid_target]) ** 2)
        penalty = 0.0
        for j in range(m):
            if not included[j] or np.isnan(upper[j]) or np.isnan(lower[j]):
                continue
            if blend[j] > upper[j]:
                penalty += (blend[j] - upper[j]) ** 2 * 5000
            elif blend[j] < lower[j]:
                penalty += (lower[j] - blend[j]) ** 2 * 5000
        return float(target_error + penalty)

    constraints = [{"type": "eq", "fun": lambda x: np.sum(x) - aggregate_fraction}]
    bounds = [(0, aggregate_fraction)] * len(stockpiles)
    rng = np.random.default_rng(request.randomSeed)
    all_results = []
    for _ in range(100):
        x0 = aggregate_fraction * rng.dirichlet(np.ones(len(stockpiles)))
        result = minimize(
            objective, x0, method="SLSQP", bounds=bounds,
            constraints=constraints, options={"maxiter": 1000}
        )
        if result.success:
            all_results.append({
                "x": result.x,
                "blend": compute_blend(result.x),
                "objective": objective(result.x),
            })

    unique_results = []
    seen = set()
    for result in all_results:
        rounded = tuple(np.round(result["x"], 3))
        if rounded not in seen:
            seen.add(rounded)
            unique_results.append(result)
    unique_results.sort(key=lambda item: item["objective"])

    solutions = []
    for rank, result in enumerate(unique_results[:5], start=1):
        blend = result["blend"]
        rows = []
        squared_errors = []
        total_violation = 0.0
        for j, sieve in enumerate(sieves):
            if not included[j]:
                rows.append({"sieve": float(sieve), "included": False, "target": _finite(target[j]),
                             "blend": float(blend[j]), "lower": _finite(lower[j]), "upper": _finite(upper[j]),
                             "error": None, "violation": 0.0, "status": "SKIPPED"})
                continue
            error = None if np.isnan(target[j]) else float(blend[j] - target[j])
            if error is not None:
                squared_errors.append(error ** 2)
            violation, status = 0.0, "OK"
            if np.isnan(upper[j]) or np.isnan(lower[j]):
                status = "NO SPEC"
            elif blend[j] > upper[j]:
                violation, status = float(blend[j] - upper[j]), "ABOVE UL"
            elif blend[j] < lower[j]:
                violation, status = float(lower[j] - blend[j]), "BELOW LL"
            total_violation += violation
            rows.append({"sieve": float(sieve), "included": True, "target": _finite(target[j]),
                         "blend": float(blend[j]), "lower": _finite(lower[j]), "upper": _finite(upper[j]),
                         "error": error, "violation": violation, "status": status})
        solutions.append({
            "rank": rank,
            "objective": float(result["objective"]),
            "proportions": [float(value * 100) for value in result["x"]],
            "asaPercentage": request.asaPercentage,
            "rmse": float(np.sqrt(np.mean(squared_errors))) if squared_errors else 0.0,
            "totalViolation": total_violation,
            "rows": rows,
        })
    return {"gradation": request.gradation, "optimizer": "SciPy SLSQP", "randomSeed": request.randomSeed, "solutions": solutions}


def _finite(value):
    return None if np.isnan(value) else float(value)

