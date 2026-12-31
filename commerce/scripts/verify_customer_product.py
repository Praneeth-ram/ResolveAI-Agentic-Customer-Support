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


class CustomerProductVerifier:

    def __init__(self, base_url: str):

        self.base_url = base_url.rstrip("/")

        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=30.0,
        )

        self.results = []

        self.batch_id = uuid4().hex[:10]

        self.customer_id = None

        self.product_id = None

        self.customer_payload = {
            "full_name": f"Verification Customer {self.batch_id}",
            "email": f"verify.{self.batch_id}@example.com",
            "phone": "+919" + str(
                uuid4().int % 900000000 + 100000000
            ),
        }

        self.product_payload = {
            "product_code": f"VERIFY-{self.batch_id.upper()}",
            "name": f"Verification Product {self.batch_id}",
            "description": "Dedicated NovaCart API verification product.",
            "category": f"Verification-{self.batch_id}",
            "price": "1499.00",
            "currency": "INR",
        }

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
            module=module,
            test=test,
            passed=passed,
            details=details,
        )

    @staticmethod
    def valid_uuid(value):

        try:
            UUID(str(value))
            return True

        except (ValueError, TypeError):
            return False

    def authenticate(self):

        print("\n--- ADMIN AUTHENTICATION ---")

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
            "Authentication",
            "Admin login",
            response,
            200,
        ):
            return False

        token = response.json().get("access_token")

        if not self.add_result(
            "Authentication",
            "Access token available",
            isinstance(token, str) and bool(token),
        ):
            return False

        self.client.headers.update({
            "Authorization": f"Bearer {token}"
        })

        response = self.client.get(
            f"{API}/auth/me"
        )

        if not self.check_status(
            "Authentication",
            "Authenticated profile",
            response,
            200,
        ):
            return False

        return self.add_result(
            "Authentication",
            "Administrator role verified",
            response.json().get("role") == "ADMIN",
        )

    def verify_pagination(
        self,
        module: str,
        path: str,
    ):

        pages = []

        for offset in (0, 2):

            response = self.client.get(
                path,
                params={
                    "limit": 2,
                    "offset": offset,
                },
            )

            if not self.check_status(
                module,
                f"Pagination offset={offset}",
                response,
                200,
            ):
                continue

            data = response.json()

            items = data.get("items", [])

            self.add_result(
                module,
                f"Pagination limit respected: offset={offset}",
                isinstance(items, list)
                and len(items) <= 2,
            )

            self.add_result(
                module,
                f"Pagination metadata: offset={offset}",
                data.get("limit") == 2
                and data.get("offset") == offset
                and isinstance(data.get("total"), int)
                and data["total"] >= offset + len(items),
            )

            pages.append({
                item["id"]
                for item in items
            })

        self.add_result(
            module,
            "Pagination pages do not overlap",
            len(pages) == 2
            and bool(pages[0])
            and bool(pages[1])
            and pages[0].isdisjoint(pages[1]),
        )

        response = self.client.get(
            path,
            params={
                "limit": 0,
                "offset": 0,
            },
        )

        self.check_status(
            module,
            "Invalid pagination limit rejected",
            response,
            422,
        )

        response = self.client.get(
            path,
            params={
                "limit": 10,
                "offset": -1,
            },
        )

        self.check_status(
            module,
            "Negative pagination offset rejected",
            response,
            422,
        )

    def verify_customer_creation(self):

        module = "Customers"

        response = self.client.post(
            f"{API}/customers",
            json=self.customer_payload,
        )

        if not self.check_status(
            module,
            "Create customer",
            response,
            201,
        ):
            return False

        data = response.json()

        self.customer_id = data.get("id")

        self.add_result(
            module,
            "Customer UUID generated",
            self.valid_uuid(self.customer_id),
        )

        self.add_result(
            module,
            "Customer code generated",
            bool(data.get("customer_code")),
        )

        self.add_result(
            module,
            "Customer full name consistency",
            data.get("full_name")
            == self.customer_payload["full_name"],
        )

        self.add_result(
            module,
            "Customer email consistency",
            data.get("email")
            == self.customer_payload["email"],
        )

        self.add_result(
            module,
            "Customer phone consistency",
            data.get("phone")
            == self.customer_payload["phone"],
        )

        self.add_result(
            module,
            "Default customer account status",
            data.get("account_status") == "active",
        )

        self.add_result(
            module,
            "Customer timestamps available",
            bool(data.get("created_at"))
            and bool(data.get("updated_at")),
        )

        return self.valid_uuid(self.customer_id)

    def verify_customer_retrieval(self):

        module = "Customers"

        response = self.client.get(
            f"{API}/customers/{self.customer_id}"
        )

        if self.check_status(
            module,
            "Retrieve customer by ID",
            response,
            200,
        ):

            data = response.json()

            self.add_result(
                module,
                "Retrieved customer ID matches",
                data.get("id") == self.customer_id,
            )

            self.add_result(
                module,
                "Retrieved customer data matches",
                all(
                    data.get(field) == value
                    for field, value
                    in self.customer_payload.items()
                ),
            )

        response = self.client.get(
            f"{API}/customers/{uuid4()}"
        )

        self.check_status(
            module,
            "Nonexistent customer rejected",
            response,
            404,
        )

        response = self.client.get(
            f"{API}/customers/invalid-uuid"
        )

        self.check_status(
            module,
            "Invalid customer UUID rejected",
            response,
            422,
        )

    def verify_customer_validation(self):

        module = "Customers"

        response = self.client.post(
            f"{API}/customers",
            json={
                **self.customer_payload,
                "full_name": "Duplicate Email Customer",
                "phone": None,
            },
        )

        self.check_status(
            module,
            "Duplicate customer email rejected",
            response,
            409,
        )

        payloads = [
            (
                "Invalid email rejected",
                {
                    **self.customer_payload,
                    "email": "invalid-email",
                },
            ),
            (
                "Invalid phone rejected",
                {
                    **self.customer_payload,
                    "email": f"phone.{self.batch_id}@example.com",
                    "phone": "invalid-phone",
                },
            ),
            (
                "Invalid customer name rejected",
                {
                    **self.customer_payload,
                    "email": f"name.{self.batch_id}@example.com",
                    "full_name": "A",
                },
            ),
            (
                "Missing required customer fields rejected",
                {},
            ),
        ]

        for test, payload in payloads:

            response = self.client.post(
                f"{API}/customers",
                json=payload,
            )

            self.check_status(
                module,
                test,
                response,
                422,
            )

    def verify_customer_list(self):

        module = "Customers"

        response = self.client.get(
            f"{API}/customers",
            params={
                "limit": 10,
                "offset": 0,
            },
        )

        if self.check_status(
            module,
            "List customers",
            response,
            200,
        ):

            data = response.json()

            self.add_result(
                module,
                "Customer list response structure",
                isinstance(data.get("items"), list)
                and isinstance(data.get("total"), int)
                and data.get("limit") == 10
                and data.get("offset") == 0,
            )

        self.verify_pagination(
            module,
            f"{API}/customers",
        )

    def verify_product_creation(self):

        module = "Products"

        response = self.client.post(
            f"{API}/products",
            json=self.product_payload,
        )

        if not self.check_status(
            module,
            "Create product",
            response,
            201,
        ):
            return False

        data = response.json()

        self.product_id = data.get("id")

        self.add_result(
            module,
            "Product UUID generated",
            self.valid_uuid(self.product_id),
        )

        for field in (
            "product_code",
            "name",
            "description",
            "category",
            "currency",
        ):

            self.add_result(
                module,
                f"Product {field} consistency",
                data.get(field)
                == self.product_payload[field],
            )

        self.add_result(
            module,
            "Product price consistency",
            Decimal(str(data["price"]))
            == Decimal(self.product_payload["price"]),
        )

        self.add_result(
            module,
            "Default product status",
            data.get("status") == "ACTIVE",
        )

        self.add_result(
            module,
            "Product timestamps available",
            bool(data.get("created_at"))
            and bool(data.get("updated_at")),
        )

        return self.valid_uuid(self.product_id)

    def verify_product_retrieval(self):

        module = "Products"

        response = self.client.get(
            f"{API}/products/{self.product_id}"
        )

        if self.check_status(
            module,
            "Retrieve product by ID",
            response,
            200,
        ):

            data = response.json()

            self.add_result(
                module,
                "Retrieved product ID matches",
                data.get("id") == self.product_id,
            )

            self.add_result(
                module,
                "Retrieved product code matches",
                data.get("product_code")
                == self.product_payload["product_code"],
            )

            self.add_result(
                module,
                "Retrieved product price matches",
                Decimal(str(data["price"]))
                == Decimal(self.product_payload["price"]),
            )

        response = self.client.get(
            f"{API}/products/{uuid4()}"
        )

        self.check_status(
            module,
            "Nonexistent product rejected",
            response,
            404,
        )

        response = self.client.get(
            f"{API}/products/invalid-uuid"
        )

        self.check_status(
            module,
            "Invalid product UUID rejected",
            response,
            422,
        )

    def verify_product_validation(self):

        module = "Products"

        response = self.client.post(
            f"{API}/products",
            json={
                **self.product_payload,
                "name": "Duplicate Product Code",
            },
        )

        self.check_status(
            module,
            "Duplicate product code rejected",
            response,
            409,
        )

        payloads = [
            (
                "Negative product price rejected",
                {
                    **self.product_payload,
                    "product_code": f"NEG-{self.batch_id.upper()}",
                    "price": "-100.00",
                },
            ),
            (
                "Invalid product name rejected",
                {
                    **self.product_payload,
                    "product_code": f"NAM-{self.batch_id.upper()}",
                    "name": "A",
                },
            ),
            (
                "Invalid product category rejected",
                {
                    **self.product_payload,
                    "product_code": f"CAT-{self.batch_id.upper()}",
                    "category": "A",
                },
            ),
            (
                "Missing required product fields rejected",
                {},
            ),
        ]

        for test, payload in payloads:

            response = self.client.post(
                f"{API}/products",
                json=payload,
            )

            self.check_status(
                module,
                test,
                response,
                422,
            )

    def verify_product_list(self):

        module = "Products"

        response = self.client.get(
            f"{API}/products",
            params={
                "limit": 10,
                "offset": 0,
            },
        )

        if self.check_status(
            module,
            "List products",
            response,
            200,
        ):

            data = response.json()

            self.add_result(
                module,
                "Product list response structure",
                isinstance(data.get("items"), list)
                and isinstance(data.get("total"), int)
                and data.get("limit") == 10
                and data.get("offset") == 0,
            )

        self.verify_pagination(
            module,
            f"{API}/products",
        )

    def verify_product_filters(self):

        module = "Products"

        filters = [
            (
                "Category filter",
                {
                    "category": self.product_payload["category"],
                },
                lambda item: (
                    item.get("category")
                    == self.product_payload["category"]
                ),
                True,
            ),
            (
                "Product search",
                {
                    "search": self.product_payload["product_code"],
                },
                lambda item: (
                    self.product_payload["product_code"].lower()
                    in (
                        str(item.get("product_code", ""))
                        + " "
                        + str(item.get("name", ""))
                    ).lower()
                ),
                True,
            ),
            (
                "Active product filter",
                {
                    "status": "ACTIVE",
                },
                lambda item: (
                    item.get("status") == "ACTIVE"
                ),
                False,
            ),
            (
                "Product price range filter",
                {
                    "min_price": "1400.00",
                    "max_price": "1500.00",
                },
                lambda item: (
                    Decimal("1400.00")
                    <= Decimal(str(item["price"]))
                    <= Decimal("1500.00")
                ),
                False,
            ),
        ]

        for test, params, predicate, require_created in filters:

            response = self.client.get(
                f"{API}/products",
                params={
                    **params,
                    "limit": 100,
                    "offset": 0,
                },
            )

            if not self.check_status(
                module,
                test,
                response,
                200,
            ):
                continue

            items = response.json().get("items", [])

            self.add_result(
                module,
                f"{test}: returned records match",
                bool(items)
                and all(predicate(item) for item in items),
            )

            if require_created:

                self.add_result(
                    module,
                    f"{test}: created product found",
                    any(
                        item.get("id") == self.product_id
                        for item in items
                    ),
                )

        response = self.client.get(
            f"{API}/products",
            params={
                "category": f"MISSING-{uuid4().hex}",
                "limit": 10,
                "offset": 0,
            },
        )

        if self.check_status(
            module,
            "Nonexistent category filter",
            response,
            200,
        ):

            data = response.json()

            self.add_result(
                module,
                "Empty filter result handled correctly",
                data.get("items") == []
                and data.get("total") == 0,
            )

    def verify_customers(self):

        print("\n--- CUSTOMER API VERIFICATION ---")

        created = self.verify_customer_creation()

        if created:

            self.verify_customer_retrieval()

            self.verify_customer_validation()

        self.verify_customer_list()

    def verify_products(self):

        print("\n--- PRODUCT API VERIFICATION ---")

        created = self.verify_product_creation()

        if created:

            self.verify_product_retrieval()

            self.verify_product_validation()

            self.verify_product_filters()

        self.verify_product_list()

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
            "verification": "Customer and Product APIs",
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
            },
            "failed_checks": [
                result
                for result in self.results
                if result["status"] == "FAIL"
            ],
            "results": self.results,
        }

        filename = REPORT_DIR / (
            f"customer_product_verification_"
            f"{now.strftime('%Y%m%d_%H%M%S_%f')}.json"
        )

        filename.write_text(
            json.dumps(report, indent=4),
            encoding="utf-8",
        )

        print("\n" + "=" * 60)
        print("NOVACART CUSTOMER AND PRODUCT VERIFICATION")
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

        print(f"\nReport saved to: {filename}")

        print("=" * 60)

        return (
            failed == 0
            and bool(self.results)
            and bool(self.customer_id)
            and bool(self.product_id)
        )

    def run(self):

        print("=" * 60)
        print("NOVACART CUSTOMER AND PRODUCT VERIFIER")
        print("=" * 60)

        try:

            if self.authenticate():

                self.verify_customers()

                self.verify_products()

        except Exception as exc:

            self.add_result(
                "System",
                "Verification execution",
                False,
                details=type(exc).__name__,
            )

        finally:

            self.client.close()

        return self.save_report()


def main():

    parser = argparse.ArgumentParser(
        description="NovaCart Customer and Product API Verification"
    )

    parser.add_argument(
        "--base-url",
        default=BASE_URL,
    )

    args = parser.parse_args()

    verifier = CustomerProductVerifier(
        base_url=args.base_url,
    )

    success = verifier.run()

    raise SystemExit(0 if success else 1)


if __name__ == "__main__":
    main()