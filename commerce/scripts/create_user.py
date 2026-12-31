import argparse

from getpass import getpass

from fastapi import HTTPException
from pydantic import ValidationError

from commerce.database import SessionLocal
from commerce.enums import UserRole
from commerce.schemas.auth import UserCreate
from commerce.services.auth import create_user

import commerce.models


def main():

    parser = argparse.ArgumentParser(
        description="Create a NovaCart internal user.",
    )

    parser.add_argument(
        "--name",
        required=True,
    )

    parser.add_argument(
        "--email",
        required=True,
    )

    parser.add_argument(
        "--role",
        required=True,
        choices=[
            role.value
            for role in UserRole
        ],
    )

    args = parser.parse_args()

    password = getpass(
        "Enter password: "
    )

    confirm_password = getpass(
        "Confirm password: "
    )

    if password != confirm_password:

        raise SystemExit(
            "Passwords do not match."
        )

    try:

        payload = UserCreate(
            full_name=args.name,
            email=args.email,
            password=password,
            role=UserRole(args.role),
        )

    except ValidationError as exc:

        for error in exc.errors(
            include_input=False,
            include_context=False,
            include_url=False,
        ):

            print(
                f"{error['loc']}: {error['msg']}"
            )

        raise SystemExit(1)

    with SessionLocal() as db:

        try:

            user = create_user(
                db=db,
                payload=payload,
            )

        except HTTPException as exc:

            db.rollback()

            raise SystemExit(
                str(exc.detail)
            )

        print("User created successfully.")
        print(f"User ID: {user.id}")
        print(f"Name: {user.full_name}")
        print(f"Email: {user.email}")
        print(f"Role: {user.role.value}")


if __name__ == "__main__":

    main()