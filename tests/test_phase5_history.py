"""Case History source-level guards; runtime behavior is exercised in browser_smoke.py."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "app.js").read_text(encoding="utf-8")
INDEX = (ROOT / "index.html").read_text(encoding="utf-8")
VERIFY = (ROOT / "verify.html").read_text(encoding="utf-8")


class CaseHistorySourceTests(unittest.TestCase):
    def test_only_persists_after_successful_receipt_and_record_creation(self):
        receipt = APP.index("const receipt = await tx.wait()")
        success_check = APP.index("if (!receipt || receipt.status !== 1)", receipt)
        make_record = APP.index("sealedRecord = {", success_check)
        persist = APP.index("saveCaseHistory(sealedRecord)", make_record)
        self.assertLess(receipt, success_check)
        self.assertLess(success_check, make_record)
        self.assertLess(make_record, persist)

    def test_storage_schema_uses_whitelisted_metadata_only(self):
        maker = APP[APP.index("function makeHistoryRecord"):APP.index("function saveCaseHistory")]
        for field in ("caseReference", "bundleFingerprint", "fileCount", "fileName", "fileHash",
                      "sealedAt", "timestamp", "transactionHash", "walletAddress", "network", "chainId"):
            self.assertIn(field, maker)
        for sensitive in ("contextNote", "evidencePlatform", "incidentDate", "fileContents"):
            self.assertNotIn(sensitive, maker)

    def test_duplicate_case_and_transaction_are_rejected(self):
        save = APP[APP.index("function saveCaseHistory"):APP.index("function appendHistoryField")]
        self.assertIn("item.caseReference === historyRecord.caseReference", save)
        self.assertIn("item.transactionHash.toLowerCase() === historyRecord.transactionHash.toLowerCase()", save)

    def test_storage_errors_are_caught(self):
        self.assertIn("localStorage.getItem(CASE_HISTORY_STORAGE_KEY)", APP)
        self.assertIn("localStorage.setItem(CASE_HISTORY_STORAGE_KEY", APP)
        self.assertIn("localStorage.removeItem(CASE_HISTORY_STORAGE_KEY)", APP)
        self.assertIn("History could not be saved in this browser", APP)

    def test_local_delete_and_clear_do_not_call_blockchain(self):
        for name, end in (("function deleteHistoryRecord", "function clearCaseHistory"),
                          ("function clearCaseHistory", "function exportCaseHistory")):
            body = APP[APP.index(name):APP.index(end)]
            self.assertNotIn("readContract", body)
            self.assertNotIn("ethers.Contract", body)
            self.assertNotIn("ethereum.request", body)

    def test_clear_all_requires_confirmation(self):
        clear = APP[APP.index("function clearCaseHistory"):APP.index("function exportCaseHistory")]
        self.assertIn("window.confirm", clear)
        self.assertIn("Clear all local case history?", clear)

    def test_export_is_versioned_timestamped_and_downloadable(self):
        export = APP[APP.index("function exportCaseHistory"):APP.index('if ($("exportHistoryButton"))')]
        for value in ('format: "prooflock-case-history"', "version: 1", "exportedAt:", "cases: records",
                      'link.download = "ProofLock_Case_History.json"'):
            self.assertIn(value, export)

    def test_history_link_only_uses_valid_hash(self):
        self.assertIn(r"/^0x[\da-f]{64}$/i.test(record.transactionHash ||", APP)
        self.assertIn("https://sepolia.etherscan.io/tx/${record.transactionHash}", APP)

    def test_copy_uses_clipboard_with_fallback(self):
        copy = APP[APP.index("async function copyHistoryFingerprint"):APP.index("function deleteHistoryRecord")]
        self.assertIn("navigator.clipboard?.writeText", copy)
        self.assertIn('document.execCommand("copy")', copy)

    def test_history_is_available_from_both_page_navigation_bars(self):
        self.assertIn('href="index.html#caseHistory"', INDEX)
        self.assertIn('href="index.html#caseHistory"', VERIFY)
        self.assertIn('id="caseHistory"', INDEX)

    def test_history_translation_keys_cover_page_and_actions(self):
        for key in ("Case History", "Export History", "Clear All History", "View case details",
                    "Copy fingerprint", "Delete", "History exported.", "Browser history storage is unavailable or full."):
            self.assertIn(f'"{key}"', APP)


if __name__ == "__main__":
    unittest.main(verbosity=2)
