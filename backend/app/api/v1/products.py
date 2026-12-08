"""Authenticated retailer-scoped product and inventory management API."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.dependencies import get_authenticated_account
from backend.app.core.exceptions import ConflictError, ValidationAppError
from backend.app.database.session import get_db_session
from backend.app.domains.auth.models import UserAccount
from backend.app.domains.products.management_schemas import (
    ProductActivityResponse,
    ProductCatalogPage,
    ProductImportResult,
    ProductManagementItem,
    ProductUpsertRequest,
)
from backend.app.domains.products.management_service import ProductManagementService
from backend.app.schemas.response import ApiResponse, ok_response

router = APIRouter(prefix="/catalog/products", tags=["product-management"])


def _service(db: AsyncSession, account: UserAccount) -> ProductManagementService:
    if account.retailer_id is None:
        raise ConflictError(message="Complete retailer onboarding before managing products.")
    return ProductManagementService(db, account.retailer_id, account.id)


@router.get(
    "",
    response_model=ApiResponse[ProductCatalogPage],
    summary="Search and paginate the authenticated retailer's product catalog",
)
async def list_managed_products(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
    search: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=120),
    stock_status: Literal["all", "in_stock", "low_stock", "out_of_stock"] = "all",
    product_status: Literal["all", "active", "inactive"] = "all",
    sort_by: Literal["name", "price", "stock"] = "name",
    sort_order: Literal["asc", "desc"] = "asc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
) -> ApiResponse[ProductCatalogPage]:
    data = await _service(db, account).list_page(
        search=search,
        category=category,
        stock_status=stock_status,
        product_status=product_status,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    return ok_response(request, data)


@router.post(
    "",
    response_model=ApiResponse[ProductManagementItem],
    status_code=status.HTTP_201_CREATED,
    summary="Create a product and its shared inventory position",
)
async def create_managed_product(
    payload: ProductUpsertRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
) -> ApiResponse[ProductManagementItem]:
    data = await _service(db, account).create_product(payload)
    return ok_response(request, data)


@router.post(
    "/import",
    response_model=ApiResponse[ProductImportResult],
    summary="Validate and atomically import retailer products from CSV",
)
async def import_managed_products(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
) -> ApiResponse[ProductImportResult]:
    chunks: list[bytes] = []
    byte_count = 0
    async for chunk in request.stream():
        byte_count += len(chunk)
        if byte_count > 1_000_000:
            raise ValidationAppError(
                message="CSV file exceeds the 1000 KB limit.",
                code="CSV_FILE_TOO_LARGE",
            )
        chunks.append(chunk)
    raw_csv = b"".join(chunks)
    data = await _service(db, account).import_csv(raw_csv)
    return ok_response(request, data)


@router.get(
    "/export",
    summary="Export the authenticated retailer's products as CSV",
)
async def export_managed_products(
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
) -> StreamingResponse:
    csv_text = await _service(db, account).export_csv()
    return StreamingResponse(
        iter([csv_text]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="products.csv"'},
    )


@router.get(
    "/{product_id}/activity",
    response_model=ApiResponse[ProductActivityResponse],
    summary="Get persisted inventory changes, reservations, and sales for a product",
)
async def get_product_activity(
    product_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
) -> ApiResponse[ProductActivityResponse]:
    data = await _service(db, account).product_activity(product_id)
    return ok_response(request, data)


@router.patch(
    "/{product_id}",
    response_model=ApiResponse[ProductManagementItem],
    summary="Update product pricing, channel visibility, and shared stock",
)
async def update_managed_product(
    product_id: uuid.UUID,
    payload: ProductUpsertRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
) -> ApiResponse[ProductManagementItem]:
    data = await _service(db, account).update_product(product_id, payload)
    return ok_response(request, data)


@router.post(
    "/{product_id}/restore",
    response_model=ApiResponse[ProductManagementItem],
    summary="Restore an archived product",
)
async def restore_managed_product(
    product_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
) -> ApiResponse[ProductManagementItem]:
    service = _service(db, account)
    await service.set_product_active(product_id, True)
    data = await service.get_product(product_id)
    return ok_response(request, data)


@router.delete(
    "/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Archive a product without deleting simulation history",
)
async def archive_managed_product(
    product_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
) -> Response:
    await _service(db, account).archive_product(product_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
