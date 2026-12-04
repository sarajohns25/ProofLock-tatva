"""Safely apply the legacy-history schema changes to an existing MySQL database.

Run with a dedicated schema-migration account. The script inspects information_schema
and only issues missing or still-required changes, so it can be rerun after an
interrupted DDL operation. It never drops tables or rows.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", override=False, verbose=False)


def connection_config() -> dict:
    required = ("PROOFLOCK_MIGRATION_DB_USER", "PROOFLOCK_MIGRATION_DB_PASSWORD")
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise RuntimeError("Set the separate migration database username and password")
    return {
        "host": os.environ.get("PROOFLOCK_MIGRATION_DB_HOST", os.environ.get("PROOFLOCK_DB_HOST", "127.0.0.1")),
        "port": int(os.environ.get("PROOFLOCK_MIGRATION_DB_PORT", os.environ.get("PROOFLOCK_DB_PORT", "3306"))),
        "database": os.environ.get("PROOFLOCK_MIGRATION_DB_NAME", os.environ.get("PROOFLOCK_DB_NAME", "prooflock")),
        "user": os.environ["PROOFLOCK_MIGRATION_DB_USER"],
        "password": os.environ["PROOFLOCK_MIGRATION_DB_PASSWORD"],
        "connection_timeout": 5,
    }


def column_metadata(cursor, table: str) -> dict[str, tuple[str, str]]:
    cursor.execute(
        "SELECT column_name, column_type, is_nullable FROM information_schema.columns "
        "WHERE table_schema=DATABASE() AND table_name=%s",
        (table,),
    )
    return {name: (column_type.lower(), nullable) for name, column_type, nullable in cursor.fetchall()}


def migration_changes(cursor) -> dict[str, list[str]]:
    cases = column_metadata(cursor, "cases")
    verifications = column_metadata(cursor, "verification_history")
    required_cases = {"blockchain_transaction_hash", "blockchain_network", "wallet_address", "blockchain_timestamp"}
    required_verifications = {
        "verification_reference", "verification_timestamp", "overall_result",
        "bundle_fingerprint_checked", "blockchain_verification_status",
        "individual_evidence_results",
    }
    if not required_cases.issubset(cases) or not required_verifications.issubset(verifications):
        raise RuntimeError("Existing ProofLock tables do not match the supported legacy schema")

    case_changes: list[str] = []
    if cases["blockchain_transaction_hash"][1] != "YES":
        case_changes.append("MODIFY blockchain_transaction_hash CHAR(66) CHARACTER SET ascii COLLATE ascii_general_ci NULL")
    if cases["blockchain_network"][1] != "YES":
        case_changes.append("MODIFY blockchain_network VARCHAR(40) NULL")
    if "blockchain_chain_id" not in cases:
        case_changes.append("ADD COLUMN blockchain_chain_id BIGINT UNSIGNED NULL AFTER blockchain_network")
    if cases["wallet_address"][1] != "YES":
        case_changes.append("MODIFY wallet_address CHAR(42) CHARACTER SET ascii COLLATE ascii_bin NULL")
    if cases["blockchain_timestamp"] != ("datetime(6)", "YES"):
        case_changes.append("MODIFY blockchain_timestamp DATETIME(6) NULL")

    verification_changes: list[str] = []
    if verifications["verification_reference"][1] != "YES":
        verification_changes.append("MODIFY verification_reference VARCHAR(40) NULL")
    if verifications["verification_timestamp"] != ("timestamp(6)", "YES"):
        verification_changes.append("MODIFY verification_timestamp TIMESTAMP(6) NULL DEFAULT CURRENT_TIMESTAMP(6)")
    if verifications["overall_result"][1] != "YES":
        verification_changes.append("MODIFY overall_result ENUM('FULL MATCH','PARTIAL MATCH','NO MATCH') NULL")
    if verifications["bundle_fingerprint_checked"][1] != "YES":
        verification_changes.append("MODIFY bundle_fingerprint_checked CHAR(66) CHARACTER SET ascii COLLATE ascii_bin NULL")
    if verifications["blockchain_verification_status"][1] != "YES":
        verification_changes.append("MODIFY blockchain_verification_status ENUM('verified','not verified') NULL")
    if verifications["individual_evidence_results"][1] != "YES":
        verification_changes.append("MODIFY individual_evidence_results JSON NULL")
    if "source_data" not in verifications:
        verification_changes.append("ADD COLUMN source_data JSON NULL AFTER individual_evidence_results")
    return {"cases": case_changes, "verification_history": verification_changes}


def apply_migration(conn) -> bool:
    cursor = conn.cursor()
    changes = migration_changes(cursor)
    applied = False
    for table, clauses in changes.items():
        if clauses:
            cursor.execute(f"ALTER TABLE `{table}` " + ", ".join(clauses))
            applied = True
    cursor.close()
    return applied


def main() -> int:
    conn = None
    try:
        conn = mysql.connector.connect(**connection_config())
        changed = apply_migration(conn)
        print("ProofLock history migration applied." if changed else "ProofLock history migration already applied; no changes needed.")
        return 0
    except Exception as exc:
        # Connector exceptions can include account/host details; avoid printing them.
        print(f"ProofLock history migration failed ({type(exc).__name__}); details were withheld.", file=sys.stderr)
        return 1
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
