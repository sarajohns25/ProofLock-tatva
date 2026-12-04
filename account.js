"use strict";
const $ = id => document.getElementById(id);
let csrfToken = "";
const params = new URLSearchParams(location.search);
const nextPath = params.get("next") || "/case-history";
const safeNext = nextPath.startsWith("/") && !nextPath.startsWith("//") ? nextPath : "/case-history";

// GitHub Pages can serve this static page but cannot provide the Flask APIs or
// MySQL-backed account service. Keep the local Flask workflow fully enabled.
if (location.hostname.endsWith(".github.io")) {
  $("accountMessage").textContent = "Account services are unavailable on this static GitHub Pages deployment. Registration, sign in, and private Case History require the configured PROOFLOCK backend.";
  document.querySelectorAll("#loginForm input, #loginForm button, #registerForm input, #registerForm button, #loginTab, #registerTab")
    .forEach(control => { control.disabled = true; });
} else {

async function refreshCsrf() {
  const response = await fetch("/api/auth/csrf", { credentials: "same-origin" });
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || "Could not start a secure session.");
  csrfToken = value.csrfToken;
}
function showMode(mode) {
  const registering = mode === "register";
  $("registerForm").hidden = !registering;
  $("loginForm").hidden = registering;
  $("registerTab").setAttribute("aria-selected", String(registering));
  $("loginTab").setAttribute("aria-selected", String(!registering));
  $("accountHeading").textContent = registering ? "Create a PROOFLOCK account" : "Sign in to PROOFLOCK";
}
async function submitForm(form, endpoint) {
  const button = form.querySelector("button[type=submit]");
  const message = $("accountMessage");
  button.disabled = true;
  message.textContent = "Working…";
  try {
    if (!csrfToken) await refreshCsrf();
    const payload = Object.fromEntries(new FormData(form));
    const response = await fetch(endpoint, {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
      body: JSON.stringify(payload)
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Request failed.");
    message.textContent = "Signed in. Opening your Case History…";
    location.assign(safeNext);
  } catch (error) {
    message.textContent = error.message;
    button.disabled = false;
  }
}
$("loginTab").addEventListener("click", () => showMode("login"));
$("registerTab").addEventListener("click", () => showMode("register"));
$("loginForm").addEventListener("submit", event => {
  event.preventDefault(); submitForm(event.currentTarget, "/api/auth/login");
});
$("registerForm").addEventListener("submit", event => {
  event.preventDefault(); submitForm(event.currentTarget, "/api/auth/register");
});
showMode(params.get("mode") === "register" ? "register" : "login");
refreshCsrf().catch(error => { $("accountMessage").textContent = error.message; });
}
