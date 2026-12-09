from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import Role, User, Vendor
from ..schemas import LoginIn, RegisterIn, TokenOut, UserOut, VendorRegisterIn
from ..security import create_access_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
settings = get_settings()


def _ensure_email_free(db: Session, email: str) -> None:
    if db.query(User).filter(User.email == email.lower()).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")


@router.post("/register", response_model=TokenOut, status_code=201)
def register_customer(data: RegisterIn, db: Session = Depends(get_db)):
    _ensure_email_free(db, data.email)
    user = User(email=data.email.lower(), full_name=data.full_name,
                password_hash=hash_password(data.password), role=Role.customer)
    db.add(user)
    db.commit()
    return TokenOut(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.post("/register-vendor", response_model=TokenOut, status_code=201)
def register_vendor(data: VendorRegisterIn, db: Session = Depends(get_db)):
    """Creates the user and a *pending* vendor profile. The vendor can log in and
    see their status, but cannot list products until an admin approves them."""
    _ensure_email_free(db, data.email)
    if db.query(Vendor).filter(Vendor.store_name == data.store_name).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Store name is already taken")
    user = User(email=data.email.lower(), full_name=data.full_name,
                password_hash=hash_password(data.password), role=Role.vendor)
    user.vendor = Vendor(store_name=data.store_name, description=data.description, phone=data.phone,
                         gstin=data.gstin, commission_rate=settings.default_commission_rate)
    db.add(user)
    db.commit()
    return TokenOut(access_token=create_access_token(user), user=UserOut.model_validate(user))


def _authenticate(db: Session, email: str, password: str) -> User:
    user = db.query(User).filter(User.email == email.lower()).first()
    # same message for unknown email and wrong password: don't leak which accounts exist
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account is disabled")
    return user


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = _authenticate(db, data.email, data.password)
    return TokenOut(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.post("/token", response_model=TokenOut, include_in_schema=True)
def token(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """OAuth2 form endpoint so the Swagger 'Authorize' button works."""
    user = _authenticate(db, form.username, form.password)
    return TokenOut(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    out = UserOut.model_validate(user).model_dump()
    if user.vendor:
        out["vendor"] = {"id": user.vendor.id, "store_name": user.vendor.store_name,
                         "status": user.vendor.status.value, "rejection_reason": user.vendor.rejection_reason}
    return out
