import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from getpass import getpass
from pathlib import Path
from uuid import UUID, uuid4

import httpx


BASE_URL = "http://127.0.0.1:8001"

API = "/api/v1"

REPORT_DIR = Path("commerce/verification/reports")


class InventoryOrderVerifier:

    def __init__(self, base_url: str):

        self.base_url = base_url.rstrip("/")

        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=30.0,
        )

        self.batch_id = uuid4().hex[:10]

        self.results = []

        self.customer_id = None

        self.product_id = None

        self.inventory_id = None

        self.order_ids = []

    def add_result(
        self,
        module: str,
        test: str,
        passed: bool,
        details: str = "",
    ):

        result = {
            "module": module,
            "test": test,
            "status": "PASS" if passed else "FAIL",
            "details": details,
        }

        self.results.append(result)

        print(
            f"[{result['status']}] "
            f"{module} | {test}"
        )

        if details:
            print(f"       {details}")

        return passed

    def check_status(
        self,
        module: str,
        test: str,
        response: httpx.Response,
        expected: int | tuple[int, ...],
    ):

        expected_codes = (
            (expected,)
            if isinstance(expected, int)
            else expected
        )

        passed = response.status_code in expected_codes

        details = (
            f"Expected HTTP {expected_codes}, "
            f"received HTTP {response.status_code}"
        )

        if not passed:
            details += f" | Response: {response.text[:500]}"

        return self.add_result(
            module,
            test,
            passed,
            details,
        )

    @staticmethod
    def valid_uuid(value):

        try:

            UUID(str(value))

            return True

        except (ValueError, TypeError):

            return False

    def authenticate(self):

        module = "Authentication"

        email = input("Admin email: ").strip()

        password = getpass("Admin password: ")

        response = self.client.post(
            f"{API}/auth/login",
            json={
                "email": email,
                "password": password,
            },
        )

        if not self.check_status(
            module,
            "Admin login",
            response,
            200,
        ):
            return False

        token = response.json().get("access_token")

        if not self.add_result(
            module,
            "Access token available",
            isinstance(token, str) and bool(token),
        ):
            return False

        self.client.headers.update({
            "Authorization": f"Bearer {token}",
        })

        response = self.client.get(
            f"{API}/auth/me"
        )

        if not self.check_status(
            module,
            "Authenticated profile",
            response,
            200,
        ):
            return False

        return self.add_result(
            module,
            "Administrator role verified",
            response.json().get("role") == "ADMIN",
        )

    def create_test_customer(self):

        module = "Setup"

        response = self.client.post(
            f"{API}/customers",
            json={
                "full_name": (
                    f"Inventory Order Test {self.batch_id}"
                ),
                "email": (
                    f"inventory.{self.batch_id}@example.com"
                ),
                "phone": "+919" + str(
                    uuid4().int % 900000000 + 100000000
                ),
            },
        )

        if not self.check_status(
            module,
            "Create dedicated customer",
            response,
            201,
        ):
            return False

        self.customer_id = response.json().get("id")

        return self.add_result(
            module,
            "Customer identifier available",
            self.valid_uuid(self.customer_id),
        )

    def create_test_product(self):

        module = "Setup"

        response = self.client.post(
            f"{API}/products",
            json={
                "product_code": (
                    f"INV-{self.batch_id.upper()}"
                ),
                "name": (
                    f"Inventory Test Product {self.batch_id}"
                ),
                "description": (
                    "Dedicated inventory and order verification product."
                ),
                "category": "Verification",
                "price": "1000.00",
                "currency": "INR",
            },
        )

        if not self.check_status(
            module,
            "Create dedicated product",
            response,
            201,
        ):
            return False

        self.product_id = response.json().get("id")

        return self.add_result(
            module,
            "Product identifier available",
            self.valid_uuid(self.product_id),
        )

    def discover_inventory(self):

        offset = 0

        while True:

            response = self.client.get(
                f"{API}/inventory",
                params={
                    "limit": 100,
                    "offset": offset,
                },
            )

            if not self.check_status(
                "Setup",
                f"Discover inventory offset={offset}",
                response,
                200,
            ):
                return False

            data = response.json()

            items = data.get("items", [])

            for item in items:

                if item.get("product_id") == self.product_id:

                    self.inventory_id = item.get("id")

                    return True

            if not items:
                break

            offset += len(items)

            if offset >= data.get("total", offset):
                break

        return True

    def create_test_inventory(self):

        module = "Inventory"

        if not self.discover_inventory():
            return False

        if self.inventory_id:

            return self.add_result(
                module,
                "Automatically created inventory discovered",
                self.valid_uuid(self.inventory_id),
            )

        response = self.client.post(
            f"{API}/inventory",
            json={
                "product_id": self.product_id,
                "stock_quantity": 100,
                "reorder_level": 10,
            },
        )

        if not self.check_status(
            module,
            "Create inventory",
            response,
            201,
        ):
            return False

        data = response.json()

        self.inventory_id = data.get("id")

        self.add_result(
            module,
            "Inventory product relationship",
            data.get("product_id") == self.product_id,
        )

        self.add_result(
            module,
            "Initial stock quantity",
            data.get("stock_quantity") == 100,
        )

        self.add_result(
            module,
            "Initial reserved quantity",
            data.get("reserved_quantity") == 0,
        )

        self.add_result(
            module,
            "Initial available quantity",
            data.get("available_quantity") == 100,
        )

        self.add_result(
            module,
            "Reorder level consistency",
            data.get("reorder_level") == 10,
        )

        return self.add_result(
            module,
            "Inventory UUID generated",
            self.valid_uuid(self.inventory_id),
        )

    def get_inventory(self, test="Retrieve inventory"):

        response = self.client.get(
            f"{API}/inventory/{self.inventory_id}"
        )

        if not self.check_status(
            "Inventory",
            test,
            response,
            200,
        ):
            return None

        data = response.json()

        stock = data["stock_quantity"]

        reserved = data["reserved_quantity"]

        available = data["available_quantity"]

        self.add_result(
            "Inventory",
            f"{test}: stock invariant",
            stock >= 0
            and reserved >= 0
            and reserved <= stock
            and available == stock - reserved,
            (
                f"Stock={stock}, "
                f"Reserved={reserved}, "
                f"Available={available}"
            ),
        )

        return data

    def inventory_action(
        self,
        action: str,
        quantity: int,
        expected: int | tuple[int, ...] = 200,
    ):

        response = self.client.post(
            f"{API}/inventory/"
            f"{self.inventory_id}/{action}",
            json={
                "quantity": quantity,
            },
        )

        return self.check_status(
            "Inventory",
            f"{action.capitalize()} quantity={quantity}",
            response,
            expected,
        )

    def verify_inventory(self):

        module = "Inventory"

        before = self.get_inventory(
            "Initial inventory retrieval"
        )

        if before is None:
            return False

        if not self.inventory_action("restock", 50):
            return False

        after = self.get_inventory(
            "Inventory after restock"
        )

        if after is None:
            return False

        self.add_result(
            module,
            "Restock increases stock correctly",
            after["stock_quantity"]
            == before["stock_quantity"] + 50,
        )

        self.add_result(
            module,
            "Restock preserves reserved quantity",
            after["reserved_quantity"]
            == before["reserved_quantity"],
        )

        self.add_result(
            module,
            "Restock increases available quantity",
            after["available_quantity"]
            == before["available_quantity"] + 50,
        )

        before_reserve = after

        if not self.inventory_action("reserve", 10):
            return False

        after_reserve = self.get_inventory(
            "Inventory after reservation"
        )

        if after_reserve is None:
            return False

        self.add_result(
            module,
            "Reservation preserves total stock",
            after_reserve["stock_quantity"]
            == before_reserve["stock_quantity"],
        )

        self.add_result(
            module,
            "Reserved quantity increases",
            after_reserve["reserved_quantity"]
            == before_reserve["reserved_quantity"] + 10,
        )

        self.add_result(
            module,
            "Available quantity decreases",
            after_reserve["available_quantity"]
            == before_reserve["available_quantity"] - 10,
        )

        if not self.inventory_action("release", 10):
            return False

        after_release = self.get_inventory(
            "Inventory after release"
        )

        if after_release is None:
            return False

        self.add_result(
            module,
            "Released stock restores reservation balance",
            after_release["reserved_quantity"]
            == before_reserve["reserved_quantity"],
        )

        self.add_result(
            module,
            "Released stock restores available quantity",
            after_release["available_quantity"]
            == before_reserve["available_quantity"],
        )

        self.add_result(
            module,
            "Release preserves total stock",
            after_release["stock_quantity"]
            == before_reserve["stock_quantity"],
        )

        self.inventory_action(
            "reserve",
            after_release["available_quantity"] + 1,
            expected=(400, 409),
        )

        self.inventory_action(
            "release",
            after_release["reserved_quantity"] + 1,
            expected=(400, 409),
        )

        self.inventory_action(
            "restock",
            0,
            expected=422,
        )

        self.inventory_action(
            "reserve",
            -1,
            expected=422,
        )

        self.inventory_action(
            "release",
            -1,
            expected=422,
        )

        final = self.get_inventory(
            "Inventory after rejected operations"
        )

        if final is None:
            return False

        self.add_result(
            module,
            "Rejected operations preserve stock",
            all(
                final[field] == after_release[field]
                for field in (
                    "stock_quantity",
                    "reserved_quantity",
                    "available_quantity",
                )
            ),
        )

        response = self.client.get(
            f"{API}/inventory/{uuid4()}"
        )

        self.check_status(
            module,
            "Nonexistent inventory rejected",
            response,
            404,
        )

        response = self.client.get(
            f"{API}/inventory/invalid-uuid"
        )

        self.check_status(
            module,
            "Invalid inventory UUID rejected",
            response,
            422,
        )

        response = self.client.get(
            f"{API}/inventory",
            params={
                "limit": 5,
                "offset": 0,
            },
        )

        if self.check_status(
            module,
            "Inventory list",
            response,
            200,
        ):

            data = response.json()

            self.add_result(
                module,
                "Inventory pagination structure",
                isinstance(data.get("items"), list)
                and len(data["items"]) <= 5
                and data.get("limit") == 5
                and data.get("offset") == 0
                and isinstance(data.get("total"), int),
            )

        return True

    def build_order_payload(self, quantity: int = 2):

        return {
            "customer_id": self.customer_id,
            "items": [
                {
                    "product_id": self.product_id,
                    "quantity": quantity,
                }
            ],
            "shipping_address": {
                "recipient_name": "Verification Customer",
                "phone": "+919876543210",
                "address_line_1": "10 Verification Street",
                "address_line_2": None,
                "city": "Chennai",
                "state": "Tamil Nadu",
                "postal_code": "600001",
                "country": "India",
            },
        }

    def post_order(
        self,
        payload: dict,
        idempotency_key: str | None = None,
    ):

        return self.client.post(
            f"{API}/orders",
            json=payload,
            headers={
                "Idempotency-Key": (
                    idempotency_key or str(uuid4())
                ),
            },
        )

    def create_order(
        self,
        quantity: int = 2,
        idempotency_key: str | None = None,
    ):

        payload = self.build_order_payload(quantity)

        response = self.post_order(
            payload,
            idempotency_key,
        )

        if not self.check_status(
            "Orders",
            f"Create order with quantity={quantity}",
            response,
            201,
        ):
            return None

        order = response.json()

        order_id = order.get("id")

        if not self.add_result(
            "Orders",
            "Order UUID generated",
            self.valid_uuid(order_id),
        ):
            return None

        self.order_ids.append(order_id)

        self.add_result(
            "Orders",
            "Order number generated",
            bool(order.get("order_number")),
        )

        self.add_result(
            "Orders",
            "Order customer relationship",
            order.get("customer_id") == self.customer_id,
        )

        self.add_result(
            "Orders",
            "Initial order status",
            order.get("status") == "PENDING",
        )

        self.add_result(
            "Orders",
            "Order currency consistency",
            order.get("currency") == "INR",
        )

        items = order.get("items", [])

        self.add_result(
            "Orders",
            "Order item consistency",
            len(items) == 1
            and items[0].get("product_id") == self.product_id
            and items[0].get("quantity") == quantity,
        )

        self.add_result(
            "Orders",
            "Order subtotal consistency",
            Decimal(str(order["subtotal"]))
            == Decimal("1000.00") * quantity,
        )

        calculated_total = (
            Decimal(str(order["subtotal"]))
            - Decimal(str(order["discount_amount"]))
            + Decimal(str(order["shipping_charge"]))
            + Decimal(str(order["tax_amount"]))
        )

        self.add_result(
            "Orders",
            "Order total amount consistency",
            Decimal(str(order["total_amount"]))
            == calculated_total,
        )

        address = order.get("shipping_address") or {}

        self.add_result(
            "Orders",
            "Shipping address consistency",
            all(
                address.get(field) == value
                for field, value
                in payload["shipping_address"].items()
            ),
        )

        return order

    def get_order(self, order_id: str):

        response = self.client.get(
            f"{API}/orders/{order_id}"
        )

        if not self.check_status(
            "Orders",
            "Retrieve order by ID",
            response,
            200,
        ):
            return None

        data = response.json()

        self.add_result(
            "Orders",
            "Retrieved order ID matches",
            data.get("id") == order_id,
        )

        return data

    def order_action(
        self,
        order_id: str,
        action: str,
        expected_status: str,
        payload: dict | None = None,
    ):

        kwargs = {}

        if payload is not None:

            kwargs["json"] = payload

        response = self.client.post(
            f"{API}/orders/{order_id}/{action}",
            **kwargs,
        )

        if not self.check_status(
            "Orders",
            f"Order action: {action}",
            response,
            200,
        ):
            return False

        order = self.get_order(order_id)

        if order is None:
            return False

        return self.add_result(
            "Orders",
            f"Order transitioned to {expected_status}",
            order.get("status") == expected_status,
            f"Actual status: {order.get('status')}",
        )

    def verify_idempotency(
        self,
        order: dict,
        key: str,
    ):

        module = "Orders"

        before = self.get_inventory(
            "Inventory before idempotency replay"
        )

        response = self.post_order(
            self.build_order_payload(2),
            key,
        )

        if self.check_status(
            module,
            "Identical idempotency request replay",
            response,
            (200, 201),
        ):

            replay = response.json()

            self.add_result(
                module,
                "Idempotency returns original order",
                replay.get("id") == order["id"],
            )

            self.add_result(
                module,
                "Idempotency preserves order number",
                replay.get("order_number")
                == order["order_number"],
            )

        response = self.post_order(
            self.build_order_payload(3),
            key,
        )

        self.check_status(
            module,
            "Idempotency key reused with different payload",
            response,
            409,
        )

        after = self.get_inventory(
            "Inventory after idempotency replay"
        )

        if before is not None and after is not None:

            self.add_result(
                module,
                "Idempotency prevents duplicate stock reservation",
                all(
                    before[field] == after[field]
                    for field in (
                        "stock_quantity",
                        "reserved_quantity",
                        "available_quantity",
                    )
                ),
            )

    def verify_order_lifecycle(self):

        module = "Orders"

        initial_inventory = self.get_inventory(
            "Inventory before order creation"
        )

        if initial_inventory is None:
            return False

        key = str(uuid4())

        order = self.create_order(
            quantity=2,
            idempotency_key=key,
        )

        if order is None:
            return False

        order_id = order["id"]

        after_creation = self.get_inventory(
            "Inventory after order creation"
        )

        if after_creation is None:
            return False

        self.verify_idempotency(order, key)

        if not self.order_action(
            order_id,
            "confirm",
            "CONFIRMED",
        ):
            return False

        after_confirmation = self.get_inventory(
            "Inventory after order confirmation"
        )

        if after_confirmation is None:
            return False

        self.add_result(
            module,
            "Confirmed order reserves required stock",
            after_confirmation["reserved_quantity"]
            == initial_inventory["reserved_quantity"] + 2,
        )

        self.add_result(
            module,
            "Confirmed order preserves physical stock",
            after_confirmation["stock_quantity"]
            == initial_inventory["stock_quantity"],
        )

        if not self.order_action(
            order_id,
            "process",
            "PROCESSING",
        ):
            return False

        after_processing = self.get_inventory(
            "Inventory after order processing"
        )

        if after_processing is None:
            return False

        self.add_result(
            module,
            "Processing does not reserve stock twice",
            after_processing["reserved_quantity"]
            == after_confirmation["reserved_quantity"],
        )

        return True

    def verify_order_cancellation(self):

        module = "Orders"

        before = self.get_inventory(
            "Inventory before cancellation scenario"
        )

        if before is None:
            return False

        order = self.create_order(quantity=3)

        if order is None:
            return False

        order_id = order["id"]

        if not self.order_action(
            order_id,
            "confirm",
            "CONFIRMED",
        ):
            return False

        if not self.order_action(
            order_id,
            "cancel",
            "CANCELLED",
            {
                "reason": (
                    "Dedicated API verification cancellation."
                ),
            },
        ):
            return False

        after = self.get_inventory(
            "Inventory after order cancellation"
        )

        if after is None:
            return False

        self.add_result(
            module,
            "Cancellation releases reserved stock",
            after["reserved_quantity"]
            == before["reserved_quantity"],
        )

        self.add_result(
            module,
            "Cancellation restores available stock",
            after["available_quantity"]
            == before["available_quantity"],
        )

        self.add_result(
            module,
            "Cancellation preserves physical stock",
            after["stock_quantity"]
            == before["stock_quantity"],
        )

        order = self.get_order(order_id)

        if order is not None:

            self.add_result(
                module,
                "Cancellation reason recorded",
                bool(order.get("cancellation_reason")),
            )

            self.add_result(
                module,
                "Cancellation timestamp recorded",
                bool(order.get("cancelled_at")),
            )

        response = self.client.post(
            f"{API}/orders/{order_id}/confirm"
        )

        self.check_status(
            module,
            "Cancelled order cannot be confirmed",
            response,
            (400, 409),
        )

        return True

    def verify_order_validation(self):

        module = "Orders"

        payloads = [
            (
                "Empty order rejected",
                {},
                422,
            ),
            (
                "Empty order items rejected",
                {
                    **self.build_order_payload(),
                    "items": [],
                },
                422,
            ),
            (
                "Zero quantity rejected",
                self.build_order_payload(0),
                422,
            ),
            (
                "Negative quantity rejected",
                self.build_order_payload(-1),
                422,
            ),
            (
                "Nonexistent customer rejected",
                {
                    **self.build_order_payload(),
                    "customer_id": str(uuid4()),
                },
                404,
            ),
            (
                "Nonexistent product rejected",
                {
                    **self.build_order_payload(),
                    "items": [
                        {
                            "product_id": str(uuid4()),
                            "quantity": 1,
                        },
                    ],
                },
                404,
            ),
            (
                "Invalid shipping postal code rejected",
                {
                    **self.build_order_payload(),
                    "shipping_address": {
                        **self.build_order_payload()[
                            "shipping_address"
                        ],
                        "postal_code": "ABC123",
                    },
                },
                422,
            ),
        ]

        for test, payload, expected in payloads:

            response = self.post_order(payload)

            self.check_status(
                module,
                test,
                response,
                expected,
            )

        response = self.client.post(
            f"{API}/orders",
            json=self.build_order_payload(),
        )

        self.check_status(
            module,
            "Missing idempotency key rejected",
            response,
            422,
        )

        response = self.client.get(
            f"{API}/orders/{uuid4()}"
        )

        self.check_status(
            module,
            "Nonexistent order rejected",
            response,
            404,
        )

        response = self.client.get(
            f"{API}/orders/invalid-uuid"
        )

        self.check_status(
            module,
            "Invalid order UUID rejected",
            response,
            422,
        )

    def verify_order_list(self):

        module = "Orders"

        response = self.client.get(
            f"{API}/orders",
            params={
                "limit": 5,
                "offset": 0,
            },
        )

        if self.check_status(
            module,
            "List orders",
            response,
            200,
        ):

            data = response.json()

            self.add_result(
                module,
                "Order pagination structure",
                isinstance(data.get("items"), list)
                and len(data["items"]) <= 5
                and data.get("limit") == 5
                and data.get("offset") == 0
                and isinstance(data.get("total"), int),
            )

        response = self.client.get(
            f"{API}/orders",
            params={
                "limit": 0,
                "offset": 0,
            },
        )

        self.check_status(
            module,
            "Invalid order pagination limit rejected",
            response,
            422,
        )

        response = self.client.get(
            f"{API}/orders",
            params={
                "limit": 5,
                "offset": -1,
            },
        )

        self.check_status(
            module,
            "Invalid order pagination offset rejected",
            response,
            422,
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
            "verification": "Inventory and Order APIs",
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
            },
            "failed_checks": [
                result
                for result in self.results
                if result["status"] == "FAIL"
            ],
            "results": self.results,
        }

        filename = REPORT_DIR / (
            "inventory_order_verification_"
            f"{now.strftime('%Y%m%d_%H%M%S_%f')}.json"
        )

        filename.write_text(
            json.dumps(report, indent=4),
            encoding="utf-8",
        )

        print("\n" + "=" * 60)
        print("NOVACART INVENTORY AND ORDER VERIFICATION")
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

        print("\nCreated verification records:")

        print(f"Customer ID: {self.customer_id}")

        print(f"Product ID: {self.product_id}")

        print(f"Inventory ID: {self.inventory_id}")

        print(f"Order IDs: {self.order_ids}")

        print(f"\nReport saved to: {filename}")

        print("=" * 60)

        return (
            failed == 0
            and bool(self.results)
            and bool(self.inventory_id)
            and len(self.order_ids) == 2
        )

    def run(self):

        print("=" * 60)
        print("NOVACART INVENTORY AND ORDER VERIFIER")
        print("=" * 60)

        try:

            setup_complete = (
                self.authenticate()
                and self.create_test_customer()
                and self.create_test_product()
                and self.create_test_inventory()
            )

            if setup_complete:

                print("\n--- INVENTORY VERIFICATION ---")

                inventory_verified = self.verify_inventory()

                if inventory_verified:

                    print("\n--- ORDER LIFECYCLE ---")

                    lifecycle_verified = (
                        self.verify_order_lifecycle()
                    )

                    if lifecycle_verified:

                        print("\n--- ORDER CANCELLATION ---")

                        self.verify_order_cancellation()

                    print("\n--- ORDER VALIDATION ---")

                    self.verify_order_validation()

                    self.verify_order_list()

        except Exception as exc:

            self.add_result(
                "System",
                "Verification execution",
                False,
                details=(
                    f"{type(exc).__name__}: {str(exc)[:500]}"
                ),
            )

        finally:

            self.client.close()

        return self.save_report()


def main():

    parser = argparse.ArgumentParser(
        description="NovaCart Inventory and Order API Verification"
    )

    parser.add_argument(
        "--base-url",
        default=BASE_URL,
    )

    args = parser.parse_args()

    verifier = InventoryOrderVerifier(
        base_url=args.base_url,
    )

    success = verifier.run()

    raise SystemExit(0 if success else 1)


if __name__ == "__main__":
    main()