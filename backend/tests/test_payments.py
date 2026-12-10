import json
from types import SimpleNamespace
from urllib.parse import parse_qs

import pytest
from pydantic import SecretStr

from app.db.init_db import InMemoryDataStore
from app.services.payment_service import (
    PaymentConfigurationError,
    PaymentNotFoundError,
    PaymentService,
    PaymentValidationError,
)


class SandboxSettings:
    BKASH_SANDBOX_USERNAME = "sandbox-user"
    BKASH_SANDBOX_PASSWORD = SecretStr("sandbox-password")
    BKASH_SANDBOX_APP_KEY = SecretStr("sandbox-app-key")
    BKASH_SANDBOX_APP_SECRET = SecretStr("sandbox-app-secret")
    SSLCOMMERZ_SANDBOX_STORE_ID = "sandbox-store"
    SSLCOMMERZ_SANDBOX_STORE_PASSWORD = SecretStr("sandbox-store-password")
    PAYMENT_CALLBACK_BASE_URL = "https://payments.example.test"


def payment_record(payment_id, provider="sslcommerz"):
    return {
        "id": payment_id,
        "user_id": "student-1",
        "provider": provider,
        "plan": "monthly",
        "amount": "299.00",
        "currency": "BDT",
        "status": "pending",
        "created_at": "2026-12-08T00:00:00+00:00",
    }


@pytest.mark.asyncio
async def test_payment_start_uses_fixed_server_side_plan_price(monkeypatch):
    store = InMemoryDataStore()
    service = PaymentService(store, SandboxSettings())
    calls = []

    async def fake_token():
        return "sandbox-token"

    async def fake_request(method, url, headers, body=None):
        calls.append((method, url, headers, json.loads(body.decode("utf-8"))))
        return {
            "paymentID": "provider-payment-1",
            "bkashURL": "https://sandbox.payment.bkash.com/checkout",
        }

    monkeypatch.setattr(service, "_get_bkash_token", fake_token)
    monkeypatch.setattr(service, "_request_json", fake_request)

    result = await service.start_payment(
        {"id": "student-1", "email": "student@example.test"},
        "bkash",
        "monthly",
    )

    assert result["amount"] == "299.00"
    assert result["currency"] == "BDT"
    assert result["status"] == "pending"
    assert result["redirect_url"] == "https://sandbox.payment.bkash.com/checkout"
    assert calls[0][3]["amount"] == "299.00"
    assert calls[0][3]["merchantInvoiceNumber"] == result["payment_id"]
    assert calls[0][3]["callbackURL"].endswith(
        f"/api/payments/bkash/callback/{result['payment_id']}"
    )
    assert (await store.get_payment(result["payment_id"]))["provider_payment_id"] == "provider-payment-1"


@pytest.mark.asyncio
async def test_sslcommerz_start_uses_sandbox_and_customer_fields(monkeypatch):
    store = InMemoryDataStore()
    service = PaymentService(store, SandboxSettings())
    calls = []

    async def fake_request(method, url, headers, body=None):
        calls.append((method, url, parse_qs(body.decode("utf-8"))))
        return {
            "status": "SUCCESS",
            "sessionkey": "session-1",
            "GatewayPageURL": "https://sandbox.sslcommerz.com/gwprocess/v4/gw.php?Q=1",
        }

    monkeypatch.setattr(service, "_request_json", fake_request)
    result = await service.start_payment(
        {"id": "student-1", "email": "student@example.com", "full_name": "Student"},
        "sslcommerz",
        "yearly",
        {
            "phone": "+8801700000000",
            "address": "1 Main Street",
            "city": "Dhaka",
            "postcode": "1200",
            "country": "Bangladesh",
        },
    )

    assert calls[0][0] == "POST"
    assert calls[0][1] == "https://sandbox.sslcommerz.com/gwprocess/v4/api.php"
    assert calls[0][2]["total_amount"] == ["2499.00"]
    assert calls[0][2]["currency"] == ["BDT"]
    assert calls[0][2]["cus_phone"] == ["+8801700000000"]
    assert result["redirect_url"].startswith("https://sandbox.sslcommerz.com/")


@pytest.mark.asyncio
async def test_missing_sandbox_credentials_fail_explicitly():
    store = InMemoryDataStore()
    settings = SimpleNamespace(
        BKASH_SANDBOX_USERNAME=None,
        BKASH_SANDBOX_PASSWORD=None,
        BKASH_SANDBOX_APP_KEY=None,
        BKASH_SANDBOX_APP_SECRET=None,
        SSLCOMMERZ_SANDBOX_STORE_ID=None,
        SSLCOMMERZ_SANDBOX_STORE_PASSWORD=None,
        PAYMENT_CALLBACK_BASE_URL=None,
    )
    service = PaymentService(store, settings)

    with pytest.raises(PaymentConfigurationError):
        await service.start_payment(
            {"id": "student-1"}, "bkash", "monthly"
        )
    assert store.payments == {}


@pytest.mark.asyncio
async def test_sslcommerz_callback_verifies_amount_and_activates_once(monkeypatch):
    store = InMemoryDataStore()
    await store.add_user("student-1", {"email": "student@example.test"})
    payment_id = "a" * 32
    await store.add_payment(payment_id, payment_record(payment_id))
    service = PaymentService(store, SandboxSettings())

    async def valid_transaction(validation_id):
        assert validation_id == "validation-1"
        return {
            "status": "VALID",
            "tran_id": payment_id,
            "amount": "299.00",
            "currency": "BDT",
            "bank_tran_id": "bank-transaction-1",
            "risk_level": "0",
        }

    monkeypatch.setattr(service, "_validate_sslcommerz_payment", valid_transaction)
    notification = {"tran_id": payment_id, "val_id": "validation-1"}
    first = await service.handle_sslcommerz_notification("success", notification)
    expiry = first["subscription_expires_at"]
    second = await service.handle_sslcommerz_notification("ipn", notification)

    user = await store.get_user("student-1")
    assert first["status"] == "completed"
    assert second["subscription_expires_at"] == expiry
    assert user["plan"] == "pro"
    assert user["subscription_expires_at"] == expiry
    assert user["subscription_payment_id"] == payment_id


@pytest.mark.asyncio
async def test_sslcommerz_amount_mismatch_never_grants_pro(monkeypatch):
    store = InMemoryDataStore()
    await store.add_user("student-1", {"email": "student@example.test"})
    payment_id = "b" * 32
    await store.add_payment(payment_id, payment_record(payment_id))
    service = PaymentService(store, SandboxSettings())

    async def mismatched_transaction(validation_id):
        return {
            "status": "VALID",
            "tran_id": payment_id,
            "amount": "1.00",
            "currency": "BDT",
            "risk_level": "0",
        }

    monkeypatch.setattr(service, "_validate_sslcommerz_payment", mismatched_transaction)
    result = await service.handle_sslcommerz_notification(
        "success", {"tran_id": payment_id, "val_id": "validation-2"}
    )

    assert result["status"] == "review"
    assert "plan" not in await store.get_user("student-1")


@pytest.mark.asyncio
async def test_sslcommerz_failed_ipn_does_not_call_validation(monkeypatch):
    store = InMemoryDataStore()
    await store.add_user("student-1", {"email": "student@example.com"})
    payment_id = "e" * 32
    await store.add_payment(payment_id, payment_record(payment_id))
    service = PaymentService(store, SandboxSettings())

    async def unexpected_validation(validation_id):
        raise AssertionError("failed IPNs must not be sent to transaction validation")

    monkeypatch.setattr(service, "_validate_sslcommerz_payment", unexpected_validation)
    result = await service.handle_sslcommerz_notification(
        "ipn", {"tran_id": payment_id, "status": "FAILED"}
    )

    assert result["status"] == "failed"
    assert "plan" not in await store.get_user("student-1")


@pytest.mark.asyncio
async def test_bkash_callback_requires_provider_verified_invoice(monkeypatch):
    store = InMemoryDataStore()
    await store.add_user("student-1", {"email": "student@example.test"})
    payment_id = "c" * 32
    record = payment_record(payment_id, provider="bkash")
    record["provider_payment_id"] = "provider-payment-1"
    await store.add_payment(payment_id, record)
    service = PaymentService(store, SandboxSettings())

    async def fake_token():
        return "sandbox-token"

    async def mismatched_execute(method, url, headers, body=None):
        return {
            "paymentId": "provider-payment-1",
            "merchantInvoiceNumber": "another-invoice",
            "transactionStatus": "Completed",
            "amount": "299.00",
            "currency": "BDT",
            "trxId": "provider-transaction-1",
        }

    monkeypatch.setattr(service, "_get_bkash_token", fake_token)
    monkeypatch.setattr(service, "_request_json", mismatched_execute)

    with pytest.raises(PaymentValidationError):
        await service.handle_bkash_callback(
            payment_id, "provider-payment-1", "success"
        )
    assert "plan" not in await store.get_user("student-1")


def test_payment_api_requires_auth_and_rejects_missing_ssl_details(test_client):
    response = test_client.post(
        "/api/payments/start",
        json={"provider": "bkash", "plan": "monthly"},
    )
    assert response.status_code == 401

    signup = test_client.post(
        "/api/auth/signup",
        json={
            "email": "payment-student@test.com",
            "password": "SecurePass123",
            "fullName": "Payment Student",
            "role": "student",
        },
    )
    assert signup.status_code == 200, signup.text
    headers = {"Authorization": f"Bearer {signup.json()['access_token']}"}

    invalid_ssl_request = test_client.post(
        "/api/payments/start",
        json={"provider": "sslcommerz", "plan": "monthly"},
        headers=headers,
    )
    assert invalid_ssl_request.status_code == 422

    missing_configuration = test_client.post(
        "/api/payments/start",
        json={"provider": "bkash", "plan": "monthly"},
        headers=headers,
    )
    assert missing_configuration.status_code == 503


@pytest.mark.asyncio
async def test_payment_status_is_private_to_the_owner():
    store = InMemoryDataStore()
    payment_id = "d" * 32
    await store.add_payment(payment_id, payment_record(payment_id))
    service = PaymentService(store, SandboxSettings())

    with pytest.raises(PaymentNotFoundError):
        await service.get_payment_status(payment_id, "another-student")


@pytest.mark.asyncio
async def test_replaying_an_older_payment_never_shortens_a_newer_subscription(monkeypatch):
    store = InMemoryDataStore()
    await store.add_user("student-1", {"email": "student@example.test"})
    service = PaymentService(store, SandboxSettings())
    first_id, second_id = "a" * 32, "b" * 32
    for pid in (first_id, second_id):
        await store.add_payment(pid, payment_record(pid))

    async def valid_transaction(validation_id):
        pid = validation_id.split(":")[0]
        return {"status": "VALID", "tran_id": pid, "amount": "299.00", "currency": "BDT",
                "bank_tran_id": f"bank-{pid[:4]}", "risk_level": "0"}

    monkeypatch.setattr(service, "_validate_sslcommerz_payment", valid_transaction)
    first = await service.handle_sslcommerz_notification(
        "success", {"tran_id": first_id, "val_id": f"{first_id}:v"})
    second = await service.handle_sslcommerz_notification(
        "success", {"tran_id": second_id, "val_id": f"{second_id}:v"})
    assert second["subscription_expires_at"] > first["subscription_expires_at"]

    # Old callback link opened again.
    await service.handle_sslcommerz_notification(
        "success", {"tran_id": first_id, "val_id": f"{first_id}:v"})

    user = await store.get_user("student-1")
    assert user["subscription_expires_at"] == second["subscription_expires_at"]
    assert user["subscription_payment_id"] == second_id
