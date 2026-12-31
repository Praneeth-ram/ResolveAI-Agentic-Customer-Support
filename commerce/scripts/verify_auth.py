import argparse
import json
import time
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path
from uuid import UUID

import httpx
import jwt


BASE_URL = "http://127.0.0.1:8001"

API = "/api/v1/auth"

REPORT_DIR = Path("commerce/verification/reports")

ROLES = [
    "ADMIN",
    "SUPPORT_AGENT",
    "AI_AGENT",
]


class AuthVerifier:

    def __init__(self, base_url: str):

        self.base_url = base_url.rstrip("/")

        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=30.0,
        )

        self.results = []

    def add_result(
        self,
        role: str,
        test: str,
        passed: bool,
        details: str = "",
    ):

        result = {
            "role": role,
            "test": test,
            "status": "PASS" if passed else "FAIL",
            "details": details,
        }

        self.results.append(result)

        print(
            f"[{result['status']}] "
            f"{role} | {test}"
        )

        if details:
            print(f"       {details}")

    def check_status(
        self,
        role: str,
        test: str,
        response: httpx.Response,
        expected: int,
    ):

        passed = response.status_code == expected

        self.add_result(
            role=role,
            test=test,
            passed=passed,
            details=(
                f"Expected HTTP {expected}, "
                f"received HTTP {response.status_code}"
            ),
        )

        return passed

    @staticmethod
    def authorization(token: str):

        return {
            "Authorization": f"Bearer {token}",
        }

    def login(
        self,
        email: str,
        password: str,
    ):

        return self.client.post(
            f"{API}/login",
            json={
                "email": email,
                "password": password,
            },
        )

    def verify_token_response(
        self,
        role: str,
        response: httpx.Response,
    ):

        try:

            data = response.json()

            token = data.get("access_token")

            token_type = data.get("token_type")

            expires_in = data.get("expires_in")

            passed = (
                isinstance(token, str)
                and len(token.split(".")) == 3
                and token_type == "bearer"
                and isinstance(expires_in, int)
                and expires_in > 0
            )

            self.add_result(
                role=role,
                test="Token response structure",
                passed=passed,
                details=(
                    "access_token, token_type "
                    "and expires_in"
                ),
            )

            return token if passed else None

        except (ValueError, TypeError):

            self.add_result(
                role=role,
                test="Token response structure",
                passed=False,
                details="Invalid response format",
            )

            return None

    def verify_jwt_claims(
        self,
        role: str,
        token: str,
    ):

        try:

            header = jwt.get_unverified_header(token)

            claims = jwt.decode(
                token,
                options={
                    "verify_signature": False,
                    "verify_exp": False,
                    "verify_aud": False,
                },
            )

            required_claims = {
                "sub",
                "ver",
                "iat",
                "exp",
                "jti",
                "iss",
                "aud",
                "token_type",
            }

            self.add_result(
                role=role,
                test="JWT required claims",
                passed=required_claims.issubset(
                    claims.keys()
                ),
            )

            self.add_result(
                role=role,
                test="JWT signing algorithm",
                passed=header.get("alg") == "HS256",
                details=header.get("alg", "Missing"),
            )

            self.add_result(
                role=role,
                test="JWT issuer",
                passed=claims.get("iss") == "novacart",
            )

            audience = claims.get("aud")

            valid_audience = (
                audience == "novacart-api"
                or (
                    isinstance(audience, list)
                    and "novacart-api" in audience
                )
            )

            self.add_result(
                role=role,
                test="JWT audience",
                passed=valid_audience,
            )

            self.add_result(
                role=role,
                test="JWT token type",
                passed=(
                    claims.get("token_type") == "access"
                ),
            )

            now = int(time.time())

            issued_at = claims.get("iat", 0)

            expires_at = claims.get("exp", 0)

            valid_lifetime = (
                isinstance(issued_at, int)
                and isinstance(expires_at, int)
                and issued_at <= now + 5
                and expires_at > now
                and expires_at > issued_at
            )

            self.add_result(
                role=role,
                test="JWT lifetime",
                passed=valid_lifetime,
            )

            try:

                UUID(str(claims.get("sub")))

                UUID(str(claims.get("jti")))

                valid_identifiers = True

            except (ValueError, TypeError):

                valid_identifiers = False

            self.add_result(
                role=role,
                test="JWT subject and token identifiers",
                passed=valid_identifiers,
            )

            version = claims.get("ver")

            self.add_result(
                role=role,
                test="JWT token version",
                passed=(
                    type(version) is int
                    and version >= 0
                ),
            )

            return claims

        except (jwt.InvalidTokenError, ValueError):

            self.add_result(
                role=role,
                test="JWT decoding",
                passed=False,
                details="Unable to decode JWT",
            )

            return {}

    def verify_user_profile(
        self,
        role: str,
        email: str,
        token: str,
        claims: dict,
    ):

        response = self.client.get(
            f"{API}/me",
            headers=self.authorization(token),
        )

        if not self.check_status(
            role,
            "Authenticated user profile",
            response,
            200,
        ):
            return

        try:

            profile = response.json()

            self.add_result(
                role=role,
                test="Correct user role",
                passed=profile.get("role") == role,
                details=str(profile.get("role")),
            )

            self.add_result(
                role=role,
                test="Correct user email",
                passed=(
                    str(profile.get("email", "")).lower()
                    == email.lower()
                ),
            )

            self.add_result(
                role=role,
                test="JWT subject matches user ID",
                passed=(
                    str(profile.get("id"))
                    == str(claims.get("sub"))
                ),
            )

            self.add_result(
                role=role,
                test="User account is active",
                passed=profile.get("is_active") is True,
            )

            sensitive_fields = {
                "password",
                "password_hash",
                "hashed_password",
                "token_version",
            }

            self.add_result(
                role=role,
                test="Sensitive fields not exposed",
                passed=not bool(
                    sensitive_fields.intersection(
                        profile.keys()
                    )
                ),
            )

        except (ValueError, TypeError):

            self.add_result(
                role=role,
                test="User profile response structure",
                passed=False,
            )

    def verify_invalid_password(
        self,
        role: str,
        email: str,
    ):

        response = self.login(
            email=email,
            password="InvalidPassword@987654321",
        )

        self.check_status(
            role,
            "Incorrect password rejected",
            response,
            401,
        )

    def verify_invalid_token(
        self,
        role: str,
    ):

        response = self.client.get(
            f"{API}/me",
            headers=self.authorization(
                "invalid.jwt.token"
            ),
        )

        self.check_status(
            role,
            "Invalid JWT rejected",
            response,
            401,
        )

    def verify_tampered_token(
        self,
        role: str,
        token: str,
    ):

        header, payload, signature = token.split(".")

        replacement = (
            "A" if signature[0] != "A" else "B"
        )

        tampered_signature = (
            replacement + signature[1:]
        )

        tampered_token = (
            f"{header}.{payload}.{tampered_signature}"
        )

        response = self.client.get(
            f"{API}/me",
            headers=self.authorization(
                tampered_token
            ),
        )

        self.check_status(
            role,
            "Tampered JWT signature rejected",
            response,
            401,
        )

    def verify_logout(
        self,
        role: str,
        token: str,
    ):

        response = self.client.post(
            f"{API}/logout",
            headers=self.authorization(token),
        )

        if not self.check_status(
            role,
            "Logout",
            response,
            200,
        ):
            return False

        response = self.client.get(
            f"{API}/me",
            headers=self.authorization(token),
        )

        return self.check_status(
            role,
            "Revoked JWT rejected",
            response,
            401,
        )

    def verify_login_after_logout(
        self,
        role: str,
        email: str,
        password: str,
        previous_claims: dict,
    ):

        response = self.login(
            email=email,
            password=password,
        )

        if not self.check_status(
            role,
            "Login after logout",
            response,
            200,
        ):
            return

        token = self.verify_token_response(
            role,
            response,
        )

        if not token:
            return

        claims = self.verify_jwt_claims(
            role,
            token,
        )

        old_version = previous_claims.get("ver")

        new_version = claims.get("ver")

        self.add_result(
            role=role,
            test="Token version incremented",
            passed=(
                type(old_version) is int
                and type(new_version) is int
                and new_version > old_version
            ),
        )

        self.add_result(
            role=role,
            test="New JWT identifier generated",
            passed=(
                bool(claims.get("jti"))
                and claims.get("jti")
                != previous_claims.get("jti")
            ),
        )

        self.verify_user_profile(
            role=role,
            email=email,
            token=token,
            claims=claims,
        )

        self.verify_logout(
            role=role,
            token=token,
        )

    def verify_public_validation(self):

        print("\n--- PUBLIC AUTHENTICATION CHECKS ---")

        payloads = [
            ("Empty login payload", {}),
            (
                "Missing password",
                {"email": "test@example.com"},
            ),
            (
                "Missing email",
                {"password": "TestPassword@123"},
            ),
            (
                "Invalid email format",
                {
                    "email": "invalid-email",
                    "password": "TestPassword@123",
                },
            ),
            (
                "Unexpected login field",
                {
                    "email": "test@example.com",
                    "password": "TestPassword@123",
                    "role": "ADMIN",
                },
            ),
        ]

        for test, payload in payloads:

            response = self.client.post(
                f"{API}/login",
                json=payload,
            )

            self.check_status(
                "PUBLIC",
                test,
                response,
                422,
            )

        response = self.client.get(
            f"{API}/me"
        )

        self.check_status(
            "PUBLIC",
            "Missing JWT rejected",
            response,
            401,
        )

        response = self.client.get(
            f"{API}/me",
            headers={
                "Authorization": "Basic invalid"
            },
        )

        self.check_status(
            "PUBLIC",
            "Unsupported authorization scheme",
            response,
            401,
        )

    def verify_role(
        self,
        role: str,
        email: str,
        password: str,
    ):

        print(f"\n--- {role} VERIFICATION ---")

        response = self.login(
            email=email,
            password=password,
        )

        if not self.check_status(
            role,
            "Valid credentials login",
            response,
            200,
        ):
            return

        token = self.verify_token_response(
            role,
            response,
        )

        if not token:
            return

        claims = self.verify_jwt_claims(
            role,
            token,
        )

        self.verify_user_profile(
            role=role,
            email=email,
            token=token,
            claims=claims,
        )

        self.verify_invalid_password(
            role,
            email,
        )

        self.verify_invalid_token(role)

        self.verify_tampered_token(
            role,
            token,
        )

        if self.verify_logout(role, token):

            self.verify_login_after_logout(
                role=role,
                email=email,
                password=password,
                previous_claims=claims,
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

        report = {
            "generated_at": now.isoformat(),
            "base_url": self.base_url,
            "verification": "Authentication and JWT",
            "statistics": {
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
            f"auth_verification_"
            f"{now.strftime('%Y%m%d_%H%M%S_%f')}.json"
        )

        filename.write_text(
            json.dumps(report, indent=4),
            encoding="utf-8",
        )

        print("\n" + "=" * 60)
        print("NOVACART AUTHENTICATION VERIFICATION")
        print("=" * 60)

        for key, value in report["statistics"].items():

            print(f"{key}: {value}")

        print(f"\nReport saved to: {filename}")
        print("=" * 60)

        return failed == 0 and bool(self.results)

    def run(self):

        print("=" * 60)
        print("NOVACART AUTHENTICATION VERIFIER")
        print("=" * 60)

        try:

            self.verify_public_validation()

            for role in ROLES:

                print(f"\nEnter {role} credentials")

                email = input("Email: ").strip()

                password = getpass("Password: ")

                self.verify_role(
                    role=role,
                    email=email,
                    password=password,
                )

        except httpx.HTTPError as exc:

            self.add_result(
                role="SYSTEM",
                test="HTTP request execution",
                passed=False,
                details=str(exc),
            )

        finally:

            self.client.close()

        return self.save_report()


def main():

    parser = argparse.ArgumentParser(
        description=(
            "NovaCart Authentication and JWT Verification"
        )
    )

    parser.add_argument(
        "--base-url",
        default=BASE_URL,
    )

    args = parser.parse_args()

    verifier = AuthVerifier(
        base_url=args.base_url,
    )

    success = verifier.run()

    raise SystemExit(0 if success else 1)


if __name__ == "__main__":
    main()