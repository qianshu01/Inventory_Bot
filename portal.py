#!/usr/bin/env python3
"""Local procurement portal with stable selectors for UiPath browser automation."""

from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from flask import Flask, jsonify, redirect, render_template_string, request, url_for


BASE_DIR = Path(__file__).resolve().parent
INVENTORY_CSV = BASE_DIR / "spare_parts_inventory.csv"
ORDERS_LOG = BASE_DIR / "orders_log.json"
BUDGET_SGD = 18_000.0
LOG_LOCK = threading.Lock()

app = Flask(__name__)


PAGE_TEMPLATE = r"""
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>PortOps Procurement Control</title>
  <style>
    :root {
      --ink: #17212b;
      --steel: #263746;
      --steel-2: #334a5c;
      --line: #d7dee3;
      --panel: #ffffff;
      --canvas: #edf1f3;
      --orange: #ef7d00;
      --orange-dark: #c86400;
      --red: #b42318;
      --green: #147d64;
      --muted: #667784;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--canvas);
      color: var(--ink);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }
    header {
      background: linear-gradient(115deg, #172631, #304959);
      color: white;
      border-bottom: 5px solid var(--orange);
      padding: 24px max(24px, calc((100vw - 1180px) / 2));
    }
    .eyebrow { color: #ffb55f; font-size: 12px; font-weight: 800; letter-spacing: .16em; text-transform: uppercase; }
    h1 { margin: 6px 0 3px; font-size: clamp(26px, 4vw, 38px); letter-spacing: -.02em; }
    header p { margin: 0; color: #cfdae1; }
    main { max-width: 1180px; margin: 26px auto 50px; padding: 0 20px; }
    .panel { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; box-shadow: 0 8px 22px rgba(22, 36, 46, .07); margin-bottom: 22px; overflow: hidden; }
    .panel-heading { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 18px 22px; border-bottom: 1px solid var(--line); }
    .panel-heading h2 { margin: 0; font-size: 19px; }
    .step { display: inline-grid; place-items: center; width: 29px; height: 29px; margin-right: 8px; border-radius: 6px; background: var(--steel); color: white; font-size: 13px; }
    .selector-note { color: var(--muted); font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }
    .form-grid { display: grid; grid-template-columns: 1.4fr 1fr 1fr auto; gap: 15px; align-items: end; padding: 22px; }
    label { display: block; margin-bottom: 7px; color: #40515d; font-size: 12px; font-weight: 800; letter-spacing: .04em; text-transform: uppercase; }
    input, select { width: 100%; height: 44px; border: 1px solid #aebbc4; border-radius: 6px; padding: 0 12px; background: white; color: var(--ink); font: inherit; }
    input:focus, select:focus { outline: 3px solid rgba(239, 125, 0, .18); border-color: var(--orange); }
    button { height: 44px; border: 0; border-radius: 6px; padding: 0 18px; font: inherit; font-weight: 800; cursor: pointer; }
    .primary { background: var(--orange); color: #1e2428; }
    .primary:hover { background: #ff941f; }
    .danger { height: 36px; background: #fff1ef; border: 1px solid #f1b8b2; color: var(--red); }
    .message { margin: 0 22px 20px; padding: 11px 13px; border-radius: 6px; font-size: 14px; }
    .success { background: #e8f6f1; border: 1px solid #9fd4c4; color: #0e614d; }
    .error { background: #fff1ef; border: 1px solid #f1b8b2; color: #8f1d14; }
    .kpis { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; padding: 20px 22px; background: #f8fafb; border-bottom: 1px solid var(--line); }
    .kpi { min-height: 100px; background: white; border: 1px solid var(--line); border-left: 4px solid var(--steel-2); border-radius: 8px; padding: 15px; }
    .kpi.urgent { border-left-color: var(--red); }
    .kpi-label { color: var(--muted); font-size: 12px; font-weight: 800; letter-spacing: .05em; text-transform: uppercase; }
    .kpi-value { margin: 6px 0 4px; font-size: 25px; font-weight: 850; }
    .kpi-sub { color: var(--muted); font-size: 12px; }
    .meter { height: 7px; margin-top: 9px; overflow: hidden; background: #dfe5e8; border-radius: 20px; }
    .meter span { display: block; height: 100%; width: 0; background: var(--orange); transition: width .25s ease; }
    .table-wrap { overflow-x: auto; }
    table { width: 100%; border-collapse: collapse; }
    th { background: var(--steel); color: white; padding: 11px 13px; text-align: left; font-size: 11px; letter-spacing: .06em; text-transform: uppercase; white-space: nowrap; }
    td { padding: 12px 13px; border-bottom: 1px solid #e2e7ea; font-size: 13px; }
    tbody tr:hover { background: #fff9f1; }
    .numeric { text-align: right; font-variant-numeric: tabular-nums; }
    .badge { display: inline-block; border-radius: 999px; padding: 4px 8px; font-size: 10px; font-weight: 900; letter-spacing: .04em; }
    .badge-urgent { color: #8f1d14; background: #fee4e1; }
    .badge-standard { color: #1c5e50; background: #dff3ec; }
    .empty { padding: 30px; color: var(--muted); text-align: center; }
    .live { display: inline-flex; align-items: center; gap: 7px; color: var(--green); font-size: 12px; font-weight: 800; }
    .live::before { content: ""; width: 8px; height: 8px; border-radius: 50%; background: #23a982; box-shadow: 0 0 0 4px rgba(35, 169, 130, .14); }
    @media (max-width: 850px) { .form-grid { grid-template-columns: 1fr 1fr; } .kpis { grid-template-columns: 1fr; } }
    @media (max-width: 560px) { .form-grid { grid-template-columns: 1fr; } .panel-heading { align-items: flex-start; flex-direction: column; } }
  </style>
</head>
<body>
  <header>
    <div class="eyebrow">Automated inventory procurement demo</div>
    <h1>PortOps Procurement Control</h1>
    <p>Spare-parts ordering interface · SGD 18,000 authorization envelope</p>
  </header>
  <main>
    <section class="panel" aria-labelledby="supplier-form-title">
      <div class="panel-heading">
        <h2 id="supplier-form-title"><span class="step">01</span>Supplier Order Form for RPA</h2>
        <span class="selector-note">#part_id · #order_qty · #priority · #submit_btn</span>
      </div>
      <form id="supplier_order_form" class="form-grid" method="post" action="{{ url_for('submit_order') }}">
        <div>
          <label for="part_id">Part ID</label>
          <input id="part_id" name="part_id" list="part_catalog" autocomplete="off" placeholder="e.g. QC-101" required>
          <datalist id="part_catalog">
            {% for part in parts %}<option value="{{ part.part_id }}">{{ part.part_name }}</option>{% endfor %}
          </datalist>
        </div>
        <div>
          <label for="order_qty">Order Quantity</label>
          <input id="order_qty" name="order_qty" type="number" min="1" step="1" placeholder="0" required>
        </div>
        <div>
          <label for="priority">Priority</label>
          <select id="priority" name="priority" required>
            <option value="STANDARD">STANDARD</option>
            <option value="URGENT">URGENT</option>
          </select>
        </div>
        <button id="submit_btn" class="primary" type="submit">Place Demo Order</button>
      </form>
      {% if status == 'placed' %}<div class="message success" role="status">Order recorded successfully.</div>{% endif %}
      {% if error %}<div class="message error" role="alert">{{ error }}</div>{% endif %}
    </section>

    <section class="panel" aria-labelledby="execution-log-title">
      <div class="panel-heading">
        <h2 id="execution-log-title"><span class="step">02</span>Live Order Execution Log</h2>
        <form method="post" action="{{ url_for('clear_orders') }}" onsubmit="return confirm('Clear all demo orders?');">
          <button id="clear_btn" class="danger" type="submit">Clear Orders</button>
        </form>
      </div>
      <div class="kpis">
        <article class="kpi">
          <div class="kpi-label">Total Orders Placed</div>
          <div id="total_orders" class="kpi-value">0</div>
          <div class="kpi-sub">Persisted execution records</div>
        </article>
        <article class="kpi">
          <div class="kpi-label">Total Spend vs Budget</div>
          <div id="total_spend" class="kpi-value">SGD 0.00</div>
          <div id="budget_remaining" class="kpi-sub">SGD 18,000.00 remaining</div>
          <div class="meter"><span id="budget_meter"></span></div>
        </article>
        <article class="kpi urgent">
          <div class="kpi-label">Urgent Contract Alerts</div>
          <div id="urgent_alerts" class="kpi-value">0</div>
          <div class="kpi-sub">Orders marked URGENT</div>
        </article>
      </div>
      <div class="table-wrap">
        <table id="orders_table">
          <thead><tr><th>Time (UTC)</th><th>Order ID</th><th>Part</th><th>Part Name</th><th class="numeric">Qty</th><th>Priority</th><th class="numeric">Contract Days</th><th class="numeric">Unit Cost</th><th class="numeric">Total</th></tr></thead>
          <tbody id="orders_body"></tbody>
        </table>
        <div id="empty_state" class="empty">No orders placed yet. The execution log refreshes every two seconds.</div>
      </div>
      <div style="padding: 12px 22px; border-top: 1px solid var(--line);"><span class="live">Live · polling /api/orders</span></div>
    </section>
  </main>
  <script>
    const money = new Intl.NumberFormat('en-SG', { style: 'currency', currency: 'SGD' });
    const textCell = (row, value, className = '') => {
      const cell = document.createElement('td');
      cell.textContent = value;
      if (className) cell.className = className;
      row.appendChild(cell);
    };
    async function refreshOrders() {
      try {
        const response = await fetch('/api/orders', { cache: 'no-store' });
        if (!response.ok) throw new Error('Order feed unavailable');
        const payload = await response.json();
        document.getElementById('total_orders').textContent = payload.kpis.total_orders;
        document.getElementById('total_spend').textContent = money.format(payload.kpis.total_spend_sgd);
        const remaining = payload.kpis.budget_remaining_sgd;
        document.getElementById('budget_remaining').textContent = money.format(Math.abs(remaining)) + (remaining >= 0 ? ' remaining' : ' over budget');
        document.getElementById('urgent_alerts').textContent = payload.kpis.urgent_alerts;
        document.getElementById('budget_meter').style.width = Math.min(payload.kpis.budget_utilization_pct, 100) + '%';

        const body = document.getElementById('orders_body');
        body.replaceChildren();
        for (const order of [...payload.orders].reverse()) {
          const row = document.createElement('tr');
          textCell(row, new Date(order.submitted_at).toISOString().replace('T', ' ').replace('.000Z', 'Z'));
          textCell(row, order.order_id);
          textCell(row, order.part_id);
          textCell(row, order.part_name);
          textCell(row, order.order_qty, 'numeric');
          const priorityCell = document.createElement('td');
          const badge = document.createElement('span');
          badge.className = 'badge ' + (order.priority === 'URGENT' ? 'badge-urgent' : 'badge-standard');
          badge.textContent = order.priority;
          priorityCell.appendChild(badge); row.appendChild(priorityCell);
          textCell(row, order.contract_days_left, 'numeric');
          textCell(row, money.format(order.unit_cost_sgd), 'numeric');
          textCell(row, money.format(order.total_cost), 'numeric');
          body.appendChild(row);
        }
        document.getElementById('empty_state').hidden = payload.orders.length !== 0;
      } catch (error) {
        console.error(error);
      }
    }
    refreshOrders();
    window.setInterval(refreshOrders, 2000);
  </script>
</body>
</html>
"""


def load_part_catalog() -> list[dict[str, Any]]:
    """Load the inventory fields needed by the form and cost calculation."""
    if not INVENTORY_CSV.exists():
        raise FileNotFoundError(f"Inventory file not found: {INVENTORY_CSV}")
    inventory = pd.read_csv(INVENTORY_CSV)
    required = {
        "part_id",
        "part_name",
        "unit_cost_sgd",
        "max_order_qty",
        "contract_days_left",
    }
    missing = sorted(required.difference(inventory.columns))
    if missing:
        raise ValueError(f"Inventory CSV is missing columns: {', '.join(missing)}")

    inventory["part_id"] = inventory["part_id"].astype(str).str.strip().str.upper()
    for column in ("unit_cost_sgd", "max_order_qty", "contract_days_left"):
        inventory[column] = pd.to_numeric(inventory[column], errors="raise")
    return inventory[list(required)].to_dict(orient="records")


def read_orders() -> list[dict[str, Any]]:
    """Return the persisted order list, or an empty list on first run."""
    if not ORDERS_LOG.exists():
        return []
    try:
        with ORDERS_LOG.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON in {ORDERS_LOG}") from exc
    if not isinstance(data, list):
        raise RuntimeError(f"Expected a JSON list in {ORDERS_LOG}")
    return data


def write_orders(orders: list[dict[str, Any]]) -> None:
    """Atomically replace the order log so interrupted writes do not corrupt it."""
    ORDERS_LOG.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = ORDERS_LOG.with_suffix(f"{ORDERS_LOG.suffix}.tmp")
    with temporary_path.open("w", encoding="utf-8") as handle:
        json.dump(orders, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary_path, ORDERS_LOG)


def calculate_kpis(orders: list[dict[str, Any]]) -> dict[str, float | int]:
    total_spend = round(sum(float(order["total_cost"]) for order in orders), 2)
    return {
        "total_orders": len(orders),
        "total_spend_sgd": total_spend,
        "budget_sgd": BUDGET_SGD,
        "budget_remaining_sgd": round(BUDGET_SGD - total_spend, 2),
        "budget_utilization_pct": round((total_spend / BUDGET_SGD) * 100, 2),
        "urgent_alerts": sum(order["priority"] == "URGENT" for order in orders),
    }


@app.get("/")
def index():
    return render_template_string(
        PAGE_TEMPLATE,
        parts=load_part_catalog(),
        status=request.args.get("status", ""),
        error=request.args.get("error", ""),
    )


@app.post("/submit-order")
def submit_order():
    values = request.get_json(silent=True) if request.is_json else request.form
    values = values or {}
    part_id = str(values.get("part_id", "")).strip().upper()
    priority = str(values.get("priority", "")).strip().upper()
    quantity_text = str(values.get("order_qty", "")).strip()

    catalog = {part["part_id"]: part for part in load_part_catalog()}
    if part_id not in catalog:
        return redirect(url_for("index", error="Select a valid part ID from the catalog"))
    if priority not in {"URGENT", "STANDARD"}:
        return redirect(url_for("index", error="Priority must be URGENT or STANDARD"))
    try:
        order_qty = int(quantity_text)
    except ValueError:
        return redirect(url_for("index", error="Order quantity must be a whole number"))

    part = catalog[part_id]
    max_order_qty = int(part["max_order_qty"])
    if order_qty < 1 or order_qty > max_order_qty:
        return redirect(
            url_for("index", error=f"Order quantity must be between 1 and {max_order_qty}")
        )

    unit_cost = float(part["unit_cost_sgd"])
    order = {
        "order_id": f"PO-{uuid.uuid4().hex[:8].upper()}",
        "submitted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "part_id": part_id,
        "part_name": str(part["part_name"]),
        "order_qty": order_qty,
        "priority": priority,
        "contract_days_left": int(part["contract_days_left"]),
        "unit_cost_sgd": round(unit_cost, 2),
        "total_cost": round(unit_cost * order_qty, 2),
    }

    with LOG_LOCK:
        orders = read_orders()
        orders.append(order)
        write_orders(orders)

    if request.is_json:
        return jsonify(order), 201
    return redirect(url_for("index", status="placed"))


@app.get("/api/orders")
def api_orders():
    with LOG_LOCK:
        orders = read_orders()
    return jsonify({"orders": orders, "kpis": calculate_kpis(orders)})


@app.post("/clear-orders")
def clear_orders():
    with LOG_LOCK:
        write_orders([])
    if request.is_json:
        return jsonify({"cleared": True})
    return redirect(url_for("index"))


@app.get("/health")
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
