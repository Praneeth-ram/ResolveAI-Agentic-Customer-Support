
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from commerce.enums import CustomerStatus
from commerce.models.customer import Customer
from commerce.schemas.customer import (
    CustomerCreate,
    CustomerUpdate,
)
from common.exceptions import (
    ConflictError,
    NotFoundError,
)
from common.logging import get_logger


logger = get_logger(__name__)


ALLOWED_STATUS_TRANSITIONS = {
    CustomerStatus.ACTIVE: {
        CustomerStatus.INACTIVE,
        CustomerStatus.SUSPENDED,
    },
    CustomerStatus.INACTIVE: {
        CustomerStatus.ACTIVE,
    },
    CustomerStatus.SUSPENDED: {
        CustomerStatus.ACTIVE,
    },
}


def generate_customer_code() -> str:

    return f"CUST-{uuid4().hex[:12].upper()}"


def commit_customer(
    db: Session,
    customer: Customer,
) -> Customer:

    try:

        db.commit()

    except IntegrityError as exc:

        db.rollback()

        diagnostics = getattr(
            exc.orig,
            "diag",
            None,
        )

        constraint_name = getattr(
            diagnostics,
            "constraint_name",
            None,
        )

        if constraint_name == "uq_customers_email":

            raise ConflictError(
                "A customer with this email already exists"
            ) from exc

        if constraint_name == "uq_customers_customer_code":

            raise ConflictError(
                "Customer reference conflict. Please retry."
            ) from exc

        raise

    db.refresh(customer)

    return customer


def get_customer_by_email(
    db: Session,
    email: str,
) -> Customer | None:

    statement = select(Customer).where(
        Customer.email == email.lower()
    )

    return db.scalar(statement)


def get_customer(
    db: Session,
    customer_id: UUID,
) -> Customer:

    customer = db.get(
        Customer,
        customer_id,
    )

    if customer is None:

        raise NotFoundError(
            "Customer not found"
        )

    return customer


def create_customer(
    db: Session,
    payload: CustomerCreate,
) -> Customer:

    existing_customer = get_customer_by_email(
        db,
        payload.email,
    )

    if existing_customer is not None:

        raise ConflictError(
            "A customer with this email already exists"
        )

    customer = Customer(
        customer_code=generate_customer_code(),
        full_name=payload.full_name,
        email=payload.email,
        phone=payload.phone,
        account_status=CustomerStatus.ACTIVE,
    )

    db.add(customer)

    customer = commit_customer(
        db,
        customer,
    )

    logger.info(
        "Customer created successfully"
    )

    return customer


def list_customers(
    db: Session,
    limit: int = 20,
    offset: int = 0,
    account_status: CustomerStatus | None = None,
) -> tuple[list[Customer], int]:

    statement = select(Customer)

    count_statement = select(
        func.count(Customer.id)
    )

    if account_status is not None:

        condition = (
            Customer.account_status
            == account_status
        )

        statement = statement.where(
            condition
        )

        count_statement = count_statement.where(
            condition
        )

    statement = (
        statement
        .order_by(
            Customer.created_at.desc(),
            Customer.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    )

    customers = list(
        db.scalars(statement).all()
    )

    total = db.scalar(
        count_statement
    ) or 0

    return customers, total


def update_customer(
    db: Session,
    customer_id: UUID,
    payload: CustomerUpdate,
) -> Customer:

    customer = get_customer(
        db,
        customer_id,
    )

    update_data = payload.model_dump(
        exclude_unset=True
    )

    if "email" in update_data:

        existing_customer = get_customer_by_email(
            db,
            update_data["email"],
        )

        if (
            existing_customer is not None
            and existing_customer.id != customer.id
        ):

            raise ConflictError(
                "A customer with this email already exists"
            )

    for field, value in update_data.items():

        setattr(
            customer,
            field,
            value,
        )

    customer = commit_customer(
        db,
        customer,
    )

    logger.info(
        "Customer information updated"
    )

    return customer


def update_customer_status(
    db: Session,
    customer_id: UUID,
    account_status: CustomerStatus,
) -> Customer:

    statement = (
        select(Customer)
        .where(Customer.id == customer_id)
        .with_for_update()
    )

    customer = db.scalar(statement)

    if customer is None:

        raise NotFoundError(
            "Customer not found"
        )

    if customer.account_status == account_status:

        return customer

    allowed_statuses = (
        ALLOWED_STATUS_TRANSITIONS[
            customer.account_status
        ]
    )

    if account_status not in allowed_statuses:

        raise ConflictError(
            "Invalid customer account status transition"
        )

    customer.account_status = account_status

    customer = commit_customer(
        db,
        customer,
    )

    logger.info(
        "Customer account status updated"
    )

    return customer
