import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from commerce.scripts.verify_inventory_order import (
    InventoryOrderVerifier,
)


BASE_URL = "http://127.0.0.1:8001"

API = "/api/v1"

REPORT_DIR = Path("commerce/verification/reports")


class PaymentVerifier(InventoryOrderVerifier):

    def __init__(self, base_url: str):

        super().__init__(base_url)

        self.payment_ids = []

        self.scenario_records = {}

    def create_payment(
        self,
        order: dict,
        method: str = "UPI",
        idempotency_key: str | None = None,
    ):

        module = "Payments"

        response = self.client.post(
            f"{API}/payments",
            json={
                "order_id": order["id"],
                "payment_method": method,
            },
            headers={
                "Idempotency-Key": (
                    idempotency_key or str(uuid4())
                ),
            },
        )

        if not self.check_status(
            module,
            f"Create payment using {method}",
            response,
            201,
        ):
            return None

        payment = response.json()

        payment_id = payment.get("id")

        if not self.add_result(
            module,
            "Payment UUID generated",
            self.valid_uuid(payment_id),
        ):
            return None

        self.payment_ids.append(payment_id)

        self.add_result(
            module,
            "Payment order relationship",
            payment.get("order_id") == order["id"],
        )

        self.add_result(
            module,
            "Initial payment status",
            payment.get("payment_status") == "PENDING",
        )

        self.add_result(
            module,
            "Payment method consistency",
            payment.get("payment_method") == method,
        )

        self.add_result(
            module,
            "Payment amount matches order total",
            Decimal(str(payment["amount"]))
            == Decimal(str(order["total_amount"])),
        )

        self.add_result(
            module,
            "Payment currency consistency",
            payment.get("currency") == order.get("currency"),
        )

        self.add_result(
            module,
            "Initial payment attempt number",
            payment.get("attempt_number") == 1,
        )

        self.add_result(
            module,
            "Payment timestamps available",
            bool(payment.get("created_at"))
            and bool(payment.get("updated_at")),
        )

        return payment

    def get_payment(self, payment_id: str):

        response = self.client.get(
            f"{API}/payments/{payment_id}"
        )

        if not self.check_status(
            "Payments",
            "Retrieve payment by ID",
            response,
            200,
        ):
            return None

        payment = response.json()

        self.add_result(
            "Payments",
            "Retrieved payment ID matches",
            payment.get("id") == payment_id,
        )

        return payment

    def payment_action(
        self,
        payment_id: str,
        action: str,
        expected_status: str,
        payload: dict | None = None,
    ):

        kwargs = {}

        if payload is not None:

            kwargs["json"] = payload

        response = self.client.post(
            f"{API}/payments/{payment_id}/{action}",
            **kwargs,
        )

        if not self.check_status(
            "Payments",
            f"Payment action: {action}",
            response,
            200,
        ):
            return None

        payment = self.get_payment(payment_id)

        if payment is None:
            return None

        passed = self.add_result(
            "Payments",
            f"Payment transitioned to {expected_status}",
            payment.get("payment_status") == expected_status,
            (
                f"Actual status: "
                f"{payment.get('payment_status')}"
            ),
        )

        return payment if passed else None

    def process_payment(self, payment_id: str):

        payment = self.payment_action(
            payment_id=payment_id,
            action="process",
            expected_status="PROCESSING",
        )

        if payment is not None:

            self.add_result(
                "Payments",
                "Transaction identifier generated",
                bool(payment.get("transaction_id")),
            )

        return payment

    def simulate_payment(
        self,
        payment_id: str,
        scenario: str,
        expected_status: str,
    ):

        return self.payment_action(
            payment_id=payment_id,
            action="simulate",
            expected_status=expected_status,
            payload={
                "scenario": scenario,
            },
        )

    def get_order_payments(self, order_id: str):

        response = self.client.get(
            f"{API}/payments/order/{order_id}"
        )

        if not self.check_status(
            "Payments",
            "Retrieve payments by order ID",
            response,
            200,
        ):
            return None

        data = response.json()

        if isinstance(data, list):

            payments = data

        elif isinstance(data, dict):

            payments = data.get(
                "items",
                data.get("payments", []),
            )

        else:

            self.add_result(
                "Payments",
                "Order payments response structure",
                False,
            )

            return None

        self.add_result(
            "Payments",
            "Payments belong to requested order",
            bool(payments)
            and all(
                payment.get("order_id") == order_id
                for payment in payments
            ),
        )

        return payments

    def verify_payment_history(
        self,
        payment_id: str,
        expected_statuses: list[str],
    ):

        response = self.client.get(
            f"{API}/payments/{payment_id}/history"
        )

        if not self.check_status(
            "Payment History",
            "Retrieve payment status history",
            response,
            200,
        ):
            return

        data = response.json()

        if isinstance(data, list):

            history = data

        elif isinstance(data, dict):

            history = data.get(
                "items",
                data.get("history", []),
            )

        else:

            history = []

        self.add_result(
            "Payment History",
            "Payment history records available",
            bool(history),
        )

        if not history:
            return

        history = sorted(
            history,
            key=lambda item: item.get("changed_at", ""),
        )

        actual_statuses = [
            item.get("new_status")
            for item in history
        ]

        self.add_result(
            "Payment History",
            "Expected payment transitions recorded",
            actual_statuses == expected_statuses,
            f"Actual transitions: {actual_statuses}",
        )

        self.add_result(
            "Payment History",
            "History timestamps available",
            all(
                bool(item.get("changed_at"))
                for item in history
            ),
        )

        self.add_result(
            "Payment History",
            "History belongs to correct payment",
            all(
                item.get("payment_id") == payment_id
                for item in history
            ),
        )

        self.add_result(
            "Payment History",
            "Payment transition chain is consistent",
            all(
                history[index].get("previous_status")
                == history[index - 1].get("new_status")
                for index in range(1, len(history))
            ),
        )

    def verify_idempotency(
        self,
        order: dict,
        payment: dict,
        key: str,
    ):

        module = "Idempotency"

        response = self.client.post(
            f"{API}/payments",
            json={
                "order_id": order["id"],
                "payment_method": payment["payment_method"],
            },
            headers={
                "Idempotency-Key": key,
            },
        )

        if self.check_status(
            module,
            "Identical payment request replay",
            response,
            (200, 201),
        ):

            replay = response.json()

            self.add_result(
                module,
                "Original payment returned",
                replay.get("id") == payment["id"],
            )

            self.add_result(
                module,
                "Original attempt number preserved",
                replay.get("attempt_number")
                == payment["attempt_number"],
            )

        response = self.client.post(
            f"{API}/payments",
            json={
                "order_id": order["id"],
                "payment_method": "CREDIT_CARD",
            },
            headers={
                "Idempotency-Key": key,
            },
        )

        self.check_status(
            module,
            "Same key with different payload rejected",
            response,
            409,
        )

        payments = self.get_order_payments(order["id"])

        if payments is not None:

            self.add_result(
                module,
                "Idempotency prevents duplicate payments",
                len(payments) == 1,
            )

    def verify_duplicate_payment(
        self,
        order_id: str,
        test: str,
    ):

        response = self.client.post(
            f"{API}/payments",
            json={
                "order_id": order_id,
                "payment_method": "UPI",
            },
            headers={
                "Idempotency-Key": str(uuid4()),
            },
        )

        self.check_status(
            "Payments",
            test,
            response,
            (400, 409),
        )

    def verify_successful_payment(self):

        print("\n--- SUCCESSFUL PAYMENT SCENARIO ---")

        order = self.create_order(quantity=2)

        if order is None:
            return False

        key = str(uuid4())

        payment = self.create_payment(
            order=order,
            method="UPI",
            idempotency_key=key,
        )

        if payment is None:
            return False

        payment_id = payment["id"]

        self.verify_idempotency(
            order=order,
            payment=payment,
            key=key,
        )

        self.verify_duplicate_payment(
            order_id=order["id"],
            test="Duplicate active payment rejected",
        )

        if self.process_payment(payment_id) is None:
            return False

        payment = self.simulate_payment(
            payment_id=payment_id,
            scenario="SUCCESS",
            expected_status="SUCCESS",
        )

        if payment is None:
            return False

        self.add_result(
            "Payments",
            "Successful payment timestamp recorded",
            bool(payment.get("paid_at")),
        )

        self.add_result(
            "Payments",
            "Successful payment has no failure reason",
            not payment.get("failure_reason"),
        )

        self.add_result(
            "Payments",
            "Successful payment amount preserved",
            Decimal(str(payment["amount"]))
            == Decimal(str(order["total_amount"])),
        )

        self.verify_duplicate_payment(
            order_id=order["id"],
            test="Duplicate successful payment rejected",
        )

        response = self.client.post(
            f"{API}/payments/{payment_id}/process"
        )

        self.check_status(
            "Payments",
            "Successful payment cannot be processed again",
            response,
            (400, 409),
        )

        response = self.client.post(
            f"{API}/payments/{payment_id}/cancel",
            json={
                "reason": "Invalid cancellation verification.",
            },
        )

        self.check_status(
            "Payments",
            "Successful payment cannot be cancelled",
            response,
            (400, 409),
        )

        self.verify_payment_history(
            payment_id,
            [
                "PENDING",
                "PROCESSING",
                "SUCCESS",
            ],
        )

        self.scenario_records["successful_payment"] = {
            "order_id": order["id"],
            "payment_id": payment_id,
        }

        return True

    def verify_failed_payment_and_retry(self):

        print("\n--- FAILED PAYMENT AND RETRY SCENARIO ---")

        order = self.create_order(quantity=2)

        if order is None:
            return False

        payment = self.create_payment(
            order=order,
            method="DEBIT_CARD",
        )

        if payment is None:
            return False

        payment_id = payment["id"]

        if self.process_payment(payment_id) is None:
            return False

        failed_payment = self.simulate_payment(
            payment_id=payment_id,
            scenario="INSUFFICIENT_FUNDS",
            expected_status="FAILED",
        )

        if failed_payment is None:
            return False

        self.add_result(
            "Payments",
            "Failed payment contains failure code",
            bool(failed_payment.get("failure_code")),
        )

        self.add_result(
            "Payments",
            "Failed payment contains failure reason",
            bool(failed_payment.get("failure_reason")),
        )

        self.add_result(
            "Payments",
            "Failed payment has no successful payment timestamp",
            failed_payment.get("paid_at") is None,
        )

        self.verify_payment_history(
            payment_id,
            [
                "PENDING",
                "PROCESSING",
                "FAILED",
            ],
        )

        retry_key = str(uuid4())

        response = self.client.post(
            f"{API}/payments/{payment_id}/retry",
            json={
                "payment_method": "UPI",
            },
            headers={
                "Idempotency-Key": retry_key,
            },
        )

        if not self.check_status(
            "Payment Retry",
            "Retry failed payment",
            response,
            (200, 201),
        ):
            return False

        retry_payment = response.json()

        retry_id = retry_payment.get("id")

        if not self.add_result(
            "Payment Retry",
            "Retry creates a new payment identifier",
            self.valid_uuid(retry_id)
            and retry_id != payment_id,
        ):
            return False

        self.payment_ids.append(retry_id)

        self.add_result(
            "Payment Retry",
            "Retry attempt number incremented",
            retry_payment.get("attempt_number")
            == failed_payment["attempt_number"] + 1,
        )

        self.add_result(
            "Payment Retry",
            "Retry belongs to original order",
            retry_payment.get("order_id") == order["id"],
        )

        self.add_result(
            "Payment Retry",
            "Retry amount preserved",
            Decimal(str(retry_payment["amount"]))
            == Decimal(str(failed_payment["amount"])),
        )

        self.add_result(
            "Payment Retry",
            "Retry payment method updated",
            retry_payment.get("payment_method") == "UPI",
        )

        self.add_result(
            "Payment Retry",
            "Retry starts in pending status",
            retry_payment.get("payment_status") == "PENDING",
        )

        response = self.client.post(
            f"{API}/payments/{payment_id}/retry",
            json={
                "payment_method": "UPI",
            },
            headers={
                "Idempotency-Key": retry_key,
            },
        )

        if self.check_status(
            "Payment Retry",
            "Retry idempotency replay",
            response,
            (200, 201),
        ):

            self.add_result(
                "Payment Retry",
                "Retry replay returns original attempt",
                response.json().get("id") == retry_id,
            )

        if self.process_payment(retry_id) is None:
            return False

        successful_retry = self.simulate_payment(
            payment_id=retry_id,
            scenario="SUCCESS",
            expected_status="SUCCESS",
        )

        if successful_retry is None:
            return False

        original = self.get_payment(payment_id)

        if original is not None:

            self.add_result(
                "Payment Retry",
                "Original failed attempt remains unchanged",
                original.get("payment_status") == "FAILED",
            )

        payments = self.get_order_payments(order["id"])

        if payments is not None:

            self.add_result(
                "Payment Retry",
                "Exactly two payment attempts exist",
                len(payments) == 2,
            )

            successful_payments = [
                item
                for item in payments
                if item.get("payment_status") == "SUCCESS"
            ]

            self.add_result(
                "Payment Retry",
                "Only one successful payment exists",
                len(successful_payments) == 1,
            )

        self.verify_payment_history(
            retry_id,
            [
                "PENDING",
                "PROCESSING",
                "SUCCESS",
            ],
        )

        self.scenario_records["failed_payment_retry"] = {
            "order_id": order["id"],
            "failed_payment_id": payment_id,
            "retry_payment_id": retry_id,
        }

        return True

    def verify_transaction_timeout(self):

        print("\n--- TRANSACTION TIMEOUT SCENARIO ---")

        order = self.create_order(quantity=1)

        if order is None:
            return False

        payment = self.create_payment(
            order=order,
            method="NET_BANKING",
        )

        if payment is None:
            return False

        payment_id = payment["id"]

        if self.process_payment(payment_id) is None:
            return False

        timed_out = self.simulate_payment(
            payment_id=payment_id,
            scenario="TRANSACTION_TIMEOUT",
            expected_status="PROCESSING",
        )

        if timed_out is None:
            return False

        self.add_result(
            "Payments",
            "Timed-out payment is not marked successful",
            timed_out.get("paid_at") is None,
        )

        response = self.client.post(
            f"{API}/payments/{payment_id}/retry",
            json={
                "payment_method": "UPI",
            },
            headers={
                "Idempotency-Key": str(uuid4()),
            },
        )

        self.check_status(
            "Payments",
            "Unresolved processing payment cannot be retried",
            response,
            (400, 409),
        )

        self.verify_duplicate_payment(
            order_id=order["id"],
            test="Timeout does not allow duplicate active payment",
        )

        response = self.client.post(
            f"{API}/payments/{payment_id}/cancel",
            json={
                "reason": "Processing payment cancellation test.",
            },
        )

        self.check_status(
            "Payments",
            "Processing payment cannot be cancelled",
            response,
            (400, 409),
        )

        self.scenario_records["transaction_timeout"] = {
            "order_id": order["id"],
            "payment_id": payment_id,
        }

        return True

    def verify_payment_cancellation(self):

        print("\n--- PAYMENT CANCELLATION SCENARIO ---")

        order = self.create_order(quantity=1)

        if order is None:
            return False

        payment = self.create_payment(
            order=order,
            method="WALLET",
        )

        if payment is None:
            return False

        payment_id = payment["id"]

        cancelled = self.payment_action(
            payment_id=payment_id,
            action="cancel",
            expected_status="CANCELLED",
            payload={
                "reason": "Customer cancelled payment.",
            },
        )

        if cancelled is None:
            return False

        self.add_result(
            "Payments",
            "Cancelled payment has no paid timestamp",
            cancelled.get("paid_at") is None,
        )

        response = self.client.post(
            f"{API}/payments/{payment_id}/process"
        )

        self.check_status(
            "Payments",
            "Cancelled payment cannot be processed",
            response,
            (400, 409),
        )

        self.verify_payment_history(
            payment_id,
            [
                "PENDING",
                "CANCELLED",
            ],
        )

        self.scenario_records["cancelled_payment"] = {
            "order_id": order["id"],
            "payment_id": payment_id,
        }

        return True

    def verify_payment_validation(self):

        print("\n--- PAYMENT VALIDATION ---")

        module = "Payment Validation"

        order_id = self.order_ids[0]

        payloads = [
            (
                "Empty payment payload rejected",
                {},
                422,
            ),
            (
                "Invalid order UUID rejected",
                {
                    "order_id": "invalid-uuid",
                    "payment_method": "UPI",
                },
                422,
            ),
            (
                "Nonexistent order rejected",
                {
                    "order_id": str(uuid4()),
                    "payment_method": "UPI",
                },
                404,
            ),
            (
                "Invalid payment method rejected",
                {
                    "order_id": order_id,
                    "payment_method": "INVALID_METHOD",
                },
                422,
            ),
            (
                "Missing payment method rejected",
                {
                    "order_id": order_id,
                },
                422,
            ),
        ]

        for test, payload, expected in payloads:

            response = self.client.post(
                f"{API}/payments",
                json=payload,
                headers={
                    "Idempotency-Key": str(uuid4()),
                },
            )

            self.check_status(
                module,
                test,
                response,
                expected,
            )

        response = self.client.post(
            f"{API}/payments",
            json={
                "order_id": order_id,
                "payment_method": "UPI",
            },
        )

        self.check_status(
            module,
            "Missing idempotency key rejected",
            response,
            422,
        )

        response = self.client.get(
            f"{API}/payments/{uuid4()}"
        )

        self.check_status(
            module,
            "Nonexistent payment rejected",
            response,
            404,
        )

        response = self.client.get(
            f"{API}/payments/invalid-uuid"
        )

        self.check_status(
            module,
            "Invalid payment UUID rejected",
            response,
            422,
        )

        response = self.client.post(
            f"{API}/payments/{uuid4()}/process"
        )

        self.check_status(
            module,
            "Processing nonexistent payment rejected",
            response,
            404,
        )

        response = self.client.post(
            f"{API}/payments/{self.payment_ids[0]}/simulate",
            json={
                "scenario": "INVALID_SCENARIO",
            },
        )

        self.check_status(
            module,
            "Invalid payment simulation scenario rejected",
            response,
            422,
        )

    def verify_payment_list(self):

        print("\n--- PAYMENT LIST AND PAGINATION ---")

        module = "Payment Pagination"

        pages = []

        for page in (1, 2):

            response = self.client.get(
                f"{API}/payments",
                params={
                    "page": page,
                    "page_size": 5,
                },
            )

            if not self.check_status(
                module,
                f"Retrieve payment page {page}",
                response,
                200,
            ):
                continue

            data = response.json()

            items = data.get("items", [])

            self.add_result(
                module,
                f"Page {page} size respected",
                isinstance(items, list)
                and len(items) <= 5,
            )

            self.add_result(
                module,
                f"Page {page} metadata consistency",
                data.get("page") == page
                and data.get("page_size") == 5
                and isinstance(data.get("total"), int),
            )

            pages.append({
                item["id"]
                for item in items
            })

        self.add_result(
            module,
            "Payment pagination pages do not overlap",
            len(pages) == 2
            and bool(pages[0])
            and bool(pages[1])
            and pages[0].isdisjoint(pages[1]),
        )

        response = self.client.get(
            f"{API}/payments",
            params={
                "page": 0,
                "page_size": 5,
            },
        )

        self.check_status(
            module,
            "Invalid payment page rejected",
            response,
            422,
        )

        response = self.client.get(
            f"{API}/payments",
            params={
                "page": 1,
                "page_size": 0,
            },
        )

        self.check_status(
            module,
            "Invalid payment page size rejected",
            response,
            422,
        )

    def verify_payment_integrity(self):

        print("\n--- PAYMENT INTEGRITY ---")

        for order_id in self.order_ids:

            payments = self.get_order_payments(order_id)

            if payments is None:
                continue

            successful = [
                item
                for item in payments
                if item.get("payment_status") == "SUCCESS"
            ]

            active = [
                item
                for item in payments
                if item.get("payment_status")
                in {"PENDING", "PROCESSING"}
            ]

            self.add_result(
                "Payment Integrity",
                f"At most one successful payment: {order_id}",
                len(successful) <= 1,
            )

            self.add_result(
                "Payment Integrity",
                f"At most one active payment: {order_id}",
                len(active) <= 1,
            )

            attempt_numbers = [
                item.get("attempt_number")
                for item in payments
            ]

            self.add_result(
                "Payment Integrity",
                f"Unique payment attempt numbers: {order_id}",
                len(attempt_numbers)
                == len(set(attempt_numbers)),
            )

            order = self.get_order(order_id)

            if order is not None:

                self.add_result(
                    "Payment Integrity",
                    f"Payment amounts match order: {order_id}",
                    all(
                        Decimal(str(item["amount"]))
                        == Decimal(str(order["total_amount"]))
                        for item in payments
                    ),
                )

    def save_report(self):

        REPORT_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        now = datetime.now(timezone.utc)

        passed = sum(
            result["status"] == "PASS"
            for result in self.results
        )

        failed = sum(
            result["status"] == "FAIL"
            for result in self.results
        )

        module_statistics = {}

        modules = sorted({
            result["module"]
            for result in self.results
        })

        for module in modules:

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

        report = {
            "generated_at": now.isoformat(),
            "batch_id": self.batch_id,
            "base_url": self.base_url,
            "verification": "Payment APIs",
            "statistics": {
                "total_checks": len(self.results),
                "passed": passed,
                "failed": failed,
                "success_rate": round(
                    passed / len(self.results) * 100,
                    2,
                ) if self.results else 0,
            },
            "module_statistics": module_statistics,
            "created_records": {
                "customer_id": self.customer_id,
                "product_id": self.product_id,
                "inventory_id": self.inventory_id,
                "order_ids": self.order_ids,
                "payment_ids": self.payment_ids,
            },
            "completed_scenarios": self.scenario_records,
            "failed_checks": [
                result
                for result in self.results
                if result["status"] == "FAIL"
            ],
            "results": self.results,
        }

        filename = REPORT_DIR / (
            "payment_verification_"
            f"{now.strftime('%Y%m%d_%H%M%S_%f')}.json"
        )

        filename.write_text(
            json.dumps(report, indent=4),
            encoding="utf-8",
        )

        print("\n" + "=" * 60)
        print("NOVACART PAYMENT VERIFICATION")
        print("=" * 60)

        for key, value in report["statistics"].items():

            print(f"{key}: {value}")

        print("\nModule statistics:")

        for module, counts in module_statistics.items():

            print(
                f"{module}: "
                f"{counts['passed']}/"
                f"{counts['total']} passed"
            )

        print("\nCompleted scenarios:")

        for scenario in self.scenario_records:

            print(f"  {scenario}")

        print(f"\nOrders created: {len(self.order_ids)}")

        print(f"Payments created: {len(self.payment_ids)}")

        print(f"\nReport saved to: {filename}")

        print("=" * 60)

        return (
            failed == 0
            and len(self.scenario_records) == 4
            and len(self.order_ids) == 4
            and len(self.payment_ids) == 5
        )

    def run(self):

        print("=" * 60)
        print("NOVACART PAYMENT VERIFIER")
        print("=" * 60)

        try:

            setup_complete = (
                self.authenticate()
                and self.create_test_customer()
                and self.create_test_product()
                and self.create_test_inventory()
            )

            if setup_complete:

                inventory = self.get_inventory(
                    "Verify payment test inventory"
                )

                if inventory is not None:

                    available = inventory[
                        "available_quantity"
                    ]

                    if available < 20:

                        self.inventory_action(
                            "restock",
                            20 - available,
                        )

                    scenarios = [
                        self.verify_successful_payment,
                        self.verify_failed_payment_and_retry,
                        self.verify_transaction_timeout,
                        self.verify_payment_cancellation,
                    ]

                    for scenario in scenarios:

                        if not scenario():

                            self.add_result(
                                "System",
                                scenario.__name__,
                                False,
                                "Scenario did not complete",
                            )

                    if self.order_ids and self.payment_ids:

                        self.verify_payment_validation()

                        self.verify_payment_list()

                        self.verify_payment_integrity()

        except Exception as exc:

            self.add_result(
                "System",
                "Verification execution",
                False,
                details=(
                    f"{type(exc).__name__}: "
                    f"{str(exc)[:500]}"
                ),
            )

        finally:

            self.client.close()

        return self.save_report()


def main():

    parser = argparse.ArgumentParser(
        description="NovaCart Payment API Verification"
    )

    parser.add_argument(
        "--base-url",
        default=BASE_URL,
    )

    args = parser.parse_args()

    verifier = PaymentVerifier(
        base_url=args.base_url,
    )

    success = verifier.run()

    raise SystemExit(0 if success else 1)


if __name__ == "__main__":
    main()