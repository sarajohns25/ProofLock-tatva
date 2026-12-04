"""Security integration tests; enabled only against an explicitly disposable MySQL DB."""
import os
import hashlib
import json
import io
import secrets
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

TEST_CONFIGURED = all(os.environ.get(f"PROOFLOCK_TEST_DB_{key}") for key in ("HOST", "USER", "PASSWORD", "NAME"))


class CaseHistoryUnauthenticatedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import base64
        os.environ.setdefault("PROOFLOCK_SESSION_SECRET", secrets.token_hex(32))
        os.environ.setdefault("PROOFLOCK_NOTE_ENCRYPTION_KEY", base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("="))
        import server
        cls.server = server
        cls.app = server.create_app({"TESTING": True, "SECRET_KEY": secrets.token_hex(32),
                                     "SESSION_COOKIE_SECURE": False})

    def setUp(self):
        self.client = self.app.test_client()

    def test_protected_resources_require_authentication(self):
        self.assertEqual(self.client.get("/api/cases").status_code, 401)
        self.assertEqual(self.client.get("/api/cases/1").status_code, 401)
        self.assertEqual(self.client.get("/api/cases/1/verifications").status_code, 401)
        self.assertEqual(self.client.get("/case-history").status_code, 302)
        self.assertEqual(self.client.get("/case-history.html").status_code, 302)
        self.assertEqual(self.client.post("/api/cases/import", json={}).status_code, 401)

    def test_flask_homepage_serves_original_local_records_and_workflow_assets(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        for element_id in (b"caseHistory", b"exportHistoryButton", b"clearHistoryButton", b"historyEmpty", b"caseHistoryList"):
            self.assertIn(element_id, home.data)
        self.assertIn(b'href="index.html#caseHistory"', home.data)
        self.assertIn(b'href="account.html?mode=login&next=%2Fcase-history"', home.data)
        self.assertIn(b'href="case-history.html"', home.data)
        self.assertIn('os.environ.get("PORT", "5500")', Path(self.server.__file__).read_text(encoding="utf-8"))
        home.close()
        app_script = self.client.get("/app.js")
        self.assertEqual(app_script.status_code, 200)
        self.assertIn(b"prooflock-case-history-v1", app_script.data)
        self.assertIn(b"function exportCaseHistory()", app_script.data)
        self.assertIn(b"function clearCaseHistory()", app_script.data)
        app_script.close()
        verify_page = self.client.get("/verify.html")
        self.assertEqual(verify_page.status_code, 200)
        verify_page.close()
        stylesheet = self.client.get("/style.css")
        self.assertEqual(stylesheet.status_code, 200)
        stylesheet.close()

    def test_csrf_rejection_and_secure_page_headers(self):
        self.assertEqual(self.client.post("/api/auth/login", json={"email": "x", "password": "x"}).status_code, 400)
        with self.client.session_transaction() as stored:
            stored["user_id"] = 1
            stored["csrf_token"] = "required-token"
        self.assertEqual(self.client.post("/api/cases/import", json={},
                                          headers={"X-CSRF-Token": "wrong-token"}).status_code, 400)
        page = self.client.get("/account")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"PROOFLOCK", page.data)
        self.assertEqual(page.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(page.headers["X-Frame-Options"], "DENY")
        page.close()
        style = self.client.get("/style.css")
        self.assertEqual(style.status_code, 200)
        style.close()
        self.assertEqual(self.client.get("/server.py").status_code, 404)
        self.assertEqual(self.client.get("/.env.example").status_code, 404)

    def test_repository_relative_account_navigation_and_static_host_notice(self):
        with self.app.test_client() as authenticated:
            with authenticated.session_transaction() as stored:
                stored["user_id"] = 1
                stored["username"] = "test"
        for page in ("/", "/verify.html", "/account.html", "/case-history.html"):
            response = authenticated.get(page)
            self.assertEqual(response.status_code, 200, page)
            self.assertIn(b'href="account.html', response.data, page)
            response.close()
        account_script = authenticated.get("/account.js")
        self.assertEqual(account_script.status_code, 200)
        self.assertIn(b"static GitHub Pages deployment", account_script.data)
        self.assertIn(b"configured PROOFLOCK backend", account_script.data)
        account_script.close()

    def test_flask_account_page_serves_assets_and_keeps_api_working(self):
        page = self.client.get("/account.html?mode=register")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'href="style.css"', page.data)
        self.assertIn(b'src="account.js"', page.data)
        page.close()
        style = self.client.get("/style.css")
        self.assertEqual(style.status_code, 200)
        style.close()
        script = self.client.get("/account.js")
        self.assertEqual(script.status_code, 200)
        script.close()
        csrf = self.client.get("/api/auth/csrf")
        self.assertEqual(csrf.status_code, 200)

    def test_context_note_encryption_round_trip(self):
        plaintext = "private context test"
        ciphertext = self.server._encrypt_note(plaintext)
        self.assertNotIn(plaintext.encode(), ciphertext)
        self.assertEqual(self.server._decrypt_note(ciphertext), plaintext)

    def test_project_environment_loader_reads_root_dotenv_without_logging(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            Path(temp_dir, ".env").write_text(
                "PROOFLOCK_DB_HOST=dotenv-test.invalid\nPROOFLOCK_DB_PORT=3307\n"
                "PROOFLOCK_DB_PASSWORD=dummy-test-value\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {}, clear=True), patch.object(self.server, "ROOT", temp_dir):
                output = io.StringIO()
                with redirect_stdout(output), redirect_stderr(output):
                    self.server.load_project_environment()
                self.assertEqual(os.environ["PROOFLOCK_DB_HOST"], "dotenv-test.invalid")
                self.assertEqual(os.environ["PROOFLOCK_DB_PORT"], "3307")
                self.assertEqual(os.environ["PROOFLOCK_DB_PASSWORD"], "dummy-test-value")
                self.assertEqual(output.getvalue(), "")

    def test_import_record_validation_preserves_available_fields_and_rejects_bad_hashes(self):
        file_hash = "0x" + "D" * 64
        serialized = json.dumps({"version": 1, "hashes": [file_hash.lower()]}, separators=(",", ":")).encode()
        bundle = "0x" + hashlib.sha256(serialized).hexdigest().upper()
        record = {
            "caseReference": "PL-Import-Validation",
            "bundleFingerprint": bundle,
            "transactionHash": "0x" + "E" * 64,
            "walletAddress": "0x" + "fF" * 20,
            "network": "Original Network",
            "chainId": 77,
            "timestamp": 1234567890,
            "files": [{"fileName": "legacy.txt", "fileHash": file_hash}],
        }
        validated = self.server.validate_history_record(record)
        self.assertEqual(validated["bundle"], bundle)
        self.assertEqual(validated["transaction"], record["transactionHash"])
        self.assertEqual(validated["wallet"], record["walletAddress"])
        self.assertEqual(validated["network"], record["network"])
        self.assertIsNone(validated["files"][0]["fileSize"])
        record["files"][0]["fileHash"] = "0x" + "0" * 64
        with self.assertRaises(ValueError):
            self.server.validate_history_record(record)

    def test_user_facing_branding_is_canonical(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        for name in ("index.html", "verify.html", "account.html", "case-history.html"):
            source = (root / name).read_text(encoding="utf-8")
            self.assertNotIn("PROOFLOCK TATVA", source.upper())
        app_source = (root / "app.js").read_text(encoding="utf-8")
        self.assertIn('pdf.text("PROOFLOCK", 18, 17)', app_source)
        self.assertIn('pdf.text("PROOFLOCK", 12, 15)', app_source)


@unittest.skipUnless(TEST_CONFIGURED, "Set PROOFLOCK_TEST_DB_* to a disposable MySQL database")
class CaseHistorySecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import base64
        os.environ.setdefault("PROOFLOCK_SESSION_SECRET", secrets.token_hex(32))
        os.environ.setdefault("PROOFLOCK_NOTE_ENCRYPTION_KEY", base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("="))
        import server
        cls.server = server
        cls._original_db_config = server._db_config
        server._db_config = lambda: {
            "host": os.environ["PROOFLOCK_TEST_DB_HOST"],
            "port": int(os.environ.get("PROOFLOCK_TEST_DB_PORT", "3306")),
            "user": os.environ["PROOFLOCK_TEST_DB_USER"],
            "password": os.environ["PROOFLOCK_TEST_DB_PASSWORD"],
            "database": os.environ["PROOFLOCK_TEST_DB_NAME"],
            "autocommit": False,
            "connection_timeout": 5,
            "time_zone": "+00:00",
        }
        cls.app = server.create_app({"TESTING": True, "SECRET_KEY": secrets.token_hex(32),
                                     "SESSION_COOKIE_SECURE": False})
        cls.client = cls.app.test_client()
        cls.email_a = f"prooflock-a-{secrets.token_hex(8)}@example.test"
        cls.email_b = f"prooflock-b-{secrets.token_hex(8)}@example.test"
        cls.case_id = None
        cls.case_reference = "PL-TEST-" + secrets.token_hex(8).upper()

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "server"):
            try:
                conn = cls.server._connection()
                cur = conn.cursor()
                cur.execute("DELETE FROM users WHERE email IN (%s,%s)", (cls.email_a, cls.email_b))
                conn.commit()
                cur.close()
                conn.close()
            except Exception:
                pass
            cls.server._db_config = cls._original_db_config

    def token(self, client=None):
        response = (client or self.client).get("/api/auth/csrf")
        self.assertEqual(response.status_code, 200)
        return response.json["csrfToken"]

    def post(self, client, path, data):
        return client.post(path, json=data, headers={"X-CSRF-Token": self.token(client)})

    def test_auth_and_owner_scoped_case_and_verification_access(self):
        # Protected routes reject unauthenticated sessions.
        self.assertEqual(self.client.get("/api/cases").status_code, 401)
        self.assertEqual(self.client.get("/case-history").status_code, 302)

        password = "CorrectHorseBattery7!"
        registered = self.post(self.client, "/api/auth/register", {
            "username": "Case Owner A", "email": self.email_a, "password": password
        })
        self.assertEqual(registered.status_code, 201)
        duplicate_client = self.app.test_client()
        duplicate = self.post(duplicate_client, "/api/auth/register", {
            "username": "Duplicate", "email": self.email_a, "password": password
        })
        self.assertEqual(duplicate.status_code, 409)

        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": self.token()})
        bad_login = self.post(self.client, "/api/auth/login", {"email": self.email_a, "password": "wrong"})
        self.assertEqual(bad_login.status_code, 401)
        good_login = self.post(self.client, "/api/auth/login", {"email": self.email_a, "password": password})
        self.assertEqual(good_login.status_code, 200)

        fingerprint = "0x" + hashlib.sha256(json.dumps(
            {"version": 1, "hashes": ["0x" + "c" * 64]}, separators=(",", ":")
        ).encode()).hexdigest()
        transaction = "0x" + "b" * 64
        created = self.post(self.client, "/api/cases", {
            "manifest": {"format": "prooflock-case", "version": 2,
                         "caseReference": self.case_reference, "bundleHash": fingerprint,
                         "files": [{"fileName": "proof.txt", "fileSize": 5, "fileHash": "0x" + "c" * 64}]},
            "transactionHash": transaction, "walletAddress": "0x" + "d" * 40,
            "timestamp": 1234567890, "contextNote": "owner-private test note", "platform": "Test", "incidentDate": "2024-01-02"
        })
        self.assertIn(created.status_code, (200, 201))
        case_id = created.json["id"]
        self.assertEqual(self.client.get(f"/api/cases/{case_id}").json["case"]["context_note"], "owner-private test note")

        owner_verification = self.post(self.client, f"/api/cases/{case_id}/verifications", {
            "overallResult": "FULL MATCH", "bundleFingerprintChecked": fingerprint,
            "blockchainVerificationStatus": True,
            "individualEvidenceResults": [{"status": "MATCH", "expectedName": "proof.txt"}]
        })
        self.assertEqual(owner_verification.status_code, 201)

        other = self.app.test_client()
        self.assertEqual(self.post(other, "/api/auth/register", {
            "username": "Case Owner B", "email": self.email_b, "password": password
        }).status_code, 201)
        self.assertEqual(other.get("/api/cases").json["cases"], [])
        self.assertEqual(other.get(f"/api/cases/{case_id}").status_code, 404)
        self.assertEqual(other.get(f"/api/cases/{case_id}/verifications").status_code, 404)
        denied_write = self.post(other, f"/api/cases/{case_id}/verifications", {
            "overallResult": "NO MATCH", "bundleFingerprintChecked": fingerprint,
            "blockchainVerificationStatus": False, "individualEvidenceResults": []
        })
        self.assertEqual(denied_write.status_code, 404)
        self.assertEqual(other.post(f"/api/cases/{case_id}/delete").status_code, 405)
        self.assertEqual(other.patch(f"/api/cases/{case_id}", json={"caseTitle": "hijacked"}).status_code, 405)

        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": self.token()})
        self.assertEqual(self.client.get(f"/api/cases/{case_id}").status_code, 401)


@unittest.skipUnless(TEST_CONFIGURED, "Set PROOFLOCK_TEST_DB_* to a disposable MySQL database")
class CaseHistoryJsonImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import base64
        os.environ.setdefault("PROOFLOCK_SESSION_SECRET", secrets.token_hex(32))
        os.environ.setdefault("PROOFLOCK_NOTE_ENCRYPTION_KEY", base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("="))
        import server
        cls.server = server
        cls.original_db_config = server._db_config
        server._db_config = lambda: {
            "host": os.environ["PROOFLOCK_TEST_DB_HOST"],
            "port": int(os.environ.get("PROOFLOCK_TEST_DB_PORT", "3306")),
            "user": os.environ["PROOFLOCK_TEST_DB_USER"],
            "password": os.environ["PROOFLOCK_TEST_DB_PASSWORD"],
            "database": os.environ["PROOFLOCK_TEST_DB_NAME"],
            "autocommit": False, "connection_timeout": 5, "time_zone": "+00:00",
        }
        cls.app = server.create_app({"TESTING": True, "RATELIMIT_ENABLED": False,
                                     "SECRET_KEY": secrets.token_hex(32), "SESSION_COOKIE_SECURE": False})
        cls.test_emails = []

    @classmethod
    def tearDownClass(cls):
        try:
            conn = cls.server._connection()
            cur = conn.cursor()
            for email in cls.test_emails:
                cur.execute("DELETE FROM users WHERE email=%s", (email,))
            conn.commit()
            cur.close()
            conn.close()
        except Exception:
            pass
        cls.server._db_config = cls.original_db_config

    def setUp(self):
        self.owner = self.app.test_client()
        self.owner_email = f"history-import-{secrets.token_hex(8)}@example.test"
        self.test_emails.append(self.owner_email)
        self._register(self.owner, self.owner_email, "Original Case Owner")
        self.export, self.original = self._valid_export()

    def _csrf(self, client):
        return client.get("/api/auth/csrf").json["csrfToken"]

    def _post(self, client, path, payload):
        return client.post(path, json=payload, headers={"X-CSRF-Token": self._csrf(client)})

    def _register(self, client, email, username):
        response = self._post(client, "/api/auth/register", {
            "username": username, "email": email, "password": "OriginalCasePassword7!"
        })
        self.assertEqual(response.status_code, 201)

    def _valid_export(self):
        file_hash = "0x" + "C" * 64
        serialized = json.dumps({"version": 1, "hashes": [file_hash.lower()]}, separators=(",", ":")).encode()
        bundle_hash = "0x" + hashlib.sha256(serialized).hexdigest().upper()
        timestamp = 1234567890
        transaction = "0x" + secrets.token_hex(32)
        wallet = "0x" + "Ab" * 20
        verification = {
            "verification_reference": "PLV-" + secrets.token_hex(12),
            "verification_timestamp": "2024-02-03T04:05:06Z",
            "overall_result": "FULL MATCH",
            "bundle_fingerprint_checked": bundle_hash,
            "blockchain_verification_status": "verified",
            "individual_evidence_results": [{"status": "MATCH", "expectedName": "original.txt"}],
            "originalMarker": "retain this source field",
        }
        case_record = {
            "caseReference": "PL-Original-Case-" + secrets.token_hex(8),
            "bundleFingerprint": bundle_hash,
            "fileCount": 1,
            "files": [{"fileName": "Original Evidence.txt", "fileHash": file_hash}],
            "sealedAt": "2009-02-13T23:31:30.000Z",
            "timestamp": timestamp,
            "transactionHash": transaction,
            "walletAddress": wallet,
            "network": "Ethereum Sepolia",
            "chainId": 11155111,
            "verificationHistory": [verification],
        }
        return ({"format": "prooflock-case-history", "version": 1,
                 "exportedAt": "2025-01-02T03:04:05Z", "cases": [case_record]},
                {"caseReference": case_record["caseReference"], "fileHash": file_hash, "bundle": bundle_hash, "timestamp": timestamp,
                 "transaction": transaction, "wallet": wallet, "verification": verification})

    def _import(self, client, payload=None):
        return self._post(client, "/api/cases/import", payload or self.export)

    def test_import_works_with_runtime_select_insert_permissions(self):
        test_db_config = self.server._db_config
        self.server._db_config = lambda: {
            "host": os.environ["PROOFLOCK_DB_HOST"],
            "port": int(os.environ.get("PROOFLOCK_DB_PORT", "3306")),
            "user": os.environ["PROOFLOCK_DB_USER"],
            "password": os.environ["PROOFLOCK_DB_PASSWORD"],
            "database": os.environ["PROOFLOCK_TEST_DB_NAME"],
            "autocommit": False, "connection_timeout": 5, "time_zone": "+00:00",
        }
        try:
            response = self._import(self.owner)
            self.assertEqual(response.status_code, 200, response.get_json())
            self.assertEqual((response.json["imported"], response.json["duplicates"]), (1, 0))
        finally:
            self.server._db_config = test_db_config

    def test_valid_import_preserves_original_case_and_verification_data(self):
        response = self._import(self.owner)
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.json["imported"], response.json["duplicates"]), (1, 0))
        case_id = response.json["caseIds"][0]
        case = self.owner.get(f"/api/cases/{case_id}").json["case"]
        self.assertEqual(case["case_reference"], self.original["caseReference"])
        self.assertEqual(case["bundle_fingerprint"], self.original["bundle"])
        self.assertEqual(case["blockchain_transaction_hash"], self.original["transaction"])
        self.assertEqual(case["wallet_address"], self.original["wallet"])
        self.assertEqual(case["blockchain_network"], "Ethereum Sepolia")
        self.assertEqual(case["blockchain_chain_id"], 11155111)
        self.assertEqual(case["blockchain_timestamp"], self.original["timestamp"])
        self.assertIsNone(case["files"][0]["file_size"])
        self.assertEqual(case["files"][0]["expected_filename"], "Original Evidence.txt")
        self.assertEqual(case["files"][0]["expected_sha256"], self.original["fileHash"])
        history = self.owner.get(f"/api/cases/{case_id}/verifications").json["verifications"]
        self.assertEqual(history[0]["verification_reference"], self.original["verification"]["verification_reference"])
        source = history[0]["source_data"]
        if isinstance(source, str):
            source = json.loads(source)
        self.assertEqual(source, self.original["verification"])

    def test_invalid_export_data_is_rejected_without_partial_import(self):
        malformed = json.loads(json.dumps(self.export))
        malformed["cases"][0]["files"][0]["fileHash"] = "0x" + "0" * 64
        response = self._import(self.owner, malformed)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.owner.get("/api/cases").json["cases"], [])

    def test_repeated_transaction_import_is_idempotent(self):
        first = self._import(self.owner)
        second = self._import(self.owner)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual((second.json["imported"], second.json["duplicates"]), (0, 1))
        self.assertEqual(len(self.owner.get("/api/cases").json["cases"]), 1)

    def test_imported_case_is_not_visible_to_another_user(self):
        imported = self._import(self.owner)
        case_id = imported.json["caseIds"][0]
        other = self.app.test_client()
        other_email = f"history-import-other-{secrets.token_hex(8)}@example.test"
        self.test_emails.append(other_email)
        self._register(other, other_email, "Different Owner")
        self.assertEqual(other.get("/api/cases").json["cases"], [])
        self.assertEqual(other.get(f"/api/cases/{case_id}").status_code, 404)
        self.assertEqual(other.get(f"/api/cases/{case_id}/verifications").status_code, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
