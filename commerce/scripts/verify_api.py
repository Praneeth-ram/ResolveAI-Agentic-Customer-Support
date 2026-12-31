import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import httpx


BASE_URL = "http://127.0.0.1:8001"

REPORT_DIR = Path("commerce/verification/reports")

HTTP_METHODS = {
    "get",
    "post",
    "put",
    "patch",
    "delete",
    "head",
    "options",
}


EXPECTED_ENDPOINTS = {
    "Authentication": [
        ("POST", "/api/v1/auth/login"),
        ("GET", "/api/v1/auth/me"),
        ("POST", "/api/v1/auth/logout"),
        ("POST", "/api/v1/auth/change-password"),
        ("POST", "/api/v1/auth/users"),
        ("GET", "/api/v1/auth/users"),
    ],

    "Customers": [
        ("POST", "/api/v1/customers"),
        ("GET", "/api/v1/customers"),
    ],

    "Products": [
        ("POST", "/api/v1/products"),
        ("GET", "/api/v1/products"),
    ],

    "Inventory": [
        ("POST", "/api/v1/inventory"),
        ("GET", "/api/v1/inventory"),
        ("POST", "/api/v1/inventory/{inventory_id}/restock"),
    ],

    "Orders": [
        ("POST", "/api/v1/orders"),
        ("GET", "/api/v1/orders"),
        ("GET", "/api/v1/orders/{order_id}"),
        ("POST", "/api/v1/orders/{order_id}/confirm"),
        ("POST", "/api/v1/orders/{order_id}/process"),
        ("POST", "/api/v1/orders/{order_id}/ship"),
        ("POST", "/api/v1/orders/{order_id}/deliver"),
        ("POST", "/api/v1/orders/{order_id}/cancel"),
    ],

    "Payments": [
        ("POST", "/api/v1/payments"),
        ("GET", "/api/v1/payments"),
        ("GET", "/api/v1/payments/order/{order_id}"),
        ("GET", "/api/v1/payments/{payment_id}"),
        ("POST", "/api/v1/payments/{payment_id}/process"),
        ("POST", "/api/v1/payments/{payment_id}/simulate"),
        ("POST", "/api/v1/payments/{payment_id}/retry"),
        ("POST", "/api/v1/payments/{payment_id}/cancel"),
        ("GET", "/api/v1/payments/{payment_id}/history"),
    ],

    "Shipments": [
        ("POST", "/api/v1/shipments"),
        ("GET", "/api/v1/shipments"),
        ("GET", "/api/v1/shipments/order/{order_id}"),
        ("GET", "/api/v1/shipments/track/{tracking_number}"),
        ("GET", "/api/v1/shipments/{shipment_id}"),
        ("PATCH", "/api/v1/shipments/{shipment_id}/status"),
        ("PATCH", "/api/v1/shipments/{shipment_id}/location"),
        (
            "PATCH",
            "/api/v1/shipments/{shipment_id}/delivery-estimate",
        ),
        ("GET", "/api/v1/shipments/{shipment_id}/history"),
    ],

    "Returns": [
        ("POST", "/api/v1/returns"),
        ("GET", "/api/v1/returns"),
        ("GET", "/api/v1/returns/eligibility/{order_id}"),
        ("GET", "/api/v1/returns/order/{order_id}"),
        ("GET", "/api/v1/returns/{return_id}"),
        ("PATCH", "/api/v1/returns/{return_id}/status"),
    ],

    "Refunds": [
        ("POST", "/api/v1/refunds"),
        ("GET", "/api/v1/refunds"),
        ("GET", "/api/v1/refunds/{refund_id}"),
        ("GET", "/api/v1/refunds/return/{return_id}"),
        ("GET", "/api/v1/refunds/order/{order_id}"),
        ("POST", "/api/v1/refunds/{refund_id}/process"),
        ("POST", "/api/v1/refunds/{refund_id}/simulate"),
        ("POST", "/api/v1/refunds/{refund_id}/retry"),
        ("POST", "/api/v1/refunds/{refund_id}/cancel"),
    ],

    "Business Operations": [
        ("GET", "/api/v1/business/orders/{order_id}/summary"),
        ("GET", "/api/v1/business/orders/{order_id}/tracking"),
        (
            "GET",
            "/api/v1/business/orders/{order_id}/payment-verification",
        ),
        (
            "GET",
            "/api/v1/business/orders/{order_id}/refund-tracking",
        ),
        (
            "GET",
            "/api/v1/business/orders/{order_id}/cancellation-eligibility",
        ),
        (
            "GET",
            "/api/v1/business/orders/{order_id}/return-eligibility",
        ),
        (
            "GET",
            "/api/v1/business/customers/{customer_id}/orders",
        ),
    ],
}


class APIVerifier:

    def __init__(self, base_url: str):

        self.base_url = base_url.rstrip("/")

        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=30.0,
        )

        self.results = []

        self.openapi = {}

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

    def verify_server(self):

        try:

            response = self.client.get("/openapi.json")

            self.add_result(
                module="API Health",
                test="Server availability",
                passed=response.status_code == 200,
                details=f"HTTP {response.status_code}",
            )

            if response.status_code != 200:
                return False

            self.openapi = response.json()

            valid = (
                "openapi" in self.openapi
                and isinstance(
                    self.openapi.get("paths"),
                    dict,
                )
            )

            self.add_result(
                module="API Health",
                test="Valid OpenAPI document",
                passed=valid,
                details=self.openapi.get(
                    "openapi",
                    "Version unavailable",
                ),
            )

            return valid

        except (httpx.HTTPError, ValueError) as exc:

            self.add_result(
                module="API Health",
                test="Server availability",
                passed=False,
                details=str(exc),
            )

            return False

    def verify_swagger(self):

        try:

            response = self.client.get("/docs")

            self.add_result(
                module="API Health",
                test="Swagger UI",
                passed=response.status_code == 200,
                details=f"HTTP {response.status_code}",
            )

        except httpx.HTTPError as exc:

            self.add_result(
                module="API Health",
                test="Swagger UI",
                passed=False,
                details=str(exc),
            )

    def get_operations(self):

        operations = {}

        for path, methods in self.openapi.get(
            "paths",
            {},
        ).items():

            for method, operation in methods.items():

                if method.lower() not in HTTP_METHODS:
                    continue

                operations[
                    (method.upper(), path)
                ] = operation

        return operations

    def verify_expected_endpoints(self):

        operations = self.get_operations()

        for module, endpoints in EXPECTED_ENDPOINTS.items():

            print(f"\n--- {module.upper()} ---")

            for method, path in endpoints:

                exists = (method, path) in operations

                self.add_result(
                    module=module,
                    test=f"{method} {path}",
                    passed=exists,
                    details="" if exists else "Endpoint missing",
                )

    def verify_operation_ids(self):

        operations = self.get_operations()

        operation_ids = [
            operation.get("operationId")
            for operation in operations.values()
            if operation.get("operationId")
        ]

        duplicates = [
            operation_id
            for operation_id, count
            in Counter(operation_ids).items()
            if count > 1
        ]

        self.add_result(
            module="OpenAPI",
            test="Unique operation IDs",
            passed=not duplicates,
            details=(
                ", ".join(duplicates)
                if duplicates
                else "No duplicate operation IDs"
            ),
        )

        missing = [
            f"{method} {path}"
            for (method, path), operation
            in operations.items()
            if not operation.get("operationId")
        ]

        self.add_result(
            module="OpenAPI",
            test="Operation ID completeness",
            passed=not missing,
            details=(
                ", ".join(missing)
                if missing
                else "All operations have IDs"
            ),
        )

    def verify_jwt_security_scheme(self):

        schemes = (
            self.openapi
            .get("components", {})
            .get("securitySchemes", {})
        )

        bearer_schemes = [
            name
            for name, scheme in schemes.items()
            if scheme.get("type") == "http"
            and scheme.get("scheme", "").lower() == "bearer"
            and scheme.get("bearerFormat", "").upper() == "JWT"
        ]

        self.add_result(
            module="OpenAPI",
            test="JWT Bearer security scheme",
            passed=bool(bearer_schemes),
            details=(
                ", ".join(bearer_schemes)
                if bearer_schemes
                else "JWT Bearer scheme missing"
            ),
        )

        return bearer_schemes

    def verify_endpoint_security(self, bearer_schemes):

        operations = self.get_operations()

        public_endpoints = {
            ("POST", "/api/v1/auth/login"),
        }

        for module, endpoints in EXPECTED_ENDPOINTS.items():

            for method, path in endpoints:

                operation = operations.get(
                    (method, path)
                )

                if operation is None:
                    continue

                security = operation.get(
                    "security",
                    self.openapi.get("security", []),
                )

                requires_jwt = bool(security) and all(
                    any(
                        name in requirement
                        for name in bearer_schemes
                    )
                    for requirement in security
                )

                is_public = (
                    method,
                    path,
                ) in public_endpoints

                passed = (
                    not security
                    if is_public
                    else requires_jwt
                )

                self.add_result(
                    module="Endpoint Security",
                    test=f"{method} {path}",
                    passed=passed,
                    details=(
                        "Public endpoint expected"
                        if is_public
                        else "JWT authentication expected"
                    ),
                )

    def verify_login_contract(self):

        operation = self.openapi.get(
            "paths", {}
        ).get(
            "/api/v1/auth/login", {}
        ).get("post", {})

        content = operation.get(
            "requestBody", {}
        ).get("content", {})

        schema = content.get(
            "application/json", {}
        ).get("schema", {})

        if "$ref" in schema:

            schema_name = schema["$ref"].split("/")[-1]

            schema = (
                self.openapi
                .get("components", {})
                .get("schemas", {})
                .get(schema_name, {})
            )

        fields = set(
            schema.get("properties", {})
        )

        required = set(
            schema.get("required", [])
        )

        passed = (
            fields == {"email", "password"}
            and required == {"email", "password"}
        )

        self.add_result(
            module="Authentication Contract",
            test="Login JSON fields",
            passed=passed,
            details=f"Fields: {sorted(fields)}",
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

        operations = self.get_operations()

        report = {
            "generated_at": now.isoformat(),
            "base_url": self.base_url,
            "application": self.openapi.get("info", {}),
            "statistics": {
                "total_api_operations": len(operations),
                "expected_endpoints": sum(
                    len(endpoints)
                    for endpoints in EXPECTED_ENDPOINTS.values()
                ),
                "total_checks": len(self.results),
                "passed": passed,
                "failed": failed,
                "success_rate": round(
                    passed / len(self.results) * 100,
                    2,
                ) if self.results else 0,
            },
            "failed_checks": [
                result
                for result in self.results
                if result["status"] == "FAIL"
            ],
            "results": self.results,
        }

        filename = REPORT_DIR / (
            f"api_verification_"
            f"{now.strftime('%Y%m%d_%H%M%S_%f')}.json"
        )

        filename.write_text(
            json.dumps(report, indent=4),
            encoding="utf-8",
        )

        print("\n" + "=" * 60)
        print("NOVACART API VERIFICATION SUMMARY")
        print("=" * 60)

        for key, value in report["statistics"].items():
            print(f"{key}: {value}")

        print(f"\nReport saved to: {filename}")
        print("=" * 60)

        return failed == 0

    def run(self):

        print("=" * 60)
        print("NOVACART API VERIFICATION")
        print("=" * 60)

        try:

            if self.verify_server():

                self.verify_swagger()

                self.verify_expected_endpoints()

                self.verify_operation_ids()

                bearer_schemes = (
                    self.verify_jwt_security_scheme()
                )

                self.verify_endpoint_security(
                    bearer_schemes
                )

                self.verify_login_contract()

            return self.save_report()

        finally:

            self.client.close()


def main():

    parser = argparse.ArgumentParser(
        description="NovaCart API Verification"
    )

    parser.add_argument(
        "--base-url",
        default=BASE_URL,
    )

    args = parser.parse_args()

    verifier = APIVerifier(
        base_url=args.base_url
    )

    success = verifier.run()

    raise SystemExit(0 if success else 1)


if __name__ == "__main__":
    main()