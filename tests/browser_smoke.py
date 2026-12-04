"""Headless Chrome smoke tests using only Python's standard library and CDP."""

import base64
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import unittest
import urllib.parse
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CHROME_CANDIDATES = (
    shutil.which("chrome"),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
)
CHROME = next((path for path in CHROME_CANDIDATES if path and Path(path).exists()), None)


class DevTools:
    def __init__(self, websocket_url):
        parsed = urllib.parse.urlparse(websocket_url)
        self.socket = socket.create_connection((parsed.hostname, parsed.port), timeout=5)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        request = (
            f"GET {parsed.path} HTTP/1.1\r\n"
            f"Host: {parsed.hostname}:{parsed.port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.socket.sendall(request.encode("ascii"))
        response = b""
        while b"\r\n\r\n" not in response:
            response += self.socket.recv(4096)
        if b" 101 " not in response.split(b"\r\n", 1)[0]:
            raise RuntimeError("Chrome DevTools WebSocket handshake failed")
        self.buffer = response.split(b"\r\n\r\n", 1)[1]
        self.sequence = 0

    def _read_exactly(self, count):
        while len(self.buffer) < count:
            self.buffer += self.socket.recv(65536)
        result, self.buffer = self.buffer[:count], self.buffer[count:]
        return result

    def _send_frame(self, opcode, payload):
        mask = os.urandom(4)
        length = len(payload)
        header = bytearray([0x80 | opcode])
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        masked = bytes(value ^ mask[index % 4] for index, value in enumerate(payload))
        self.socket.sendall(bytes(header) + mask + masked)

    def _receive_frame(self):
        first, second = self._read_exactly(2)
        opcode = first & 0x0F
        length = second & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._read_exactly(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._read_exactly(8))[0]
        mask = self._read_exactly(4) if second & 0x80 else None
        payload = self._read_exactly(length)
        if mask:
            payload = bytes(value ^ mask[index % 4] for index, value in enumerate(payload))
        if opcode == 9:
            self._send_frame(10, payload)
            return self._receive_frame()
        if opcode == 8:
            raise RuntimeError("Chrome DevTools connection closed")
        return payload

    def call(self, method, params=None, timeout=10):
        self.sequence += 1
        call_id = self.sequence
        message = {"id": call_id, "method": method, "params": params or {}}
        self._send_frame(1, json.dumps(message).encode("utf-8"))
        deadline = time.time() + timeout
        while time.time() < deadline:
            response = json.loads(self._receive_frame().decode("utf-8"))
            if response.get("id") == call_id:
                if "error" in response:
                    raise RuntimeError(response["error"])
                return response.get("result", {})
        raise TimeoutError(f"Chrome DevTools call timed out: {method}")

    def evaluate(self, expression, timeout=10):
        result = self.call(
            "Runtime.evaluate",
            {
                "expression": expression,
                "awaitPromise": True,
                "returnByValue": True,
                "userGesture": True,
            },
            timeout=timeout,
        )
        if "exceptionDetails" in result:
            description = result["exceptionDetails"].get("text", "JavaScript evaluation failed")
            raise AssertionError(description)
        remote = result.get("result", {})
        if remote.get("subtype") == "error":
            raise AssertionError(remote.get("description", "Browser expression failed"))
        return remote.get("value")

    def close(self):
        self.socket.close()


@unittest.skipUnless(CHROME, "Chrome or Edge is not installed")
class CaseBundleBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = tempfile.TemporaryDirectory(prefix="prooflock-browser-")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            cls.port = probe.getsockname()[1]
        cls.process = subprocess.Popen(
            [
                CHROME,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                f"--remote-debugging-port={cls.port}",
                f"--user-data-dir={cls.profile.name}",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        cls.target = None
        deadline = time.time() + 15
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{cls.port}/json/version", timeout=1):
                    break
            except Exception:
                time.sleep(0.2)
        else:
            raise RuntimeError("Headless browser did not start")

        request = urllib.request.Request(
            f"http://127.0.0.1:{cls.port}/json/new?about:blank",
            method="PUT",
        )
        with urllib.request.urlopen(request, timeout=3) as response:
            cls.target = json.load(response)
        cls.devtools = DevTools(cls.target["webSocketDebuggerUrl"])
        cls.devtools.call("Page.enable")
        cls.devtools.call("Runtime.enable")

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "devtools", None):
            cls.devtools.close()
        if getattr(cls, "process", None):
            cls.process.terminate()
            try:
                cls.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.process.kill()
        if getattr(cls, "profile", None):
            cls.profile.cleanup()

    def open_page(self, file_name, readiness_expression):
        uri = (ROOT / file_name).resolve().as_uri()
        self.devtools.call("Page.navigate", {"url": uri})
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                if self.devtools.evaluate(readiness_expression):
                    return
            except Exception:
                pass
            time.sleep(0.2)
        raise AssertionError(f"Page did not become ready: {file_name}")

    def wait_for(self, expression, timeout=10):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.devtools.evaluate(expression):
                return
            time.sleep(0.1)
        self.fail(f"Timed out waiting for browser condition: {expression}")

    def test_primary_navigation_uses_page_relative_links_and_account_assets(self):
        self.open_page("index.html", "document.readyState === 'complete' && Boolean(document.querySelector('nav a[href^=\"account.html\"]'))")
        result = self.devtools.evaluate("""(() => {
            const links = [...document.querySelectorAll('nav a')].map(link => link.getAttribute('href'));
            return { links, account: new URL(links.find(link => link.startsWith('account.html')), location.href).pathname };
        })()""")
        self.assertIn("account.html?mode=login&next=%2Fcase-history", result["links"])
        self.assertTrue(result["account"].endswith("/account.html"))
        self.open_page("account.html", "document.readyState === 'complete' && document.querySelector('#loginForm')")
        self.assertTrue(self.devtools.evaluate("document.querySelector('link[href=\"style.css\"]')?.sheet !== null"))
        self.assertTrue(self.devtools.evaluate("document.querySelector('script[src=\"account.js\"]') !== null"))
        account_links = self.devtools.evaluate("[...document.querySelectorAll('nav a')].map(link => link.getAttribute('href'))")
        for page in ("index.html", "verify.html", "case-history.html", "account.html?mode=login"):
            self.assertIn(page, account_links)

    def test_qr_bundle_query_triggers_read_only_sepolia_lookup(self):
        fingerprint = "0x8fb62805ed94bb8949f3735515bc11b3949e314e83109df7b0f798d4da8b1f92"
        self.devtools.call("Network.enable")
        self.devtools.call("Network.setBlockedURLs", {"urls": ["https://cdn.jsdelivr.net/npm/ethers@6.13.4/dist/ethers.umd.min.js"]})
        self.devtools.call("Page.addScriptToEvaluateOnNewDocument", {"source": """
            window.ethers = {
              JsonRpcProvider: class { constructor(url) { window.__readRpc = url; } },
              Contract: class {
                constructor(address) { window.__readContract = address; }
                verify(hash) { window.__readFingerprint = hash; return Promise.resolve([true, '0x' + '1'.repeat(40), 1700000000n]); }
              }
            };
        """})
        try:
            uri = (ROOT / "verify.html").resolve().as_uri() + "?bundle=" + fingerprint
            self.devtools.call("Page.navigate", {"url": uri})
            self.wait_for("document.readyState === 'complete' && $('resultTitle').textContent === 'Blockchain record found'")
            result = self.devtools.evaluate("({fingerprint: __readFingerprint, contract: __readContract, rpc: __readRpc, shown: $('expectedHash').textContent})")
            self.assertEqual(result["fingerprint"], fingerprint)
            self.assertEqual(result["shown"], fingerprint)
            self.assertEqual(result["contract"], "0xb1d599e8f01920d3181Cf71D2fDA0762E0d79dfc")
            self.assertEqual(result["rpc"], "https://ethereum-sepolia-rpc.publicnode.com")
        finally:
            self.devtools.call("Network.setBlockedURLs", {"urls": []})

    def add_files(self, selector, file_specs, event="change"):
        specs = json.dumps(file_specs)
        return self.devtools.evaluate(
            f"""(() => {{
                const input = document.querySelector({json.dumps(selector)});
                const transfer = new DataTransfer();
                for (const spec of {specs}) {{
                    transfer.items.add(new File([spec.content], spec.name));
                }}
                input.files = transfer.files;
                input.dispatchEvent(new Event({json.dumps(event)}, {{ bubbles: true }}));
                return input.files.length;
            }})()"""
        )

    def test_language_switch_preserves_sealing_state_and_uses_hindi(self):
        self.open_page("index.html", "document.readyState === 'complete' && typeof calculateSHA256 === 'function'")
        self.devtools.evaluate("sessionStorage.removeItem('prooflock-language'); location.reload()")
        self.wait_for("document.readyState === 'complete' && $('languageSelect').value === 'en'")
        self.add_files("#file", [{"name": "evidence.txt", "content": "sealed evidence"}])
        self.devtools.evaluate("$('hashButton').click()")
        self.wait_for("!$('hashButton').disabled")
        result = self.devtools.evaluate("""(() => {
            const before = { name: selectedFiles[0].name, fingerprint: manifest.bundleHash };
            $('languageSelect').value = 'hi';
            $('languageSelect').dispatchEvent(new Event('change'));
            const translated = document.querySelector('h2').textContent.trim();
            const preserved = selectedFiles[0].name === before.name && manifest.bundleHash === before.fingerprint;
            $('languageSelect').value = 'en';
            $('languageSelect').dispatchEvent(new Event('change'));
            return { before, translated, preserved, restored: $('hash').textContent === before.fingerprint };
        })()""")
        self.assertTrue(result["preserved"])
        self.assertTrue(result["restored"])
        self.assertNotEqual(result["translated"], "Upload your evidence")

    def test_language_preference_and_imported_manifest_survive_page_navigation(self):
        self.open_page("verify.html", "document.readyState === 'complete' && typeof validateManifest === 'function'")
        self.devtools.evaluate("sessionStorage.removeItem('prooflock-language'); location.reload()")
        self.wait_for("document.readyState === 'complete' && $('languageSelect').value === 'en'")
        self.add_files("#file", [{"name": "proof.txt", "content": "manifest evidence"}])
        self.devtools.evaluate("""(async () => {
            const file = new File(['manifest evidence'], 'proof.txt');
            const entry = { fileName: file.name, fileSize: file.size, fileHash: await calculateSHA256(file) };
            const data = { format: 'prooflock-case', version: 2, caseReference: 'PL-i18n',
                algorithm: { id: 'sha256-json-sorted-hashes-v1', hash: 'SHA-256',
                    serialization: BUNDLE_SERIALIZATION },
                bundleHash: await calculateBundleSHA256([entry]), files: [entry] };
            const transfer = new DataTransfer();
            transfer.items.add(new File([JSON.stringify(data)], 'case.json', { type: 'application/json' }));
            const input = $('manifestFile'); input.files = transfer.files;
            input.dispatchEvent(new Event('change', { bubbles: true }));
        })()""")
        self.wait_for("manifest !== null")
        preserved_before_navigation = self.devtools.evaluate("""(() => {
            const expectedBundle = manifest.bundleHash;
            const expectedNames = selectedFiles.map(file => file.name).join(',');
            $('languageSelect').value = 'hi';
            $('languageSelect').dispatchEvent(new Event('change'));
            return manifest.bundleHash === expectedBundle && selectedFiles.map(file => file.name).join(',') === expectedNames;
        })()""")
        self.assertTrue(preserved_before_navigation)
        self.devtools.evaluate("location.href = 'index.html'")
        self.wait_for("document.readyState === 'complete' && $('languageSelect').value === 'hi'")
        self.devtools.evaluate("location.href = 'verify.html'")
        self.wait_for("document.readyState === 'complete' && $('languageSelect').value === 'hi'")
        self.assertTrue(self.devtools.evaluate("$('languageSelect').value === 'hi'"))

    def test_hindi_verification_result_and_error_statuses_translate_without_reset(self):
        self.open_page("verify.html", "document.readyState === 'complete' && typeof verifyCase === 'function'")
        self.add_files("#file", [{"name": "checked.txt", "content": "checked evidence"}])
        self.devtools.evaluate("readContract = () => ({ verify: async () => [true, '0x0000000000000000000000000000000000000001', 123456] }); verifyCase()")
        self.wait_for("!verificationInProgress")
        result = self.devtools.evaluate("""(() => {
            const statusMessage = lastStatus.message;
            $('languageSelect').value = 'hi'; $('languageSelect').dispatchEvent(new Event('change'));
            const hindiTitle = $('resultTitle').textContent;
            const details = $('resultDetails').textContent;
            const preserved = lastStatus.message === statusMessage && selectedFiles[0].name === 'checked.txt';
            $('languageSelect').value = 'en'; $('languageSelect').dispatchEvent(new Event('change'));
            return { hindiTitle, details, preserved, englishTitle: $('resultTitle').textContent };
        })()""")
        self.assertEqual(result["hindiTitle"], "मेल")
        self.assertIn("दर्जकर्ता:", result["details"])
        self.assertTrue(result["preserved"])
        self.assertEqual(result["englishTitle"], "MATCH")

        self.devtools.evaluate("$('languageSelect').value = 'hi'; $('languageSelect').dispatchEvent(new Event('change')); selectedFiles = []; verifyCase()")
        self.wait_for("$('resultTitle').textContent === 'कोई फ़ाइल नहीं चुनी गई'")

    def test_long_page_copy_translates_to_hindi_and_restores_english(self):
        self.open_page("index.html", "document.readyState === 'complete' && $('languageSelect')")
        self.devtools.evaluate("$('languageSelect').value = 'hi'; $('languageSelect').dispatchEvent(new Event('change'))")
        homepage_hindi = self.devtools.evaluate("document.querySelector('.hero > p').textContent.trim().replace(/\\s+/g, ' ')")
        self.assertEqual(homepage_hindi, "अपने डिजिटल साक्ष्य के लिए एक विशिष्ट SHA-256 फ़िंगरप्रिंट बनाएँ और उसे ब्लॉकचेन पर दर्ज करें। आवश्यकता पड़ने पर इसकी अखंडता सत्यापित करें।")
        self.devtools.evaluate("location.href = 'verify.html'")
        self.wait_for("document.readyState === 'complete' && $('languageSelect').value === 'hi'")
        hindi_copy = self.devtools.evaluate("""(() => {
            const normalize = selector => document.querySelector(selector).textContent.trim().replace(/\\s+/g, ' ');
            return [normalize('.hero > p'), normalize('.panel-head p'), normalize('.manifest-import p')];
        })()""")
        self.assertEqual(hindi_copy, [
            "जाँचें कि फ़ाइल का SHA-256 फ़िंगरप्रिंट PROOFLOCK ब्लॉकचेन पर दर्ज फ़िंगरप्रिंट से मेल खाता है या नहीं।",
            "फ़िंगरप्रिंट की ब्लॉकचेन रिकॉर्ड से तुलना करने के लिए मूल फ़ाइल अपलोड करें।",
            "इस JSON मेनिफ़ेस्ट को PDF प्रमाणपत्र के साथ डाउनलोड करें और यहाँ आयात करें। इसमें अपेक्षित फ़ाइल नाम और अलग-अलग हैश हैं।",
        ])
        self.devtools.evaluate("$('languageSelect').value = 'en'; $('languageSelect').dispatchEvent(new Event('change'))")
        english_copy = self.devtools.evaluate("""(() => {
            const normalize = selector => document.querySelector(selector).textContent.trim().replace(/\\s+/g, ' ');
            return [normalize('.hero > p'), normalize('.panel-head p'), normalize('.manifest-import p')];
        })()""")
        self.assertEqual(english_copy, [
            "Check whether a file matches its recorded SHA-256 fingerprint on the PROOFLOCK blockchain.",
            "Upload the original file to compare its fingerprint with the blockchain record.",
            "Download this JSON manifest with the PDF certificate, then import it here. It contains the expected filenames and individual hashes.",
        ])

    def test_sealing_remove_clear_add_and_hash_invalidation(self):
        self.open_page("index.html", "document.readyState === 'complete' && typeof calculateSHA256 === 'function'")
        self.add_files("#file", [
            {"name": "first.txt", "content": "first"},
            {"name": "second.txt", "content": "second"},
            {"name": "third.txt", "content": "third"},
        ])
        self.assertEqual(self.devtools.evaluate("selectedFiles.length"), 3)

        self.devtools.evaluate("document.querySelectorAll('.remove-file')[1].click()")
        self.assertEqual(self.devtools.evaluate("selectedFiles.length"), 2)
        self.assertTrue(self.devtools.evaluate("manifest === null && $('sealButton').disabled"))
        self.assertTrue(self.devtools.evaluate("$('hash').classList.contains('empty-hash')"))

        self.add_files("#file", [{"name": "added-with-existing.txt", "content": "added"}])
        self.assertEqual(self.devtools.evaluate("selectedFiles.length"), 3)
        self.assertEqual(
            self.devtools.evaluate("selectedFiles.map(file => file.name)"),
            ["first.txt", "third.txt", "added-with-existing.txt"],
        )

        self.devtools.evaluate("document.querySelector('.clear-files').click()")
        self.assertEqual(self.devtools.evaluate("selectedFiles.length"), 0)
        self.assertTrue(self.devtools.evaluate("$('sealButton').disabled"))

        self.add_files("#file", [{"name": "added.txt", "content": "added after removal"}])
        self.assertEqual(self.devtools.evaluate("selectedFiles.map(file => file.name)"), ["added.txt"])
        self.devtools.evaluate("$('hashButton').click()")
        self.wait_for("!$('hashButton').disabled && manifest !== null")
        self.assertFalse(self.devtools.evaluate("$('sealButton').disabled"))

        self.devtools.evaluate("document.querySelector('.remove-file').click()")
        self.assertTrue(self.devtools.evaluate("manifest === null && $('sealButton').disabled"))
        self.assertTrue(self.devtools.evaluate("$('hash').classList.contains('empty-hash')"))

    def test_browser_sha256_and_bundle_vectors(self):
        self.open_page("index.html", "document.readyState === 'complete' && typeof calculateBundleSHA256 === 'function'")
        vectors = self.devtools.evaluate(
            """(async () => {
                const contents = ['', 'one', 'two', 'three', 'four', 'five'];
                const files = contents.map((value, index) => new File([value], `file-${index}.txt`));
                const hashes = [];
                for (const file of files) hashes.push(await calculateSHA256(file));
                const bundle = async selected => calculateBundleSHA256(selected.map(index => ({ fileHash: hashes[index] })));
                const duplicate = await calculateSHA256(new File(['one'], 'copy.txt'));
                const large = await calculateSHA256(new File([new Uint8Array(2 * 1024 * 1024)], 'large.bin'));
                return {
                    hashes,
                    one: await bundle([1]),
                    two: await bundle([1, 2]),
                    five: await bundle([1, 2, 3, 4, 5]),
                    reordered: await bundle([5, 3, 1, 4, 2]),
                    duplicateSingle: await calculateBundleSHA256([{ fileHash: duplicate }]),
                    duplicateTwice: await calculateBundleSHA256([{ fileHash: duplicate }, { fileHash: duplicate }]),
                    emptyFileHash: hashes[0],
                    large
                };
            })()"""
        )
        self.assertEqual(vectors["hashes"][0], "0x" + hashlib.sha256(b"").hexdigest())
        self.assertNotEqual(vectors["one"], vectors["two"])
        self.assertNotEqual(vectors["one"], vectors["five"])
        self.assertEqual(vectors["five"], vectors["reordered"])
        self.assertNotEqual(vectors["duplicateSingle"], vectors["duplicateTwice"])
        self.assertEqual(vectors["large"], "0x" + hashlib.sha256(bytes(2 * 1024 * 1024)).hexdigest())

    def test_manifest_import_rejects_tampered_bundle(self):
        self.open_page("verify.html", "document.readyState === 'complete' && typeof calculateBundleSHA256 === 'function'")
        valid_hash = "0x" + hashlib.sha256(b"proof").hexdigest()
        result = self.devtools.evaluate(
            f"""(async () => {{
                const transfer = new DataTransfer();
                const data = {{
                    format: 'prooflock-case',
                    version: 2,
                    caseReference: 'PL-tampered-test',
                    algorithm: {{
                        id: 'sha256-json-sorted-hashes-v1',
                        hash: 'SHA-256',
                        serialization: 'UTF-8 JSON.stringify({{version:1,hashes:[...]}}); lowercase 0x-prefixed hashes sorted lexicographically; duplicates retained.'
                    }},
                    bundleHash: '0x' + '0'.repeat(64),
                    files: [{{ fileName: 'proof.txt', fileSize: 5, fileHash: '{valid_hash}' }}]
                }};
                transfer.items.add(new File([JSON.stringify(data)], 'tampered.json'));
                const input = document.querySelector('#manifestFile');
                input.files = transfer.files;
                input.dispatchEvent(new Event('change', {{ bubbles: true }}));
                await new Promise(resolve => setTimeout(resolve, 100));
                return {{ manifestRejected: manifest === null, title: document.querySelector('#resultTitle').textContent }};
            }})()"""
        )
        self.assertTrue(result["manifestRejected"])
        self.assertEqual(result["title"], "Invalid case manifest")

    def test_seal_submits_bundle_and_requires_successful_receipt(self):
        self.open_page("index.html", "document.readyState === 'complete' && typeof calculateSHA256 === 'function'")
        self.devtools.evaluate("localStorage.removeItem('prooflock-case-history-v1')")
        self.add_files("#file", [{"name": "seal.txt", "content": "seal me"}])
        self.devtools.evaluate(
            "$('contextNote').value = 'Optional context'; $('evidencePlatform').value = 'WhatsApp'; $('incidentDate').value = '2026-11-30'"
        )
        self.devtools.evaluate("$('hashButton').click()")
        self.wait_for("!$('hashButton').disabled && manifest !== null")
        result = self.devtools.evaluate(
            """(async () => {
                const submitted = [];
                window.ethereum = { request: async () => '0xaa36a7' };
                class Provider {
                    async getSigner() { return { getAddress: async () => '0x0000000000000000000000000000000000000001' }; }
                    async getBlock() { return { timestamp: 123456 }; }
                }
                class Contract {
                    constructor(address, abi, signer) { this.address = address; }
                    async verify() { return [false, '0x0000000000000000000000000000000000000000', 0]; }
                    async seal(...args) {
                        submitted.push(args);
                        return {
                            hash: '0x' + 'a'.repeat(64),
                            wait: async () => ({ status: 1, blockNumber: 42 })
                        };
                    }
                }
                window.ethers = { BrowserProvider: Provider, Contract };
                window.__submittedBundleHashes = submitted;
                const expected = manifest.bundleHash;
                document.querySelector('#sealButton').click();
                return { expected };
            })()"""
        )
        self.wait_for("sealedRecord !== null")
        sealed = self.devtools.evaluate("({ submitted: window.__submittedBundleHashes, record: sealedRecord })")
        self.assertEqual(sealed["submitted"], [[result["expected"]]])
        self.assertEqual(sealed["record"]["timestamp"], 123456)
        self.assertNotIn("contextNote", sealed["record"])
        self.assertNotIn("evidencePlatform", sealed["record"])
        self.assertNotIn("incidentDate", sealed["record"])
        self.assertTrue(self.devtools.evaluate("!$('certificateSection').hidden"))
        history = self.devtools.evaluate("JSON.parse(localStorage.getItem('prooflock-case-history-v1'))")
        self.assertEqual(len(history), 1)
        saved = history[0]
        self.assertEqual(saved["caseReference"], sealed["record"]["caseReference"])
        self.assertEqual(saved["bundleFingerprint"], sealed["record"]["bundleHash"])
        self.assertEqual(saved["fileCount"], 1)
        self.assertEqual(saved["files"], [{"fileName": "seal.txt", "fileHash": sealed["record"]["files"][0]["fileHash"]}])
        self.assertEqual(saved["transactionHash"], sealed["record"]["transactionHash"])
        self.assertEqual(saved["walletAddress"], sealed["record"]["walletAddress"])
        self.assertEqual(saved["network"], "Ethereum Sepolia")
        self.assertEqual(saved["timestamp"], sealed["record"]["timestamp"])
        stored_json = self.devtools.evaluate("localStorage.getItem('prooflock-case-history-v1')")
        self.assertNotIn("seal me", stored_json)
        self.assertNotIn("Optional context", stored_json)
        self.assertNotIn("WhatsApp", stored_json)
        self.assertNotIn("2026-11-30", stored_json)

        self.devtools.evaluate("saveCaseHistory(sealedRecord); saveCaseHistory({...sealedRecord, caseReference: 'PL-another-case'})")
        self.assertEqual(self.devtools.evaluate("JSON.parse(localStorage.getItem('prooflock-case-history-v1')).length"), 1)

        self.devtools.call("Page.reload")
        self.wait_for("document.readyState === 'complete' && $('caseHistoryList').children.length === 1")

    def test_case_history_multiple_records_delete_clear_confirmation_and_chain_independence(self):
        self.open_page("index.html", "document.readyState === 'complete' && typeof saveCaseHistory === 'function'")
        result = self.devtools.evaluate("""(() => {
            localStorage.removeItem('prooflock-case-history-v1');
            const make = (reference, digit) => ({
                caseReference: reference, bundleHash: '0x' + digit.repeat(64), timestamp: 123456,
                transactionHash: '0x' + digit.repeat(64), walletAddress: '0x' + 'a'.repeat(40),
                files: [{ fileName: `${reference}.txt`, fileHash: '0x' + digit.repeat(64) }]
            });
            saveCaseHistory(make('PL-first', '1'));
            saveCaseHistory(make('PL-middle', '2'));
            saveCaseHistory(make('PL-third', '3'));
            window.__chainCalls = 0;
            readContract = () => { window.__chainCalls++; return { verify: async () => [true] }; };
            return { cards: $('caseHistoryList').children.length, links: Array.from(document.querySelectorAll('.history-link'), link => link.href), chainCalls: window.__chainCalls };
        })()""")
        self.assertEqual(result["cards"], 3)
        self.assertEqual(result["links"], [
            "https://sepolia.etherscan.io/tx/" + "0x" + "3" * 64,
            "https://sepolia.etherscan.io/tx/" + "0x" + "2" * 64,
            "https://sepolia.etherscan.io/tx/" + "0x" + "1" * 64,
        ])
        self.devtools.evaluate("Array.from(document.querySelectorAll('.history-card')).find(card => card.querySelector('h3').textContent === 'PL-middle').querySelector('.danger-text').click()")
        remaining = self.devtools.evaluate("({ stored: JSON.parse(localStorage.getItem('prooflock-case-history-v1')).map(record => record.caseReference), rendered: Array.from($('caseHistoryList').children, card => card.querySelector('h3').textContent) })")
        self.assertEqual(remaining["stored"], ["PL-third", "PL-first"])
        self.assertEqual(remaining["rendered"], ["PL-third", "PL-first"])
        self.devtools.evaluate("window.confirm = message => { window.__confirmMessage = message; return false; }; $('clearHistoryButton').click()")
        self.assertEqual(self.devtools.evaluate("JSON.parse(localStorage.getItem('prooflock-case-history-v1')).map(record => record.caseReference)"), ["PL-third", "PL-first"])
        self.devtools.evaluate("window.confirm = message => { window.__confirmMessage = message; return true; }; $('clearHistoryButton').click()")
        self.assertIsNone(self.devtools.evaluate("localStorage.getItem('prooflock-case-history-v1')"))
        self.assertTrue(self.devtools.evaluate("window.__confirmMessage.includes('Clear all local case history')"))
        self.assertEqual(self.devtools.evaluate("window.__chainCalls"), 0)

    def test_history_export_is_valid_includes_all_and_handles_empty(self):
        self.open_page("index.html", "document.readyState === 'complete' && typeof exportCaseHistory === 'function'")
        exported = self.devtools.evaluate("""(async () => {
            localStorage.removeItem('prooflock-case-history-v1');
            const fixture = digit => ({ caseReference: `PL-export-${digit}`, bundleFingerprint: '0x' + digit.repeat(64),
                fileCount: 1, files: [{ fileName: `${digit}.txt`, fileHash: '0x' + digit.repeat(64) }],
                sealedAt: new Date(123456000).toISOString(), timestamp: 123456,
                transactionHash: '0x' + digit.repeat(64), walletAddress: '0x' + 'b'.repeat(40),
                network: 'Ethereum Sepolia', chainId: 11155111,
                contextNote: 'sensitive note must be stripped', platform: 'WhatsApp', fileContents: 'private evidence' });
            localStorage.setItem('prooflock-case-history-v1', JSON.stringify([fixture('3'), fixture('4')]));
            URL.createObjectURL = blob => { window.__exportBlob = blob; return 'blob:history'; };
            HTMLAnchorElement.prototype.click = function () { window.__downloadName = this.download; };
            exportCaseHistory();
            const populated = JSON.parse(await window.__exportBlob.text());
            localStorage.removeItem('prooflock-case-history-v1');
            exportCaseHistory();
            const empty = JSON.parse(await window.__exportBlob.text());
            return { populated, empty, filename: window.__downloadName };
        })()""")
        self.assertEqual(exported["filename"], "ProofLock_Case_History.json")
        self.assertEqual(exported["populated"]["format"], "prooflock-case-history")
        self.assertEqual(exported["populated"]["version"], 1)
        self.assertTrue(exported["populated"]["exportedAt"])
        self.assertEqual(len(exported["populated"]["cases"]), 2)
        self.assertEqual(exported["empty"]["cases"], [])
        self.assertNotIn("contextNote", json.dumps(exported))
        self.assertNotIn("evidence contents", json.dumps(exported))

    def test_direct_browser_history_import_is_atomic_and_preserves_local_storage(self):
        self.open_page("case-history.html", "document.readyState === 'complete' && $('importLocalHistoryButton') !== null")
        result = self.devtools.evaluate("""(async () => {
            const verification = { verificationReference: 'PLV-local', overallResult: 'FULL MATCH',
                bundleFingerprintChecked: '0x' + 'a'.repeat(64), blockchainVerificationStatus: 'verified' };
            const source = [{ caseReference: 'PL-e05e7272-63ca-4b27-ba4b-05a4f139bbcf',
                bundleFingerprint: '0x' + '8'.repeat(64), timestamp: 1234567890,
                transactionHash: '0x' + 'b'.repeat(64), walletAddress: '0x' + 'c'.repeat(40),
                network: 'Ethereum Sepolia', chainId: 11155111,
                files: [{ fileName: 'chat_export.txt', fileHash: '0x' + 'd'.repeat(64) }],
                verificationHistory: [verification] }];
            const raw = JSON.stringify(source);
            localStorage.setItem('prooflock-case-history-v1', raw);
            window.__requests = [];
            window.fetch = async (url, options = {}) => {
                const path = String(url);
                window.__requests.push({ path, method: options.method || 'GET', body: options.body || null });
                let payload = {};
                if (path === '/api/auth/csrf') payload = { csrfToken: 'browser-import-test-token' };
                else if (path === '/api/cases/import') payload = { imported: 1, duplicates: 0 };
                else if (path === '/api/cases') payload = { cases: [] };
                return { ok: true, status: 200, json: async () => payload };
            };
            $('importLocalHistoryButton').click();
            await new Promise(resolve => setTimeout(resolve, 50));
            const request = window.__requests.find(item => item.path === '/api/cases/import');
            return { request, requests: window.__requests, stored: localStorage.getItem('prooflock-case-history-v1'), message: $('historyMessage').textContent };
        })()""")
        self.assertIsNotNone(result["request"])
        self.assertEqual(result["request"]["method"], "POST")
        self.assertEqual(result["request"]["path"], "/api/cases/import")
        self.assertEqual(sum(1 for request in result["requests"] if request["path"] == "/api/cases/import"), 1)
        self.assertEqual(result["request"]["body"], json.dumps({
            "format": "prooflock-case-history", "version": 1,
            "cases": json.loads(result["stored"]),
        }, separators=(",", ":")))
        self.assertEqual(result["stored"], self.devtools.evaluate("localStorage.getItem('prooflock-case-history-v1')"))
        self.assertIn("1 new case(s)", result["message"])

    def test_history_copy_local_storage_failures_and_invalid_transaction_link(self):
        self.open_page("index.html", "document.readyState === 'complete' && typeof saveCaseHistory === 'function'")
        self.devtools.evaluate("setLanguage('en')")
        result = self.devtools.evaluate("""(() => {
            localStorage.removeItem('prooflock-case-history-v1');
            const row = { caseReference: 'PL-copy', bundleHash: '0x' + 'c'.repeat(64), timestamp: 123456,
                transactionHash: 'invalid-transaction-value', walletAddress: '0x' + 'd'.repeat(40),
                files: [{ fileName: 'private.txt', fileHash: '0x' + 'c'.repeat(64) }] };
            saveCaseHistory(row);
            let copied = '';
            Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async value => { copied = value; } } });
            document.querySelector('.history-card-actions button').click();
            Storage.prototype.setItem = function () { throw new DOMException('quota', 'QuotaExceededError'); };
            const saved = saveCaseHistory({ ...row, caseReference: 'PL-quota', transactionHash: '0x' + 'e'.repeat(64) });
            return { copied, saved, links: document.querySelectorAll('.history-link').length };
        })()""")
        self.assertEqual(result["copied"], "0x" + "c" * 64)
        self.assertFalse(result["saved"])
        self.assertEqual(result["links"], 0)
        self.wait_for("$('historyStatus').textContent === 'Fingerprint copied.'")

    def test_history_unavailable_storage_and_hindi_controls(self):
        self.open_page("index.html", "document.readyState === 'complete' && typeof renderHistory === 'function'")
        result = self.devtools.evaluate("""(() => {
            localStorage.setItem('prooflock-case-history-v1', JSON.stringify([{
                caseReference: 'PL-language', bundleFingerprint: '0x' + 'f'.repeat(64), fileCount: 0,
                files: [], sealedAt: new Date().toISOString(), timestamp: 1,
                transactionHash: 'not-a-valid-hash', walletAddress: '', network: 'Ethereum Sepolia'
            }]));
            renderHistory();
            $('languageSelect').value = 'hi'; $('languageSelect').dispatchEvent(new Event('change'));
            const hindi = {
                heading: $('caseHistoryHeading').textContent,
                export: $('exportHistoryButton').textContent,
                clear: $('clearHistoryButton').textContent,
                count: $('caseHistoryList').children.length
            };
            $('languageSelect').value = 'en'; $('languageSelect').dispatchEvent(new Event('change'));
            Object.defineProperty(window, 'localStorage', { configurable: true, get() { throw new DOMException('denied', 'SecurityError'); } });
            renderHistory();
            return { hindi, english: $('caseHistoryHeading').textContent, unavailable: $('historyStatus').textContent };
        })()""")
        self.assertEqual(result["hindi"]["heading"], "केस इतिहास")
        self.assertEqual(result["hindi"]["export"], "इतिहास निर्यात करें")
        self.assertEqual(result["hindi"]["clear"], "पूरा इतिहास मिटाएँ")
        self.assertEqual(result["hindi"]["count"], 1)
        self.assertEqual(result["english"], "Case History")
        self.assertIn("unavailable or full", result["unavailable"])

    def test_storage_quota_failure_does_not_interrupt_successful_seal(self):
        self.open_page("index.html", "document.readyState === 'complete' && typeof saveCaseHistory === 'function'")
        self.devtools.evaluate("localStorage.removeItem('prooflock-case-history-v1')")
        self.add_files("#file", [{"name": "quota.txt", "content": "sealing must finish"}])
        self.devtools.evaluate("$('hashButton').click()")
        self.wait_for("!$('hashButton').disabled && manifest !== null")
        self.devtools.evaluate("""(() => {
            Storage.prototype.setItem = function () { throw new DOMException('quota', 'QuotaExceededError'); };
            window.ethereum = { request: async () => '0xaa36a7' };
            class Provider {
                async getSigner() { return { getAddress: async () => '0x0000000000000000000000000000000000000001' }; }
                async getBlock() { return { timestamp: 123456 }; }
            }
            class Contract {
                async verify() { return [false, '', 0]; }
                async seal() { return { hash: '0x' + '9'.repeat(64), wait: async () => ({ status: 1, blockNumber: 9 }) }; }
            }
            window.ethers = { BrowserProvider: Provider, Contract };
            $('sealButton').click();
        })()""")
        self.wait_for("sealedRecord !== null && !sealingInProgress")
        self.assertIn("Case successfully sealed", self.devtools.evaluate("$('sealStatus').textContent"))
        self.assertIn("could not be saved", self.devtools.evaluate("$('historyStatus').textContent"))

    def test_duplicate_and_failed_receipts_do_not_report_success(self):
        self.open_page("index.html", "document.readyState === 'complete' && typeof calculateSHA256 === 'function'")
        self.devtools.evaluate("localStorage.removeItem('prooflock-case-history-v1')")
        self.add_files("#file", [{"name": "failure.txt", "content": "test failure handling"}])
        self.devtools.evaluate("$('hashButton').click()")
        self.wait_for("!$('hashButton').disabled && manifest !== null")

        duplicate = self.devtools.evaluate(
            """(async () => {
                window.ethereum = { request: async () => '0xaa36a7' };
                window.__sealCalls = 0;
                class Provider { async getSigner() { return { getAddress: async () => '0x0000000000000000000000000000000000000001' }; } }
                class Contract {
                    async verify() { return [true, '0x0000000000000000000000000000000000000001', 1]; }
                    async seal() { window.__sealCalls += 1; throw new Error('must not send duplicate'); }
                }
                window.ethers = { BrowserProvider: Provider, Contract };
                document.querySelector('#sealButton').click();
                return true;
            })()"""
        )
        self.wait_for("!sealingInProgress")
        self.assertEqual(self.devtools.evaluate("window.__sealCalls"), 0)
        self.assertIn("already registered", self.devtools.evaluate("$('sealStatus').textContent"))
        self.assertIsNone(self.devtools.evaluate("sealedRecord"))
        self.assertIsNone(self.devtools.evaluate("localStorage.getItem('prooflock-case-history-v1')"))

        self.devtools.evaluate(
            """(() => {
                class Provider { async getSigner() { return { getAddress: async () => '0x0000000000000000000000000000000000000001' }; } }
                class Contract {
                    async verify() { return [false, '0x0000000000000000000000000000000000000000', 0]; }
                    async seal() {
                        return { hash: '0x' + 'b'.repeat(64), wait: async () => ({ status: 0, blockNumber: 50 }) };
                    }
                }
                window.ethers = { BrowserProvider: Provider, Contract };
                document.querySelector('#sealButton').click();
            })()"""
        )
        self.wait_for("!sealingInProgress")
        self.assertIn("blockchain transaction failed", self.devtools.evaluate("$('sealStatus').textContent"))
        self.assertIsNone(self.devtools.evaluate("sealedRecord"))
        self.assertIsNone(self.devtools.evaluate("localStorage.getItem('prooflock-case-history-v1')"))

        self.devtools.evaluate(
            """(() => {
                class Provider { async getSigner() { return { getAddress: async () => '0x0000000000000000000000000000000000000001' }; } }
                class Contract {
                    async verify() { return [false, '0x0000000000000000000000000000000000000000', 0]; }
                    async seal() { const error = new Error('user rejected'); error.code = 4001; throw error; }
                }
                window.ethers = { BrowserProvider: Provider, Contract };
                document.querySelector('#sealButton').click();
            })()"""
        )
        self.wait_for("!sealingInProgress")
        self.assertIsNone(self.devtools.evaluate("localStorage.getItem('prooflock-case-history-v1')"))
        self.assertIn("rejected in MetaMask", self.devtools.evaluate("$('sealStatus').textContent"))

    def test_certificate_layout_paginates_and_generates_tatva_qr(self):
        self.open_page("index.html", "document.readyState === 'complete' && typeof generateCertificate === 'function'")
        result = self.devtools.evaluate(
            """(async () => {
                let savedName = '';
                let qrText = '';
                class FakePdf {
                    constructor() { this.pages = 1; this.currentPage = 1; this.textCalls = []; this.images = 0; window.__lastPdf = this; }
                    addPage() { this.pages += 1; this.currentPage = this.pages; }
                    getNumberOfPages() { return this.pages; }
                    setPage(page) { this.currentPage = page; }
                    splitTextToSize(value, width) {
                        const text = String(value);
                        const limit = Math.max(20, Math.floor(width * 1.5));
                        const lines = [];
                        for (let index = 0; index < text.length; index += limit) lines.push(text.slice(index, index + limit));
                        return lines.length ? lines : [''];
                    }
                    text(value, x, y) { this.textCalls.push({ value, y, page: this.currentPage }); }
                    addImage() { this.images += 1; }
                    save(name) { savedName = name; }
                    setFillColor() {} rect() {} setTextColor() {} setFont() {} setFontSize() {} setDrawColor() {} line() {}
                }
                window.jspdf = { jsPDF: FakePdf };
                window.QRCode = function (container, options) {
                    qrText = options.text;
                    const canvas = document.createElement('canvas');
                    canvas.toDataURL = () => 'data:image/png;base64,dGVzdA==';
                    container.append(canvas);
                };
                window.QRCode.CorrectLevel = { M: 0 };
                sealedRecord = {
                    format: 'prooflock-case', version: 2, caseReference: 'PL-pdf-smoke',
                    bundleHash: '0x' + '1'.repeat(64), transactionHash: '0x' + '2'.repeat(64),
                    walletAddress: '0x' + '3'.repeat(40), timestamp: 123456,
                    files: Array.from({ length: 30 }, (_, index) => ({
                        fileName: `${index}-` + 'very-long-filename-'.repeat(12) + '.txt',
                        fileSize: 1024,
                        fileHash: '0x' + String(index).padStart(64, '0')
                    }))
                };
                await generateCertificate();
                return { savedName, qrText, pageCount: window.__lastPdf.pages, record: sealedRecord };
            })()"""
        )
        self.assertTrue(result["savedName"].startswith("ProofLock_Case_"))
        self.assertEqual(
            result["qrText"],
            "https://sarajohns25.github.io/ProofLock-tatva/verify.html?bundle=" + result["record"]["bundleHash"],
        )
        self.assertGreater(result["pageCount"], 1)

    def test_evidence_context_certificate_and_privacy(self):
        self.open_page("index.html", "document.readyState === 'complete' && typeof generateCertificate === 'function'")
        self.add_files("#file", [{"name": "context.txt", "content": "same evidence bytes"}])
        result = self.devtools.evaluate(
            """(async () => {
                class FakePdf {
                    constructor() { this.pages = 1; this.currentPage = 1; this.calls = []; window.__lastPdf = this; }
                    addPage() { this.pages++; this.currentPage = this.pages; }
                    getNumberOfPages() { return this.pages; }
                    setPage(page) { this.currentPage = page; }
                    splitTextToSize(value, width) {
                        const text = String(value);
                        const limit = Math.max(20, Math.floor(width * 1.5));
                        const lines = [];
                        for (let i = 0; i < text.length; i += limit) lines.push(text.slice(i, i + limit));
                        return lines.length ? lines : [''];
                    }
                    text(value, x, y) { this.calls.push({ value: String(value), y, page: this.currentPage }); }
                    addImage() {} save() {} setFillColor() {} rect() {} setTextColor() {} setFont() {}
                    setFontSize() {} setDrawColor() {} line() {}
                }
                window.jspdf = { jsPDF: FakePdf };
                window.QRCode = function (container) {
                    const canvas = document.createElement('canvas');
                    canvas.toDataURL = () => 'data:image/png;base64,dGVzdA==';
                    container.append(canvas);
                };
                window.QRCode.CorrectLevel = { M: 0 };
                const note = document.querySelector('#contextNote');
                const platform = document.querySelector('#evidencePlatform');
                const custom = document.querySelector('#customPlatform');
                const date = document.querySelector('#incidentDate');
                const emptyByDefault = !note.value && !platform.value && !custom.value && !date.value;
                const file = selectedFiles[0];
                const originalFileHash = await calculateSHA256(file);
                const originalBundle = await calculateBundleSHA256([{ fileHash: originalFileHash }]);
                document.querySelector('#hashButton').click();
                while (document.querySelector('#hashButton').disabled) await new Promise(resolve => setTimeout(resolve, 10));
                const emptyContextHashGenerated = Boolean(manifest);
                const emptyContextBundle = manifest.bundleHash;
                note.value = ('Screenshots documenting a suspicious conversation. ').repeat(30);
                platform.value = 'Other';
                platform.dispatchEvent(new Event('change'));
                const otherVisible = !document.querySelector('.custom-platform-field').hidden;
                custom.value = 'Signal';
                date.value = '2026-11-30';
                const contextFileHash = await calculateSHA256(file);
                const contextBundle = await calculateBundleSHA256([{ fileHash: contextFileHash }]);
                document.querySelector('#hashButton').click();
                while (document.querySelector('#hashButton').disabled) await new Promise(resolve => setTimeout(resolve, 10));
                const manifestKeys = Object.keys(manifest);
                const generatedManifest = JSON.stringify(manifest);
                sealedRecord = {
                    format: manifest.format, version: manifest.version, caseReference: manifest.caseReference,
                    bundleHash: manifest.bundleHash, files: manifest.files,
                    transactionHash: '0x' + 'a'.repeat(64), walletAddress: '0x' + 'b'.repeat(40), timestamp: 123456
                };
                sealedRecord.files = Array.from({ length: 30 }, (_, index) => ({
                    fileName: `context-${index}-` + 'evidence-file-'.repeat(8) + '.txt',
                    fileSize: 1200,
                    fileHash: '0x' + String(index).padStart(64, '0')
                }));
                await generateCertificate();
                const allContext = window.__lastPdf.calls;
                const allText = allContext.map(item => item.value).join(' ');
                const noteLabelIndex = allContext.findIndex(item => item.value === 'CONTEXT NOTE');
                const platformLabelIndex = allContext.findIndex((item, index) => index > noteLabelIndex && item.value === 'PLATFORM');
                const noteLines = allContext.slice(noteLabelIndex + 1, platformLabelIndex);
                const evidenceHeading = allContext.find(item => item.value === 'Evidence files');
                const allPages = window.__lastPdf.pages;

                note.value = '';
                platform.value = 'Instagram';
                custom.value = '';
                date.value = '';
                await generateCertificate();
                const partialText = window.__lastPdf.calls.map(item => item.value).join(' ');

                note.value = '';
                platform.value = '';
                date.value = '';
                await generateCertificate();
                const emptyText = window.__lastPdf.calls.map(item => item.value).join(' ');
                URL.createObjectURL = blob => { window.__manifestBlob = blob; return 'blob:mock'; };
                HTMLAnchorElement.prototype.click = function () {};
                downloadCaseManifest();
                const exportedManifest = await window.__manifestBlob.text();
                return {
                    emptyByDefault, emptyContextHashGenerated, emptyContextBundle,
                    otherVisible, originalFileHash, contextFileHash, originalBundle, contextBundle,
                    manifestKeys, generatedManifest, allText, noteLines, evidenceHeading, allPages,
                    partialText, emptyHasSection: emptyText.includes('EVIDENCE CONTEXT'),
                    exportedManifest, noteMaxLength: note.maxLength
                };
            })()"""
        )
        self.assertTrue(result["emptyByDefault"])
        self.assertTrue(result["emptyContextHashGenerated"])
        self.assertTrue(result["otherVisible"])
        self.assertEqual(result["noteMaxLength"], 2000)
        self.assertEqual(result["originalFileHash"], result["contextFileHash"])
        self.assertEqual(result["originalBundle"], result["contextBundle"])
        self.assertEqual(result["originalBundle"], result["emptyContextBundle"])
        self.assertNotIn("contextNote", result["manifestKeys"])
        self.assertNotIn("Signal", result["generatedManifest"])
        self.assertNotIn("2026-11-30", result["exportedManifest"])
        self.assertIn("EVIDENCE CONTEXT", result["allText"])
        self.assertIn("Screenshots documenting", result["allText"])
        self.assertIn("Signal", result["allText"])
        self.assertIn("2026-11-30", result["allText"])
        self.assertIn("Instagram", result["partialText"])
        self.assertIn("EVIDENCE CONTEXT", result["partialText"])
        self.assertNotIn("CONTEXT NOTE", result["partialText"])
        self.assertNotIn("INCIDENT DATE", result["partialText"])
        self.assertFalse(result["emptyHasSection"])
        self.assertGreater(len(result["noteLines"]), 1)
        self.assertGreater(result["allPages"], 1)
        self.assertIsNotNone(result["evidenceHeading"])

    def test_verification_removal_excludes_file_from_hashing(self):
        self.open_page("verify.html", "document.readyState === 'complete' && typeof calculateBundleSHA256 === 'function'")
        result = self.devtools.evaluate(
            """(async () => {
                const files = [
                    new File(['alpha'], 'alpha.txt'),
                    new File(['remove-me'], 'removed.txt'),
                    new File(['gamma'], 'gamma.txt')
                ];
                const entries = [];
                for (const file of files) {
                    entries.push({
                        fileName: file.name,
                        fileSize: file.size,
                        fileHash: await calculateSHA256(file)
                    });
                }
                const bundleHash = await calculateBundleSHA256(entries);
                const caseManifest = {
                    format: 'prooflock-case',
                    version: 2,
                    caseReference: 'PL-browser-smoke',
                    algorithm: {
                        id: 'sha256-json-sorted-hashes-v1',
                        hash: 'SHA-256',
                        serialization: 'UTF-8 JSON.stringify({version:1,hashes:[...]}); lowercase 0x-prefixed hashes sorted lexicographically; duplicates retained.'
                    },
                    bundleHash,
                    files: entries
                };
                const manifestTransfer = new DataTransfer();
                manifestTransfer.items.add(new File([JSON.stringify(caseManifest)], 'case.json'));
                const manifestInput = document.querySelector('#manifestFile');
                manifestInput.files = manifestTransfer.files;
                manifestInput.dispatchEvent(new Event('change', { bubbles: true }));
                await new Promise(resolve => setTimeout(resolve, 100));

                const fileTransfer = new DataTransfer();
                files.forEach(file => fileTransfer.items.add(file));
                const fileInput = document.querySelector('#file');
                fileInput.files = fileTransfer.files;
                fileInput.dispatchEvent(new Event('change', { bubbles: true }));
                document.querySelectorAll('.remove-file')[1].click();

                readContract = () => ({ verify: async () => [true, '0x0000000000000000000000000000000000000001', 123456] });
                await verifyCase();
                return {
                    names: selectedFiles.map(file => file.name),
                    nativeNames: Array.from(fileInput.files, file => file.name),
                    title: document.querySelector('#resultTitle').textContent,
                    details: document.querySelector('#resultDetails').textContent
                };
            })()"""
        )
        self.assertEqual(result["names"], ["alpha.txt", "gamma.txt"])
        self.assertEqual(result["nativeNames"], result["names"])
        self.assertEqual(result["title"], "PARTIAL MATCH")
        self.assertIn("MISSING · removed.txt", result["details"])
        self.assertNotIn("removed.txt ← removed.txt", result["details"])

    def test_legacy_single_file_verification_remains_available(self):
        self.open_page("verify.html", "document.readyState === 'complete' && typeof verifyCase === 'function'")
        self.add_files("#file", [{"name": "legacy.txt", "content": "legacy evidence"}])
        result = self.devtools.evaluate(
            """(async () => {
                readContract = () => ({
                    verify: async () => [true, '0x0000000000000000000000000000000000000001', 123456]
                });
                await verifyCase();
                return {
                    title: document.querySelector('#resultTitle').textContent,
                    details: document.querySelector('#resultDetails').textContent
                };
            })()"""
        )
        self.assertEqual(result["title"], "MATCH")
        self.assertIn("legacy.txt", result["details"])

    def test_verifier_report_results_rows_blockchain_and_pagination(self):
        self.open_page("verify.html", "document.readyState === 'complete' && typeof verifyCase === 'function'")
        result = self.devtools.evaluate(
            """(async () => {
                class FakePdf {
                    constructor() { this.pages = 1; this.currentPage = 1; this.calls = []; this.links = []; window.__lastPdf = this; }
                    addPage() { this.pages++; this.currentPage = this.pages; }
                    getNumberOfPages() { return this.pages; }
                    setPage(page) { this.currentPage = page; }
                    splitTextToSize(value, width) {
                        const limit = Math.max(8, Math.floor(width * 1.4));
                        const lines = [];
                        for (let i = 0; i < String(value).length; i += limit) lines.push(String(value).slice(i, i + limit));
                        return lines.length ? lines : [''];
                    }
                    text(value, x, y) { this.calls.push({ value: String(value), page: this.currentPage }); }
                    link(x, y, width, height, options) { this.links.push(options.url); }
                    getTextWidth(value) { return String(value).length * 2; }
                    save(name) { window.__savedReport = name; }
                    setFillColor() {} rect() {} setTextColor() {} setFont() {} setFontSize() {} setDrawColor() {} line() {}
                }
                window.jspdf = { jsPDF: FakePdf };
                const results = [];
                for (const scenario of [
                    { expected: 2, actual: 2, exists: true, title: 'FULL MATCH', tx: true },
                    { expected: 2, actual: 1, exists: true, title: 'PARTIAL MATCH', tx: false },
                    { expected: 2, actual: 2, exists: false, title: 'NO MATCH', tx: false }
                ]) {
                    const expectedFiles = [];
                    const actualFiles = [];
                    for (let i = 0; i < scenario.expected; i++) {
                        const name = `evidence-${i}-` + 'long-name-'.repeat(12) + '.txt';
                        const file = new File([`content-${i}`], name);
                        expectedFiles.push({ fileName: name, fileSize: file.size, fileHash: await calculateSHA256(file) });
                        if (i < scenario.actual) actualFiles.push(file);
                    }
                    if (scenario.title === 'NO MATCH') actualFiles[1] = new File(['changed'], expectedFiles[1].fileName);
                    if (scenario.title === 'PARTIAL MATCH') actualFiles.push(new File(['extra'], 'unexpected-evidence.bin'));
                    const expectedBundle = await calculateBundleSHA256(expectedFiles);
                    manifest = {
                        format: 'prooflock-case', version: 2, caseReference: 'PL-report-case',
                        algorithm: { id: 'sha256-json-sorted-hashes-v1', hash: 'SHA-256', serialization: 'UTF-8 JSON.stringify({version:1,hashes:[...]}); lowercase 0x-prefixed hashes sorted lexicographically; duplicates retained.' },
                        bundleHash: expectedBundle, files: expectedFiles,
                        ...(scenario.tx ? { transactionHash: '0x' + 'a'.repeat(64) } : {})
                    };
                    selectedFiles = actualFiles;
                    selectionRevision++;
                    clearVerifierReport();
                    readContract = () => ({ verify: async () => [scenario.exists, '0x' + 'b'.repeat(40), 123456] });
                    if (scenario.expected > 20) throw new Error('bad fixture');
                    if (results.length === 0) {
                        const before = document.querySelector('#downloadVerifierReportButton').hidden;
                        await verifyCase();
                        const after = document.querySelector('#downloadVerifierReportButton').hidden;
                        document.querySelector('#downloadVerifierReportButton').click();
                        results.push({ before, after, title: document.querySelector('#resultTitle').textContent,
                            saved: window.__savedReport, pageCount: window.__lastPdf.pages,
                            text: window.__lastPdf.calls.map(item => item.value).join(' '), links: window.__lastPdf.links,
                            timestamp: completedVerification.verifiedAt.toLocaleString(),
                            caseReference: completedVerification.caseReference, bundle: completedVerification.bundleHash,
                            statuses: completedVerification.rows.map(row => row.status) });
                    } else if (results.length === 1) {
                        await verifyCase();
                        document.querySelector('#downloadVerifierReportButton').click();
                        results.push({ title: document.querySelector('#resultTitle').textContent,
                            text: window.__lastPdf.calls.map(item => item.value).join(' '),
                            statuses: completedVerification.rows.map(row => row.status),
                            txUnavailable: window.__lastPdf.calls.some(item => item.value.includes('Transaction hash: Not provided')) });
                    } else {
                        await verifyCase();
                        const initialNoMatch = completedVerification.rows.map(row => row.status);
                        // Use a large evidence list to exercise real report pagination.
                        const many = [];
                        const manyActual = [];
                        for (let i = 0; i < 45; i++) {
                            const file = new File([`bulk-${i}`], `bulk-${i}-` + 'filename-'.repeat(10) + '.dat');
                            manyActual.push(file);
                            many.push({ fileName: file.name, fileSize: file.size, fileHash: await calculateSHA256(file) });
                        }
                        manifest.files = many;
                        manifest.bundleHash = await calculateBundleSHA256(many);
                        selectedFiles = manyActual;
                        readContract = () => ({ verify: async () => [false, '', 0] });
                        await verifyCase();
                        document.querySelector('#downloadVerifierReportButton').click();
                        results.push({ title: document.querySelector('#resultTitle').textContent,
                            pageCount: window.__lastPdf.pages, statuses: completedVerification.rows.map(row => row.status),
                            initialStatuses: initialNoMatch });
                    }
                }
                return results;
            })()"""
        )
        full, partial, no_match = result
        self.assertTrue(full["before"])
        self.assertFalse(full["after"])
        self.assertEqual(full["title"], "FULL MATCH")
        self.assertIn("ProofLock_Verifier_Report_PL-report-case.pdf", full["saved"])
        self.assertEqual(full["caseReference"], "PL-report-case")
        self.assertTrue(full["bundle"].startswith("0x"))
        self.assertIn("MATCH", full["statuses"])
        self.assertEqual(full["links"], ["https://sepolia.etherscan.io/tx/0x" + "a" * 64])
        self.assertIn(full["timestamp"], full["text"])
        self.assertEqual(partial["title"], "PARTIAL MATCH")
        self.assertIn("MISSING", partial["statuses"])
        self.assertIn("UNEXPECTED", partial["statuses"])
        self.assertTrue(partial["txUnavailable"])
        self.assertEqual(no_match["title"], "NO MATCH")
        self.assertGreater(no_match["pageCount"], 1)
        self.assertIn("MODIFIED", no_match["initialStatuses"])

    def test_mobile_viewport_has_no_horizontal_overflow(self):
        self.open_page("index.html", "document.readyState === 'complete'")
        self.devtools.call(
            "Emulation.setDeviceMetricsOverride",
            {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True},
        )
        self.assertTrue(
            self.devtools.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        )

    def test_verifier_report_button_spacing_at_desktop_and_mobile(self):
        self.open_page("verify.html", "document.readyState === 'complete'")
        self.devtools.evaluate("$('resultDetails').textContent = 'Blockchain verification details\\nTimestamp: 01/12/2026'; $('downloadVerifierReportButton').hidden = false")
        for width, height, mobile in ((1280, 900, False), (390, 844, True)):
            self.devtools.call(
                "Emulation.setDeviceMetricsOverride",
                {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": mobile},
            )
            gap = self.devtools.evaluate(
                "$('downloadVerifierReportButton').getBoundingClientRect().top - $('resultDetails').getBoundingClientRect().bottom"
            )
            self.assertAlmostEqual(gap, 28, delta=1, msg=f"Unexpected report button gap at {width}px")


if __name__ == "__main__":
    unittest.main(verbosity=2)


