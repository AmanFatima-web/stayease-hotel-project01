"""StayEase hotel reservation backend (Flask REST API v1)."""
import base64
import os
import re
import socket
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from functools import wraps

import bcrypt
import jwt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from dotenv import load_dotenv
from flask import Flask, g, jsonify, request
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

load_dotenv()


def env(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing environment variable: {name}")
    return value


app = Flask(__name__)
# Nginx sits in front: trust X-Forwarded-Proto / X-Forwarded-For (one proxy)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
app.config["SQLALCHEMY_DATABASE_URI"] = env("DATABASE_URL")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
db = SQLAlchemy(app)

JWT_SECRET = env("JWT_SECRET")
ENC_KEY = base64.b64decode(env("ENC_KEY"))
if len(ENC_KEY) != 32:
    raise RuntimeError("ENC_KEY must be 32 bytes (base64 encoded)")
JWT_MINUTES = int(os.environ.get("JWT_MINUTES", "15"))
LAB_IP = os.environ.get("LAB_IP", "192.168.75.20")
ALLOWED_HOSTS = {h.strip().lower() for h in os.environ.get(
    "ALLOWED_HOSTS",
    "api.lab.local,192.168.75.10,192.168.75.20").split(",") if h.strip()}
COOKIE_NAME = "access_token"
ROOM_PRICES = {  # PKR per night; total bill is calculated on the server
    "Standard Single Room": 6500,
    "Deluxe Double Room": 9500,
    "Executive Suite": 15000,
}
AESGCM_CIPHER = AESGCM(ENC_KEY)


# ---------------------------------------------------------------- models
class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(30), unique=True, nullable=False)
    password_hash = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(10), nullable=False, default="user")
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))


class Reservation(db.Model):
    __tablename__ = "reservations"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    guest_name = db.Column(db.String(100), nullable=False)
    contact_enc = db.Column(db.Text, nullable=False)  # AES-256-GCM, base64(nonce+ct+tag)
    room_category = db.Column(db.String(20), nullable=False)
    check_in_date = db.Column(db.Date, nullable=False)
    nights = db.Column(db.Integer, nullable=False)
    total_bill = db.Column(db.Numeric(10, 2), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))


# --------------------------------------------------------------- helpers
def ok(data=None, message="OK", status=200):
    return jsonify({"success": True, "message": message, "data": data}), status


def fail(error, status):
    return jsonify({"success": False, "message": error}), status


def encrypt_field(plain):
    nonce = os.urandom(12)
    ct = AESGCM_CIPHER.encrypt(nonce, plain.encode(), None)
    return base64.b64encode(nonce + ct).decode()


def decrypt_field(stored):
    try:
        raw = base64.b64decode(stored)
        return AESGCM_CIPHER.decrypt(raw[:12], raw[12:], None).decode()
    except Exception:
        return None


def reservation_dict(r):
    return {"id": r.id, "user_id": r.user_id, "guest_name": r.guest_name,
            "contact": decrypt_field(r.contact_enc),
            "room_category": r.room_category,
            "check_in_date": r.check_in_date.isoformat(),
            "nights": r.nights, "total_bill": float(r.total_bill)}


def make_token(user):
    now = datetime.now(timezone.utc)
    claims = {"sub": str(user.id), "username": user.username, "role": user.role,
              "iat": now, "exp": now + timedelta(minutes=JWT_MINUTES)}
    return jwt.encode(claims, JWT_SECRET, algorithm="HS256")


def current_user():
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    try:
        claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        return db.session.get(User, int(claims["sub"]))
    except Exception:
        return None


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        user = current_user()
        if user is None:
            return fail("Authentication required", 401)
        g.user = user
        return fn(*a, **kw)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*a, **kw):
        if g.user.role != "admin":
            return fail("Admin access required", 403)
        return fn(*a, **kw)
    return wrapper


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def validate_password(pw):
    if not isinstance(pw, str) or not (8 <= len(pw) <= 72):
        return "Password must be 8-72 characters"
    return None


def validate_reservation(d):
    name = d.get("guest_name")
    contact = d.get("contact")
    room = d.get("room_category")
    if not isinstance(name, str) or not (2 <= len(name.strip()) <= 100):
        return None, "guest_name must be 2-100 characters"
    if not isinstance(contact, str) or not re.fullmatch(r"[0-9+\- ]{7,20}", contact):
        return None, "contact must be a phone number or CNIC (digits, +, -)"
    if room not in ROOM_PRICES:
        return None, "room_category must be one of " + ", ".join(ROOM_PRICES)
    try:
        check_in = date.fromisoformat(str(d.get("check_in_date")))
    except ValueError:
        return None, "check_in_date must be YYYY-MM-DD"
    nights = d.get("nights")
    if isinstance(nights, bool) or not isinstance(nights, int) or not (1 <= nights <= 60):
        return None, "nights must be an integer between 1 and 60"
    bill = Decimal(ROOM_PRICES[room] * nights)  # never trust the client's total
    return {"guest_name": name.strip(), "contact": contact, "room_category": room,
            "check_in_date": check_in, "nights": nights, "total_bill": bill}, None


# ------------------------------------------------------------ middleware
@app.before_request
def check_host():
    host = request.host.split(":")[0].lower()
    if host not in ALLOWED_HOSTS:
        return fail("Host not allowed", 400)


@app.errorhandler(Exception)
def handle_error(e):
    if isinstance(e, HTTPException):
        return fail(e.description, e.code)
    app.logger.exception("Unhandled error")
    return fail("Internal server error", 500)


# ---------------------------------------------------------------- health
@app.get("/api/v1/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        reachable = True
    except Exception:
        reachable = False
    return jsonify({"hostname": socket.gethostname(), "ip": LAB_IP,
                    "db_reachable": reachable})


# ------------------------------------------------------------------ auth
@app.post("/api/v1/auth/register")
def register():
    d = body()
    if d is None:
        return fail("JSON body required", 400)
    username, pw = d.get("username"), d.get("password")
    if not isinstance(username, str) or not re.fullmatch(r"[A-Za-z0-9_]{3,30}", username):
        return fail("username must be 3-30 letters, digits or underscore", 400)
    err = validate_password(pw)
    if err:
        return fail(err, 400)
    if User.query.filter_by(username=username).first():
        return fail("Username already taken", 400)
    hashed = bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=12)).decode()
    user = User(username=username, password_hash=hashed, role="user")
    db.session.add(user)
    db.session.commit()
    return ok({"id": user.id, "username": user.username, "role": user.role},
              "Registered", 201)


@app.post("/api/v1/auth/login")
def login():
    d = body()
    if d is None:
        return fail("JSON body required", 400)
    username, pw = d.get("username"), d.get("password")
    if not isinstance(username, str) or not isinstance(pw, str) or not username or not pw:
        return fail("username and password required", 400)
    user = User.query.filter_by(username=username).first()
    if not user or not bcrypt.checkpw(pw.encode()[:72], user.password_hash.encode()):
        return fail("Invalid credentials", 401)
    resp, status = ok({"username": user.username, "role": user.role}, "Logged in")
    resp.set_cookie(COOKIE_NAME, make_token(user), max_age=JWT_MINUTES * 60,
                    httponly=True, secure=False, samesite="Lax", path="/")
    return resp, status


@app.post("/api/v1/auth/logout")
def logout():
    resp, status = ok(None, "Logged out")
    resp.delete_cookie(COOKIE_NAME, path="/", httponly=True, secure=False, samesite="Lax")
    return resp, status


@app.get("/api/v1/auth/me")
@login_required
def me():
    return ok({"id": g.user.id, "username": g.user.username, "role": g.user.role})


@app.post("/api/v1/auth/change-password")
@login_required
def change_password():
    d = body()
    if d is None:
        return fail("JSON body required", 400)
    old, new = d.get("current_password"), d.get("new_password")
    if not isinstance(old, str) or not bcrypt.checkpw(old.encode()[:72], g.user.password_hash.encode()):
        return fail("Current password is incorrect", 400)
    err = validate_password(new)
    if err:
        return fail(err, 400)
    g.user.password_hash = bcrypt.hashpw(new.encode(), bcrypt.gensalt(rounds=12)).decode()
    db.session.commit()
    return ok(None, "Password changed")


# ---------------------------------------------------------- reservations
def get_owned(rid):
    r = db.session.get(Reservation, rid)
    if r is None:
        return None, fail("Reservation not found", 404)
    if r.user_id != g.user.id and g.user.role != "admin":
        return None, fail("You cannot access this reservation", 403)
    return r, None


@app.get("/api/v1/reservations")
@login_required
def list_reservations():
    q = Reservation.query
    if g.user.role != "admin":
        q = q.filter_by(user_id=g.user.id)
    return ok([reservation_dict(r) for r in q.order_by(Reservation.id.desc()).all()])


@app.post("/api/v1/reservations")
@login_required
def create_reservation():
    d = body()
    if d is None:
        return fail("JSON body required", 400)
    clean, err = validate_reservation(d)
    if err:
        return fail(err, 400)
    r = Reservation(user_id=g.user.id, guest_name=clean["guest_name"],
                    contact_enc=encrypt_field(clean["contact"]),
                    room_category=clean["room_category"],
                    check_in_date=clean["check_in_date"], nights=clean["nights"],
                    total_bill=clean["total_bill"])
    db.session.add(r)
    db.session.commit()
    return ok(reservation_dict(r), "Reservation created", 201)


@app.get("/api/v1/reservations/<int:rid>")
@login_required
def get_reservation(rid):
    r, err = get_owned(rid)
    return err if err else ok(reservation_dict(r))


@app.put("/api/v1/reservations/<int:rid>")
@login_required
def update_reservation(rid):
    r, err = get_owned(rid)
    if err:
        return err
    d = body()
    if d is None:
        return fail("JSON body required", 400)
    clean, verr = validate_reservation(d)
    if verr:
        return fail(verr, 400)
    r.guest_name = clean["guest_name"]
    r.contact_enc = encrypt_field(clean["contact"])
    r.room_category = clean["room_category"]
    r.check_in_date = clean["check_in_date"]
    r.nights = clean["nights"]
    r.total_bill = clean["total_bill"]
    db.session.commit()
    return ok(reservation_dict(r), "Reservation updated")


@app.delete("/api/v1/reservations/<int:rid>")
@login_required
def delete_reservation(rid):
    r, err = get_owned(rid)
    if err:
        return err
    db.session.delete(r)
    db.session.commit()
    return ok(None, "Reservation deleted")


# ----------------------------------------------------------------- admin
@app.get("/api/v1/admin/users")
@admin_required
def admin_users():
    users = User.query.order_by(User.id).all()
    return ok([{"id": u.id, "username": u.username, "role": u.role,
                "reservations": Reservation.query.filter_by(user_id=u.id).count()}
               for u in users])
