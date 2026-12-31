from typing import Any
from uuid import uuid4

import httpx


class SeedAPIError(RuntimeError):
    pass


class SeedClient:

    def __init__(
        self,
        base_url: str,
        email: str,
        password: str,
    ):

        self.email = email
        self.password = password

        self.client = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=60.0,
        )

    def __enter__(self):

        self.login()

        return self

    def __exit__(self, exc_type, exc_value, traceback):

        self.client.close()

    def login(self):

        response = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": self.email,
                "password": self.password,
            },
        )

        if response.status_code != 200:

            raise SeedAPIError(
                f"Authentication failed: "
                f"{response.status_code} "
                f"{response.text}"
            )

        token = response.json()["access_token"]

        self.client.headers.update(
            {
                "Authorization": f"Bearer {token}",
            }
        )

    def request(
        self,
        method: str,
        path: str,
        payload: dict | None = None,
        params: dict | None = None,
        idempotency_key: str | None = None,
    ) -> Any:

        headers = {}

        if idempotency_key:

            headers["Idempotency-Key"] = (
                idempotency_key
            )

        kwargs = {
            "params": params,
            "headers": headers,
        }

        if payload is not None:

            kwargs["json"] = payload

        response = self.client.request(
            method,
            path,
            **kwargs,
        )

        if response.status_code == 401:

            self.login()

            response = self.client.request(
                method,
                path,
                **kwargs,
            )

        if not response.is_success:

            raise SeedAPIError(
                f"{method} {path}\n"
                f"Status: {response.status_code}\n"
                f"Response: {response.text}"
            )

        if response.status_code == 204:

            return None

        return response.json()

    def get(
        self,
        path: str,
        params: dict | None = None,
    ):

        return self.request(
            "GET",
            path,
            params=params,
        )

    def post(
        self,
        path: str,
        payload: dict | None = None,
        idempotent: bool = False,
    ):

        return self.request(
            "POST",
            path,
            payload=payload,
            idempotency_key=(
                str(uuid4())
                if idempotent
                else None
            ),
        )

    def patch(
        self,
        path: str,
        payload: dict,
    ):

        return self.request(
            "PATCH",
            path,
            payload=payload,
        )

    def get_all(
        self,
        path: str,
        params: dict | None = None,
    ) -> list[dict]:

        records = []

        offset = 0
        limit = 100

        while True:

            query = {
                **(params or {}),
                "offset": offset,
                "limit": limit,
            }

            response = self.get(
                path,
                params=query,
            )

            if isinstance(response, list):

                return response

            items = response.get("items")

            if items is None:

                raise SeedAPIError(
                    f"Unsupported pagination format: {path}"
                )

            records.extend(items)

            if not items:

                break

            total = response.get("total")

            if total is not None:

                if len(records) >= total:

                    break

            elif len(items) < 100:

                break

            offset += limit

        return records