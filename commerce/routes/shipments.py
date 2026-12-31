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

from commerce.enums import (
    CourierProvider,
    ShipmentStatus,
)

from commerce.schemas.shipment import (
    ShipmentCreate,
    ShipmentDeliveryEstimateUpdate,
    ShipmentListResponse,
    ShipmentLocationUpdate,
    ShipmentResponse,
    ShipmentStatusHistoryResponse,
    ShipmentStatusUpdate,
    ShipmentTrackingResponse,
)

from commerce.services.shipment import (
    create_shipment,
    get_shipment,
    get_shipment_by_order,
    get_shipment_history,
    list_shipments,
    track_shipment,
    update_delivery_estimate,
    update_shipment_location,
    update_shipment_status,
)
from common.routing import LoggingRoute
from commerce.dependencies.auth import (
    require_admin_write_access,
)

router = APIRouter(
    prefix="/api/v1/shipments", 
    tags=["Shipments"], 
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
    response_model=ShipmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_shipment_endpoint(
    payload: ShipmentCreate,
    db: DatabaseSession,
):

    return create_shipment(
        db=db,
        payload=payload,
    )


@router.get(
    "",
    response_model=ShipmentListResponse,
)
def list_shipments_endpoint(
    db: DatabaseSession,

    page: Annotated[
        int,
        Query(ge=1),
    ] = 1,

    page_size: Annotated[
        int,
        Query(ge=1, le=100),
    ] = 20,

    shipment_status: ShipmentStatus | None = None,

    courier_provider: CourierProvider | None = None,

    order_id: UUID | None = None,
):

    return list_shipments(
        db=db,
        page=page,
        page_size=page_size,
        shipment_status=shipment_status,
        courier_provider=courier_provider,
        order_id=order_id,
    )


@router.get(
    "/order/{order_id}",
    response_model=ShipmentResponse,
)
def get_shipment_by_order_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return get_shipment_by_order(
        db=db,
        order_id=order_id,
    )


@router.get(
    "/track/{tracking_number}",
    response_model=ShipmentTrackingResponse,
)
def track_shipment_endpoint(
    tracking_number: str,
    db: DatabaseSession,
):

    return track_shipment(
        db=db,
        tracking_number=tracking_number,
    )


@router.get(
    "/{shipment_id}",
    response_model=ShipmentResponse,
)
def get_shipment_endpoint(
    shipment_id: UUID,
    db: DatabaseSession,
):

    return get_shipment(
        db=db,
        shipment_id=shipment_id,
    )


@router.patch(
    "/{shipment_id}/status",
    response_model=ShipmentResponse,
)
def update_shipment_status_endpoint(
    shipment_id: UUID,
    payload: ShipmentStatusUpdate,
    db: DatabaseSession,
):

    return update_shipment_status(
        db=db,
        shipment_id=shipment_id,
        payload=payload,
    )


@router.patch(
    "/{shipment_id}/location",
    response_model=ShipmentResponse,
)
def update_shipment_location_endpoint(
    shipment_id: UUID,
    payload: ShipmentLocationUpdate,
    db: DatabaseSession,
):

    return update_shipment_location(
        db=db,
        shipment_id=shipment_id,
        payload=payload,
    )


@router.patch(
    "/{shipment_id}/delivery-estimate",
    response_model=ShipmentResponse,
)
def update_delivery_estimate_endpoint(
    shipment_id: UUID,
    payload: ShipmentDeliveryEstimateUpdate,
    db: DatabaseSession,
):

    return update_delivery_estimate(
        db=db,
        shipment_id=shipment_id,
        payload=payload,
    )


@router.get(
    "/{shipment_id}/history",
    response_model=list[ShipmentStatusHistoryResponse],
)
def get_shipment_history_endpoint(
    shipment_id: UUID,
    db: DatabaseSession,
):

    return get_shipment_history(
        db=db,
        shipment_id=shipment_id,
    )