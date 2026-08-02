"use strict";

const $ = (id) => document.getElementById(id);

const form = $("shorten-form");
const btn = $("shorten-btn");
const errorBox = $("error");
const resultBox = $("result");
const shortLink = $("short-link");
const copyBtn = $("copy-btn");
const banner = $("rate-banner");
const retryCount = $("retry-count");

let countdownTimer = null;

function showError(msg) {
  errorBox.textContent = msg;
  errorBox.classList.remove("hidden");
  resultBox.classList.add("hidden");
}

function clearError() {
  errorBox.classList.add("hidden");
}

// Visibly obvious rate-limited state with a live countdown from Retry-After.
function startRateLimit(seconds) {
  clearInterval(countdownTimer);
  let remaining = Math.max(1, seconds);
  banner.classList.remove("hidden");
  btn.disabled = true;
  retryCount.textContent = remaining;

  countdownTimer = setInterval(() => {
    remaining -= 1;
    retryCount.textContent = remaining;
    if (remaining <= 0) {
      clearInterval(countdownTimer);
      banner.classList.add("hidden");
      btn.disabled = false;
    }
  }, 1000);
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearError();

  const url = $("url").value.trim();
  const alias = $("alias").value.trim();
  const ttl = $("ttl").value.trim();

  const payload = { url };
  if (alias) payload.custom_alias = alias;
  if (ttl) payload.expires_in_seconds = parseInt(ttl, 10);

  try {
    const res = await fetch("/api/shorten", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (res.status === 429) {
      const retryAfter = parseInt(res.headers.get("Retry-After") || "5", 10);
      startRateLimit(retryAfter);
      return;
    }

    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      showError(data.detail || `Request failed (${res.status}).`);
      return;
    }

    shortLink.textContent = data.short_url;
    shortLink.dataset.url = data.short_url;
    resultBox.classList.remove("hidden");
  } catch (err) {
    showError("Network error. Is the API running?");
  }
});

copyBtn.addEventListener("click", async () => {
  const text = shortLink.dataset.url || shortLink.textContent;
  try {
    await navigator.clipboard.writeText(text);
    copyBtn.textContent = "Copied!";
    resultBox.classList.add("flash");
    setTimeout(() => {
      copyBtn.textContent = "Copy";
      resultBox.classList.remove("flash");
    }, 1200);
  } catch {
    showError("Copy failed — select and copy manually.");
  }
});

// --- stats lookup ---
const statsForm = $("stats-form");
const statsOut = $("stats-out");

statsForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const code = $("stats-code").value.trim();
  statsOut.classList.add("hidden");
  try {
    const res = await fetch(`/api/stats/${encodeURIComponent(code)}`);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      statsOut.innerHTML = `<span style="color:var(--err)">${
        data.detail || "Not found."
      }</span>`;
      statsOut.classList.remove("hidden");
      return;
    }
    const fmt = (t) => (t ? new Date(t).toLocaleString() : "—");
    statsOut.innerHTML = `
      <div class="row2"><span class="k">Short code</span><span class="v">${data.short_code}</span></div>
      <div class="row2"><span class="k">Clicks</span><span class="v">${data.click_count}</span></div>
      <div class="row2"><span class="k">Created</span><span class="v">${fmt(data.created_at)}</span></div>
      <div class="row2"><span class="k">Last accessed</span><span class="v">${fmt(data.last_accessed)}</span></div>
      <div class="row2"><span class="k">Expires</span><span class="v">${fmt(data.expires_at)}</span></div>
      <div class="row2"><span class="k">Target</span><span class="v">${data.long_url}</span></div>`;
    statsOut.classList.remove("hidden");
  } catch {
    statsOut.innerHTML = `<span style="color:var(--err)">Network error.</span>`;
    statsOut.classList.remove("hidden");
  }
});
