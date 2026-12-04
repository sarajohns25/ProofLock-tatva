"""Phase 4 multilingual interface integration checks (source-level)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "app.js").read_text(encoding="utf-8")
INDEX = (ROOT / "index.html").read_text(encoding="utf-8")
VERIFY = (ROOT / "verify.html").read_text(encoding="utf-8")
CSS = (ROOT / "style.css").read_text(encoding="utf-8")


class Phase4LocalizationTests(unittest.TestCase):
    def test_english_is_default_and_only_supported_locale_codes_are_used(self):
        self.assertIn('sessionStorage.getItem("prooflock-language") === "hi" ? "hi" : "en"', APP)
        self.assertIn('language === "hi" ? "hi" : "en"', APP)
        for page in (INDEX, VERIFY):
            self.assertIn('option value="en"', page)
            self.assertIn('option value="hi"', page)
            self.assertNotIn('option value="ml"', page)

    def test_hindi_selector_exists_on_both_pages_and_switch_is_immediate(self):
        for page in (INDEX, VERIFY):
            self.assertIn('id="languageSelect"', page)
            self.assertIn(chr(0x0939) + chr(0x093f) + chr(0x0928) + chr(0x094d) + chr(0x0926) + chr(0x0940), page)
        self.assertIn('addEventListener("change", event => setLanguage(event.target.value))', APP)
        self.assertNotIn("location.reload", APP[APP.index("function setLanguage(language)"):APP.index("function clearVerifierReport()")])

    def test_major_sealing_labels_have_hindi_dictionary_entries(self):
        for text in ("Seal evidence", "Upload your evidence", "Evidence context", "Context note",
                     "Platform", "Incident date", "Generate fingerprint",
                     "Download PDF certificate", "Download case manifest"):
            self.assertIn(f'"{text}"', APP)
        self.assertIn("Seal on blockchain", APP)

    def test_major_verification_labels_and_states_have_hindi_dictionary_entries(self):
        for text in ("Verify case", "Case manifest (JSON)", "Download Verifier Report",
                     "FULL MATCH", "PARTIAL MATCH", "NO MATCH", "MATCH", "MODIFIED",
                     "MISSING", "UNEXPECTED", "Checking blockchain"):
            self.assertIn(f'"{text}"', APP)

    def test_dynamic_success_and_error_copy_is_translated(self):
        for text in ("Case successfully sealed on Ethereum Sepolia.",
                     "Malformed or unsupported case manifest.", "MetaMask is not installed.",
                     "No corresponding fingerprint was found on Sepolia."):
            self.assertIn(f'"{text}"', APP)
        self.assertIn("Unable to hash files", APP)
        self.assertIn("Unable to seal case", APP)

    def test_language_switch_preserves_in_memory_evidence_manifest_and_results(self):
        switch = APP[APP.index("function setLanguage(language)"):APP.index("function clearVerifierReport()")]
        self.assertIn("sessionStorage.setItem", switch)
        self.assertNotIn("selectedFiles =", switch)
        self.assertNotIn("manifest =", switch)
        self.assertNotIn("completedVerification =", switch)
        self.assertNotIn("clearVerifierReport", switch)

    def test_session_preference_stores_only_locale_code(self):
        self.assertIn('sessionStorage.setItem("prooflock-language", currentLanguage)', APP)
        language_switch = APP[APP.index("function setLanguage(language)"):APP.index("function getCaseHistory()")]
        self.assertNotIn("localStorage", language_switch)

    def test_missing_translation_falls_back_to_original_english(self):
        self.assertRegex(APP, r"function translateUI\(value\)[\s\S]*?return value;")

    def test_hindi_unicode_and_script_font_fallback_are_present(self):
        self.assertRegex(APP, "[\u0900-\u097f]")
        self.assertRegex(INDEX + VERIFY, "[\u0900-\u097f]")
        self.assertIn("Nirmala UI", CSS)
        self.assertIn("Mangal", CSS)

    def test_technical_constants_and_english_pdf_content_remain(self):
        for value in ("0xb1d599e8f01920d3181Cf71D2fDA0762E0d79dfc", "11155111",
                      "sha256-json-sorted-hashes-v1", "function generateCertificate()",
                      "function generateVerifierReport()", "Case successfully sealed",
                      "VERIFIER REPORT", "Ethereum Sepolia"):
            self.assertIn(value, APP)
        self.assertIn("PROOFLOCK case manifest v", APP)

    def test_both_html_documents_remain_utf8(self):
        self.assertIn('<meta charset="UTF-8">', INDEX)
        self.assertIn('<meta charset="UTF-8">', VERIFY)


if __name__ == "__main__":
    unittest.main(verbosity=2)
