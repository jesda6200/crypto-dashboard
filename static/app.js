const SYMBOLS = ["BTC", "ETH", "SOL", "BNB", "ADA"];
const charts = {};

function formatPrice(value) {
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: value >= 1 ? 2 : 4,
  }).format(value);
}

function formatChange(value) {
  if (value === null || value === undefined) return "—";
  const prefix = value >= 0 ? "+" : "";
  return `${prefix}${value.toFixed(2)}% sur 24h`;
}

function formatTime(value) {
  if (!value) return "—";
  return new Date(value).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "medium" });
}

function ensureChart(symbol) {
  if (charts[symbol]) return charts[symbol];
  const ctx = document.getElementById(`chart-${symbol}`).getContext("2d");
  charts[symbol] = new Chart(ctx, {
    type: "line",
    data: {
      labels: [],
      datasets: [
        {
          label: `${symbol} price USD`,
          data: [],
          tension: 0.3,
          borderColor: "#56d8ff",
          backgroundColor: "rgba(86, 216, 255, 0.12)",
          fill: true,
          pointRadius: 0,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: "#92a0bf", maxRotation: 0 }, grid: { color: "rgba(148,163,184,0.08)" } },
        y: { ticks: { color: "#92a0bf" }, grid: { color: "rgba(148,163,184,0.08)" } },
      },
    },
  });
  return charts[symbol];
}

function renderAlerts(alerts) {
  const container = document.getElementById("alerts-list");
  if (!alerts.length) {
    container.innerHTML = '<div class="list-item"><div><div class="title">Aucune alerte active</div><small>Tout est calme pour l’instant.</small></div></div>';
    return;
  }
  container.innerHTML = alerts
    .filter((alert) => alert.status === "open")
    .map((alert) => {
      const direction = alert.alert_type === "below" ? "bad" : "good";
      return `
        <div class="list-item">
          <div>
            <div class="title">${alert.symbol} ${alert.alert_type === "below" ? "sous" : "au-dessus de"} ${formatPrice(alert.threshold)}</div>
            <small>Prix actuel: ${formatPrice(alert.price_usd)} · déclenchée ${formatTime(alert.triggered_at)}</small>
          </div>
          <strong class="${direction}">${alert.alert_type.toUpperCase()}</strong>
        </div>
      `;
    })
    .join("");
}

function renderThresholds(thresholds) {
  const container = document.getElementById("thresholds-list");
  if (!thresholds.length) {
    container.innerHTML = '<div class="list-item"><div><div class="title">Aucun seuil configuré</div><small>Utilise le formulaire pour en ajouter.</small></div></div>';
    return;
  }
  container.innerHTML = thresholds
    .map(
      (threshold) => `
      <div class="list-item">
        <div>
          <div class="title">${threshold.symbol}</div>
          <small>Bas: ${threshold.lower_threshold ?? "—"} · Haut: ${threshold.upper_threshold ?? "—"}</small>
        </div>
        <strong>${threshold.enabled ? "Actif" : "Désactivé"}</strong>
      </div>
    `,
    )
    .join("");
}

function updateCoinCard(coin) {
  const symbol = coin.symbol;
  document.getElementById(`name-${symbol}`).textContent = coin.name;
  document.getElementById(`price-${symbol}`).textContent = formatPrice(coin.price_usd);
  document.getElementById(`change-${symbol}`).textContent = formatChange(coin.change_24h);
  document.getElementById(`fetched-${symbol}`).textContent = `Dernière mise à jour: ${formatTime(coin.fetched_at)}`;

  const chart = ensureChart(symbol);
  const history = coin.history ?? [];
  chart.data.labels = history.map((row) => new Date(row.fetched_at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
  chart.data.datasets[0].data = history.map((row) => row.price_usd);
  chart.update("none");
}

async function fetchSnapshot() {
  const response = await fetch("/api/refresh", { headers: { Accept: "application/json" } });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
}

async function refreshDashboard() {
  const dot = document.getElementById("connection-dot");
  try {
    const snapshot = await fetchSnapshot();
    dot.classList.add("online");
    document.getElementById("last-refresh").textContent = `Dernière synchronisation: ${new Date().toLocaleTimeString("fr-FR")}`;
    snapshot.prices.forEach(updateCoinCard);
    renderAlerts(snapshot.alerts || []);
    renderThresholds(snapshot.thresholds || []);
  } catch (error) {
    console.error(error);
    dot.classList.remove("online");
    document.getElementById("last-refresh").textContent = "Échec de synchronisation — nouvelle tentative en cours";
  }
}

function bindThresholdForm() {
  const form = document.getElementById("threshold-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const formData = new FormData(form);
    const payload = {
      symbol: formData.get("symbol"),
      lower_threshold: formData.get("lower_threshold") ? Number(formData.get("lower_threshold")) : null,
      upper_threshold: formData.get("upper_threshold") ? Number(formData.get("upper_threshold")) : null,
      enabled: formData.get("enabled") === "on",
    };

    const response = await fetch("/api/thresholds", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      alert("Impossible d'enregistrer le seuil");
      return;
    }

    await refreshDashboard();
  });
}

async function boot() {
  SYMBOLS.forEach(ensureChart);
  bindThresholdForm();
  await refreshDashboard();
  setInterval(refreshDashboard, 15000);
}

window.addEventListener("DOMContentLoaded", boot);
