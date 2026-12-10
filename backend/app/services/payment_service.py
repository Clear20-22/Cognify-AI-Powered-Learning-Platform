"""Sandbox payment orchestration for Pro subscriptions (R1)."""

import asyncio
import calendar
import json
import threading
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from app.core.config import get_settings
from app.db.base import IDataStore


BKASH_API_BASE = "https://tokenized.sandbox.bka.sh/v2/tokenized-checkout"
SSLCOMMERZ_API_BASE = "https://sandbox.sslcommerz.com"
PAYMENT_PLANS = {
    "monthly": (Decimal("299.00"), 1),
    "yearly": (Decimal("2499.00"), 12),
}

_bkash_token_cache: Dict[Tuple[str, str, str, str], Tuple[str, float]] = {}
_bkash_token_lock = threading.Lock()


class PaymentError(Exception):
    """Base error for payment flow failures."""


class PaymentConfigurationError(PaymentError):
    """Required sandbox configuration is missing or invalid."""


class PaymentGatewayError(PaymentError):
    """A payment provider request failed."""


class PaymentNotFoundError(PaymentError):
    """A payment does not exist or is not accessible."""


class PaymentValidationError(PaymentError):
    """A provider callback did not match the stored payment."""


class PaymentService:
    def __init__(self, data_store: IDataStore, settings=None):
        self.data_store = data_store
        self.settings = settings or get_settings()

    async def start_payment(
        self,
        user: Dict[str, Any],
        provider: str,
        plan: str,
        customer: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        if plan not in PAYMENT_PLANS:
            raise PaymentValidationError("Unsupported subscription plan.")
        if provider not in {"bkash", "sslcommerz"}:
            raise PaymentValidationError("Unsupported payment provider.")

        if provider == "bkash":
            self._require_bkash_configuration()
        else:
            self._require_sslcommerz_configuration()

        amount = PAYMENT_PLANS[plan][0]
        payment_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc).isoformat()
        payment = {
            "id": payment_id,
            "user_id": user["id"],
            "provider": provider,
            "plan": plan,
            "amount": format(amount, ".2f"),
            "currency": "BDT",
            "status": "pending",
            "created_at": now,
        }
        await self.data_store.add_payment(payment_id, payment)

        try:
            if provider == "bkash":
                redirect_url, provider_payment_id = await self._create_bkash_payment(
                    payment, user
                )
            else:
                redirect_url, provider_payment_id = await self._create_sslcommerz_payment(
                    payment, user, customer or {}
                )
        except PaymentError:
            await self.data_store.transition_payment(
                payment_id,
                ["pending"],
                {"status": "failed", "failure_reason": "gateway_initialization_failed"},
            )
            raise

        await self.data_store.update_payment(
            payment_id,
            {
                "provider_payment_id": provider_payment_id,
                "gateway_url": redirect_url,
            },
        )
        return {
            "payment_id": payment_id,
            "provider": provider,
            "plan": plan,
            "amount": format(amount, ".2f"),
            "currency": "BDT",
            "status": "pending",
            "redirect_url": redirect_url,
        }

    async def get_payment_status(self, payment_id: str, user_id: str) -> Dict[str, Any]:
        payment = await self.data_store.get_payment(payment_id)
        if payment is None or payment.get("user_id") != user_id:
            raise PaymentNotFoundError("Payment not found.")
        return self._public_payment(payment)

    async def handle_bkash_callback(
        self, order_id: str, provider_payment_id: str, callback_status: str
    ) -> Dict[str, Any]:
        payment = await self._get_provider_payment(order_id, "bkash")
        if payment.get("provider_payment_id") != provider_payment_id:
            raise PaymentValidationError("bKash payment reference does not match.")
        status_value = callback_status.strip().lower()

        if payment.get("status") == "completed":
            await self._sync_subscription(payment)
            return self._public_payment(payment)
        if status_value in {"cancel", "cancelled"}:
            updated = await self.data_store.transition_payment(
                order_id, ["pending"], {"status": "cancelled"}
            )
            return self._public_payment(updated or payment)
        if status_value != "success":
            updated = await self.data_store.transition_payment(
                order_id, ["pending"], {"status": "failed"}
            )
            return self._public_payment(updated or payment)
        if payment.get("status") != "pending":
            return self._public_payment(payment)

        token = await self._get_bkash_token()
        result = await self._request_json(
            "POST",
            f"{BKASH_API_BASE}/payment/execute",
            {
                "Authorization": token,
                "X-App-Key": self._secret("BKASH_SANDBOX_APP_KEY"),
                "Content-Type": "application/json",
            },
            json.dumps({"paymentId": provider_payment_id}).encode("utf-8"),
        )
        if (
            result.get("transactionStatus") != "Completed"
            or result.get("paymentId") != provider_payment_id
            or result.get("merchantInvoiceNumber") != order_id
            or result.get("currency") != "BDT"
            or not self._amount_matches(result.get("amount"), payment["amount"])
        ):
            raise PaymentValidationError("bKash payment verification failed.")

        return await self._complete_payment(
            payment, result.get("trxId", provider_payment_id)
        )

    async def handle_sslcommerz_notification(
        self, outcome: str, notification: Dict[str, Any]
    ) -> Dict[str, Any]:
        payment_id = str(notification.get("tran_id", "")).strip()
        payment = await self._get_provider_payment(payment_id, "sslcommerz")
        normalized_outcome = outcome.strip().lower()

        if payment.get("status") == "completed":
            await self._sync_subscription(payment)
            return self._public_payment(payment)
        if normalized_outcome in {"fail", "failed"}:
            updated = await self.data_store.transition_payment(
                payment_id, ["pending"], {"status": "failed"}
            )
            return self._public_payment(updated or payment)
        if normalized_outcome in {"cancel", "cancelled"}:
            updated = await self.data_store.transition_payment(
                payment_id, ["pending"], {"status": "cancelled"}
            )
            return self._public_payment(updated or payment)
        if normalized_outcome == "ipn":
            provider_status = str(notification.get("status", "")).upper()
            if provider_status in {"FAILED", "CANCELLED", "EXPIRED", "UNATTEMPTED"}:
                status_value = "cancelled" if provider_status == "CANCELLED" else "failed"
                updated = await self.data_store.transition_payment(
                    payment_id, ["pending"], {"status": status_value}
                )
                return self._public_payment(updated or payment)
            if provider_status not in {"VALID", "VALIDATED"}:
                raise PaymentValidationError("Unsupported SSLCOMMERZ IPN status.")
        if normalized_outcome not in {"success", "ipn"}:
            raise PaymentValidationError("Unsupported payment callback outcome.")
        if payment.get("status") != "pending":
            return self._public_payment(payment)

        validation_id = str(notification.get("val_id", "")).strip()
        if not validation_id or len(validation_id) > 50:
            raise PaymentValidationError("Missing SSLCOMMERZ validation ID.")
        validation = await self._validate_sslcommerz_payment(validation_id)

        if validation.get("status") not in {"VALID", "VALIDATED"}:
            await self.data_store.transition_payment(
                payment_id, ["pending"], {"status": "failed"}
            )
            return self._public_payment(
                await self.data_store.get_payment(payment_id) or payment
            )

        if (
            validation.get("tran_id") != payment_id
            or validation.get("currency") != "BDT"
            or not self._amount_matches(validation.get("amount"), payment["amount"])
        ):
            updated = await self.data_store.transition_payment(
                payment_id,
                ["pending"],
                {"status": "review", "failure_reason": "provider_validation_mismatch"},
            )
            return self._public_payment(updated or payment)

        if str(validation.get("risk_level", "0")) == "1":
            updated = await self.data_store.transition_payment(
                payment_id, ["pending"], {"status": "review"}
            )
            return self._public_payment(updated or payment)

        return await self._complete_payment(payment, validation.get("bank_tran_id", payment_id))

    async def _create_bkash_payment(
        self, payment: Dict[str, Any], user: Dict[str, Any]
    ) -> Tuple[str, str]:
        token = await self._get_bkash_token()
        callback_url = self._callback_url(
            f"/api/payments/bkash/callback/{payment['id']}"
        )
        result = await self._request_json(
            "POST",
            f"{BKASH_API_BASE}/payment/create",
            {
                "Authorization": token,
                "X-App-Key": self._secret("BKASH_SANDBOX_APP_KEY"),
                "Content-Type": "application/json",
            },
            json.dumps(
                {
                    "payerReference": user["id"],
                    "callbackURL": callback_url,
                    "amount": payment["amount"],
                    "currency": "BDT",
                    "intent": "sale",
                    "merchantInvoiceNumber": payment["id"],
                }
            ).encode("utf-8"),
        )
        redirect_url = result.get("bkashURL") or result.get("bKashURL")
        provider_payment_id = result.get("paymentID") or result.get("paymentId")
        parsed_url = urlparse(redirect_url or "")
        if (
            not provider_payment_id
            or parsed_url.scheme != "https"
            or parsed_url.hostname != "sandbox.payment.bkash.com"
        ):
            raise PaymentGatewayError("bKash returned an invalid checkout response.")
        return redirect_url, str(provider_payment_id)

    async def _create_sslcommerz_payment(
        self,
        payment: Dict[str, Any],
        user: Dict[str, Any],
        customer: Dict[str, str],
    ) -> Tuple[str, str]:
        callback_path = "/api/payments/sslcommerz/callback"
        payload = {
            "store_id": self.settings.SSLCOMMERZ_SANDBOX_STORE_ID,
            "store_passwd": self._secret("SSLCOMMERZ_SANDBOX_STORE_PASSWORD"),
            "total_amount": payment["amount"],
            "currency": "BDT",
            "tran_id": payment["id"],
            "success_url": self._callback_url(callback_path, {"outcome": "success"}),
            "fail_url": self._callback_url(callback_path, {"outcome": "fail"}),
            "cancel_url": self._callback_url(callback_path, {"outcome": "cancel"}),
            "ipn_url": self._callback_url("/api/payments/sslcommerz/webhook"),
            "product_category": "education",
            "product_name": "Cognify Pro Subscription",
            "product_profile": "non-physical-goods",
            "cus_name": str(user.get("full_name") or "Cognify user")[:50],
            "cus_email": str(user["email"])[:50],
            "cus_add1": customer["address"][:50],
            "cus_city": customer["city"][:50],
            "cus_postcode": customer["postcode"][:30],
            "cus_country": customer["country"][:50],
            "cus_phone": customer["phone"][:20],
            "shipping_method": "NO",
            "num_of_item": "1",
        }
        result = await self._request_json(
            "POST",
            f"{SSLCOMMERZ_API_BASE}/gwprocess/v4/api.php",
            {"Content-Type": "application/x-www-form-urlencoded"},
            urlencode(payload).encode("utf-8"),
        )
        redirect_url = result.get("GatewayPageURL")
        provider_payment_id = result.get("sessionkey")
        parsed_url = urlparse(redirect_url or "")
        if (
            result.get("status") != "SUCCESS"
            or not provider_payment_id
            or parsed_url.scheme != "https"
            or parsed_url.hostname != "sandbox.sslcommerz.com"
        ):
            raise PaymentGatewayError("SSLCOMMERZ returned an invalid checkout response.")
        return redirect_url, str(provider_payment_id)

    async def _validate_sslcommerz_payment(self, validation_id: str) -> Dict[str, Any]:
        store_id = self.settings.SSLCOMMERZ_SANDBOX_STORE_ID
        store_password = self._secret("SSLCOMMERZ_SANDBOX_STORE_PASSWORD")
        query = urlencode(
            {
                "val_id": validation_id,
                "store_id": store_id,
                "store_passwd": store_password,
                "format": "json",
            }
        )
        return await self._request_json(
            "GET",
            f"{SSLCOMMERZ_API_BASE}/validator/api/validationserverAPI.php?{query}",
            {"Accept": "application/json"},
        )

    async def _get_bkash_token(self) -> str:
        return await asyncio.to_thread(self._get_bkash_token_sync)

    def _get_bkash_token_sync(self) -> str:
        username = self.settings.BKASH_SANDBOX_USERNAME
        password = self._secret("BKASH_SANDBOX_PASSWORD")
        app_key = self._secret("BKASH_SANDBOX_APP_KEY")
        app_secret = self._secret("BKASH_SANDBOX_APP_SECRET")
        if not all((username, password, app_key, app_secret)):
            raise PaymentConfigurationError("bKash sandbox credentials are not configured.")

        cache_key = (username, password, app_key, app_secret)
        now = time.monotonic()
        with _bkash_token_lock:
            cached = _bkash_token_cache.get(cache_key)
            if cached and cached[1] > now:
                return cached[0]

            result = self._request_json_sync(
                "POST",
                f"{BKASH_API_BASE}/auth/grant-token",
                {
                    "username": username,
                    "password": password,
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json.dumps(
                    {"app_key": app_key, "app_secret": app_secret}
                ).encode("utf-8"),
            )
            token = result.get("id_token")
            if not token:
                raise PaymentGatewayError("bKash did not return an access token.")
            try:
                expires_in = int(result.get("expires_in", 3600))
            except (TypeError, ValueError) as exc:
                raise PaymentGatewayError("bKash returned an invalid token expiry.") from exc
            _bkash_token_cache[cache_key] = (
                str(token),
                now + max(expires_in - 60, 60),
            )
            return str(token)

    async def _request_json(
        self,
        method: str,
        url: str,
        headers: Dict[str, str],
        body: Optional[bytes] = None,
    ) -> Dict[str, Any]:
        return await asyncio.to_thread(
            self._request_json_sync, method, url, headers, body
        )

    @staticmethod
    def _request_json_sync(
        method: str,
        url: str,
        headers: Dict[str, str],
        body: Optional[bytes] = None,
    ) -> Dict[str, Any]:
        request = Request(url, data=body, headers=headers, method=method)
        try:
            with urlopen(request, timeout=30) as response:
                response_body = response.read(1_000_001)
        except HTTPError as exc:
            raise PaymentGatewayError(
                f"Payment gateway returned HTTP {exc.code}."
            ) from None
        except (URLError, TimeoutError, OSError):
            raise PaymentGatewayError("Payment gateway request failed.") from None

        if len(response_body) > 1_000_000:
            raise PaymentGatewayError("Payment gateway response was too large.")
        try:
            result = json.loads(response_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PaymentGatewayError("Payment gateway returned invalid JSON.") from exc
        if not isinstance(result, dict):
            raise PaymentGatewayError("Payment gateway returned an invalid response.")
        return result

    async def _complete_payment(
        self, payment: Dict[str, Any], provider_transaction_id: str
    ) -> Dict[str, Any]:
        payment_id = payment["id"]
        if payment.get("status") == "completed":
            await self._sync_subscription(payment)
            return self._public_payment(payment)

        user = await self.data_store.get_user(payment["user_id"])
        if user is None:
            raise PaymentNotFoundError("Payment account no longer exists.")
        completed_at = datetime.now(timezone.utc)
        expires_at = self._subscription_expiry(user, payment["plan"], completed_at)
        updated = await self.data_store.transition_payment(
            payment_id,
            ["pending"],
            {
                "status": "completed",
                "provider_transaction_id": str(provider_transaction_id),
                "completed_at": completed_at.isoformat(),
                "subscription_expires_at": expires_at.isoformat(),
            },
        )
        if updated is None or updated.get("status") != "completed":
            raise PaymentValidationError("Payment is no longer pending.")
        await self._sync_subscription(updated)
        return self._public_payment(updated)

    async def _sync_subscription(self, payment: Dict[str, Any]) -> None:
        expires_at = payment.get("subscription_expires_at")
        if not expires_at:
            raise PaymentValidationError("Completed payment is missing its subscription period.")
        # A replayed callback for an older payment must never shorten a newer subscription.
        user = await self.data_store.get_user(payment["user_id"])
        if user is None:
            raise PaymentNotFoundError("Payment account no longer exists.")
        if user.get("plan") == "pro" and user.get("subscription_payment_id") != payment["id"]:
            current = self._as_utc(user.get("subscription_expires_at"))
            if current is not None and current >= self._as_utc(expires_at):
                return
        updated_user = await self.data_store.update_user(
            payment["user_id"],
            {
                "plan": "pro",
                "subscription_expires_at": expires_at,
                "subscription_payment_id": payment["id"],
            },
        )
        if updated_user is None:
            raise PaymentNotFoundError("Payment account no longer exists.")

    @staticmethod
    def _as_utc(value: Any) -> Optional[datetime]:
        if not value:
            return None
        try:
            dt = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
        except ValueError:
            return None
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    @staticmethod
    def _subscription_expiry(
        user: Dict[str, Any], plan: str, completed_at: datetime
    ) -> datetime:
        expiry_value = user.get("subscription_expires_at")
        start = completed_at
        if expiry_value:
            try:
                expiry = (
                    expiry_value
                    if isinstance(expiry_value, datetime)
                    else datetime.fromisoformat(str(expiry_value))
                )
            except ValueError as exc:
                raise PaymentValidationError(
                    "Existing subscription expiry is invalid."
                ) from exc
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)
            if expiry > completed_at:
                start = expiry.astimezone(timezone.utc)

        months = PAYMENT_PLANS[plan][1]
        month_index = start.month - 1 + months
        year = start.year + month_index // 12
        month = month_index % 12 + 1
        day = min(start.day, calendar.monthrange(year, month)[1])
        return start.replace(year=year, month=month, day=day)

    async def _get_provider_payment(
        self, payment_id: str, provider: str
    ) -> Dict[str, Any]:
        if (
            len(payment_id) != 32
            or any(character not in "0123456789abcdef" for character in payment_id)
        ):
            raise PaymentValidationError("Missing payment reference.")
        payment = await self.data_store.get_payment(payment_id)
        if payment is None or payment.get("provider") != provider:
            raise PaymentNotFoundError("Payment not found.")
        return payment

    def _require_bkash_configuration(self) -> None:
        if not all(
            (
                self.settings.BKASH_SANDBOX_USERNAME,
                self._secret("BKASH_SANDBOX_PASSWORD"),
                self._secret("BKASH_SANDBOX_APP_KEY"),
                self._secret("BKASH_SANDBOX_APP_SECRET"),
            )
        ):
            raise PaymentConfigurationError("bKash sandbox credentials are not configured.")
        self._callback_base_url()

    def _require_sslcommerz_configuration(self) -> None:
        if not all(
            (
                self.settings.SSLCOMMERZ_SANDBOX_STORE_ID,
                self._secret("SSLCOMMERZ_SANDBOX_STORE_PASSWORD"),
            )
        ):
            raise PaymentConfigurationError(
                "SSLCOMMERZ sandbox credentials are not configured."
            )
        self._callback_base_url()

    def _callback_url(self, path: str, query: Optional[Dict[str, str]] = None) -> str:
        base_url = self._callback_base_url()
        url = f"{base_url}{path}"
        if query:
            url = f"{url}?{urlencode(query)}"
        return url

    def _callback_base_url(self) -> str:
        value = (self.settings.PAYMENT_CALLBACK_BASE_URL or "").strip().rstrip("/")
        parsed = urlparse(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise PaymentConfigurationError(
                "PAYMENT_CALLBACK_BASE_URL must be an HTTPS URL."
            )
        return value

    def _secret(self, setting_name: str) -> Optional[str]:
        value = getattr(self.settings, setting_name, None)
        if value is None:
            return None
        return value.get_secret_value() if hasattr(value, "get_secret_value") else str(value)

    @staticmethod
    def _amount_matches(actual: Any, expected: str) -> bool:
        try:
            return Decimal(str(actual)).quantize(Decimal("0.01")) == Decimal(
                expected
            ).quantize(Decimal("0.01"))
        except (InvalidOperation, TypeError, ValueError):
            return False

    @staticmethod
    def _public_payment(payment: Dict[str, Any]) -> Dict[str, Any]:
        return {
            key: payment[key]
            for key in (
                "id",
                "provider",
                "plan",
                "amount",
                "currency",
                "status",
                "created_at",
                "completed_at",
                "subscription_expires_at",
            )
            if key in payment
        }
