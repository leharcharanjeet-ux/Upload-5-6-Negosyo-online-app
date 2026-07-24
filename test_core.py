import os
from pathlib import Path

TEST_DB = Path(__file__).parent / "test_negosyo.db"
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["JWT_SECRET"] = "test-secret-with-more-than-thirty-two-characters"

from fastapi.testclient import TestClient
from app.main import app


def login(client, username):
    response = client.post("/api/auth/login", json={"login": username, "password": "demo123"})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_borrower_core_flow():
    with TestClient(app) as client:
        token = login(client, "09171234567")
        dashboard = client.get("/api/dashboard", headers=auth(token))
        assert dashboard.status_code == 200
        assert dashboard.json()["type"] == "borrower"
        products = client.get("/api/loan-products", headers=auth(token)).json()
        assert len(products) == 8
        result = client.post("/api/loan-calculator", headers=auth(token), json={
            "product_id": products[0]["id"], "amount": 5000,
            "term_weeks": 9, "frequency": "weekly"
        })
        assert result.status_code == 200
        assert result.json()["total_repayment"] > 5000


def test_investor_cannot_access_borrower_applications():
    with TestClient(app) as client:
        token = login(client, "investor@56negosyo.demo")
        dashboard = client.get("/api/dashboard", headers=auth(token))
        assert dashboard.status_code == 200
        assert dashboard.json()["aggregated_only"] is True
        applications = client.get("/api/applications", headers=auth(token))
        assert applications.status_code == 403


def test_payment_idempotency():
    with TestClient(app) as client:
        token = login(client, "09171234567")
        loan = client.get("/api/loans", headers=auth(token)).json()[0]
        body = {
            "loan_id": loan["id"], "amount": 100,
            "channel": "e-wallet", "transaction_reference": "TEST-TXN-UNIQUE-001",
            "idempotency_key": "TEST-IDEMPOTENCY-001"
        }
        first = client.post("/api/payments", headers={**auth(token), "Idempotency-Key": body["idempotency_key"]}, json=body)
        second = client.post("/api/payments", headers={**auth(token), "Idempotency-Key": body["idempotency_key"]}, json=body)
        assert first.status_code == 201
        assert second.status_code == 201
        assert second.json()["duplicate_prevented"] is True
        assert first.json()["payment_id"] == second.json()["payment_id"]


def test_manager_can_view_branch_applications():
    with TestClient(app) as client:
        token = login(client, "manager@56negosyo.demo")
        response = client.get("/api/applications", headers=auth(token))
        assert response.status_code == 200
        assert len(response.json()) > 0


def test_short_term_rejected():
    with TestClient(app) as client:
        token = login(client, "09171234567")
        product = client.get("/api/loan-products", headers=auth(token)).json()[0]
        response = client.post("/api/loan-calculator", headers=auth(token), json={
            "product_id": product["id"], "amount": 5000, "term_weeks": 8, "frequency": "weekly"
        })
        assert response.status_code == 422


def test_privacy_and_public_deletion_requests():
    with TestClient(app) as client:
        token = login(client, "09171234567")
        private_request = client.post("/api/privacy/requests", headers=auth(token), json={
            "request_type": "access",
            "requester_name": "Maria Santos",
            "contact_value": "09171234567",
            "description": "Please provide a copy of my account data.",
            "retention_notice_acknowledged": True
        })
        assert private_request.status_code == 201, private_request.text
        public_request = client.post("/api/public/account-deletion", json={
            "requester_name": "Demo Requester",
            "contact_value": "demo@example.com",
            "description": "Please close this demonstration account.",
            "retention_notice_acknowledged": True
        })
        assert public_request.status_code == 201, public_request.text


def test_apr_includes_fixed_fee():
    with TestClient(app) as client:
        token = login(client, "09171234567")
        product = client.get("/api/loan-products", headers=auth(token)).json()[0]
        result = client.post("/api/loan-calculator", headers=auth(token), json={
            "product_id": product["id"], "amount": 5000, "term_weeks": 9, "frequency": "weekly"
        })
        assert result.status_code == 200
        body = result.json()
        assert body["annual_percentage_rate_percent"] >= body["nominal_annual_rate_percent"]
        assert body["fees"] > 0


def test_seed_products_respect_apr_cap_at_minimum_amount():
    with TestClient(app) as client:
        token = login(client, "09171234567")
        products = client.get("/api/loan-products", headers=auth(token)).json()
        for product in products:
            result = client.post("/api/loan-calculator", headers=auth(token), json={
                "product_id": product["id"],
                "amount": product["min_amount"],
                "term_weeks": product["default_term_weeks"],
                "frequency": product["repayment_frequency"],
            })
            assert result.status_code == 200, (product["name"], result.text)
            assert result.json()["annual_percentage_rate_percent"] <= 36.0


def test_public_mobile_connection_config():
    with TestClient(app) as client:
        health = client.get('/api/health')
        assert health.status_code == 200
        assert health.json()['api_version'] == '2.0'
        config = client.get('/api/mobile-config', headers={
            'X-Client-Version': '1.2.0',
            'X-Client-Platform': 'android',
        })
        assert config.status_code == 200
        body = config.json()
        assert body['service'] == '5-6 Negosyo'
        assert body['minimum_repayment_days'] == 63
        assert body['minimum_mobile_app_version'] == '1.2.0'
        assert body['maximum_apr_percent'] == 36.0


def test_capacitor_cors_allows_mobile_headers():
    with TestClient(app) as client:
        response = client.options('/api/mobile-config', headers={
            'Origin': 'capacitor://localhost',
            'Access-Control-Request-Method': 'GET',
            'Access-Control-Request-Headers': 'x-client-version,x-client-platform',
        })
        assert response.status_code == 200
        assert response.headers.get('access-control-allow-origin') == 'capacitor://localhost'
        allowed = response.headers.get('access-control-allow-headers', '').lower()
        assert 'x-client-version' in allowed
        assert 'x-client-platform' in allowed


def test_online_registration_flow():
    with TestClient(app) as client:
        mobile = "09189990001"
        otp_response = client.post("/api/auth/register/request-otp", json={"mobile": mobile})
        assert otp_response.status_code == 201, otp_response.text
        otp_body = otp_response.json()
        assert otp_body["demo_otp"] == "123456"
        registration = client.post("/api/auth/register/complete", json={
            "challenge_id": otp_body["challenge_id"],
            "otp": otp_body["demo_otp"],
            "mobile": mobile,
            "password": "secure-demo-123",
            "full_name": "Online Demo Borrower",
            "preferred_name": "Online",
            "birth_date": "1991-04-12",
            "barangay": "Poblacion",
            "city": "Makati City",
            "province": "Metro Manila",
            "postal_code": "1200",
            "business_name": "Online Demo Store",
            "business_category": "Sari-sari store",
            "business_address": "Poblacion, Makati City",
            "months_operating": 18,
            "estimated_monthly_sales": 32000,
            "estimated_business_expenses": 18000,
            "estimated_household_expenses": 7000,
            "essential_terms": True,
            "privacy_notice": True,
        })
        assert registration.status_code == 201, registration.text
        token = registration.json()["access_token"]
        dashboard = client.get("/api/dashboard", headers=auth(token))
        assert dashboard.status_code == 200
        assert dashboard.json()["borrower"]["identity_status"] == "pending"


def test_ready_endpoint_checks_database():
    with TestClient(app) as client:
        response = client.get("/api/ready")
        assert response.status_code == 200
        assert response.json()["database"] == "connected"


def test_otp_registration_fails_closed_when_provider_disabled(monkeypatch):
    import app.main as main_module
    monkeypatch.setattr(main_module, "OTP_PROVIDER_MODE", "disabled")
    with TestClient(app) as client:
        response = client.post("/api/auth/register/request-otp", json={"mobile": "09189990077"})
        assert response.status_code == 503
        assert "not configured" in response.json()["detail"].lower()
