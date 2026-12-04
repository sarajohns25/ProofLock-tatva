# PROOFLOCK – Enhanced Version

### Blockchain-Based Digital Evidence Integrity and Verification Platform
---

PROOFLOCK is a project I developed to address a problem with digital evidence: how can we check whether a file has been changed after it was originally registered?

The idea is to use SHA-256 hashing and blockchain technology to create a record of digital evidence that can be independently verified later.

The original version of PROOFLOCK supported registering and verifying individual files. In this enhanced version, I have extended it to support multiple files in one case, generate detailed PDF certificates and verification reports, add optional evidence context, and provide an English and Hindi interface.

The application runs in the browser, and the original evidence files are not uploaded to a central server or stored on the blockchain.

**Live Application:** [https://sarajohns25.github.io/Prooflock-tatva/](https://sarajohns25.github.io/Prooflock-tatva/)

**GitHub Repository:** [https://github.com/sarajohns25/Prooflock-tatva](https://github.com/sarajohns25/Prooflock-tatva)

---

## 1. About the Project

Digital evidence is commonly used in cybercrime investigations, online disputes, digital communications and incident reporting.

One problem with digital evidence is that files can be modified after they are collected. Even a small change to a file can affect its integrity, and it may not always be obvious just by looking at it.

I wanted to build a system that could help users register digital evidence and check later whether the files still contain the same data.

PROOFLOCK uses cryptographic hashing to generate fingerprints for files and the Ethereum Sepolia blockchain to register those fingerprints.

The enhanced version takes this further by allowing multiple related files to be handled as one case instead of registering every file separately.

## 2. What Has Been Improved?

The original PROOFLOCK implementation focused on single-file hashing, blockchain registration and verification.

While working on the enhanced version, I identified areas where the workflow could be made more useful, especially when dealing with multiple evidence files.

The following improvements were made:

| Feature                | What was added                                                                         |
| ---------------------- | -------------------------------------------------------------------------------------- |
| Case Bundle            | Multiple evidence files can now be registered and verified together.                   |
| Verifier Report        | A downloadable PDF report records the result of an evidence verification.              |
| Evidence Context       | Users can add an optional context note, platform and incident date to the certificate. |
| Multilingual Interface | The application now supports English and Hindi.                                        |
| Case History           | Previously registered cases can be viewed and exported from the browser.               |

These changes extend the original workflow while retaining the existing PROOFLOCK smart contract.

## 3. Features

### 3.1 Case Bundle – Multiple Files, One Case

One of the main changes is the ability to register multiple evidence files as a single case.

Instead of hashing and registering each file separately, PROOFLOCK now generates an individual SHA-256 hash for every selected file and combines those hashes to create one case bundle fingerprint.

Users can:

- Select multiple files at once.
- Add more files through repeated selection or drag-and-drop.
- Remove individual files.
- View the individual SHA-256 hashes.
- Generate one combined case fingerprint.
- Preserve duplicate file hashes.
- Generate a case reference.

The bundle fingerprint is generated using a deterministic, versioned format. This means the same collection of file hashes produces the same bundle fingerprint, regardless of selection order.

### 3.2 Blockchain Registration

Once the case bundle is generated, the user can register its fingerprint on the Ethereum Sepolia blockchain.

The application uses MetaMask to connect to the wallet and approve the transaction.

The registration process includes:

- MetaMask wallet connection.
- Sepolia network validation.
- Duplicate registration checks.
- Blockchain transaction confirmation.
- Transaction hash generation.
- Wallet address identification.
- Blockchain-based fingerprint verification.

The existing PROOFLOCK smart contract is reused for this functionality.

Only the combined case fingerprint is submitted to the contract. The actual evidence files and their contents are never stored on-chain.

### 3.3 PDF Case Certificate

After a successful registration, PROOFLOCK generates a downloadable PDF Case Certificate.

I added this so that users have a document containing the important details of their registered case.

The certificate includes:

- Case reference.
- Number of evidence files.
- Individual filenames and SHA-256 hashes.
- Combined case fingerprint.
- Transaction hash.
- Wallet address.
- Blockchain confirmation timestamp.
- QR code linking to the verification page.
- Evidence integrity disclaimer.

The certificate also supports multiple pages so that cases with several evidence files can be listed without cutting off the information.

### 3.4 JSON Case Manifest

Along with the certificate, PROOFLOCK generates a JSON case manifest.

This file is important for multi-file verification because the blockchain stores only the combined bundle fingerprint, not the individual file list.

The manifest contains:

- Manifest version.
- Case reference.
- Bundle fingerprint.
- Hashing algorithm information.
- Evidence filenames.
- File sizes.
- Individual SHA-256 hashes.

When someone wants to verify a case, they can scan the certificate QR code to open the verification page and import the companion JSON manifest.

The manifest provides the expected file information needed for detailed comparison.

### 3.5 Independent Evidence Verification

I wanted verification to be possible without requiring the verifier to connect a cryptocurrency wallet.

For this reason, the verification page uses read-only blockchain interaction.

The verifier can:

1. Open the verification page using the certificate QR code or application.
2. Import the JSON case manifest.
3. Upload the evidence files they want to check.
4. Generate SHA-256 hashes for the uploaded files.
5. Compare them against the expected hashes in the manifest.
6. Reconstruct the case bundle fingerprint.
7. Check the expected fingerprint against the blockchain.
8. View the final verification result.

Each file receives one of the following statuses:

| Status     | Meaning                                                |
| ---------- | ------------------------------------------------------ |
| MATCH      | The uploaded file has the expected hash.               |
| MODIFIED   | The uploaded file does not match its expected hash.    |
| MISSING    | An expected file was not uploaded.                     |
| UNEXPECTED | An uploaded file does not belong to the expected case. |

The overall verification result can be:

| Result        | Meaning                                                                                                                                 |
| ------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| FULL MATCH    | All expected files match, there are no unexpected files, the reconstructed bundle matches and the expected fingerprint exists on-chain. |
| PARTIAL MATCH | Some evidence matches, but the complete expected collection has not been established.                                                   |
| NO MATCH      | The uploaded evidence fails the required integrity checks.                                                                              |

### 3.6 PDF Verifier Report

Another addition is the downloadable PDF Verifier Report.

A verification result is useful, but I also wanted users to have a document they could save and refer to later.

After verification, users can download a report containing:

- Unique report reference.
- Case reference.
- Verification date and time.
- SHA-256 hashing algorithm.
- Bundle fingerprint.
- Overall verification result.
- Individual file statuses.
- Expected and actual filenames.
- Expected and actual hashes.
- Blockchain verification information.
- Transaction hash, when available.
- Sepolia Etherscan link, when available.
- Evidence integrity disclaimer.

The report supports all three outcomes: FULL MATCH, PARTIAL MATCH and NO MATCH.

This is useful because a report should document unsuccessful verification attempts too, rather than only producing documents when everything matches.

### 3.7 Evidence Context Details

Not every evidence file is self-explanatory. Sometimes a short description of where it came from or what incident it relates to is useful.

To support this, I added three optional fields:

- Context Note.
- Platform.
- Incident Date.

Users can mention the context of the evidence, select a platform such as WhatsApp, Instagram, Facebook, Telegram or Email, and specify the incident date. A custom platform can also be entered.

These details appear in an **EVIDENCE CONTEXT** section of the PDF Case Certificate.

An important part of this implementation is that context information is kept separate from the cryptographic data.

It does not:

- Change individual file hashes.
- Change the bundle fingerprint.
- Become part of the JSON manifest.
- Get passed to the smart contract.
- Get stored on the blockchain.

The context is included for documentation purposes only.

### 3.8 English and Hindi Interface

The application now supports two languages:

- English (default).
- Hindi (हिन्दी).

A language selector is available on both the sealing and verification pages.

When users switch languages, the interface updates without clearing their selected files, imported manifest, generated fingerprint or verification result.

Technical information such as filenames, hashes, transaction hashes and wallet addresses remains unchanged.

PDF certificates and verifier reports are kept in English.

### 3.9 Case History

The final addition is a Case History section.

I wanted users to be able to revisit previously registered cases without having to search manually for their certificates and transaction details.

After a successful blockchain transaction is confirmed, PROOFLOCK saves a case record in the browser's local storage.

Users can:

- View previously registered cases.
- View individual file details.
- Copy case fingerprints.
- Open valid Sepolia Etherscan transaction links.
- Delete individual history entries.
- Clear all history after confirmation.
- Export case history as a JSON file.

The history contains case metadata, filenames and hashes, but does not store the original evidence files or Evidence Context information.

Since the history is stored in the browser, it is specific to that browser and device. Users can export the JSON file to keep a backup.

## 4. How the System Works

The overall workflow can be divided into two parts: registering evidence and verifying it.

### Evidence Registration

```text
       Select Evidence Files
                |
                v
       Generate Individual
          SHA-256 Hashes
                |
                v
       Generate Case Bundle
           Fingerprint
                |
                v
       Connect MetaMask Wallet
                |
                v
       Register Fingerprint
       on Ethereum Sepolia
                |
                v
       Transaction Confirmed
                |
          +-----+------+
          |            |
          v            v
     PDF Certificate  JSON Manifest
          |
          v
       Save Case Details
       in Browser History
```

### Evidence Verification

```text
       Open Verification Page
                |
                v
       Import JSON Manifest
                |
                v
       Upload Evidence Files
                |
                v
       Calculate SHA-256 Hashes
                |
                v
       Compare Expected and
          Actual Hashes
                |
                v
       Reconstruct Bundle Hash
                |
                v
       Check Blockchain Record
                |
                v
       Display Verification Result
                |
                v
       Download Verifier Report
```

## 5. Technology Stack

| Technology       | How it is used                             |
| ---------------- | ------------------------------------------ |
| HTML5            | Application structure                      |
| CSS3             | Interface design and styling               |
| JavaScript       | Main application logic                     |
| Web Crypto API   | SHA-256 hashing                            |
| Solidity         | Smart contract                             |
| Ethereum Sepolia | Blockchain network                         |
| Ethers.js 6      | Smart contract interaction                 |
| MetaMask         | Wallet connection and transaction approval |
| jsPDF            | PDF certificate and report generation      |
| QRCode.js        | QR code generation                         |
| LocalStorage     | Browser-based case history                 |
| GitHub           | Version control                            |
| GitHub Pages     | Application hosting                        |

## 6. Smart Contract Details

PROOFLOCK uses the existing smart contract deployed on Ethereum Sepolia.

**Network:** Ethereum Sepolia

**Chain ID:** 11155111

**Contract Address:**

`0xb1d599e8f01920d3181Cf71D2fDA0762E0d79dfc`

The contract supports two main functions:

- `seal(bytes32 fileHash)` – registers the case bundle fingerprint.
- `verify(bytes32 fileHash)` – checks whether the fingerprint has been registered.

The enhanced version continues to use the existing contract rather than deploying a new one.

The contract stores fingerprint registration information, not the original evidence files or their contextual details.

## 7. Privacy Considerations

Privacy was an important consideration while extending the application.

**Evidence processing:** Files are read and hashed in the browser. The application does not upload original evidence files to a central server as part of the hashing and verification workflow.

**Blockchain:** Only the combined case fingerprint is submitted to the smart contract. Blockchain data is publicly accessible, so it should not be treated as confidential.

**Evidence context:** Context notes, platform details and incident dates are displayed on the certificate but are excluded from the JSON manifest and blockchain transaction.

**Case history:** Browser storage contains case metadata only. Original evidence file contents and context information are not saved.

**Verification:** A verifier can check the evidence without connecting a wallet. Only read-only blockchain access is required.

## 8. Running the Project Locally

### Requirements

- Python 3.11 or newer.
- MySQL 8.0 for authenticated Case History.
- A modern web browser.
- MetaMask browser extension.
- Ethereum Sepolia network configuration.
- Sepolia test ETH for registering cases.

### Clone the Repository

```bash
git clone https://github.com/sarajohns25/Prooflock-tatva.git
```

Move into the project directory:

```bash
cd Prooflock-tatva
```

### Start the Application

1. Configure the project-root `.env` and database as described in [CASE_HISTORY_SETUP.md](CASE_HISTORY_SETUP.md).
2. Create and activate a virtual environment, then install `requirements.txt`.
3. Stop VS Code Live Server so Flask can use the original `127.0.0.1:5500` origin.
4. From the project root, run:

```powershell
flask --app server run --host 127.0.0.1 --port 5500
```

5. Open `http://127.0.0.1:5500/`. Flask serves the frontend and authenticated API together. Keep this exact origin and browser profile to retain access to the original Local Records.

The verification page can also be opened directly:

```text
http://127.0.0.1:5500/verify.html
```

Open the verification page at `http://127.0.0.1:5500/verify.html`.

### MetaMask Setup

For registering evidence:

1. Install MetaMask.
2. Configure the Ethereum Sepolia test network.
3. Obtain Sepolia test ETH.
4. Connect your wallet through the application.
5. Approve the registration transaction.

A wallet is needed for registering a case, but not for verifying one.

## 9. Project Structure

```text
Prooflock-tatva/
│
├── index.html
├── verify.html
├── app.js
├── style.css
├── README.md
│
└── tests/
    ├── test_phase1_case_bundle.py
    ├── test_phase4_i18n.py
    ├── browser_smoke.py
    └── [Other phase test files]
```

The `tests` directory contains automated checks for the different development phases and browser functionality.

## 10. Testing

I used automated tests and browser-based checks throughout development instead of relying only on manually testing the application at the end.

The tests cover:

- Individual file hashing.
- Deterministic bundle fingerprint generation.
- Multiple-file selection and removal.
- JSON manifest validation.
- Duplicate file handling.
- Evidence verification.
- Modified, missing and unexpected file detection.
- Blockchain interaction handling.
- PDF certificate generation logic.
- Verifier Report generation.
- Evidence Context privacy.
- English and Hindi language switching.
- Case History storage and export.
- Regression checks to make sure earlier features continue working after new changes.

The browser tests use real browser functionality where possible. External PDF libraries and blockchain interactions are mocked in tests where appropriate.

### Authenticated Case History backend

The existing browser Case History remains available. An optional Flask/MySQL Case History service adds accounts and owner-scoped remote records. To configure MySQL, set secrets, apply the schema, and run the service, follow [CASE_HISTORY_SETUP.md](CASE_HISTORY_SETUP.md). Static GitHub Pages hosting does not run the Python service; deploy the project behind HTTPS to enable accounts.

The authenticated service does not send blockchain transactions. Existing successful seal data is saved after confirmation. Browser-local history can be imported explicitly; unavailable file sizes and context values are not inferred.

## 11. Limitations

PROOFLOCK focuses on checking digital evidence integrity. It is not a complete digital forensics or legal evidence management system.

There are a few important limitations to understand:

- A matching fingerprint confirms that the file contents match the registered fingerprint. It does not prove that the original evidence was authentic.
- Blockchain registration does not prove who created a file or whether its contents are truthful.
- The platform does not independently establish ownership, authorship or chain of custody.
- Ethereum Sepolia is a test network, not Ethereum Mainnet.
- Registering evidence requires a compatible wallet and Sepolia test ETH.
- Blockchain transactions and records are publicly accessible.
- Browser-local Case History can be lost if browser storage is cleared; the optional authenticated history service stores account records in MySQL when deployed and configured.
- Users should export their history if they need a separate backup.
- PROOFLOCK does not replace professional forensic examination or applicable legal procedures.

## 12. Future Scope

There is still room to extend the project further. Some possible improvements include:

- Support for additional blockchain networks.
- More advanced evidence provenance mechanisms.
- Improved case organisation and management.
- Additional language support.
- Further digital forensic analysis capabilities.
- Integration with professional investigation workflows.

## 13. Conclusion

PROOFLOCK started as a project focused on registering and verifying individual digital files. While developing the enhanced version, I wanted to make the process more practical for cases involving multiple pieces of evidence.

The addition of Case Bundles, PDF certificates, Verifier Reports, Evidence Context, English and Hindi support, and Case History has extended the original workflow into a more complete evidence integrity platform.

The main idea behind the project remains the same: make it easier to check whether digital evidence has changed after it was registered, using cryptographic hashing and blockchain verification.


---

**PROOFLOCK**

SECURE • SEAL • VERIFY
