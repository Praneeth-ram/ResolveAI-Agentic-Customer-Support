
import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, inspect, text

from commerce.scripts.verify_return_refund import (
    ReturnRefundVerifier,
)


BASE_URL = "http://127.0.0.1:8001"

API = "/api/v1"

REPORT_DIR = Path("commerce/verification/reports")

SEED_REPORT_DIR = Path("commerce/seeds/reports")

EXPECTED_SEED_BATCH = "c53f8e62c8"

PHASES = {
    "4.12.7": "Shipment API Verification",
    "4.12.8": "Return and Refund API Verification",
    "4.12.9": "Business Operations API Verification",
    "4.12.10": "Negative and Edge-Case Verification",
    "4.12.11": "Database Integrity Verification",
    "4.12.12": "Final Backend Acceptance",
}


class FinalVerifier(ReturnRefundVerifier):

    def __init__(
        self,
        base_url: str,
        database_url: str,
    ):

        super().__init__(base_url)

        self.database_url = database_url

        self.phase_results = {}

        self.shipment_scenarios = {}

        self.return_refund_scenarios = {}

        self.database_statistics = {}

        self.seed_statistics = {}

        self.previous_reports = {}

        self.business_orders = []

    # =====================================================
    # COMMON UTILITIES
    # =====================================================

    @staticmethod
    def money(value):

        return Decimal(str(value))

    @staticmethod
    def extract_items(data, *keys):

        if isinstance(data, list):
            return data

        if isinstance(data, dict):

            for key in ("items", *keys):

                if isinstance(data.get(key), list):
                    return data[key]

        raise ValueError("Unexpected collection response")

    def get_json(
        self,
        module,
        test,
        path,
        params=None,
        expected=200,
    ):

        response = self.client.get(
            path,
            params=params,
        )

        if not self.check_status(
            module,
            test,
            response,
            expected,
        ):
            return None

        return response.json()

    def execute_phase(
        self,
        phase,
        function,
    ):

        print("\n" + "=" * 65)

        print(f"PHASE {phase} - {PHASES[phase]}")

        print("=" * 65)

        start_index = len(self.results)

        try:

            function()

        except Exception as exc:

            self.add_result(
                "System",
                f"Phase {phase} execution",
                False,
                f"{type(exc).__name__}: {str(exc)[:500]}",
            )

        phase_checks = self.results[start_index:]

        passed = sum(
            item["status"] == "PASS"
            for item in phase_checks
        )

        failed = sum(
            item["status"] == "FAIL"
            for item in phase_checks
        )

        self.phase_results[phase] = {
            "name": PHASES[phase],
            "total": len(phase_checks),
            "passed": passed,
            "failed": failed,
            "status": (
                "PASS"
                if phase_checks and failed == 0
                else "FAIL"
            ),
        }

        print(
            f"\nPhase {phase}: "
            f"{passed}/{len(phase_checks)} passed"
        )

    # =====================================================
    # COMMON TEST DATA SETUP
    # =====================================================

    def prepare_verification_data(self):

        setup_complete = (
            self.authenticate()
            and self.create_test_customer()
            and self.create_test_product()
            and self.create_test_inventory()
        )

        if not setup_complete:

            self.add_result(
                "Setup",
                "Consolidated verification setup",
                False,
            )

            return False

        inventory = self.get_inventory(
            "Retrieve verification inventory"
        )

        if inventory is None:
            return False

        available = inventory["available_quantity"]

        if available < 50:

            if not self.inventory_action(
                "restock",
                50 - available,
            ):
                return False

        return True

    # =====================================================
    # PHASE 4.12.7
    # SHIPMENT API VERIFICATION
    # =====================================================

    def verify_shipments(self):

        self.scenario_records = {}

        scenarios = [
            self.verify_successful_delivery,
            self.verify_failed_delivery_and_reattempt,
            self.verify_return_to_origin,
            self.verify_shipment_cancellation,
        ]

        for scenario in scenarios:

            completed = scenario()

            self.add_result(
                "Shipment Scenarios",
                scenario.__name__,
                bool(completed),
            )

        if self.shipment_ids:

            self.verify_shipment_validation()

            self.verify_shipment_pagination()

            self.verify_shipment_integrity()

        self.shipment_scenarios = dict(
            self.scenario_records
        )

        self.add_result(
            "Shipment Scenarios",
            "All shipment scenarios completed",
            len(self.shipment_scenarios) == 4,
        )

    # =====================================================
    # PHASE 4.12.8
    # RETURN AND REFUND API VERIFICATION
    # =====================================================

    def verify_returns_and_refunds(self):

        self.scenario_records = {}

        scenarios = [
            self.verify_successful_refund,
            self.verify_failed_refund_retry,
            self.verify_refund_timeout,
            self.verify_refund_cancellation,
            self.verify_rejected_return,
            self.verify_failed_inspection,
            self.verify_cancelled_return,
        ]

        for scenario in scenarios:

            completed = scenario()

            self.add_result(
                "Return Refund Scenarios",
                scenario.__name__,
                bool(completed),
            )

        if self.return_ids:

            self.verify_return_validation()

        if self.refund_ids:

            self.verify_refund_validation()

        self.verify_pagination(
            "returns",
            "Return Pagination",
        )

        self.verify_pagination(
            "refunds",
            "Refund Pagination",
        )

        self.verify_return_refund_integrity()

        self.return_refund_scenarios = dict(
            self.scenario_records
        )

        self.add_result(
            "Return Refund Scenarios",
            "All return and refund scenarios completed",
            len(self.return_refund_scenarios) == 7,
        )

    # =====================================================
    # PHASE 4.12.9
    # BUSINESS OPERATIONS API VERIFICATION
    # =====================================================

    def collect_business_orders(self):

        order_ids = set(self.order_ids)

        for records in (
            self.shipment_scenarios,
            self.return_refund_scenarios,
        ):

            for record in records.values():

                order_ids.add(record["order_id"])

        seed_report = (
            SEED_REPORT_DIR
            / f"seed_report_{EXPECTED_SEED_BATCH}.json"
        )

        if seed_report.exists():

            data = json.loads(
                seed_report.read_text(encoding="utf-8")
            )

            seen_scenarios = set()

            for record in data.get("orders", []):

                if not isinstance(record, dict):
                    continue

                scenario = record.get("scenario")

                order_id = record.get("order_id")

                if (
                    scenario
                    and order_id
                    and scenario not in seen_scenarios
                ):

                    seen_scenarios.add(scenario)

                    order_ids.add(order_id)

        self.business_orders = sorted(order_ids)

        self.add_result(
            "Business Operations",
            "Business verification orders available",
            bool(self.business_orders),
            f"Orders selected: {len(self.business_orders)}",
        )

    def verify_order_summary(self, order_id):

        module = "Business Order Summary"

        data = self.get_json(
            module,
            f"Retrieve summary: {order_id}",
            f"{API}/business/orders/{order_id}/summary",
        )

        if data is None:
            return None

        order = self.get_order(order_id)

        if order is None:
            return None

        summary_order = data.get("order", {})

        checks = [
            (
                "Summary order identity",
                summary_order.get("id") == order_id,
            ),
            (
                "Summary customer identity",
                summary_order.get("customer_id")
                == order.get("customer_id"),
            ),
            (
                "Summary order status consistency",
                summary_order.get("order_status")
                == order.get("status"),
            ),
            (
                "Summary order amount consistency",
                self.money(summary_order["total_amount"])
                == self.money(order["total_amount"]),
            ),
            (
                "Summary payments collection",
                isinstance(data.get("payments"), list),
            ),
            (
                "Summary refunds collection",
                isinstance(data.get("refunds"), list),
            ),
            (
                "Summary shipment field available",
                "shipment" in data,
            ),
            (
                "Summary return field available",
                "return_request" in data,
            ),
        ]

        for test, passed in checks:

            self.add_result(
                module,
                f"{test}: {order_id}",
                passed,
            )

        return data

    def verify_business_tracking(
        self,
        order_id,
        summary,
    ):

        module = "Business Order Tracking"

        data = self.get_json(
            module,
            f"Retrieve tracking: {order_id}",
            f"{API}/business/orders/{order_id}/tracking",
        )

        if data is None:
            return

        shipment = summary.get("shipment")

        checks = [
            (
                "Tracking order identity",
                data.get("order_id") == order_id,
            ),
            (
                "Tracking order status consistency",
                data.get("order_status")
                == summary["order"]["order_status"],
            ),
            (
                "Shipment availability consistency",
                data.get("shipment_available")
                is bool(shipment),
            ),
            (
                "Tracking message available",
                bool(data.get("message")),
            ),
        ]

        if shipment:

            tracking_shipment = data.get("shipment") or {}

            checks.extend([
                (
                    "Shipment identity consistency",
                    tracking_shipment.get("id")
                    == shipment.get("id"),
                ),
                (
                    "Tracking number consistency",
                    tracking_shipment.get("tracking_number")
                    == shipment.get("tracking_number"),
                ),
                (
                    "Shipment status consistency",
                    tracking_shipment.get("shipment_status")
                    == shipment.get("shipment_status"),
                ),
            ])

        else:

            checks.append((
                "Missing shipment represented correctly",
                data.get("shipment") is None,
            ))

        for test, passed in checks:

            self.add_result(module, test, passed)

    def verify_business_payment(
        self,
        order_id,
        summary,
    ):

        module = "Business Payment Verification"

        data = self.get_json(
            module,
            f"Verify payment: {order_id}",
            (
                f"{API}/business/orders/"
                f"{order_id}/payment-verification"
            ),
        )

        if data is None:
            return

        order = summary["order"]

        payments = summary["payments"]

        refunds = summary["refunds"]

        order_amount = self.money(
            order["total_amount"]
        )

        paid_amount = sum(
            (
                self.money(payment["amount"])
                for payment in payments
                if payment.get("payment_status") == "SUCCESS"
            ),
            Decimal("0.00"),
        )

        refunded_amount = sum(
            (
                self.money(refund["amount"])
                for refund in refunds
                if refund.get("refund_status") == "SUCCESS"
            ),
            Decimal("0.00"),
        )

        net_paid = paid_amount - refunded_amount

        expected_verified = (
            any(
                payment.get("payment_status") == "SUCCESS"
                for payment in payments
            )
            and paid_amount == order_amount
        )

        checks = [
            (
                "Payment verification order identity",
                data.get("order_id") == order_id,
            ),
            (
                "Order amount consistency",
                self.money(data["order_amount"])
                == order_amount,
            ),
            (
                "Paid amount calculated correctly",
                self.money(data["paid_amount"])
                == paid_amount,
            ),
            (
                "Refunded amount calculated correctly",
                self.money(data["refunded_amount"])
                == refunded_amount,
            ),
            (
                "Net paid amount calculated correctly",
                self.money(data["net_paid_amount"])
                == net_paid,
            ),
            (
                "Payment verification flag consistency",
                data.get("payment_verified")
                is expected_verified,
            ),
            (
                "Outstanding amount is nonnegative",
                self.money(data["outstanding_amount"])
                >= 0,
            ),
            (
                "Refunded amount does not exceed paid amount",
                refunded_amount <= paid_amount,
            ),
            (
                "Payment verification message available",
                bool(data.get("message")),
            ),
        ]

        if order["order_status"] == "CANCELLED":

            checks.append((
                "Cancelled order has zero outstanding amount",
                self.money(data["outstanding_amount"]) == 0,
            ))

        for test, passed in checks:

            self.add_result(module, test, passed)

    def verify_business_refund(
        self,
        order_id,
        summary,
    ):

        module = "Business Refund Tracking"

        data = self.get_json(
            module,
            f"Retrieve refund tracking: {order_id}",
            (
                f"{API}/business/orders/"
                f"{order_id}/refund-tracking"
            ),
        )

        if data is None:
            return

        refunds = summary["refunds"]

        return_request = summary.get("return_request")

        expected_amount = sum(
            (
                self.money(refund["amount"])
                for refund in refunds
                if refund.get("refund_status") == "SUCCESS"
            ),
            Decimal("0.00"),
        )

        checks = [
            (
                "Refund tracking order identity",
                data.get("order_id") == order_id,
            ),
            (
                "Refund availability consistency",
                data.get("refund_available")
                is bool(refunds),
            ),
            (
                "Total refunded amount consistency",
                self.money(data["total_refunded_amount"])
                == expected_amount,
            ),
            (
                "Refund tracking message available",
                bool(data.get("message")),
            ),
            (
                "Refund collection consistency",
                isinstance(data.get("refunds"), list)
                and {
                    item["id"]
                    for item in data["refunds"]
                }
                == {
                    item["id"]
                    for item in refunds
                },
            ),
        ]

        if return_request:

            checks.extend([
                (
                    "Refund return identity consistency",
                    data.get("return_request_id")
                    == return_request.get("id"),
                ),
                (
                    "Refund return status consistency",
                    data.get("return_status")
                    == return_request.get("return_status"),
                ),
            ])

        for test, passed in checks:

            self.add_result(module, test, passed)

    def verify_business_cancellation(
        self,
        order_id,
        summary,
    ):

        module = "Business Cancellation Eligibility"

        data = self.get_json(
            module,
            f"Check cancellation eligibility: {order_id}",
            (
                f"{API}/business/orders/"
                f"{order_id}/cancellation-eligibility"
            ),
        )

        if data is None:
            return

        order_status = summary["order"]["order_status"]

        shipment = summary.get("shipment") or {}

        payments = summary["payments"]

        checks = [
            (
                "Cancellation order identity",
                data.get("order_id") == order_id,
            ),
            (
                "Cancellation order status consistency",
                data.get("order_status") == order_status,
            ),
            (
                "Cancellation eligibility is boolean",
                isinstance(data.get("eligible"), bool),
            ),
            (
                "Cancellation reason available",
                bool(data.get("reason")),
            ),
            (
                "Refund requirement is boolean",
                isinstance(data.get("refund_required"), bool),
            ),
            (
                "Refund amount is nonnegative",
                self.money(data["refund_amount"]) >= 0,
            ),
        ]

        blocked = (
            order_status in {
                "CANCELLED",
                "DELIVERED",
                "SHIPPED",
            }
            or shipment.get("shipment_status") in {
                "SHIPPED",
                "IN_TRANSIT",
                "OUT_FOR_DELIVERY",
                "DELIVERED",
                "DELIVERY_FAILED",
                "RETURNED_TO_ORIGIN",
            }
            or any(
                payment.get("payment_status") == "PROCESSING"
                for payment in payments
            )
            or bool(summary.get("return_request"))
        )

        if blocked:

            checks.append((
                "Cancellation blocked by domain policy",
                data.get("eligible") is False,
            ))

        for test, passed in checks:

            self.add_result(module, test, passed)

    def verify_business_return_eligibility(
        self,
        order_id,
    ):

        module = "Business Return Eligibility"

        business_data = self.get_json(
            module,
            "Retrieve business return eligibility",
            (
                f"{API}/business/orders/"
                f"{order_id}/return-eligibility"
            ),
        )

        direct_data = self.get_json(
            module,
            "Retrieve direct return eligibility",
            f"{API}/returns/eligibility/{order_id}",
        )

        if business_data is None or direct_data is None:
            return

        self.add_result(
            module,
            "Return eligibility is boolean",
            isinstance(business_data.get("eligible"), bool),
        )

        self.add_result(
            module,
            "Business and direct eligibility agree",
            business_data.get("eligible")
            == direct_data.get("eligible"),
        )

    def verify_customer_order_history(self):

        module = "Business Customer History"

        customer_id = self.customer_id

        path = (
            f"{API}/business/customers/"
            f"{customer_id}/orders"
        )

        pages = []

        for page in (1, 2):

            data = self.get_json(
                module,
                f"Retrieve customer order page {page}",
                path,
                params={
                    "page": page,
                    "page_size": 5,
                },
            )

            if data is None:
                continue

            orders = data.get("orders", [])

            self.add_result(
                module,
                "Customer identity consistency",
                data.get("customer_id") == customer_id,
            )

            self.add_result(
                module,
                "Customer order page size respected",
                len(orders) <= 5,
            )

            self.add_result(
                module,
                "Customer history pagination consistency",
                data.get("page") == page
                and data.get("page_size") == 5,
            )

            self.add_result(
                module,
                "All orders belong to requested customer",
                all(
                    order.get("customer_id") == customer_id
                    for order in orders
                ),
            )

            self.add_result(
                module,
                "Customer history total is valid",
                isinstance(data.get("total"), int)
                and data["total"] >= len(orders),
            )

            pages.append({
                order["id"]
                for order in orders
            })

        self.add_result(
            module,
            "Customer order pages do not overlap",
            len(pages) == 2
            and bool(pages[0])
            and bool(pages[1])
            and pages[0].isdisjoint(pages[1]),
        )

        data = self.get_json(
            module,
            "Filter delivered customer orders",
            path,
            params={
                "page": 1,
                "page_size": 10,
                "order_status": "DELIVERED",
            },
        )

        if data is not None:

            orders = data.get("orders", [])

            self.add_result(
                module,
                "Customer order status filter respected",
                bool(orders)
                and all(
                    order.get("order_status") == "DELIVERED"
                    for order in orders
                ),
            )

    def verify_business_operations(self):

        self.collect_business_orders()

        for order_id in self.business_orders:

            print(f"\nBusiness order: {order_id}")

            summary = self.verify_order_summary(order_id)

            if summary is None:
                continue

            self.verify_business_tracking(
                order_id,
                summary,
            )

            self.verify_business_payment(
                order_id,
                summary,
            )

            self.verify_business_refund(
                order_id,
                summary,
            )

            self.verify_business_cancellation(
                order_id,
                summary,
            )

            self.verify_business_return_eligibility(
                order_id,
            )

        self.verify_customer_order_history()

    # =====================================================
    # PHASE 4.12.10
    # NEGATIVE AND EDGE-CASE VERIFICATION
    # =====================================================

    def verify_negative_cases(self):

        module = "Negative and Edge Cases"

        missing_id = str(uuid4())

        order_id = self.order_ids[0]

        customer_id = self.customer_id

        missing_paths = [
            f"{API}/orders/{missing_id}",
            f"{API}/payments/{missing_id}",
            f"{API}/shipments/{missing_id}",
            f"{API}/returns/{missing_id}",
            f"{API}/refunds/{missing_id}",
            f"{API}/business/orders/{missing_id}/summary",
            f"{API}/business/orders/{missing_id}/tracking",
            (
                f"{API}/business/orders/"
                f"{missing_id}/payment-verification"
            ),
            (
                f"{API}/business/orders/"
                f"{missing_id}/refund-tracking"
            ),
            (
                f"{API}/business/orders/"
                f"{missing_id}/cancellation-eligibility"
            ),
            (
                f"{API}/business/orders/"
                f"{missing_id}/return-eligibility"
            ),
            (
                f"{API}/business/customers/"
                f"{missing_id}/orders"
            ),
        ]

        for path in missing_paths:

            response = self.client.get(path)

            self.check_status(
                module,
                f"Missing resource rejected: {path}",
                response,
                404,
            )

        for resource in (
            "orders",
            "payments",
            "shipments",
            "returns",
            "refunds",
        ):

            response = self.client.get(
                f"{API}/{resource}/invalid-uuid"
            )

            self.check_status(
                module,
                f"Invalid UUID rejected: {resource}",
                response,
                422,
            )

        for resource in (
            "customers",
            "products",
            "inventory",
            "orders",
        ):

            for params in (
                {"limit": 0, "offset": 0},
                {"limit": 5, "offset": -1},
            ):

                response = self.client.get(
                    f"{API}/{resource}",
                    params=params,
                )

                self.check_status(
                    module,
                    f"Invalid pagination: {resource} {params}",
                    response,
                    422,
                )

        for resource in (
            "payments",
            "shipments",
            "returns",
            "refunds",
        ):

            for params in (
                {"page": 0, "page_size": 5},
                {"page": 1, "page_size": 0},
            ):

                response = self.client.get(
                    f"{API}/{resource}",
                    params=params,
                )

                self.check_status(
                    module,
                    f"Invalid pagination: {resource} {params}",
                    response,
                    422,
                )

        history_path = (
            f"{API}/business/customers/"
            f"{customer_id}/orders"
        )

        for params in (
            {"page": 0, "page_size": 5},
            {"page": 1, "page_size": 0},
            {"order_status": "INVALID_STATUS"},
        ):

            response = self.client.get(
                history_path,
                params=params,
            )

            self.check_status(
                module,
                f"Invalid customer history query: {params}",
                response,
                422,
            )

        response = self.client.post(
            f"{API}/orders",
            json={},
            headers={
                "Idempotency-Key": str(uuid4()),
            },
        )

        self.check_status(
            module,
            "Empty order payload rejected",
            response,
            422,
        )

        response = self.client.post(
            f"{API}/inventory/{self.inventory_id}/restock",
            json={"quantity": -100},
        )

        self.check_status(
            module,
            "Negative restock quantity rejected",
            response,
            422,
        )

        response = self.client.post(
            f"{API}/inventory/{self.inventory_id}/restock",
            json={"quantity": 0},
        )

        self.check_status(
            module,
            "Zero restock quantity rejected",
            response,
            422,
        )

        response = self.client.post(
            f"{API}/payments",
            json={
                "order_id": order_id,
                "payment_method": "INVALID_METHOD",
            },
            headers={
                "Idempotency-Key": str(uuid4()),
            },
        )

        self.check_status(
            module,
            "Unsupported payment method rejected",
            response,
            422,
        )

        self.verify_unauthorized_requests()

    def verify_unauthorized_requests(self):

        module = "Authorization Edge Cases"

        import httpx

        paths = [
            f"{API}/customers",
            f"{API}/products",
            f"{API}/inventory",
            f"{API}/orders",
            f"{API}/payments",
            f"{API}/shipments",
            f"{API}/returns",
            f"{API}/refunds",
            (
                f"{API}/business/orders/"
                f"{self.order_ids[0]}/summary"
            ),
        ]

        with httpx.Client(
            base_url=self.base_url,
            timeout=30,
        ) as public_client:

            for path in paths:

                response = public_client.get(path)

                self.check_status(
                    module,
                    f"Missing token rejected: {path}",
                    response,
                    401,
                )

                response = public_client.get(
                    path,
                    headers={
                        "Authorization": "Bearer invalid.token.value",
                    },
                )

                self.check_status(
                    module,
                    f"Invalid token rejected: {path}",
                    response,
                    401,
                )

    # =====================================================
    # PHASE 4.12.11
    # DATABASE INTEGRITY VERIFICATION
    # =====================================================

    def verify_database_integrity(self):

        module = "Database Integrity"

        engine = create_engine(
            self.database_url,
            pool_pre_ping=True,
        )

        try:

            with engine.connect() as connection:

                with connection.begin():

                    connection.execute(
                        text(
                            "SET TRANSACTION "
                            "ISOLATION LEVEL REPEATABLE READ, "
                            "READ ONLY"
                        )
                    )

                    self.add_result(
                        module,
                        "PostgreSQL connection established",
                        connection.execute(
                            text("SELECT 1")
                        ).scalar_one() == 1,
                    )

                    self.verify_database_tables(
                        connection
                    )

                    self.verify_database_constraints(
                        connection
                    )

                    self.verify_database_relationships(
                        connection
                    )

                    self.verify_database_statuses(
                        connection
                    )

                    self.verify_seed_reconciliation(
                        connection
                    )

        finally:

            engine.dispose()

    def verify_database_tables(self, connection):

        module = "Database Tables"

        required_tables = [
            "customers",
            "products",
            "inventory",
            "orders",
            "order_items",
            "payments",
            "payment_status_history",
            "shipments",
            "shipment_status_history",
            "return_requests",
            "refunds",
            "users",
            "alembic_version",
        ]

        inspector = inspect(connection)

        actual_tables = set(
            inspector.get_table_names()
        )

        for table in required_tables:

            exists = table in actual_tables

            self.add_result(
                module,
                f"Required table exists: {table}",
                exists,
            )

            if exists:

                count = connection.execute(
                    text(
                        f'SELECT COUNT(*) FROM "{table}"'
                    )
                ).scalar_one()

                self.database_statistics[table] = count

                self.add_result(
                    module,
                    f"Table contains records: {table}",
                    count > 0,
                    f"Records: {count}",
                )

    def run_integrity_queries(
        self,
        connection,
        module,
        queries,
    ):

        for name, query in queries.items():

            try:

                # A failed SQL statement must not invalidate
                # the entire PostgreSQL verification transaction.

                with connection.begin_nested():

                    rows = connection.execute(
                        text(query)
                    ).fetchall()

                self.add_result(
                    module,
                    name,
                    len(rows) == 0,
                    (
                        f"Violations: {len(rows)}; "
                        f"Sample: {str(rows[:3])[:500]}"
                    ),
                )

            except Exception as exc:

                self.add_result(
                    module,
                    name,
                    False,
                    f"SQL execution error: {str(exc)[:500]}",
                )

    def verify_database_constraints(self, connection):

        queries = {

            "Duplicate customer emails": """
                SELECT LOWER(email), COUNT(*)
                FROM customers
                GROUP BY LOWER(email)
                HAVING COUNT(*) > 1
            """,

            "Duplicate customer codes": """
                SELECT customer_code, COUNT(*)
                FROM customers
                GROUP BY customer_code
                HAVING COUNT(*) > 1
            """,

            "Duplicate product codes": """
                SELECT product_code, COUNT(*)
                FROM products
                GROUP BY product_code
                HAVING COUNT(*) > 1
            """,

            "Negative product prices": """
                SELECT id
                FROM products
                WHERE price < 0
            """,

            "Duplicate inventory product records": """
                SELECT product_id, COUNT(*)
                FROM inventory
                GROUP BY product_id
                HAVING COUNT(*) > 1
            """,

            "Invalid inventory quantities": """
                SELECT id
                FROM inventory
                WHERE stock_quantity < 0
                   OR reserved_quantity < 0
                   OR reserved_quantity > stock_quantity
                   OR reorder_level < 0
            """,

            "Duplicate order numbers": """
                SELECT order_number, COUNT(*)
                FROM orders
                GROUP BY order_number
                HAVING COUNT(*) > 1
            """,

            "Invalid order monetary values": """
                SELECT id
                FROM orders
                WHERE subtotal < 0
                   OR total_amount < 0
                   OR discount_amount < 0
                   OR shipping_charge < 0
                   OR tax_amount < 0
            """,

            "Incorrect order total calculations": """
                SELECT id
                FROM orders
                WHERE total_amount <>
                    subtotal
                    - discount_amount
                    + shipping_charge
                    + tax_amount
            """,

            "Invalid order item quantities": """
                SELECT id
                FROM order_items
                WHERE quantity <= 0
            """,

            "Orders without items": """
                SELECT o.id
                FROM orders o
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM order_items oi
                    WHERE oi.order_id = o.id
                )
            """,

            "Duplicate successful payments": """
                SELECT order_id, COUNT(*)
                FROM payments
                WHERE payment_status = 'SUCCESS'
                GROUP BY order_id
                HAVING COUNT(*) > 1
            """,

            "Duplicate active payments": """
                SELECT order_id, COUNT(*)
                FROM payments
                WHERE payment_status IN (
                    'PENDING', 'PROCESSING'
                )
                GROUP BY order_id
                HAVING COUNT(*) > 1
            """,

            "Duplicate payment attempts": """
                SELECT order_id, attempt_number, COUNT(*)
                FROM payments
                GROUP BY order_id, attempt_number
                HAVING COUNT(*) > 1
            """,

            "Duplicate payment transaction identifiers": """
                SELECT transaction_id, COUNT(*)
                FROM payments
                WHERE transaction_id IS NOT NULL
                GROUP BY transaction_id
                HAVING COUNT(*) > 1
            """,

            "Duplicate payment idempotency keys": """
                SELECT idempotency_key, COUNT(*)
                FROM payments
                WHERE idempotency_key IS NOT NULL
                GROUP BY idempotency_key
                HAVING COUNT(*) > 1
            """,

            "Payment amount differs from order amount": """
                SELECT p.id
                FROM payments p
                JOIN orders o ON o.id = p.order_id
                WHERE p.amount <> o.total_amount
            """,

            "Successful payments without timestamp": """
                SELECT id
                FROM payments
                WHERE payment_status = 'SUCCESS'
                  AND paid_at IS NULL
            """,

            "Duplicate shipments per order": """
                SELECT order_id, COUNT(*)
                FROM shipments
                GROUP BY order_id
                HAVING COUNT(*) > 1
            """,

            "Duplicate shipment tracking numbers": """
                SELECT tracking_number, COUNT(*)
                FROM shipments
                GROUP BY tracking_number
                HAVING COUNT(*) > 1
            """,

            "Invalid shipment timestamps": """
                SELECT id
                FROM shipments
                WHERE delivered_at < shipped_at
            """,

            "Delivered shipments without timestamps": """
                SELECT id
                FROM shipments
                WHERE shipment_status = 'DELIVERED'
                  AND (
                    shipped_at IS NULL
                    OR delivered_at IS NULL
                  )
            """,

            "Duplicate shipment history events": """
                SELECT shipment_id, event_number, COUNT(*)
                FROM shipment_status_history
                GROUP BY shipment_id, event_number
                HAVING COUNT(*) > 1
            """,

            "Duplicate return requests": """
                SELECT order_id, COUNT(*)
                FROM return_requests
                GROUP BY order_id
                HAVING COUNT(*) > 1
            """,

            "Duplicate return numbers": """
                SELECT return_number, COUNT(*)
                FROM return_requests
                GROUP BY return_number
                HAVING COUNT(*) > 1
            """,

            "Duplicate successful refunds": """
                SELECT return_request_id, COUNT(*)
                FROM refunds
                WHERE refund_status = 'SUCCESS'
                GROUP BY return_request_id
                HAVING COUNT(*) > 1
            """,

            "Duplicate active refunds": """
                SELECT return_request_id, COUNT(*)
                FROM refunds
                WHERE refund_status IN (
                    'PENDING', 'PROCESSING'
                )
                GROUP BY return_request_id
                HAVING COUNT(*) > 1
            """,

            "Duplicate refund attempts": """
                SELECT
                    return_request_id,
                    attempt_number,
                    COUNT(*)
                FROM refunds
                GROUP BY return_request_id, attempt_number
                HAVING COUNT(*) > 1
            """,

            "Duplicate refund numbers": """
                SELECT refund_number, COUNT(*)
                FROM refunds
                GROUP BY refund_number
                HAVING COUNT(*) > 1
            """,

            "Duplicate refund idempotency keys": """
                SELECT idempotency_key, COUNT(*)
                FROM refunds
                WHERE idempotency_key IS NOT NULL
                GROUP BY idempotency_key
                HAVING COUNT(*) > 1
            """,

            "Refund amount exceeds payment amount": """
                SELECT p.id
                FROM payments p
                JOIN refunds r ON r.payment_id = p.id
                WHERE r.refund_status = 'SUCCESS'
                GROUP BY p.id, p.amount
                HAVING SUM(r.amount) > p.amount
            """,

            "Successful refunds without timestamp": """
                SELECT id
                FROM refunds
                WHERE refund_status = 'SUCCESS'
                  AND processed_at IS NULL
            """,

            "Completed returns without successful refunds": """
                SELECT rr.id
                FROM return_requests rr
                WHERE rr.return_status = 'COMPLETED'
                  AND NOT EXISTS (
                    SELECT 1
                    FROM refunds r
                    WHERE r.return_request_id = rr.id
                      AND r.refund_status = 'SUCCESS'
                  )
            """,

            "Successful refunds without completed returns": """
                SELECT r.id
                FROM refunds r
                JOIN return_requests rr
                    ON rr.id = r.return_request_id
                WHERE r.refund_status = 'SUCCESS'
                  AND rr.return_status <> 'COMPLETED'
            """,

            "Duplicate user emails": """
                SELECT LOWER(email), COUNT(*)
                FROM users
                GROUP BY LOWER(email)
                HAVING COUNT(*) > 1
            """,

            "Invalid user token versions": """
                SELECT id
                FROM users
                WHERE token_version < 0
            """,
        }

        self.run_integrity_queries(
            connection,
            "Database Constraints",
            queries,
        )

    def verify_database_relationships(self, connection):

        relationships = [
            ("orders", "customer_id", "customers"),
            ("order_items", "order_id", "orders"),
            ("order_items", "product_id", "products"),
            ("inventory", "product_id", "products"),
            ("payments", "order_id", "orders"),
            (
                "payment_status_history",
                "payment_id",
                "payments",
            ),
            ("shipments", "order_id", "orders"),
            (
                "shipment_status_history",
                "shipment_id",
                "shipments",
            ),
            ("return_requests", "order_id", "orders"),
            ("refunds", "payment_id", "payments"),
            (
                "refunds",
                "return_request_id",
                "return_requests",
            ),
        ]

        queries = {}

        for child, foreign_key, parent in relationships:

            queries[
                f"Orphan records: {child}.{foreign_key}"
            ] = f"""
                SELECT child.id
                FROM "{child}" child
                LEFT JOIN "{parent}" parent
                    ON child."{foreign_key}" = parent.id
                WHERE child."{foreign_key}" IS NOT NULL
                  AND parent.id IS NULL
            """

        queries["Refund and payment order consistency"] = """
            SELECT r.id
            FROM refunds r
            JOIN payments p ON p.id = r.payment_id
            JOIN return_requests rr
                ON rr.id = r.return_request_id
            WHERE p.order_id <> rr.order_id
        """

        queries["Refund and return order consistency"] = """
            SELECT r.id
            FROM refunds r
            JOIN payments p ON p.id = r.payment_id
            JOIN return_requests rr
                ON rr.id = r.return_request_id
            WHERE rr.order_id <> p.order_id
        """

        queries["Refunds linked to unsuccessful payments"] = """
            SELECT r.id
            FROM refunds r
            JOIN payments p ON p.id = r.payment_id
            WHERE p.payment_status <> 'SUCCESS'
        """

        self.run_integrity_queries(
            connection,
            "Database Relationships",
            queries,
        )

    def verify_database_statuses(self, connection):

        module = "Database Status Integrity"

        inspector = inspect(connection)

        order_columns = {
            column["name"]
            for column in inspector.get_columns("orders")
        }

        order_status_column = (
            "status"
            if "status" in order_columns
            else "order_status"
        )

        queries = {

            "Delivered shipment and order consistency": f"""
                SELECT s.id
                FROM shipments s
                JOIN orders o ON o.id = s.order_id
                WHERE s.shipment_status = 'DELIVERED'
                  AND o."{order_status_column}" <> 'DELIVERED'
            """,

            "Returns linked to undelivered orders": f"""
                SELECT rr.id
                FROM return_requests rr
                JOIN orders o ON o.id = rr.order_id
                WHERE o."{order_status_column}" <> 'DELIVERED'
            """,

            "Completed returns without completion timestamp": """
                SELECT id
                FROM return_requests
                WHERE return_status = 'COMPLETED'
                  AND completed_at IS NULL
            """,

            "Refunds without successful return inspection": """
                SELECT r.id
                FROM refunds r
                JOIN return_requests rr
                    ON rr.id = r.return_request_id
                WHERE rr.return_status NOT IN (
                    'INSPECTION_PASSED',
                    'COMPLETED'
                )
            """,

            "Payments without status history": """
                SELECT p.id
                FROM payments p
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM payment_status_history h
                    WHERE h.payment_id = p.id
                )
            """,

            "Shipments without status history": """
                SELECT s.id
                FROM shipments s
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM shipment_status_history h
                    WHERE h.shipment_id = s.id
                )
            """,

            "Shipment current status and history mismatch": """
                SELECT s.id
                FROM shipments s
                JOIN LATERAL (
                    SELECT new_status
                    FROM shipment_status_history h
                    WHERE h.shipment_id = s.id
                    ORDER BY event_number DESC
                    LIMIT 1
                ) latest ON TRUE
                WHERE s.shipment_status::text
                    <> latest.new_status::text
            """,

            "Payment current status and history mismatch": """
                SELECT p.id
                FROM payments p
                JOIN LATERAL (
                    SELECT new_status
                    FROM payment_status_history h
                    WHERE h.payment_id = p.id
                    ORDER BY changed_at DESC
                    LIMIT 1
                ) latest ON TRUE
                WHERE p.payment_status::text
                    <> latest.new_status::text
            """,
        }

        self.run_integrity_queries(
            connection,
            module,
            queries,
        )

        distributions = [
            ("orders", order_status_column),
            ("payments", "payment_status"),
            ("shipments", "shipment_status"),
            ("return_requests", "return_status"),
            ("refunds", "refund_status"),
        ]

        for table, column in distributions:

            try:

                with connection.begin_nested():

                    rows = connection.execute(
                        text(f"""
                            SELECT "{column}", COUNT(*)
                            FROM "{table}"
                            GROUP BY "{column}"
                        """)
                    ).fetchall()

                self.database_statistics[
                    f"{table}_distribution"
                ] = {
                    str(status): count
                    for status, count in rows
                }

            except Exception as exc:

                self.add_result(
                    module,
                    f"Status distribution: {table}",
                    False,
                    str(exc)[:500],
                )

    # =====================================================
    # SYNTHETIC DATA RECONCILIATION
    # =====================================================

    def verify_seed_reconciliation(self, connection):

        module = "Synthetic Data Reconciliation"

        seed_file = (
            SEED_REPORT_DIR
            / f"seed_report_{EXPECTED_SEED_BATCH}.json"
        )

        if not self.add_result(
            module,
            "Primary seed report exists",
            seed_file.exists(),
            str(seed_file),
        ):
            return

        data = json.loads(
            seed_file.read_text(encoding="utf-8")
        )

        statistics = data.get("statistics", {})

        self.seed_statistics = statistics

        self.add_result(
            module,
            "Seed generation contains no reported errors",
            data.get("errors") == [],
        )

        self.add_result(
            module,
            "300 seed scenarios completed",
            statistics.get("completed_scenarios") == 300,
        )

        self.add_result(
            module,
            "100 synthetic customers created",
            statistics.get("customers_created") == 100,
        )

        seed_orders = data.get("orders", [])

        order_ids = [
            record["order_id"]
            for record in seed_orders
            if isinstance(record, dict)
            and record.get("order_id")
        ]

        self.add_result(
            module,
            "300 order identifiers recorded",
            len(order_ids) == 300,
            f"Recorded: {len(order_ids)}",
        )

        self.add_result(
            module,
            "Seed order identifiers are unique",
            len(order_ids) == len(set(order_ids)),
        )

        if order_ids:

            self.verify_seed_ids(
                connection,
                "orders",
                order_ids,
            )

        customer_records = data.get(
            "customers",
            data.get("customer_ids", []),
        )

        customer_ids = self.extract_seed_ids(
            customer_records,
            "customer_id",
        )

        self.add_result(
            module,
            "100 customer identifiers recorded",
            len(customer_ids) == 100,
            f"Recorded: {len(customer_ids)}",
        )

        if customer_ids:

            self.verify_seed_ids(
                connection,
                "customers",
                customer_ids,
            )

        product_records = data.get(
            "products",
            data.get("product_ids", []),
        )

        product_ids = self.extract_seed_ids(
            product_records,
            "product_id",
        )

        self.add_result(
            module,
            "Seed product identifiers available",
            bool(product_ids),
            f"Recorded: {len(product_ids)}",
        )

        if product_ids:

            self.verify_seed_ids(
                connection,
                "products",
                product_ids,
            )

        self.seed_statistics["recorded_product_ids"] = (
            len(product_ids)
        )

        self.add_result(
            module,
            "Recorded products do not exceed available products",
            bool(product_ids)
            and len(product_ids)
            <= statistics.get("available_products", 0),
        )

        # Reconcile related records against the exact
        # primary seed batch, not global table totals.

        if order_ids:

            self.verify_seed_related_counts(
                connection,
                order_ids,
                statistics,
            )

        scenario_distribution = data.get(
            "scenario_distribution",
            {},
        )

        self.add_result(
            module,
            "Scenario distribution totals 300",
            sum(scenario_distribution.values()) == 300,
        )

    @staticmethod
    def extract_seed_ids(records, key):

        identifiers = []

        if not isinstance(records, list):
            return identifiers

        for record in records:

            if isinstance(record, str):

                identifiers.append(record)

            elif isinstance(record, dict):

                identifier = (
                    record.get(key)
                    or record.get("id")
                )

                if identifier:

                    identifiers.append(identifier)

        return identifiers

    def verify_seed_ids(
        self,
        connection,
        table,
        identifiers,
    ):

        module = "Synthetic Data Reconciliation"

        from sqlalchemy import bindparam

        statement = text(f"""
            SELECT id::text
            FROM "{table}"
            WHERE id::text IN :identifiers
        """).bindparams(
            bindparam(
                "identifiers",
                expanding=True,
            )
        )

        actual_ids = set(
            connection.execute(
                statement,
                {"identifiers": identifiers},
            ).scalars().all()
        )

        missing = set(identifiers) - actual_ids

        self.add_result(
            module,
            f"All recorded seed {table} exist",
            not missing,
            (
                f"Expected: {len(set(identifiers))}; "
                f"Found: {len(actual_ids)}; "
                f"Missing: {len(missing)}"
            ),
        )

    def verify_seed_related_counts(
        self,
        connection,
        order_ids,
        statistics,
    ):

        from sqlalchemy import bindparam

        module = "Synthetic Data Reconciliation"

        mappings = {
            "payments": "payments_created",
            "shipments": "shipments_created",
            "return_requests": "returns_created",
            "refunds": "refunds_created",
        }

        for table, statistic in mappings.items():

            if table == "refunds":
                statement = text("""
                    SELECT COUNT(*)
                    FROM "refunds" r
                    JOIN "return_requests" rr
                        ON rr.id = r.return_request_id
                    WHERE rr.order_id::text IN :order_ids
                """).bindparams(
                    bindparam(
                        "order_ids",
                        expanding=True,
                    )
                )
            else:
                statement = text(f"""
                    SELECT COUNT(*)
                    FROM "{table}"
                    WHERE order_id::text IN :order_ids
                """).bindparams(
                    bindparam(
                        "order_ids",
                        expanding=True,
                    )
                )

            actual = connection.execute(
                statement,
                {"order_ids": order_ids},
            ).scalar_one()

            expected = statistics.get(statistic)

            self.seed_statistics[
                f"database_{table}"
            ] = actual

            self.add_result(
                module,
                f"Seed {table} count matches report",
                isinstance(expected, int)
                and actual == expected,
                f"Expected: {expected}; Actual: {actual}",
            )

    # =====================================================
    # PHASE 4.12.12
    # FINAL BACKEND ACCEPTANCE
    # =====================================================

    def verify_previous_reports(self):

        module = "Previous Verification Reports"

        expected_reports = {
            "4.12.1": "api_verification_*.json",
            "4.12.2": "auth_verification_*.json",
            "4.12.3": "rbac_verification_*.json",
            "4.12.4": "customer_product_verification_*.json",
            "4.12.5": "inventory_order_verification_*.json",
            "4.12.6": "payment_verification_*.json",
        }

        for phase, pattern in expected_reports.items():

            files = sorted(
                REPORT_DIR.glob(pattern),
                key=lambda path: path.stat().st_mtime,
                reverse=True,
            )

            if not self.add_result(
                module,
                f"Previous report exists: {phase}",
                bool(files),
                pattern,
            ):
                continue

            report = json.loads(
                files[0].read_text(encoding="utf-8")
            )

            statistics = report.get("statistics", {})

            total = statistics.get("total_checks", 0)

            passed = statistics.get("passed", 0)

            failed = statistics.get("failed", -1)

            self.previous_reports[phase] = {
                "file": str(files[0]),
                "total": total,
                "passed": passed,
                "failed": failed,
            }

            self.add_result(
                module,
                f"Previous phase passed: {phase}",
                total > 0
                and passed == total
                and failed == 0,
                f"{passed}/{total} passed",
            )

    def verify_final_acceptance(self):

        module = "Final Acceptance"

        self.verify_previous_reports()

        for phase in (
            "4.12.7",
            "4.12.8",
            "4.12.9",
            "4.12.10",
            "4.12.11",
        ):

            result = self.phase_results.get(phase, {})

            self.add_result(
                module,
                f"Phase acceptance: {phase}",
                result.get("status") == "PASS",
            )

        response = self.client.get("/openapi.json")

        if self.check_status(
            module,
            "Final OpenAPI availability",
            response,
            200,
        ):

            paths = response.json().get("paths", {})

            required_business_paths = [
                (
                    f"{API}/business/orders/"
                    "{order_id}/summary"
                ),
                (
                    f"{API}/business/orders/"
                    "{order_id}/tracking"
                ),
                (
                    f"{API}/business/orders/"
                    "{order_id}/payment-verification"
                ),
                (
                    f"{API}/business/orders/"
                    "{order_id}/refund-tracking"
                ),
                (
                    f"{API}/business/orders/"
                    "{order_id}/cancellation-eligibility"
                ),
                (
                    f"{API}/business/orders/"
                    "{order_id}/return-eligibility"
                ),
                (
                    f"{API}/business/customers/"
                    "{customer_id}/orders"
                ),
            ]

            for path in required_business_paths:

                self.add_result(
                    module,
                    f"Business endpoint registered: {path}",
                    "get" in paths.get(path, {}),
                )

        response = self.client.get(
            f"{API}/auth/me"
        )

        if self.check_status(
            module,
            "Final authenticated API availability",
            response,
            200,
        ):

            self.add_result(
                module,
                "Verification account remains active",
                response.json().get("is_active") is True,
            )

        self.add_result(
            module,
            "All shipment scenarios completed",
            len(self.shipment_scenarios) == 4,
        )

        self.add_result(
            module,
            "All return and refund scenarios completed",
            len(self.return_refund_scenarios) == 7,
        )

        self.add_result(
            module,
            "All previous verification reports available",
            len(self.previous_reports) == 6,
        )

    # =====================================================
    # CONSOLIDATED REPORT
    # =====================================================

    def save_final_report(self):

        REPORT_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        now = datetime.now(timezone.utc)

        total = len(self.results)

        passed = sum(
            result["status"] == "PASS"
            for result in self.results
        )

        failed = sum(
            result["status"] == "FAIL"
            for result in self.results
        )

        previous_total = sum(
            report["total"]
            for report in self.previous_reports.values()
        )

        previous_passed = sum(
            report["passed"]
            for report in self.previous_reports.values()
        )

        module_statistics = {}

        for module in sorted({
            result["module"]
            for result in self.results
        }):

            counts = Counter(
                result["status"]
                for result in self.results
                if result["module"] == module
            )

            module_statistics[module] = {
                "total": sum(counts.values()),
                "passed": counts["PASS"],
                "failed": counts["FAIL"],
            }

        accepted = (
            total > 0
            and failed == 0
            and len(self.phase_results) == 6
            and all(
                phase["status"] == "PASS"
                for phase in self.phase_results.values()
            )
            and len(self.previous_reports) == 6
        )

        report = {
            "generated_at": now.isoformat(),
            "batch_id": self.batch_id,
            "verification": (
                "NovaCart Consolidated Backend Verification"
            ),
            "base_url": self.base_url,
            "acceptance_status": (
                "ACCEPTED"
                if accepted
                else "REQUIRES_ATTENTION"
            ),
            "statistics": {
                "total_checks": total,
                "passed": passed,
                "failed": failed,
                "success_rate": (
                    round(passed / total * 100, 2)
                    if total else 0
                ),
            },
            "cumulative_statistics": {
                "previous_checks": previous_total,
                "previous_passed": previous_passed,
                "current_checks": total,
                "current_passed": passed,
                "total_checks": previous_total + total,
                "total_passed": previous_passed + passed,
            },
            "phase_statistics": self.phase_results,
            "module_statistics": module_statistics,
            "previous_reports": self.previous_reports,
            "database_statistics": self.database_statistics,
            "seed_statistics": self.seed_statistics,
            "shipment_scenarios": self.shipment_scenarios,
            "return_refund_scenarios": (
                self.return_refund_scenarios
            ),
            "business_orders_verified": len(
                self.business_orders
            ),
            "created_records": {
                "customer_id": self.customer_id,
                "product_id": self.product_id,
                "inventory_id": self.inventory_id,
                "order_ids": self.order_ids,
                "payment_ids": self.payment_ids,
                "shipment_ids": self.shipment_ids,
                "return_ids": self.return_ids,
                "refund_ids": self.refund_ids,
            },
            "failed_checks": [
                result
                for result in self.results
                if result["status"] == "FAIL"
            ],
            "results": self.results,
        }

        filename = REPORT_DIR / (
            "final_verification_"
            f"{now.strftime('%Y%m%d_%H%M%S_%f')}.json"
        )

        filename.write_text(
            json.dumps(
                report,
                indent=4,
                default=str,
            ),
            encoding="utf-8",
        )

        print("\n" + "=" * 65)

        print("NOVACART FINAL BACKEND VERIFICATION")

        print("=" * 65)

        print(f"Acceptance: {report['acceptance_status']}")

        for key, value in report["statistics"].items():

            print(f"{key}: {value}")

        print("\nPhase statistics:")

        for phase, result in self.phase_results.items():

            print(
                f"{phase} - {result['name']}: "
                f"{result['passed']}/{result['total']} "
                f"[{result['status']}]"
            )

        print("\nModule statistics:")

        for module, result in module_statistics.items():

            print(
                f"{module}: "
                f"{result['passed']}/{result['total']} passed"
            )

        print("\nDatabase statistics:")

        for table, value in self.database_statistics.items():

            print(f"{table}: {value}")

        print("\nCumulative verification:")

        for key, value in (
            report["cumulative_statistics"].items()
        ):

            print(f"{key}: {value}")

        print("\nCreated verification records:")

        print(f"Orders: {len(self.order_ids)}")

        print(f"Payments: {len(self.payment_ids)}")

        print(f"Shipments: {len(self.shipment_ids)}")

        print(f"Returns: {len(self.return_ids)}")

        print(f"Refunds: {len(self.refund_ids)}")

        if failed:

            print("\nFAILED CHECKS:")

            for result in report["failed_checks"]:

                print(json.dumps(result, default=str))

        print(f"\nReport saved to: {filename}")

        print("=" * 65)

        return accepted

    # =====================================================
    # MAIN EXECUTION
    # =====================================================

    def run(self):

        print("=" * 65)

        print("NOVACART CONSOLIDATED BACKEND VERIFIER")

        print("=" * 65)

        try:

            if self.prepare_verification_data():

                phases = [
                    (
                        "4.12.7",
                        self.verify_shipments,
                    ),
                    (
                        "4.12.8",
                        self.verify_returns_and_refunds,
                    ),
                    (
                        "4.12.9",
                        self.verify_business_operations,
                    ),
                    (
                        "4.12.10",
                        self.verify_negative_cases,
                    ),
                    (
                        "4.12.11",
                        self.verify_database_integrity,
                    ),
                    (
                        "4.12.12",
                        self.verify_final_acceptance,
                    ),
                ]

                for phase, function in phases:

                    self.execute_phase(
                        phase,
                        function,
                    )

            else:

                self.add_result(
                    "System",
                    "Verification setup completed",
                    False,
                )

        except Exception as exc:

            self.add_result(
                "System",
                "Final verification execution",
                False,
                f"{type(exc).__name__}: {str(exc)[:500]}",
            )

        finally:

            self.client.close()

        return self.save_final_report()


def main():

    import os
    from getpass import getpass

    parser = argparse.ArgumentParser(
        description=(
            "NovaCart Consolidated Backend Verification"
        )
    )

    parser.add_argument(
        "--base-url",
        default=BASE_URL,
    )

    args = parser.parse_args()

    database_url = os.getenv(
        "NOVACART_DATABASE_URL"
    )

    if not database_url:

        database_url = getpass(
            "Enter NovaCart PostgreSQL SQLAlchemy URL: "
        ).strip()

    if not database_url:

        raise SystemExit(
            "NovaCart database URL is required."
        )

    verifier = FinalVerifier(
        base_url=args.base_url,
        database_url=database_url,
    )

    success = verifier.run()

    raise SystemExit(0 if success else 1)


if __name__ == "__main__":
    main()
