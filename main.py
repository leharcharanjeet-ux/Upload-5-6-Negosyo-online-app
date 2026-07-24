from __future__ import annotations

import math
import os
import time
import threading
from collections import defaultdict, deque
from contextlib import asynccontextmanager
import secrets
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request, UploadFile, File, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .database import Base, SessionLocal, engine, get_db
from .models import (
    AuditLog, Branch, BorrowerProfile, Business, Complaint, ExpenseEntry, HardshipRequest,
    Installment, Loan, LoanApplication, LoanOffer, LoanProduct, Payment, SalesEntry,
    PrivacyRequest, RegistrationOtp, SupportTicket, User
)
from .schemas import (
    ApplicationCreate, BusinessEntry, CalculatorRequest, ComplaintCreate, HardshipCreate,
    LoginRequest, OfferAcceptRequest, PaymentCreate, PrivacyRequestCreate, PublicDeletionRequest, RegistrationCompleteRequest, RegistrationOtpRequest, ReviewRequest, TicketCreate
)
from .security import client_ip, create_access_token, get_current_user, hash_password, require_roles, verify_password
from .seed import seed_database

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=False)
STATIC_DIR = BASE_DIR / "static"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
APP_ENV = os.getenv("APP_ENV", "development").lower()
SEED_DEMO_DATA = os.getenv("SEED_DEMO_DATA", "true").lower() == "true"
ALLOW_MOCK_FINANCIAL_OPERATIONS = os.getenv("ALLOW_MOCK_FINANCIAL_OPERATIONS", "true" if APP_ENV != "production" else "false").lower() == "true"
MAX_APR_PERCENT = Decimal(os.getenv("MAX_APR_PERCENT", "36.00"))
CORS_ORIGINS = [item.strip() for item in os.getenv("CORS_ORIGINS", "http://localhost:8000,http://localhost:5173,capacitor://localhost,http://localhost").split(",") if item.strip()]
ALLOWED_HOSTS = [item.strip() for item in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",") if item.strip()]
LEGAL_ENTITY = os.getenv("LEGAL_ENTITY", "").strip()
SUPPORT_URL = os.getenv("SUPPORT_URL", "").strip()
PRIVACY_URL = os.getenv("PRIVACY_URL", "").strip()
ACCOUNT_DELETION_URL = os.getenv("ACCOUNT_DELETION_URL", "").strip()
MOBILE_API_VERSION = os.getenv("MOBILE_API_VERSION", "2.0")
MIN_MOBILE_APP_VERSION = os.getenv("MIN_MOBILE_APP_VERSION", "1.2.0")
MAINTENANCE_MODE = os.getenv("MAINTENANCE_MODE", "false").lower() == "true"
SERVE_WEB_APP = os.getenv("SERVE_WEB_APP", "true" if APP_ENV != "production" else "false").lower() == "true"
DEMO_OTP_ENABLED = os.getenv("DEMO_OTP_ENABLED", "true" if APP_ENV != "production" else "false").lower() == "true"
OTP_PROVIDER_MODE = os.getenv("OTP_PROVIDER_MODE", "mock" if APP_ENV != "production" else "disabled").lower()
DEFAULT_BRANCH_CODE = os.getenv("DEFAULT_BRANCH_CODE", "MKT").strip()
_rate_buckets: dict[str, deque[float]] = defaultdict(deque)
_rate_lock = threading.Lock()

def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if APP_ENV == "production" and os.getenv("JWT_SECRET", "change-this-demo-secret-before-production") == "change-this-demo-secret-before-production":
        raise RuntimeError("JWT_SECRET must be replaced before production startup")
    if APP_ENV != "production":
        Base.metadata.create_all(bind=engine)
    if SEED_DEMO_DATA:
        with SessionLocal() as db:
            seed_database(db)
    yield


docs_url = None if APP_ENV == "production" and os.getenv("ENABLE_API_DOCS", "false").lower() != "true" else "/api/docs"
redoc_url = None if docs_url is None else "/api/redoc"
app = FastAPI(title="5-6 Negosyo API", version="2.0.0", docs_url=docs_url, redoc_url=redoc_url, lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Client-Version", "X-Client-Platform"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=(), contacts=()"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self' https: http://localhost:* http://127.0.0.1:*"
    response.headers["X-API-Version"] = MOBILE_API_VERSION
    if APP_ENV == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.get("/api/health", include_in_schema=False)
def health():
    return {
        "status": "maintenance" if MAINTENANCE_MODE else "ok",
        "service": "5-6-negosyo-api",
        "environment": APP_ENV,
        "api_version": MOBILE_API_VERSION,
    }


@app.get("/api/ready", include_in_schema=False)
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(select(func.count(User.id))).scalar_one()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database is not ready") from exc
    return {"status": "ready", "database": "connected", "web_app": SERVE_WEB_APP}


@app.get("/api/mobile-config", include_in_schema=False)
def mobile_config():
    """Public, non-secret compatibility and support configuration for mobile clients."""
    return {
        "service": "5-6 Negosyo",
        "environment": APP_ENV,
        "api_version": MOBILE_API_VERSION,
        "minimum_mobile_app_version": MIN_MOBILE_APP_VERSION,
        "maintenance_mode": MAINTENANCE_MODE,
        "legal_entity": LEGAL_ENTITY or None,
        "support_url": SUPPORT_URL or None,
        "privacy_url": PRIVACY_URL or None,
        "account_deletion_url": ACCOUNT_DELETION_URL or None,
        "minimum_repayment_days": 63,
        "maximum_apr_percent": float(MAX_APR_PERCENT),
        "web_registration_enabled": SERVE_WEB_APP,
        "demo_otp_enabled": DEMO_OTP_ENABLED,
        "otp_provider_mode": OTP_PROVIDER_MODE,
    }


def money(value: Decimal | float | int) -> float:
    return float(Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def audit(db: Session, request: Request, actor: User | None, action: str, entity_type: str, entity_id: str | None = None, details: str = "") -> None:
    db.add(AuditLog(actor_user_id=actor.id if actor else None, action=action, entity_type=entity_type, entity_id=entity_id, details=details[:4000], ip_address=client_ip(request)))




def enforce_rate_limit(request: Request, bucket: str, limit: int, window_seconds: int) -> None:
    """Process-local safety net. Production ingress must also apply distributed rate limits."""
    key = f"{bucket}:{client_ip(request) or 'unknown'}"
    now = time.monotonic()
    with _rate_lock:
        entries = _rate_buckets[key]
        while entries and entries[0] <= now - window_seconds:
            entries.popleft()
        if len(entries) >= limit:
            raise HTTPException(status_code=429, detail="Too many requests. Please wait and try again.")
        entries.append(now)


def user_payload(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "full_name": user.full_name,
        "preferred_name": user.preferred_name,
        "role": user.role,
        "email": user.email,
        "mobile": user.mobile,
        "branch_id": user.branch_id,
    }


def get_borrower_for_user(db: Session, user: User) -> BorrowerProfile:
    borrower = db.scalar(select(BorrowerProfile).where(BorrowerProfile.user_id == user.id, BorrowerProfile.deleted_at.is_(None)))
    if not borrower:
        raise HTTPException(404, "Borrower profile not found")
    return borrower


def ensure_borrower_access(user: User, borrower: BorrowerProfile) -> None:
    if user.role == "borrower" and borrower.user_id != user.id:
        raise HTTPException(403, "You may access only your own records")
    if user.role == "agent" and borrower.assigned_agent_id != user.id:
        raise HTTPException(403, "This borrower is not assigned to you")
    if user.role in {"manager", "finance", "support", "risk"} and user.branch_id and borrower.branch_id != user.branch_id:
        raise HTTPException(403, "This record belongs to another branch")
    if user.role == "investor":
        raise HTTPException(403, "Investor accounts may access only aggregate reports")


def next_reference(prefix: str) -> str:
    return f"{prefix}-{utcnow():%Y%m%d}-{secrets.token_hex(3).upper()}"


def estimated_apr_including_fees(amount_received: Decimal, total_repayment: Decimal, payment_count: int, frequency: str) -> Decimal:
    """Estimate nominal APR from equal end-of-period payments, including financed fees."""
    principal = float(amount_received)
    payment = float(total_repayment) / payment_count
    if principal <= 0 or payment_count <= 0 or payment * payment_count <= principal:
        return Decimal("0.00")

    def present_value(periodic_rate: float) -> float:
        if periodic_rate <= 1e-12:
            return payment * payment_count
        return payment * (1 - (1 + periodic_rate) ** (-payment_count)) / periodic_rate

    low, high = 0.0, 1.0
    while present_value(high) > principal and high < 128:
        high *= 2
    for _ in range(100):
        mid = (low + high) / 2
        if present_value(mid) > principal:
            low = mid
        else:
            high = mid
    periods_per_year = {"daily": 365, "weekly": 52, "biweekly": 26, "monthly": 12}[frequency]
    nominal_apr = ((low + high) / 2) * periods_per_year * 100
    return Decimal(str(nominal_apr)).quantize(Decimal("0.01"))


def calculate_offer(product: LoanProduct, amount: Decimal, term_weeks: int, frequency: str) -> dict[str, Any]:
    if term_weeks < 9:
        raise HTTPException(422, "Repayment term must be at least 9 weeks (63 days) for this store build")
    if amount < product.min_amount or amount > product.max_amount:
        raise HTTPException(422, f"Amount must be between {money(product.min_amount)} and {money(product.max_amount)}")
    periodic_map = {"daily": 7, "weekly": 1, "biweekly": 0.5, "monthly": 12/52}
    payment_count = max(1, math.ceil(term_weeks * periodic_map[frequency]))
    term_years = Decimal(term_weeks) / Decimal(52)
    financing_charge = (amount * product.annual_rate * term_years).quantize(Decimal("0.01"))
    fees = Decimal(product.service_fee)
    amount_received = amount
    total = amount + financing_charge + fees
    per_payment = (total / payment_count).quantize(Decimal("0.01"))
    effective_cost = ((total - amount_received) / amount_received * Decimal(100)).quantize(Decimal("0.01"))
    apr_including_fees = estimated_apr_including_fees(amount_received, total, payment_count, frequency)
    if apr_including_fees > MAX_APR_PERCENT:
        raise HTTPException(422, f"This pricing would exceed the configured maximum APR of {MAX_APR_PERCENT}%, including fees")
    first_payment_date = date.today() + timedelta(days={"daily":1,"weekly":7,"biweekly":14,"monthly":30}[frequency])
    return {
        "amount_requested": money(amount), "amount_received": money(amount_received),
        "financing_charge": money(financing_charge), "fees": money(fees),
        "total_repayment": money(total), "payment_count": payment_count,
        "payment_amount": money(per_payment), "frequency": frequency,
        "term_weeks": term_weeks, "nominal_annual_rate_percent": float((product.annual_rate * Decimal(100)).quantize(Decimal("0.01"))), "annual_percentage_rate_percent": float(apr_including_fees), "effective_borrowing_cost_percent": float(effective_cost),
        "first_payment_date": str(first_payment_date),
        "early_payment_rule": "No hidden early-payment fee in this demonstration. Production terms require legal approval.",
        "late_payment_rule": "Contact support early. Any permitted charge must be disclosed and approved; harassment is prohibited.",
        "estimate_only": True,
    }


@app.post("/api/auth/register/request-otp", status_code=201)
def request_registration_otp(payload: RegistrationOtpRequest, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, "registration-otp", 5, 600)
    if OTP_PROVIDER_MODE == "disabled":
        raise HTTPException(503, "Mobile verification is not configured. Please contact support.")
    if OTP_PROVIDER_MODE != "mock":
        raise HTTPException(503, "The configured OTP provider is not implemented in this build")
    mobile = payload.mobile.replace("+63", "0", 1) if payload.mobile.startswith("+63") else payload.mobile
    if db.scalar(select(User.id).where(User.mobile == mobile)):
        raise HTTPException(409, "This mobile number already has an account")
    otp = "123456" if DEMO_OTP_ENABLED else f"{secrets.randbelow(1_000_000):06d}"
    challenge = RegistrationOtp(
        mobile=mobile, otp_hash=hash_password(otp), expires_at=utcnow() + timedelta(minutes=10)
    )
    db.add(challenge)
    db.flush()
    audit(db, request, None, "registration_otp_requested", "registration_otp", challenge.id, f"mobile={mobile[:4]}•••{mobile[-4:]}")
    db.commit()
    response = {
        "challenge_id": challenge.id,
        "expires_in_seconds": 600,
        "message": "OTP sent. Do not share it with anyone.",
    }
    if DEMO_OTP_ENABLED:
        response["demo_otp"] = otp
        response["demo_notice"] = "Demonstration OTP only. Connect an approved SMS provider before real use."
    return response


@app.post("/api/auth/register/complete", status_code=201)
def complete_registration(payload: RegistrationCompleteRequest, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, "registration-complete", 10, 600)
    mobile = payload.mobile.replace("+63", "0", 1) if payload.mobile.startswith("+63") else payload.mobile
    if db.scalar(select(User.id).where(User.mobile == mobile)):
        raise HTTPException(409, "This mobile number already has an account")
    challenge = db.get(RegistrationOtp, payload.challenge_id)
    if not challenge or challenge.mobile != mobile or challenge.used_at is not None:
        raise HTTPException(400, "OTP challenge is invalid or already used")
    if challenge.expires_at < utcnow():
        raise HTTPException(400, "OTP expired. Request a new code")
    if challenge.attempts >= 5:
        raise HTTPException(429, "Too many incorrect OTP attempts")
    if not verify_password(payload.otp, challenge.otp_hash):
        challenge.attempts += 1
        db.commit()
        raise HTTPException(400, "Incorrect OTP")
    branch = db.scalar(select(Branch).where(Branch.code == DEFAULT_BRANCH_CODE, Branch.deleted_at.is_(None)))
    if not branch:
        branch = db.scalar(select(Branch).where(Branch.deleted_at.is_(None)).order_by(Branch.created_at))
    if not branch:
        raise HTTPException(503, "Registration is temporarily unavailable because no branch is configured")
    assigned_agent = db.scalar(select(User).where(User.role == "agent", User.branch_id == branch.id, User.is_active.is_(True)).order_by(User.created_at))
    user = User(
        mobile=mobile, full_name=payload.full_name.strip(), preferred_name=(payload.preferred_name or payload.full_name.split()[0]).strip(),
        role="borrower", password_hash=hash_password(payload.password), branch_id=branch.id, status="active"
    )
    db.add(user)
    db.flush()
    borrower = BorrowerProfile(
        user_id=user.id, borrower_no=f"BR-{datetime.now(UTC).strftime('%y%m%d')}-{secrets.randbelow(90000)+10000}",
        birth_date=payload.birth_date, barangay=payload.barangay.strip(), city=payload.city.strip(),
        province=payload.province.strip(), postal_code=payload.postal_code, identity_status="pending",
        assigned_agent_id=assigned_agent.id if assigned_agent else None, branch_id=branch.id,
        demo_data=APP_ENV != "production", status="active"
    )
    db.add(borrower)
    db.flush()
    business = Business(
        borrower_id=borrower.id, name=payload.business_name.strip(), category=payload.business_category.strip(),
        address=payload.business_address.strip(), months_operating=payload.months_operating, workers=1,
        estimated_monthly_sales=payload.estimated_monthly_sales,
        estimated_business_expenses=payload.estimated_business_expenses,
        estimated_household_expenses=payload.estimated_household_expenses, status="active"
    )
    db.add(business)
    challenge.verified_at = utcnow()
    challenge.used_at = utcnow()
    audit(db, request, user, "borrower_registered", "borrower_profile", borrower.id, "Required terms and privacy notice accepted; identity verification pending")
    db.commit()
    db.refresh(user)
    return {"access_token": create_access_token(user), "token_type": "bearer", "user": user_payload(user), "borrower_no": borrower.borrower_no}


@app.post("/api/auth/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, "login", 10, 60)
    login_value = payload.login.strip().lower()
    user = db.scalar(select(User).where(or_(func.lower(User.email) == login_value, User.mobile == payload.login.strip())))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid login details")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is inactive")
    user.last_login_at = utcnow()
    token = create_access_token(user)
    audit(db, request, user, "login", "user", user.id, "Successful login")
    db.commit()
    return {"access_token": token, "token_type": "bearer", "expires_in_hours": 8, "user": user_payload(user)}


@app.get("/api/me")
def me(user: User = Depends(get_current_user)):
    return user_payload(user)


@app.get("/api/loan-products")
def loan_products(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(LoanProduct).where(LoanProduct.status == "active", LoanProduct.deleted_at.is_(None)).order_by(LoanProduct.min_amount)).all()
    return [{
        "id": p.id, "code": p.code, "name": p.name, "description": p.description,
        "min_amount": money(p.min_amount), "max_amount": money(p.max_amount),
        "annual_rate": float(p.annual_rate), "nominal_annual_rate_percent": float((p.annual_rate * Decimal(100)).quantize(Decimal("0.01"))), "service_fee": money(p.service_fee),
        "default_term_weeks": p.default_term_weeks, "repayment_frequency": p.repayment_frequency,
        "eligibility_summary": p.eligibility_summary,
    } for p in rows]


@app.post("/api/loan-calculator")
def calculator(payload: CalculatorRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    product = db.get(LoanProduct, payload.product_id)
    if not product or product.status != "active":
        raise HTTPException(404, "Loan product not found")
    return calculate_offer(product, Decimal(payload.amount), payload.term_weeks, payload.frequency)


@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role == "borrower":
        borrower = get_borrower_for_user(db, user)
        business = db.scalar(select(Business).where(Business.borrower_id == borrower.id))
        active_loan = db.scalar(select(Loan).where(Loan.borrower_id == borrower.id, Loan.status.in_(["active", "overdue"])).order_by(Loan.created_at.desc()))
        next_installment = None
        payments = []
        if active_loan:
            next_installment = db.scalar(select(Installment).where(Installment.loan_id == active_loan.id, Installment.amount_paid < Installment.amount_due).order_by(Installment.due_date))
            payment_rows = db.scalars(select(Payment).where(Payment.loan_id == active_loan.id).order_by(Payment.paid_at.desc()).limit(5)).all()
            payments = [{"id": p.id, "payment_no": p.payment_no, "amount": money(p.amount), "channel": p.channel, "status": p.status, "paid_at": p.paid_at.isoformat(), "reference": p.transaction_reference} for p in payment_rows]
        recent_application = db.scalar(select(LoanApplication).where(LoanApplication.borrower_id == borrower.id).order_by(LoanApplication.created_at.desc()))
        today_30 = date.today() - timedelta(days=30)
        sales_total = db.scalar(select(func.coalesce(func.sum(SalesEntry.amount), 0)).where(SalesEntry.borrower_id == borrower.id, SalesEntry.entry_date >= today_30))
        expenses_total = db.scalar(select(func.coalesce(func.sum(ExpenseEntry.amount), 0)).where(ExpenseEntry.borrower_id == borrower.id, ExpenseEntry.entry_date >= today_30))
        return {
            "type": "borrower", "borrower": {"borrower_no": borrower.borrower_no, "name": user.full_name, "preferred_name": user.preferred_name, "identity_status": borrower.identity_status, "location": f"{borrower.barangay}, {borrower.city}"},
            "business": {"name": business.name, "category": business.category} if business else None,
            "active_loan": None if not active_loan else {"id": active_loan.id, "loan_no": active_loan.loan_no, "original_amount": money(active_loan.original_amount), "total_repayment": money(active_loan.total_repayment), "balance": money(active_loan.balance), "status": active_loan.status, "next_payment": None if not next_installment else {"amount": money(next_installment.amount_due-next_installment.amount_paid), "due_date": str(next_installment.due_date), "status": next_installment.status}},
            "application": None if not recent_application else {"id": recent_application.id, "application_no": recent_application.application_no, "amount": money(recent_application.requested_amount), "status": recent_application.status, "risk_category": recent_application.risk_category},
            "business_summary": {"sales_30_days": money(sales_total), "expenses_30_days": money(expenses_total), "estimated_profit": money(Decimal(sales_total)-Decimal(expenses_total))},
            "recent_payments": payments,
        }

    query = select(BorrowerProfile)
    if user.role in {"agent", "manager", "finance", "support", "risk"} and user.branch_id:
        query = query.where(BorrowerProfile.branch_id == user.branch_id)
    if user.role == "agent":
        query = query.where(BorrowerProfile.assigned_agent_id == user.id)
    borrower_ids = [b.id for b in db.scalars(query).all()]
    loan_query = select(Loan).where(Loan.borrower_id.in_(borrower_ids)) if borrower_ids else select(Loan).where(False)
    loans = db.scalars(loan_query).all()
    applications_query = select(LoanApplication).where(LoanApplication.borrower_id.in_(borrower_ids)) if borrower_ids else select(LoanApplication).where(False)
    applications = db.scalars(applications_query).all()
    metrics = {
        "active_borrowers": len(borrower_ids),
        "active_loans": sum(1 for l in loans if l.status == "active"),
        "overdue_loans": sum(1 for l in loans if l.status == "overdue"),
        "portfolio_balance": money(sum((l.balance for l in loans), Decimal(0))),
        "applications_pending": sum(1 for a in applications if a.status not in {"approved", "declined", "withdrawn", "disbursed"}),
        "complaints_open": db.scalar(select(func.count()).select_from(Complaint).where(Complaint.status.notin_(["closed", "resolved"]))) or 0,
        "support_open": db.scalar(select(func.count()).select_from(SupportTicket).where(SupportTicket.status.notin_(["closed", "resolved"]))) or 0,
    }
    if user.role == "investor":
        return {"type": "investor", "aggregated_only": True, "metrics": metrics}
    return {"type": "staff", "role": user.role, "metrics": metrics}


@app.get("/api/applications")
def list_applications(search: str | None = None, application_status: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = select(LoanApplication).join(BorrowerProfile)
    if user.role == "borrower":
        borrower = get_borrower_for_user(db, user)
        q = q.where(LoanApplication.borrower_id == borrower.id)
    elif user.role == "agent":
        q = q.where(BorrowerProfile.assigned_agent_id == user.id)
    elif user.role in {"manager", "finance", "support", "risk"} and user.branch_id:
        q = q.where(LoanApplication.branch_id == user.branch_id)
    elif user.role == "investor":
        raise HTTPException(403, "Investor accounts may access only aggregate reports")
    if application_status:
        q = q.where(LoanApplication.status == application_status)
    if search:
        q = q.where(LoanApplication.application_no.ilike(f"%{search}%"))
    rows = db.scalars(q.order_by(LoanApplication.created_at.desc()).limit(100)).all()
    result = []
    for a in rows:
        borrower_user = a.borrower.user
        result.append({"id": a.id, "application_no": a.application_no, "borrower_name": borrower_user.full_name, "borrower_no": a.borrower.borrower_no, "product": a.product.name, "requested_amount": money(a.requested_amount), "status": a.status, "risk_category": a.risk_category, "affordability_score": a.affordability_score, "created_at": a.created_at.isoformat()})
    return result


@app.post("/api/applications", status_code=201)
def create_application(payload: ApplicationCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles("borrower"))):
    borrower = get_borrower_for_user(db, user)
    product = db.get(LoanProduct, payload.product_id)
    if not product or product.status != "active":
        raise HTTPException(404, "Loan product not found")
    if payload.requested_amount < product.min_amount or payload.requested_amount > product.max_amount:
        raise HTTPException(422, "Requested amount is outside the product limits")
    free_cash_flow = payload.monthly_sales - payload.monthly_business_expenses - payload.monthly_household_expenses - payload.existing_debt_payments
    max_affordable = max(Decimal(0), free_cash_flow * Decimal("0.25"))
    weekly_estimate = calculate_offer(product, payload.requested_amount, product.default_term_weeks, payload.preferred_schedule)["payment_amount"]
    monthly_equivalent = Decimal(str(weekly_estimate)) * (Decimal("4.33") if payload.preferred_schedule == "weekly" else Decimal(1))
    debt_ratio = (payload.existing_debt_payments / payload.monthly_sales) if payload.monthly_sales else Decimal(1)
    if free_cash_flow <= 0 or monthly_equivalent > max_affordable or debt_ratio > Decimal("0.35"):
        risk, score = "high", 40
    elif debt_ratio > Decimal("0.20") or payload.requested_amount > free_cash_flow * Decimal(2):
        risk, score = "moderate", 62
    else:
        risk, score = "low", 82
    reasons = [
        f"Estimated monthly free cash flow: PHP {money(free_cash_flow):,.2f}.",
        f"Maximum affordable payment rule: 25% of free cash flow (PHP {money(max_affordable):,.2f}).",
        f"Existing debt-to-sales ratio: {float(debt_ratio*100):.1f}%.",
        "A human reviewer must verify documents, identity, business activity, and possible over-indebtedness.",
    ]
    application = LoanApplication(
        application_no=next_reference("APP"), borrower_id=borrower.id, product_id=product.id,
        requested_amount=payload.requested_amount, purpose=payload.purpose,
        preferred_schedule=payload.preferred_schedule, expected_source=payload.expected_source,
        monthly_sales=payload.monthly_sales, monthly_business_expenses=payload.monthly_business_expenses,
        monthly_household_expenses=payload.monthly_household_expenses, existing_debt_payments=payload.existing_debt_payments,
        free_cash_flow=free_cash_flow, max_affordable_payment=max_affordable,
        affordability_score=score, risk_category=risk, recommendation_reasons="\n".join(reasons),
        branch_id=borrower.branch_id, status="submitted",
    )
    db.add(application)
    db.flush()
    audit(db, request, user, "application_submitted", "loan_application", application.id, f"Requested PHP {money(application.requested_amount):,.2f}; risk recommendation {risk}")
    db.commit()
    return {"id": application.id, "application_no": application.application_no, "status": application.status, "risk_category": risk, "affordability_score": score, "reasons": reasons}


@app.get("/api/applications/{application_id}")
def application_detail(application_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    application = db.get(LoanApplication, application_id)
    if not application:
        raise HTTPException(404, "Application not found")
    ensure_borrower_access(user, application.borrower)
    offer = db.scalar(select(LoanOffer).where(LoanOffer.application_id == application.id))
    return {
        "id": application.id, "application_no": application.application_no,
        "borrower": {"name": application.borrower.user.full_name, "borrower_no": application.borrower.borrower_no, "identity_status": application.borrower.identity_status},
        "product": {"id": application.product.id, "name": application.product.name},
        "requested_amount": money(application.requested_amount), "purpose": application.purpose,
        "status": application.status, "monthly_sales": money(application.monthly_sales),
        "business_expenses": money(application.monthly_business_expenses), "household_expenses": money(application.monthly_household_expenses),
        "existing_debt_payments": money(application.existing_debt_payments), "free_cash_flow": money(application.free_cash_flow),
        "max_affordable_payment": money(application.max_affordable_payment), "affordability_score": application.affordability_score,
        "risk_category": application.risk_category, "recommendation_reasons": application.recommendation_reasons.splitlines(),
        "decision_reason": application.decision_reason,
        "offer": None if not offer else {"id": offer.id, "approved_amount": money(offer.approved_amount), "amount_received": money(offer.amount_received), "financing_charge": money(offer.financing_charge), "fees": money(offer.fees), "total_repayment": money(offer.total_repayment), "payment_count": offer.payment_count, "payment_amount": money(offer.payment_amount), "frequency": offer.frequency, "term_weeks": offer.term_weeks, "annual_percentage_rate_percent": money(offer.apr_percent), "first_payment_date": str(offer.first_payment_date), "expires_at": offer.expires_at.isoformat(), "status": offer.status, "accepted_at": offer.accepted_at.isoformat() if offer.accepted_at else None},
    }


@app.patch("/api/applications/{application_id}/review")
def review_application(application_id: str, payload: ReviewRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles("manager", "risk", "admin"))):
    application = db.get(LoanApplication, application_id)
    if not application:
        raise HTTPException(404, "Application not found")
    ensure_borrower_access(user, application.borrower)
    if payload.decision in {"approved", "approved_adjusted"}:
        if application.risk_category == "high" and user.role == "manager":
            raise HTTPException(422, "High-risk applications require risk officer or administrator review")
        approved = payload.approved_amount or application.requested_amount
        if payload.decision == "approved_adjusted" and payload.approved_amount is None:
            raise HTTPException(422, "Adjusted approval requires an approved amount")
        if approved > application.product.max_amount or approved < application.product.min_amount:
            raise HTTPException(422, "Approved amount is outside product limits")
        calc = calculate_offer(application.product, approved, application.product.default_term_weeks, application.preferred_schedule)
        offer = db.scalar(select(LoanOffer).where(LoanOffer.application_id == application.id))
        if not offer:
            offer = LoanOffer(application_id=application.id, approved_amount=approved, amount_received=Decimal(str(calc["amount_received"])), financing_charge=Decimal(str(calc["financing_charge"])), fees=Decimal(str(calc["fees"])), total_repayment=Decimal(str(calc["total_repayment"])), payment_count=calc["payment_count"], payment_amount=Decimal(str(calc["payment_amount"])), frequency=calc["frequency"], term_weeks=calc["term_weeks"], apr_percent=Decimal(str(calc["annual_percentage_rate_percent"])), first_payment_date=date.fromisoformat(calc["first_payment_date"]), expires_at=utcnow()+timedelta(days=7), status="available")
            db.add(offer)
        else:
            offer.approved_amount = approved
            offer.amount_received = Decimal(str(calc["amount_received"]))
            offer.financing_charge = Decimal(str(calc["financing_charge"]))
            offer.fees = Decimal(str(calc["fees"]))
            offer.total_repayment = Decimal(str(calc["total_repayment"]))
            offer.payment_count = calc["payment_count"]
            offer.payment_amount = Decimal(str(calc["payment_amount"]))
            offer.frequency = calc["frequency"]
            offer.term_weeks = calc["term_weeks"]
            offer.apr_percent = Decimal(str(calc["annual_percentage_rate_percent"]))
            offer.first_payment_date = date.fromisoformat(calc["first_payment_date"])
            offer.expires_at = utcnow()+timedelta(days=7)
            offer.status = "available"
        application.status = "approved_with_adjusted_amount" if payload.decision == "approved_adjusted" else "approved"
    else:
        application.status = payload.decision
    application.decision_reason = payload.reason
    application.reviewer_id = user.id
    audit(db, request, user, "application_reviewed", "loan_application", application.id, f"Decision: {payload.decision}. Reason: {payload.reason}")
    db.commit()
    return {"application_id": application.id, "status": application.status, "decision_reason": application.decision_reason}


@app.post("/api/offers/{offer_id}/accept")
def accept_offer(offer_id: str, payload: OfferAcceptRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles("borrower"))):
    if not ALLOW_MOCK_FINANCIAL_OPERATIONS:
        raise HTTPException(503, "Digital acceptance and disbursement provider is not configured")
    if not all([payload.reviewed_cost, payload.reviewed_schedule, payload.understands_late_payment, payload.voluntary_agreement]):
        raise HTTPException(422, "All required confirmations must be checked")
    if payload.otp != "123456":
        raise HTTPException(422, "Invalid demonstration OTP")
    offer = db.get(LoanOffer, offer_id)
    if not offer:
        raise HTTPException(404, "Offer not found")
    borrower = get_borrower_for_user(db, user)
    if offer.application.borrower_id != borrower.id:
        raise HTTPException(403, "You may access only your own offer")
    existing_loan = db.scalar(select(Loan).where(Loan.borrower_id == borrower.id, Loan.status.in_(["active", "overdue"])))
    if existing_loan:
        raise HTTPException(422, "An existing active or overdue loan requires a new affordability review before another disbursement")
    if offer.expires_at < utcnow():
        offer.status = "expired"
        db.commit()
        raise HTTPException(410, "This offer has expired. Request a refreshed offer.")
    if offer.accepted_at:
        return {"status": "already_accepted", "offer_id": offer.id}
    offer.accepted_at = utcnow()
    offer.acceptance_language = payload.language
    offer.otp_reference = next_reference("OTP")
    offer.status = "accepted"
    offer.application.status = "accepted"
    loan = Loan(loan_no=next_reference("LN"), borrower_id=borrower.id, offer_id=offer.id, original_amount=offer.approved_amount, total_repayment=offer.total_repayment, balance=offer.total_repayment, frequency=offer.frequency, disbursed_at=utcnow(), branch_id=borrower.branch_id, status="active")
    db.add(loan)
    db.flush()
    interval_days = {"daily":1, "weekly":7, "biweekly":14, "monthly":30}[offer.frequency]
    for n in range(1, offer.payment_count + 1):
        db.add(Installment(loan_id=loan.id, installment_no=n, due_date=date.today()+timedelta(days=n*interval_days), amount_due=offer.payment_amount, amount_paid=0, status="upcoming"))
    audit(db, request, user, "loan_offer_accepted", "loan_offer", offer.id, f"Accepted voluntarily in {payload.language}; mock disbursement created")
    db.commit()
    return {"status": "accepted", "loan_id": loan.id, "loan_no": loan.loan_no, "mock_disbursement": True}


@app.get("/api/loans")
def list_loans(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = select(Loan).join(BorrowerProfile)
    if user.role == "borrower":
        borrower = get_borrower_for_user(db, user)
        q = q.where(Loan.borrower_id == borrower.id)
    elif user.role == "agent":
        q = q.where(BorrowerProfile.assigned_agent_id == user.id)
    elif user.role in {"manager", "finance", "support", "risk"} and user.branch_id:
        q = q.where(Loan.branch_id == user.branch_id)
    elif user.role == "investor":
        raise HTTPException(403, "Investor accounts may access only aggregate reports")
    rows = db.scalars(q.order_by(Loan.created_at.desc()).limit(200)).all()
    return [{"id": l.id, "loan_no": l.loan_no, "borrower_name": l.borrower.user.full_name, "borrower_no": l.borrower.borrower_no, "original_amount": money(l.original_amount), "total_repayment": money(l.total_repayment), "balance": money(l.balance), "frequency": l.frequency, "status": l.status, "disbursed_at": l.disbursed_at.isoformat() if l.disbursed_at else None} for l in rows]


@app.get("/api/loans/{loan_id}/schedule")
def repayment_schedule(loan_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    loan = db.get(Loan, loan_id)
    if not loan:
        raise HTTPException(404, "Loan not found")
    ensure_borrower_access(user, loan.borrower)
    rows = db.scalars(select(Installment).where(Installment.loan_id == loan.id).order_by(Installment.installment_no)).all()
    return {"loan_no": loan.loan_no, "balance": money(loan.balance), "installments": [{"id": i.id, "number": i.installment_no, "due_date": str(i.due_date), "amount_due": money(i.amount_due), "amount_paid": money(i.amount_paid), "status": i.status} for i in rows]}


@app.post("/api/payments", status_code=201)
def create_payment(payload: PaymentCreate, request: Request, idempotency_header: str | None = Header(default=None, alias="Idempotency-Key"), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not ALLOW_MOCK_FINANCIAL_OPERATIONS:
        raise HTTPException(503, "Payment provider is not configured")
    key = idempotency_header or payload.idempotency_key
    existing = db.scalar(select(Payment).where(Payment.idempotency_key == key))
    if existing:
        return {"duplicate_prevented": True, "payment_id": existing.id, "payment_no": existing.payment_no, "status": existing.status}
    loan = db.get(Loan, payload.loan_id)
    if not loan:
        raise HTTPException(404, "Loan not found")
    ensure_borrower_access(user, loan.borrower)
    if payload.amount > loan.balance:
        raise HTTPException(422, "Payment exceeds the remaining balance")
    if db.scalar(select(Payment).where(Payment.transaction_reference == payload.transaction_reference)):
        raise HTTPException(409, "Transaction reference has already been used")
    payment = Payment(payment_no=next_reference("PAY"), loan_id=loan.id, borrower_id=loan.borrower_id, amount=payload.amount, fee=0, channel=payload.channel, transaction_reference=payload.transaction_reference, idempotency_key=key, received_by_id=user.id if user.role != "borrower" else None, status="confirmed")
    db.add(payment)
    loan.balance = max(Decimal(0), loan.balance - payload.amount)
    remaining = Decimal(payload.amount)
    installments = db.scalars(select(Installment).where(Installment.loan_id == loan.id, Installment.amount_paid < Installment.amount_due).order_by(Installment.due_date)).all()
    for inst in installments:
        if remaining <= 0:
            break
        due = inst.amount_due - inst.amount_paid
        applied = min(due, remaining)
        inst.amount_paid += applied
        remaining -= applied
        if inst.amount_paid >= inst.amount_due:
            inst.status = "paid"
            inst.paid_at = utcnow()
    if loan.balance <= 0:
        loan.status = "completed"
    audit(db, request, user, "payment_confirmed", "payment", payment.id, f"PHP {money(payload.amount):,.2f} via {payload.channel}; reference {payload.transaction_reference}")
    db.commit()
    return {"duplicate_prevented": False, "payment_id": payment.id, "payment_no": payment.payment_no, "status": payment.status, "amount": money(payment.amount), "remaining_balance": money(loan.balance)}


@app.get("/api/payments/{payment_id}/receipt")
def payment_receipt(payment_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = db.get(Payment, payment_id)
    if not p:
        raise HTTPException(404, "Payment not found")
    ensure_borrower_access(user, p.loan.borrower)
    next_inst = db.scalar(select(Installment).where(Installment.loan_id == p.loan_id, Installment.amount_paid < Installment.amount_due).order_by(Installment.due_date))
    return {"receipt_title": "5-6 Negosyo Digital Receipt", "borrower_name": p.loan.borrower.user.full_name, "loan_reference": p.loan.loan_no, "payment_reference": p.payment_no, "transaction_reference": p.transaction_reference, "amount_paid": money(p.amount), "fee": money(p.fee), "channel": p.channel, "paid_at": p.paid_at.isoformat(), "status": p.status, "remaining_balance": money(p.loan.balance), "next_payment_date": str(next_inst.due_date) if next_inst else None, "demo_notice": "Demonstration receipt only; not an official receipt for a real financial transaction."}


@app.get("/api/business/summary")
def business_summary(db: Session = Depends(get_db), user: User = Depends(require_roles("borrower"))):
    borrower = get_borrower_for_user(db, user)
    sales = db.scalar(select(func.coalesce(func.sum(SalesEntry.amount), 0)).where(SalesEntry.borrower_id == borrower.id))
    expenses = db.scalar(select(func.coalesce(func.sum(ExpenseEntry.amount), 0)).where(ExpenseEntry.borrower_id == borrower.id))
    count_days = max(1, db.scalar(select(func.count(func.distinct(SalesEntry.entry_date))).where(SalesEntry.borrower_id == borrower.id)) or 1)
    return {"total_sales": money(sales), "total_expenses": money(expenses), "estimated_profit": money(Decimal(sales)-Decimal(expenses)), "average_daily_sales": money(Decimal(sales)/count_days), "estimate_notice": "Profit is an estimate based only on information entered."}


@app.post("/api/business/sales", status_code=201)
def add_sale(payload: BusinessEntry, request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles("borrower"))):
    borrower = get_borrower_for_user(db, user)
    row = SalesEntry(borrower_id=borrower.id, entry_date=payload.entry_date, amount=payload.amount, category=payload.category, notes=payload.notes, status="recorded")
    db.add(row); db.flush(); audit(db, request, user, "sales_entry_created", "sales_entry", row.id, f"PHP {money(payload.amount):,.2f}"); db.commit()
    return {"id": row.id, "status": "recorded"}


@app.post("/api/business/expenses", status_code=201)
def add_expense(payload: BusinessEntry, request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles("borrower"))):
    borrower = get_borrower_for_user(db, user)
    row = ExpenseEntry(borrower_id=borrower.id, entry_date=payload.entry_date, amount=payload.amount, expense_type=payload.category, supplier=payload.supplier, notes=payload.notes, status="recorded")
    db.add(row); db.flush(); audit(db, request, user, "expense_entry_created", "expense_entry", row.id, f"PHP {money(payload.amount):,.2f}"); db.commit()
    return {"id": row.id, "status": "recorded"}


@app.get("/api/support/tickets")
def list_tickets(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = select(SupportTicket)
    if user.role == "borrower":
        borrower = get_borrower_for_user(db, user); q = q.where(SupportTicket.borrower_id == borrower.id)
    elif user.role == "agent":
        q = q.join(BorrowerProfile, SupportTicket.borrower_id == BorrowerProfile.id).where(BorrowerProfile.assigned_agent_id == user.id)
    elif user.role in {"support", "manager", "risk"} and user.branch_id:
        q = q.join(BorrowerProfile, SupportTicket.borrower_id == BorrowerProfile.id).where(BorrowerProfile.branch_id == user.branch_id)
    elif user.role != "admin":
        raise HTTPException(403, "You do not have permission to access support tickets")
    rows = db.scalars(q.order_by(SupportTicket.created_at.desc()).limit(100)).all()
    return [{"id": t.id, "reference_no": t.reference_no, "category": t.category, "subject": t.subject, "status": t.status, "urgency": t.urgency, "created_at": t.created_at.isoformat(), "expected_response_at": t.expected_response_at.isoformat() if t.expected_response_at else None} for t in rows]


@app.post("/api/support/tickets", status_code=201)
def create_ticket(payload: TicketCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    borrower_id = get_borrower_for_user(db, user).id if user.role == "borrower" else None
    ticket = SupportTicket(reference_no=next_reference("SUP"), borrower_id=borrower_id, category=payload.category, subject=payload.subject, description=payload.description, preferred_contact=payload.preferred_contact, urgency=payload.urgency, expected_response_at=utcnow()+timedelta(days=2), status="submitted")
    db.add(ticket); db.flush(); audit(db, request, user, "support_ticket_created", "support_ticket", ticket.id, ticket.reference_no); db.commit()
    return {"id": ticket.id, "reference_no": ticket.reference_no, "status": ticket.status, "expected_response_at": ticket.expected_response_at.isoformat()}


@app.get("/api/complaints")
def list_complaints(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = select(Complaint)
    if user.role == "borrower":
        borrower = get_borrower_for_user(db, user); q = q.where(Complaint.borrower_id == borrower.id)
    elif user.role == "agent":
        q = q.join(BorrowerProfile, Complaint.borrower_id == BorrowerProfile.id).where(BorrowerProfile.assigned_agent_id == user.id)
    elif user.role in {"support", "manager", "risk"} and user.branch_id:
        q = q.join(BorrowerProfile, Complaint.borrower_id == BorrowerProfile.id).where(BorrowerProfile.branch_id == user.branch_id)
    elif user.role != "admin":
        raise HTTPException(403, "You do not have permission to access complaints")
    rows = db.scalars(q.order_by(Complaint.created_at.desc()).limit(100)).all()
    return [{"id": c.id, "reference_no": c.reference_no, "category": c.category, "status": c.status, "related_reference": c.related_reference, "created_at": c.created_at.isoformat(), "expected_response_at": c.expected_response_at.isoformat() if c.expected_response_at else None, "resolution": c.resolution} for c in rows]


@app.post("/api/complaints", status_code=201)
def create_complaint(payload: ComplaintCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles("borrower"))):
    borrower = get_borrower_for_user(db, user)
    complaint = Complaint(reference_no=next_reference("CMP"), borrower_id=borrower.id, category=payload.category, related_reference=payload.related_reference, description=payload.description, requested_resolution=payload.requested_resolution, expected_response_at=utcnow()+timedelta(days=5), status="submitted")
    db.add(complaint); db.flush(); audit(db, request, user, "complaint_submitted", "complaint", complaint.id, complaint.reference_no); db.commit()
    return {"id": complaint.id, "reference_no": complaint.reference_no, "status": complaint.status, "expected_response_at": complaint.expected_response_at.isoformat()}


@app.post("/api/hardship", status_code=201)
def create_hardship(payload: HardshipCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles("borrower"))):
    borrower = get_borrower_for_user(db, user)
    loan = db.get(Loan, payload.loan_id)
    if not loan or loan.borrower_id != borrower.id:
        raise HTTPException(404, "Loan not found")
    row = HardshipRequest(reference_no=next_reference("HRD"), borrower_id=borrower.id, loan_id=loan.id, reason=payload.reason, requested_option=payload.requested_option, status="submitted")
    db.add(row); db.flush(); audit(db, request, user, "hardship_request_submitted", "hardship_request", row.id, row.reference_no); db.commit()
    return {"id": row.id, "reference_no": row.reference_no, "status": row.status, "message": "A staff member will review your situation. Collection communication must remain respectful."}


@app.post("/api/files/identity", status_code=201)
async def identity_upload(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_roles("borrower", "agent"))):
    allowed = {"image/jpeg": ".jpg", "image/png": ".png", "application/pdf": ".pdf"}
    if file.content_type not in allowed:
        raise HTTPException(422, "Only JPG, PNG, and PDF files are allowed")
    content = await file.read(5_000_001)
    if len(content) > 5_000_000:
        raise HTTPException(413, "File exceeds the 5 MB limit")
    safe_name = f"{secrets.token_hex(16)}{allowed[file.content_type]}"
    path = UPLOAD_DIR / safe_name
    path.write_bytes(content)
    audit(db, request, user, "identity_document_uploaded", "identity_document", safe_name, "Sensitive file stored using a generated filename; production must use encrypted private object storage and signed URLs.")
    db.commit()
    return {"file_id": safe_name, "status": "uploaded", "verification_status": "pending", "production_notice": "Local demo storage only. Do not upload real government IDs."}


@app.get("/api/admin/metrics")
def admin_metrics(db: Session = Depends(get_db), user: User = Depends(require_roles("manager", "finance", "risk", "admin", "investor"))):
    loans = db.scalars(select(Loan)).all()
    apps = db.scalars(select(LoanApplication)).all()
    payments_total = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)))
    portfolio = sum((l.balance for l in loans), Decimal(0))
    overdue = sum((l.balance for l in loans if l.status == "overdue"), Decimal(0))
    metrics = {
        "active_borrowers": db.scalar(select(func.count()).select_from(BorrowerProfile).where(BorrowerProfile.status == "active")),
        "loans_disbursed": len(loans), "total_portfolio": money(portfolio),
        "portfolio_at_risk_percent": float((overdue / portfolio * 100).quantize(Decimal("0.01"))) if portfolio else 0,
        "payments_recorded": money(payments_total),
        "approval_rate_percent": round(100 * sum(1 for a in apps if a.status in {"approved", "approved_with_adjusted_amount", "accepted", "disbursed"}) / max(1, len(apps)), 1),
        "rejection_rate_percent": round(100 * sum(1 for a in apps if a.status == "declined") / max(1, len(apps)), 1),
        "open_complaints": db.scalar(select(func.count()).select_from(Complaint).where(Complaint.status.notin_(["resolved", "closed"]))),
        "demo_data_only": True,
    }
    return {"aggregated_only": user.role == "investor", "metrics": metrics}


@app.post("/api/privacy/requests", status_code=201)
def create_privacy_request(payload: PrivacyRequestCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles("borrower"))):
    if payload.request_type == "closure" and not payload.retention_notice_acknowledged:
        raise HTTPException(422, "You must acknowledge the data-retention notice")
    borrower = get_borrower_for_user(db, user)
    record = PrivacyRequest(
        reference_no=next_reference("PRV"),
        user_id=user.id,
        request_type=payload.request_type,
        requester_name=payload.requester_name,
        contact_value=payload.contact_value,
        description=payload.description,
        retention_notice_acknowledged=payload.retention_notice_acknowledged,
        status="submitted",
    )
    db.add(record)
    audit(db, request, user, "privacy_request_submitted", "privacy_request", record.id, f"type={payload.request_type}; borrower={borrower.borrower_no}")
    db.commit()
    return {"reference_no": record.reference_no, "status": record.status, "request_type": record.request_type}


@app.post("/api/public/account-deletion", status_code=201)
def public_account_deletion(payload: PublicDeletionRequest, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, "public-deletion", 5, 3600)
    record = PrivacyRequest(
        reference_no=next_reference("DEL"),
        user_id=None,
        request_type="closure",
        requester_name=payload.requester_name,
        contact_value=payload.contact_value,
        description=payload.description,
        retention_notice_acknowledged=payload.retention_notice_acknowledged,
        status="submitted",
    )
    db.add(record)
    audit(db, request, None, "public_account_deletion_requested", "privacy_request", record.id, "Unverified public request; identity verification required before action.")
    db.commit()
    return {"reference_no": record.reference_no, "status": record.status, "notice": "We will verify your identity before deleting or anonymizing eligible data. Records required for legal, fraud-prevention, audit, or regulatory purposes may be retained as described in the privacy policy."}


@app.get("/api/privacy/requests")
def list_privacy_requests(db: Session = Depends(get_db), user: User = Depends(require_roles("borrower", "support", "risk", "admin"))):
    q = select(PrivacyRequest)
    if user.role == "borrower":
        q = q.where(PrivacyRequest.user_id == user.id)
    rows = db.scalars(q.order_by(PrivacyRequest.created_at.desc()).limit(100)).all()
    return [{"id": row.id, "reference_no": row.reference_no, "request_type": row.request_type, "status": row.status, "created_at": row.created_at.isoformat()} for row in rows]


@app.get("/api/audit-logs")
def audit_logs(limit: int = 100, db: Session = Depends(get_db), user: User = Depends(require_roles("risk", "admin"))):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 500))).all()
    return [{"id": a.id, "actor_user_id": a.actor_user_id, "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id, "details": a.details, "ip_address": a.ip_address, "created_at": a.created_at.isoformat()} for a in rows]


@app.get("/api/demo-accounts")
def demo_accounts():
    if APP_ENV == "production":
        raise HTTPException(404, "Not found")
    return {
        "password": "demo123", "otp": "123456",
        "accounts": [
            {"role":"borrower", "login":"09171234567"},
            {"role":"agent", "login":"agent@56negosyo.demo"},
            {"role":"manager", "login":"manager@56negosyo.demo"},
            {"role":"finance", "login":"finance@56negosyo.demo"},
            {"role":"support", "login":"support@56negosyo.demo"},
            {"role":"risk", "login":"risk@56negosyo.demo"},
            {"role":"admin", "login":"admin@56negosyo.demo"},
            {"role":"investor", "login":"investor@56negosyo.demo"},
        ],
        "notice": "Fictional demonstration accounts only."
    }


@app.get("/api/privacy/summary")
def privacy_summary(db: Session = Depends(get_db), user: User = Depends(require_roles("borrower"))):
    borrower = get_borrower_for_user(db, user)
    return {"name": user.full_name, "masked_mobile": (user.mobile[:4] + "•••" + user.mobile[-4:]) if user.mobile else None, "email": user.email, "identity_status": borrower.identity_status, "marketing_consent": False, "active_devices": 1, "rights": ["Request data access", "Request correction", "Request account closure", "Report suspicious access"], "data_minimization_notice": "The app must not request phone contacts, messages, call logs, or unrelated photos."}


@app.get("/{full_path:path}")
def spa(full_path: str):
    if full_path == "api" or full_path.startswith("api/"):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    public_legal_pages = {"privacy-policy.html", "account-deletion.html", "support.html", "terms.html"}
    try:
        candidate = (STATIC_DIR / full_path).resolve()
        candidate.relative_to(STATIC_DIR.resolve())
    except (ValueError, OSError):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    if not SERVE_WEB_APP:
        if full_path in public_legal_pages and candidate.exists() and candidate.is_file():
            return FileResponse(candidate)
        return JSONResponse({"detail": "Not found"}, status_code=404)
    if full_path and candidate.exists() and candidate.is_file():
        return FileResponse(candidate)
    return FileResponse(STATIC_DIR / "index.html")
