import unittest

from migrations.apply_002_import_original_history import migration_changes


class MetadataCursor:
    def __init__(self, columns):
        self.columns = columns
        self.table = None

    def execute(self, _query, params):
        self.table = params[0]

    def fetchall(self):
        return [(name, column_type, nullable) for name, (column_type, nullable) in self.columns[self.table].items()]


def legacy_columns():
    cases = {
        "blockchain_transaction_hash": ("char(66)", "NO"),
        "blockchain_network": ("varchar(40)", "NO"),
        "wallet_address": ("char(42)", "NO"),
        "blockchain_timestamp": ("datetime", "NO"),
    }
    verifications = {
        "verification_reference": ("varchar(40)", "NO"),
        "verification_timestamp": ("timestamp", "NO"),
        "overall_result": ("enum('FULL MATCH','PARTIAL MATCH','NO MATCH')", "NO"),
        "bundle_fingerprint_checked": ("char(66)", "NO"),
        "blockchain_verification_status": ("enum('verified','not verified')", "NO"),
        "individual_evidence_results": ("json", "NO"),
    }
    return {"cases": cases, "verification_history": verifications}


class HistoryMigrationTests(unittest.TestCase):
    def test_legacy_schema_gets_only_additive_or_nullability_changes(self):
        changes = migration_changes(MetadataCursor(legacy_columns()))
        all_changes = " ".join(changes["cases"] + changes["verification_history"])
        self.assertIn("ADD COLUMN blockchain_chain_id", all_changes)
        self.assertIn("ADD COLUMN source_data", all_changes)
        self.assertIn("blockchain_timestamp DATETIME(6) NULL", all_changes)
        self.assertNotIn("DROP", all_changes.upper())
        self.assertNotIn("DELETE", all_changes.upper())

    def test_current_schema_is_a_no_op_and_safe_to_rerun(self):
        current = legacy_columns()
        current["cases"].update({
            "blockchain_transaction_hash": ("char(66)", "YES"),
            "blockchain_network": ("varchar(40)", "YES"),
            "blockchain_chain_id": ("bigint unsigned", "YES"),
            "wallet_address": ("char(42)", "YES"),
            "blockchain_timestamp": ("datetime(6)", "YES"),
        })
        current["verification_history"].update({
            "verification_reference": ("varchar(40)", "YES"),
            "verification_timestamp": ("timestamp(6)", "YES"),
            "overall_result": ("enum('FULL MATCH','PARTIAL MATCH','NO MATCH')", "YES"),
            "bundle_fingerprint_checked": ("char(66)", "YES"),
            "blockchain_verification_status": ("enum('verified','not verified')", "YES"),
            "individual_evidence_results": ("json", "YES"),
            "source_data": ("json", "YES"),
        })
        self.assertEqual(migration_changes(MetadataCursor(current)), {"cases": [], "verification_history": []})


if __name__ == "__main__":
    unittest.main()
