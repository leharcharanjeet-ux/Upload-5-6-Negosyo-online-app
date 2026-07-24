from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, create_engine, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

APP_NAME = "5-6 Negosyo"
DEMO_MODE = os.getenv("DEMO_MODE", "true").lower() == "true"
MIN_TERM_DAYS = 63
MAX_APR = 36.0

raw_db_url = os.getenv("DATABASE_URL", "sqlite:///./negosyo.db")
if raw_db_url.startswith("postgres://"):
    raw_db_url = raw_db_url.replace("postgres://", "postgresql+psycopg://", 1)
elif raw_db_url.startswith("postgresql://"):
    raw_db_url = raw_db_url.replace("postgresql://", "postgresql+psycopg://", 1)

engine_kwargs = {"pool_pre_ping": True}
if raw_db_url.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}
engine = create_engine(raw_db_url, **engine_kwargs)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    mobile: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(160), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(40), default="borrower")
    branch: Mapped[str] = mapped_column(String(100), default="Makati")
    business_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    business_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class SessionToken(Base):
    __tablename__ = "session_tokens"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    user: Mapped[User] = relationship()


class LoanProduct(Base):
    __tablename__ = "loan_products"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), unique=True)
    min_amount: Mapped[float] = mapped_column(Float)
    max_amount: Mapped[float] = mapped_column(Float)
    annual_rate: Mapped[float] = mapped_column(Float)
    fee_rate: Mapped[float] = mapped_column(Float)
    min_term_days: Mapped[int] = mapped_column(Integer, default=MIN_TERM_DAYS)
    max_term_days: Mapped[int] = mapped_column(Integer, default=365)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class LoanApplication(Base):
    __tablename__ = "loan_applications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    borrower_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("loan_products.id"))
    requested_amount: Mapped[float] = mapped_column(Float)
    approved_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    term_days: Mapped[int] = mapped_column(Integer)
    purpose: Mapped[str] = mapped_column(Text)
    monthly_sales: Mapped[float] = mapped_column(Float)
    monthly_expenses: Mapped[float] = mapped_column(Float)
    existing_debt_payment: Mapped[float] = mapped_column(Float, default=0)
    status: Mapped[str] = mapped_column(String(60), default="submitted")
    decision_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    borrower: Mapped[User] = relationship()
    product: Mapped[LoanProduct] = relationship()


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    borrower_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("loan_applications.id"))
    amount: Mapped[float] = mapped_column(Float)
    channel: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(40), default="confirmed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class BusinessEntry(Base):
    __tablename__ = "business_entries"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    borrower_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    entry_type: Mapped[str] = mapped_column(String(20))
    amount: Mapped[float] = mapped_column(Float)
    category: Mapped[str] = mapped_column(String(100))
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    entry_date: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class SupportTicket(Base):
    __tablename__ = "support_tickets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(40), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    category: Mapped[str] = mapped_column(String(80))
    subject: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), default="submitted")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    action: Mapped[str] = mapped_column(String(120))
    details: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


Base.metadata.create_all(engine)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 180_000)
    return f"pbkdf2_sha256$180000${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, rounds, salt_hex, digest_hex = stored.split("$", 3)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(rounds))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except Exception:
        return False


def audit(db: Session, actor_id: Optional[int], action: str, details: str) -> None:
    db.add(AuditLog(actor_id=actor_id, action=action, details=details))


def seed() -> None:
    with SessionLocal() as db:
        if not db.scalar(select(func.count(User.id))):
            demo_users = [
                ("Maria Santos", "09171234567", None, "demo123", "borrower", "Makati", "Maria's Sari-Sari Store", "Sari-sari store"),
                ("Ana Reyes", "09170000001", "agent@56negosyo.demo", "demo123", "agent", "Makati", None, None),
                ("Jose Manager", "09170000002", "manager@56negosyo.demo", "demo123", "manager", "Makati", None, None),
                ("Liza Support", "09170000003", "support@56negosyo.demo", "demo123", "support", "Makati", None, None),
                ("Ramon Admin", "09170000004", "admin@56negosyo.demo", "demo123", "admin", "Head Office", None, None),
                ("Investor Demo", "09170000005", "investor@56negosyo.demo", "demo123", "investor", "Head Office", None, None),
            ]
            for full_name, mobile, email, password, role, branch, business_name, business_type in demo_users:
                db.add(User(full_name=full_name, mobile=mobile, email=email, password_hash=hash_password(password), role=role, branch=branch, business_name=business_name, business_type=business_type))
        if not db.scalar(select(func.count(LoanProduct.id))):
            products = [
                ("Emergency Microloan", 1000, 15000, 18, 2, 63, 180),
                ("Sari-Sari Inventory Loan", 3000, 50000, 16, 2, 90, 365),
                ("Market Vendor Working-Capital Loan", 5000, 60000, 16, 2, 90, 365),
                ("Food Cart or Carinderia Loan", 5000, 75000, 15, 2, 90, 365),
                ("Agriculture and Livelihood Loan", 5000, 100000, 14, 2, 120, 365),
                ("Motorcycle or Delivery Equipment Loan", 10000, 100000, 14, 2, 180, 365),
                ("Women-Led Microenterprise Loan", 3000, 75000, 14, 1.5, 90, 365),
                ("Repeat-Borrower Growth Loan", 10000, 100000, 12, 1, 120, 365),
            ]
            for p in products:
                db.add(LoanProduct(name=p[0], min_amount=p[1], max_amount=p[2], annual_rate=p[3], fee_rate=p[4], min_term_days=p[5], max_term_days=p[6]))
        db.commit()


seed()
app = FastAPI(title=APP_NAME, version="1.0.0")


def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(authorization: Optional[str] = Header(default=None), db: Session = Depends(db_session)) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Please log in")
    token = authorization.removeprefix("Bearer ").strip()
    row = db.scalar(select(SessionToken).where(SessionToken.token == token))
    if not row or row.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        raise HTTPException(401, "Session expired")
    user = db.get(User, row.user_id)
    if not user:
        raise HTTPException(401, "User not found")
    return user


def require_roles(*roles: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "You do not have permission for this action")
        return user
    return dependency


class LoginInput(BaseModel):
    identifier: str
    password: str


class RegisterInput(BaseModel):
    full_name: str = Field(min_length=3, max_length=120)
    mobile: str = Field(min_length=10, max_length=30)
    password: str = Field(min_length=8, max_length=80)
    business_name: str = Field(min_length=2, max_length=160)
    business_type: str = Field(min_length=2, max_length=100)
    otp: str


class CalculatorInput(BaseModel):
    product_id: int
    amount: float = Field(gt=0)
    term_days: int = Field(ge=MIN_TERM_DAYS, le=365)


class ApplicationInput(CalculatorInput):
    purpose: str = Field(min_length=5, max_length=1000)
    monthly_sales: float = Field(ge=0)
    monthly_expenses: float = Field(ge=0)
    existing_debt_payment: float = Field(ge=0, default=0)


class ReviewInput(BaseModel):
    action: str
    approved_amount: Optional[float] = None
    reason: str = Field(min_length=5, max_length=1000)


class PaymentInput(BaseModel):
    application_id: int
    amount: float = Field(gt=0)
    channel: str
    reference: str = Field(min_length=5, max_length=80)


class EntryInput(BaseModel):
    entry_type: str
    amount: float = Field(gt=0)
    category: str
    notes: Optional[str] = None
    entry_date: str


class TicketInput(BaseModel):
    category: str
    subject: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=5, max_length=3000)


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/health")
def health():
    return {"status": "ok", "app": APP_NAME, "demo": DEMO_MODE}


@app.post("/api/register")
def register(data: RegisterInput, db: Session = Depends(db_session)):
    if not DEMO_MODE:
        raise HTTPException(503, "Real OTP provider must be configured before public registration")
    if data.otp != "123456":
        raise HTTPException(400, "Invalid demonstration OTP")
    if db.scalar(select(User).where(User.mobile == data.mobile)):
        raise HTTPException(409, "Mobile number is already registered")
    user = User(full_name=data.full_name, mobile=data.mobile, password_hash=hash_password(data.password), role="borrower", business_name=data.business_name, business_type=data.business_type)
    db.add(user)
    db.flush()
    audit(db, user.id, "borrower_registered", f"Demo borrower registered: {user.mobile}")
    db.commit()
    return {"message": "Registration complete. You may now log in."}


@app.post("/api/login")
def login(data: LoginInput, db: Session = Depends(db_session)):
    user = db.scalar(select(User).where((User.mobile == data.identifier) | (User.email == data.identifier)))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Invalid login details")
    token = secrets.token_urlsafe(40)
    db.add(SessionToken(token=token, user_id=user.id, expires_at=datetime.now(timezone.utc) + timedelta(hours=12)))
    audit(db, user.id, "login", "User logged in")
    db.commit()
    return {"token": token, "user": {"id": user.id, "name": user.full_name, "role": user.role, "mobile": user.mobile, "business_name": user.business_name}}


@app.get("/api/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "name": user.full_name, "role": user.role, "mobile": user.mobile, "email": user.email, "business_name": user.business_name, "business_type": user.business_type, "branch": user.branch}


@app.get("/api/products")
def products(db: Session = Depends(db_session)):
    rows = db.scalars(select(LoanProduct).where(LoanProduct.active.is_(True)).order_by(LoanProduct.id)).all()
    return [{"id": p.id, "name": p.name, "min_amount": p.min_amount, "max_amount": p.max_amount, "annual_rate": p.annual_rate, "fee_rate": p.fee_rate, "min_term_days": p.min_term_days, "max_term_days": p.max_term_days} for p in rows]


def calculate_offer(product: LoanProduct, amount: float, term_days: int):
    if amount < product.min_amount or amount > product.max_amount:
        raise HTTPException(400, f"Amount must be between ₱{product.min_amount:,.0f} and ₱{product.max_amount:,.0f}")
    if term_days < max(MIN_TERM_DAYS, product.min_term_days) or term_days > product.max_term_days:
        raise HTTPException(400, f"Term must be between {max(MIN_TERM_DAYS, product.min_term_days)} and {product.max_term_days} days")
    interest = amount * (product.annual_rate / 100) * (term_days / 365)
    fee = amount * (product.fee_rate / 100)
    total = amount + interest + fee
    effective_apr = ((interest + fee) / amount) * (365 / term_days) * 100
    if effective_apr > MAX_APR + 0.001:
        raise HTTPException(400, "This configuration exceeds the demonstration APR safety limit")
    payments = max(1, round(term_days / 7))
    return {"amount_received": round(amount, 2), "interest": round(interest, 2), "fees": round(fee, 2), "total_repayment": round(total, 2), "number_of_payments": payments, "weekly_payment": round(total / payments, 2), "effective_apr": round(effective_apr, 2), "term_days": term_days, "estimate_only": True}


@app.post("/api/calculator")
def calculator(data: CalculatorInput, db: Session = Depends(db_session)):
    product = db.get(LoanProduct, data.product_id)
    if not product or not product.active:
        raise HTTPException(404, "Loan product not found")
    return calculate_offer(product, data.amount, data.term_days)


@app.post("/api/applications")
def submit_application(data: ApplicationInput, db: Session = Depends(db_session), user: User = Depends(require_roles("borrower"))):
    product = db.get(LoanProduct, data.product_id)
    if not product:
        raise HTTPException(404, "Loan product not found")
    calculate_offer(product, data.amount, data.term_days)
    free_cash = data.monthly_sales - data.monthly_expenses - data.existing_debt_payment
    if free_cash <= 0:
        raise HTTPException(400, "Your entered expenses and debt payments leave no free cash flow. Please review the information or contact support.")
    ref = "APP-" + datetime.now().strftime("%Y%m%d") + "-" + secrets.token_hex(3).upper()
    row = LoanApplication(reference=ref, borrower_id=user.id, product_id=product.id, requested_amount=data.amount, term_days=data.term_days, purpose=data.purpose, monthly_sales=data.monthly_sales, monthly_expenses=data.monthly_expenses, existing_debt_payment=data.existing_debt_payment, status="submitted")
    db.add(row)
    audit(db, user.id, "loan_application_submitted", ref)
    db.commit()
    return {"message": "Application submitted for human review", "reference": ref, "status": row.status}


@app.get("/api/applications")
def list_applications(db: Session = Depends(db_session), user: User = Depends(get_current_user)):
    stmt = select(LoanApplication).order_by(LoanApplication.created_at.desc())
    if user.role == "borrower":
        stmt = stmt.where(LoanApplication.borrower_id == user.id)
    elif user.role not in {"agent", "manager", "admin", "support", "investor"}:
        raise HTTPException(403, "Not allowed")
    rows = db.scalars(stmt).all()
    result = []
    for r in rows:
        item = {"id": r.id, "reference": r.reference, "product": r.product.name, "requested_amount": r.requested_amount, "approved_amount": r.approved_amount, "term_days": r.term_days, "status": r.status, "reason": r.decision_reason, "created_at": r.created_at.isoformat()}
        if user.role != "investor":
            item["borrower_name"] = r.borrower.full_name
        result.append(item)
    return result


@app.post("/api/applications/{application_id}/review")
def review_application(application_id: int, data: ReviewInput, db: Session = Depends(db_session), user: User = Depends(require_roles("manager", "admin"))):
    row = db.get(LoanApplication, application_id)
    if not row:
        raise HTTPException(404, "Application not found")
    allowed = {"approve", "approve_adjusted", "request_information", "decline"}
    if data.action not in allowed:
        raise HTTPException(400, "Invalid decision")
    if data.action == "approve":
        row.status = "approved"
        row.approved_amount = row.requested_amount
    elif data.action == "approve_adjusted":
        if not data.approved_amount or data.approved_amount <= 0 or data.approved_amount > row.requested_amount:
            raise HTTPException(400, "Enter a valid adjusted amount")
        row.status = "approved_adjusted"
        row.approved_amount = data.approved_amount
    elif data.action == "request_information":
        row.status = "additional_information_required"
    else:
        row.status = "declined"
    row.decision_reason = data.reason
    audit(db, user.id, "application_reviewed", f"{row.reference}: {row.status}; {data.reason}")
    db.commit()
    return {"message": "Decision saved", "status": row.status}


@app.post("/api/payments")
def record_payment(data: PaymentInput, db: Session = Depends(db_session), user: User = Depends(require_roles("borrower", "agent", "admin"))):
    if db.scalar(select(Payment).where(Payment.reference == data.reference)):
        raise HTTPException(409, "This transaction reference was already recorded")
    loan = db.get(LoanApplication, data.application_id)
    if not loan:
        raise HTTPException(404, "Loan not found")
    if user.role == "borrower" and loan.borrower_id != user.id:
        raise HTTPException(403, "You may pay only your own loan")
    if loan.status not in {"approved", "approved_adjusted", "disbursed"}:
        raise HTTPException(400, "This loan is not ready for payment")
    payment = Payment(reference=data.reference, borrower_id=loan.borrower_id, application_id=loan.id, amount=data.amount, channel=data.channel, status="confirmed")
    db.add(payment)
    audit(db, user.id, "payment_recorded", f"{data.reference}: {data.amount}")
    db.commit()
    return {"message": "Naitala na ang iyong bayad. Salamat!", "receipt": {"reference": payment.reference, "amount": payment.amount, "channel": payment.channel, "status": payment.status, "date": payment.created_at.isoformat(), "loan_reference": loan.reference}}


@app.get("/api/payments")
def list_payments(db: Session = Depends(db_session), user: User = Depends(get_current_user)):
    stmt = select(Payment).order_by(Payment.created_at.desc())
    if user.role == "borrower":
        stmt = stmt.where(Payment.borrower_id == user.id)
    elif user.role not in {"agent", "manager", "admin", "support"}:
        raise HTTPException(403, "Not allowed")
    rows = db.scalars(stmt).all()
    return [{"reference": p.reference, "amount": p.amount, "channel": p.channel, "status": p.status, "date": p.created_at.isoformat(), "application_id": p.application_id} for p in rows]


@app.post("/api/business-entries")
def add_entry(data: EntryInput, db: Session = Depends(db_session), user: User = Depends(require_roles("borrower"))):
    if data.entry_type not in {"sale", "expense"}:
        raise HTTPException(400, "Entry type must be sale or expense")
    db.add(BusinessEntry(borrower_id=user.id, entry_type=data.entry_type, amount=data.amount, category=data.category, notes=data.notes, entry_date=data.entry_date))
    audit(db, user.id, "business_entry_added", f"{data.entry_type}: {data.amount}")
    db.commit()
    return {"message": "Business record saved"}


@app.get("/api/business-summary")
def business_summary(db: Session = Depends(db_session), user: User = Depends(require_roles("borrower"))):
    sales = db.scalar(select(func.coalesce(func.sum(BusinessEntry.amount), 0)).where(BusinessEntry.borrower_id == user.id, BusinessEntry.entry_type == "sale")) or 0
    expenses = db.scalar(select(func.coalesce(func.sum(BusinessEntry.amount), 0)).where(BusinessEntry.borrower_id == user.id, BusinessEntry.entry_type == "expense")) or 0
    return {"sales": float(sales), "expenses": float(expenses), "estimated_profit": float(sales - expenses), "notice": "Profit is an estimate based on the information entered."}


@app.post("/api/support")
def create_ticket(data: TicketInput, db: Session = Depends(db_session), user: User = Depends(get_current_user)):
    ref = "SUP-" + datetime.now().strftime("%Y%m%d") + "-" + secrets.token_hex(3).upper()
    db.add(SupportTicket(reference=ref, user_id=user.id, category=data.category, subject=data.subject, description=data.description))
    audit(db, user.id, "support_ticket_created", ref)
    db.commit()
    return {"message": "Support request submitted", "reference": ref}


@app.get("/api/support")
def list_tickets(db: Session = Depends(db_session), user: User = Depends(get_current_user)):
    stmt = select(SupportTicket).order_by(SupportTicket.created_at.desc())
    if user.role not in {"support", "manager", "admin"}:
        stmt = stmt.where(SupportTicket.user_id == user.id)
    rows = db.scalars(stmt).all()
    return [{"reference": t.reference, "category": t.category, "subject": t.subject, "status": t.status, "date": t.created_at.isoformat()} for t in rows]


@app.get("/api/management-summary")
def management_summary(db: Session = Depends(db_session), user: User = Depends(require_roles("manager", "admin", "investor"))):
    borrowers = db.scalar(select(func.count(User.id)).where(User.role == "borrower")) or 0
    applications = db.scalar(select(func.count(LoanApplication.id))) or 0
    approved = db.scalar(select(func.count(LoanApplication.id)).where(LoanApplication.status.in_(["approved", "approved_adjusted", "disbursed"]))) or 0
    portfolio = db.scalar(select(func.coalesce(func.sum(LoanApplication.approved_amount), 0)).where(LoanApplication.status.in_(["approved", "approved_adjusted", "disbursed"]))) or 0
    payments = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status == "confirmed")) or 0
    return {"active_borrowers": borrowers, "applications": applications, "approved_applications": approved, "approved_portfolio": float(portfolio), "payments_received": float(payments), "aggregated_only": user.role == "investor"}


@app.get("/api/audit")
def audit_logs(db: Session = Depends(db_session), user: User = Depends(require_roles("admin"))):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(100)).all()
    return [{"action": r.action, "details": r.details, "actor_id": r.actor_id, "date": r.created_at.isoformat()} for r in rows]


HTML = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="theme-color" content="#102a43"><title>5-6 Negosyo</title>
<style>
:root{--navy:#102a43;--navy2:#163d60;--gold:#f6c453;--green:#2f855a;--bg:#f7f3ea;--card:#fff;--text:#172b3a;--muted:#657786;--red:#b42318;--line:#d8e0e7}*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,Arial;background:var(--bg);color:var(--text)}header{background:linear-gradient(135deg,var(--navy),var(--navy2));color:#fff;padding:18px 16px;position:sticky;top:0;z-index:5;box-shadow:0 2px 10px #0002}.brand{display:flex;align-items:center;gap:12px;max-width:1100px;margin:auto}.logo{width:46px;height:46px;border-radius:14px;background:var(--gold);display:grid;place-items:center;color:var(--navy);font-weight:900}.brand h1{font-size:20px;margin:0}.brand p{margin:2px 0 0;font-size:12px;opacity:.9}.container{max-width:1100px;margin:auto;padding:16px 16px 92px}.notice{background:#fff4d2;border:1px solid #f1c75b;border-radius:14px;padding:12px;margin-bottom:14px;font-size:13px}.grid{display:grid;gap:14px}.two{grid-template-columns:repeat(auto-fit,minmax(280px,1fr))}.card{background:var(--card);border-radius:18px;padding:16px;box-shadow:0 5px 18px #102a4312;border:1px solid #e8edf1}.card h2,.card h3{margin:0 0 10px}.hero{padding:24px 18px}.hero h2{font-size:30px;line-height:1.1}.hero p{font-size:16px;color:var(--muted)}button,.btn{border:0;border-radius:13px;padding:13px 16px;font-weight:800;font-size:15px;cursor:pointer;background:var(--navy);color:#fff;width:100%}button.secondary{background:#edf3f7;color:var(--navy)}button.gold{background:var(--gold);color:var(--navy)}button.green{background:var(--green)}button.danger{background:var(--red)}button:disabled{opacity:.55}label{font-size:13px;font-weight:700;display:block;margin:10px 0 5px}input,select,textarea{width:100%;padding:12px 13px;border:1px solid var(--line);border-radius:12px;background:#fff;font-size:16px}textarea{min-height:95px}.row{display:flex;gap:10px}.row>*{flex:1}.hidden{display:none!important}.tabs{display:flex;gap:7px;overflow:auto;padding:4px 0 12px}.tabs button{width:auto;white-space:nowrap;padding:10px 13px;background:#e8eef3;color:var(--navy)}.tabs button.active{background:var(--navy);color:#fff}.metric{font-size:26px;font-weight:900}.muted{color:var(--muted);font-size:13px}.status{display:inline-block;border-radius:999px;padding:5px 9px;font-size:12px;font-weight:800;background:#e8eef3}.status.approved,.status.confirmed{background:#d8f3e6;color:#17643e}.status.declined{background:#fee4e2;color:#912018}.list{display:grid;gap:10px}.item{border:1px solid var(--line);border-radius:13px;padding:12px}.item strong{display:block}.money{font-size:22px;font-weight:900;color:var(--navy)}.toast{position:fixed;left:50%;bottom:82px;transform:translateX(-50%);background:#102a43;color:#fff;padding:12px 16px;border-radius:12px;z-index:20;max-width:90%;box-shadow:0 5px 20px #0004}.bottom{position:fixed;bottom:0;left:0;right:0;background:#fff;border-top:1px solid var(--line);display:flex;z-index:10;padding-bottom:env(safe-area-inset-bottom)}.bottom button{border-radius:0;background:#fff;color:var(--muted);font-size:12px;padding:11px 4px}.bottom button.active{color:var(--navy);background:#f3f7fa}.disclosure{background:#edf7f2;border-left:5px solid var(--green);padding:12px;border-radius:10px;margin-top:10px}.warning{background:#fff0ee;border-left:5px solid var(--red);padding:12px;border-radius:10px}.logout{margin-left:auto;width:auto;background:#ffffff22}.demo{font-family:ui-monospace,monospace;background:#f2f5f7;padding:9px;border-radius:9px;font-size:12px}.staff-only,.borrower-only{display:none}@media(min-width:800px){.bottom{position:static;max-width:1100px;margin:0 auto 16px;border-radius:16px;border:1px solid var(--line);overflow:hidden}.container{padding-bottom:20px}.hero h2{font-size:42px}}
</style></head><body>
<header><div class="brand"><div class="logo">5-6</div><div><h1>5-6 Negosyo</h1><p>Puhunan para sa negosyo, malinaw at makatarungan.</p></div><button id="logoutBtn" class="logout hidden" onclick="logout()">Logout</button></div></header>
<main class="container">
<div class="notice"><strong>Demo MVP only.</strong> Real financing requires a properly licensed Philippine entity, approved identity, payment and disbursement providers, and regulatory review.</div>
<section id="publicView">
<div class="card hero"><h2>Puhunan para sa negosyo, malinaw at makatarungan.</h2><p>Responsible financing demonstration para sa sari-sari stores, vendors, riders, food sellers, farmers at iba pang maliliit na negosyo.</p><div class="row"><button class="gold" onclick="showAuth('register')">Mag-register</button><button class="secondary" onclick="showAuth('login')">Mag-login</button></div></div>
<div class="grid two" style="margin-top:14px"><div class="card"><h3>Malinaw ang loan cost</h3><p class="muted">Makikita ang interest, fees, total repayment, payment count at estimated APR bago mag-apply.</p></div><div class="card"><h3>May support kapag kailangan</h3><p class="muted">Support tickets, respectful reminders at human review—walang harassment o public shaming.</p></div></div>
<div id="loginCard" class="card hidden" style="margin-top:14px"><h2>Login</h2><label>Mobile number or staff email</label><input id="loginId" placeholder="09171234567"><label>Password</label><input id="loginPassword" type="password" placeholder="demo123"><button style="margin-top:14px" onclick="login()">Login</button><p class="demo">Borrower: 09171234567 / demo123<br>Manager: manager@56negosyo.demo / demo123<br>Admin: admin@56negosyo.demo / demo123</p></div>
<div id="registerCard" class="card hidden" style="margin-top:14px"><h2>Borrower Registration</h2><label>Full name</label><input id="regName"><label>Mobile number</label><input id="regMobile" placeholder="09XXXXXXXXX"><label>Password (minimum 8 characters)</label><input id="regPassword" type="password"><label>Business name</label><input id="regBusiness"><label>Business type</label><select id="regType"><option>Sari-sari store</option><option>Market vendor</option><option>Carinderia</option><option>Food cart</option><option>Farmer</option><option>Delivery rider</option><option>Tricycle driver</option><option>Online seller</option><option>Home-based business</option><option>Service provider</option><option>Other</option></select><label>Demo OTP</label><input id="regOtp" placeholder="123456"><button style="margin-top:14px" onclick="registerUser()">Create account</button><p class="muted">Demo OTP is 123456. Production registration is disabled until a real OTP/KYC provider is configured.</p></div>
</section>
<section id="appView" class="hidden">
<div class="card"><h2 id="welcome">Magandang araw!</h2><p id="roleText" class="muted"></p></div>
<div class="bottom" id="nav"></div>
<div id="screen" style="margin-top:14px"></div>
</section>
</main><div id="toast" class="toast hidden"></div>
<script>
let token=localStorage.getItem('token')||'';let user=JSON.parse(localStorage.getItem('user')||'null');let products=[];let currentTab='home';
const peso=n=>'₱'+Number(n||0).toLocaleString('en-PH',{minimumFractionDigits:2,maximumFractionDigits:2});
function toast(msg){const t=document.getElementById('toast');t.textContent=msg;t.classList.remove('hidden');setTimeout(()=>t.classList.add('hidden'),2800)}
async function api(path,options={}){options.headers={...(options.headers||{}),'Content-Type':'application/json'};if(token)options.headers.Authorization='Bearer '+token;const r=await fetch(path,options);const data=await r.json().catch(()=>({detail:'Unexpected server response'}));if(!r.ok)throw new Error(data.detail||'Request failed');return data}
function showAuth(which){document.getElementById('loginCard').classList.toggle('hidden',which!=='login');document.getElementById('registerCard').classList.toggle('hidden',which!=='register');document.getElementById(which+'Card').scrollIntoView({behavior:'smooth'})}
async function login(){try{const data=await api('/api/login',{method:'POST',body:JSON.stringify({identifier:loginId.value.trim(),password:loginPassword.value})});token=data.token;user=data.user;localStorage.setItem('token',token);localStorage.setItem('user',JSON.stringify(user));startApp()}catch(e){toast(e.message)}}
async function registerUser(){try{const d={full_name:regName.value.trim(),mobile:regMobile.value.trim(),password:regPassword.value,business_name:regBusiness.value.trim(),business_type:regType.value,otp:regOtp.value.trim()};const r=await api('/api/register',{method:'POST',body:JSON.stringify(d)});toast(r.message);showAuth('login');loginId.value=d.mobile}catch(e){toast(e.message)}}
function logout(){localStorage.clear();token='';user=null;location.reload()}
async function startApp(){document.getElementById('publicView').classList.add('hidden');document.getElementById('appView').classList.remove('hidden');document.getElementById('logoutBtn').classList.remove('hidden');document.getElementById('welcome').textContent='Magandang araw, '+user.name+'!';document.getElementById('roleText').textContent='Role: '+user.role+(user.business_name?' • '+user.business_name:'');products=await api('/api/products');buildNav();go('home')}
function buildNav(){let tabs=user.role==='borrower'?[['home','Home'],['loans','Loans'],['negosyo','Negosyo'],['support','Support']]:user.role==='investor'?[['home','Summary']]:[['home','Dashboard'],['applications','Applications'],['support','Support']];if(user.role==='admin')tabs.push(['audit','Audit']);nav.innerHTML=tabs.map(t=>`<button id="nav-${t[0]}" onclick="go('${t[0]}')">${t[1]}</button>`).join('')}
function go(tab){currentTab=tab;document.querySelectorAll('.bottom button').forEach(b=>b.classList.remove('active'));document.getElementById('nav-'+tab)?.classList.add('active');({home:renderHome,loans:renderLoans,negosyo:renderNegosyo,support:renderSupport,applications:renderStaffApplications,audit:renderAudit}[tab]||renderHome)()}
async function renderHome(){if(user.role==='borrower'){let apps=await api('/api/applications'),pay=await api('/api/payments'),sum=await api('/api/business-summary');screen.innerHTML=`<div class="grid two"><div class="card"><h3>Loan summary</h3><div class="metric">${apps.length}</div><div class="muted">application(s)</div><div class="list" style="margin-top:12px">${apps.slice(0,3).map(a=>`<div class="item"><strong>${a.reference}</strong>${a.product}<br><span class="money">${peso(a.approved_amount||a.requested_amount)}</span><br><span class="status ${a.status}">${a.status.replaceAll('_',' ')}</span></div>`).join('')||'<p class="muted">Wala pang application.</p>'}</div></div><div class="card"><h3>Negosyo summary</h3><p>Sales <strong>${peso(sum.sales)}</strong></p><p>Expenses <strong>${peso(sum.expenses)}</strong></p><p class="money">Estimated profit ${peso(sum.estimated_profit)}</p><p class="muted">${sum.notice}</p></div><div class="card"><h3>Recent payments</h3>${pay.slice(0,5).map(p=>`<div class="item"><strong>${peso(p.amount)}</strong>${p.reference} • ${p.channel}<br><span class="status confirmed">${p.status}</span></div>`).join('')||'<p class="muted">Wala pang payment.</p>'}</div><div class="card"><h3>Quick actions</h3><button onclick="go('loans')">Apply or calculate</button><button class="secondary" style="margin-top:8px" onclick="go('negosyo')">Record sales/expenses</button><button class="secondary" style="margin-top:8px" onclick="go('support')">Get help</button></div></div>`}else{let s=await api('/api/management-summary');screen.innerHTML=`<div class="grid two">${Object.entries(s).filter(([k])=>k!=='aggregated_only').map(([k,v])=>`<div class="card"><div class="muted">${k.replaceAll('_',' ')}</div><div class="metric">${typeof v==='number'&&k.includes('portfolio')||k.includes('payments')?peso(v):v}</div></div>`).join('')}</div><div class="card" style="margin-top:14px"><h3>${s.aggregated_only?'Investor view':'Management dashboard'}</h3><p class="muted">${s.aggregated_only?'Only aggregated information is shown.':'Open Applications to review cases with written reasons.'}</p></div>`}}
function productOptions(){return products.map(p=>`<option value="${p.id}">${p.name} (${peso(p.min_amount)}–${peso(p.max_amount)})</option>`).join('')}
async function renderLoans(){let apps=await api('/api/applications');screen.innerHTML=`<div class="grid two"><div class="card"><h2>Loan calculator</h2><label>Loan product</label><select id="calcProduct">${productOptions()}</select><label>Requested amount</label><input id="calcAmount" type="number" value="10000"><label>Term in days</label><input id="calcTerm" type="number" value="90" min="63"><button style="margin-top:12px" onclick="calculate()">Calculate full cost</button><div id="calcResult"></div></div><div class="card"><h2>Apply for a loan</h2><label>Loan product</label><select id="appProduct">${productOptions()}</select><label>Requested amount</label><input id="appAmount" type="number" value="10000"><label>Term in days</label><input id="appTerm" type="number" value="90" min="63"><label>Purpose</label><textarea id="appPurpose" placeholder="Inventory, equipment, working capital..."></textarea><label>Monthly sales</label><input id="appSales" type="number"><label>Monthly business + household expenses</label><input id="appExpenses" type="number"><label>Existing monthly debt payments</label><input id="appDebt" type="number" value="0"><button class="gold" style="margin-top:12px" onclick="applyLoan()">Submit for human review</button></div></div><div class="card" style="margin-top:14px"><h2>My applications</h2><div class="list">${apps.map(a=>`<div class="item"><strong>${a.reference}</strong>${a.product}<br>${peso(a.requested_amount)} • ${a.term_days} days<br><span class="status ${a.status}">${a.status.replaceAll('_',' ')}</span>${['approved','approved_adjusted','disbursed'].includes(a.status)?`<button style="margin-top:9px" onclick="paymentForm(${a.id},'${a.reference}')">Record demo payment</button>`:''}${a.reason?`<p class="muted">Reason: ${a.reason}</p>`:''}</div>`).join('')||'<p class="muted">Wala pang application.</p>'}</div></div><div id="paymentArea"></div>`}
async function calculate(){try{const r=await api('/api/calculator',{method:'POST',body:JSON.stringify({product_id:+calcProduct.value,amount:+calcAmount.value,term_days:+calcTerm.value})});calcResult.innerHTML=`<div class="disclosure"><strong>Estimated disclosure</strong><p>Makakatanggap ka ng <b>${peso(r.amount_received)}</b>.</p><p>Interest: ${peso(r.interest)}<br>Fees: ${peso(r.fees)}<br>Total repayment: <b>${peso(r.total_repayment)}</b><br>${r.number_of_payments} weekly payments of about <b>${peso(r.weekly_payment)}</b><br>Estimated fee-inclusive APR: <b>${r.effective_apr}%</b></p><small>Estimate only until an official reviewed offer is issued.</small></div>`}catch(e){toast(e.message)}}
async function applyLoan(){try{const d={product_id:+appProduct.value,amount:+appAmount.value,term_days:+appTerm.value,purpose:appPurpose.value,monthly_sales:+appSales.value,monthly_expenses:+appExpenses.value,existing_debt_payment:+appDebt.value};const r=await api('/api/applications',{method:'POST',body:JSON.stringify(d)});toast(r.message+' '+r.reference);renderLoans()}catch(e){toast(e.message)}}
function paymentForm(id,ref){paymentArea.innerHTML=`<div class="card" style="margin-top:14px"><h2>Record demo payment</h2><p>Loan: <strong>${ref}</strong></p><label>Amount</label><input id="payAmount" type="number"><label>Channel</label><select id="payChannel"><option>E-wallet</option><option>Bank transfer</option><option>QR payment</option><option>Over-the-counter</option><option>Community agent</option><option>Branch payment</option></select><label>Unique transaction reference</label><input id="payRef" value="TXN-${Date.now()}"><button class="green" style="margin-top:12px" onclick="submitPayment(${id})">Confirm payment</button></div>`;paymentArea.scrollIntoView({behavior:'smooth'})}
async function submitPayment(id){try{const r=await api('/api/payments',{method:'POST',body:JSON.stringify({application_id:id,amount:+payAmount.value,channel:payChannel.value,reference:payRef.value})});toast(r.message);alert(`DIGITAL RECEIPT\nReference: ${r.receipt.reference}\nAmount: ${peso(r.receipt.amount)}\nChannel: ${r.receipt.channel}\nStatus: ${r.receipt.status}`);renderLoans()}catch(e){toast(e.message)}}
async function renderNegosyo(){let s=await api('/api/business-summary');screen.innerHTML=`<div class="grid two"><div class="card"><h2>Record sales or expense</h2><label>Type</label><select id="entryType"><option value="sale">Sale</option><option value="expense">Expense</option></select><label>Amount</label><input id="entryAmount" type="number"><label>Category</label><input id="entryCategory" placeholder="Food, inventory, transport..."><label>Date</label><input id="entryDate" type="date" value="${new Date().toISOString().slice(0,10)}"><label>Notes</label><textarea id="entryNotes"></textarea><button style="margin-top:12px" onclick="saveEntry()">Save record</button></div><div class="card"><h2>Business summary</h2><p>Sales <strong>${peso(s.sales)}</strong></p><p>Expenses <strong>${peso(s.expenses)}</strong></p><div class="metric">${peso(s.estimated_profit)}</div><p class="muted">${s.notice}</p></div></div>`}
async function saveEntry(){try{const r=await api('/api/business-entries',{method:'POST',body:JSON.stringify({entry_type:entryType.value,amount:+entryAmount.value,category:entryCategory.value,notes:entryNotes.value,entry_date:entryDate.value})});toast(r.message);renderNegosyo()}catch(e){toast(e.message)}}
async function renderSupport(){let rows=await api('/api/support');screen.innerHTML=`<div class="grid two"><div class="card"><h2>Get Help</h2><label>Category</label><select id="ticketCategory"><option>General support</option><option>Payment concern</option><option>Hardship assistance</option><option>Formal complaint</option><option>Privacy request</option><option>Security concern</option></select><label>Subject</label><input id="ticketSubject"><label>Description</label><textarea id="ticketDescription"></textarea><button style="margin-top:12px" onclick="createTicket()">Submit</button><div class="warning" style="margin-top:12px">Hindi kailangang maghintay na lumala ang problema. Contact support early for available options.</div></div><div class="card"><h2>${['support','manager','admin'].includes(user.role)?'All support cases':'My support cases'}</h2><div class="list">${rows.map(t=>`<div class="item"><strong>${t.reference}</strong>${t.category}: ${t.subject}<br><span class="status">${t.status}</span></div>`).join('')||'<p class="muted">No support requests yet.</p>'}</div></div></div>`}
async function createTicket(){try{const r=await api('/api/support',{method:'POST',body:JSON.stringify({category:ticketCategory.value,subject:ticketSubject.value,description:ticketDescription.value})});toast(r.message+' '+r.reference);renderSupport()}catch(e){toast(e.message)}}
async function renderStaffApplications(){let rows=await api('/api/applications');screen.innerHTML=`<div class="card"><h2>Applications</h2><div class="list">${rows.map(a=>`<div class="item"><strong>${a.reference}</strong>${a.borrower_name||'Aggregated borrower'} • ${a.product}<br><span class="money">${peso(a.requested_amount)}</span> • ${a.term_days} days<br><span class="status ${a.status}">${a.status.replaceAll('_',' ')}</span>${['manager','admin'].includes(user.role)?`<button style="margin-top:9px" onclick="reviewForm(${a.id},${a.requested_amount},'${a.reference}')">Review</button>`:''}</div>`).join('')||'<p class="muted">No applications.</p>'}</div></div><div id="reviewArea"></div>`}
function reviewForm(id,amount,ref){reviewArea.innerHTML=`<div class="card" style="margin-top:14px"><h2>Review ${ref}</h2><label>Decision</label><select id="reviewAction"><option value="approve">Approve requested amount</option><option value="approve_adjusted">Approve adjusted amount</option><option value="request_information">Request more information</option><option value="decline">Decline respectfully</option></select><label>Adjusted amount (only when applicable)</label><input id="reviewAmount" type="number" value="${amount}"><label>Written reason (required)</label><textarea id="reviewReason"></textarea><button style="margin-top:12px" onclick="submitReview(${id})">Save decision</button></div>`;reviewArea.scrollIntoView({behavior:'smooth'})}
async function submitReview(id){try{const r=await api(`/api/applications/${id}/review`,{method:'POST',body:JSON.stringify({action:reviewAction.value,approved_amount:+reviewAmount.value||null,reason:reviewReason.value})});toast(r.message);renderStaffApplications()}catch(e){toast(e.message)}}
async function renderAudit(){let rows=await api('/api/audit');screen.innerHTML=`<div class="card"><h2>Audit logs</h2><div class="list">${rows.map(r=>`<div class="item"><strong>${r.action}</strong>${r.details}<br><span class="muted">${new Date(r.date).toLocaleString()}</span></div>`).join('')}</div></div>`}
if(token&&user){startApp().catch(()=>logout())}
</script></body></html>'''


@app.get("/", response_class=HTMLResponse)
def index():
    return HTMLResponse(HTML)
