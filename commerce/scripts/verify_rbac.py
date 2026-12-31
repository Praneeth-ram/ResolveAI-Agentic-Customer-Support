import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path
from uuid import uuid4

import httpx


BASE_URL = "http://127.0.0.1:8001"

API = "/api/v1"

REPORT_DIR = Path("commerce/verification/reports")

ROLES = (
    "ADMIN",
    "SUPPORT_AGENT",
    "AI_AGENT",
)

ALL_ROLES = set(ROLES)

ADMIN_ONLY = {"ADMIN"}

SUPPORT_WRITE = {
    "ADMIN",
    "SUPPORT_AGENT",
}

MISSING_ID = str(uuid4())


READ_ENDPOINTS = [
    ("Customers", f"{API}/customers"),
    ("Products", f"{API}/products"),
    ("Inventory", f"{API}/inventory"),
    ("Orders", f"{API}/orders"),
    ("Payments", f"{API}/payments"),
    ("Shipments", f"{API}/shipments"),
    ("Returns", f"{API}/returns"),
    ("Refunds", f"{API}/refunds"),
]


WRITE_ENDPOINTS = [
    {
        "module": "Customers",
        "method": "POST",
        "path": f"{API}/customers",
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "Products",
        "method": "POST",
        "path": f"{API}/products",
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "Inventory",
        "method": "POST",
        "path": f"{API}/inventory",
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "Inventory",
        "method": "POST",
        "path": (
            f"{API}/inventory/"
            f"{MISSING_ID}/restock"
        ),
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "Orders",
        "method": "POST",
        "path": f"{API}/orders",
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "Orders",
        "method": "POST",
        "path": (
            f"{API}/orders/"
            f"{MISSING_ID}/confirm"
        ),
        "roles": ADMIN_ONLY,
        "authorized_status": 404,
    },
    {
        "module": "Orders",
        "method": "POST",
        "path": (
            f"{API}/orders/"
            f"{MISSING_ID}/cancel"
        ),
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "Payments",
        "method": "POST",
        "path": f"{API}/payments",
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "Payments",
        "method": "POST",
        "path": (
            f"{API}/payments/"
            f"{MISSING_ID}/process"
        ),
        "roles": ADMIN_ONLY,
        "authorized_status": 404,
    },
    {
        "module": "Payments",
        "method": "POST",
        "path": (
            f"{API}/payments/"
            f"{MISSING_ID}/simulate"
        ),
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "Shipments",
        "method": "POST",
        "path": f"{API}/shipments",
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "Shipments",
        "method": "PATCH",
        "path": (
            f"{API}/shipments/"
            f"{MISSING_ID}/status"
        ),
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "Returns",
        "method": "POST",
        "path": f"{API}/returns",
        "roles": SUPPORT_WRITE,
        "authorized_status": 422,
    },
    {
        "module": "Returns",
        "method": "PATCH",
        "path": (
            f"{API}/returns/"
            f"{MISSING_ID}/status"
        ),
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "Refunds",
        "method": "POST",
        "path": f"{API}/refunds",
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "Refunds",
        "method": "POST",
        "path": (
            f"{API}/refunds/"
            f"{MISSING_ID}/process"
        ),
        "roles": ADMIN_ONLY,
        "authorized_status": 404,
    },
    {
        "module": "Refunds",
        "method": "POST",
        "path": (
            f"{API}/refunds/"
            f"{MISSING_ID}/simulate"
        ),
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "User Management",
        "method": "POST",
        "path": f"{API}/auth/users",
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "User Management",
        "method": "PATCH",
        "path": (
            f"{API}/auth/users/"
            f"{MISSING_ID}/role"
        ),
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
    {
        "module": "User Management",
        "method": "PATCH",
        "path": (
            f"{API}/auth/users/"
            f"{MISSING_ID}/status"
        ),
        "roles": ADMIN_ONLY,
        "authorized_status": 422,
    },
]


class RBACVerifier:

    def __init__(self, base_url: str):

        self.base_url = base_url.rstrip("/")

        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=30.0,
        )

        self.results = []

        self.tokens = {}

        self.order_id = None

        self.customer_id = None

    def add_result(
        self,
        role: str,
        module: str,
        test: str,
        passed: bool,
        details: str = "",
    ):

        result = {
            "role": role,
            "module": module,
            "test": test,
            "status": "PASS" if passed else "FAIL",
            "details": details,
        }

        self.results.append(result)

        print(
            f"[{result['status']}] "
            f"{role} | {module} | {test}"
        )

        if details:
            print(f"       {details}")

    def check_status(
        self,
        role: str,
        module: str,
        test: str,
        response: httpx.Response,
        expected: int,
    ):

        passed = response.status_code == expected

        self.add_result(
            role=role,
            module=module,
            test=test,
            passed=passed,
            details=(
                f"Expected HTTP {expected}, "
                f"received HTTP {response.status_code}"
            ),
        )

        return passed

    def get_headers(self, role: str):

        headers = {
            "Idempotency-Key": str(uuid4()),
        }

        token = self.tokens.get(role)

        if token:
            headers["Authorization"] = (
                f"Bearer {token}"
            )

        return headers

    def request(
        self,
        role: str,
        method: str,
        path: str,
        payload: dict | None = None,
        params: dict | None = None,
    ):

        kwargs = {
            "headers": self.get_headers(role),
        }

        if payload is not None:
            kwargs["json"] = payload

        if params is not None:
            kwargs["params"] = params

        return self.client.request(
            method=method,
            url=path,
            **kwargs,
        )

    def authenticate_roles(self):

        print("\n--- ACCOUNT AUTHENTICATION ---")

        for role in ROLES:

            print(f"\nEnter {role} credentials")

            email = input("Email: ").strip()

            password = getpass("Password: ")

            response = self.client.post(
                f"{API}/auth/login",
                json={
                    "email": email,
                    "password": password,
                },
            )

            if not self.check_status(
                role,
                "Authentication",
                "Account login",
                response,
                200,
            ):
                continue

            token = response.json().get(
                "access_token"
            )

            if not isinstance(token, str) or not token:

                self.add_result(
                    role,
                    "Authentication",
                    "Access token available",
                    False,
                )

                continue

            self.tokens[role] = token

            profile = self.request(
                role=role,
                method="GET",
                path=f"{API}/auth/me",
            )

            if not self.check_status(
                role,
                "Authentication",
                "Authenticated profile",
                profile,
                200,
            ):

                self.tokens.pop(role, None)

                continue

            actual_role = profile.json().get("role")

            correct_role = actual_role == role

            self.add_result(
                role=role,
                module="Authentication",
                test="Account role matches",
                passed=correct_role,
                details=f"Actual role: {actual_role}",
            )

            if not correct_role:
                self.tokens.pop(role, None)

        return len(self.tokens) == len(ROLES)

    def load_sample_records(self):

        print("\n--- SAMPLE RECORD DISCOVERY ---")

        response = self.request(
            role="ADMIN",
            method="GET",
            path=f"{API}/orders",
            params={
                "limit": 1,
                "offset": 0,
            },
        )

        if not self.check_status(
            "ADMIN",
            "Sample Data",
            "Retrieve existing order",
            response,
            200,
        ):
            return False

        data = response.json()

        items = (
            data
            if isinstance(data, list)
            else data.get("items", [])
        )

        if not items:

            self.add_result(
                "ADMIN",
                "Sample Data",
                "Existing order available",
                False,
                "No order records found",
            )

            return False

        order = items[0]

        self.order_id = order.get("id")

        self.customer_id = order.get("customer_id")

        available = bool(
            self.order_id and self.customer_id
        )

        self.add_result(
            "ADMIN",
            "Sample Data",
            "Order and customer identifiers available",
            available,
        )

        return available

    def get_business_endpoints(self):

        return [
            (
                "Order summary",
                f"{API}/business/orders/"
                f"{self.order_id}/summary",
            ),
            (
                "Order tracking",
                f"{API}/business/orders/"
                f"{self.order_id}/tracking",
            ),
            (
                "Payment verification",
                f"{API}/business/orders/"
                f"{self.order_id}/payment-verification",
            ),
            (
                "Refund tracking",
                f"{API}/business/orders/"
                f"{self.order_id}/refund-tracking",
            ),
            (
                "Cancellation eligibility",
                f"{API}/business/orders/"
                f"{self.order_id}/cancellation-eligibility",
            ),
            (
                "Return eligibility",
                f"{API}/business/orders/"
                f"{self.order_id}/return-eligibility",
            ),
            (
                "Customer order history",
                f"{API}/business/customers/"
                f"{self.customer_id}/orders",
            ),
        ]

    def verify_read_access(self, role: str):

        print(f"\n--- {role}: READ ACCESS ---")

        expected = (
            200 if role in ALL_ROLES else 401
        )

        for module, path in READ_ENDPOINTS:

            response = self.request(
                role=role,
                method="GET",
                path=path,
            )

            self.check_status(
                role,
                module,
                f"GET {path}",
                response,
                expected,
            )

    def verify_write_access(self, role: str):

        print(f"\n--- {role}: WRITE ACCESS ---")

        for endpoint in WRITE_ENDPOINTS:

            method = endpoint["method"]

            path = endpoint["path"]

            if role == "PUBLIC":

                expected = 401

            elif role in endpoint["roles"]:

                expected = endpoint[
                    "authorized_status"
                ]

            else:

                expected = 403

            payload = (
                {}
                if endpoint["authorized_status"] == 422
                else None
            )

            response = self.request(
                role=role,
                method=method,
                path=path,
                payload=payload,
            )

            self.check_status(
                role,
                endpoint["module"],
                f"{method} {path}",
                response,
                expected,
            )

    def verify_business_access(self, role: str):

        print(f"\n--- {role}: BUSINESS OPERATIONS ---")

        expected = (
            200 if role in ALL_ROLES else 401
        )

        for name, path in self.get_business_endpoints():

            response = self.request(
                role=role,
                method="GET",
                path=path,
            )

            self.check_status(
                role,
                "Business Operations",
                name,
                response,
                expected,
            )

    def verify_user_management(self, role: str):

        print(f"\n--- {role}: USER MANAGEMENT ---")

        if role == "PUBLIC":

            expected = 401

        elif role == "ADMIN":

            expected = 200

        else:

            expected = 403

        response = self.request(
            role=role,
            method="GET",
            path=f"{API}/auth/users",
        )

        self.check_status(
            role,
            "User Management",
            "List internal users",
            response,
            expected,
        )

    def verify_role(self, role: str):

        self.verify_read_access(role)

        self.verify_write_access(role)

        self.verify_business_access(role)

        self.verify_user_management(role)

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

        role_statistics = {}

        for role in ("PUBLIC", *ROLES):

            counts = Counter(
                result["status"]
                for result in self.results
                if result["role"] == role
            )

            role_statistics[role] = {
                "total": sum(counts.values()),
                "passed": counts["PASS"],
                "failed": counts["FAIL"],
            }

        report = {
            "generated_at": now.isoformat(),
            "base_url": self.base_url,
            "verification": "Role-Based Access Control",
            "statistics": {
                "total_checks": len(self.results),
                "passed": passed,
                "failed": failed,
                "success_rate": round(
                    passed / len(self.results) * 100,
                    2,
                ) if self.results else 0,
            },
            "role_statistics": role_statistics,
            "failed_checks": [
                result
                for result in self.results
                if result["status"] == "FAIL"
            ],
            "results": self.results,
        }

        filename = REPORT_DIR / (
            f"rbac_verification_"
            f"{now.strftime('%Y%m%d_%H%M%S_%f')}.json"
        )

        filename.write_text(
            json.dumps(report, indent=4),
            encoding="utf-8",
        )

        print("\n" + "=" * 60)
        print("NOVACART RBAC VERIFICATION SUMMARY")
        print("=" * 60)

        for key, value in report["statistics"].items():

            print(f"{key}: {value}")

        print("\nRole statistics:")

        for role, counts in role_statistics.items():

            print(
                f"{role}: "
                f"{counts['passed']}/"
                f"{counts['total']} passed"
            )

        print(f"\nReport saved to: {filename}")
        print("=" * 60)

        return failed == 0 and bool(self.results)

    def run(self):

        print("=" * 60)
        print("NOVACART RBAC VERIFIER")
        print("=" * 60)

        try:

            authenticated = self.authenticate_roles()

            if authenticated:

                samples_available = (
                    self.load_sample_records()
                )

                if samples_available:

                    for role in ("PUBLIC", *ROLES):

                        self.verify_role(role)

        except (httpx.HTTPError, ValueError) as exc:

            self.add_result(
                role="SYSTEM",
                module="Verification",
                test="Request execution",
                passed=False,
                details=type(exc).__name__,
            )

        finally:

            self.client.close()

        return self.save_report()


def main():

    parser = argparse.ArgumentParser(
        description="NovaCart RBAC Verification"
    )

    parser.add_argument(
        "--base-url",
        default=BASE_URL,
    )

    args = parser.parse_args()

    verifier = RBACVerifier(
        base_url=args.base_url
    )

    success = verifier.run()

    raise SystemExit(0 if success else 1)


if __name__ == "__main__":
    main()