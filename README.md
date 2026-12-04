# PROOFLOCK
### Blockchain-Based Digital Evidence Integrity and Verification Platform

**If someone says your digital evidence has been changed, how can you check?**

PROOFLOCK is a project I developed to explore how cryptographic hashing and blockchain technology can help preserve the integrity of digital evidence.

The idea is simple: generate a unique SHA-256 fingerprint for digital evidence, record that fingerprint on the Ethereum Sepolia blockchain, and allow it to be independently checked later.

I started with individual file registration and verification. In this enhanced version, I extended the application to handle multiple files as one case and added PDF certificates, verification reports, evidence context, multilingual support and case management.

---

## Project Links

- **Live Application (GitHub Pages):** https://sarajohns25.github.io/ProofLock-tatva/
- **GitHub Repository:** https://github.com/sarajohns25/Prooflock-tatva
- **Demo Video:** https://drive.google.com/drive/folders/1qcO0n51zaE31-FoYpjrTUsF1hK2KQP6y?usp=drive_link

---

## 1. The Problem

Digital evidence such as screenshots, chat exports, images and documents is commonly used in cybercrime investigations and online disputes.

However, these files can be modified after they are collected. Even a small change can affect the integrity of a file, and it may not be obvious just by looking at it.

I wanted to build a system that makes it possible to check whether a digital file is still the same as the version that was originally registered.

## 2. The Solution

PROOFLOCK combines **SHA-256 hashing** and **blockchain technology** to create a way of registering and verifying digital evidence.

Instead of uploading the original evidence to the blockchain, the application generates a cryptographic fingerprint and records only the combined case fingerprint.

This allows the evidence to be checked later without storing the original files on-chain.

## 3. Key Features

### 3.1 Case Bundles

Multiple evidence files can be grouped and registered as one case.

- Select multiple files or add files through drag-and-drop.
- Remove individual files before registration.
- Generate individual SHA-256 hashes.
- Create one combined case bundle fingerprint.
- Generate a unique case reference.
- Preserve duplicate file hashes.

The bundle fingerprint uses a deterministic, versioned format, so the same collection of file hashes produces the same fingerprint regardless of selection order.

### 3.2 Blockchain Registration

Once the case fingerprint is generated, users can register it on the Ethereum Sepolia blockchain.

The registration process includes:

- MetaMask wallet connection.
- Sepolia network validation.
- Duplicate registration checks.
- Transaction approval and confirmation.
- Transaction hash and wallet address details.
- Blockchain-based fingerprint verification.

Only the combined case fingerprint is submitted to the smart contract. Original evidence files are not stored on the blockchain.

### 3.3 PDF Case Certificate

After a successful registration, PROOFLOCK generates a downloadable PDF Case Certificate.

It includes:

- Case reference and evidence file count.
- Individual filenames and SHA-256 hashes.
- Combined case fingerprint.
- Transaction hash and wallet address.
- Blockchain confirmation timestamp.
- QR code for accessing the verification page.
- Evidence integrity disclaimer.

The certificate supports multiple pages so that details from larger evidence collections are not cut off.

### 3.4 JSON Case Manifest

PROOFLOCK also generates a JSON case manifest containing the information needed for multi-file verification.

It includes:

- Manifest version.
- Case reference.
- Bundle fingerprint.
- Hashing algorithm information.
- Evidence filenames and file sizes.
- Individual SHA-256 hashes.

The manifest is important because the blockchain stores the combined fingerprint, not the complete list of evidence files.

### 3.5 Independent Evidence Verification

Verification is designed to work without requiring the verifier to connect a cryptocurrency wallet.

The verifier can:

1. Open the verification page.
2. Import the JSON case manifest.
3. Upload the evidence files to be checked.
4. Generate SHA-256 hashes for the uploaded files.
5. Compare the actual hashes with the expected hashes.
6. Reconstruct the case bundle fingerprint.
7. Check the expected fingerprint against the blockchain.
8. View the verification result.

Each file can receive one of these statuses:

| Status | Meaning |
|---|---|
| MATCH | The uploaded file has the expected hash. |
| MODIFIED | The uploaded file does not match its expected hash. |
| MISSING | An expected file was not uploaded. |
| UNEXPECTED | An uploaded file does not belong to the expected case. |

The overall result can be:

| Result | Meaning |
|---|---|
| FULL MATCH | All expected files match and the reconstructed fingerprint is verified on-chain. |
| PARTIAL MATCH | Some evidence matches, but the complete expected collection has not been established. |
| NO MATCH | The evidence fails the required integrity checks. |

### 3.6 PDF Verifier Report

After verification, users can download a PDF Verifier Report.

The report records:

- Unique report reference.
- Case reference.
- Verification date and time.
- Bundle fingerprint.
- Overall verification result.
- Individual file statuses.
- Expected and actual filenames and hashes.
- Blockchain verification information.
- Transaction hash and Sepolia Etherscan link, when available.
- Evidence integrity disclaimer.

Reports can be generated for FULL MATCH, PARTIAL MATCH and NO MATCH results.

### 3.7 Evidence Context

I added optional context fields because evidence files are not always self-explanatory.

Users can provide:

- Context Note.
- Platform.
- Incident Date.

Platforms can include WhatsApp, Instagram, Facebook, Telegram, Email or a custom entry.

These details appear in the Evidence Context section of the PDF Case Certificate.

Context information is kept separate from the cryptographic data. It does not change file hashes or the bundle fingerprint, and it is not included in the JSON manifest or blockchain transaction.

### 3.8 English and Hindi Support

The application supports:

- English (default).
- Hindi (हिन्दी).

Users can switch languages on the sealing and verification pages without losing their selected files, imported manifest or current verification result.

Technical information such as filenames, hashes, transaction hashes and wallet addresses remains unchanged. PDF certificates and verifier reports are generated in English.

### 3.9 Case History

I extended Case History to support both browser-based records and authenticated account-based storage.

**Local Records**

After a successful blockchain transaction, case details are saved in the browser's local storage.

Users can view previous cases, inspect file details, copy fingerprints, open Sepolia transaction links, delete individual entries and export their history as JSON.

These records are specific to the browser and device where they were created.

**Private Case History**

The enhanced version also includes an optional Flask and MySQL-based account system.

Users can register, sign in and access their own private case records.

The system supports:

- User registration and authentication.
- Owner-specific case records.
- Private context note storage using AES-GCM encryption.
- Verification history.
- Importing existing browser history.
- Importing previously exported JSON case history.
- Duplicate and validation checks during import.

Importing existing records does not create a new blockchain transaction or reseal the evidence. It transfers eligible case records into the authenticated account system.

The browser-based Local Records and account-based Private Case History are separate storage systems.

---

## 4. How the System Works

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
       in Local Records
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

### Private Case History

```text
       Register / Sign In
                |
                v
       Open Private Case History
                |
                v
       Import Existing Records
                |
                v
       Validate Case Information
                |
                v
       Save to MySQL Database
                |
                v
       Access Personal Case Records
```

---

## 5. Technology Stack

| Technology | Purpose |
|---|---|
| HTML5 | Application structure |
| CSS3 | Interface design and styling |
| JavaScript | Frontend functionality |
| Web Crypto API | SHA-256 hashing |
| Solidity | Smart contract |
| Ethereum Sepolia | Blockchain test network |
| Ethers.js 6 | Blockchain interaction |
| MetaMask | Wallet connection and transaction approval |
| jsPDF | PDF certificate and report generation |
| QRCode.js | QR code generation |
| LocalStorage | Browser-based case history |
| Python / Flask | Backend and API |
| MySQL 8.0 | Authenticated case storage |
| AES-GCM | Encryption of private context notes |
| GitHub | Version control and source code hosting |
| GitHub Pages | Static frontend hosting |

---

## 6. Smart Contract Details

PROOFLOCK uses the existing smart contract deployed on the Ethereum Sepolia test network.

- **Network:** Ethereum Sepolia
- **Chain ID:** 11155111
- **Contract Address:**

```text
0xb1d599e8f01920d3181Cf71D2fDA0762E0d79dfc
```

The contract supports two main functions:

- `seal(bytes32 fileHash)` – registers the case bundle fingerprint.
- `verify(bytes32 fileHash)` – checks whether the fingerprint has been registered.

The enhanced version continues to use the existing contract instead of deploying a new one.

Only fingerprint registration information is stored on-chain. Original evidence files and private context details are not stored in the contract.

---

## 7. Privacy and Security

Privacy was an important consideration while developing PROOFLOCK.

- **Evidence processing:** Original evidence files are read and hashed in the browser. They are not uploaded to a central server as part of the hashing and verification workflow.
- **Blockchain:** Only the combined case fingerprint is submitted to the smart contract.
- **Public records:** Blockchain transactions, wallet addresses and registered fingerprints are publicly accessible.
- **Evidence context:** Context information is kept separate from the cryptographic fingerprint and blockchain transaction.
- **Private Case History:** Account-based records are owner-scoped. Private context notes are encrypted using AES-GCM.
- **Authentication:** The backend uses server-side sessions and CSRF protection.
- **Verification:** A verifier can check evidence using read-only blockchain access without connecting a wallet.

The original evidence files are not stored as part of the authenticated Case History import. The backend stores case information and related metadata.

---

## 8. Running the Project Locally

### Requirements

- Python 3.11 or newer.
- MySQL 8.0.
- Visual Studio Code or another code editor.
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

### Configure the Backend

1. Create and activate a Python virtual environment.
2. Install the dependencies from `requirements.txt`.
3. Configure the project-root `.env` file.
4. Create and configure the MySQL database.
5. Apply the database schema and required migrations.
6. Follow the instructions in `CASE_HISTORY_SETUP.md` for the complete database and backend setup.

### Start the Application

Stop VS Code Live Server before starting Flask. The application should use the same local origin to retain access to existing browser Local Records.

Run:

```powershell
flask --app server run --host 127.0.0.1 --port 5500
```

Open the application at:

```text
http://127.0.0.1:5500/
```

The verification page can also be opened directly:

```text
http://127.0.0.1:5500/verify.html
```

Keep the same browser profile and exact local address when accessing existing Local Records.

### MetaMask Setup

For blockchain registration:

1. Install MetaMask.
2. Configure the Ethereum Sepolia test network.
3. Obtain Sepolia test ETH.
4. Connect your wallet through PROOFLOCK.
5. Approve the registration transaction.

A wallet is required for registering a case, but not for verification.

---

## 9. Project Structure

```text
Prooflock-tatva/
│
├── index.html
├── verify.html
├── app.js
├── style.css
│
├── server.py
├── schema.sql
├── requirements.txt
├── .env.example
├── .gitignore
│
├── account.html
├── account.js
├── case-history.html
├── case-history.js
│
├── migrations/
│   ├── 002_import_original_history.sql
│   └── apply_002_import_original_history.py
│
├── tests/
│   ├── browser_smoke.py
│   └── [Other automated test files]
│
├── CASE_HISTORY_SETUP.md
└── README.md
```

The project includes the frontend, Flask backend, database schema, migrations, account and Case History pages, setup documentation and automated tests.

---

## 10. Testing and Validation

I used automated tests and browser-based checks throughout development to make sure that new features did not break the existing workflow.

The main areas tested include:

- SHA-256 fingerprint generation.
- Deterministic case bundle generation.
- Multiple-file selection and removal.
- JSON manifest validation.
- Duplicate file handling.
- Original and modified evidence verification.
- Missing and unexpected file detection.
- Blockchain interaction and network validation.
- PDF certificate generation.
- QR code generation.
- Verifier Report generation.
- Evidence Context privacy.
- English and Hindi language switching.
- Browser-based Case History.
- Account registration and authentication.
- Owner-specific case access.
- Case history import and duplicate handling.
- Database validation and error handling.

The latest development test run reported:

- **86/86 Python tests passed.**
- **22/22 browser smoke checks passed.**

Blockchain and external library interactions are mocked in automated tests where appropriate. These results represent development test coverage, not a guarantee that every external hosting or QR scanning workflow is currently available.

---

## 11. Limitations

PROOFLOCK focuses on checking the integrity of digital evidence. It is not a complete digital forensics or legal evidence management system.

Some important limitations are:

- A matching fingerprint confirms that a file matches the version previously registered. It does not prove that the original evidence was authentic.
- Blockchain registration does not prove who created a file or whether its contents are truthful.
- The platform does not independently establish ownership, authorship or a complete chain of custody.
- Ethereum Sepolia is a test network, not Ethereum Mainnet.
- Registering evidence requires MetaMask and Sepolia test ETH.
- Blockchain transactions and records are publicly accessible.
- Local Records are browser-specific and may be lost if browser storage is cleared.
- Private Case History requires the Flask backend, MySQL database and correct server configuration.
- GitHub Pages supports the static frontend only; it does not run the Flask/MySQL backend.
- PROOFLOCK does not replace professional forensic examination or applicable legal procedures.

A successful integrity check should be understood as evidence that the file has not changed since its fingerprint was registered, not proof that the file is genuine or legally admissible.

---

## 12. Future Scope

There is still room to improve PROOFLOCK further. Some possible additions include:

- Support for additional blockchain networks.
- More advanced evidence provenance mechanisms.
- Improved case organisation and management.
- Additional regional languages.
- Further digital forensic analysis capabilities.
- Integration with professional investigation workflows.

---

## 13. What I Learned

Working on PROOFLOCK helped me understand how concepts from cryptography, cybersecurity and blockchain can be applied to a practical problem.

Some of the things I explored during development include:

- How SHA-256 hashing helps detect file modifications.
- How the Web Crypto API performs hashing directly in the browser.
- How Solidity smart contracts interact with a web application.
- How MetaMask handles wallet connections and transaction requests.
- How read-only blockchain verification works.
- How PDF certificates and QR codes can be integrated into an application.
- How Flask APIs and MySQL can be used for account-based case management.
- Why data privacy and evidence integrity need to be considered separately.

It also helped me understand an important limitation: recording a fingerprint on a blockchain does not automatically prove that the original evidence is genuine. It provides a way to check whether a file matches the version that was recorded.

---

## 14. Conclusion

PROOFLOCK started as a project focused on registering and verifying individual digital files. As I worked on it, I wanted to make the process more practical for situations involving multiple pieces of evidence.

The enhanced version brings together Case Bundles, blockchain registration, PDF certificates, Verifier Reports, Evidence Context, multilingual support and Case History.

The main idea behind the project remains the same: make it easier to check whether digital evidence has changed after it was registered, using cryptographic hashing and blockchain verification.

**PROOFLOCK — SECURE. SEAL. VERIFY.**