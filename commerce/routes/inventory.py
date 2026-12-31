
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from commerce.dependencies.auth import (
    require_admin_write_access,
)

from common.routing import LoggingRoute

from commerce.database import get_db

from commerce.schemas.product import ProductCode

from commerce.schemas.inventory import (
    InventoryCreate,
    InventoryUpdate,
    InventoryRestock,
    InventoryAdjustment,
    InventoryReserve,
    InventoryRelease,
    InventoryDeduct,
    InventoryResponse,
    InventoryFilter,
    InventoryListResponse,
)

from commerce.services.inventory import (
    create_inventory,
    get_inventory_by_id,
    get_inventory_by_product_id,
    get_inventory_by_product_code,
    list_inventory,
    update_inventory,
    restock_inventory,
    adjust_inventory,
    reserve_inventory,
    release_inventory,
    deduct_inventory,
)


router = APIRouter(
    prefix="/api/v1/inventory",
    tags=["Inventory"],
    route_class=LoggingRoute,
    dependencies=[
    Depends(require_admin_write_access),
    ],
)


DatabaseSession = Annotated[
    Session,
    Depends(get_db),
]


# ==========================================
# CREATE INVENTORY
# ==========================================

@router.post(
    "",
    response_model=InventoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create inventory for a product",
)
def create_inventory_endpoint(
    payload: InventoryCreate,
    db: DatabaseSession,
):

    return create_inventory(
        db=db,
        payload=payload,
    )


# ==========================================
# LIST AND FILTER INVENTORY
# ==========================================

@router.get(
    "",
    response_model=InventoryListResponse,
    status_code=status.HTTP_200_OK,
    summary="List and filter inventory",
)
def list_inventory_endpoint(
    db: DatabaseSession,
    filters: Annotated[InventoryFilter, Query()],
):

    return list_inventory(
        db=db,
        filters=filters,
    )


# ==========================================
# GET INVENTORY BY PRODUCT ID
# ==========================================

@router.get(
    "/product/{product_id}",
    response_model=InventoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve inventory by product UUID",
)
def get_inventory_by_product_id_endpoint(
    product_id: UUID,
    db: DatabaseSession,
):

    return get_inventory_by_product_id(
        db=db,
        product_id=product_id,
    )


# ==========================================
# GET INVENTORY BY PRODUCT CODE
# ==========================================

@router.get(
    "/code/{product_code}",
    response_model=InventoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve inventory by product code",
)
def get_inventory_by_product_code_endpoint(
    product_code: ProductCode,
    db: DatabaseSession,
):

    return get_inventory_by_product_code(
        db=db,
        product_code=product_code,
    )


# ==========================================
# GET INVENTORY BY ID
# ==========================================

@router.get(
    "/{inventory_id}",
    response_model=InventoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve inventory by UUID",
)
def get_inventory_by_id_endpoint(
    inventory_id: UUID,
    db: DatabaseSession,
):

    return get_inventory_by_id(
        db=db,
        inventory_id=inventory_id,
    )


# ==========================================
# UPDATE REORDER LEVEL
# ==========================================

@router.patch(
    "/{inventory_id}",
    response_model=InventoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Update inventory reorder level",
)
def update_inventory_endpoint(
    inventory_id: UUID,
    payload: InventoryUpdate,
    db: DatabaseSession,
):

    return update_inventory(
        db=db,
        inventory_id=inventory_id,
        payload=payload,
    )


# ==========================================
# RESTOCK INVENTORY
# ==========================================

@router.post(
    "/{inventory_id}/restock",
    response_model=InventoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Add physical stock",
)
def restock_inventory_endpoint(
    inventory_id: UUID,
    payload: InventoryRestock,
    db: DatabaseSession,
):

    return restock_inventory(
        db=db,
        inventory_id=inventory_id,
        payload=payload,
    )


# ==========================================
# ADJUST PHYSICAL STOCK
# ==========================================

@router.post(
    "/{inventory_id}/adjust",
    response_model=InventoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Adjust physical stock quantity",
)
def adjust_inventory_endpoint(
    inventory_id: UUID,
    payload: InventoryAdjustment,
    db: DatabaseSession,
):

    return adjust_inventory(
        db=db,
        inventory_id=inventory_id,
        payload=payload,
    )


# ==========================================
# RESERVE INVENTORY
# ==========================================

@router.post(
    "/{inventory_id}/reserve",
    response_model=InventoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Reserve available stock",
)
def reserve_inventory_endpoint(
    inventory_id: UUID,
    payload: InventoryReserve,
    db: DatabaseSession,
):

    return reserve_inventory(
        db=db,
        inventory_id=inventory_id,
        payload=payload,
    )


# ==========================================
# RELEASE RESERVED INVENTORY
# ==========================================

@router.post(
    "/{inventory_id}/release",
    response_model=InventoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Release reserved stock",
)
def release_inventory_endpoint(
    inventory_id: UUID,
    payload: InventoryRelease,
    db: DatabaseSession,
):

    return release_inventory(
        db=db,
        inventory_id=inventory_id,
        payload=payload,
    )


# ==========================================
# DEDUCT RESERVED INVENTORY
# ==========================================

@router.post(
    "/{inventory_id}/deduct",
    response_model=InventoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Deduct reserved stock",
)
def deduct_inventory_endpoint(
    inventory_id: UUID,
    payload: InventoryDeduct,
    db: DatabaseSession,
):

    return deduct_inventory(
        db=db,
        inventory_id=inventory_id,
        payload=payload,
    )
