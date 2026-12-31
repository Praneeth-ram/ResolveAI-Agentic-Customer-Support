import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from commerce.scripts.verify_shipment import ShipmentVerifier


BASE_URL = "http://127.0.0.1:8001"

API = "/api/v1"

REPORT_DIR = Path("commerce/verification/reports")


class ReturnRefundVerifier(ShipmentVerifier):

    def __init__(self, base_url: str):

        super().__init__(base_url)

        self.return_ids = []
        self.refund_ids = []
        self.scenario_records = {}

    def create_delivered_order(self):

        order = self.create_paid_order()

        if order is None:
            return None

        shipment = self.create_shipment(order)

        if shipment is None:
            return None

        transitions = [
            ("PACKED", "Chennai Warehouse"),
            ("SHIPPED", "Dispatch Center"),
            ("IN_TRANSIT", "Transit Hub"),
            ("OUT_FOR_DELIVERY", "Delivery Hub"),
            ("DELIVERED", "Customer Address"),
        ]

        for status, location in transitions:

            shipment = self.update_shipment_status(
                shipment["id"],
                status,
                location,
                f"Verification transition to {status}.",
            )

            if shipment is None:
                return None

        if not self.verify_order_status(
            order["id"],
            "DELIVERED",
        ):
            return None

        return self.get_order(order["id"])

    def verify_return_eligibility(
        self,
        order_id: str,
        expected: bool,
    ):

        response = self.client.get(
            f"{API}/returns/eligibility/{order_id}"
        )

        if not self.check_status(
            "Return Eligibility",
            "Retrieve return eligibility",
            response,
            200,
        ):
            return False

        data = response.json()

        return self.add_result(
            "Return Eligibility",
            f"Return eligibility is {expected}",
            data.get("eligible") is expected,
            f"Actual eligibility: {data.get('eligible')}",
        )

    def build_return_payload(self, order_id: str):

        return {
            "order_id": order_id,
            "return_reason": "DAMAGED_PRODUCT",
            "description": (
                "Product received with visible damage."
            ),
        }

    def create_return(self, order: dict):

        module = "Returns"

        payload = self.build_return_payload(
            order["id"]
        )

        response = self.client.post(
            f"{API}/returns",
            json=payload,
        )

        if not self.check_status(
            module,
            "Create return request",
            response,
            201,
        ):
            return None

        data = response.json()

        return_id = data.get("id")

        if not self.add_result(
            module,
            "Return UUID generated",
            self.valid_uuid(return_id),
        ):
            return None

        self.return_ids.append(return_id)

        checks = [
            (
                "Return number generated",
                bool(data.get("return_number")),
            ),
            (
                "Return order relationship",
                data.get("order_id") == order["id"],
            ),
            (
                "Initial return status",
                data.get("return_status") == "REQUESTED",
            ),
            (
                "Return reason consistency",
                data.get("return_reason")
                == payload["return_reason"],
            ),
            (
                "Return description consistency",
                data.get("description")
                == payload["description"],
            ),
            (
                "Return timestamps available",
                bool(data.get("created_at"))
                and bool(data.get("updated_at")),
            ),
        ]

        for test, passed in checks:

            self.add_result(module, test, passed)

        return data

    def get_return(self, return_id: str):

        response = self.client.get(
            f"{API}/returns/{return_id}"
        )

        if not self.check_status(
            "Returns",
            "Retrieve return request",
            response,
            200,
        ):
            return None

        data = response.json()

        self.add_result(
            "Returns",
            "Retrieved return identifier matches",
            data.get("id") == return_id,
        )

        return data

    def update_return_status(
        self,
        return_id: str,
        target_status: str,
        remarks: str | None = None,
    ):

        payload = {
            "return_status": target_status,
            "remarks": (
                remarks
                or f"Verification transition to {target_status}."
            ),
        }

        if target_status == "PICKUP_SCHEDULED":

            payload["pickup_scheduled_at"] = (
                datetime.now(timezone.utc)
                + timedelta(days=1)
            ).isoformat()

        response = self.client.patch(
            f"{API}/returns/{return_id}/status",
            json=payload,
        )

        if not self.check_status(
            "Return Lifecycle",
            f"Transition return to {target_status}",
            response,
            200,
        ):
            return None

        data = self.get_return(return_id)

        if data is None:
            return None

        passed = self.add_result(
            "Return Lifecycle",
            f"Return status is {target_status}",
            data.get("return_status") == target_status,
        )

        if target_status == "PICKUP_SCHEDULED":

            self.add_result(
                "Return Lifecycle",
                "Pickup schedule recorded",
                bool(data.get("pickup_scheduled_at")),
            )

        return data if passed else None

    def verify_invalid_return_transition(
        self,
        return_id: str,
        target_status: str,
    ):

        before = self.get_return(return_id)

        response = self.client.patch(
            f"{API}/returns/{return_id}/status",
            json={
                "return_status": target_status,
                "remarks": "Invalid transition verification.",
            },
        )

        self.check_status(
            "Return Validation",
            f"Invalid transition to {target_status} rejected",
            response,
            (400, 409),
        )

        after = self.get_return(return_id)

        if before is not None and after is not None:

            self.add_result(
                "Return Validation",
                "Rejected transition preserves return status",
                before.get("return_status")
                == after.get("return_status"),
            )

    def verify_duplicate_return(self, order_id: str):

        response = self.client.post(
            f"{API}/returns",
            json=self.build_return_payload(order_id),
        )

        self.check_status(
            "Return Validation",
            "Duplicate return request rejected",
            response,
            (400, 409),
        )

    def verify_return_lookup(self, return_request: dict):

        response = self.client.get(
            f"{API}/returns/order/"
            f"{return_request['order_id']}"
        )

        if not self.check_status(
            "Returns",
            "Retrieve return by order ID",
            response,
            200,
        ):
            return

        data = response.json()

        if isinstance(data, list):

            records = data

        elif isinstance(data, dict):

            records = data.get(
                "items",
                data.get("returns", [data]),
            )

        else:

            records = []

        self.add_result(
            "Returns",
            "Order lookup contains correct return request",
            any(
                item.get("id") == return_request["id"]
                for item in records
            ),
        )

    def prepare_inspected_return(self):

        order = self.create_delivered_order()

        if order is None:
            return None

        if not self.verify_return_eligibility(
            order["id"],
            True,
        ):
            return None

        return_request = self.create_return(order)

        if return_request is None:
            return None

        return_id = return_request["id"]

        transitions = [
            "APPROVED",
            "PICKUP_SCHEDULED",
            "PICKED_UP",
            "RECEIVED",
            "INSPECTION_PASSED",
        ]

        for status in transitions:

            return_request = self.update_return_status(
                return_id,
                status,
            )

            if return_request is None:
                return None

        return order, return_request

    def create_refund(
        self,
        order: dict,
        return_request: dict,
        idempotency_key: str | None = None,
    ):

        module = "Refunds"

        response = self.client.post(
            f"{API}/refunds",
            json={
                "return_request_id": return_request["id"],
            },
            headers={
                "Idempotency-Key": (
                    idempotency_key or str(uuid4())
                ),
            },
        )

        if not self.check_status(
            module,
            "Create refund",
            response,
            201,
        ):
            return None

        refund = response.json()

        refund_id = refund.get("id")

        if not self.add_result(
            module,
            "Refund UUID generated",
            self.valid_uuid(refund_id),
        ):
            return None

        self.refund_ids.append(refund_id)

        checks = [
            (
                "Refund number generated",
                bool(refund.get("refund_number")),
            ),
            (
                "Refund return relationship",
                refund.get("return_request_id")
                == return_request["id"],
            ),
            (
                "Refund order relationship",
                return_request.get("order_id") == order["id"],
            ),
            (
                "Refund payment relationship",
                self.valid_uuid(refund.get("payment_id")),
            ),
            (
                "Initial refund status",
                refund.get("refund_status") == "PENDING",
            ),
            (
                "Refund amount matches order amount",
                Decimal(str(refund["amount"]))
                == Decimal(str(order["total_amount"])),
            ),
            (
                "Refund currency consistency",
                refund.get("currency")
                == order.get("currency"),
            ),
            (
                "Initial refund attempt number",
                refund.get("attempt_number") == 1,
            ),
            (
                "Refund uses original payment method",
                refund.get("refund_method")
                == "ORIGINAL_PAYMENT_METHOD",
            ),
            (
                "Refund timestamps available",
                bool(refund.get("created_at"))
                and bool(refund.get("updated_at")),
            ),
        ]

        for test, passed in checks:

            self.add_result(module, test, passed)

        return refund

    def get_refund(self, refund_id: str):

        response = self.client.get(
            f"{API}/refunds/{refund_id}"
        )

        if not self.check_status(
            "Refunds",
            "Retrieve refund",
            response,
            200,
        ):
            return None

        data = response.json()

        self.add_result(
            "Refunds",
            "Retrieved refund identifier matches",
            data.get("id") == refund_id,
        )

        return data

    def refund_action(
        self,
        refund_id: str,
        action: str,
        expected_status: str,
        payload: dict | None = None,
    ):

        kwargs = {}

        if payload is not None:
            kwargs["json"] = payload

        response = self.client.post(
            f"{API}/refunds/{refund_id}/{action}",
            **kwargs,
        )

        if not self.check_status(
            "Refund Lifecycle",
            f"Refund action: {action}",
            response,
            200,
        ):
            return None

        refund = self.get_refund(refund_id)

        if refund is None:
            return None

        passed = self.add_result(
            "Refund Lifecycle",
            f"Refund status is {expected_status}",
            refund.get("refund_status") == expected_status,
        )

        return refund if passed else None

    def process_refund(self, refund_id: str):

        refund = self.refund_action(
            refund_id,
            "process",
            "PROCESSING",
        )

        if refund is not None:

            self.add_result(
                "Refund Lifecycle",
                "Refund transaction identifier generated",
                bool(refund.get("transaction_id")),
            )

        return refund

    def simulate_refund(
        self,
        refund_id: str,
        scenario: str,
        expected_status: str,
    ):

        return self.refund_action(
            refund_id,
            "simulate",
            expected_status,
            {"scenario": scenario},
        )

    def verify_return_status(
        self,
        return_id: str,
        expected_status: str,
    ):

        data = self.get_return(return_id)

        if data is None:
            return False

        return self.add_result(
            "Return Refund Synchronization",
            f"Return status is {expected_status}",
            data.get("return_status") == expected_status,
        )

    def verify_refund_idempotency(
        self,
        return_id: str,
        refund: dict,
        key: str,
    ):

        response = self.client.post(
            f"{API}/refunds",
            json={
                "return_request_id": return_id,
            },
            headers={
                "Idempotency-Key": key,
            },
        )

        if self.check_status(
            "Refund Idempotency",
            "Identical refund request replay",
            response,
            (200, 201),
        ):

            self.add_result(
                "Refund Idempotency",
                "Replay returns original refund",
                response.json().get("id") == refund["id"],
            )

    def verify_duplicate_refund(self, return_id: str):

        response = self.client.post(
            f"{API}/refunds",
            json={
                "return_request_id": return_id,
            },
            headers={
                "Idempotency-Key": str(uuid4()),
            },
        )

        self.check_status(
            "Refund Validation",
            "Duplicate refund rejected",
            response,
            (400, 409),
        )

    def verify_refund_lookup(
        self,
        refund: dict,
        lookup_type: str,
        lookup_id: str,
    ):

        response = self.client.get(
            f"{API}/refunds/{lookup_type}/{lookup_id}"
        )

        if not self.check_status(
            "Refunds",
            f"Retrieve refunds by {lookup_type}",
            response,
            200,
        ):
            return

        data = response.json()

        if isinstance(data, list):

            records = data

        elif isinstance(data, dict):

            records = data.get(
                "items",
                data.get("refunds", [data]),
            )

        else:

            records = []

        self.add_result(
            "Refunds",
            f"{lookup_type} lookup contains expected refund",
            any(
                item.get("id") == refund["id"]
                for item in records
            ),
        )

    def verify_successful_refund(self):

        print("\n--- SUCCESSFUL RETURN AND REFUND ---")

        prepared = self.prepare_inspected_return()

        if prepared is None:
            return False

        order, return_request = prepared

        return_id = return_request["id"]

        self.verify_return_lookup(return_request)

        self.verify_duplicate_return(order["id"])

        self.verify_invalid_return_transition(
            return_id,
            "COMPLETED",
        )

        key = str(uuid4())

        refund = self.create_refund(
            order,
            return_request,
            key,
        )

        if refund is None:
            return False

        refund_id = refund["id"]

        self.verify_refund_idempotency(
            return_id,
            refund,
            key,
        )

        self.verify_duplicate_refund(return_id)

        if self.process_refund(refund_id) is None:
            return False

        refund = self.simulate_refund(
            refund_id,
            "SUCCESS",
            "SUCCESS",
        )

        if refund is None:
            return False

        self.add_result(
            "Refunds",
            "Successful refund timestamp recorded",
            bool(refund.get("processed_at")),
        )

        self.add_result(
            "Refunds",
            "Successful refund has no failure reason",
            not refund.get("failure_reason"),
        )

        if not self.verify_return_status(
            return_id,
            "COMPLETED",
        ):
            return False

        completed_return = self.get_return(return_id)

        if completed_return is not None:

            self.add_result(
                "Return Refund Synchronization",
                "Return completion timestamp recorded",
                bool(completed_return.get("completed_at")),
            )

        self.verify_duplicate_refund(return_id)

        self.verify_refund_lookup(
            refund,
            "return",
            return_id,
        )

        self.verify_refund_lookup(
            refund,
            "order",
            order["id"],
        )

        response = self.client.post(
            f"{API}/refunds/{refund_id}/process"
        )

        self.check_status(
            "Refund Validation",
            "Successful refund cannot be processed again",
            response,
            (400, 409),
        )

        self.scenario_records["successful_refund"] = {
            "order_id": order["id"],
            "return_id": return_id,
            "refund_id": refund_id,
        }

        return True

    def verify_failed_refund_retry(self):

        print("\n--- FAILED REFUND AND RETRY ---")

        prepared = self.prepare_inspected_return()

        if prepared is None:
            return False

        order, return_request = prepared

        return_id = return_request["id"]

        refund = self.create_refund(
            order,
            return_request,
        )

        if refund is None:
            return False

        refund_id = refund["id"]

        if self.process_refund(refund_id) is None:
            return False

        failed_refund = self.simulate_refund(
            refund_id,
            "BANK_SERVER_ERROR",
            "FAILED",
        )

        if failed_refund is None:
            return False

        self.add_result(
            "Refund Retry",
            "Failed refund contains failure reason",
            bool(failed_refund.get("failure_reason")),
        )

        self.verify_return_status(
            return_id,
            "INSPECTION_PASSED",
        )

        retry_key = str(uuid4())

        response = self.client.post(
            f"{API}/refunds/{refund_id}/retry",
            headers={
                "Idempotency-Key": retry_key,
            },
        )

        if not self.check_status(
            "Refund Retry",
            "Retry failed refund",
            response,
            (200, 201),
        ):
            return False

        retry = response.json()

        retry_id = retry.get("id")

        if not self.add_result(
            "Refund Retry",
            "Retry creates a new refund identifier",
            self.valid_uuid(retry_id)
            and retry_id != refund_id,
        ):
            return False

        self.refund_ids.append(retry_id)

        checks = [
            (
                "Retry attempt number incremented",
                retry.get("attempt_number")
                == failed_refund["attempt_number"] + 1,
            ),
            (
                "Retry starts in pending status",
                retry.get("refund_status") == "PENDING",
            ),
            (
                "Retry amount preserved",
                Decimal(str(retry["amount"]))
                == Decimal(str(failed_refund["amount"])),
            ),
            (
                "Retry return relationship preserved",
                retry.get("return_request_id") == return_id,
            ),
            (
                "Retry payment relationship preserved",
                retry.get("payment_id")
                == failed_refund.get("payment_id"),
            ),
        ]

        for test, passed in checks:

            self.add_result(
                "Refund Retry",
                test,
                passed,
            )

        response = self.client.post(
            f"{API}/refunds/{refund_id}/retry",
            headers={
                "Idempotency-Key": retry_key,
            },
        )

        if self.check_status(
            "Refund Retry",
            "Retry idempotency replay",
            response,
            (200, 201),
        ):

            self.add_result(
                "Refund Retry",
                "Retry replay returns original attempt",
                response.json().get("id") == retry_id,
            )

        if self.process_refund(retry_id) is None:
            return False

        if self.simulate_refund(
            retry_id,
            "SUCCESS",
            "SUCCESS",
        ) is None:
            return False

        original = self.get_refund(refund_id)

        if original is not None:

            self.add_result(
                "Refund Retry",
                "Original failed refund remains unchanged",
                original.get("refund_status") == "FAILED",
            )

        if not self.verify_return_status(
            return_id,
            "COMPLETED",
        ):
            return False

        self.scenario_records["failed_refund_retry"] = {
            "order_id": order["id"],
            "return_id": return_id,
            "failed_refund_id": refund_id,
            "retry_refund_id": retry_id,
        }

        return True

    def verify_refund_timeout(self):

        print("\n--- REFUND TRANSACTION TIMEOUT ---")

        prepared = self.prepare_inspected_return()

        if prepared is None:
            return False

        order, return_request = prepared

        return_id = return_request["id"]

        refund = self.create_refund(
            order,
            return_request,
        )

        if refund is None:
            return False

        refund_id = refund["id"]

        if self.process_refund(refund_id) is None:
            return False

        refund = self.simulate_refund(
            refund_id,
            "TRANSACTION_TIMEOUT",
            "PROCESSING",
        )

        if refund is None:
            return False

        self.verify_return_status(
            return_id,
            "INSPECTION_PASSED",
        )

        response = self.client.post(
            f"{API}/refunds/{refund_id}/retry",
            headers={
                "Idempotency-Key": str(uuid4()),
            },
        )

        self.check_status(
            "Refund Validation",
            "Unresolved refund cannot be retried",
            response,
            (400, 409),
        )

        self.verify_duplicate_refund(return_id)

        response = self.client.post(
            f"{API}/refunds/{refund_id}/cancel",
            json={
                "reason": "Processing refund cancellation test.",
            },
        )

        self.check_status(
            "Refund Validation",
            "Processing refund cannot be cancelled",
            response,
            (400, 409),
        )

        self.scenario_records["refund_timeout"] = {
            "order_id": order["id"],
            "return_id": return_id,
            "refund_id": refund_id,
        }

        return True

    def verify_refund_cancellation(self):

        print("\n--- REFUND CANCELLATION ---")

        prepared = self.prepare_inspected_return()

        if prepared is None:
            return False

        order, return_request = prepared

        return_id = return_request["id"]

        refund = self.create_refund(
            order,
            return_request,
        )

        if refund is None:
            return False

        refund_id = refund["id"]

        refund = self.refund_action(
            refund_id,
            "cancel",
            "CANCELLED",
            {
                "reason": "Dedicated refund cancellation test.",
            },
        )

        if refund is None:
            return False

        self.verify_return_status(
            return_id,
            "INSPECTION_PASSED",
        )

        response = self.client.post(
            f"{API}/refunds/{refund_id}/process"
        )

        self.check_status(
            "Refund Validation",
            "Cancelled refund cannot be processed",
            response,
            (400, 409),
        )

        self.scenario_records["cancelled_refund"] = {
            "order_id": order["id"],
            "return_id": return_id,
            "refund_id": refund_id,
        }

        return True

    def verify_rejected_return(self):

        print("\n--- RETURN REJECTION ---")

        order = self.create_delivered_order()

        if order is None:
            return False

        return_request = self.create_return(order)

        if return_request is None:
            return False

        return_id = return_request["id"]

        return_request = self.update_return_status(
            return_id,
            "REJECTED",
            "Return request rejected during review.",
        )

        if return_request is None:
            return False

        self.add_result(
            "Returns",
            "Return rejection reason recorded",
            bool(return_request.get("rejection_reason")),
        )

        self.verify_invalid_return_transition(
            return_id,
            "APPROVED",
        )

        self.verify_refund_creation_rejected(
            return_id,
            "Rejected return cannot create refund",
        )

        self.scenario_records["rejected_return"] = {
            "order_id": order["id"],
            "return_id": return_id,
        }

        return True

    def verify_failed_inspection(self):

        print("\n--- RETURN INSPECTION FAILURE ---")

        order = self.create_delivered_order()

        if order is None:
            return False

        return_request = self.create_return(order)

        if return_request is None:
            return False

        return_id = return_request["id"]

        transitions = [
            "APPROVED",
            "PICKUP_SCHEDULED",
            "PICKED_UP",
            "RECEIVED",
            "INSPECTION_FAILED",
        ]

        for status in transitions:

            return_request = self.update_return_status(
                return_id,
                status,
            )

            if return_request is None:
                return False

        self.add_result(
            "Returns",
            "Inspection notes recorded",
            bool(return_request.get("inspection_notes")),
        )

        self.verify_refund_creation_rejected(
            return_id,
            "Failed inspection cannot create refund",
        )

        self.verify_invalid_return_transition(
            return_id,
            "COMPLETED",
        )

        self.scenario_records["failed_inspection"] = {
            "order_id": order["id"],
            "return_id": return_id,
        }

        return True

    def verify_cancelled_return(self):

        print("\n--- RETURN CANCELLATION ---")

        order = self.create_delivered_order()

        if order is None:
            return False

        return_request = self.create_return(order)

        if return_request is None:
            return False

        return_id = return_request["id"]

        return_request = self.update_return_status(
            return_id,
            "CANCELLED",
            "Customer cancelled return request.",
        )

        if return_request is None:
            return False

        self.verify_invalid_return_transition(
            return_id,
            "APPROVED",
        )

        self.verify_refund_creation_rejected(
            return_id,
            "Cancelled return cannot create refund",
        )

        self.scenario_records["cancelled_return"] = {
            "order_id": order["id"],
            "return_id": return_id,
        }

        return True

    def verify_refund_creation_rejected(
        self,
        return_id: str,
        test: str,
    ):

        response = self.client.post(
            f"{API}/refunds",
            json={
                "return_request_id": return_id,
            },
            headers={
                "Idempotency-Key": str(uuid4()),
            },
        )

        self.check_status(
            "Refund Validation",
            test,
            response,
            (400, 409),
        )

    def verify_return_validation(self):

        print("\n--- RETURN VALIDATION ---")

        module = "Return Validation"

        order_id = self.order_ids[0]

        payload = self.build_return_payload(order_id)

        cases = [
            (
                "Empty return payload rejected",
                {},
                422,
            ),
            (
                "Invalid order UUID rejected",
                {
                    **payload,
                    "order_id": "invalid-uuid",
                },
                422,
            ),
            (
                "Nonexistent order rejected",
                {
                    **payload,
                    "order_id": str(uuid4()),
                },
                404,
            ),
            (
                "Invalid return reason rejected",
                {
                    **payload,
                    "return_reason": "INVALID_REASON",
                },
                422,
            ),
            (
                "Short return description rejected",
                {
                    **payload,
                    "description": "Bad",
                },
                422,
            ),
        ]

        for test, body, expected in cases:

            response = self.client.post(
                f"{API}/returns",
                json=body,
            )

            self.check_status(
                module,
                test,
                response,
                expected,
            )

        pending_order = self.create_order(quantity=1)

        if pending_order is not None:

            self.verify_return_eligibility(
                pending_order["id"],
                False,
            )

            response = self.client.post(
                f"{API}/returns",
                json=self.build_return_payload(
                    pending_order["id"]
                ),
            )

            self.check_status(
                module,
                "Undelivered order cannot be returned",
                response,
                (400, 409),
            )

        response = self.client.get(
            f"{API}/returns/{uuid4()}"
        )

        self.check_status(
            module,
            "Nonexistent return rejected",
            response,
            404,
        )

        response = self.client.get(
            f"{API}/returns/invalid-uuid"
        )

        self.check_status(
            module,
            "Invalid return UUID rejected",
            response,
            422,
        )

        response = self.client.patch(
            f"{API}/returns/{self.return_ids[0]}/status",
            json={
                "return_status": "INVALID_STATUS",
            },
        )

        self.check_status(
            module,
            "Invalid return status rejected",
            response,
            422,
        )

    def verify_refund_validation(self):

        print("\n--- REFUND VALIDATION ---")

        module = "Refund Validation"

        cases = [
            (
                "Empty refund payload rejected",
                {},
                422,
            ),
            (
                "Invalid return UUID rejected",
                {
                    "return_request_id": "invalid-uuid",
                },
                422,
            ),
            (
                "Nonexistent return rejected",
                {
                    "return_request_id": str(uuid4()),
                },
                404,
            ),
        ]

        for test, body, expected in cases:

            response = self.client.post(
                f"{API}/refunds",
                json=body,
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
            f"{API}/refunds",
            json={
                "return_request_id": self.return_ids[0],
            },
        )

        self.check_status(
            module,
            "Missing idempotency key rejected",
            response,
            422,
        )

        response = self.client.get(
            f"{API}/refunds/{uuid4()}"
        )

        self.check_status(
            module,
            "Nonexistent refund rejected",
            response,
            404,
        )

        response = self.client.get(
            f"{API}/refunds/invalid-uuid"
        )

        self.check_status(
            module,
            "Invalid refund UUID rejected",
            response,
            422,
        )

        response = self.client.post(
            f"{API}/refunds/{self.refund_ids[0]}/simulate",
            json={
                "scenario": "INVALID_SCENARIO",
            },
        )

        self.check_status(
            module,
            "Invalid refund simulation scenario rejected",
            response,
            422,
        )

        response = self.client.post(
            f"{API}/refunds/{uuid4()}/process"
        )

        self.check_status(
            module,
            "Processing nonexistent refund rejected",
            response,
            404,
        )

    def verify_pagination(
        self,
        resource: str,
        module: str,
    ):

        pages = []

        for page in (1, 2):

            response = self.client.get(
                f"{API}/{resource}",
                params={
                    "page": page,
                    "page_size": 5,
                },
            )

            if not self.check_status(
                module,
                f"Retrieve page {page}",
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
            "Pagination pages do not overlap",
            len(pages) == 2
            and pages[0].isdisjoint(pages[1]),
        )

        for params in [
            {"page": 0, "page_size": 5},
            {"page": 1, "page_size": 0},
        ]:

            response = self.client.get(
                f"{API}/{resource}",
                params=params,
            )

            self.check_status(
                module,
                f"Invalid pagination rejected: {params}",
                response,
                422,
            )

    def verify_return_refund_integrity(self):

        print("\n--- RETURN AND REFUND INTEGRITY ---")

        module = "Return Refund Integrity"

        self.add_result(
            module,
            "Return identifiers are unique",
            len(self.return_ids) == 7
            and len(set(self.return_ids)) == 7,
        )

        self.add_result(
            module,
            "Refund identifiers are unique",
            len(self.refund_ids) == 5
            and len(set(self.refund_ids)) == 5,
        )

        expected_return_statuses = {
            "successful_refund": "COMPLETED",
            "failed_refund_retry": "COMPLETED",
            "refund_timeout": "INSPECTION_PASSED",
            "cancelled_refund": "INSPECTION_PASSED",
            "rejected_return": "REJECTED",
            "failed_inspection": "INSPECTION_FAILED",
            "cancelled_return": "CANCELLED",
        }

        for scenario, expected in (
            expected_return_statuses.items()
        ):

            record = self.scenario_records.get(scenario)

            if record is None:

                self.add_result(
                    module,
                    f"Scenario completed: {scenario}",
                    False,
                )

                continue

            return_request = self.get_return(
                record["return_id"]
            )

            if return_request is None:
                continue

            self.add_result(
                module,
                f"Final return status: {scenario}",
                return_request.get("return_status")
                == expected,
            )

            response = self.client.get(
                f"{API}/refunds/order/{record['order_id']}"
            )

            # Some APIs return 404 when no refund exists.

            no_refund_expected = scenario in {
                "rejected_return",
                "failed_inspection",
                "cancelled_return",
            }

            if not self.check_status(
                module,
                f"Retrieve order refunds: {scenario}",
                response,
                (200, 404) if no_refund_expected else 200,
            ):
                continue

            if response.status_code == 404:

                refunds = []

            else:

                data = response.json()

                if isinstance(data, list):

                    refunds = data

                elif isinstance(data, dict):

                    refunds = data.get(
                        "items",
                        data.get("refunds", [data]),
                    )

                else:

                    self.add_result(
                        module,
                        "Invalid refund response structure",
                        False,
                    )

                    continue

            successful = [
                refund
                for refund in refunds
                if refund.get("refund_status") == "SUCCESS"
            ]

            active = [
                refund
                for refund in refunds
                if refund.get("refund_status")
                in {"PENDING", "PROCESSING"}
            ]

            self.add_result(
                module,
                "At most one successful refund",
                len(successful) <= 1,
            )

            self.add_result(
                module,
                "At most one active refund",
                len(active) <= 1,
            )

            self.add_result(
                module,
                "Return completion matches refund success",
                (expected == "COMPLETED")
                == (len(successful) == 1),
            )

            if no_refund_expected:

                self.add_result(
                    module,
                    "Ineligible return has no refund records",
                    len(refunds) == 0,
                )

            order = self.get_order(record["order_id"])

            if order is not None:

                refunded_amount = sum(
                    (
                        Decimal(str(refund["amount"]))
                        for refund in successful
                    ),
                    Decimal("0.00"),
                )

                order_amount = Decimal(
                    str(order["total_amount"])
                )

                self.add_result(
                    module,
                    "Refund amount does not exceed order amount",
                    refunded_amount <= order_amount,
                )

                if expected == "COMPLETED":

                    self.add_result(
                        module,
                        "Completed return has full refund",
                        refunded_amount == order_amount,
                    )

            expected_refund_statuses = {
                "successful_refund": ["SUCCESS"],
                "failed_refund_retry": ["FAILED", "SUCCESS"],
                "refund_timeout": ["PROCESSING"],
                "cancelled_refund": ["CANCELLED"],
                "rejected_return": [],
                "failed_inspection": [],
                "cancelled_return": [],
            }

            actual_statuses = sorted(
                refund.get("refund_status", "")
                for refund in refunds
            )

            self.add_result(
                module,
                f"Final refund attempts: {scenario}",
                actual_statuses
                == sorted(expected_refund_statuses[scenario]),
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
            "verification": "Return and Refund APIs",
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
                "shipment_ids": self.shipment_ids,
                "return_ids": self.return_ids,
                "refund_ids": self.refund_ids,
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
            "return_refund_verification_"
            f"{now.strftime('%Y%m%d_%H%M%S_%f')}.json"
        )

        filename.write_text(
            json.dumps(report, indent=4),
            encoding="utf-8",
        )

        print("\n" + "=" * 60)
        print("NOVACART RETURN AND REFUND VERIFICATION")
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
        print(f"Shipments created: {len(self.shipment_ids)}")
        print(f"Returns created: {len(self.return_ids)}")
        print(f"Refunds created: {len(self.refund_ids)}")

        print(f"\nReport saved to: {filename}")

        print("=" * 60)

        return (
            failed == 0
            and len(self.scenario_records) == 7
            and len(self.order_ids) == 8
            and len(self.payment_ids) == 7
            and len(self.shipment_ids) == 7
            and len(self.return_ids) == 7
            and len(self.refund_ids) == 5
        )

    def run(self):

        print("=" * 60)
        print("NOVACART RETURN AND REFUND VERIFIER")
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
                    "Verify return and refund test inventory"
                )

                if inventory is not None:

                    available = inventory[
                        "available_quantity"
                    ]

                    ready = (
                        available >= 20
                        or self.inventory_action(
                            "restock",
                            20 - available,
                        )
                    )

                    if ready:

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

                            if not scenario():

                                self.add_result(
                                    "System",
                                    scenario.__name__,
                                    False,
                                    "Scenario did not complete",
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
        description="NovaCart Return and Refund API Verification"
    )

    parser.add_argument(
        "--base-url",
        default=BASE_URL,
    )

    args = parser.parse_args()

    verifier = ReturnRefundVerifier(
        base_url=args.base_url,
    )

    success = verifier.run()

    raise SystemExit(0 if success else 1)


if __name__ == "__main__":
    main()