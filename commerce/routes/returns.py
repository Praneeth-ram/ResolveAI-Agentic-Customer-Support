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
from commerce.enums import ReturnStatus

from commerce.schemas.return_request import (
    ReturnEligibilityResponse,
    ReturnRequestCreate,
    ReturnRequestListResponse,
    ReturnRequestResponse,
    ReturnStatusUpdate,
)

from commerce.services.return_request import (
    check_return_eligibility,
    create_return_request,
    get_return_by_order,
    get_return_request,
    list_return_requests,
    update_return_status,
)

from common.routing import LoggingRoute

from commerce.dependencies.auth import (
    require_admin,
    require_support_write_access,
)


router = APIRouter(
    prefix="/api/v1/returns",
    tags=["Returns"],
    route_class=LoggingRoute,
    dependencies=[
        Depends(require_support_write_access),
    ],
)


DatabaseSession = Annotated[
    Session,
    Depends(get_db),
]


@router.post(
    "",
    response_model=ReturnRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_return_endpoint(
    payload: ReturnRequestCreate,
    db: DatabaseSession,
):

    return create_return_request(
        db=db,
        payload=payload,
    )


@router.get(
    "",
    response_model=ReturnRequestListResponse,
)
def list_returns_endpoint(
    db: DatabaseSession,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[
        int,
        Query(ge=1, le=100),
    ] = 20,
    return_status: ReturnStatus | None = None,
    order_id: UUID | None = None,
):

    return list_return_requests(
        db=db,
        page=page,
        page_size=page_size,
        return_status=return_status,
        order_id=order_id,
    )


@router.get(
    "/eligibility/{order_id}",
    response_model=ReturnEligibilityResponse,
)
def check_eligibility_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return check_return_eligibility(
        db=db,
        order_id=order_id,
    )


@router.get(
    "/order/{order_id}",
    response_model=ReturnRequestResponse,
)
def get_return_by_order_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return get_return_by_order(
        db=db,
        order_id=order_id,
    )


@router.get(
    "/{return_id}",
    response_model=ReturnRequestResponse,
)
def get_return_endpoint(
    return_id: UUID,
    db: DatabaseSession,
):

    return get_return_request(
        db=db,
        return_id=return_id,
    )


@router.patch(
    "/{return_id}/status",
    response_model=ReturnRequestResponse,
    dependencies=[
        Depends(require_admin),
    ],
)
def update_return_status_endpoint(
    return_id: UUID,
    payload: ReturnStatusUpdate,
    db: DatabaseSession,
):

    return update_return_status(
        db=db,
        return_id=return_id,
        payload=payload,
    )