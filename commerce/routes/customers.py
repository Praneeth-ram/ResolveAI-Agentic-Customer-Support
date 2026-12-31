
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Query,
    status,
)
from sqlalchemy.orm import Session

from commerce.database import get_db
from commerce.enums import CustomerStatus
from commerce.schemas.customer import (
    CustomerCreate,
    CustomerListResponse,
    CustomerResponse,
    CustomerStatusUpdate,
    CustomerUpdate,
)
from commerce.services import customer as customer_service
from common.routing import LoggingRoute
from commerce.dependencies.auth import (
    require_admin_write_access,
)


router = APIRouter(
    prefix="/api/v1/customers",
    tags=["Customers"],
    route_class=LoggingRoute,
    dependencies=[
    Depends(require_admin_write_access),
    ],
)


DatabaseSession = Annotated[
    Session,
    Depends(get_db),
]


@router.post(
    "",
    response_model=CustomerResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_customer(
    payload: CustomerCreate,
    db: DatabaseSession,
):

    return customer_service.create_customer(
        db,
        payload,
    )


@router.get(
    "",
    response_model=CustomerListResponse,
)
def list_customers(
    db: DatabaseSession,
    limit: Annotated[
        int,
        Query(ge=1, le=100),
    ] = 20,
    offset: Annotated[
        int,
        Query(ge=0),
    ] = 0,
    account_status: CustomerStatus | None = None,
):

    customers, total = (
        customer_service.list_customers(
            db=db,
            limit=limit,
            offset=offset,
            account_status=account_status,
        )
    )

    return {
        "items": customers,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get(
    "/{customer_id}",
    response_model=CustomerResponse,
)
def get_customer(
    customer_id: UUID,
    db: DatabaseSession,
):

    return customer_service.get_customer(
        db,
        customer_id,
    )


@router.patch(
    "/{customer_id}",
    response_model=CustomerResponse,
)
def update_customer(
    customer_id: UUID,
    payload: CustomerUpdate,
    db: DatabaseSession,
):

    return customer_service.update_customer(
        db,
        customer_id,
        payload,
    )


@router.patch(
    "/{customer_id}/status",
    response_model=CustomerResponse,
)
def update_customer_status(
    customer_id: UUID,
    payload: CustomerStatusUpdate,
    db: DatabaseSession,
):

    return customer_service.update_customer_status(
        db,
        customer_id,
        payload.account_status,
    )
