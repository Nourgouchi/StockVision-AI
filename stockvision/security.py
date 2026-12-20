import base64
import hashlib
import hmac
import os
import secrets
import time

from stockvision.db import query


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return f"{salt}:{digest.hex()}"


def authenticate(username, password):
    rows = query("SELECT u.*,COALESCE(a.revision,0) AS revision FROM users u LEFT JOIN account_access a ON a.username=u.username WHERE u.username=:name AND COALESCE(a.enabled,1)=1", name=username)
    stored = rows[0]["password_hash"] if rows else "0" * 32 + ":" + "0" * 128
    matches = hmac.compare_digest(stored, password_hash(password, stored.split(":")[0]))
    return rows[0] if rows and matches else None


def signature(payload):
    secret = os.environ.get("APP_SECRET", "")
    if len(secret) < 32:
        raise RuntimeError("APP_SECRET doit contenir au moins 32 caractères")
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


def issue(username, revision):
    payload = base64.urlsafe_b64encode(f"{username}:{revision}:{int(time.time()) + 3600}".encode()).decode()
    return f"{payload}.{signature(payload)}"


def verify(token):
    try:
        payload, digest = token.split(".", 1)
        if not hmac.compare_digest(signature(payload), digest):
            return None
        username, revision, expiry = base64.urlsafe_b64decode(payload).decode().rsplit(":", 2)
        if int(expiry) <= time.time():
            return None
        rows = query("""SELECT u.username,u.role FROM users u LEFT JOIN account_access a ON a.username=u.username
                        WHERE u.username=:name AND COALESCE(a.enabled,1)=1 AND COALESCE(a.revision,0)=:rev""",
                     name=username, rev=int(revision))
        return rows[0] if rows else None
    except (ValueError, UnicodeError):
        return None

