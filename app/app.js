import { createClient } from "https://esm.sh/genlayer-js";
import { studionet } from "https://esm.sh/genlayer-js/chains";

// ---- Config ------------------------------------------------------------
// Deployed address — fill in after Studio deployment.
const CONTRACT_ADDRESS = "0xDF29371Fbd66976792946E2fe9d1198f302a0274";
const GITHUB_URL = "https://github.com/fulede9394/genlayer-ratecheck";
const EXPLORER_URL = "https://explorer-studio.genlayer.com/address/" + CONTRACT_ADDRESS;
const WEI = 10n ** 18n;
const FEE_WEI = 100000000000000000n; // 0.1 GEN

// ---- DOM ---------------------------------------------------------------
const $ = (id) => document.getElementById(id);
const statusLine = $("status-line");

function setStatus(msg, isError = false) {
  statusLine.textContent = msg || "";
  statusLine.classList.toggle("error", !!isError);
}

// ---- Value helpers -----------------------------------------------------
function weiToGen(wei) {
  let w;
  try { w = BigInt(wei); } catch { return String(wei); }
  const whole = w / WEI;
  const frac = (w % WEI).toString().padStart(18, "0").replace(/0+$/, "");
  return frac ? `${whole}.${frac}` : `${whole}`;
}
function norm(v) {
  if (typeof v === "string") {
    const t = v.trim();
    if ((t.startsWith("{") && t.endsWith("}")) || (t.startsWith("[") && t.endsWith("]"))) {
      try { return norm(JSON.parse(t)); } catch { return v; }
    }
    return v;
  }
  if (typeof v === "bigint") return v.toString();
  if (Array.isArray(v)) return v.map(norm);
  if (v && typeof v === "object") {
    const out = {};
    for (const k of Object.keys(v)) out[k] = norm(v[k]);
    return out;
  }
  return v;
}
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}
// Rates are pinned in basis points: rate x 10,000.
function rateToBps(text) {
  const n = Number(String(text).trim());
  if (!Number.isFinite(n) || n <= 0) return null;
  return Math.round(n * 10000);
}

// ---- Clients -----------------------------------------------------------
const readClient = createClient({ chain: studionet });
let walletAddress = null;
let writeClient = null;

async function read(fn, args = []) {
  const res = await readClient.readContract({
    address: CONTRACT_ADDRESS,
    functionName: fn,
    args,
  });
  return norm(res);
}

async function connectWallet() {
  if (!window.ethereum) {
    setStatus("No wallet found. Install MetaMask, then reload this page.", true);
    return;
  }
  try {
    const accounts = await window.ethereum.request({ method: "eth_requestAccounts" });
    walletAddress = accounts[0];
    try {
      await window.ethereum.request({
        method: "wallet_switchEthereumChain",
        params: [{ chainId: "0xF237" }], // 61999 StudioNet
      });
    } catch (switchErr) {
      if (switchErr && switchErr.code === 4902) {
        await window.ethereum.request({
          method: "wallet_addEthereumChain",
          params: [{
            chainId: "0xF237",
            chainName: "GenLayer StudioNet",
            rpcUrls: ["https://studio.genlayer.com/api"],
            nativeCurrency: { name: "GEN", symbol: "GEN", decimals: 18 },
            blockExplorerUrls: ["https://explorer-studio.genlayer.com"],
          }],
        });
      }
    }
    writeClient = createClient({
      chain: studionet,
      account: walletAddress,
      provider: window.ethereum,
    });
    $("wallet-label").textContent =
      walletAddress.slice(0, 6) + "…" + walletAddress.slice(-4);
    $("connect-btn").textContent = "Connected";
    setStatus("Wallet connected on StudioNet.");
  } catch (e) {
    setStatus("Wallet connection failed: " + (e.message || e), true);
  }
}

async function write(fn, args, valueWei, busyBtn) {
  if (!writeClient) {
    setStatus("Connect your wallet first — writes need a signature.", true);
    return null;
  }
  if (busyBtn) busyBtn.disabled = true;
  try {
    setStatus(`Sending ${fn}… confirm it in your wallet.`);
    const hash = await writeClient.writeContract({
      address: CONTRACT_ADDRESS,
      functionName: fn,
      args,
      value: valueWei ?? 0n,
    });
    setStatus(`Transaction ${String(hash).slice(0, 14)}… submitted — waiting for acceptance.`);
    await writeClient.waitForTransactionReceipt({ hash, status: "ACCEPTED" });
    setStatus("Transaction accepted. Consensus and finalization continue in the background.");
    return hash;
  } catch (e) {
    setStatus(`${fn} failed: ` + (e.message || e), true);
    return null;
  } finally {
    if (busyBtn) busyBtn.disabled = false;
  }
}

// ---- Rendering ---------------------------------------------------------
async function refresh() {
  try {
    const [count, balance] = await Promise.all([
      read("get_check_count"),
      read("get_balance"),
    ]);
    $("stat-checks").textContent = String(count);
    $("stat-fees").textContent = weiToGen(balance);
    $("stat-contract").textContent =
      CONTRACT_ADDRESS.slice(0, 8) + "…" + CONTRACT_ADDRESS.slice(-6);

    const checks = [];
    for (let i = 0; i < Number(count); i++) checks.push(await read("get_check", [i]));
    $("checks").innerHTML = checks.length
      ? checks.map(checkCard).join("")
      : `<p class="muted">No checks yet. Submit the first one above.</p>`;

    document.querySelectorAll("[data-resolve]").forEach((b) =>
      b.addEventListener("click", () => onResolve(Number(b.dataset.resolve), b)));
  } catch (e) {
    setStatus("Could not read the contract: " + (e.message || e), true);
  }
}

function checkCard(c) {
  const resolveBtn = c.status === "PENDING"
    ? `<button class="btn btn-small btn-primary" data-resolve="${esc(c.id)}">Resolve check</button>`
    : "";
  const evidence = c.evidence
    ? `<div class="evidence"><strong>Evidence:</strong> ${esc(c.evidence)}</div>`
    : "";
  const rate = Number(c.claimed_rate_bps) / 10000;
  return `<div class="item">
    <div class="item-head"><span class="item-title">Check #${esc(c.id)}</span>
      <span class="badge ${esc(c.status)}">${esc(c.status)}</span></div>
    <dl>
      <dt>Pair</dt><dd class="mono">${esc(c.from_currency)} / ${esc(c.to_currency)}</dd>
      <dt>Date</dt><dd>${esc(c.date)}</dd>
      <dt>Claimed rate</dt><dd>${rate} (${esc(c.claimed_rate_bps)} bps)</dd>
    </dl>
    ${evidence}
    ${resolveBtn}
  </div>`;
}

// ---- Actions -----------------------------------------------------------
async function onSubmit() {
  const from = $("c-from").value.trim().toUpperCase();
  const to = $("c-to").value.trim().toUpperCase();
  const date = $("c-date").value;
  const bps = Number($("c-rate").value);
  if (!from || !to || !date || !bps || bps <= 0) {
    setStatus("Fill in the pair, the date and a positive claimed rate first.", true);
    return;
  }
  const hash = await write(
    "submit_check",
    [from, to, date, Math.round(bps)],
    FEE_WEI,
    $("submit-btn"),
  );
  if (hash) { setStatus("Check submitted. Resolve it from the list below."); await refresh(); }
}

async function onResolve(checkId, btn) {
  const hash = await write("resolve_check", [checkId], 0n, btn);
  if (!hash) return;
  setStatus(`Resolving check #${checkId} — validators are fetching both FX sources…`);
  const deadline = Date.now() + 8 * 60 * 1000;
  while (Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 15000));
    try {
      const status = await read("get_status", [checkId]);
      if (status !== "PENDING") {
        setStatus(`Check #${checkId} resolved: ${status}.`);
        await refresh();
        return;
      }
    } catch { /* keep polling */ }
  }
  setStatus(`Check #${checkId} is still finalizing — refresh in a bit to see the verdict.`);
  await refresh();
}

function prefill() {
  $("c-from").value = "USD";
  $("c-to").value = "EUR";
  $("c-date").value = "2026-11-20";
  $("c-rate").value = "9100";
  setStatus("Example pinned. Submit it, then resolve — expect MATCH.");
}

// ---- Wire up -----------------------------------------------------------
$("connect-btn").addEventListener("click", connectWallet);
$("submit-btn").addEventListener("click", onSubmit);
$("prefill-btn").addEventListener("click", prefill);
$("refresh-btn").addEventListener("click", refresh);
$("github-link").href = GITHUB_URL;
$("explorer-link").href = EXPLORER_URL;
refresh();
