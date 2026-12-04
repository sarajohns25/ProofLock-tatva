// PROOFLOCK case bundles. Evidence bytes are hashed locally and never uploaded.
const CONTRACT_ADDRESS = "0xb1d599e8f01920d3181Cf71D2fDA0762E0d79dfc";
const CONTRACT_ABI = [
    "function seal(bytes32 fileHash)",
    "function verify(bytes32 fileHash) view returns (bool exists, address owner, uint256 timestamp)"
];
const SEPOLIA_CHAIN_ID = 11155111;
const SEPOLIA_RPC = "https://ethereum-sepolia-rpc.publicnode.com";
// Build the certificate link from the origin that serves this unified app.
// A public demo deployment therefore emits its own HTTPS URL; local runs stay local.
const VERIFY_URL = new URL("verify.html", window.location.href).href.split("?")[0];
const DISCLAIMER = [
    "This certificate confirms that the recorded evidence files match the fingerprints registered",
    "in the PROOFLOCK blockchain record. It does not establish the original authenticity, ownership,",
    "authorship or truthfulness of the evidence."
].join(" ");
const BUNDLE_SERIALIZATION = [
    "UTF-8 JSON.stringify({version:1,hashes:[...]});",
    "lowercase 0x-prefixed hashes sorted lexicographically; duplicates retained."
].join(" ");
const CASE_HISTORY_STORAGE_KEY = "prooflock-case-history-v1";

const $ = id => document.getElementById(id);
const fileInput = $("file");
const uploadZone = $("uploadZone");
const selectedFile = $("selectedFile");
let selectedFiles = [];
let manifest = null;
let sealedRecord = null;
let selectionRevision = 0;
let sealingInProgress = false;
let verificationInProgress = false;
let completedVerification = null;
const isSealingPage = Boolean($("sealButton"));

// Shared interface translations. English is the source language and fallback.
const UI_TRANSLATIONS = {
    "PROOFLOCK | Digital Evidence Integrity": "PROOFLOCK | डिजिटल साक्ष्य की अखंडता",
    "Verify Evidence | PROOFLOCK": "साक्ष्य सत्यापित करें | PROOFLOCK",
    "STEP 01": "चरण 01",
    "STEP 02": "चरण 02",
    "STEP 03": "चरण 03",
    "PROOFLOCK · DIGITAL EVIDENCE INTEGRITY": "PROOFLOCK · डिजिटल साक्ष्य की अखंडता",
    "Seal evidence": "सील करें",
    "Verify": "सत्यापित करें",
    "Sepolia network": "Sepolia नेटवर्क",
    "DIGITAL EVIDENCE INTEGRITY": "डिजिटल साक्ष्य की अखंडता",
    "Secure your evidence.": "अपने साक्ष्य को सुरक्षित करें।",
    "Prove its integrity.": "इसकी अखंडता साबित करें।",
    "Generate a unique SHA-256 fingerprint for your digital evidence and record it on the blockchain. Verify its integrity whenever you need.": "अपने डिजिटल साक्ष्य के लिए एक विशिष्ट SHA-256 फ़िंगरप्रिंट बनाएँ और उसे ब्लॉकचेन पर दर्ज करें। आवश्यकता पड़ने पर इसकी अखंडता सत्यापित करें।",
    "SHA-256 fingerprinting": "SHA-256 फ़िंगरप्रिंट बनाना",
    "Blockchain timestamp": "ब्लॉकचेन समय-मुद्रा",
    "QR verification": "QR सत्यापन",
    "Upload your evidence": "अपना साक्ष्य अपलोड करें",
    "Select multiple evidence files to group them into one secure case and record on the blockchain": "कई साक्ष्य फ़ाइलें चुनें, उन्हें एक सुरक्षित केस में समूहित करें और ब्लॉकचेन पर दर्ज करें",
    "Drop your evidence files here": "अपनी साक्ष्य फ़ाइलें यहाँ छोड़ें",
    "or": "या",
    "browse files": "फ़ाइलें चुनें",
    "from your device. Browse again to add more files.": "अपने डिवाइस से। और फ़ाइलें जोड़ने के लिए फिर से चुनें।",
    "The original file is not uploaded or stored by PROOFLOCK.": "मूल फ़ाइल PROOFLOCK पर अपलोड या संग्रहीत नहीं होती।",
    "No files selected": "कोई फ़ाइल नहीं चुनी गई",
    "Evidence context": "साक्ष्य संदर्भ",
    "(optional)": "(वैकल्पिक)",
    "These details appear on the certificate only. They are not part of the case fingerprint or blockchain record.": "ये विवरण केवल प्रमाणपत्र पर दिखेंगे। ये केस फ़िंगरप्रिंट या ब्लॉकचेन रिकॉर्ड का हिस्सा नहीं हैं।",
    "Context note": "संदर्भ टिप्पणी",
    "For example: Screenshots documenting a suspicious conversation.": "उदाहरण: संदिग्ध बातचीत के स्क्रीनशॉट।",
    "Platform": "प्लेटफ़ॉर्म",
    "Select a platform (optional)": "प्लेटफ़ॉर्म चुनें (वैकल्पिक)",
    "Other": "अन्य",
    "Incident date": "घटना की तारीख",
    "Platform name": "प्लेटफ़ॉर्म का नाम",
    "Enter the platform name": "प्लेटफ़ॉर्म का नाम दर्ज करें",
    "Generate fingerprint": "फ़िंगरप्रिंट बनाएँ",
    "◇ Seal on blockchain": "◇ ब्लॉकचेन पर सील करें",
    "Combined case fingerprint": "संयुक्त केस फ़िंगरप्रिंट",
    "Copy": "कॉपी करें",
    "Your SHA-256 fingerprint will appear here.": "आपका SHA-256 फ़िंगरप्रिंट यहाँ दिखाई देगा।",
    "Choose evidence files and generate their case fingerprint to begin.": "शुरू करने के लिए साक्ष्य फ़ाइलें चुनें और उनका केस फ़िंगरप्रिंट बनाएँ।",
    "Evidence successfully sealed": "साक्ष्य सफलतापूर्वक सील किया गया",
    "The case fingerprint is confirmed on Sepolia. Download the PDF certificate and JSON manifest for independent file-by-file verification.": "केस फ़िंगरप्रिंट Sepolia पर पुष्ट है। प्रत्येक फ़ाइल का स्वतंत्र सत्यापन करने के लिए PDF प्रमाणपत्र और JSON मेनिफ़ेस्ट डाउनलोड करें।",
    "Download PDF certificate": "PDF प्रमाणपत्र डाउनलोड करें",
    "Download case manifest": "केस मेनिफ़ेस्ट डाउनलोड करें",
    "Fingerprint": "फ़िंगरप्रिंट",
    "Generate a unique SHA-256 fingerprint from your selected file.": "चुनी गई फ़ाइल से विशिष्ट SHA-256 फ़िंगरप्रिंट बनाएँ।",
    "Seal": "सील करें",
    "Record the fingerprint on the Sepolia blockchain.": "फ़िंगरप्रिंट को Sepolia ब्लॉकचेन पर दर्ज करें।",
    "Use your certificate or upload the file to check its integrity.": "अखंडता जाँचने के लिए प्रमाणपत्र का उपयोग करें या फ़ाइल अपलोड करें।",
    "Your files stay private.": "आपकी फ़ाइलें निजी रहती हैं।",
    "PROOFLOCK generates the fingerprint directly in your browser. The original evidence file is not uploaded to the blockchain or stored by PROOFLOCK. Only its fingerprint is recorded.": "PROOFLOCK सीधे आपके ब्राउज़र में फ़िंगरप्रिंट बनाता है। मूल साक्ष्य फ़ाइल ब्लॉकचेन पर अपलोड या PROOFLOCK द्वारा संग्रहीत नहीं होती। केवल उसका फ़िंगरप्रिंट दर्ज किया जाता है।",
    "Powered by SHA-256 and the Sepolia blockchain": "SHA-256 और Sepolia ब्लॉकचेन द्वारा संचालित",
    "BLOCKCHAIN VERIFICATION": "ब्लॉकचेन सत्यापन",
    "Verify your": "अपना सत्यापन करें",
    "evidence.": "साक्ष्य।",
    "Check whether a file matches its recorded SHA-256 fingerprint on the PROOFLOCK blockchain.": "जाँचें कि फ़ाइल का SHA-256 फ़िंगरप्रिंट PROOFLOCK ब्लॉकचेन पर दर्ज फ़िंगरप्रिंट से मेल खाता है या नहीं।",
    "VERIFICATION": "सत्यापन",
    "Check evidence integrity": "साक्ष्य की अखंडता जाँचें",
    "Upload the original file to compare its fingerprint with the blockchain record.": "फ़िंगरप्रिंट की ब्लॉकचेन रिकॉर्ड से तुलना करने के लिए मूल फ़ाइल अपलोड करें।",
    "Case bundle fingerprint": "केस बंडल फ़िंगरप्रिंट",
    "The QR link identifies the bundle. Import the case manifest to compare its individual files.": "QR लिंक बंडल की पहचान करता है। अलग-अलग फ़ाइलों की तुलना के लिए केस मेनिफ़ेस्ट आयात करें।",
    "Waiting for fingerprint...": "फ़िंगरप्रिंट की प्रतीक्षा है...",
    "Case manifest (JSON)": "केस मेनिफ़ेस्ट (JSON)",
    "Download this JSON manifest with the PDF certificate, then import it here. It contains the expected filenames and individual hashes.": "इस JSON मेनिफ़ेस्ट को PDF प्रमाणपत्र के साथ डाउनलोड करें और यहाँ आयात करें। इसमें अपेक्षित फ़ाइल नाम और अलग-अलग हैश हैं।",
    "Drop the case evidence files here": "केस की साक्ष्य फ़ाइलें यहाँ छोड़ें",
    "Select all files from the case. Files are hashed locally in your browser.": "केस की सभी फ़ाइलें चुनें। फ़ाइलों का हैश आपके ब्राउज़र में स्थानीय रूप से बनाया जाता है।",
    "Verify case": "केस सत्यापित करें",
    "Ready to verify": "सत्यापन के लिए तैयार",
    "Select an evidence file and click Verify evidence to begin.": "शुरू करने के लिए साक्ष्य फ़ाइल चुनें और सत्यापित करें पर क्लिक करें।",
    "Download Verifier Report": "सत्यापन रिपोर्ट डाउनलोड करें",
    "What does verification mean?": "सत्यापन का क्या अर्थ है?",
    "PROOFLOCK compares the uploaded file's SHA-256 fingerprint with the fingerprint recorded on the Sepolia blockchain. A match indicates that the uploaded file has the same contents as the file represented by that blockchain record. It does not prove who originally created the file or whether its contents are truthful.": "PROOFLOCK अपलोड की गई फ़ाइल के SHA-256 फ़िंगरप्रिंट की तुलना Sepolia ब्लॉकचेन पर दर्ज फ़िंगरप्रिंट से करता है। मेल का अर्थ है कि अपलोड की गई फ़ाइल की सामग्री ब्लॉकचेन रिकॉर्ड वाली फ़ाइल जैसी है। इससे यह साबित नहीं होता कि फ़ाइल किसने बनाई या उसकी सामग्री सत्य है।",
    "← Back to evidence sealing": "← साक्ष्य सील करने पर वापस जाएँ",
    "Secured by SHA-256 and the Sepolia blockchain": "SHA-256 और Sepolia ब्लॉकचेन द्वारा सुरक्षित",
    "Case History": "केस इतिहास",
    "LOCAL RECORDS": "स्थानीय रिकॉर्ड",
    "Previously sealed cases saved in this browser.": "इस ब्राउज़र में सहेजे गए पहले से सील किए गए केस।",
    "History is stored only in this browser. Clearing browser storage or switching browsers/devices can make it unavailable. Export a JSON backup to keep a copy.": "इतिहास केवल इस ब्राउज़र में सहेजा जाता है। ब्राउज़र स्टोरेज साफ़ करने या ब्राउज़र/डिवाइस बदलने पर यह अनुपलब्ध हो सकता है। प्रति सुरक्षित रखने के लिए JSON बैकअप निर्यात करें।",
    "Export History": "इतिहास निर्यात करें",
    "Clear All History": "पूरा इतिहास मिटाएँ",
    "No sealed cases are saved in this browser yet.": "इस ब्राउज़र में अभी कोई सील किया गया केस सहेजा नहीं गया है।",
    "Case reference": "केस संदर्भ",
    "Sealed date": "सील करने की तारीख",
    "File count": "फ़ाइलों की संख्या",
    "Bundle fingerprint": "बंडल फ़िंगरप्रिंट",
    "Transaction hash": "लेनदेन हैश",
    "Wallet address": "वॉलेट पता",
    "Network": "नेटवर्क",
    "View case details": "केस विवरण देखें",
    "Copy fingerprint": "फ़िंगरप्रिंट कॉपी करें",
    "Delete": "हटाएँ",
    "Delete this local history record? The blockchain record will not be changed.": "क्या यह स्थानीय इतिहास रिकॉर्ड हटाएँ? ब्लॉकचेन रिकॉर्ड में कोई बदलाव नहीं होगा।",
    "Clear all local case history? This will not change blockchain records.": "क्या पूरा स्थानीय केस इतिहास मिटाएँ? इससे ब्लॉकचेन रिकॉर्ड नहीं बदलेंगे।",
    "History record deleted from this browser.": "इस ब्राउज़र से इतिहास रिकॉर्ड हटा दिया गया।",
    "All local case history was cleared. Blockchain records were not changed.": "पूरा स्थानीय केस इतिहास मिटा दिया गया। ब्लॉकचेन रिकॉर्ड नहीं बदले गए।",
    "Fingerprint copied.": "फ़िंगरप्रिंट कॉपी किया गया।",
    "Could not copy the fingerprint. Copy it manually.": "फ़िंगरप्रिंट कॉपी नहीं हो सका। इसे मैन्युअल रूप से कॉपी करें।",
    "History exported.": "इतिहास निर्यात किया गया।",
    "History is empty. An empty history file was exported.": "इतिहास खाली है। खाली इतिहास फ़ाइल निर्यात की गई।",
    "History could not be saved in this browser. The case was still sealed successfully.": "इस ब्राउज़र में इतिहास सहेजा नहीं जा सका। केस सफलतापूर्वक सील हुआ है।",
    "Case history saved in this browser.": "इस ब्राउज़र में केस इतिहास सहेजा गया।",
    "Browser history storage is unavailable or full.": "ब्राउज़र इतिहास स्टोरेज अनुपलब्ध है या भर गया है।",
    "History could not be deleted from this browser.": "इस ब्राउज़र से इतिहास नहीं हटाया जा सका।",
    "History could not be exported.": "इतिहास निर्यात नहीं किया जा सका।",
    "Open transaction on Sepolia Etherscan": "Sepolia Etherscan पर लेनदेन खोलें",
    "Ethereum Sepolia": "Ethereum Sepolia",
    "Select evidence files for the case": "केस के लिए साक्ष्य फ़ाइलें चुनें",
    "Remove": "हटाएँ",
    "Clear all files": "सभी फ़ाइलें हटाएँ",
    "Copied!": "कॉपी हो गया!",
    "Files selected": "फ़ाइलें चुनी गईं",
    "Selection changed": "चयन बदला गया",
    "Manifest loaded": "मेनिफ़ेस्ट लोड हुआ",
    "Invalid case manifest": "अमान्य केस मेनिफ़ेस्ट",
    "No files selected": "कोई फ़ाइल नहीं चुनी गई",
    "Manifest required": "मेनिफ़ेस्ट आवश्यक है",
    "Hashing evidence": "साक्ष्य का हैश बनाया जा रहा है",
    "Checking blockchain": "ब्लॉकचेन जाँचा जा रहा है",
    "Verification unavailable": "सत्यापन उपलब्ध नहीं है",
    "MATCH": "मेल",
    "MODIFIED": "संशोधित",
    "MISSING": "अनुपलब्ध",
    "UNEXPECTED": "अप्रत्याशित",
    "FULL MATCH": "पूर्ण मेल",
    "PARTIAL MATCH": "आंशिक मेल",
    "NO MATCH": "मेल नहीं",
    "FOUND": "मिला",
    "NOT FOUND": "नहीं मिला",
    "Expected SHA-256": "अपेक्षित SHA-256",
    "Uploaded SHA-256": "अपलोड किया गया SHA-256",
    "Reconstructed bundle": "पुनर्निर्मित बंडल",
    "Expected bundle": "अपेक्षित बंडल",
    "On-chain record": "ऑन-चेन रिकॉर्ड",
    "Recorded by": "दर्जकर्ता",
    "Timestamp": "समय-मुद्रा",
    "File": "फ़ाइल",
    "Individual SHA-256": "अलग SHA-256",
    "Your case bundle fingerprint will appear here.": "आपका केस बंडल फ़िंगरप्रिंट यहाँ दिखाई देगा।",
    "Please select evidence files first.": "पहले साक्ष्य फ़ाइलें चुनें।",
    "Generate the case fingerprint first.": "पहले केस फ़िंगरप्रिंट बनाएँ।",
    "Case successfully sealed on Ethereum Sepolia.": "केस Ethereum Sepolia पर सफलतापूर्वक सील किया गया।",
    "View transaction on Etherscan": "Etherscan पर लेनदेन देखें",
    "This certificate confirms that the recorded evidence files match the fingerprints registered in the PROOFLOCK blockchain record. It does not establish the original authenticity, ownership, authorship or truthfulness of the evidence.": "यह प्रमाणपत्र पुष्टि करता है कि दर्ज की गई साक्ष्य फ़ाइलें PROOFLOCK ब्लॉकचेन रिकॉर्ड में पंजीकृत फ़िंगरप्रिंट से मेल खाती हैं। यह साक्ष्य की मूल प्रामाणिकता, स्वामित्व, लेखकत्व या सत्यता स्थापित नहीं करता।",
    "Language": "भाषा",
    "Select one or more files to begin.": "शुरू करने के लिए एक या अधिक फ़ाइलें चुनें।",
    "Generate the case fingerprint to continue.": "जारी रखने के लिए केस फ़िंगरप्रिंट बनाएँ।",
    "No files remain. Select files to verify the case.": "कोई फ़ाइल शेष नहीं है। केस सत्यापित करने के लिए फ़ाइलें चुनें।",
    "Select files to verify the case.": "केस सत्यापित करने के लिए फ़ाइलें चुनें।",
    "Please select evidence files first.": "पहले साक्ष्य फ़ाइलें चुनें।",
    "Case fingerprint generated for": "केस फ़िंगरप्रिंट बनाया गया:",
    "Individual hashes are included in the case manifest.": "अलग-अलग हैश केस मेनिफ़ेस्ट में शामिल हैं।",
    "The file selection changed while hashing. Generate the case fingerprint again.": "हैश बनाते समय फ़ाइल चयन बदल गया। केस फ़िंगरप्रिंट फिर से बनाएँ।",
    "Confirm the case transaction in MetaMask.": "MetaMask में केस लेनदेन की पुष्टि करें।",
    "Transaction submitted. Waiting for confirmation…": "लेनदेन भेज दिया गया। पुष्टि की प्रतीक्षा है…",
    "Case successfully sealed on Ethereum Sepolia.": "केस Ethereum Sepolia पर सफलतापूर्वक सील किया गया।",
    "This legacy QR certificate verifies one file at a time.": "यह पुराना QR प्रमाणपत्र एक बार में एक फ़ाइल सत्यापित करता है।",
    "Fingerprint is not registered on Sepolia.": "फ़िंगरप्रिंट Sepolia पर पंजीकृत नहीं है।",
    "The uploaded file differs from the QR fingerprint.": "अपलोड की गई फ़ाइल QR फ़िंगरप्रिंट से अलग है।",
    "No corresponding fingerprint was found on Sepolia.": "Sepolia पर संबंधित फ़िंगरप्रिंट नहीं मिला।",
    "The uploaded file matches the legacy QR fingerprint recorded on Sepolia.": "अपलोड की गई फ़ाइल Sepolia पर दर्ज पुराने QR फ़िंगरप्रिंट से मेल खाती है।",
    "File fingerprint is recorded on the Sepolia blockchain.": "फ़ाइल फ़िंगरप्रिंट Sepolia ब्लॉकचेन पर दर्ज है।",
    "Every expected file matches and the reconstructed case fingerprint is confirmed on-chain.": "सभी अपेक्षित फ़ाइलें मेल खाती हैं और पुनर्निर्मित केस फ़िंगरप्रिंट ऑन-चेन पुष्ट है।",
    "The complete case did not match. Review file statuses and the blockchain result.": "पूरा केस मेल नहीं खाता। फ़ाइल स्थितियों और ब्लॉकचेन परिणाम की समीक्षा करें।",
    "Select the case evidence files.": "केस की साक्ष्य फ़ाइलें चुनें।",
    "Import the JSON case manifest from the certificate to compare each expected file.": "हर अपेक्षित फ़ाइल की तुलना के लिए प्रमाणपत्र से JSON केस मेनिफ़ेस्ट आयात करें।",
    "Could not verify the case. Check the network and try again.": "केस सत्यापित नहीं हो सका। नेटवर्क जाँचें और फिर प्रयास करें।",
    "Verify case": "केस सत्यापित करें",
    "Hashing files…": "फ़ाइलों का हैश बनाया जा रहा है…",
    "Verifying case…": "केस सत्यापित किया जा रहा है…",
    "Copied!": "कॉपी हो गया!",
    "View transaction on Etherscan": "Etherscan पर लेनदेन देखें",
    "Certificate data or the PDF/QR library is unavailable.": "प्रमाणपत्र डेटा या PDF/QR लाइब्रेरी उपलब्ध नहीं है।",
    "Complete verification and ensure the PDF library is available.": "सत्यापन पूरा करें और सुनिश्चित करें कि PDF लाइब्रेरी उपलब्ध है।",
    "MetaMask is not installed.": "MetaMask इंस्टॉल नहीं है।",
    "Switch MetaMask to Ethereum Sepolia before sealing.": "सील करने से पहले MetaMask को Ethereum Sepolia पर स्विच करें।",
    "This case fingerprint is already registered on Sepolia.": "यह केस फ़िंगरप्रिंट Sepolia पर पहले से पंजीकृत है।",
    "The MetaMask network changed. Switch back to Ethereum Sepolia and try again.": "MetaMask नेटवर्क बदल गया। Ethereum Sepolia पर वापस जाएँ और फिर प्रयास करें।",
    "The blockchain transaction failed.": "ब्लॉकचेन लेनदेन विफल हुआ।",
    "The transaction was confirmed, but its timestamp could not be loaded.": "लेनदेन की पुष्टि हुई, लेकिन समय-मुद्रा लोड नहीं हो सकी।",
    "Malformed or unsupported case manifest.": "केस मेनिफ़ेस्ट का प्रारूप अमान्य या असमर्थित है।",
    "Malformed file entry in case manifest.": "केस मेनिफ़ेस्ट में फ़ाइल प्रविष्टि का प्रारूप अमान्य है।",
    "Manifest entries do not produce the declared case fingerprint.": "मेनिफ़ेस्ट प्रविष्टियों से घोषित केस फ़िंगरप्रिंट नहीं बनता।",
    "Manifest bundle fingerprint does not match the QR link.": "मेनिफ़ेस्ट बंडल फ़िंगरप्रिंट QR लिंक से मेल नहीं खाता।",
    "The selected files changed during verification. Run verification again.": "सत्यापन के दौरान चुनी गई फ़ाइलें बदल गईं। फिर से सत्यापन करें।",
    "This legacy QR certificate verifies one file at a time.": "यह पुराना QR प्रमाणपत्र एक बार में एक फ़ाइल सत्यापित करता है।",
    "For a single fingerprint lookup, select exactly one file or load a case manifest.": "एकल फ़िंगरप्रिंट खोज के लिए ठीक एक फ़ाइल चुनें या केस मेनिफ़ेस्ट लोड करें।",
    "Transaction was rejected in MetaMask.": "MetaMask में लेनदेन अस्वीकार किया गया।",
    "The connected wallet does not have enough Sepolia test ETH to pay transaction fees.": "जुड़े वॉलेट में लेनदेन शुल्क के लिए पर्याप्त Sepolia टेस्ट ETH नहीं है।",
    "Confirm the case transaction in MetaMask.": "MetaMask में केस लेनदेन की पुष्टि करें।",
    "Transaction submitted. Waiting for confirmation…": "लेनदेन भेज दिया गया। पुष्टि की प्रतीक्षा है…",
    "The file selection changed while hashing. Generate the case fingerprint again.": "हैश बनाते समय फ़ाइल चयन बदल गया। केस फ़िंगरप्रिंट फिर से बनाएँ।",
    "The case selection changed. Generate its fingerprint again before sealing.": "केस चयन बदल गया। सील करने से पहले उसका फ़िंगरप्रिंट फिर से बनाएँ।",
    "The case selection changed during confirmation. Check the transaction on Etherscan before continuing.": "पुष्टि के दौरान केस चयन बदल गया। आगे बढ़ने से पहले Etherscan पर लेनदेन जाँचें।",
    "Unable to create the QR verification image.": "QR सत्यापन छवि नहीं बनाई जा सकी।",
    "The complete case did not match. Review file statuses and the blockchain result.": "पूरा केस मेल नहीं खाता। फ़ाइल स्थितियों और ब्लॉकचेन परिणाम की समीक्षा करें।",
    "Every expected file matches and the reconstructed case fingerprint is confirmed on-chain.": "सभी अपेक्षित फ़ाइलें मेल खाती हैं और पुनर्निर्मित केस फ़िंगरप्रिंट ऑन-चेन पुष्ट है।",
    "File fingerprint is recorded on the Sepolia blockchain.": "फ़ाइल फ़िंगरप्रिंट Sepolia ब्लॉकचेन पर दर्ज है।",
    "The uploaded file matches the legacy QR fingerprint recorded on Sepolia.": "अपलोड की गई फ़ाइल Sepolia पर दर्ज पुराने QR फ़िंगरप्रिंट से मेल खाती है।",
    "Fingerprint is not registered on Sepolia.": "फ़िंगरप्रिंट Sepolia पर पंजीकृत नहीं है।",
    "The uploaded file differs from the QR fingerprint.": "अपलोड की गई फ़ाइल QR फ़िंगरप्रिंट से अलग है।",
    "Could not verify the case. Check the network and try again.": "केस सत्यापित नहीं हो सका। नेटवर्क जाँचें और फिर प्रयास करें।"
};
let currentLanguage = sessionStorage.getItem("prooflock-language") === "hi" ? "hi" : "en";
const originalTextNodes = new WeakMap();
let lastStatus = null;
function translateUI(value) {
    const inverse = Object.fromEntries(Object.entries(UI_TRANSLATIONS).map(([en, hi]) => [hi, en]));
    if (currentLanguage !== "hi") return inverse[value] || value;
    if (value.includes("\n")) return value.split("\n").map(line => translateUI(line)).join("\n");
    if (UI_TRANSLATIONS[value]) return UI_TRANSLATIONS[value];
    const patterns = [
        [/^(\d+) file(s)? selected$/, (_, n) => `${n} फ़ाइलें चुनी गईं`],
        [/^(\d+) evidence files selected\. Generate the case fingerprint to continue\.$/, (_, n) => `${n} साक्ष्य फ़ाइलें चुनी गईं। जारी रखने के लिए केस फ़िंगरप्रिंट बनाएँ।`],
        [/^(\d+) file\(s\) remain\. Click Verify case to check this selection\.$/, (_, n) => `${n} फ़ाइलें शेष हैं। इस चयन की जाँच के लिए केस सत्यापित करें पर क्लिक करें।`],
        [/^(\d+) expected files are ready for case verification\.$/, (_, n) => `${n} अपेक्षित फ़ाइलें केस सत्यापन के लिए तैयार हैं।`],
        [/^(\d+) file\(s\) ready\. Click Verify case\.$/, (_, n) => `${n} फ़ाइलें तैयार हैं। केस सत्यापित करें पर क्लिक करें।`],
        [/^Unable to hash files: (.+)$/, (_, error) => `फ़ाइलों का हैश नहीं बन सका: ${translateUI(error)}`],
        [/^MISSING · (.+)$/, (_, name) => `अनुपलब्ध · ${name}`],
        [/^MODIFIED · (.+)$/, (_, name) => `संशोधित · ${name}`],
        [/^UNEXPECTED · (.+)$/, (_, name) => `अप्रत्याशित · ${name}`],
        [/^MATCH · (.+)$/, (_, names) => `मेल · ${names}`],
        [/^Individual SHA-256: (.+)$/, (_, hash) => `अलग SHA-256: ${hash}`],
        [/^Expected SHA-256: (.+)$/, (_, hash) => `अपेक्षित SHA-256: ${hash}`],
        [/^Uploaded SHA-256: (.+)$/, (_, hash) => `अपलोड किया गया SHA-256: ${hash}`],
        [/^Reconstructed bundle: (.+)$/, (_, hash) => `पुनर्निर्मित बंडल: ${hash}`],
        [/^Expected bundle: (.+)$/, (_, hash) => `अपेक्षित बंडल: ${hash}`],
        [/^On-chain record: (FOUND|NOT FOUND)(.*)$/, (_, state, tail) => `ऑन-चेन रिकॉर्ड: ${translateUI(state)}${tail}`],
        [/^Recorded by: (.+)$/, (_, address) => `दर्जकर्ता: ${address}`],
        [/^Timestamp: (.+)$/, (_, stamp) => `समय-मुद्रा: ${stamp}`],
        [/^File: (.+)$/, (_, name) => `फ़ाइल: ${name}`],
        [/^Hashing file (\d+) of (\d+): (.+)$/, (_, a, b, name) => `फ़ाइल का हैश बनाया जा रहा है ${a}/${b}: ${name}`],
        [/^Looking up the (.+) on Sepolia\.$/, (_, what) => `Sepolia पर ${what} खोजा जा रहा है।`],
        [/^Unable to seal case: (.+)$/, (_, error) => `केस सील नहीं हो सका: ${translateUI(error)}`],
        [/^Case fingerprint generated for (\d+) files\. Individual hashes are included in the case manifest\.$/, (_, n) => `${n} फ़ाइलों के लिए केस फ़िंगरप्रिंट बनाया गया। अलग-अलग हैश केस मेनिफ़ेस्ट में शामिल हैं।`],
        [/^(\d+) evidence files selected\. Generate the case fingerprint to continue\.$/, (_, n) => `${n} साक्ष्य फ़ाइलें चुनी गईं। जारी रखने के लिए केस फ़िंगरप्रिंट बनाएँ।`],
        [/^Unable to generate the case certificate: (.+)$/, (_, error) => `केस प्रमाणपत्र नहीं बन सका: ${translateUI(error)}`]
    ];
    for (const [pattern, replacement] of patterns) {
        const match = value.match(pattern);
        if (match) return typeof replacement === "function" ? replacement(...match) : replacement;
    }
    return value;
}
function applyLanguage() {
    document.documentElement.lang = currentLanguage;
    document.title = translateUI(document.title);
    const inverse = Object.fromEntries(Object.entries(UI_TRANSLATIONS).map(([en, hi]) => [hi, en]));
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
        const node = walker.currentNode;
        if (!originalTextNodes.has(node)) originalTextNodes.set(node, inverse[node.nodeValue.trim()] || node.nodeValue);
        const original = originalTextNodes.get(node);
        const leading = original.match(/^\s*/)[0];
        const trailing = original.match(/\s*$/)[0];
        // HTML source indentation creates internal newlines in text nodes; normalize
        // those for dictionary lookup so wrapped paragraphs match their phrase keys.
        const core = original.trim().replace(/\s+/g, " ");
        node.nodeValue = leading + translateUI(core) + trailing;
    }
    document.querySelectorAll("[placeholder]").forEach(element => {
        if (!element.dataset.placeholderEnglish) element.dataset.placeholderEnglish = element.placeholder;
        element.placeholder = translateUI(element.dataset.placeholderEnglish);
    });
    document.querySelectorAll("[aria-label]").forEach(element => {
        if (!element.dataset.ariaEnglish) element.dataset.ariaEnglish = element.getAttribute("aria-label");
        element.setAttribute("aria-label", translateUI(element.dataset.ariaEnglish));
    });
    const selector = $("languageSelect");
    if (selector) selector.value = currentLanguage;
    if (lastStatus) {
        const result = $("verificationResult");
        if (result) {
            $("resultTitle").textContent = translateUI(lastStatus.title);
            $("resultMessage").textContent = translateUI(lastStatus.message);
            $("resultDetails").textContent = translateUI(lastStatus.details);
        } else {
            const paragraph = $("sealStatus")?.querySelector("p");
            if (paragraph?.firstChild) paragraph.firstChild.nodeValue = translateUI(lastStatus.message);
            const transactionLink = paragraph?.querySelector("a");
            if (transactionLink) transactionLink.textContent = translateUI("View transaction on Etherscan");
        }
    }
}
function setLanguage(language) {
    currentLanguage = language === "hi" ? "hi" : "en";
    sessionStorage.setItem("prooflock-language", currentLanguage);
    applyLanguage();
    renderFiles();
    renderHistory();
}

function getCaseHistory() {
    try {
        const stored = localStorage.getItem(CASE_HISTORY_STORAGE_KEY);
        if (!stored) return [];
        const records = JSON.parse(stored);
        return Array.isArray(records) ? records.filter(record =>
            record && typeof record.caseReference === "string" &&
            typeof record.bundleFingerprint === "string" &&
            Array.isArray(record.files)
        ).map(record => ({
            caseReference: record.caseReference,
            bundleFingerprint: record.bundleFingerprint,
            fileCount: Number.isSafeInteger(record.fileCount) ? record.fileCount : record.files.length,
            files: record.files.filter(file => file && typeof file.fileName === "string" && typeof file.fileHash === "string")
                .map(file => ({ fileName: file.fileName, fileHash: file.fileHash })),
            sealedAt: typeof record.sealedAt === "string" ? record.sealedAt : "",
            timestamp: Number.isFinite(record.timestamp) ? record.timestamp : 0,
            transactionHash: typeof record.transactionHash === "string" ? record.transactionHash : "",
            walletAddress: typeof record.walletAddress === "string" ? record.walletAddress : "",
            network: typeof record.network === "string" ? record.network : "Ethereum Sepolia",
            chainId: Number.isSafeInteger(record.chainId) ? record.chainId : SEPOLIA_CHAIN_ID
        })) : [];
    } catch (error) {
        console.warn("Case History storage could not be read.", error);
        return null;
    }
}

function setHistoryStatus(message) {
    const status = $("historyStatus");
    if (status) status.textContent = translateUI(message);
}

function makeHistoryRecord(record) {
    return {
        caseReference: record.caseReference,
        bundleFingerprint: record.bundleHash,
        fileCount: record.files.length,
        files: record.files.map(file => ({ fileName: file.fileName, fileHash: file.fileHash })),
        sealedAt: new Date(record.timestamp * 1000).toISOString(),
        timestamp: record.timestamp,
        transactionHash: record.transactionHash,
        walletAddress: record.walletAddress,
        network: "Ethereum Sepolia",
        chainId: SEPOLIA_CHAIN_ID
    };
}

function saveCaseHistory(record) {
    const records = getCaseHistory();
    if (!records) return false;
    const historyRecord = makeHistoryRecord(record);
    const duplicate = records.some(item =>
        item.caseReference === historyRecord.caseReference ||
        (historyRecord.transactionHash && typeof item.transactionHash === "string" && item.transactionHash.toLowerCase() === historyRecord.transactionHash.toLowerCase())
    );
    if (!duplicate) records.unshift(historyRecord);
    try {
        localStorage.setItem(CASE_HISTORY_STORAGE_KEY, JSON.stringify(records));
    } catch (error) {
        console.warn("Case History could not be saved.", error);
        return false;
    }
    renderHistory();
    return true;
}

const REMOTE_CASE_PENDING_KEY = "prooflock-pending-remote-case-v1";
let remoteCsrfToken = "";
let pendingRemoteCaseData = null;
function keepPendingRemoteCase(payload) {
    pendingRemoteCaseData = payload;
    try { sessionStorage.setItem(REMOTE_CASE_PENDING_KEY, JSON.stringify(payload)); }
    catch (_) { /* The current page still retains the retry data in memory. */ }
    if ($("retryRemoteSaveButton")) $("retryRemoteSaveButton").hidden = false;
}
async function getRemoteCsrf() {
    const response = await fetch("/api/auth/csrf", { credentials: "same-origin" });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error || "Case History service is unavailable.");
    remoteCsrfToken = body.csrfToken;
}
async function saveRemoteVerification(caseId, verification) {
    await getRemoteCsrf();
    const response = await fetch(`/api/cases/${encodeURIComponent(caseId)}/verifications`, {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": remoteCsrfToken },
        body: JSON.stringify({
            overallResult: verification.result,
            bundleFingerprintChecked: verification.bundleHash,
            blockchainVerificationStatus: verification.fingerprintExists,
            individualEvidenceResults: verification.rows
        })
    });
    if (!response.ok) throw new Error("save failed");
}
async function sendRemoteCase(payload) {
    if (!remoteCsrfToken) await getRemoteCsrf();
    const response = await fetch("/api/cases", {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": remoteCsrfToken },
        body: JSON.stringify(payload)
    });
    const body = await response.json();
    if (!response.ok) throw Object.assign(new Error(body.error || "Case History save failed."), { status: response.status });
    sessionStorage.removeItem(REMOTE_CASE_PENDING_KEY);
    pendingRemoteCaseData = null;
    if ($("retryRemoteSaveButton")) $("retryRemoteSaveButton").hidden = true;
    return body;
}
function remoteCasePayload(record) {
    return {
        manifest: {
            format: record.format, version: record.version, caseReference: record.caseReference,
            bundleHash: record.bundleHash,
            files: record.files.map(file => ({ fileName: file.fileName, fileSize: file.fileSize, fileHash: file.fileHash }))
        },
        transactionHash: record.transactionHash,
        walletAddress: record.walletAddress,
        timestamp: record.timestamp,
        network: record.network || "Ethereum Sepolia",
        chainId: record.chainId || SEPOLIA_CHAIN_ID,
        contextNote: $("contextNote")?.value.trim() || "",
        platform: evidencePlatform?.value === "Other"
            ? $("customPlatform")?.value.trim() || "Other"
            : evidencePlatform?.value || "",
        incidentDate: $("incidentDate")?.value || ""
    };
}
async function saveRemoteCaseAfterSeal(record) {
    const payload = remoteCasePayload(record);
    try {
        const meResponse = await fetch("/api/auth/me", { credentials: "same-origin" });
        if (!meResponse.ok) throw new Error("Case History service is unavailable.");
        const me = await meResponse.json();
        if (!me.authenticated) {
            keepPendingRemoteCase(payload);
            setHistoryStatus("Case sealed successfully. Sign in to save it to your private account; no new transaction will be sent.");
            return;
        }
        await sendRemoteCase(payload);
        setHistoryStatus("Case sealed and saved to your private Case History.");
    } catch (error) {
        keepPendingRemoteCase(payload);
        setHistoryStatus(`Case sealed successfully, but account history could not be saved (${error.message}). Retry from this browser session; no new transaction will be sent.`);
    }
}
async function retryPendingRemoteCase() {
    let payload = pendingRemoteCaseData;
    try { payload ||= JSON.parse(sessionStorage.getItem(REMOTE_CASE_PENDING_KEY) || "null"); }
    catch (_) { sessionStorage.removeItem(REMOTE_CASE_PENDING_KEY); return; }
    if (!payload) return;
    try {
        const response = await fetch("/api/auth/me", { credentials: "same-origin" });
        if (!response.ok || !(await response.json()).authenticated) return;
        await sendRemoteCase(payload);
        setHistoryStatus("Previously sealed case saved to your private Case History. No blockchain transaction was sent.");
    } catch (_) {
        setHistoryStatus("A previously sealed case is waiting to be saved. Sign in or retry when Case History is available; no transaction will be sent.");
    }
}
if ($("retryRemoteSaveButton")) {
    $("retryRemoteSaveButton").addEventListener("click", retryPendingRemoteCase);
}

function appendHistoryField(container, labelText, value) {
    const row = document.createElement("p");
    row.className = "history-field";
    const label = document.createElement("strong");
    label.textContent = `${translateUI(labelText)}: `;
    const content = document.createElement("span");
    content.textContent = String(value ?? "");
    row.append(label, content);
    container.append(row);
}

function renderHistory() {
    const list = $("caseHistoryList");
    if (!list) return;
    const empty = $("historyEmpty");
    const records = getCaseHistory();
    list.replaceChildren();
    if (!records) {
        if (empty) empty.hidden = true;
        setHistoryStatus("Browser history storage is unavailable or full.");
        return;
    }
    setHistoryStatus("");
    if (empty) empty.hidden = records.length > 0;

    records.forEach(record => {
        const card = document.createElement("article");
        card.className = "history-card";
        const heading = document.createElement("h3");
        heading.textContent = record.caseReference;
        card.append(heading);

        const date = record.sealedAt ? new Date(record.sealedAt) : new Date(Number(record.timestamp || 0) * 1000);
        appendHistoryField(card, "Sealed date", Number.isNaN(date.getTime()) ? "" : date.toLocaleString(currentLanguage === "hi" ? "hi-IN" : "en-IN"));
        appendHistoryField(card, "File count", record.fileCount ?? record.files.length);
        appendHistoryField(card, "Bundle fingerprint", record.bundleFingerprint);
        appendHistoryField(card, "Transaction hash", record.transactionHash);
        appendHistoryField(card, "Wallet address", record.walletAddress);
        appendHistoryField(card, "Network", record.network || "Ethereum Sepolia");

        const actions = document.createElement("div");
        actions.className = "history-card-actions";
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        summary.textContent = translateUI("View case details");
        details.append(summary);
        const files = document.createElement("ul");
        files.className = "history-file-list";
        record.files.forEach(file => {
            const item = document.createElement("li");
            const name = document.createElement("strong");
            name.textContent = file.fileName;
            const hash = document.createElement("code");
            hash.textContent = file.fileHash;
            item.append(name, hash);
            files.append(item);
        });
        details.append(files);
        card.append(details);

        const copyButton = document.createElement("button");
        copyButton.type = "button";
        copyButton.className = "copy";
        copyButton.textContent = translateUI("Copy fingerprint");
        copyButton.addEventListener("click", () => copyHistoryFingerprint(record.bundleFingerprint));
        actions.append(copyButton);

        if (/^0x[\da-f]{64}$/i.test(record.transactionHash || "")) {
            const transactionLink = document.createElement("a");
            transactionLink.className = "copy history-link";
            transactionLink.href = `https://sepolia.etherscan.io/tx/${record.transactionHash}`;
            transactionLink.target = "_blank";
            transactionLink.rel = "noopener noreferrer";
            transactionLink.textContent = translateUI("Open transaction on Sepolia Etherscan");
            actions.append(transactionLink);
        }

        const deleteButton = document.createElement("button");
        deleteButton.type = "button";
        deleteButton.className = "copy danger-text";
        deleteButton.textContent = translateUI("Delete");
        deleteButton.addEventListener("click", () => deleteHistoryRecord(record.caseReference));
        actions.append(deleteButton);
        card.append(actions);
        list.append(card);
    });
}

async function copyHistoryFingerprint(fingerprint) {
    try {
        if (navigator.clipboard?.writeText) {
            await navigator.clipboard.writeText(fingerprint);
        } else {
            const input = document.createElement("textarea");
            input.value = fingerprint;
            input.setAttribute("readonly", "");
            input.style.position = "fixed";
            input.style.opacity = "0";
            document.body.append(input);
            input.select();
            const copied = document.execCommand("copy");
            input.remove();
            if (!copied) throw new Error("Clipboard unavailable");
        }
        setHistoryStatus("Fingerprint copied.");
    } catch (error) {
        setHistoryStatus("Could not copy the fingerprint. Copy it manually.");
    }
}

function deleteHistoryRecord(caseReference) {
    const records = getCaseHistory();
    if (!records) return setHistoryStatus("History could not be deleted from this browser.");
    try {
        localStorage.setItem(CASE_HISTORY_STORAGE_KEY, JSON.stringify(records.filter(record => record.caseReference !== caseReference)));
        renderHistory();
        setHistoryStatus("History record deleted from this browser.");
    } catch (error) {
        setHistoryStatus("History could not be deleted from this browser.");
    }
}

function clearCaseHistory() {
    const records = getCaseHistory();
    if (!records) return setHistoryStatus("History could not be deleted from this browser.");
    if (!records.length) return setHistoryStatus("No sealed cases are saved in this browser yet.");
    if (!window.confirm(translateUI("Clear all local case history? This will not change blockchain records."))) return;
    try {
        localStorage.removeItem(CASE_HISTORY_STORAGE_KEY);
        renderHistory();
        setHistoryStatus("All local case history was cleared. Blockchain records were not changed.");
    } catch (error) {
        setHistoryStatus("History could not be deleted from this browser.");
    }
}

function exportCaseHistory() {
    const records = getCaseHistory();
    if (!records) return setHistoryStatus("History could not be exported.");
    const exportData = {
        format: "prooflock-case-history",
        version: 1,
        exportedAt: new Date().toISOString(),
        cases: records
    };
    try {
        const blob = new Blob([JSON.stringify(exportData, null, 2)], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = "ProofLock_Case_History.json";
        link.click();
        URL.revokeObjectURL(url);
        setHistoryStatus(records.length ? "History exported." : "History is empty. An empty history file was exported.");
    } catch (error) {
        setHistoryStatus("History could not be exported.");
    }
}

if ($("exportHistoryButton")) $("exportHistoryButton").addEventListener("click", exportCaseHistory);
if ($("clearHistoryButton")) $("clearHistoryButton").addEventListener("click", clearCaseHistory);
window.addEventListener("storage", event => {
    if (event.key === CASE_HISTORY_STORAGE_KEY || event.key === null) renderHistory();
});
if ($("languageSelect")) {
    $("languageSelect").addEventListener("change", event => setLanguage(event.target.value));
    applyLanguage();
}

function clearVerifierReport() {
    completedVerification = null;
    const reportButton = $("downloadVerifierReportButton");
    if (reportButton) reportButton.hidden = true;
}

function syncFileInput(files) {
    if (!fileInput || typeof DataTransfer === "undefined") return;
    try {
        const transfer = new DataTransfer();
        Array.from(files || []).forEach(file => transfer.items.add(file));
        fileInput.files = transfer.files;
    } catch (error) {
        // selectedFiles remains authoritative if the browser disallows FileList updates.
        console.warn("Could not synchronize the file picker with the current selection.", error);
    }
}

function syncVerificationFiles(files) {
    selectedFiles = Array.from(files || []);
    selectionRevision += 1;

    // Keep the native picker in sync for display and browser affordances; verification
    // itself always reads selectedFiles so removal cannot leave hidden stale inputs.
    if ($("verifyButton")) syncFileInput(selectedFiles);

    renderFiles();
}

function readContract() {
    const provider = new ethers.JsonRpcProvider(SEPOLIA_RPC);
    return new ethers.Contract(CONTRACT_ADDRESS, CONTRACT_ABI, provider);
}

async function calculateSHA256(file) {
    const fileBytes = await file.arrayBuffer();
    const digest = await crypto.subtle.digest("SHA-256", fileBytes);
    const hexadecimal = Array.from(
        new Uint8Array(digest),
        byte => byte.toString(16).padStart(2, "0")
    ).join("");
    return `0x${hexadecimal}`;
}

// Bundle v1 hashes a stable JSON object containing the version and sorted hashes.
// Sorting retains duplicate hashes and makes selection order irrelevant.
async function calculateBundleSHA256(entries) {
    const hashes = entries.map(entry => entry.fileHash.toLowerCase()).sort();
    const encoded = new TextEncoder().encode(JSON.stringify({ version: 1, hashes }));
    const digest = await crypto.subtle.digest("SHA-256", encoded);
    const hexadecimal = Array.from(
        new Uint8Array(digest),
        byte => byte.toString(16).padStart(2, "0")
    ).join("");
    return `0x${hexadecimal}`;
}

function createCaseReference() {
    if (typeof crypto.randomUUID === "function") {
        return `PL-${crypto.randomUUID()}`;
    }

    const bytes = crypto.getRandomValues(new Uint8Array(16));
    const suffix = Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
    return `PL-${suffix}`;
}

function setStatus(type, title, message, details = "") {
    lastStatus = { type, title, message, details };
    const box = $("verificationResult") || $("sealStatus");
    if (!box) return;
    if ($("verificationResult")) {
        box.className = `result ${type}`;
        $("resultTitle").textContent = translateUI(title);
        $("resultMessage").textContent = translateUI(message);
        $("resultDetails").textContent = translateUI(details);
    } else {
        box.className = `status ${type}`;
        box.replaceChildren();
        const icon = document.createElement("span");
        icon.textContent = type === "success" ? "✓" : type === "error" ? "!" : "…";
        const text = document.createElement("p");
        text.textContent = translateUI(message);
        box.append(icon, text);
    }
}

function renderFiles() {
    if (!selectedFile) return;
    selectedFile.replaceChildren();

    const summary = document.createElement("strong");
    summary.textContent = translateUI(`${selectedFiles.length} file${selectedFiles.length === 1 ? "" : "s"} selected`);
    selectedFile.append(summary);

    const list = document.createElement("ul");
    list.className = "file-list";
    selectedFiles.forEach((file, index) => {
        const item = document.createElement("li");
        const details = document.createElement("span");
        const label = document.createElement("span");
        label.textContent = `${file.name} · ${formatBytes(file.size)}`;
        details.append(label);

        const entry = isSealingPage && manifest && manifest.files[index];
        if (entry) {
            const fingerprint = document.createElement("small");
            fingerprint.className = "file-fingerprint";
            fingerprint.textContent = translateUI(`Individual SHA-256: ${entry.fileHash}`);
            details.append(document.createElement("br"), fingerprint);
        }

        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "copy remove-file";
        remove.textContent = translateUI("Remove");
        remove.disabled = sealingInProgress || verificationInProgress;
        remove.setAttribute("aria-label", `${translateUI("Remove")} ${file.name}`);
        remove.addEventListener("click", event => {
            event.preventDefault();
            removeSelectedFile(index);
        });
        item.append(details, remove);
        list.append(item);
    });
    selectedFile.append(list);

    if (selectedFiles.length) {
        const clearButton = document.createElement("button");
        clearButton.type = "button";
        clearButton.className = "copy clear-files";
        clearButton.textContent = "Clear all files";
        clearButton.textContent = translateUI(clearButton.textContent);
        clearButton.disabled = sealingInProgress || verificationInProgress;
        clearButton.addEventListener("click", clearSelectedFiles);
        selectedFile.append(clearButton);
    }
}

function updateSelectionState() {
    selectionRevision += 1;

    if (isSealingPage) {
        manifest = null;
        sealedRecord = null;
        syncFileInput(selectedFiles);
        $("hash").textContent = translateUI("Your case bundle fingerprint will appear here.");
        $("hash").classList.add("empty-hash");
        $("sealButton").disabled = true;
        $("certificateSection").hidden = true;
        setStatus("info", "", selectedFiles.length
            ? `${selectedFiles.length} evidence files selected. Generate the case fingerprint to continue.`
            : "Select one or more files to begin.");
    } else {
        clearVerifierReport();
        syncVerificationFiles(selectedFiles);
        setStatus("pending", "Selection changed", selectedFiles.length
            ? `${selectedFiles.length} file(s) remain. Click Verify case to check this selection.`
            : "No files remain. Select files to verify the case.");
    }

    renderFiles();
}

function removeSelectedFile(index) {
    if (index < 0 || index >= selectedFiles.length) return;
    selectedFiles.splice(index, 1);
    updateSelectionState();
}

function clearSelectedFiles() {
    if (!selectedFiles.length) return;
    selectedFiles = [];
    updateSelectionState();
}

function formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    const units = ["KB", "MB", "GB", "TB"];
    let value = bytes / 1024;
    let unit = 0;
    while (value >= 1024 && unit < units.length - 1) {
        value /= 1024;
        unit++;
    }
    return `${value.toFixed(2)} ${units[unit]}`;
}

function selectFiles(files, append = false) {
    const incoming = Array.from(files || []);
    selectedFiles = append ? [...selectedFiles, ...incoming] : incoming;
    updateSelectionState();
}

if (fileInput) {
    if (!$("verifyButton")) {
        fileInput.addEventListener("change", () => selectFiles(fileInput.files, true));
    }
    if (uploadZone) {
        for (const eventName of ["dragover", "drop"]) {
            uploadZone.addEventListener(eventName, event => event.preventDefault());
        }
        uploadZone.addEventListener("dragover", () => uploadZone.classList.add("dragging"));
        uploadZone.addEventListener("dragleave", () => uploadZone.classList.remove("dragging"));
        uploadZone.addEventListener("drop", event => {
            uploadZone.classList.remove("dragging");
            if (sealingInProgress || verificationInProgress) return;
            try {
                fileInput.files = event.dataTransfer.files;
            } catch (error) {
                console.warn("Could not synchronize dropped files with the picker.", error);
            }
            if ($("verifyButton")) {
                syncVerificationFiles([...selectedFiles, ...Array.from(event.dataTransfer.files)]);
                setStatus("pending", "Files selected", `${selectedFiles.length} file(s) ready. Click Verify case.`);
            } else {
                selectFiles(event.dataTransfer.files, true);
            }
        });
    }
}

const hashButton = $("hashButton");
if (hashButton) {
    hashButton.addEventListener("click", async () => {
        if (!selectedFiles.length) {
            setStatus("error", "", "Please select evidence files first.");
            return;
        }

        hashButton.disabled = true;
        hashButton.textContent = translateUI("Hashing files…");

        try {
            const revisionAtStart = selectionRevision;
            const filesToHash = [...selectedFiles];
            const entries = [];

            for (let index = 0; index < filesToHash.length; index++) {
                const file = filesToHash[index];
                setStatus(
                    "pending",
                    "",
                    `Hashing file ${index + 1} of ${filesToHash.length}: ${file.name}`
                );
                const fileHash = await calculateSHA256(file);
                entries.push({
                    fileName: file.name,
                    fileSize: file.size,
                    fileHash
                });

                if (revisionAtStart !== selectionRevision) {
                    throw new Error(
                        "The file selection changed while hashing. Generate the case fingerprint again."
                    );
                }
            }

            const bundleHash = await calculateBundleSHA256(entries);
            if (revisionAtStart !== selectionRevision) {
                throw new Error(
                    "The file selection changed while hashing. Generate the case fingerprint again."
                );
            }

            manifest = {
                format: "prooflock-case",
                version: 2,
                caseReference: createCaseReference(),
                algorithm: {
                    id: "sha256-json-sorted-hashes-v1",
                    hash: "SHA-256",
                    serialization: BUNDLE_SERIALIZATION
                },
                bundleHash,
                files: entries
            };
            renderFiles();
            $("hash").textContent = bundleHash;
            $("hash").classList.remove("empty-hash");
            $("sealButton").disabled = false;
            setStatus(
                "success",
                "",
                `Case fingerprint generated for ${entries.length} files. ` +
                    "Individual hashes are included in the case manifest."
            );
        } catch (error) {
            console.error(error);
            setStatus("error", "", `Unable to hash files: ${error.message}`);
        } finally {
            hashButton.disabled = false;
            hashButton.textContent = translateUI("Generate fingerprint");
        }
    });
}

const copyButton = $("copyHashButton");
if (copyButton) copyButton.addEventListener("click", async () => {
    if (!manifest) return;
    await navigator.clipboard.writeText(manifest.bundleHash);
    copyButton.textContent = translateUI("Copied!");
    setTimeout(() => { copyButton.textContent = translateUI("Copy"); }, 1500);
});

const sealButton = $("sealButton");
const evidencePlatform = $("evidencePlatform");
const customPlatformField = $("customPlatform")?.closest(".custom-platform-field");
if (evidencePlatform && customPlatformField) {
    evidencePlatform.addEventListener("change", () => {
        customPlatformField.hidden = evidencePlatform.value !== "Other";
    });
}

window.addEventListener("pagehide", () => {
    if ($("contextNote")) $("contextNote").value = "";
    if (evidencePlatform) evidencePlatform.value = "";
    if ($("customPlatform")) $("customPlatform").value = "";
    if ($("incidentDate")) $("incidentDate").value = "";
    if (customPlatformField) customPlatformField.hidden = true;
});

if (sealButton) sealButton.addEventListener("click", async () => {
    if (!manifest) return setStatus("error", "", "Generate the case fingerprint first.");
    const manifestAtStart = manifest;
    const revisionAtStart = selectionRevision;
    sealingInProgress = true;
    sealButton.disabled = true;
    fileInput.disabled = true;
    hashButton.disabled = true;
    renderFiles();
    try {
        if (!window.ethereum) throw new Error("MetaMask is not installed.");
        const initialChainId = BigInt(await ethereum.request({ method: "eth_chainId" }));
        if (initialChainId !== BigInt(SEPOLIA_CHAIN_ID)) {
            throw new Error("Switch MetaMask to Ethereum Sepolia before sealing.");
        }
        const provider = new ethers.BrowserProvider(window.ethereum, "any");
        const signer = await provider.getSigner();
        const contract = new ethers.Contract(CONTRACT_ADDRESS, CONTRACT_ABI, signer);

        if (revisionAtStart !== selectionRevision || manifest !== manifestAtStart) {
            throw new Error("The case selection changed. Generate its fingerprint again before sealing.");
        }

        const existingRecord = await contract.verify(manifestAtStart.bundleHash);
        if (existingRecord[0]) {
            throw new Error("This case fingerprint is already registered on Sepolia.");
        }

        const currentChainId = BigInt(await ethereum.request({ method: "eth_chainId" }));
        if (currentChainId !== BigInt(SEPOLIA_CHAIN_ID)) {
            throw new Error("The MetaMask network changed. Switch back to Ethereum Sepolia and try again.");
        }

        setStatus("pending", "", "Confirm the case transaction in MetaMask.");
        const tx = await contract.seal(manifestAtStart.bundleHash);
        setStatus("pending", "", "Transaction submitted. Waiting for confirmation…");
        const receipt = await tx.wait();
        if (!receipt || receipt.status !== 1) {
            throw new Error("The blockchain transaction failed.");
        }
        const block = await provider.getBlock(receipt.blockNumber);
        if (!block) throw new Error("The transaction was confirmed, but its timestamp could not be loaded.");
        if (revisionAtStart !== selectionRevision || manifest !== manifestAtStart) {
            throw new Error(
                "The case selection changed during confirmation. Check the transaction on Etherscan before continuing."
            );
        }
        sealedRecord = {
            ...manifestAtStart,
            transactionHash: tx.hash,
            walletAddress: await signer.getAddress(),
            timestamp: Number(block.timestamp)
        };
        const historySaved = saveCaseHistory(sealedRecord);
        setHistoryStatus(historySaved
            ? "Case history saved in this browser."
            : "History could not be saved in this browser. The case was still sealed successfully.");
        await saveRemoteCaseAfterSeal(sealedRecord);
        const status = $("sealStatus");
        setStatus("success", "", "Case successfully sealed on Ethereum Sepolia.");
        const p = status.querySelector("p");
        const link = document.createElement("a");
        link.href = `https://sepolia.etherscan.io/tx/${tx.hash}`;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "View transaction on Etherscan";
        p.append(" ", link);
        $("certificateSection").hidden = false;
    } catch (error) {
        console.error(error);
        let message = error.message || "Unable to seal case.";
        if (error.code === "ACTION_REJECTED" || error.code === 4001) {
            message = "Transaction was rejected in MetaMask.";
        } else if (error.code === "INSUFFICIENT_FUNDS") {
            message = "The connected wallet does not have enough Sepolia test ETH to pay transaction fees.";
        }
        setStatus("error", "", message);
    } finally {
        sealingInProgress = false;
        fileInput.disabled = false;
        hashButton.disabled = false;
        sealButton.disabled = !manifest;
        renderFiles();
    }
});

function wrapPdfText(pdf, text, width) {
    return pdf.splitTextToSize(String(text), width);
}

function createPdfLayout(pdf) {
    let y = 48;

    function drawPageHeader(isFirstPage = false) {
        pdf.setFillColor(249, 247, 253);
        pdf.rect(0, 0, 210, 297, "F");
        pdf.setFillColor(39, 31, 57);
        pdf.rect(0, 0, 210, 38, "F");
        pdf.setTextColor(255, 255, 255);
        pdf.setFont("helvetica", "bold");
        pdf.setFontSize(20);
        pdf.text("PROOFLOCK", 18, 17);
        pdf.setFont("helvetica", "normal");
        pdf.setFontSize(8);
        pdf.setTextColor(213, 202, 235);
        pdf.text("DIGITAL EVIDENCE CASE CERTIFICATE", 18, 27);
        pdf.text("ETHEREUM SEPOLIA · CHAIN ID 11155111", 192, 27, { align: "right" });

        if (isFirstPage) {
            pdf.setTextColor(57, 43, 78);
            pdf.setFont("helvetica", "bold");
            pdf.setFontSize(15);
            pdf.text("Case successfully sealed", 18, 49);
            y = 57;
        } else {
            y = 47;
        }
    }

    function addPage() {
        pdf.addPage();
        drawPageHeader(false);
    }

    function ensureSpace(height) {
        if (y + height > 276) addPage();
    }

    function addText(text, options = {}) {
        const {
            bold = false,
            font = "helvetica",
            size = 8,
            color = [48, 42, 59],
            x = 18,
            width = 174,
            lineHeight = 4.2,
            gapAfter = 0
        } = options;
        const lines = wrapPdfText(pdf, text, width);
        pdf.setFont(font, bold ? "bold" : "normal");
        pdf.setFontSize(size);
        pdf.setTextColor(...color);

        for (const line of lines) {
            ensureSpace(lineHeight);
            pdf.text(line, x, y);
            y += lineHeight;
        }
        y += gapAfter;
    }

    function addField(label, value) {
        addText(label.toUpperCase(), {
            bold: true,
            size: 7.5,
            color: [125, 111, 151],
            lineHeight: 4,
            gapAfter: 1
        });
        addText(value, { size: 8, lineHeight: 4, gapAfter: 3 });
    }

    drawPageHeader(true);
    return {
        addField,
        addText,
        addPage,
        ensureSpace,
        getY: () => y,
        setY: value => { y = value; }
    };
}

async function generateCertificate() {
    if (!sealedRecord || !window.jspdf || !window.QRCode) {
        alert(translateUI("Certificate data or the PDF/QR library is unavailable."));
        return;
    }

    const { jsPDF } = window.jspdf;
    const pdf = new jsPDF({ unit: "mm", format: "a4" });
    const data = sealedRecord;
    const layout = createPdfLayout(pdf);

    layout.addField("Case reference", data.caseReference || data.transactionHash.slice(2, 18).toUpperCase());
    layout.addField("File count", String(data.files.length));
    layout.addField("Manifest format", `PROOFLOCK case manifest v${data.version}`);
    layout.addField("Bundle format", "PROOFLOCK bundle v1 · SHA-256");
    layout.addField("Combined case fingerprint", data.bundleHash);
    layout.addField("Transaction hash", data.transactionHash);
    layout.addField("Registered by wallet", data.walletAddress);
    layout.addField(
        "Blockchain confirmation timestamp",
        `${new Date(data.timestamp * 1000).toLocaleString("en-IN", { timeZone: "UTC" })} UTC`
    );

    const contextNote = $("contextNote")?.value.trim() || "";
    const platform = evidencePlatform?.value === "Other"
        ? $("customPlatform")?.value.trim() || "Other"
        : evidencePlatform?.value || "";
    const incidentDate = $("incidentDate")?.value || "";
    const contextFields = [
        ["Context note", contextNote],
        ["Platform", platform],
        ["Incident date", incidentDate]
    ].filter(([, value]) => value);

    if (contextFields.length) {
        layout.ensureSpace(24);
        layout.addText("EVIDENCE CONTEXT", {
            bold: true,
            size: 11,
            color: [57, 43, 78],
            lineHeight: 6,
            gapAfter: 2
        });
        contextFields.forEach(([label, value]) => layout.addField(label, value));
    }

    layout.addText("Evidence files", {
        bold: true,
        size: 11,
        color: [57, 43, 78],
        lineHeight: 6,
        gapAfter: 2
    });

    for (const [index, file] of data.files.entries()) {
        layout.ensureSpace(14);
        layout.addText(`${index + 1}. ${file.fileName} · ${formatBytes(file.fileSize)}`, {
            bold: true,
            size: 8,
            color: [57, 43, 78],
            lineHeight: 4
        });
        layout.addText(file.fileHash, {
            font: "courier",
            size: 7,
            color: [48, 42, 59],
            width: 174,
            lineHeight: 4,
            gapAfter: 4
        });
    }

    const qrBox = document.createElement("div");
    const qrUrl = `${VERIFY_URL}?bundle=${encodeURIComponent(data.bundleHash)}`;
    new QRCode(qrBox, { text: qrUrl, width: 220, height: 220, correctLevel: QRCode.CorrectLevel.M });
    const canvas = qrBox.querySelector("canvas");
    if (!canvas) throw new Error("Unable to create the QR verification image.");

    layout.ensureSpace(42);
    const qrY = layout.getY();
    pdf.addImage(canvas.toDataURL("image/png"), "PNG", 18, qrY, 30, 30);
    layout.setY(qrY + 2);
    layout.addText("SCAN TO VERIFY CASE", {
        bold: true,
        size: 10,
        color: [57, 43, 78],
        x: 55,
        width: 130,
        lineHeight: 5,
        gapAfter: 2
    });
    layout.addText(
        "Import the JSON case manifest along with this certificate to compare the expected individual files.",
        {
            size: 8,
            color: [112, 103, 125],
            x: 55,
            width: 130,
            lineHeight: 4
        }
    );
    layout.setY(Math.max(layout.getY(), qrY + 34) + 4);
    layout.addText("DISCLAIMER", {
        bold: true,
        size: 7.5,
        color: [125, 111, 151],
        lineHeight: 4,
        gapAfter: 1
    });
    layout.addText(DISCLAIMER, { size: 7.5, color: [112, 103, 125], lineHeight: 4 });

    const pageCount = pdf.getNumberOfPages();
    for (let page = 1; page <= pageCount; page++) {
        pdf.setPage(page);
        pdf.setDrawColor(222, 215, 235);
        pdf.line(18, 284, 192, 284);
        pdf.setTextColor(125, 111, 151);
        pdf.setFont("helvetica", "normal");
        pdf.setFontSize(7);
        pdf.text(`PROOFLOCK contract: ${CONTRACT_ADDRESS}`, 18, 289);
        pdf.text(`Page ${page} of ${pageCount}`, 192, 289, { align: "right" });
    }

    pdf.save(`ProofLock_Case_${data.transactionHash.slice(2, 14)}.pdf`);
}
if ($("certificateButton")) {
    $("certificateButton").addEventListener("click", () => {
        generateCertificate().catch(error => {
            console.error(error);
            alert(translateUI(`Unable to generate the case certificate: ${error.message}`));
        });
    });
}

function downloadCaseManifest() {
    if (!sealedRecord) return;
    const blob = new Blob([JSON.stringify(sealedRecord, null, 4)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `ProofLock_Case_Manifest_${sealedRecord.transactionHash.slice(2, 14)}.json`;
    link.click();
    URL.revokeObjectURL(url);
}
if ($("manifestButton")) $("manifestButton").addEventListener("click", downloadCaseManifest);

function validateManifest(value) {
    if (
        !value ||
        value.format !== "prooflock-case" ||
        value.version !== 2 ||
        typeof value.caseReference !== "string" ||
        !value.caseReference.trim() ||
        value.algorithm?.id !== "sha256-json-sorted-hashes-v1" ||
        value.algorithm?.hash !== "SHA-256" ||
        value.algorithm?.serialization !== BUNDLE_SERIALIZATION ||
        !Array.isArray(value.files) ||
        !value.files.length ||
        !/^0x[\da-f]{64}$/i.test(value.bundleHash)
    ) {
        throw new Error("Malformed or unsupported case manifest.");
    }

    for (const file of value.files) {
        if (
            typeof file.fileName !== "string" ||
            !file.fileName.length ||
            !Number.isSafeInteger(file.fileSize) ||
            file.fileSize < 0 ||
            !/^0x[\da-f]{64}$/i.test(file.fileHash)
        ) {
            throw new Error("Malformed file entry in case manifest.");
        }
    }

    return value;
}

const params = new URLSearchParams(location.search);
const expectedBundle = params.get("bundle") || params.get("hash");
const legacySingleHash = !params.has("bundle") && params.has("hash");
if ($("qrRecordCard") && expectedBundle) {
    $("qrRecordCard").hidden = false;
    $("expectedHash").textContent = expectedBundle;
}
// A QR scan performs a wallet-free, read-only lookup immediately. This confirms
// only whether the fingerprint exists on chain; evidence integrity still requires
// uploading the evidence and comparing its hashes below.
if ($("qrRecordCard") && expectedBundle) {
    if (!/^0x[\da-f]{64}$/i.test(expectedBundle)) {
        setStatus("error", "Invalid bundle fingerprint", "The verification link does not contain a valid SHA-256 fingerprint.");
    } else {
        setStatus("pending", "Checking Sepolia", "Looking up this fingerprint on the PROOFLOCK contract.");
        readContract().verify(expectedBundle).then(record => {
            if (record[0]) {
                const recordedAt = new Date(Number(record[2]) * 1000).toLocaleString();
                setStatus("success", "Blockchain record found", "This fingerprint is recorded on Sepolia. This confirms record existence only; verify the evidence files below to check integrity. It does not establish authorship, ownership, or truthfulness.",
                    `Bundle fingerprint: ${expectedBundle}\nRecorded by: ${record[1]}\nTimestamp: ${recordedAt}`);
            } else {
                setStatus("no-match", "No blockchain record", "This fingerprint was not found on the PROOFLOCK Sepolia contract. This result does not determine the evidence's authenticity.");
            }
        }).catch(error => {
            console.error(error);
            setStatus("error", "Blockchain lookup unavailable", "Could not read the Sepolia record. Check the network connection and try again.");
        });
    }
}
const linkedCaseId = params.get("caseId");
if (linkedCaseId && /^\d+$/.test(linkedCaseId) && expectedBundle) {
    fetch(`/api/cases/${encodeURIComponent(linkedCaseId)}`, { credentials: "same-origin" })
        .then(async response => {
            const body = await response.json();
            if (!response.ok) throw new Error(body.error || "Could not load the saved case.");
            const record = body.case;
            if (record.bundle_fingerprint.toLowerCase() !== expectedBundle.toLowerCase()) {
                throw new Error("The saved case does not match the verification link.");
            }
            manifest = {
                format: "prooflock-case", version: 2, caseReference: record.case_reference,
                bundleHash: record.bundle_fingerprint,
                algorithm: { id: "sha256-json-sorted-hashes-v1", hash: "SHA-256", serialization: BUNDLE_SERIALIZATION },
                files: record.files.map(file => ({ fileName: file.expected_filename, fileSize: file.file_size, fileHash: file.expected_sha256 }))
            };
            if (manifestInput) setStatus("pending", "Case loaded", "Select the evidence files to verify this saved case.");
        })
        .catch(error => setStatus("error", "Saved case unavailable", error.message));
}
const manifestInput = $("manifestFile");
if (manifestInput) manifestInput.addEventListener("change", async () => {
    clearVerifierReport();
    try {
        if (!manifestInput.files.length) return;
        const data = validateManifest(JSON.parse(await manifestInput.files[0].text()));
        if (await calculateBundleSHA256(data.files) !== data.bundleHash.toLowerCase()) {
            throw new Error("Manifest entries do not produce the declared case fingerprint.");
        }
        if (expectedBundle && data.bundleHash.toLowerCase() !== expectedBundle.toLowerCase()) {
            throw new Error("Manifest bundle fingerprint does not match the QR link.");
        }
        manifest = data;
        setStatus("pending", "Manifest loaded", `${data.files.length} expected files are ready for case verification.`);
    } catch (error) {
        manifest = null;
        setStatus("error", "Invalid case manifest", error.message);
    }
});

function createReportRows(expectedFiles, actualFiles) {
    const remaining = [...actualFiles];
    const rows = expectedFiles.map(expectedFile => {
        const exactIndex = remaining.findIndex(file =>
            file.fileHash.toLowerCase() === expectedFile.fileHash.toLowerCase()
        );
        if (exactIndex >= 0) {
            const [actual] = remaining.splice(exactIndex, 1);
            return { expectedName: expectedFile.fileName, actualName: actual.fileName,
                expectedHash: expectedFile.fileHash, actualHash: actual.fileHash, status: "MATCH" };
        }
        const sameNameIndex = remaining.findIndex(file => file.fileName === expectedFile.fileName);
        if (sameNameIndex >= 0) {
            const [actual] = remaining.splice(sameNameIndex, 1);
            return { expectedName: expectedFile.fileName, actualName: actual.fileName,
                expectedHash: expectedFile.fileHash, actualHash: actual.fileHash, status: "MODIFIED" };
        }
        return { expectedName: expectedFile.fileName, actualName: "Unavailable",
            expectedHash: expectedFile.fileHash, actualHash: "Unavailable", status: "MISSING" };
    });
    remaining.forEach(file => rows.push({ expectedName: "Not provided", actualName: file.fileName,
        expectedHash: "Unavailable", actualHash: file.fileHash, status: "UNEXPECTED" }));
    return rows;
}

function safeReportReference(value) {
    return String(value || "case").replace(/[^a-z0-9_-]+/gi, "_").replace(/^_+|_+$/g, "") || "case";
}

function drawVerifierReportTable(pdf, rows) {
    const pageHeight = 297;
    const margin = 12;
    const columns = [12, 20, 56, 92, 128, 164, 198];
    const headers = ["#", "Status", "Expected filename", "Actual filename", "Expected SHA-256", "Actual SHA-256"];
    let y = 146;
    const drawHeader = () => {
        pdf.setFillColor(55, 43, 73);
        pdf.rect(margin, y - 5, 186, 8, "F");
        pdf.setFont("helvetica", "bold");
        pdf.setFontSize(6.5);
        pdf.setTextColor(255, 255, 255);
        headers.forEach((header, index) => pdf.text(header, columns[index] + 1, y));
        y += 7;
    };
    drawHeader();
    rows.forEach((row, index) => {
        const values = [String(index + 1), row.status, row.expectedName, row.actualName,
            row.expectedHash, row.actualHash];
        pdf.setFont("helvetica", "normal");
        pdf.setFontSize(6.5);
        const wrapped = values.map((value, cell) => pdf.splitTextToSize(String(value), columns[cell + 1] - columns[cell] - 2));
        const lineCount = Math.max(...wrapped.map(lines => lines.length));
        const rowHeight = Math.max(7, lineCount * 3.1 + 3);
        if (y + rowHeight > pageHeight - 15) {
            pdf.addPage();
            y = 20;
            drawHeader();
        }
        pdf.setDrawColor(218, 212, 225);
        pdf.line(margin, y + rowHeight - 1, 198, y + rowHeight - 1);
        pdf.setTextColor(48, 42, 59);
        wrapped.forEach((lines, cell) => pdf.text(lines, columns[cell] + 1, y + 2.5));
        y += rowHeight;
    });
}

function generateVerifierReport() {
    if (!completedVerification || !window.jspdf) {
        alert(translateUI("Complete verification and ensure the PDF library is available."));
        return;
    }
    const { jsPDF } = window.jspdf;
    const pdf = new jsPDF({ unit: "mm", format: "a4" });
    const data = completedVerification;
    const txHash = /^0x[\da-f]{64}$/i.test(data.transactionHash || "") ? data.transactionHash : null;
    pdf.setFillColor(39, 31, 57);
    pdf.rect(0, 0, 210, 36, "F");
    pdf.setTextColor(255, 255, 255);
    pdf.setFont("helvetica", "bold");
    pdf.setFontSize(19);
    pdf.text("PROOFLOCK", 12, 15);
    pdf.setFontSize(12);
    pdf.text("VERIFIER REPORT", 12, 27);
    pdf.setTextColor(48, 42, 59);
    pdf.setFontSize(10);
    pdf.setFont("helvetica", "bold");
    pdf.text(`OVERALL RESULT: ${data.result}`, 12, 45);
    pdf.setFont("helvetica", "normal");
    pdf.setFontSize(8);
    const reportReference = `PLR-${crypto.randomUUID ? crypto.randomUUID() : Date.now()}`;
    const information = [
        `Report reference: ${reportReference}`,
        `Case reference: ${data.caseReference || "Not provided"}`,
        `Verification date and time: ${data.verifiedAt.toLocaleString()}`,
        "Hashing algorithm: SHA-256",
        `Bundle fingerprint: ${data.bundleHash || "Not available"}`
    ];
    information.forEach((line, index) => pdf.text(pdf.splitTextToSize(line, 186), 12, 53 + index * 7));
    pdf.setFont("helvetica", "bold");
    pdf.text("Blockchain verification", 12, 93);
    pdf.setFont("helvetica", "normal");
    pdf.text(pdf.splitTextToSize(`Bundle fingerprint checked: ${data.bundleHash || "Not available"}`, 186), 12, 100);
    pdf.text(`Fingerprint exists on Ethereum Sepolia: ${data.fingerprintExists ? "YES" : "NO"}`, 12, 107);
    pdf.text(`Transaction hash: ${txHash || "Not provided"}`, 12, 114);
    pdf.text("Network: Ethereum Sepolia", 12, 121);
    if (txHash) {
        const url = `https://sepolia.etherscan.io/tx/${txHash}`;
        pdf.setTextColor(35, 91, 160);
        const linkText = "View transaction on Etherscan";
        pdf.text(linkText, 12, 128);
        pdf.link(12, 124, pdf.getTextWidth(linkText), 6, { url });
        pdf.setTextColor(48, 42, 59);
    }
    pdf.setFont("helvetica", "bold");
    pdf.text("Individual evidence verification", 12, txHash ? 140 : 133);
    drawVerifierReportTable(pdf, data.rows);
    const lastPage = pdf.getNumberOfPages();
    pdf.setPage(lastPage);
    const disclaimer = "A matching fingerprint confirms consistency with the recorded evidence, but does not independently establish original authenticity, ownership, authorship or truthfulness.";
    const disclaimerLines = pdf.splitTextToSize(disclaimer, 186);
    pdf.setFont("helvetica", "italic");
    pdf.setFontSize(7);
    pdf.setTextColor(100, 91, 110);
    pdf.text(disclaimerLines, 12, 285);
    pdf.save(`ProofLock_Verifier_Report_${safeReportReference(data.caseReference)}.pdf`);
}

const reportButton = $("downloadVerifierReportButton");
if (reportButton) reportButton.addEventListener("click", generateVerifierReport);

async function verifyCase() {
    const button = $("verifyButton");
    if (!selectedFiles.length) {
        setStatus("error", "No files selected", "Select the case evidence files.");
        return;
    }
    if (expectedBundle && !manifest) {
        setStatus(
            "error",
            "Manifest required",
            "Import the JSON case manifest from the certificate to compare each expected file."
        );
        return;
    }
    const revisionAtStart = selectionRevision;
    const filesToVerify = [...selectedFiles];
    const manifestAtStart = manifest;
    clearVerifierReport();
    verificationInProgress = true;
    button.disabled = true;
    button.textContent = translateUI("Verifying case…");
    fileInput.disabled = true;
    if (manifestInput) manifestInput.disabled = true;
    renderFiles();
    try {
        const uploaded = [];
        for (let index = 0; index < filesToVerify.length; index++) {
            const file = filesToVerify[index];
            setStatus(
                "pending",
                "Hashing evidence",
                `Hashing file ${index + 1} of ${filesToVerify.length}: ${file.name}`
            );
            uploaded.push({
                fileName: file.name,
                fileSize: file.size,
                fileHash: await calculateSHA256(file)
            });
            if (revisionAtStart !== selectionRevision) {
                throw new Error("The selected files changed during verification. Run verification again.");
            }
        }
        if (legacySingleHash) {
            if (uploaded.length !== 1) {
                throw new Error("This legacy QR certificate verifies one file at a time.");
            }
            const same = uploaded[0].fileHash.toLowerCase() === expectedBundle.toLowerCase();
            setStatus("pending", "Checking blockchain", "Looking up the legacy QR fingerprint on Sepolia.");
            const record = await readContract().verify(expectedBundle);
            if (same && record[0]) {
                return setStatus(
                    "match",
                    "MATCH",
                    "The uploaded file matches the legacy QR fingerprint recorded on Sepolia.",
                    `File: ${uploaded[0].fileName}\nFingerprint: ${uploaded[0].fileHash}\nRecorded by: ${record[1]}`
                );
            }
            const legacyMessage = same
                ? "Fingerprint is not registered on Sepolia."
                : "The uploaded file differs from the QR fingerprint.";
            return setStatus("no-match", "NO MATCH", legacyMessage);
        }
        if (!manifestAtStart && !expectedBundle) {
            if (uploaded.length !== 1) {
                throw new Error("For a single fingerprint lookup, select exactly one file or load a case manifest.");
            }
            setStatus("pending", "Checking blockchain", "Looking up the file fingerprint on Sepolia.");
            const record = await readContract().verify(uploaded[0].fileHash);
            if (!record[0]) {
                return setStatus("no-match", "NO MATCH", "No corresponding fingerprint was found on Sepolia.");
            }
            const fileDetails = [
                `File: ${uploaded[0].fileName}`,
                `Fingerprint: ${uploaded[0].fileHash}`,
                `Recorded by: ${record[1]}`,
                `Timestamp: ${new Date(Number(record[2]) * 1000).toLocaleString()}`
            ].join("\n");
            return setStatus(
                "match",
                "MATCH",
                "File fingerprint is recorded on the Sepolia blockchain.",
                fileDetails
            );
        }
        const expected = manifestAtStart || { bundleHash: expectedBundle, files: [] };
        const remainingUploads = [...uploaded];
        const expectedStatuses = Array(expected.files.length).fill(null);

        // Match exact content first so duplicate filenames cannot steal a correct match.
        expected.files.forEach((expectedFile, expectedIndex) => {
            const matchIndex = remainingUploads.findIndex(uploadedFile =>
                uploadedFile.fileHash.toLowerCase() === expectedFile.fileHash.toLowerCase()
            );
            if (matchIndex >= 0) {
                const [matchedFile] = remainingUploads.splice(matchIndex, 1);
                expectedStatuses[expectedIndex] = [
                    `MATCH · ${expectedFile.fileName} ← ${matchedFile.fileName}`,
                    `Expected SHA-256: ${expectedFile.fileHash}`,
                    `Uploaded SHA-256: ${matchedFile.fileHash}`
                ].join("\n");
            }
        });

        // Pair remaining same-name entries as modified, then report true missing files.
        expected.files.forEach((expectedFile, expectedIndex) => {
            if (expectedStatuses[expectedIndex]) return;
            const modifiedIndex = remainingUploads.findIndex(uploadedFile =>
                uploadedFile.fileName === expectedFile.fileName
            );
            if (modifiedIndex >= 0) {
                const [modifiedFile] = remainingUploads.splice(modifiedIndex, 1);
                expectedStatuses[expectedIndex] = [
                    `MODIFIED · ${expectedFile.fileName} (uploaded ${modifiedFile.fileName})`,
                    `Expected SHA-256: ${expectedFile.fileHash}`,
                    `Uploaded SHA-256: ${modifiedFile.fileHash}`
                ].join("\n");
            } else {
                expectedStatuses[expectedIndex] = [
                    `MISSING · ${expectedFile.fileName}`,
                    `Expected SHA-256: ${expectedFile.fileHash}`
                ].join("\n");
            }
        });

        const statuses = expectedStatuses.concat(
            remainingUploads.map(file => `UNEXPECTED · ${file.fileName}\nUploaded SHA-256: ${file.fileHash}`)
        );
        const computed = await calculateBundleSHA256(uploaded);
        const expectedMatch = Boolean(
            manifestAtStart &&
            computed.toLowerCase() === expected.bundleHash.toLowerCase()
        );
        setStatus("pending", "Checking blockchain", "Looking up the expected case fingerprint on Sepolia.");
        const record = await readContract().verify(expected.bundleHash);
        const complete = Boolean(
            manifestAtStart &&
            expectedMatch &&
            record[0] &&
            uploaded.length === expected.files.length &&
            statuses.every(line => line.startsWith("MATCH"))
        );
        const partial = Boolean(
            record[0] &&
            (statuses.some(line => line.startsWith("MATCH")) || expectedMatch)
        );
        const title = complete ? "FULL MATCH" : partial ? "PARTIAL MATCH" : "NO MATCH";
        const kind = complete ? "match" : partial ? "pending" : "no-match";
        const summary = complete
            ? "Every expected file matches and the reconstructed case fingerprint is confirmed on-chain."
            : "The complete case did not match. Review file statuses and the blockchain result.";
        const recordDetails = record[0]
            ? `\nRecorded by: ${record[1]}\nTimestamp: ${new Date(Number(record[2]) * 1000).toLocaleString()}`
            : "";
        const resultDetails = [
            statuses.join("\n"),
            "",
            `Reconstructed bundle: ${computed}`,
            `Expected bundle: ${expected.bundleHash}`,
            `On-chain record: ${record[0] ? "FOUND" : "NOT FOUND"}${recordDetails}`
        ].join("\n");
        completedVerification = {
            result: title,
            caseReference: manifestAtStart?.caseReference || "Not provided",
            bundleHash: expected.bundleHash || computed,
            verifiedAt: new Date(),
            fingerprintExists: Boolean(record[0]),
            transactionHash: manifestAtStart?.transactionHash || "",
            rows: createReportRows(expected.files || [], uploaded)
        };
        if (linkedCaseId && /^\d+$/.test(linkedCaseId)) {
            saveRemoteVerification(linkedCaseId, completedVerification).catch(() => {
                const details = $("resultDetails");
                if (details) details.textContent += "\n\nThis verification result could not be saved to account history.";
            });
        }
        if (reportButton) reportButton.hidden = false;
        setStatus(kind, title, summary, resultDetails);
    } catch (error) {
        console.error(error);
        setStatus(
            "error",
            "Verification unavailable",
            error.message || "Could not verify the case. Check the network and try again."
        );
    } finally {
        verificationInProgress = false;
        fileInput.disabled = false;
        if (manifestInput) manifestInput.disabled = false;
        button.disabled = false;
        button.textContent = translateUI("Verify case");
        renderFiles();
    }
}
if ($("verifyButton")) {
    $("verifyButton").addEventListener("click", verifyCase);
}

if ($("caseHistoryList")) retryPendingRemoteCase();

if (fileInput && $("verifyButton")) {
    fileInput.addEventListener("change", () => {
        syncVerificationFiles([...selectedFiles, ...Array.from(fileInput.files)]);
        if (selectedFiles.length) {
            setStatus(
                "pending",
                "Files selected",
                `${selectedFiles.length} file(s) ready. Click Verify case.`
            );
        }
    });
}
if (window.ethereum && window.ethereum.on) window.ethereum.on("chainChanged", () => location.reload());

renderHistory();
