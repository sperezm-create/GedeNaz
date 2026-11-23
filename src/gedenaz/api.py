"""API HTTP para clientes móviles y otros consumidores de GedeNaz."""

from datetime import date
from decimal import Decimal
from typing import Any

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from gedenaz.config import get_cloud_db_config, get_local_database_path
from gedenaz.data.database import with_connection
from gedenaz.data.local_sqlite import LocalProductRepository, LocalSalesRepository, LocalSQLiteStore
from gedenaz.data.product_repository import ProductRepository
from gedenaz.data.sales_repository import SalesRepository
from gedenaz.data.synchronization import (
    TABLES, copy_cloud_to_local, copy_local_to_cloud, read_table,
)
from gedenaz.logic.product_service import ProductService
from gedenaz.logic.sales_service import SalesService

class ProductPayload(BaseModel):
    nombre: str
    categoria: str
    material: str = "Sin especificar"
    talla: str = "Única"
    precio: Decimal = Field(gt=0)
    stock: int = Field(ge=0)


class SaleItemPayload(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    genero_destino: str = "No especificado"


class PaymentPlanPayload(BaseModel):
    cantidad_cuotas: int = Field(ge=2, le=120)
    frecuencia: str
    primer_vencimiento: date


class SalePayload(BaseModel):
    items: list[SaleItemPayload] = Field(min_length=1)
    payment_plan: PaymentPlanPayload | None = None


class PaymentPayload(BaseModel):
    installment_number: int = Field(gt=0)
    amount: Decimal = Field(gt=0)


def _bad_request(error: ValueError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


def create_app(
    product_service: ProductService | None = None,
    sales_service: SalesService | None = None,
    local_store: LocalSQLiteStore | None = None,
) -> FastAPI:
    cloud_config = get_cloud_db_config()
    cloud_connection = lambda operation: with_connection(operation, cloud_config)
    cloud_products = product_service or ProductService(
        ProductRepository(connection_runner=cloud_connection), fallback_on_error=False
    )
    cloud_sales = sales_service or SalesService(SalesRepository(connection_runner=cloud_connection))
    local_store = local_store or LocalSQLiteStore(get_local_database_path())
    application = FastAPI(title="GedeNaz API", version="1.0.0")

    def select_services(database: str = Header(default="cloud", alias="X-GedeNaz-Database")):
        mode = database.strip().lower()
        if mode == "local":
            return (
                ProductService(LocalProductRepository(local_store), fallback_on_error=False),
                SalesService(LocalSalesRepository(local_store)),
            )
        if mode == "cloud":
            return cloud_products, cloud_sales
        raise HTTPException(status_code=400, detail="La base debe ser 'local' o 'cloud'.")

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/products")
    def list_products(
        name: str = Query(default=""),
        category: str = Query(default=""),
        services=Depends(select_services),
    ) -> list[dict[str, Any]]:
        products, _sales = services
        return products.list(name=name, category=category)

    @application.post("/products", status_code=status.HTTP_201_CREATED)
    def create_product(
        payload: ProductPayload, services=Depends(select_services)
    ) -> dict[str, int]:
        products, _sales = services
        try:
            product_id = products.create(payload.model_dump())
        except ValueError as error:
            raise _bad_request(error) from error
        return {"id": product_id}

    @application.put("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
    def update_product(
        product_id: int, payload: ProductPayload, services=Depends(select_services)
    ) -> Response:
        products, _sales = services
        if products.get(product_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado.")
        try:
            products.update(product_id, payload.model_dump())
        except ValueError as error:
            raise _bad_request(error) from error
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_product(product_id: int, services=Depends(select_services)) -> Response:
        products, _sales = services
        if products.get(product_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado.")
        try:
            products.delete(product_id)
        except ValueError as error:
            raise _bad_request(error) from error
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.get("/sales")
    def list_sales(services=Depends(select_services)) -> list[dict[str, Any]]:
        _products, sales = services
        return sales.list_sales()

    @application.post("/sales", status_code=status.HTTP_201_CREATED)
    def create_sale(payload: SalePayload, services=Depends(select_services)) -> dict[str, Any]:
        _products, sales = services
        plan = payload.payment_plan
        try:
            return sales.create_sale(
                [item.model_dump() for item in payload.items],
                payment_plan=(
                    {
                        "cantidad_cuotas": plan.cantidad_cuotas,
                        "frecuencia": plan.frecuencia,
                        "primer_vencimiento": plan.primer_vencimiento.isoformat(),
                    }
                    if plan is not None
                    else None
                ),
            )
        except ValueError as error:
            raise _bad_request(error) from error

    @application.post("/sales/{sale_id}/cancel", status_code=status.HTTP_204_NO_CONTENT)
    def cancel_sale(sale_id: int, services=Depends(select_services)) -> Response:
        _products, sales = services
        try:
            sales.cancel_sale(sale_id)
        except ValueError as error:
            raise _bad_request(error) from error
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.get("/sales/{sale_id}/payment-plan")
    def get_payment_plan(
        sale_id: int, services=Depends(select_services)
    ) -> dict[str, Any] | None:
        _products, sales = services
        return sales.get_payment_plan(sale_id)

    @application.post("/sales/{sale_id}/payments")
    def add_payment(
        sale_id: int, payload: PaymentPayload, services=Depends(select_services)
    ) -> dict[str, Any]:
        _products, sales = services
        try:
            return sales.add_payment(
                sale_id, payload.installment_number, payload.amount
            )
        except ValueError as error:
            raise _bad_request(error) from error

    @application.get("/stats/products")
    def product_stats(services=Depends(select_services)) -> list[dict[str, Any]]:
        _products, sales = services
        return sales.product_stats()

    @application.get("/stats/categories")
    def category_stats(services=Depends(select_services)) -> list[dict[str, Any]]:
        _products, sales = services
        return sales.category_stats()

    @application.get("/stats/prices")
    def price_stats(services=Depends(select_services)) -> list[dict[str, Any]]:
        _products, sales = services
        return sales.price_stats()

    @application.get("/stats/sizes")
    def size_stats(services=Depends(select_services)) -> list[dict[str, Any]]:
        _products, sales = services
        return sales.size_stats()

    @application.get("/stats/monthly")
    def monthly_stats(
        year: int = Query(ge=1, le=9998),
        month: int = Query(ge=1, le=12),
        services=Depends(select_services),
    ) -> dict[str, Any]:
        _products, sales = services
        try:
            return sales.monthly_stats(year, month)
        except ValueError as error:
            raise _bad_request(error) from error

    @application.get("/stats/monthly/history")
    def monthly_history_stats(services=Depends(select_services)) -> list[dict[str, Any]]:
        _products, sales = services
        return sales.monthly_history_stats()

    @application.post("/sync/local-to-cloud")
    def sync_local_to_cloud():
        try:
            return copy_local_to_cloud(local_store, cloud_config)
        except Exception as error:
            raise HTTPException(status_code=502, detail=f"No se pudo copiar a TiDB: {error}") from error

    @application.post("/sync/cloud-to-local")
    def sync_cloud_to_local():
        try:
            return copy_cloud_to_local(cloud_config, local_store)
        except Exception as error:
            raise HTTPException(status_code=502, detail=f"No se pudo cargar TiDB: {error}") from error

    @application.get("/cloud/tables/{table}")
    def cloud_table(table: str):
        if table not in TABLES:
            raise HTTPException(status_code=404, detail="No existe esa tabla de GedeNaz.")
        try:
            columns, rows = read_table(cloud_config, table)
            return {"columns": columns, "rows": rows}
        except Exception as error:
            raise HTTPException(status_code=502, detail=f"No se pudo consultar TiDB: {error}") from error

    return application


app = create_app()


if __name__ == "__main__":
    uvicorn.run("gedenaz.api:app", host="0.0.0.0", port=8000)
