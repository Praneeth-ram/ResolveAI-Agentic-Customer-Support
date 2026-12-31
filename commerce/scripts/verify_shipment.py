import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from commerce.scripts.verify_payment import PaymentVerifier


BASE_URL = "http://127.0.0.1:8001"

API = "/api/v1"

REPORT_DIR = Path("commerce/verification/reports")


class ShipmentVerifier(PaymentVerifier):

    def __init__(self, base_url: str):

        super().__init__(base_url)

        self.shipment_ids = []

        self.tracking_numbers = []

        self.scenario_records = {}

    def create_paid_order(self):

        order = self.create_order(quantity=1)

        if order is None:
            return None

        payment = self.create_payment(
            order=order,
            method="UPI",
        )

        if payment is None:
            return None

        payment_id = payment["id"]

        if self.process_payment(payment_id) is None:
            return None

        if self.simulate_payment(
            payment_id=payment_id,
            scenario="SUCCESS",
            expected_status="SUCCESS",
        ) is None:
            return None

        if not self.order_action(
            order["id"],
            "confirm",
            "CONFIRMED",
        ):
            return None

        return self.get_order(order["id"])

    def build_shipment_payload(self, order_id: str):

        estimated_date = (
            datetime.now(timezone.utc)
            + timedelta(days=5)
        ).date().isoformat()

        return {
            "order_id": order_id,
            "courier_provider": "DELHIVERY",
            "estimated_delivery_date": estimated_date,
            "current_location": "Chennai Warehouse",
        }

    def create_shipment(self, order: dict):

        module = "Shipments"

        payload = self.build_shipment_payload(
            order["id"]
        )

        response = self.client.post(
            f"{API}/shipments",
            json=payload,
        )

        if not self.check_status(
            module,
            "Create shipment",
            response,
            201,
        ):
            return None

        shipment = response.json()

        shipment_id = shipment.get("id")

        if not self.add_result(
            module,
            "Shipment UUID generated",
            self.valid_uuid(shipment_id),
        ):
            return None

        self.shipment_ids.append(shipment_id)

        tracking_number = shipment.get(
            "tracking_number"
        )

        self.tracking_numbers.append(
            tracking_number
        )

        self.add_result(
            module,
            "Tracking number generated",
            isinstance(tracking_number, str)
            and bool(tracking_number),
        )

        self.add_result(
            module,
            "Shipment order relationship",
            shipment.get("order_id") == order["id"],
        )

        self.add_result(
            module,
            "Initial shipment status",
            shipment.get("shipment_status") == "PENDING",
        )

        self.add_result(
            module,
            "Courier provider consistency",
            shipment.get("courier_provider")
            == payload["courier_provider"],
        )

        self.add_result(
            module,
            "Initial shipment location consistency",
            shipment.get("current_location")
            == payload["current_location"],
        )

        self.add_result(
            module,
            "Estimated delivery date consistency",
            str(
                shipment.get("estimated_delivery_date")
            )[:10]
            == payload["estimated_delivery_date"],
        )

        self.add_result(
            module,
            "Shipment timestamps available",
            bool(shipment.get("created_at"))
            and bool(shipment.get("updated_at")),
        )

        return shipment

    def get_shipment(self, shipment_id: str):

        response = self.client.get(
            f"{API}/shipments/{shipment_id}"
        )

        if not self.check_status(
            "Shipments",
            "Retrieve shipment by ID",
            response,
            200,
        ):
            return None

        shipment = response.json()

        self.add_result(
            "Shipments",
            "Retrieved shipment identifier matches",
            shipment.get("id") == shipment_id,
        )

        return shipment

    def update_shipment_status(
        self,
        shipment_id: str,
        shipment_status: str,
        location: str,
        remarks: str,
    ):

        response = self.client.patch(
            f"{API}/shipments/{shipment_id}/status",
            json={
                "shipment_status": shipment_status,
                "location": location,
                "remarks": remarks,
            },
        )

        if not self.check_status(
            "Shipment Lifecycle",
            f"Transition to {shipment_status}",
            response,
            200,
        ):
            return None

        shipment = self.get_shipment(shipment_id)

        if shipment is None:
            return None

        status_matches = self.add_result(
            "Shipment Lifecycle",
            f"Shipment status is {shipment_status}",
            shipment.get("shipment_status")
            == shipment_status,
        )

        self.add_result(
            "Shipment Lifecycle",
            "Shipment location updated",
            shipment.get("current_location")
            == location,
        )

        return shipment if status_matches else None

    def verify_order_status(
        self,
        order_id: str,
        expected_status: str,
    ):

        order = self.get_order(order_id)

        if order is None:
            return False

        return self.add_result(
            "Order Synchronization",
            f"Order status is {expected_status}",
            order.get("status") == expected_status,
            f"Actual status: {order.get('status')}",
        )

    def verify_shipment_retrieval(
        self,
        shipment: dict,
    ):

        module = "Shipment Tracking"

        shipment_id = shipment["id"]

        order_id = shipment["order_id"]

        tracking_number = shipment["tracking_number"]

        response = self.client.get(
            f"{API}/shipments/order/{order_id}"
        )

        if self.check_status(
            module,
            "Retrieve shipment by order ID",
            response,
            200,
        ):

            data = response.json()

            self.add_result(
                module,
                "Order lookup returns correct shipment",
                data.get("id") == shipment_id,
            )

        response = self.client.get(
            f"{API}/shipments/track/{tracking_number}"
        )

        if self.check_status(
            module,
            "Retrieve shipment by tracking number",
            response,
            200,
        ):

            data = response.json()
            shipment_data = data.get("shipment", data)

            self.add_result(
                module,
                "Tracking number lookup is consistent",
                shipment_data.get("tracking_number")
                == tracking_number,
            )

            self.add_result(
                module,
                "Tracking lookup returns correct shipment",
                shipment_data.get("id") == shipment_id,
            )

    def verify_shipment_history(
        self,
        shipment_id: str,
        expected_statuses: list[str],
    ):

        module = "Shipment History"

        response = self.client.get(
            f"{API}/shipments/{shipment_id}/history"
        )

        if not self.check_status(
            module,
            "Retrieve shipment history",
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

        if not self.add_result(
            module,
            "Shipment history records available",
            bool(history),
        ):
            return

        history = sorted(
            history,
            key=lambda item: item.get(
                "event_number", 0
            ),
        )

        actual_statuses = [
            item.get("new_status")
            for item in history
        ]

        # Location and estimate updates may record
        # additional events without changing status.

        transitions = []

        for shipment_status in actual_statuses:

            if (
                not transitions
                or transitions[-1] != shipment_status
            ):

                transitions.append(shipment_status)

        self.add_result(
            module,
            "Expected shipment transitions recorded",
            transitions == expected_statuses,
            f"Actual transitions: {transitions}",
        )

        self.add_result(
            module,
            "History belongs to correct shipment",
            all(
                item.get("shipment_id") == shipment_id
                for item in history
            ),
        )

        self.add_result(
            module,
            "History timestamps available",
            all(
                bool(item.get("changed_at"))
                for item in history
            ),
        )

        event_numbers = [
            item.get("event_number")
            for item in history
        ]

        self.add_result(
            module,
            "History event numbers are unique",
            all(
                isinstance(number, int)
                for number in event_numbers
            )
            and len(event_numbers)
            == len(set(event_numbers)),
        )

        self.add_result(
            module,
            "Shipment transition chain is consistent",
            all(
                history[index].get("previous_status")
                == history[index - 1].get("new_status")
                for index in range(1, len(history))
            ),
        )

    def verify_location_update(
        self,
        shipment_id: str,
    ):

        module = "Shipment Tracking"

        before = self.get_shipment(shipment_id)

        if before is None:
            return

        location = "Bengaluru Distribution Hub"

        response = self.client.patch(
            f"{API}/shipments/{shipment_id}/location",
            json={
                "location": location,
                "remarks": "Arrived at distribution hub.",
            },
        )

        if not self.check_status(
            module,
            "Update shipment location",
            response,
            200,
        ):
            return

        after = self.get_shipment(shipment_id)

        if after is not None:

            self.add_result(
                module,
                "New shipment location persisted",
                after.get("current_location")
                == location,
            )

            self.add_result(
                module,
                "Location update preserves shipment status",
                after.get("shipment_status")
                == before.get("shipment_status"),
            )

    def verify_delivery_estimate_update(
        self,
        shipment_id: str,
    ):

        module = "Shipment Tracking"

        before = self.get_shipment(shipment_id)

        if before is None:
            return

        new_date = (
            datetime.now(timezone.utc)
            + timedelta(days=8)
        ).date().isoformat()

        response = self.client.patch(
            f"{API}/shipments/{shipment_id}/delivery-estimate",
            json={
                "estimated_delivery_date": new_date,
                "remarks": "Delivery delayed due to logistics.",
            },
        )

        if not self.check_status(
            module,
            "Update estimated delivery date",
            response,
            200,
        ):
            return

        after = self.get_shipment(shipment_id)

        if after is not None:

            self.add_result(
                module,
                "Updated delivery estimate persisted",
                str(
                    after.get("estimated_delivery_date")
                )[:10] == new_date,
            )

            self.add_result(
                module,
                "Delivery estimate update preserves status",
                after.get("shipment_status")
                == before.get("shipment_status"),
            )

    def verify_invalid_transition(
        self,
        shipment_id: str,
        target_status: str,
        test: str,
    ):

        before = self.get_shipment(shipment_id)

        response = self.client.patch(
            f"{API}/shipments/{shipment_id}/status",
            json={
                "shipment_status": target_status,
                "location": "Verification Location",
                "remarks": "Invalid transition verification.",
            },
        )

        self.check_status(
            "Shipment Validation",
            test,
            response,
            (400, 409),
        )

        after = self.get_shipment(shipment_id)

        if before is not None and after is not None:

            self.add_result(
                "Shipment Validation",
                "Rejected transition preserves status",
                before.get("shipment_status")
                == after.get("shipment_status"),
            )

    def verify_duplicate_shipment(
        self,
        order_id: str,
    ):

        response = self.client.post(
            f"{API}/shipments",
            json=self.build_shipment_payload(order_id),
        )

        self.check_status(
            "Shipment Validation",
            "Duplicate shipment rejected",
            response,
            (400, 409),
        )

    def verify_successful_delivery(self):

        print("\n--- SUCCESSFUL DELIVERY SCENARIO ---")

        order = self.create_paid_order()

        if order is None:
            return False

        shipment = self.create_shipment(order)

        if shipment is None:
            return False

        shipment_id = shipment["id"]

        self.verify_shipment_retrieval(shipment)

        self.verify_duplicate_shipment(order["id"])

        self.verify_invalid_transition(
            shipment_id,
            "DELIVERED",
            "Pending shipment cannot directly become delivered",
        )

        transitions = [
            (
                "PACKED",
                "Chennai Warehouse",
                "Order packed successfully.",
            ),
            (
                "SHIPPED",
                "Chennai Dispatch Center",
                "Shipment dispatched.",
            ),
            (
                "IN_TRANSIT",
                "Regional Transit Hub",
                "Shipment in transit.",
            ),
            (
                "OUT_FOR_DELIVERY",
                "Chennai Delivery Hub",
                "Shipment out for delivery.",
            ),
            (
                "DELIVERED",
                "Customer Address",
                "Shipment delivered successfully.",
            ),
        ]

        for status, location, remarks in transitions:

            shipment = self.update_shipment_status(
                shipment_id,
                status,
                location,
                remarks,
            )

            if shipment is None:
                return False

            if status == "SHIPPED":

                self.add_result(
                    "Shipments",
                    "Shipment dispatch timestamp recorded",
                    bool(shipment.get("shipped_at")),
                )

                self.verify_order_status(
                    order["id"],
                    "SHIPPED",
                )

            elif status == "IN_TRANSIT":

                self.verify_location_update(shipment_id)

                self.verify_delivery_estimate_update(
                    shipment_id
                )

            elif status == "DELIVERED":

                self.add_result(
                    "Shipments",
                    "Delivery timestamp recorded",
                    bool(shipment.get("delivered_at")),
                )

                self.verify_order_status(
                    order["id"],
                    "DELIVERED",
                )

        self.verify_invalid_transition(
            shipment_id,
            "IN_TRANSIT",
            "Delivered shipment cannot return to transit",
        )

        self.verify_shipment_history(
            shipment_id,
            [
                "PENDING",
                "PACKED",
                "SHIPPED",
                "IN_TRANSIT",
                "OUT_FOR_DELIVERY",
                "DELIVERED",
            ],
        )

        self.scenario_records["successful_delivery"] = {
            "order_id": order["id"],
            "shipment_id": shipment_id,
            "tracking_number": shipment["tracking_number"],
        }

        return True

    def verify_failed_delivery_and_reattempt(self):

        print("\n--- DELIVERY FAILURE AND REATTEMPT ---")

        order = self.create_paid_order()

        if order is None:
            return False

        shipment = self.create_shipment(order)

        if shipment is None:
            return False

        shipment_id = shipment["id"]

        transitions = [
            (
                "PACKED",
                "Chennai Warehouse",
                "Shipment packed.",
            ),
            (
                "SHIPPED",
                "Dispatch Center",
                "Shipment dispatched.",
            ),
            (
                "IN_TRANSIT",
                "Transit Hub",
                "Shipment in transit.",
            ),
            (
                "OUT_FOR_DELIVERY",
                "Delivery Hub",
                "First delivery attempt.",
            ),
            (
                "DELIVERY_FAILED",
                "Delivery Hub",
                "Customer unavailable at delivery address.",
            ),
        ]

        for status, location, remarks in transitions:

            shipment = self.update_shipment_status(
                shipment_id,
                status,
                location,
                remarks,
            )

            if shipment is None:
                return False

        self.add_result(
            "Delivery Failure",
            "Delivery failure reason recorded",
            bool(shipment.get("delivery_failure_reason")),
        )

        self.add_result(
            "Delivery Failure",
            "Failed shipment has no delivery timestamp",
            shipment.get("delivered_at") is None,
        )

        self.verify_order_status(
            order["id"],
            "SHIPPED",
        )

        shipment = self.update_shipment_status(
            shipment_id,
            "OUT_FOR_DELIVERY",
            "Delivery Hub",
            "Second delivery attempt.",
        )

        if shipment is None:
            return False

        shipment = self.update_shipment_status(
            shipment_id,
            "DELIVERED",
            "Customer Address",
            "Second delivery attempt successful.",
        )

        if shipment is None:
            return False

        self.add_result(
            "Delivery Failure",
            "Reattempt delivery timestamp recorded",
            bool(shipment.get("delivered_at")),
        )

        self.verify_order_status(
            order["id"],
            "DELIVERED",
        )

        self.verify_shipment_history(
            shipment_id,
            [
                "PENDING",
                "PACKED",
                "SHIPPED",
                "IN_TRANSIT",
                "OUT_FOR_DELIVERY",
                "DELIVERY_FAILED",
                "OUT_FOR_DELIVERY",
                "DELIVERED",
            ],
        )

        self.scenario_records[
            "failed_delivery_reattempt"
        ] = {
            "order_id": order["id"],
            "shipment_id": shipment_id,
        }

        return True

    def verify_return_to_origin(self):

        print("\n--- RETURN TO ORIGIN SCENARIO ---")

        order = self.create_paid_order()

        if order is None:
            return False

        shipment = self.create_shipment(order)

        if shipment is None:
            return False

        shipment_id = shipment["id"]

        transitions = [
            (
                "PACKED",
                "Chennai Warehouse",
                "Shipment packed.",
            ),
            (
                "SHIPPED",
                "Dispatch Center",
                "Shipment dispatched.",
            ),
            (
                "IN_TRANSIT",
                "Transit Hub",
                "Shipment in transit.",
            ),
            (
                "OUT_FOR_DELIVERY",
                "Delivery Hub",
                "Delivery attempt initiated.",
            ),
            (
                "DELIVERY_FAILED",
                "Delivery Hub",
                "Delivery address inaccessible.",
            ),
            (
                "RETURNED_TO_ORIGIN",
                "Chennai Warehouse",
                "Shipment returned to origin.",
            ),
        ]

        for status, location, remarks in transitions:

            shipment = self.update_shipment_status(
                shipment_id,
                status,
                location,
                remarks,
            )

            if shipment is None:
                return False

        self.add_result(
            "Return To Origin",
            "Returned shipment is not delivered",
            shipment.get("delivered_at") is None,
        )

        self.verify_invalid_transition(
            shipment_id,
            "OUT_FOR_DELIVERY",
            "Returned shipment cannot resume delivery",
        )

        self.verify_shipment_history(
            shipment_id,
            [
                "PENDING",
                "PACKED",
                "SHIPPED",
                "IN_TRANSIT",
                "OUT_FOR_DELIVERY",
                "DELIVERY_FAILED",
                "RETURNED_TO_ORIGIN",
            ],
        )

        self.scenario_records["returned_to_origin"] = {
            "order_id": order["id"],
            "shipment_id": shipment_id,
        }

        return True

    def verify_shipment_cancellation(self):

        print("\n--- SHIPMENT CANCELLATION SCENARIO ---")

        order = self.create_paid_order()

        if order is None:
            return False

        shipment = self.create_shipment(order)

        if shipment is None:
            return False

        shipment_id = shipment["id"]

        shipment = self.update_shipment_status(
            shipment_id,
            "CANCELLED",
            "Chennai Warehouse",
            "Shipment cancelled before dispatch.",
        )

        if shipment is None:
            return False

        self.add_result(
            "Shipment Cancellation",
            "Cancelled shipment was not dispatched",
            shipment.get("shipped_at") is None,
        )

        self.add_result(
            "Shipment Cancellation",
            "Cancelled shipment was not delivered",
            shipment.get("delivered_at") is None,
        )

        self.verify_invalid_transition(
            shipment_id,
            "PACKED",
            "Cancelled shipment cannot be packed",
        )

        self.verify_shipment_history(
            shipment_id,
            [
                "PENDING",
                "CANCELLED",
            ],
        )

        self.scenario_records["cancelled_shipment"] = {
            "order_id": order["id"],
            "shipment_id": shipment_id,
        }

        return True

    def verify_shipment_validation(self):

        print("\n--- SHIPMENT VALIDATION ---")

        module = "Shipment Validation"

        order_id = self.order_ids[0]

        shipment_id = self.shipment_ids[0]

        payload = self.build_shipment_payload(order_id)

        cases = [
            (
                "Empty shipment payload rejected",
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
                "Invalid courier provider rejected",
                {
                    **payload,
                    "courier_provider": "INVALID_COURIER",
                },
                422,
            ),
            (
                "Invalid estimated delivery date rejected",
                {
                    **payload,
                    "estimated_delivery_date": "invalid-date",
                },
                422,
            ),
        ]

        for test, body, expected in cases:

            response = self.client.post(
                f"{API}/shipments",
                json=body,
            )

            self.check_status(
                module,
                test,
                response,
                expected,
            )

        unpaid_order = self.create_order(quantity=1)

        if unpaid_order is not None:

            response = self.client.post(
                f"{API}/shipments",
                json=self.build_shipment_payload(
                    unpaid_order["id"]
                ),
            )

            self.check_status(
                module,
                "Unpaid pending order cannot create shipment",
                response,
                (400, 409),
            )

        response = self.client.get(
            f"{API}/shipments/{uuid4()}"
        )

        self.check_status(
            module,
            "Nonexistent shipment rejected",
            response,
            404,
        )

        response = self.client.get(
            f"{API}/shipments/invalid-uuid"
        )

        self.check_status(
            module,
            "Invalid shipment UUID rejected",
            response,
            422,
        )

        response = self.client.get(
            f"{API}/shipments/track/UNKNOWN-{uuid4().hex}"
        )

        self.check_status(
            module,
            "Unknown tracking number rejected",
            response,
            404,
        )

        response = self.client.patch(
            f"{API}/shipments/{shipment_id}/status",
            json={
                "shipment_status": "INVALID_STATUS",
            },
        )

        self.check_status(
            module,
            "Invalid shipment status rejected",
            response,
            422,
        )

        response = self.client.patch(
            f"{API}/shipments/{uuid4()}/status",
            json={
                "shipment_status": "PACKED",
                "location": "Warehouse",
                "remarks": "Nonexistent shipment verification.",
            },
        )

        self.check_status(
            module,
            "Updating nonexistent shipment rejected",
            response,
            404,
        )

    def verify_shipment_pagination(self):

        print("\n--- SHIPMENT PAGINATION ---")

        module = "Shipment Pagination"

        pages = []

        for page in (1, 2):

            response = self.client.get(
                f"{API}/shipments",
                params={
                    "page": page,
                    "page_size": 5,
                },
            )

            if not self.check_status(
                module,
                f"Retrieve shipment page {page}",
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
            "Shipment pagination pages do not overlap",
            len(pages) == 2
            and bool(pages[0])
            and bool(pages[1])
            and pages[0].isdisjoint(pages[1]),
        )

        for params, test in [
            (
                {"page": 0, "page_size": 5},
                "Invalid shipment page rejected",
            ),
            (
                {"page": 1, "page_size": 0},
                "Invalid shipment page size rejected",
            ),
        ]:

            response = self.client.get(
                f"{API}/shipments",
                params=params,
            )

            self.check_status(
                module,
                test,
                response,
                422,
            )

    def verify_shipment_integrity(self):

        print("\n--- SHIPMENT INTEGRITY ---")

        module = "Shipment Integrity"

        self.add_result(
            module,
            "All shipment identifiers are unique",
            len(self.shipment_ids) == 4
            and len(set(self.shipment_ids)) == 4,
        )

        self.add_result(
            module,
            "All tracking numbers are unique",
            len(self.tracking_numbers) == 4
            and all(self.tracking_numbers)
            and len(set(self.tracking_numbers)) == 4,
        )

        expected_statuses = {
            "successful_delivery": "DELIVERED",
            "failed_delivery_reattempt": "DELIVERED",
            "returned_to_origin": "RETURNED_TO_ORIGIN",
            "cancelled_shipment": "CANCELLED",
        }

        for scenario, expected in expected_statuses.items():

            record = self.scenario_records.get(scenario)

            if record is None:

                self.add_result(
                    module,
                    f"Scenario completed: {scenario}",
                    False,
                )

                continue

            shipment = self.get_shipment(
                record["shipment_id"]
            )

            if shipment is None:
                continue

            self.add_result(
                module,
                f"Final shipment status: {scenario}",
                shipment.get("shipment_status") == expected,
            )

            self.add_result(
                module,
                f"Shipment order consistency: {scenario}",
                shipment.get("order_id")
                == record["order_id"],
            )

            response = self.client.get(
                f"{API}/shipments/order/{record['order_id']}"
            )

            if self.check_status(
                module,
                f"Order shipment lookup: {scenario}",
                response,
                200,
            ):

                self.add_result(
                    module,
                    f"Order shipment identity: {scenario}",
                    response.json().get("id")
                    == record["shipment_id"],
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
            "verification": "Shipment APIs",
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
                "tracking_numbers": self.tracking_numbers,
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
            "shipment_verification_"
            f"{now.strftime('%Y%m%d_%H%M%S_%f')}.json"
        )

        filename.write_text(
            json.dumps(report, indent=4),
            encoding="utf-8",
        )

        print("\n" + "=" * 60)
        print("NOVACART SHIPMENT VERIFICATION")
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

        print(f"\nReport saved to: {filename}")

        print("=" * 60)

        return (
            failed == 0
            and len(self.scenario_records) == 4
            and len(self.shipment_ids) == 4
            and len(self.payment_ids) == 4
            and len(self.order_ids) == 5
        )

    def run(self):

        print("=" * 60)
        print("NOVACART SHIPMENT VERIFIER")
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
                    "Verify shipment test inventory"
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
                            self.verify_successful_delivery,
                            self.verify_failed_delivery_and_reattempt,
                            self.verify_return_to_origin,
                            self.verify_shipment_cancellation,
                        ]

                        for scenario in scenarios:

                            if not scenario():

                                self.add_result(
                                    "System",
                                    scenario.__name__,
                                    False,
                                    "Scenario did not complete",
                                )

                        if self.shipment_ids:

                            self.verify_shipment_validation()

                            self.verify_shipment_pagination()

                            self.verify_shipment_integrity()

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
        description="NovaCart Shipment API Verification"
    )

    parser.add_argument(
        "--base-url",
        default=BASE_URL,
    )

    args = parser.parse_args()

    verifier = ShipmentVerifier(
        base_url=args.base_url,
    )

    success = verifier.run()

    raise SystemExit(0 if success else 1)


if __name__ == "__main__":
    main()