from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Query,
)

from commerce.dependencies.auth import (
    DatabaseSession,
    require_internal_user,
)

from commerce.enums import OrderStatus

from commerce.schemas.business import (
    OrderSummaryResponse,
    OrderTrackingResponse,
    PaymentVerificationResponse,
    RefundTrackingResponse,
    CustomerOrderHistoryResponse,
    CancellationEligibilityResponse,
)

from commerce.schemas.return_request import (
    ReturnEligibilityResponse,
)

from commerce.services.business import (
    get_order_summary,
    get_order_tracking,
    verify_order_payment,
    get_refund_tracking,
    get_customer_order_history,
    check_cancellation_eligibility,
    get_return_eligibility,
)
from common.routing import LoggingRoute


router = APIRouter(
    prefix="/api/v1/business",
    tags=["Business Operations"],
    route_class=LoggingRoute,
    dependencies=[
        Depends(require_internal_user),
    ],
)


@router.get(
    "/orders/{order_id}/summary",
    response_model=OrderSummaryResponse,
)
def order_summary_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return get_order_summary(
        db=db,
        order_id=order_id,
    )


@router.get(
    "/orders/{order_id}/tracking",
    response_model=OrderTrackingResponse,
)
def order_tracking_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return get_order_tracking(
        db=db,
        order_id=order_id,
    )


@router.get(
    "/orders/{order_id}/payment-verification",
    response_model=PaymentVerificationResponse,
)
def payment_verification_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return verify_order_payment(
        db=db,
        order_id=order_id,
    )


@router.get(
    "/orders/{order_id}/refund-tracking",
    response_model=RefundTrackingResponse,
)
def refund_tracking_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return get_refund_tracking(
        db=db,
        order_id=order_id,
    )


@router.get(
    "/customers/{customer_id}/orders",
    response_model=CustomerOrderHistoryResponse,
)
def customer_order_history_endpoint(
    customer_id: UUID,
    db: DatabaseSession,
    page: Annotated[
        int,
        Query(ge=1),
    ] = 1,
    page_size: Annotated[
        int,
        Query(ge=1, le=100),
    ] = 20,
    order_status: OrderStatus | None = None,
):

    return get_customer_order_history(
        db=db,
        customer_id=customer_id,
        page=page,
        page_size=page_size,
        order_status=order_status,
    )


@router.get(
    "/orders/{order_id}/cancellation-eligibility",
    response_model=CancellationEligibilityResponse,
)
def cancellation_eligibility_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return check_cancellation_eligibility(
        db=db,
        order_id=order_id,
    )


@router.get(
    "/orders/{order_id}/return-eligibility",
    response_model=ReturnEligibilityResponse,
)
def return_eligibility_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return get_return_eligibility(
        db=db,
        order_id=order_id,
    )
