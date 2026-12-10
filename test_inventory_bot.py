from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import portal
from optimize_orders import DEFAULT_BUDGET_SGD, DEFAULT_INPUT, optimize_inventory


class OptimizationTests(unittest.TestCase):
    def test_solution_respects_integrality_bounds_and_budget(self) -> None:
        result = optimize_inventory(DEFAULT_INPUT)
        self.assertTrue(np.allclose(result["order_qty"], np.rint(result["order_qty"])))
        self.assertTrue((result["order_qty"] >= 0).all())
        self.assertTrue((result["order_qty"] <= result["max_order_qty"]).all())
        self.assertLessEqual(float(result["total_cost"].sum()), DEFAULT_BUDGET_SGD + 1e-6)

    def test_priority_business_rule(self) -> None:
        result = optimize_inventory(DEFAULT_INPUT).set_index("part_id")
        self.assertEqual(result.loc["QC-104", "priority"], "URGENT")
        self.assertEqual(result.loc["AGV-209", "priority"], "STANDARD")
        self.assertEqual(result.loc["RTG-305", "priority"], "URGENT")


class PortalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.log_path = Path(self.temporary_directory.name) / "orders_log.json"
        self.log_patch = patch.object(portal, "ORDERS_LOG", self.log_path)
        self.log_patch.start()
        portal.app.config.update(TESTING=True)
        self.client = portal.app.test_client()

    def tearDown(self) -> None:
        self.log_patch.stop()
        self.temporary_directory.cleanup()

    def test_submit_list_and_clear_order(self) -> None:
        response = self.client.post(
            "/submit-order",
            data={"part_id": "QC-101", "order_qty": "2", "priority": "URGENT"},
        )
        self.assertEqual(response.status_code, 302)

        payload = self.client.get("/api/orders").get_json()
        self.assertEqual(payload["kpis"]["total_orders"], 1)
        self.assertEqual(payload["kpis"]["total_spend_sgd"], 840.0)
        self.assertEqual(payload["kpis"]["urgent_alerts"], 1)
        self.assertEqual(payload["orders"][0]["part_id"], "QC-101")

        clear_response = self.client.post("/clear-orders")
        self.assertEqual(clear_response.status_code, 302)
        with self.log_path.open(encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), [])

    def test_rejects_quantity_above_part_limit(self) -> None:
        response = self.client.post(
            "/submit-order",
            data={"part_id": "QC-101", "order_qty": "31", "priority": "STANDARD"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("Order+quantity+must+be+between+1+and+30", response.location)
        self.assertFalse(self.log_path.exists())


if __name__ == "__main__":
    unittest.main()
