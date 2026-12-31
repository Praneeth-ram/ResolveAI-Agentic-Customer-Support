import argparse
import json
import random

from collections import Counter
from datetime import datetime, timedelta, timezone
from getpass import getpass
from pathlib import Path
from uuid import uuid4

from faker import Faker

from commerce.scripts.seed_client import (
    SeedAPIError,
    SeedClient,
)

from commerce.scripts.seed_config import (
    get_seed_settings,
)


settings = get_seed_settings()

fake = Faker("en_IN")

Faker.seed(settings.random_state)

rng = random.Random(settings.random_state)


API = "/api/v1"


PAYMENT_METHODS = [
    "UPI",
    "CREDIT_CARD",
    "DEBIT_CARD",
    "NET_BANKING",
    "WALLET",
]


PAYMENT_FAILURE_SCENARIOS = [
    "INSUFFICIENT_FUNDS",
    "BANK_SERVER_ERROR",
    "PAYMENT_DECLINED",
    "AUTHENTICATION_FAILED",
    "LIMIT_EXCEEDED",
]


COURIER_PROVIDERS = [
    "DELHIVERY",
    "BLUEDART",
    "DTDC",
    "EKART",
    "INDIA_POST",
    "NOVACART_EXPRESS",
]


LOCATIONS = [
    "Chennai",
    "Bengaluru",
    "Hyderabad",
    "Coimbatore",
    "Mumbai",
    "Pune",
    "Delhi",
    "Kochi",
    "Madurai",
    "Kolkata",
]


RETURN_REASONS = [
    (
        "DAMAGED_PRODUCT",
        "The product arrived with visible damage.",
    ),
    (
        "DEFECTIVE_PRODUCT",
        "The product is not functioning as expected.",
    ),
    (
        "WRONG_PRODUCT",
        "The delivered product differs from the order.",
    ),
    (
        "PRODUCT_NOT_AS_DESCRIBED",
        "The product does not match its description.",
    ),
    (
        "CHANGE_OF_MIND",
        "The customer no longer requires the product.",
    ),
]


ORDER_SCENARIOS = [
    "PENDING_ORDER",
    "PAYMENT_PENDING",
    "PAYMENT_FAILED",
    "PAYMENT_PROCESSING",
    "PAYMENT_RETRY_SUCCESS",
    "CONFIRMED_ORDER",
    "CANCELLED_ORDER",
    "SHIPMENT_PENDING",
    "PACKED",
    "SHIPPED",
    "IN_TRANSIT",
    "DELAYED_SHIPMENT",
    "OUT_FOR_DELIVERY",
    "DELIVERY_FAILED",
    "RETURNED_TO_ORIGIN",
    "DELIVERED",
    "RETURN_REQUESTED",
    "RETURN_APPROVED",
    "RETURN_REJECTED",
    "RETURN_PICKUP_SCHEDULED",
    "RETURN_PICKED_UP",
    "RETURN_RECEIVED",
    "RETURN_INSPECTION_FAILED",
    "REFUND_PENDING",
    "REFUND_PROCESSING",
    "REFUND_FAILED",
    "REFUND_TIMEOUT",
    "REFUND_SUCCESS",
    "REFUND_RETRY_SUCCESS",
]


SCENARIO_WEIGHTS = [
    3, 3, 4, 3, 4,
    4, 4, 3, 3, 4,
    6, 4, 5, 4, 2,
    20, 3, 2, 2, 2,
    2, 2, 2, 2, 2,
    2, 1, 5, 2,
]


class NovaCartSeeder:

    def __init__(
        self,
        api: SeedClient,
        customer_count: int,
        product_count: int,
        order_count: int,
    ):

        self.api = api

        self.customer_count = customer_count

        self.product_count = product_count

        self.order_count = order_count

        self.batch_id = uuid4().hex[:10]

        self.customers = []

        self.products = []

        self.statistics = Counter()

        self.scenarios = Counter()

        self.errors = []

        self.order_records = []

        self.report_directory = Path(
            "commerce/seeds/reports"
        )

        self.report_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

    def get_active_products(self):

        products = self.api.get_all(
            f"{API}/products"
        )

        self.products = [
            product
            for product in products
            if product.get(
                "product_status",
                product.get("status", "ACTIVE"),
            ) == "ACTIVE"
            and product.get("is_active", True)
        ][:self.product_count]

        if not self.products:

            raise SeedAPIError(
                "No active products found. "
                "Run the existing product seed script first."
            )

        self.statistics["available_products"] = len(
            self.products
        )

        print(
            f"Active products loaded: "
            f"{len(self.products)}"
        )

    def build_customer_payload(
    self,
    index: int,
    ) -> dict:
        return {
        "full_name": fake.name(),
        "email": (
            f"seed.{self.batch_id}.{index}"
            "@example.com"
        ),
        "phone": (
            "+919"
            + str(rng.randint(
                100000000,
                999999999,
            ))
        ),
    }

    def create_customers(self):

        print("\nCreating synthetic customers...")

        for index in range(
            1,
            self.customer_count + 1,
        ):

            payload = self.build_customer_payload(
                index
            )

            customer = self.api.post(
                f"{API}/customers",
                payload,
            )

            self.customers.append(customer)

            self.statistics["customers_created"] += 1

            print(
                f"Customer "
                f"{index}/{self.customer_count}: "
                f"{customer['id']}"
            )

    def build_order_payload(self) -> dict:

        customer = rng.choice(self.customers)

        selected_products = rng.sample(
            self.products,
            k=min(
                rng.randint(1, 3),
                len(self.products),
            ),
        )

        delivery_locations = [
            ("Chennai", "Tamil Nadu", "600001"),
            ("Coimbatore", "Tamil Nadu", "641001"),
            ("Madurai", "Tamil Nadu", "625001"),
            ("Bengaluru", "Karnataka", "560001"),
            ("Hyderabad", "Telangana", "500001"),
            ("Kochi", "Kerala", "682001"),
            ("Mumbai", "Maharashtra", "400001"),
            ("Pune", "Maharashtra", "411001"),
            ("Delhi", "Delhi", "110001"),
            ("Kolkata", "West Bengal", "700001"),
        ]

        city, state, postal_code = rng.choice(
            delivery_locations
        )

        return {
            "customer_id": customer["id"],
            "items": [
                {
                    "product_id": product["id"],
                    "quantity": rng.randint(1, 2),
                }
                for product in selected_products
            ],
            "shipping_address": {
                "recipient_name": customer["full_name"],
                "phone": customer["phone"],
                "address_line_1": (
                    f"{rng.randint(1, 250)}, "
                    f"{fake.street_name()}"
                ),
                "address_line_2": None,
                "city": city,
                "state": state,
                "postal_code": postal_code,
                "country": "India",
            },
        }

    def create_order(self):

        for _ in range(5):
            if not self.products:
                break

            payload = self.build_order_payload()

            try:
                order = self.api.post(
                    f"{API}/orders",
                    payload,
                    idempotent=True,
                )
                return order
            except SeedAPIError as exc:
                if "Status: 409" not in str(exc):
                    raise
                # Remove products from this failed order if they are out of stock
                msg = str(exc)
                self.products = [
                    p for p in self.products
                    if p["id"] not in msg
                ]

        raise SeedAPIError(
            "Unable to create order: no products with sufficient stock remaining."
        )

        self.statistics["orders_created"] += 1

        return order

    def get_order(
        self,
        order_id: str,
    ):

        return self.api.get(
            f"{API}/orders/{order_id}"
        )

    
    def confirm_order(
        self,
        order_id: str,
    ):

        order = self.get_order(order_id)

        if order["status"] == "CONFIRMED":

            return order

        return self.api.post(
            f"{API}/orders/{order_id}/confirm"
        )

    def cancel_order(
        self,
        order_id: str,
    ):

        order = self.get_order(order_id)

        if order["status"] == "CANCELLED":

            return order

        return self.api.post(
            f"{API}/orders/{order_id}/cancel",
            {
                "reason": (
                    "Customer requested order cancellation."
                ),
            },
        )

    def create_payment(
        self,
        order_id: str,
    ):

        payment = self.api.post(
            f"{API}/payments",
            {
                "order_id": order_id,
                "payment_method": rng.choice(
                    PAYMENT_METHODS
                ),
            },
            idempotent=True,
        )

        self.statistics["payments_created"] += 1

        return payment

    def process_payment(
        self,
        payment_id: str,
    ):

        return self.api.post(
            f"{API}/payments/{payment_id}/process"
        )

    def simulate_payment(
        self,
        payment_id: str,
        scenario: str,
    ):

        payment = self.api.post(
            f"{API}/payments/{payment_id}/simulate",
            {
                "scenario": scenario,
            },
        )

        self.statistics[
            f"payment_{payment['payment_status'].lower()}"
        ] += 1

        return payment

    def retry_payment(
        self,
        payment_id: str,
        payment_method: str,
    ):

        payment = self.api.post(
            f"{API}/payments/{payment_id}/retry",
            {
                "payment_method": payment_method,
            },
            idempotent=True,
        )

        self.statistics["payments_created"] += 1

        self.statistics["payment_retries"] += 1

        return payment

    def complete_payment(
        self,
        order_id: str,
        retry: bool = False,
    ):

        payment = self.create_payment(
            order_id
        )

        self.process_payment(
            payment["id"]
        )

        if retry:

            payment = self.simulate_payment(
                payment["id"],
                rng.choice(
                    PAYMENT_FAILURE_SCENARIOS
                ),
            )

            payment = self.retry_payment(
                payment["id"],
                payment["payment_method"],
            )

            self.process_payment(
                payment["id"]
            )

        payment = self.simulate_payment(
            payment["id"],
            "SUCCESS",
        )

        self.confirm_order(
            order_id
        )

        return payment

    def create_shipment(
        self,
        order_id: str,
    ):

        estimated_delivery_date = (
            datetime.now(timezone.utc)
            + timedelta(
                days=rng.randint(3, 7)
            )
        ).date()

        shipment = self.api.post(
            f"{API}/shipments",
            {
                "order_id": order_id,
                "courier_provider": rng.choice(
                    COURIER_PROVIDERS
                ),
                "estimated_delivery_date": (
                    estimated_delivery_date.isoformat()
                ),
                "current_location": "Chennai Warehouse",
            },
        )

        self.statistics["shipments_created"] += 1

        return shipment

    def update_shipment_status(
        self,
        shipment_id: str,
        shipment_status: str,
        remarks: str | None = None,
    ):

        payload = {
            "shipment_status": shipment_status,
            "location": rng.choice(LOCATIONS),
        }

        if remarks is not None:

            payload["remarks"] = remarks

        return self.api.patch(
            f"{API}/shipments/{shipment_id}/status",
            payload,
        )

    def advance_shipment(
        self,
        shipment: dict,
        target_status: str,
    ):

        shipment_id = shipment["id"]

        transitions = [
            "PENDING",
            "PACKED",
            "SHIPPED",
            "IN_TRANSIT",
            "OUT_FOR_DELIVERY",
            "DELIVERED",
        ]

        if target_status == "DELIVERY_FAILED":

            transitions = [
                "PENDING",
                "PACKED",
                "SHIPPED",
                "IN_TRANSIT",
                "OUT_FOR_DELIVERY",
                "DELIVERY_FAILED",
            ]

        elif target_status == "RETURNED_TO_ORIGIN":

            transitions = [
                "PENDING",
                "PACKED",
                "SHIPPED",
                "IN_TRANSIT",
                "OUT_FOR_DELIVERY",
                "DELIVERY_FAILED",
                "RETURNED_TO_ORIGIN",
            ]

        remarks = {
            "PACKED": "Order packed at warehouse.",
            "SHIPPED": "Order handed over to courier.",
            "IN_TRANSIT": "Shipment moving between hubs.",
            "OUT_FOR_DELIVERY": "Courier assigned for delivery.",
            "DELIVERED": "Order delivered successfully.",
            "DELIVERY_FAILED": "Customer unavailable.",
            "RETURNED_TO_ORIGIN": "Delivery attempts exhausted.",
        }

        if shipment["shipment_status"] == target_status:

            return shipment

        current_index = transitions.index(
            shipment["shipment_status"]
        )

        target_index = transitions.index(
            target_status
        )

        for next_status in transitions[
            current_index + 1:target_index + 1
        ]:

            shipment = self.update_shipment_status(
                shipment_id,
                next_status,
                remarks.get(next_status),
            )

        return shipment

    def create_delayed_shipment(
        self,
        shipment: dict,
    ):

        shipment = self.advance_shipment(
            shipment,
            "IN_TRANSIT",
        )

        revised_date = (
            datetime.now(timezone.utc)
            + timedelta(days=12)
        ).date()

        return self.api.patch(
            f"{API}/shipments/"
            f"{shipment['id']}/delivery-estimate",
            {
                "estimated_delivery_date": (
                    revised_date.isoformat()
                ),
                "remarks": (
                    "Delivery estimate extended due "
                    "to logistics disruption."
                ),
            },
        )

    def create_return(
        self,
        order_id: str,
    ):

        reason, description = rng.choice(
            RETURN_REASONS
        )

        return_request = self.api.post(
            f"{API}/returns",
            {
                "order_id": order_id,
                "return_reason": reason,
                "description": description,
            },
        )

        self.statistics["returns_created"] += 1

        return return_request

    def update_return_status(
        self,
        return_id: str,
        return_status: str,
    ):

        remarks = {
            "APPROVED": "Return request approved.",
            "REJECTED": "Return conditions not satisfied.",
            "PICKUP_SCHEDULED": "Pickup arranged.",
            "PICKED_UP": "Product collected from customer.",
            "RECEIVED": "Returned product received.",
            "INSPECTION_PASSED": "Product passed inspection.",
            "INSPECTION_FAILED": "Product failed inspection.",
        }

        payload = {
            "return_status": return_status,
            "remarks": remarks.get(
                return_status,
                "Synthetic return status update.",
            ),
        }

        if return_status == "PICKUP_SCHEDULED":

            pickup_time = (
                datetime.now(timezone.utc)
                + timedelta(days=1)
            )

            payload["pickup_scheduled_at"] = (
                pickup_time.isoformat()
            )

        return self.api.patch(
            f"{API}/returns/{return_id}/status",
            payload,
        )

    def advance_return(
        self,
        return_request: dict,
        target_status: str,
    ):

        return_id = return_request["id"]

        if target_status == "REQUESTED":

            return return_request

        if target_status == "REJECTED":

            return self.update_return_status(
                return_id,
                "REJECTED",
            )

        transitions = [
            "APPROVED",
            "PICKUP_SCHEDULED",
            "PICKED_UP",
            "RECEIVED",
        ]

        if target_status == "INSPECTION_FAILED":

            transitions.append(
                "INSPECTION_FAILED"
            )

        else:

            transitions.append(
                "INSPECTION_PASSED"
            )

        for next_status in transitions:

            return_request = self.update_return_status(
                return_id,
                next_status,
            )

            if next_status == target_status:

                break

        return return_request

    def create_refund(
        self,
        return_id: str,
    ):

        refund = self.api.post(
            f"{API}/refunds",
            {
                "return_request_id": return_id,
            },
            idempotent=True,
        )

        self.statistics["refunds_created"] += 1

        return refund

    def process_refund(
        self,
        refund_id: str,
    ):

        return self.api.post(
            f"{API}/refunds/{refund_id}/process"
        )

    def simulate_refund(
        self,
        refund_id: str,
        scenario: str,
    ):

        refund = self.api.post(
            f"{API}/refunds/{refund_id}/simulate",
            {
                "scenario": scenario,
            },
        )

        self.statistics[
            f"refund_{refund['refund_status'].lower()}"
        ] += 1

        return refund

    def retry_refund(
        self,
        refund_id: str,
    ):

        refund = self.api.post(
            f"{API}/refunds/{refund_id}/retry",
            idempotent=True,
        )

        self.statistics["refunds_created"] += 1

        self.statistics["refund_retries"] += 1

        return refund

    def execute_scenario(
        self,
        order: dict,
        scenario: str,
    ):

        order_id = order["id"]

        if scenario == "PENDING_ORDER":

            return

        if scenario == "CANCELLED_ORDER":

            self.cancel_order(
                order_id
            )

            return

        if scenario == "PAYMENT_PENDING":

            self.create_payment(
                order_id
            )

            return

        if scenario == "PAYMENT_FAILED":

            payment = self.create_payment(
                order_id
            )

            self.process_payment(
                payment["id"]
            )

            self.simulate_payment(
                payment["id"],
                rng.choice(
                    PAYMENT_FAILURE_SCENARIOS
                ),
            )

            return

        if scenario == "PAYMENT_PROCESSING":

            payment = self.create_payment(
                order_id
            )

            self.process_payment(
                payment["id"]
            )

            self.simulate_payment(
                payment["id"],
                "TRANSACTION_TIMEOUT",
            )

            return

        self.complete_payment(
            order_id,
            retry=(
                scenario == "PAYMENT_RETRY_SUCCESS"
            ),
        )

        if scenario in {
            "CONFIRMED_ORDER",
            "PAYMENT_RETRY_SUCCESS",
        }:

            return

        shipment = self.create_shipment(
            order_id
        )

        shipment_scenarios = {
            "SHIPMENT_PENDING": "PENDING",
            "PACKED": "PACKED",
            "SHIPPED": "SHIPPED",
            "IN_TRANSIT": "IN_TRANSIT",
            "OUT_FOR_DELIVERY": "OUT_FOR_DELIVERY",
            "DELIVERY_FAILED": "DELIVERY_FAILED",
            "RETURNED_TO_ORIGIN": "RETURNED_TO_ORIGIN",
            "DELIVERED": "DELIVERED",
        }

        if scenario == "DELAYED_SHIPMENT":

            self.create_delayed_shipment(
                shipment
            )

            return

        if scenario in shipment_scenarios:

            self.advance_shipment(
                shipment,
                shipment_scenarios[scenario],
            )

            return

        self.advance_shipment(
            shipment,
            "DELIVERED",
        )

        return_request = self.create_return(
            order_id
        )

        return_scenarios = {
            "RETURN_REQUESTED": "REQUESTED",
            "RETURN_APPROVED": "APPROVED",
            "RETURN_REJECTED": "REJECTED",
            "RETURN_PICKUP_SCHEDULED": "PICKUP_SCHEDULED",
            "RETURN_PICKED_UP": "PICKED_UP",
            "RETURN_RECEIVED": "RECEIVED",
            "RETURN_INSPECTION_FAILED": "INSPECTION_FAILED",
        }

        if scenario in return_scenarios:

            self.advance_return(
                return_request,
                return_scenarios[scenario],
            )

            return

        return_request = self.advance_return(
            return_request,
            "INSPECTION_PASSED",
        )

        refund = self.create_refund(
            return_request["id"]
        )

        if scenario == "REFUND_PENDING":

            return

        self.process_refund(
            refund["id"]
        )

        if scenario == "REFUND_PROCESSING":

            return

        if scenario == "REFUND_FAILED":

            self.simulate_refund(
                refund["id"],
                "BANK_SERVER_ERROR",
            )

            return

        if scenario == "REFUND_TIMEOUT":

            self.simulate_refund(
                refund["id"],
                "TRANSACTION_TIMEOUT",
            )

            return

        if scenario == "REFUND_RETRY_SUCCESS":

            refund = self.simulate_refund(
                refund["id"],
                "BANK_SERVER_ERROR",
            )

            refund = self.retry_refund(
                refund["id"]
            )

            self.process_refund(
                refund["id"]
            )

        self.simulate_refund(
            refund["id"],
            "SUCCESS",
        )

    def build_scenario_plan(self):

        scenarios = ORDER_SCENARIOS.copy()

        rng.shuffle(scenarios)

        if self.order_count <= len(scenarios):

            return scenarios[:self.order_count]

        additional_scenarios = rng.choices(
            ORDER_SCENARIOS,
            weights=SCENARIO_WEIGHTS,
            k=self.order_count - len(scenarios),
        )

        scenarios.extend(
            additional_scenarios
        )

        rng.shuffle(scenarios)

        return scenarios

    def create_orders(self):

        print("\nCreating synthetic orders...")

        scenario_plan = self.build_scenario_plan()

        for index, scenario in enumerate(
            scenario_plan,
            start=1,
        ):

            order = None

            try:

                order = self.create_order()

                self.execute_scenario(
                    order,
                    scenario,
                )

                self.scenarios[scenario] += 1

                self.statistics[
                    "completed_scenarios"
                ] += 1

                self.order_records.append(
                    {
                        "order_id": order["id"],
                        "scenario": scenario,
                        "result": "SUCCESS",
                    }
                )

                print(
                    f"[{index}/{self.order_count}] "
                    f"{scenario}: SUCCESS"
                )

            except SeedAPIError as exc:

                error = {
                    "index": index,
                    "order_id": (
                        order["id"]
                        if order is not None
                        else None
                    ),
                    "scenario": scenario,
                    "error": str(exc),
                }

                self.errors.append(error)

                self.statistics[
                    "failed_scenarios"
                ] += 1

                self.order_records.append(
                    {
                        **error,
                        "result": "FAILED",
                    }
                )

                print(
                    f"[{index}/{self.order_count}] "
                    f"{scenario}: FAILED"
                )

                print(str(exc))

                self.save_report()

                # Stop on the first failed scenario
                # to prevent additional partial records.
                raise

            self.save_report()

    def save_report(self):

        report = {
            "batch_id": self.batch_id,
            "generated_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "configuration": {
                "customers": self.customer_count,
                "products": self.product_count,
                "orders": self.order_count,
                "random_state": settings.random_state,
            },
            "statistics": dict(self.statistics),
            "scenario_distribution": dict(
                self.scenarios
            ),
            "customers": [
                customer["id"]
                for customer in self.customers
            ],
            "products": [
                product["id"]
                for product in self.products
            ],
            "orders": self.order_records,
            "errors": self.errors,
        }

        report_path = (
            self.report_directory
            / f"seed_report_{self.batch_id}.json"
        )

        report_path.write_text(
            json.dumps(
                report,
                indent=4,
                default=str,
            ),
            encoding="utf-8",
        )

        return report_path

    def print_summary(self):

        print("\n" + "=" * 60)

        print("NOVACART SYNTHETIC DATA SUMMARY")

        print("=" * 60)

        for name, count in self.statistics.items():

            print(
                f"{name.replace('_', ' ').title():35}"
                f"{count}"
            )

        print("\nScenario distribution:")

        for scenario, count in sorted(
            self.scenarios.items()
        ):

            print(
                f"{scenario:35}{count}"
            )

        report_path = self.save_report()

        print(
            f"\nReport saved to: {report_path}"
        )

        print("=" * 60)

    def run(self):

        print("=" * 60)

        print("NOVACART SYNTHETIC DATA GENERATOR")

        print("=" * 60)

        print(f"Batch ID: {self.batch_id}")

        print(f"Customers: {self.customer_count}")

        print(f"Orders: {self.order_count}")

        try:

            self.get_active_products()

            self.create_customers()

            self.create_orders()

        finally:

            self.print_summary()


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Generate synthetic NovaCart commerce data."
        )
    )

    parser.add_argument(
        "--customers",
        type=int,
        default=settings.customers,
    )

    parser.add_argument(
        "--products",
        type=int,
        default=settings.products,
    )

    parser.add_argument(
        "--orders",
        type=int,
        default=settings.orders,
    )

    args = parser.parse_args()

    if not (
        1 <= args.customers <= 1000
        and 1 <= args.products <= 1000
        and 1 <= args.orders <= 5000
    ):

        parser.error(
            "Invalid record counts."
        )

    password = getpass(
        "NovaCart administrator password: "
    )

    try:

        with SeedClient(
            base_url=settings.base_url,
            email=settings.admin_email,
            password=password,
        ) as api:

            current_user = api.get(
                f"{API}/auth/me"
            )

            if current_user["role"] != "ADMIN":

                raise SeedAPIError(
                    "Administrator access is required."
                )

            seeder = NovaCartSeeder(
                api=api,
                customer_count=args.customers,
                product_count=args.products,
                order_count=args.orders,
            )

            seeder.run()

    except SeedAPIError as exc:

        raise SystemExit(
            f"\nSeeding stopped: {exc}"
        )


if __name__ == "__main__":

    main()