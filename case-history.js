"use strict";
const $ = id => document.getElementById(id);
let csrfToken = "";
async function csrf() {
  const response = await fetch("/api/auth/csrf", { credentials: "same-origin" });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || "Session expired.");
  csrfToken = body.csrfToken;
}
async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.method && options.method !== "GET") {
    if (!csrfToken) await csrf();
    headers["X-CSRF-Token"] = csrfToken;
  }
  const response = await fetch(path, { ...options, headers, credentials: "same-origin" });
  const body = await response.json();
  if (response.status === 401) { location.assign("account.html?mode=login&next=%2Fcase-history"); throw new Error("Sign in to view Case History."); }
  if (!response.ok) throw new Error(body.error || "Could not load Case History.");
  return body;
}
function field(parent, label, value, code = false) {
  const row = document.createElement("p"); row.className = "history-field";
  const name = document.createElement("strong"); name.textContent = `${label}:`;
  const content = code ? document.createElement("code") : document.createElement("span");
  content.textContent = value == null ? "—" : String(value);
  row.append(name, content); parent.append(row);
}
function action(label, href, className = "copy") {
  const link = document.createElement("a"); link.className = className; link.textContent = label; link.href = href; return link;
}
function showList(cases) {
  const list = $("remoteCaseList"); list.replaceChildren();
  $("remoteEmpty").hidden = cases.length !== 0;
  for (const record of cases) {
    const card = document.createElement("article"); card.className = "history-card";
    const heading = document.createElement("h2"); heading.textContent = record.case_reference; card.append(heading);
    field(card, "Created", record.created_at ? new Date(record.created_at).toLocaleString() : "—");
    field(card, "Evidence files", record.file_count);
    field(card, "Bundle fingerprint", record.bundle_fingerprint, true);
    field(card, "Transaction ID", record.blockchain_transaction_hash, true);
    field(card, "Network", record.blockchain_network);
    field(card, "Chain ID", record.blockchain_chain_id);
    field(card, "Wallet", record.wallet_address, true);
    field(card, "Status", record.case_status);
    field(card, "Latest verification", record.latest_verification_result || "Not verified");
    field(card, "Last verification", record.last_verification_at ? new Date(record.last_verification_at).toLocaleString() : "—");
    const actions = document.createElement("div"); actions.className = "history-card-actions";
    actions.append(action("View case", `case-history.html?case=${encodeURIComponent(record.id)}`, "btn secondary"));
    if (record.blockchain_network === "Ethereum Sepolia") {
      actions.append(action("Verify case", `verify.html?bundle=${encodeURIComponent(record.bundle_fingerprint)}&caseId=${encodeURIComponent(record.id)}`, "btn primary"));
    }
    if (record.blockchain_network === "Ethereum Sepolia" && /^0x[\da-f]{64}$/i.test(record.blockchain_transaction_hash || "")) {
      const tx = action("View transaction", `https://sepolia.etherscan.io/tx/${encodeURIComponent(record.blockchain_transaction_hash)}`);
      tx.target = "_blank"; tx.rel = "noopener noreferrer"; actions.append(tx);
    }
    card.append(actions); list.append(card);
  }
}
async function importBrowserHistory() {
  const message = $("historyMessage");
  let records;
  try {
    const raw = localStorage.getItem("prooflock-case-history-v1");
    records = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(records)) throw new Error("Browser history has an unsupported format.");
  } catch (error) { message.textContent = `Could not read browser history: ${error.message}`; return; }
  if (!records.length) { message.textContent = "No saved browser history was found in this browser."; return; }
  const button = $("importLocalHistoryButton"); button.disabled = true;
  message.textContent = "Validating and importing saved browser history…";
  try {
    const result = await api("/api/cases/import", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ format: "prooflock-case-history", version: 1, cases: records })
    });
    message.textContent = `Import complete: ${result.imported} new case(s), ${result.duplicates} already imported. Browser-local history was not changed.`;
    const cases = await api("/api/cases"); showList(cases.cases);
  } catch (error) {
    message.textContent = `Import failed; no partial import was saved. ${error.message}`;
  } finally {
    button.disabled = false;
  }
}
async function importHistoryFile() {
  const input = $("historyImportFile");
  const message = $("historyMessage");
  const file = input.files?.[0];
  if (!file) { message.textContent = "Choose a browser-history JSON export first."; return; }
  if (file.size > 256 * 1024) { message.textContent = "The selected export is larger than the 256 KB import limit."; return; }
  const button = $("importHistoryFileButton"); button.disabled = true;
  message.textContent = "Validating and importing the exported history…";
  try {
    const exportData = JSON.parse(await file.text());
    if (exportData?.format !== "prooflock-case-history" || exportData?.version !== 1 || !Array.isArray(exportData.cases)) {
      throw new Error("This file is not a supported ProofLock browser-history export.");
    }
    const result = await api("/api/cases/import", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(exportData)
    });
    message.textContent = `Import complete: ${result.imported} new case(s), ${result.duplicates} already imported. Browser-local history was not changed.`;
    const cases = await api("/api/cases"); showList(cases.cases);
  } catch (error) {
    message.textContent = error instanceof SyntaxError ? "The selected file is not valid JSON." : error.message;
  } finally {
    button.disabled = !input.files?.length;
  }
}
async function showDetail(caseId) {
  const [detail, verifications] = await Promise.all([
    api(`/api/cases/${encodeURIComponent(caseId)}`),
    api(`/api/cases/${encodeURIComponent(caseId)}/verifications`)
  ]);
  const target = $("remoteCaseDetail"); target.replaceChildren(); target.hidden = false; $("remoteCaseList").hidden = true;
  const back = action("← Case History", "/case-history", "copy"); target.append(back);
  const record = detail.case;
  const h = document.createElement("h2"); h.textContent = record.case_reference; target.append(h);
  const manifestReady = record.files.every(file => Number.isSafeInteger(file.file_size) && file.file_size >= 0);
  if (manifestReady) {
    const download = document.createElement("button"); download.type = "button"; download.className = "btn secondary";
    download.textContent = "Download case manifest";
    download.addEventListener("click", () => {
      const manifest = {
        format: "prooflock-case", version: 2, caseReference: record.case_reference,
        algorithm: { id: "sha256-json-sorted-hashes-v1", hash: "SHA-256",
          serialization: "UTF-8 JSON.stringify({version:1,hashes:[...]}); lowercase 0x-prefixed hashes sorted lexicographically; duplicates retained." },
        bundleHash: record.bundle_fingerprint,
        files: record.files.map(file => ({ fileName: file.expected_filename, fileSize: file.file_size, fileHash: file.expected_sha256 })),
        transactionHash: record.blockchain_transaction_hash, walletAddress: record.wallet_address,
        timestamp: record.blockchain_timestamp, network: record.blockchain_network,
        chainId: record.blockchain_chain_id
      };
      const url = URL.createObjectURL(new Blob([JSON.stringify(manifest, null, 2)], { type: "application/json" }));
      const link = document.createElement("a"); link.href = url;
      link.download = `ProofLock_Case_Manifest_${record.case_reference.replace(/[^a-z0-9_-]/gi, "_")}.json`;
      link.click(); URL.revokeObjectURL(url);
    });
    target.append(download);
  } else {
    const explanation = document.createElement("p");
    explanation.textContent = "A verifier-ready manifest is unavailable because this saved record does not include all original file sizes.";
    target.append(explanation);
  }
  field(target, "Title", record.case_title || "—");
  field(target, "Created", record.created_at ? new Date(record.created_at).toLocaleString() : "—");
  field(target, "Status", record.case_status);
  field(target, "Bundle fingerprint", record.bundle_fingerprint, true);
  field(target, "Transaction ID", record.blockchain_transaction_hash, true);
  field(target, "Network", record.blockchain_network);
  field(target, "Chain ID", record.blockchain_chain_id);
  field(target, "Wallet", record.wallet_address, true);
  field(target, "Blockchain timestamp", record.blockchain_timestamp ? new Date(record.blockchain_timestamp * 1000).toLocaleString() : "—");
  field(target, "Platform", record.platform || "—");
  field(target, "Incident date", record.incident_date || "—");
  field(target, "Private context note", record.context_note || "—");
  const evidenceTitle = document.createElement("h3"); evidenceTitle.textContent = "Evidence Details"; target.append(evidenceTitle);
  for (const file of record.files) {
    const entry = document.createElement("article"); entry.className = "history-file-entry";
    field(entry, file.expected_filename, file.file_size == null ? "File size not recorded" : `${file.file_size} bytes`);
    field(entry, "Expected SHA-256", file.expected_sha256, true); target.append(entry);
  }
  const historyTitle = document.createElement("h3"); historyTitle.textContent = "Verification History"; target.append(historyTitle);
  if (!verifications.verifications.length) { const empty = document.createElement("p"); empty.textContent = "No verification attempts are saved yet."; target.append(empty); }
  verifications.verifications.forEach(item => {
    const entry = document.createElement("article"); entry.className = "history-card";
    field(entry, "Verification reference", item.verification_reference);
    field(entry, "Date", item.verification_timestamp ? new Date(item.verification_timestamp).toLocaleString() : "Not recorded");
    field(entry, "Result", item.overall_result);
    field(entry, "Bundle checked", item.bundle_fingerprint_checked, true);
    field(entry, "Blockchain", item.blockchain_verification_status);
    const list = document.createElement("ul");
    let evidenceResults = item.individual_evidence_results;
    try { if (typeof evidenceResults === "string") evidenceResults = JSON.parse(evidenceResults); } catch (_) { evidenceResults = null; }
    (Array.isArray(evidenceResults) ? evidenceResults : []).forEach(result => {
      const li = document.createElement("li");
      li.textContent = typeof result === "string" ? result : `${result.status || "Result"}: ${result.expectedName || result.actualName || "evidence"}`;
      list.append(li);
    });
    if (evidenceResults && !Array.isArray(evidenceResults) && typeof evidenceResults === "object") {
      const originalResults = document.createElement("pre"); originalResults.className = "imported-verification-data";
      originalResults.textContent = JSON.stringify(evidenceResults, null, 2); entry.append(originalResults);
    }
    if (item.source_data) {
      const original = document.createElement("pre"); original.className = "imported-verification-data";
      original.textContent = typeof item.source_data === "string" ? item.source_data : JSON.stringify(item.source_data, null, 2);
      entry.append(original);
    }
    entry.append(list); target.append(entry);
  });
}
async function load() {
  const message = $("historyMessage");
  try {
    await csrf();
    const me = await api("/api/auth/me");
    if (!me.authenticated) { location.assign("account.html?mode=login&next=%2Fcase-history"); return; }
    $("signedInAs").textContent = `Signed in as ${me.username}`;
    await retryPendingSeal();
    const response = await api("/api/cases");
    showList(response.cases); message.textContent = response.cases.length ? "" : "";
    const caseId = new URLSearchParams(location.search).get("case");
    if (caseId && /^\d+$/.test(caseId)) await showDetail(caseId);
  } catch (error) { message.textContent = error.message; }
}
async function retryPendingSeal() {
  const key = "prooflock-pending-remote-case-v1";
  let payload;
  try { payload = JSON.parse(sessionStorage.getItem(key) || "null"); }
  catch (_) { sessionStorage.removeItem(key); return; }
  if (!payload) return;
  try {
    const result = await api("/api/cases", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    if (result.ok) {
      sessionStorage.removeItem(key);
      $("historyMessage").textContent = "Previously sealed case saved to your private Case History. No blockchain transaction was sent.";
    }
  } catch (error) { $("historyMessage").textContent = `A sealed case is still waiting to be saved: ${error.message}`; }
}
if (location.hostname.endsWith(".github.io")) {
  $("historyMessage").textContent = "Private Case History requires the configured PROOFLOCK backend and is unavailable on this static GitHub Pages deployment.";
  document.querySelectorAll("#logoutButton, #importLocalHistoryButton, #historyImportFile, #importHistoryFileButton")
    .forEach(control => { control.disabled = true; });
} else {
  $("logoutButton").addEventListener("click", async () => {
    const message = $("historyMessage");
    try { await api("/api/auth/logout", { method: "POST" }); location.assign("account.html?mode=login"); }
    catch (error) { message.textContent = error.message; }
  });
  $("importLocalHistoryButton").addEventListener("click", importBrowserHistory);
  $("historyImportFile").addEventListener("change", () => { $("importHistoryFileButton").disabled = !$("historyImportFile").files?.length; });
  $("importHistoryFileButton").addEventListener("click", importHistoryFile);
  load();
}
