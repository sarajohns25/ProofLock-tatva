# PROOFLOCK Case History service

The original browser-only workflow and authenticated Case History run together through Flask. Browser localStorage belongs to an exact origin (scheme, host, and port), not to a server process. Serving Flask at `http://127.0.0.1:5500/` keeps the original Live Server origin and its `prooflock-case-history-v1` key available in the same browser profile. GitHub Pages and other host/port combinations remain separate origins. The explicit browser-history import does not clear or overwrite localStorage and does not make blockchain calls.

## Requirements and database setup

Use Python 3.11 or newer and MySQL 8.0. Create an empty database and a migration administrator, then apply `schema.sql`:

```sql
CREATE DATABASE prooflock CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER 'prooflock_migrator'@'localhost' IDENTIFIED BY 'replace-with-a-unique-migration-password';
GRANT ALL PRIVILEGES ON prooflock.* TO 'prooflock_migrator'@'localhost';
```

Apply the schema with the migration account, then create a restricted runtime account. The application only needs to select and insert records; it has no delete/edit endpoints.

For an existing database created with the earlier Case History schema, inspect/apply the safe, schema-aware migration before using the dashboard or imports. It only changes fields that remain on the old schema and can be rerun after interruption. A new database created from the current `schema.sql` does not need it. Use a separate migration account with `ALTER` permission; never grant schema modification rights to the restricted `prooflock_app` runtime user. Configure `PROOFLOCK_MIGRATION_DB_USER` and `PROOFLOCK_MIGRATION_DB_PASSWORD` for the command, then run:

```powershell
python migrations/apply_002_import_original_history.py
```

The migration inspects `information_schema`, preserves existing records, and does not drop tables. `migrations/002_import_original_history.sql` records the migration identifier; use the Python runner rather than applying blind `ALTER TABLE` statements.

```sql
CREATE USER 'prooflock_app'@'localhost' IDENTIFIED BY 'replace-with-a-different-strong-password';
GRANT SELECT, INSERT ON prooflock.* TO 'prooflock_app'@'localhost';
```

Keep database credentials and secrets out of source control. Copy `.env.example` to a protected environment file or configure variables in the deployment secret manager. Generate secrets rather than reusing examples:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('='))"
```

Set the first value as `PROOFLOCK_SESSION_SECRET`, the second as `PROOFLOCK_NOTE_ENCRYPTION_KEY`, then set the MySQL variables. Use `PROOFLOCK_HTTPS=1` in production (the default); set it to `0` only for local HTTP development. Never change the note encryption key without first decrypting and re-encrypting existing context notes.

Stop VS Code Live Server before starting Flask. Flask must be the only process serving port 5500. From the project root, install dependencies and start the unified app:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
flask --app server run --host 127.0.0.1 --port 5500
```

Open only `http://127.0.0.1:5500/`. Keep the browser on this exact origin to see the pre-existing Local Records. Switching to `localhost`, HTTPS, another port, or another browser profile shows a different localStorage area.

For production, use a production WSGI server behind HTTPS and set `PROOFLOCK_RATE_LIMIT_STORAGE` to a shared Redis URL when running multiple workers. The default in-memory limiter is intended for a single local process. Do not expose Flask's development server to the public internet.

## Data and privacy

Passwords are stored as Werkzeug scrypt hashes. Flask-Session stores session data server-side in a filesystem cache outside the web root; cookies carry an opaque random session identifier with HttpOnly, SameSite=Lax flags, and HTTPS deployments set Secure cookies. The default session directory is under the system temp directory; set `PROOFLOCK_SESSION_DIR` to a private persistent location in production. Multi-worker deployments must use a shared session backend or shared protected storage. The session identifier rotates at login and registration. Mutating API calls require a session-bound CSRF token. Case lookups and verification history always include the authenticated owner ID. Unknown and non-owned case IDs both return 404.

Context notes are encrypted with AES-GCM before insertion. The application does not store original evidence, put notes on chain, expose notes through QR/public verification, or log note values. Evidence names, file hashes, sizes, case metadata and transaction details are stored so the owner can review the case. Public verification remains on the existing wallet-free page and does not call private case endpoints unless opened from an authenticated Case History link.

Browser-local history remains in place and is not silently imported or overwritten. From the signed-in dashboard, **Import saved browser history** explicitly imports all records currently under `prooflock-case-history-v1` in one validated database transaction; missing file sizes and context fields remain unset, verification data is retained, and duplicate imports are idempotent. A failed import rolls back as a batch and never calls `seal` or submits a transaction. Remote saves are unique by transaction hash. A failed database save after a seal keeps the transaction information in the current browser session for retry and never calls `seal` again.

To import a previously exported history file, sign in as the destination account, open **Case History**, choose **Choose exported JSON file**, select the `.json` file downloaded from browser Local Records, then select **Import selected JSON**. This does not clear or edit browser Local Records. Import validates the versioned export and evidence bundle hashes, skips records already imported for that account, and preserves any verification entries included in the file.

## Backups

Back up MySQL regularly with an encrypted destination and restrictive file permissions. A sample Windows PowerShell flow is:

```powershell
mysqldump --single-transaction --routines --triggers --user=prooflock_backup --password prooflock |
  openssl enc -aes-256-cbc -pbkdf2 -salt -out prooflock-backup.sql.enc
```

Store the decryption secret separately in an approved secret manager, restrict access to the backup, and periodically test restoration into an isolated database. Protect the note encryption key separately from database backups; a database backup without its key cannot recover context notes, while a leaked key alone does not reveal the database.

## Tests

Apply `schema.sql` to a disposable test database before running the integration test. Run the test suite with `python -m unittest discover -s tests`. Backend integration tests require that database configured with `PROOFLOCK_TEST_DB_*`; they never use the production database. Do not point test variables at real user data.
