const BOOT_LINES = [
  "> BOOTING HTTP X-RAY...",
  "> LOADING NETWORK STACK ................. [OK]",
  "> LOADING PACKET INSPECTOR ............... [OK]",
  "> CALIBRATING PHOSPHOR DISPLAY ........... [OK]",
  "> LINK ESTABLISHED. WELCOME, OPERATOR.",
];

function runBootSequence() {
  const bootScreen = document.getElementById("boot-screen");
  const bootLog = document.getElementById("boot-log");
  if (!bootScreen || !bootLog) return;

  const LINE_DELAY_MS = 300;
  let dismissed = false;

  const dismiss = () => {
    if (dismissed) return;
    dismissed = true;
    bootScreen.classList.add("hidden");
    setTimeout(() => { bootScreen.style.display = "none"; }, 300);
  };

  BOOT_LINES.forEach((line, i) => {
    setTimeout(() => {
      bootLog.textContent += (i > 0 ? "\n" : "") + line;
    }, i * LINE_DELAY_MS);
  });

  setTimeout(dismiss, BOOT_LINES.length * LINE_DELAY_MS + 500);
  bootScreen.addEventListener("click", dismiss);
  document.addEventListener("keydown", dismiss, { once: true });
}

runBootSequence();

const form = document.getElementById("trace-form");
const urlInput = document.getElementById("url-input");
const goBtn = document.getElementById("go-btn");
const logEl = document.getElementById("log");
const summaryEl = document.getElementById("summary");

const nodes = {
  browser: document.getElementById("node-browser"),
  dns: document.getElementById("node-dns"),
  server: document.getElementById("node-server"),
};

const connectors = {
  dns: document.getElementById("conn-dns"),
  server: document.getElementById("conn-server"),
};

const packets = {
  dns: document.getElementById("packet-dns"),
  server: document.getElementById("packet-server"),
};

const labels = {
  dns: document.getElementById("label-dns"),
  server: document.getElementById("label-server"),
};

// Maps each backend stage name to which connector/nodes it touches, the
// label to show above the connector, and which direction the packet dot
// should travel (right = toward the far node, left = back toward browser).
const STAGE_META = {
  dns:      { connector: "dns",    nodes: ["browser", "dns"],    label: "DNS query / response", direction: "right" },
  tcp:      { connector: "server", nodes: ["browser", "server"], label: "TCP handshake",        direction: "right" },
  tls:      { connector: "server", nodes: ["browser", "server"], label: "TLS handshake",         direction: "right" },
  request:  { connector: "server", nodes: ["browser", "server"], label: "HTTP request",          direction: "right" },
  response: { connector: "server", nodes: ["browser", "server"], label: "HTTP response",         direction: "left"  },
};

const STAGE_ORDER = ["dns", "tcp", "tls", "request", "response"];
const STAGE_TITLES = {
  dns: "DNS Lookup",
  tcp: "TCP Handshake",
  tls: "TLS Handshake",
  request: "HTTP Request Sent",
  response: "HTTP Response Received",
};

let currentSource = null;
let runDurations = {};

function clearVisualState() {
  Object.values(nodes).forEach(n => n.classList.remove("active", "error"));
  Object.values(connectors).forEach(c => c.classList.remove("active", "error"));
  Object.values(packets).forEach(p => p.classList.remove("travel-right", "travel-left"));
  Object.values(labels).forEach(l => { l.textContent = ""; });
}

function activateStage(stageName) {
  const meta = STAGE_META[stageName];
  if (!meta) return;

  clearVisualState();
  meta.nodes.forEach(n => nodes[n].classList.add("active"));
  connectors[meta.connector].classList.add("active");
  labels[meta.connector].textContent = meta.label;

  const packet = packets[meta.connector];
  packet.classList.remove("travel-right", "travel-left");
  void packet.offsetWidth; // restart CSS animation
  packet.classList.add(meta.direction === "right" ? "travel-right" : "travel-left");
}

function markError(stageName) {
  const meta = STAGE_META[stageName];
  if (!meta) {
    // failed before we even had a stage (e.g. bad URL) — flag the browser node itself
    nodes.browser.classList.add("error");
    return;
  }
  meta.nodes.forEach(n => nodes[n].classList.add("error"));
  connectors[meta.connector].classList.add("error");
}

function appendLog(payload) {
  const entry = document.createElement("div");
  entry.className = `log-entry ${payload.status === "error" ? "error" : "ok"}`;

  const title = STAGE_TITLES[payload.stage] || payload.stage;
  const durationText = payload.duration_ms ? `${payload.duration_ms} ms` : "";

  entry.innerHTML = `
    <span class="stage-name">${title}</span>
    <span class="duration">${durationText}</span>
    ${payload.detail ? `<pre></pre>` : ""}
  `;

  if (payload.detail) {
    entry.querySelector("pre").textContent = payload.detail;
  }

  logEl.appendChild(entry);
  logEl.scrollTop = logEl.scrollHeight;
}

const BAR_WIDTH = 20; // characters

function renderSummary(totalMs) {
  const lines = STAGE_ORDER
    .filter(stage => runDurations[stage] !== undefined)
    .map(stage => {
      const ms = runDurations[stage];
      const pct = totalMs > 0 ? ms / totalMs : 0;
      const filled = ms > 0 ? Math.max(Math.round(pct * BAR_WIDTH), 1) : 0;
      const bar = "#".repeat(filled) + ".".repeat(BAR_WIDTH - filled);
      const label = STAGE_TITLES[stage].toUpperCase().padEnd(24, " ");
      const msText = `${ms}ms`.padStart(9, " ");
      return `${label}[${bar}]${msText}`;
    })
    .join("\n");

  summaryEl.innerHTML =
    `<pre class="ascii-bars">${lines}<span class="total-line">TOTAL: ${totalMs}ms</span></pre>`;
}

function finishRun() {
  goBtn.disabled = false;
  if (currentSource) {
    currentSource.close();
    currentSource = null;
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const url = urlInput.value.trim();
  if (!url) return;

  if (currentSource) currentSource.close();

  clearVisualState();
  logEl.innerHTML = "";
  summaryEl.innerHTML = '<p class="hint">TRACING<span class="blink-cursor">_</span></p>';
  runDurations = {};
  goBtn.disabled = true;
  nodes.browser.classList.add("active");

  currentSource = new EventSource(`/api/trace?url=${encodeURIComponent(url)}`);

  currentSource.addEventListener("step", (event) => {
    const payload = JSON.parse(event.data);

    if (payload.status === "error") {
      appendLog(payload);
      markError(payload.stage);
      summaryEl.innerHTML = '<p class="hint">[ FAILED ] see the log for details.</p>';
      finishRun();
      return;
    }

    if (payload.stage === "done") {
      renderSummary(payload.duration_ms);
      finishRun();
      return;
    }

    activateStage(payload.stage);
    appendLog(payload);
    if (payload.duration_ms !== undefined) {
      runDurations[payload.stage] = payload.duration_ms;
    }
  });

  currentSource.onerror = () => {
    // Connection-level failure (e.g. server not running) rather than a traced-stage error
    if (goBtn.disabled) {
      summaryEl.innerHTML = '<p class="hint">[ CONNECTION LOST ] demo server unreachable.</p>';
      finishRun();
    }
  };
});
