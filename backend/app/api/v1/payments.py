"""Pro subscription payment endpoints (R1)."""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from pydantic import BaseModel, Field, model_validator

from app.api.deps import get_current_active_user, get_data_store
from app.core.config import get_settings
from app.db.base import IDataStore
from app.services.payment_service import (
    PaymentConfigurationError,
    PaymentGatewayError,
    PaymentNotFoundError,
    PaymentService,
    PaymentValidationError,
)

router = APIRouter(prefix="/payments")


class PaymentStartRequest(BaseModel):
    provider: Literal["bkash", "sslcommerz"]
    plan: Literal["monthly", "yearly"]
    phone: Optional[str] = Field(None, min_length=6, max_length=20, pattern=r"^[0-9+() \-]+$")
    address: Optional[str] = Field(None, min_length=1, max_length=50)
    city: Optional[str] = Field(None, min_length=1, max_length=50)
    postcode: Optional[str] = Field(None, min_length=1, max_length=30)
    country: Optional[str] = Field(None, min_length=2, max_length=50)

    @model_validator(mode="after")
    def require_sslcommerz_customer_details(self):
        if self.provider == "sslcommerz":
            required = {
                "phone": self.phone,
                "address": self.address,
                "city": self.city,
                "postcode": self.postcode,
                "country": self.country,
            }
            if any(not value or not value.strip() for value in required.values()):
                raise ValueError(
                    "SSLCOMMERZ requires phone, address, city, postcode, and country."
                )
        return self


def get_payment_service(
    data_store: IDataStore = Depends(get_data_store),
) -> PaymentService:
    return PaymentService(data_store, get_settings())


def _raise_payment_http_error(error: Exception) -> None:
    if isinstance(error, PaymentConfigurationError):
        code = status.HTTP_503_SERVICE_UNAVAILABLE
    elif isinstance(error, PaymentGatewayError):
        code = status.HTTP_502_BAD_GATEWAY
    elif isinstance(error, PaymentNotFoundError):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(error, PaymentValidationError):
        code = status.HTTP_400_BAD_REQUEST
    else:
        raise error
    raise HTTPException(status_code=code, detail=str(error)) from error


@router.post("/start", status_code=status.HTTP_201_CREATED)
async def start_payment(
    payload: PaymentStartRequest,
    user: dict = Depends(get_current_active_user),
    service: PaymentService = Depends(get_payment_service),
):
    customer = {
        key: getattr(payload, key)
        for key in ("phone", "address", "city", "postcode", "country")
        if getattr(payload, key) is not None
    }
    try:
        return await service.start_payment(
            user, payload.provider, payload.plan, customer
        )
    except (
        PaymentConfigurationError,
        PaymentGatewayError,
        PaymentValidationError,
    ) as exc:
        _raise_payment_http_error(exc)


@router.get("/{payment_id}")
async def get_payment_status(
    payment_id: str = Path(..., min_length=32, max_length=32, pattern=r"^[a-f0-9]{32}$"),
    user: dict = Depends(get_current_active_user),
    service: PaymentService = Depends(get_payment_service),
):
    try:
        return await service.get_payment_status(payment_id, user["id"])
    except (PaymentNotFoundError, PaymentValidationError) as exc:
        _raise_payment_http_error(exc)


@router.get("/bkash/callback/{order_id}")
async def bkash_callback(
    order_id: str = Path(..., min_length=32, max_length=32, pattern=r"^[a-f0-9]{32}$"),
    payment_id: str = Query(..., alias="paymentID", min_length=1, max_length=100),
    callback_status: str = Query(..., alias="status", min_length=1, max_length=20),
    service: PaymentService = Depends(get_payment_service),
):
    try:
        return await service.handle_bkash_callback(
            order_id, payment_id, callback_status
        )
    except (
        PaymentConfigurationError,
        PaymentGatewayError,
        PaymentNotFoundError,
        PaymentValidationError,
    ) as exc:
        _raise_payment_http_error(exc)


async def _handle_sslcommerz_request(
    request: Request,
    outcome: str,
    service: PaymentService,
):
    form = await request.form()
    notification = {key: str(value) for key, value in form.items()}
    try:
        return await service.handle_sslcommerz_notification(outcome, notification)
    except (
        PaymentConfigurationError,
        PaymentGatewayError,
        PaymentNotFoundError,
        PaymentValidationError,
    ) as exc:
        _raise_payment_http_error(exc)


@router.post("/sslcommerz/callback")
async def sslcommerz_callback(
    request: Request,
    outcome: Literal["success", "fail", "cancel"] = Query("success"),
    service: PaymentService = Depends(get_payment_service),
):
    return await _handle_sslcommerz_request(request, outcome, service)


@router.post("/sslcommerz/webhook", status_code=status.HTTP_200_OK)
async def sslcommerz_webhook(
    request: Request,
    service: PaymentService = Depends(get_payment_service),
):
    return await _handle_sslcommerz_request(request, "ipn", service)
