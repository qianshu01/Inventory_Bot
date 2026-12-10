#!/usr/bin/env python3
"""Generate cost-optimal spare-parts purchase recommendations with SciPy MILP."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_INPUT = BASE_DIR / "spare_parts_inventory.csv"
DEFAULT_OUTPUT = BASE_DIR / "recommended_orders.csv"
DEFAULT_BUDGET_SGD = 18_000.0

REQUIRED_COLUMNS = {
    "part_id",
    "part_name",
    "current_stock",
    "safety_stock",
    "avg_daily_usage",
    "lead_time_days",
    "unit_cost_sgd",
    "stockout_penalty_sgd",
    "max_order_qty",
    "contract_days_left",
}

NUMERIC_COLUMNS = [
    "current_stock",
    "safety_stock",
    "avg_daily_usage",
    "lead_time_days",
    "unit_cost_sgd",
    "stockout_penalty_sgd",
    "max_order_qty",
    "contract_days_left",
]

OUTPUT_COLUMNS = [
    "part_id",
    "part_name",
    "order_qty",
    "unit_cost_sgd",
    "total_cost",
    "priority",
    "contract_days_left",
]


def load_inventory(input_path: Path | str) -> pd.DataFrame:
    """Read and validate an inventory CSV."""
    input_path = Path(input_path)
    if not input_path.exists():
        raise FileNotFoundError(f"Inventory file not found: {input_path}")

    inventory = pd.read_csv(input_path)
    missing = sorted(REQUIRED_COLUMNS.difference(inventory.columns))
    if missing:
        raise ValueError(f"Inventory CSV is missing columns: {', '.join(missing)}")
    if inventory.empty:
        raise ValueError("Inventory CSV contains no parts")
    if inventory["part_id"].isna().any() or inventory["part_id"].duplicated().any():
        raise ValueError("part_id values must be present and unique")

    for column in NUMERIC_COLUMNS:
        inventory[column] = pd.to_numeric(inventory[column], errors="raise")

    nonnegative_columns = [
        "current_stock",
        "safety_stock",
        "avg_daily_usage",
        "lead_time_days",
        "unit_cost_sgd",
        "stockout_penalty_sgd",
        "max_order_qty",
    ]
    if (inventory[nonnegative_columns] < 0).any().any():
        raise ValueError("Stock, demand, cost, lead-time, and order limits cannot be negative")
    if not np.allclose(inventory["max_order_qty"], np.rint(inventory["max_order_qty"])):
        raise ValueError("max_order_qty must contain whole numbers")

    return inventory


def optimize_inventory(
    input_path: Path | str = DEFAULT_INPUT,
    budget_sgd: float = DEFAULT_BUDGET_SGD,
) -> pd.DataFrame:
    """Solve the procurement MILP and return every input row with solution fields.

    Variables are ordered as [order_qty_1..n, unmet_shortage_1..n].
    Order quantities are integral; unmet-shortage variables are continuous because
    projected demand may be fractional.
    """
    if budget_sgd < 0:
        raise ValueError("budget_sgd cannot be negative")

    inventory = load_inventory(input_path).copy()
    part_count = len(inventory)

    projected_demand = (
        inventory["avg_daily_usage"].to_numpy(dtype=float)
        * inventory["lead_time_days"].to_numpy(dtype=float)
        + inventory["safety_stock"].to_numpy(dtype=float)
    )
    current_stock = inventory["current_stock"].to_numpy(dtype=float)
    unit_cost = inventory["unit_cost_sgd"].to_numpy(dtype=float)
    penalty = inventory["stockout_penalty_sgd"].to_numpy(dtype=float)
    max_order = inventory["max_order_qty"].to_numpy(dtype=float)

    # Minimize procurement cost plus the penalty for any remaining shortfall.
    objective = np.concatenate([unit_cost, penalty])
    integrality = np.concatenate(
        [np.ones(part_count, dtype=int), np.zeros(part_count, dtype=int)]
    )
    lower_bounds = np.zeros(part_count * 2, dtype=float)
    upper_bounds = np.concatenate([max_order, np.full(part_count, np.inf)])

    # order_qty_i + unmet_shortage_i >= projected_demand_i - current_stock_i
    # sum(unit_cost_i * order_qty_i) <= budget_sgd
    constraint_matrix = np.zeros((part_count + 1, part_count * 2), dtype=float)
    row_indexes = np.arange(part_count)
    constraint_matrix[row_indexes, row_indexes] = 1.0
    constraint_matrix[row_indexes, part_count + row_indexes] = 1.0
    constraint_matrix[-1, :part_count] = unit_cost

    constraint_lower = np.concatenate(
        [projected_demand - current_stock, np.array([-np.inf])]
    )
    constraint_upper = np.concatenate(
        [np.full(part_count, np.inf), np.array([budget_sgd])]
    )

    result = milp(
        c=objective,
        integrality=integrality,
        bounds=Bounds(lower_bounds, upper_bounds),
        constraints=LinearConstraint(
            constraint_matrix,
            constraint_lower,
            constraint_upper,
        ),
        options={"disp": False},
    )

    if not result.success or result.x is None:
        raise RuntimeError(
            f"MILP optimization failed (status {result.status}): {result.message}"
        )

    raw_order_qty = result.x[:part_count]
    order_qty = np.rint(raw_order_qty).astype(int)
    if not np.allclose(raw_order_qty, order_qty, atol=1e-6):
        raise RuntimeError("MILP solver returned a non-integral order quantity")

    procurement_spend = float(np.dot(order_qty, unit_cost))
    if procurement_spend > budget_sgd + 1e-6:
        raise RuntimeError("MILP result exceeds the procurement budget")

    inventory["projected_demand"] = projected_demand
    inventory["order_qty"] = order_qty
    inventory["unmet_shortage"] = np.maximum(
        0.0, projected_demand - (current_stock + order_qty)
    )
    inventory["total_cost"] = (inventory["order_qty"] * inventory["unit_cost_sgd"]).round(2)
    inventory["priority"] = np.where(
        (inventory["contract_days_left"] <= 15)
        | (inventory["current_stock"] < inventory["safety_stock"]),
        "URGENT",
        "STANDARD",
    )

    return inventory


def write_recommendations(
    optimized_inventory: pd.DataFrame,
    output_path: Path | str = DEFAULT_OUTPUT,
) -> pd.DataFrame:
    """Filter zero-quantity rows and write the requested output schema."""
    output_path = Path(output_path)
    recommendations = optimized_inventory.loc[
        optimized_inventory["order_qty"] > 0, OUTPUT_COLUMNS
    ].copy()
    recommendations["order_qty"] = recommendations["order_qty"].astype(int)
    recommendations.to_csv(output_path, index=False)
    return recommendations


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Optimize spare-parts orders under an SGD procurement budget."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--budget", type=float, default=DEFAULT_BUDGET_SGD)
    return parser.parse_args()


def run_optimizer(
    input_path: Path | str = DEFAULT_INPUT,
    output_path: Path | str = DEFAULT_OUTPUT,
    budget_sgd: float = DEFAULT_BUDGET_SGD,
) -> dict[str, float | int | str]:
    """Run one optimization cycle and return a compact automation summary."""
    optimized = optimize_inventory(input_path, budget_sgd)
    recommendations = write_recommendations(optimized, output_path)
    spend = float(recommendations["total_cost"].sum()) if not recommendations.empty else 0.0
    return {
        "order_count": len(recommendations),
        "procurement_spend_sgd": spend,
        "budget_remaining_sgd": budget_sgd - spend,
        "output_path": str(Path(output_path).resolve()),
    }


def main() -> None:
    args = parse_args()
    summary = run_optimizer(args.input, args.output, args.budget)

    print(f"Optimization complete: {summary['order_count']} recommended order(s)")
    print(f"Procurement spend: SGD {summary['procurement_spend_sgd']:,.2f}")
    print(f"Budget remaining:  SGD {summary['budget_remaining_sgd']:,.2f}")
    print(f"Saved to: {summary['output_path']}")


if __name__ == "__main__":
    main()
