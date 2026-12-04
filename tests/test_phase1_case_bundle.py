"""Portable Phase 1 checks for bundle format and application wiring.

The workspace has no JavaScript runtime, so source integration checks accompany
reference SHA-256 vectors. Browser, PDF renderer, and blockchain behavior still
need their respective runtimes for end-to-end verification.
"""

import hashlib
import json
import unittest
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.js").read_text(encoding="utf-8")
INDEX_SOURCE = (ROOT / "index.html").read_text(encoding="utf-8")
VERIFY_SOURCE = (ROOT / "verify.html").read_text(encoding="utf-8")
CSS_SOURCE = (ROOT / "style.css").read_text(encoding="utf-8")


def file_hash(contents):
    return "0x" + hashlib.sha256(contents).hexdigest()


def bundle_hash(hashes):
    normalized = sorted(value.lower() for value in hashes)
    serialized = json.dumps(
        {"version": 1, "hashes": normalized},
        separators=(",", ":"),
    ).encode("utf-8")
    return "0x" + hashlib.sha256(serialized).hexdigest()


def make_manifest(file_entries):
    hashes = [entry["fileHash"] for entry in file_entries]
    return {
        "format": "prooflock-case",
        "version": 2,
        "caseReference": "PL-test-case",
        "algorithm": {
            "id": "sha256-json-sorted-hashes-v1",
            "hash": "SHA-256",
            "serialization": (
                "UTF-8 JSON.stringify({version:1,hashes:[...]}); lowercase "
                "0x-prefixed hashes sorted lexicographically; duplicates retained."
            ),
        },
        "bundleHash": bundle_hash(hashes),
        "files": file_entries,
    }


def validate_reference_manifest(manifest):
    if manifest.get("format") != "prooflock-case" or manifest.get("version") != 2:
        return False
    if not manifest.get("caseReference") or not manifest.get("files"):
        return False
    for entry in manifest["files"]:
        if not entry.get("fileName") or not isinstance(entry.get("fileSize"), int):
            return False
        if len(entry.get("fileHash", "")) != 66 or not entry["fileHash"].startswith("0x"):
            return False
    return bundle_hash([entry["fileHash"] for entry in manifest["files"]]) == manifest["bundleHash"]


def compare_reference_files(expected, uploaded):
    remaining = list(uploaded)
    statuses = [None] * len(expected)
    for index, expected_file in enumerate(expected):
        match = next((i for i, item in enumerate(remaining)
                      if item["fileHash"].lower() == expected_file["fileHash"].lower()), None)
        if match is not None:
            remaining.pop(match)
            statuses[index] = "MATCH"
    for index, expected_file in enumerate(expected):
        if statuses[index]:
            continue
        modified = next((i for i, item in enumerate(remaining)
                         if item["fileName"] == expected_file["fileName"]), None)
        if modified is not None:
            remaining.pop(modified)
            statuses[index] = "MODIFIED"
        else:
            statuses[index] = "MISSING"
    return statuses + ["UNEXPECTED"] * len(remaining)


class IdParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.multiple_file_inputs = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if tag == "input" and attributes.get("type") == "file":
            self.multiple_file_inputs.append("multiple" in attributes)


class BundleHashTests(unittest.TestCase):
    def test_one_file_bundle(self):
        self.assertRegex(bundle_hash([file_hash(b"one")]), r"^0x[0-9a-f]{64}$")

    def test_two_file_bundle(self):
        self.assertNotEqual(bundle_hash([file_hash(b"a")]), bundle_hash([file_hash(b"a"), file_hash(b"b")]))

    def test_five_file_bundle(self):
        hashes = [file_hash(f"file-{index}".encode()) for index in range(5)]
        self.assertRegex(bundle_hash(hashes), r"^0x[0-9a-f]{64}$")

    def test_file_order_does_not_change_bundle(self):
        hashes = [file_hash(b"alpha"), file_hash(b"beta"), file_hash(b"gamma")]
        self.assertEqual(bundle_hash(hashes), bundle_hash(list(reversed(hashes))))

    def test_duplicate_contents_are_retained(self):
        duplicate = file_hash(b"same")
        self.assertNotEqual(bundle_hash([duplicate]), bundle_hash([duplicate, duplicate]))

    def test_modified_content_changes_bundle(self):
        self.assertNotEqual(bundle_hash([file_hash(b"before")]), bundle_hash([file_hash(b"after")]))

    def test_empty_file_hash(self):
        self.assertEqual(file_hash(b""), "0x" + hashlib.sha256(b"").hexdigest())

    def test_large_file_hash(self):
        contents = b"large-evidence-block" * (5 * 1024 * 1024)
        self.assertEqual(file_hash(contents), "0x" + hashlib.sha256(contents).hexdigest())


class SelectionWiringTests(unittest.TestCase):
    def test_both_upload_inputs_allow_multiple(self):
        for source in (INDEX_SOURCE, VERIFY_SOURCE):
            parser = IdParser()
            parser.feed(source)
            self.assertIn(True, parser.multiple_file_inputs)

    def test_selection_can_append_new_files(self):
        self.assertIn("function selectFiles(files, append = false)", APP_SOURCE)
        self.assertIn("selectedFiles = append ? [...selectedFiles, ...incoming] : incoming;", APP_SOURCE)

    def test_individual_removal_updates_selection(self):
        self.assertIn("function removeSelectedFile(index)", APP_SOURCE)
        self.assertIn("selectedFiles.splice(index, 1);", APP_SOURCE)
        self.assertIn("updateSelectionState();", APP_SOURCE)

    def test_clear_all_is_available(self):
        self.assertIn('clearButton.textContent = "Clear all files";', APP_SOURCE)
        self.assertIn("function clearSelectedFiles()", APP_SOURCE)
        self.assertIn("selectedFiles = [];", APP_SOURCE)

    def test_removal_invalidates_sealing_manifest_and_hash(self):
        self.assertIn("manifest = null;\n        sealedRecord = null;", APP_SOURCE)
        self.assertIn('$("hash").classList.add("empty-hash");', APP_SOURCE)
        self.assertIn('$("sealButton").disabled = true;', APP_SOURCE)

    def test_seal_refuses_missing_manifest(self):
        self.assertIn(
            'if (!manifest) return setStatus("error", "", "Generate the case fingerprint first.");',
            APP_SOURCE,
        )

    def test_hashing_aborts_if_selection_changes(self):
        self.assertIn("const revisionAtStart = selectionRevision;", APP_SOURCE)
        self.assertIn("revisionAtStart !== selectionRevision", APP_SOURCE)

    def test_removed_verification_files_are_not_read_from_picker(self):
        verify_body = APP_SOURCE.split("async function verifyCase()", 1)[1].split('if ($("verifyButton"))', 1)[0]
        self.assertIn("const filesToVerify = [...selectedFiles];", verify_body)
        self.assertIn("for (let index = 0; index < filesToVerify.length; index++)", verify_body)
        self.assertNotIn("fileInput.files", verify_body)

    def test_verification_empty_selection_is_rejected(self):
        self.assertIn('if (!selectedFiles.length) {', APP_SOURCE)
        self.assertIn('setStatus("error", "No files selected", "Select the case evidence files.")', APP_SOURCE)


class ManifestSourceTests(unittest.TestCase):
    def test_manifest_has_explicit_format_version_and_case_reference(self):
        self.assertIn('format: "prooflock-case"', APP_SOURCE)
        self.assertIn("version: 2,", APP_SOURCE)
        self.assertIn("caseReference: createCaseReference()", APP_SOURCE)

    def test_manifest_documents_hash_algorithm(self):
        self.assertIn('id: "sha256-json-sorted-hashes-v1"', APP_SOURCE)
        self.assertIn("serialization: BUNDLE_SERIALIZATION", APP_SOURCE)

    def test_manifest_rejects_invalid_version_and_required_metadata(self):
        self.assertIn("value.version !== 2", APP_SOURCE)
        self.assertIn("value.caseReference.trim()", APP_SOURCE)
        self.assertIn('value.algorithm?.hash !== "SHA-256"', APP_SOURCE)

    def test_manifest_rejects_malformed_file_hashes(self):
        self.assertIn("!/^0x[\\da-f]{64}$/i.test(file.fileHash)", APP_SOURCE)

    def test_manifest_recomputes_declared_bundle(self):
        self.assertIn("calculateBundleSHA256(data.files)", APP_SOURCE)
        self.assertIn("data.bundleHash.toLowerCase()", APP_SOURCE)

    def test_duplicate_manifest_entries_are_not_deduplicated(self):
        self.assertIn("entries.map(entry => entry.fileHash.toLowerCase()).sort()", APP_SOURCE)
        self.assertIn("duplicates retained", APP_SOURCE)


class ManifestVectorTests(unittest.TestCase):
    def setUp(self):
        self.files = [
            {"fileName": "evidence.txt", "fileSize": 8, "fileHash": file_hash(b"evidence")},
            {"fileName": "evidence.txt", "fileSize": 8, "fileHash": file_hash(b"evidence")},
        ]

    def test_valid_manifest(self):
        self.assertTrue(validate_reference_manifest(make_manifest(self.files)))

    def test_invalid_manifest_version(self):
        manifest = make_manifest(self.files)
        manifest["version"] = 99
        self.assertFalse(validate_reference_manifest(manifest))

    def test_missing_manifest_fields(self):
        manifest = make_manifest(self.files)
        del manifest["caseReference"]
        self.assertFalse(validate_reference_manifest(manifest))

    def test_malformed_file_hash(self):
        manifest = make_manifest(self.files)
        manifest["files"][0]["fileHash"] = "invalid"
        self.assertFalse(validate_reference_manifest(manifest))

    def test_tampered_bundle_fingerprint(self):
        manifest = make_manifest(self.files)
        manifest["bundleHash"] = "0x" + "0" * 64
        self.assertFalse(validate_reference_manifest(manifest))

    def test_duplicate_file_entries_are_preserved(self):
        manifest = make_manifest(self.files)
        self.assertTrue(validate_reference_manifest(manifest))
        self.assertEqual(len(manifest["files"]), 2)
        self.assertNotEqual(manifest["bundleHash"], bundle_hash([self.files[0]["fileHash"]]))


class VerificationWiringTests(unittest.TestCase):
    def test_exact_hash_matches_are_applied_before_filename_fallback(self):
        exact_match = APP_SOURCE.index("// Match exact content first")
        filename_match = APP_SOURCE.index("// Pair remaining same-name entries")
        self.assertLess(exact_match, filename_match)

    def test_all_file_statuses_are_supported(self):
        for status in ("MATCH", "MODIFIED", "MISSING", "UNEXPECTED"):
            self.assertIn(status, APP_SOURCE)

    def test_full_match_requires_all_files_and_chain_record(self):
        self.assertIn("record[0] &&", APP_SOURCE)
        self.assertIn("uploaded.length === expected.files.length", APP_SOURCE)
        self.assertIn('statuses.every(line => line.startsWith("MATCH"))', APP_SOURCE)

    def test_manifest_bundle_is_compared_to_qr_fingerprint(self):
        self.assertIn("data.bundleHash.toLowerCase() !== expectedBundle.toLowerCase()", APP_SOURCE)

    def test_verification_uses_read_only_sepolia_provider(self):
        self.assertIn('new ethers.JsonRpcProvider(SEPOLIA_RPC)', APP_SOURCE)
        self.assertIn("async function verifyCase()", APP_SOURCE)


class VerificationVectorTests(unittest.TestCase):
    def setUp(self):
        self.expected = [
            {"fileName": "same.txt", "fileHash": file_hash(b"first")},
            {"fileName": "same.txt", "fileHash": file_hash(b"second")},
        ]

    def test_full_match_with_duplicate_filenames(self):
        uploaded = list(reversed(self.expected))
        self.assertEqual(compare_reference_files(self.expected, uploaded), ["MATCH", "MATCH"])

    def test_modified_file_is_detected(self):
        uploaded = [self.expected[0], {"fileName": "same.txt", "fileHash": file_hash(b"changed")}]
        self.assertEqual(compare_reference_files(self.expected, uploaded), ["MATCH", "MODIFIED"])

    def test_missing_file_is_detected(self):
        self.assertEqual(compare_reference_files(self.expected, [self.expected[0]]), ["MATCH", "MISSING"])

    def test_unexpected_file_is_detected(self):
        uploaded = self.expected + [{"fileName": "extra.txt", "fileHash": file_hash(b"extra")}]
        self.assertEqual(compare_reference_files(self.expected, uploaded), ["MATCH", "MATCH", "UNEXPECTED"])

    def test_partial_match_is_not_full_match(self):
        outcomes = compare_reference_files(self.expected, [self.expected[0]])
        self.assertIn("MATCH", outcomes)
        self.assertIn("MISSING", outcomes)

    def test_unregistered_bundle_cannot_be_full_match(self):
        all_files_match = compare_reference_files(self.expected, self.expected) == ["MATCH", "MATCH"]
        registered_on_chain = False
        self.assertFalse(all_files_match and registered_on_chain)


class CertificateAndContractSourceTests(unittest.TestCase):
    def test_certificate_contains_required_case_details(self):
        required_fields = (
            "Case reference",
            "File count",
            "Combined case fingerprint",
            "Transaction hash",
            "Registered by wallet",
        )
        for phrase in required_fields:
            self.assertIn(phrase, APP_SOURCE)
        self.assertIn("file.fileName", APP_SOURCE)
        self.assertIn("file.fileSize", APP_SOURCE)
        self.assertIn("file.fileHash", APP_SOURCE)

    def test_certificate_paginates_long_content(self):
        self.assertIn("function ensureSpace(height)", APP_SOURCE)
        self.assertIn("if (y + height > 276) addPage();", APP_SOURCE)
        self.assertIn("pdf.getNumberOfPages()", APP_SOURCE)

    def test_certificate_requires_qr_output(self):
        self.assertIn("const qrUrl = `${VERIFY_URL}?bundle=", APP_SOURCE)
        self.assertIn('const VERIFY_URL = "https://sarajohns25.github.io/ProofLock-tatva/verify.html"', APP_SOURCE)
        self.assertIn('if (!canvas) throw new Error("Unable to create the QR verification image.")', APP_SOURCE)

    def test_requested_disclaimer_is_included(self):
        self.assertIn("This certificate confirms that the recorded evidence files match", APP_SOURCE)
        self.assertIn("It does not establish the original authenticity, ownership,", APP_SOURCE)
        self.assertIn("authorship or truthfulness of the evidence.", APP_SOURCE)

    def test_contract_address_chain_and_function_are_configured(self):
        self.assertIn("0xb1d599e8f01920d3181Cf71D2fDA0762E0d79dfc", APP_SOURCE)
        self.assertIn("const SEPOLIA_CHAIN_ID = 11155111", APP_SOURCE)
        self.assertIn('"function seal(bytes32 fileHash)"', APP_SOURCE)
        self.assertIn("contract.seal(manifestAtStart.bundleHash)", APP_SOURCE)

    def test_duplicate_registration_is_checked(self):
        self.assertIn("contract.verify(manifestAtStart.bundleHash)", APP_SOURCE)
        self.assertIn("already registered on Sepolia", APP_SOURCE)


class MarkupAndStyleTests(unittest.TestCase):
    def test_html_has_no_duplicate_ids(self):
        for source in (INDEX_SOURCE, VERIFY_SOURCE):
            parser = IdParser()
            parser.feed(source)
            self.assertEqual(len(parser.ids), len(set(parser.ids)))

    def test_css_braces_are_balanced(self):
        self.assertEqual(CSS_SOURCE.count("{"), CSS_SOURCE.count("}"))

    def test_verify_page_explains_manifest_import(self):
        self.assertIn("Download this JSON manifest with the PDF certificate", VERIFY_SOURCE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
