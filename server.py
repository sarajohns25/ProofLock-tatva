"""ProofLock authenticated Case History API.

Run with ``flask --app server run`` after configuring the environment described
in README.md. The existing static workflow continues to work without this API.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
from datetime import date, datetime, timedelta, timezone
from functools import wraps

import mysql.connector
from cachelib import FileSystemCache
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from dotenv import load_dotenv
from flask import Flask, abort, jsonify, redirect, request, send_from_directory, session
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = os.path.dirname(os.path.abspath(__file__))


def load_project_environment(env_file=None):
    """Load the project-root .env before app configuration is created.

    Existing process environment values take precedence over file values.
    dotenv is deliberately silent and never logs the loaded values.
    """
    path = env_file or os.path.join(ROOT, ".env")
    load_dotenv(dotenv_path=path, override=False, verbose=False)


load_project_environment()

PUBLIC_ASSETS = {"index.html", "verify.html", "account.html", "case-history.html",
                 "app.js", "account.js", "case-history.js", "style.css"}
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
HASH_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")
TX_RE = HASH_RE
WALLET_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
NETWORK = "Ethereum Sepolia"


def _required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Required environment variable {name} is not set")
    return value


def _db_config() -> dict:
    return {
        "host": _required_env("PROOFLOCK_DB_HOST"),
        "port": int(os.environ.get("PROOFLOCK_DB_PORT", "3306")),
        "user": _required_env("PROOFLOCK_DB_USER"),
        "password": _required_env("PROOFLOCK_DB_PASSWORD"),
        "database": _required_env("PROOFLOCK_DB_NAME"),
        "autocommit": False,
        "connection_timeout": 5,
        "time_zone": "+00:00",
    }


def _note_cipher() -> AESGCM:
    raw = _required_env("PROOFLOCK_NOTE_ENCRYPTION_KEY")
    try:
        key = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    except Exception as exc:
        raise RuntimeError("PROOFLOCK_NOTE_ENCRYPTION_KEY must be base64url encoded") from exc
    if len(key) != 32:
        raise RuntimeError("PROOFLOCK_NOTE_ENCRYPTION_KEY must decode to 32 bytes")
    return AESGCM(key)


def _encrypt_note(value: str) -> bytes | None:
    if not value:
        return None
    nonce = secrets.token_bytes(12)
    return nonce + _note_cipher().encrypt(nonce, value.encode("utf-8"), b"prooflock-context-v1")


def _decrypt_note(value: bytes | None) -> str:
    if not value:
        return ""
    return _note_cipher().decrypt(value[:12], value[12:], b"prooflock-context-v1").decode("utf-8")


def _import_datetime(value):
    """Parse an imported UTC timestamp without manufacturing a replacement."""
    if value is None or value == "":
        return None
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        try:
            return datetime.fromtimestamp(value, timezone.utc).replace(tzinfo=None)
        except (OverflowError, OSError, ValueError):
            raise ValueError("Invalid timestamp")
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("Invalid timestamp")
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).replace(tzinfo=None)
    raise ValueError("Invalid timestamp")


def validate_history_record(record):
    """Validate one original local-history record; preserve supplied spellings."""
    if not isinstance(record, dict):
        raise ValueError("Invalid case record")
    case_ref = record.get("caseReference")
    bundle = record.get("bundleFingerprint")
    transaction = record.get("transactionHash") or None
    wallet = record.get("walletAddress") or None
    network = record.get("network") or None
    chain_id = record.get("chainId")
    if not isinstance(case_ref, str) or not case_ref.strip() or len(case_ref) > 120:
        raise ValueError("Invalid case reference")
    if not isinstance(bundle, str) or not HASH_RE.fullmatch(bundle):
        raise ValueError("Invalid bundle fingerprint")
    if transaction is not None and (not isinstance(transaction, str) or not TX_RE.fullmatch(transaction)):
        raise ValueError("Invalid transaction hash")
    if wallet is not None and (not isinstance(wallet, str) or not WALLET_RE.fullmatch(wallet)):
        raise ValueError("Invalid wallet address")
    if network is not None and (not isinstance(network, str) or len(network) > 40):
        raise ValueError("Invalid network")
    if chain_id is not None and (not isinstance(chain_id, int) or isinstance(chain_id, bool) or not 0 < chain_id < 2**64):
        raise ValueError("Invalid chain ID")
    timestamp_value = record.get("timestamp")
    if timestamp_value in (None, "", 0):
        timestamp_value = record.get("sealedAt")
    blockchain_timestamp = _import_datetime(timestamp_value)
    files = record.get("files")
    if not isinstance(files, list) or not 1 <= len(files) <= 1000:
        raise ValueError("Invalid evidence list")
    safe_files = []
    for item in files:
        if not isinstance(item, dict):
            raise ValueError("Invalid evidence entry")
        name = item.get("fileName")
        file_hash = item.get("fileHash")
        size = item.get("fileSize")
        if not isinstance(name, str) or not 1 <= len(name) <= 1024 or "\x00" in name:
            raise ValueError("Invalid evidence filename")
        if not isinstance(file_hash, str) or not HASH_RE.fullmatch(file_hash):
            raise ValueError("Invalid evidence hash")
        if size is not None and (not isinstance(size, int) or isinstance(size, bool) or not 0 <= size <= 2**53 - 1):
            raise ValueError("Invalid evidence size")
        safe_files.append({"fileName": name, "fileHash": file_hash, "fileSize": size})
    serialized = json.dumps(
        {"version": 1, "hashes": sorted(item["fileHash"].lower() for item in safe_files)},
        separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    calculated = "0x" + hashlib.sha256(serialized).hexdigest()
    if not hmac.compare_digest(calculated, bundle.lower()):
        raise ValueError("Bundle fingerprint does not match evidence hashes")

    history_key = next((key for key in ("verificationHistory", "verification_history", "verifications") if key in record), None)
    history = record.get(history_key, []) if history_key else []
    if not isinstance(history, list) or len(history) > 1000:
        raise ValueError("Invalid verification history")
    safe_history = []
    for item in history:
        if not isinstance(item, dict):
            raise ValueError("Invalid verification record")
        try:
            raw = json.dumps(item, ensure_ascii=False, separators=(",", ":"))
        except (TypeError, ValueError):
            raise ValueError("Invalid verification record")
        if len(raw) > 200_000:
            raise ValueError("Verification record is too large")
        ref = item.get("verificationReference", item.get("verification_reference"))
        verified_at = item.get("verificationTimestamp", item.get("verification_timestamp"))
        result = item.get("overallResult", item.get("overall_result"))
        checked = item.get("bundleFingerprintChecked", item.get("bundle_fingerprint_checked"))
        status = item.get("blockchainVerificationStatus", item.get("blockchain_verification_status"))
        evidence = item.get("individualEvidenceResults", item.get("individual_evidence_results"))
        if ref is not None and (not isinstance(ref, str) or len(ref) > 40):
            raise ValueError("Invalid verification reference")
        if result is not None and (not isinstance(result, str) or result not in {"FULL MATCH", "PARTIAL MATCH", "NO MATCH"}):
            raise ValueError("Invalid verification result")
        if checked is not None and (not isinstance(checked, str) or not HASH_RE.fullmatch(checked)):
            raise ValueError("Invalid checked fingerprint")
        if isinstance(status, bool):
            normalized_status = "verified" if status else "not verified"
        elif isinstance(status, str) and status in {"verified", "not verified"}:
            normalized_status = status
        elif status is None:
            normalized_status = None
        else:
            raise ValueError("Invalid blockchain verification status")
        verified_datetime = _import_datetime(verified_at)
        if evidence is not None and not isinstance(evidence, (list, dict, str)):
            raise ValueError("Invalid individual evidence results")
        evidence_json = json.dumps(evidence, ensure_ascii=False, separators=(",", ":")) if evidence is not None else None
        safe_history.append({
            "reference": ref, "timestamp": verified_datetime, "result": result,
            "bundle": checked, "blockchain_status": normalized_status,
            "evidence_json": evidence_json, "source_data": raw,
        })
    return {
        "case_reference": case_ref, "bundle": bundle, "transaction": transaction,
        "wallet": wallet, "network": network, "chain_id": chain_id,
        "timestamp": blockchain_timestamp, "files": safe_files, "verifications": safe_history,
    }


def _connection():
    config = _db_config()
    config.pop("time_zone", None)
    conn = mysql.connector.connect(**config)
    cur = conn.cursor()
    cur.execute("SET time_zone = '+00:00'")
    cur.close()
    return conn


def _json_error(message: str, status: int):
    return jsonify({"error": message}), status


def create_app(test_config: dict | None = None) -> Flask:
    # Do not expose the repository root as a static directory: it contains
    # server code, environment files, schema and tests.
    app = Flask(__name__, static_folder=None)
    app.config.update(
        SECRET_KEY=os.environ.get("PROOFLOCK_SESSION_SECRET", ""),
        SESSION_TYPE="cachelib",
        SESSION_CACHELIB=FileSystemCache(
            os.environ.get("PROOFLOCK_SESSION_DIR", os.path.join(tempfile.gettempdir(), "prooflock-sessions")),
            threshold=500,
            mode=0o600,
        ),
        SESSION_PERMANENT=True,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=os.environ.get("PROOFLOCK_HTTPS", "1") != "0",
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        MAX_CONTENT_LENGTH=256 * 1024,
        JSON_SORT_KEYS=False,
    )
    if test_config:
        app.config.update(test_config)
    if not app.config["SECRET_KEY"] and not app.testing:
        raise RuntimeError("Set PROOFLOCK_SESSION_SECRET before starting the server")
    Session(app)

    limiter = Limiter(get_remote_address, app=app, default_limits=[],
                      storage_uri=os.environ.get("PROOFLOCK_RATE_LIMIT_STORAGE", "memory://"))
    # Route decorators hold weak references to their Limiter. Flask-Limiter omits
    # its normal app.extensions registration when rate limiting is disabled in a
    # test configuration, so retain the instance explicitly for every app.
    app.extensions["prooflock_limiter"] = limiter

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        if request.is_secure or app.config["SESSION_COOKIE_SECURE"]:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    def authenticated(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                return _json_error("Authentication required.", 401)
            return fn(*args, **kwargs)
        return wrapped

    def csrf_valid() -> bool:
        expected = session.get("csrf_token", "")
        supplied = request.headers.get("X-CSRF-Token", "")
        return bool(expected and supplied and hmac.compare_digest(expected, supplied))

    def require_csrf():
        if not csrf_valid():
            return _json_error("The request token is invalid or expired. Refresh and try again.", 400)
        return None

    def db_error():
        app.logger.exception("Case History database operation failed")
        return _json_error("Case History is temporarily unavailable.", 503)

    @app.get("/")
    def home():
        return send_from_directory(ROOT, "index.html")

    @app.get("/account")
    def account_page():
        return send_from_directory(ROOT, "account.html")

    @app.get("/<path:asset>")
    def public_asset(asset):
        if asset == "case-history.html" and not session.get("user_id"):
            return redirect("/account?mode=login&next=%2Fcase-history")
        if asset not in PUBLIC_ASSETS:
            abort(404)
        return send_from_directory(ROOT, asset)

    @app.get("/case-history")
    def case_history_page():
        if not session.get("user_id"):
            return redirect("/account?mode=login&next=%2Fcase-history")
        return send_from_directory(ROOT, "case-history.html")

    @app.get("/api/auth/csrf")
    def csrf_token():
        session.setdefault("csrf_token", secrets.token_urlsafe(32))
        return jsonify({"csrfToken": session["csrf_token"]})

    @app.get("/api/auth/me")
    def current_user():
        if not session.get("user_id"):
            return jsonify({"authenticated": False})
        return jsonify({"authenticated": True, "username": session.get("username", "")})

    @app.post("/api/auth/register")
    @limiter.limit("5 per hour")
    def register():
        invalid = require_csrf()
        if invalid:
            return invalid
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return _json_error("Request data is invalid.", 400)
        username = str(data.get("username", "")).strip()
        email = str(data.get("email", "")).strip().lower()
        password = str(data.get("password", ""))
        if not 2 <= len(username) <= 60 or any(ord(c) < 32 for c in username):
            return _json_error("Enter a username between 2 and 60 characters.", 400)
        if len(email) > 254 or not EMAIL_RE.fullmatch(email):
            return _json_error("Enter a valid email address.", 400)
        if len(password) < 12 or len(password) > 256 or not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
            return _json_error("Use a password of at least 12 characters with letters and numbers.", 400)
        conn = None
        try:
            conn = _connection()
            cur = conn.cursor()
            cur.execute("INSERT INTO users (username,email,password_hash) VALUES (%s,%s,%s)",
                        (username, email, generate_password_hash(password, method="scrypt")))
            conn.commit()
            user_id = cur.lastrowid
            cur.close()
            app.session_interface.regenerate(session)
            session.clear()
            session.permanent = True
            session["user_id"] = user_id
            session["username"] = username
            session["csrf_token"] = secrets.token_urlsafe(32)
            return jsonify({"ok": True, "username": username}), 201
        except mysql.connector.IntegrityError:
            if conn:
                conn.rollback()
            return _json_error("An account with that email already exists.", 409)
        except mysql.connector.Error:
            if conn:
                conn.rollback()
            return db_error()
        finally:
            if conn:
                conn.close()

    @app.post("/api/auth/login")
    @limiter.limit("10 per 15 minutes")
    def login():
        invalid = require_csrf()
        if invalid:
            return invalid
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return _json_error("Request data is invalid.", 400)
        email = str(data.get("email", "")).strip().lower()
        password = str(data.get("password", ""))
        if len(email) > 254 or len(password) > 256:
            return _json_error("Email or password is incorrect.", 401)
        conn = None
        try:
            conn = _connection()
            cur = conn.cursor(dictionary=True)
            cur.execute("SELECT id,username,password_hash,account_status FROM users WHERE email=%s", (email,))
            user = cur.fetchone()
            cur.close()
            if not user or user["account_status"] != "active" or not check_password_hash(user["password_hash"], password):
                return _json_error("Email or password is incorrect.", 401)
            app.session_interface.regenerate(session)
            session.clear()
            session.permanent = True
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["csrf_token"] = secrets.token_urlsafe(32)
            return jsonify({"ok": True, "username": user["username"]})
        except mysql.connector.Error:
            return db_error()
        finally:
            if conn:
                conn.close()

    @app.post("/api/auth/logout")
    @authenticated
    def logout():
        invalid = require_csrf()
        if invalid:
            return invalid
        session.clear()
        response = jsonify({"ok": True})
        response.delete_cookie(app.config.get("SESSION_COOKIE_NAME", "session"),
                               httponly=True, secure=app.config["SESSION_COOKIE_SECURE"],
                               samesite="Lax")
        return response

    def validate_case(data):
        manifest = data.get("manifest")
        if not isinstance(manifest, dict) or manifest.get("format") != "prooflock-case" or manifest.get("version") != 2:
            return None
        case_ref = manifest.get("caseReference", "")
        bundle = str(manifest.get("bundleHash", ""))
        tx = str(data.get("transactionHash", ""))
        wallet = str(data.get("walletAddress", ""))
        files = manifest.get("files")
        if not isinstance(case_ref, str) or not 1 <= len(case_ref) <= 120 or not HASH_RE.fullmatch(bundle) or not TX_RE.fullmatch(tx) or not WALLET_RE.fullmatch(wallet):
            return None
        if not isinstance(files, list) or not 1 <= len(files) <= 1000:
            return None
        safe_files = []
        for item in files:
            if not isinstance(item, dict):
                return None
            name, file_hash, size = item.get("fileName"), item.get("fileHash"), item.get("fileSize")
            if not isinstance(name, str) or not 1 <= len(name) <= 1024 or "\x00" in name:
                return None
            if not isinstance(file_hash, str) or not HASH_RE.fullmatch(file_hash):
                return None
            if size is not None and (not isinstance(size, int) or isinstance(size, bool) or not 0 <= size <= 2**53 - 1):
                return None
            safe_files.append((name, file_hash, size))
        serialized = json.dumps(
            {"version": 1, "hashes": sorted(file_hash.lower() for _, file_hash, _ in safe_files)},
            separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        calculated = "0x" + hashlib.sha256(serialized).hexdigest()
        if not hmac.compare_digest(calculated, bundle.lower()):
            return None
        timestamp = data.get("timestamp")
        if not isinstance(timestamp, int) or isinstance(timestamp, bool) or not 0 < timestamp < 2**63:
            return None
        # Record contract data as sent by the already-successful client transaction;
        # never submit another transaction from this service.
        return (case_ref, bundle, tx, wallet, timestamp, safe_files)

    @app.get("/api/cases")
    @authenticated
    def list_cases():
        conn = None
        try:
            conn = _connection()
            cur = conn.cursor(dictionary=True)
            cur.execute("""SELECT c.id,c.case_reference,c.case_title,c.bundle_fingerprint,
                c.blockchain_transaction_hash,c.blockchain_network,c.blockchain_chain_id,c.wallet_address,
                c.blockchain_timestamp,c.created_at,c.case_status,
                (SELECT COUNT(*) FROM evidence_records e WHERE e.case_id=c.id) AS file_count,
                (SELECT v.overall_result FROM verification_history v WHERE v.case_id=c.id
                    ORDER BY v.verification_timestamp DESC,v.id DESC LIMIT 1) AS latest_verification_result,
                (SELECT v.verification_timestamp FROM verification_history v WHERE v.case_id=c.id
                    ORDER BY v.verification_timestamp DESC,v.id DESC LIMIT 1) AS last_verification_at
                FROM cases c WHERE c.user_id=%s ORDER BY c.created_at DESC""", (session["user_id"],))
            rows = cur.fetchall()
            cur.close()
            return jsonify({"cases": [{**row, "created_at": row["created_at"].isoformat() + "Z" if row["created_at"] else None,
                                        "blockchain_timestamp": int(row["blockchain_timestamp"].replace(tzinfo=timezone.utc).timestamp()) if row["blockchain_timestamp"] else None,
                                        "blockchain_chain_id": row["blockchain_chain_id"],
                                        "last_verification_at": row["last_verification_at"].isoformat() + "Z" if row["last_verification_at"] else None}
                                       for row in rows]})
        except mysql.connector.Error:
            return db_error()
        finally:
            if conn:
                conn.close()

    @app.post("/api/cases")
    @authenticated
    def create_case():
        invalid = require_csrf()
        if invalid:
            return invalid
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return _json_error("Request data is invalid.", 400)
        validated = validate_case(data)
        if not validated:
            return _json_error("Case data is invalid or incomplete.", 400)
        case_ref, bundle, tx_hash, wallet, timestamp, files = validated
        network = data.get("network", NETWORK)
        chain_id = data.get("chainId", 11155111)
        if not isinstance(network, str) or not 1 <= len(network) <= 40:
            return _json_error("Blockchain network is invalid.", 400)
        if not isinstance(chain_id, int) or isinstance(chain_id, bool) or chain_id < 1:
            return _json_error("Blockchain chain ID is invalid.", 400)
        note = data.get("contextNote", "")
        platform = data.get("platform", "")
        incident = data.get("incidentDate") or None
        title = data.get("caseTitle", "")
        if not isinstance(note, str) or len(note) > 5000 or not isinstance(platform, str) or len(platform) > 200:
            return _json_error("Case context is invalid.", 400)
        if not isinstance(title, str) or len(title) > 200:
            return _json_error("Case title is invalid.", 400)
        if incident:
            try:
                incident = date.fromisoformat(incident)
            except (TypeError, ValueError):
                return _json_error("Incident date is invalid.", 400)
        try:
            encrypted_note = _encrypt_note(note)
        except RuntimeError:
            return _json_error("Case History encryption is not configured.", 503)
        conn = None
        try:
            conn = _connection()
            conn.start_transaction()
            cur = conn.cursor(dictionary=True)
            cur.execute("SELECT id,user_id,bundle_fingerprint,case_reference FROM cases WHERE blockchain_transaction_hash=%s", (tx_hash,))
            duplicate = cur.fetchone()
            if duplicate:
                if (duplicate["user_id"] == session["user_id"] and
                        duplicate["bundle_fingerprint"].lower() == bundle.lower() and
                        duplicate["case_reference"] == case_ref):
                    conn.commit()
                    return jsonify({"ok": True, "id": duplicate["id"], "alreadySaved": True})
                conn.rollback()
                return _json_error("This transaction is already associated with another account.", 409)
            cur.execute("""INSERT INTO cases (case_reference,user_id,case_title,context_note_ciphertext,
                platform,incident_date,bundle_fingerprint,blockchain_transaction_hash,
                blockchain_network,blockchain_chain_id,wallet_address,blockchain_timestamp,case_status)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'sealed')""",
                (case_ref, session["user_id"], title or None, encrypted_note, platform or None,
                 incident, bundle, tx_hash, network, chain_id, wallet,
                 datetime.fromtimestamp(timestamp, timezone.utc).replace(tzinfo=None)))
            case_id = cur.lastrowid
            cur.executemany("""INSERT INTO evidence_records
                (case_id,expected_filename,expected_sha256,file_size) VALUES (%s,%s,%s,%s)""",
                [(case_id, name, file_hash, size) for name, file_hash, size in files])
            conn.commit()
            cur.close()
            return jsonify({"ok": True, "id": case_id}), 201
        except mysql.connector.IntegrityError:
            if conn:
                conn.rollback()
            return _json_error("This case reference or transaction is already saved.", 409)
        except mysql.connector.Error:
            if conn:
                conn.rollback()
            return db_error()
        finally:
            if conn:
                conn.close()

    @app.post("/api/cases/import")
    @authenticated
    @limiter.limit("10 per hour")
    def import_case_history():
        invalid = require_csrf()
        if invalid:
            return invalid
        data = request.get_json(silent=True) or {}
        if (not isinstance(data, dict) or data.get("format") != "prooflock-case-history" or
                type(data.get("version")) is not int or data.get("version") != 1 or
                not isinstance(data.get("cases"), list) or
                not 1 <= len(data["cases"]) <= 500):
            return _json_error("Unsupported or malformed browser-history export.", 400)
        try:
            cases = [validate_history_record(record) for record in data["cases"]]
        except ValueError:
            return _json_error("The history file contains invalid case or verification data.", 400)

        conn = None
        imported = 0
        duplicates = 0
        case_ids = []
        try:
            conn = _connection()
            conn.start_transaction()
            cur = conn.cursor(dictionary=True)

            def find_existing(record):
                # Use ordinary SELECT so the least-privilege runtime account
                # needs only SELECT/INSERT. Unique indexes arbitrate concurrent
                # duplicate imports; the IntegrityError path rechecks afterward.
                if record["transaction"] is not None:
                    cur.execute("SELECT id,user_id,case_reference,bundle_fingerprint FROM cases WHERE blockchain_transaction_hash=%s",
                                (record["transaction"],))
                else:
                    cur.execute("SELECT id,user_id,case_reference,bundle_fingerprint FROM cases WHERE user_id=%s AND case_reference=%s",
                                (session["user_id"], record["case_reference"]))
                return cur.fetchone()

            def same_owned_case(existing, record):
                return bool(existing and
                    existing["user_id"] == session["user_id"] and
                    existing["case_reference"] == record["case_reference"] and
                    existing["bundle_fingerprint"].lower() == record["bundle"].lower())

            for record in cases:
                existing = find_existing(record)
                if existing:
                    if not same_owned_case(existing, record):
                        conn.rollback()
                        return _json_error("A case conflicts with a record already saved under an account.", 409)
                    duplicates += 1
                    case_ids.append(existing["id"])
                    continue
                cur.execute("""INSERT INTO cases (case_reference,user_id,context_note_ciphertext,
                    bundle_fingerprint,blockchain_transaction_hash,blockchain_network,
                    blockchain_chain_id,wallet_address,blockchain_timestamp,case_status)
                    VALUES (%s,%s,NULL,%s,%s,%s,%s,%s,%s,'sealed')""",
                    (record["case_reference"], session["user_id"], record["bundle"],
                     record["transaction"], record["network"], record["chain_id"],
                     record["wallet"], record["timestamp"]))
                case_id = cur.lastrowid
                cur.executemany("""INSERT INTO evidence_records
                    (case_id,expected_filename,expected_sha256,file_size) VALUES (%s,%s,%s,%s)""",
                    [(case_id, item["fileName"], item["fileHash"], item["fileSize"])
                     for item in record["files"]])
                for verification in record["verifications"]:
                    cur.execute("""INSERT INTO verification_history (case_id,user_id,
                        verification_reference,verification_timestamp,overall_result,
                        bundle_fingerprint_checked,blockchain_verification_status,
                        individual_evidence_results,source_data)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (case_id, session["user_id"], verification["reference"],
                         verification["timestamp"], verification["result"],
                         verification["bundle"], verification["blockchain_status"],
                         verification["evidence_json"], verification["source_data"]))
                imported += 1
                case_ids.append(case_id)
            conn.commit()
            return jsonify({"ok": True, "imported": imported, "duplicates": duplicates, "caseIds": case_ids}), 200
        except mysql.connector.IntegrityError:
            if conn:
                conn.rollback()
                # A concurrent import may have inserted the same transaction
                # after our initial SELECT. Treat a full exact match as an
                # idempotent retry; otherwise keep the batch rolled back.
                try:
                    cur = conn.cursor(dictionary=True)
                    raced_case_ids = []
                    for record in cases:
                        existing = find_existing(record)
                        if not same_owned_case(existing, record):
                            return _json_error("The history import conflicts with an existing case.", 409)
                        raced_case_ids.append(existing["id"])
                    return jsonify({"ok": True, "imported": 0, "duplicates": len(cases),
                                    "caseIds": raced_case_ids}), 200
                except mysql.connector.Error:
                    return _json_error("The history import conflicts with an existing case.", 409)
            return _json_error("The history import conflicts with an existing case.", 409)
        except mysql.connector.Error:
            if conn:
                conn.rollback()
            return db_error()
        finally:
            if conn:
                conn.close()

    def owned_case(conn, case_id: int):
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM cases WHERE id=%s AND user_id=%s", (case_id, session["user_id"]))
        row = cur.fetchone()
        cur.close()
        return row

    @app.get("/api/cases/<int:case_id>")
    @authenticated
    def case_detail(case_id):
        conn = None
        try:
            conn = _connection()
            row = owned_case(conn, case_id)
            if not row:
                return _json_error("Case not found.", 404)
            cur = conn.cursor(dictionary=True)
            cur.execute("SELECT expected_filename,expected_sha256,file_size,created_at FROM evidence_records WHERE case_id=%s ORDER BY id", (case_id,))
            files = cur.fetchall()
            cur.close()
            row["context_note"] = _decrypt_note(row.pop("context_note_ciphertext"))
            row["incident_date"] = row["incident_date"].isoformat() if row["incident_date"] else None
            row["blockchain_timestamp"] = int(row["blockchain_timestamp"].replace(tzinfo=timezone.utc).timestamp()) if row["blockchain_timestamp"] else None
            row["created_at"] = row["created_at"].isoformat() + "Z" if row["created_at"] else None
            row["files"] = [{**file, "created_at": file["created_at"].isoformat() + "Z"} for file in files]
            return jsonify({"case": row})
        except Exception:
            return db_error()
        finally:
            if conn:
                conn.close()

    @app.get("/api/cases/<int:case_id>/verifications")
    @authenticated
    def verification_history(case_id):
        conn = None
        try:
            conn = _connection()
            if not owned_case(conn, case_id):
                return _json_error("Case not found.", 404)
            cur = conn.cursor(dictionary=True)
            cur.execute("""SELECT id,verification_reference,verification_timestamp,overall_result,
                bundle_fingerprint_checked,blockchain_verification_status,individual_evidence_results,source_data
                FROM verification_history WHERE case_id=%s AND user_id=%s ORDER BY verification_timestamp DESC""",
                (case_id, session["user_id"]))
            rows = cur.fetchall()
            cur.close()
            for row in rows:
                row["verification_timestamp"] = row["verification_timestamp"].isoformat() + "Z" if row["verification_timestamp"] else None
            return jsonify({"verifications": rows})
        except mysql.connector.Error:
            return db_error()
        finally:
            if conn:
                conn.close()

    @app.post("/api/cases/<int:case_id>/verifications")
    @authenticated
    def add_verification(case_id):
        invalid = require_csrf()
        if invalid:
            return invalid
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return _json_error("Request data is invalid.", 400)
        result = data.get("overallResult")
        bundle = data.get("bundleFingerprintChecked")
        evidence = data.get("individualEvidenceResults")
        if result not in {"FULL MATCH", "PARTIAL MATCH", "NO MATCH"} or not isinstance(bundle, str) or not HASH_RE.fullmatch(bundle):
            return _json_error("Verification result is invalid.", 400)
        if not isinstance(evidence, list) or len(evidence) > 1000:
            return _json_error("Evidence results are invalid.", 400)
        try:
            encoded = __import__("json").dumps(evidence, ensure_ascii=False, separators=(",", ":"))
        except (TypeError, ValueError):
            return _json_error("Evidence results are invalid.", 400)
        if len(encoded) > 200_000:
            return _json_error("Evidence results are too large.", 400)
        conn = None
        try:
            conn = _connection()
            conn.start_transaction()
            if not owned_case(conn, case_id):
                conn.rollback()
                return _json_error("Case not found.", 404)
            reference = "PLV-" + secrets.token_hex(12).upper()
            cur = conn.cursor()
            cur.execute("""INSERT INTO verification_history (case_id,user_id,verification_reference,
                verification_timestamp,overall_result,bundle_fingerprint_checked,
                blockchain_verification_status,individual_evidence_results)
                VALUES (%s,%s,%s,UTC_TIMESTAMP(),%s,%s,%s,%s)""",
                (case_id, session["user_id"], reference, result, bundle,
                 "verified" if data.get("blockchainVerificationStatus") is True else "not verified", encoded))
            verification_id = cur.lastrowid
            conn.commit()
            cur.close()
            return jsonify({"ok": True, "id": verification_id, "reference": reference}), 201
        except mysql.connector.Error:
            if conn:
                conn.rollback()
            return db_error()
        finally:
            if conn:
                conn.close()

    @app.errorhandler(413)
    def too_large(_error):
        return _json_error("Request is too large.", 413)

    @app.errorhandler(429)
    def rate_limited(_error):
        return _json_error("Too many attempts. Wait before trying again.", 429)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5500")), debug=False)
