
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from commerce.database import get_db

from commerce.schemas.product import (
    ProductCreate,
    ProductUpdate,
    ProductStatusUpdate,
    ProductResponse,
    ProductFilter,
    ProductListResponse,
    ProductCode,
)

from commerce.services.product import (
    create_product,
    get_product_by_id,
    get_product_by_code,
    list_products,
    update_product,
    update_product_status,
)

from common.routing import LoggingRoute
from commerce.dependencies.auth import (
    require_admin_write_access,
)


router = APIRouter(
    prefix="/api/v1/products",
    tags=["Products"],
    route_class=LoggingRoute,
    dependencies=[
    Depends(require_admin_write_access),
    ],
)


DatabaseSession = Annotated[
    Session,
    Depends(get_db),
]


# --------------------------------------------------
# Create product
# --------------------------------------------------

@router.post(
    "",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new product",
)
def create_product_endpoint(
    payload: ProductCreate,
    db: DatabaseSession,
):
    return create_product(
        db=db,
        payload=payload,
    )


# --------------------------------------------------
# List, search and filter products
# --------------------------------------------------

@router.get(
    "",
    response_model=ProductListResponse,
    status_code=status.HTTP_200_OK,
    summary="List and filter products",
)
def list_products_endpoint(
    db: DatabaseSession,
    filters: Annotated[ProductFilter, Query()],
):
    return list_products(
        db=db,
        filters=filters,
    )


# --------------------------------------------------
# Get product by product code
# --------------------------------------------------

@router.get(
    "/code/{product_code}",
    response_model=ProductResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve a product by product code",
)
def get_product_by_code_endpoint(
    product_code: ProductCode,
    db: DatabaseSession,
):
    return get_product_by_code(
        db=db,
        product_code=product_code,
    )


# --------------------------------------------------
# Get product by UUID
# --------------------------------------------------

@router.get(
    "/{product_id}",
    response_model=ProductResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve a product by UUID",
)
def get_product_by_id_endpoint(
    product_id: UUID,
    db: DatabaseSession,
):
    return get_product_by_id(
        db=db,
        product_id=product_id,
    )


# --------------------------------------------------
# Update product information
# --------------------------------------------------

@router.patch(
    "/{product_id}",
    response_model=ProductResponse,
    status_code=status.HTTP_200_OK,
    summary="Update product information",
)
def update_product_endpoint(
    product_id: UUID,
    payload: ProductUpdate,
    db: DatabaseSession,
):
    return update_product(
        db=db,
        product_id=product_id,
        payload=payload,
    )


# --------------------------------------------------
# Update product status
# --------------------------------------------------

@router.patch(
    "/{product_id}/status",
    response_model=ProductResponse,
    status_code=status.HTTP_200_OK,
    summary="Update product lifecycle status",
)
def update_product_status_endpoint(
    product_id: UUID,
    payload: ProductStatusUpdate,
    db: DatabaseSession,
):
    return update_product_status(
        db=db,
        product_id=product_id,
        payload=payload,
    )
