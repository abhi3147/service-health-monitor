(() => {
  const API_URL = (window.STATUS_API_BASE || "") + "/api/status";
  const REFRESH_MS = 15000;

  const BANNERS = {
    operational: "All systems operational",
    degraded: "Some services are degraded",
    partial_outage: "Partial outage",
    major_outage: "Major outage",
    no_data: "No services are being monitored yet",
  };
  const PILLS = { operational: "Operational", degraded: "Degraded", outage: "Outage", no_data: "No data" };

  const $ = (id) => document.getElementById(id);

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function fmtPct(value) {
    return value === null || value === undefined ? "—" : value.toFixed(value === 100 ? 0 : 2) + "%";
  }

  function fmtDate(iso) {
    return new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
  }

  function duration(startIso, endIso) {
    const seconds = Math.max(0, Math.round((new Date(endIso) - new Date(startIso)) / 1000));
    if (seconds < 60) return seconds + "s";
    if (seconds < 3600) return Math.round(seconds / 60) + "m";
    return (seconds / 3600).toFixed(1) + "h";
  }

  function barClass(uptime) {
    if (uptime === null) return "bar";
    if (uptime >= 99.9) return "bar up";
    if (uptime >= 99) return "bar minor";
    if (uptime >= 95) return "bar warn";
    return "bar down";
  }

  function renderService(service) {
    const card = el("article", "card");
    const head = el("div", "service-head");
    head.append(el("span", "service-name", service.name), el("span", "pill " + service.status, PILLS[service.status] || service.status));
    card.append(head);

    const bars = el("div", "bars");
    for (const day of service.history) {
      const bar = el("div", barClass(day.uptime));
      bar.title = day.date + " — " + (day.uptime === null ? "no data" : fmtPct(day.uptime) + " uptime");
      bars.append(bar);
    }
    card.append(bars);

    const legend = el("div", "bar-legend");
    legend.append(el("span", "", "90 days ago"), el("span", "", "Today"));
    card.append(legend);

    const stats = el("div", "stats");
    const pairs = [
      ["24h", fmtPct(service.uptime_24h)],
      ["7d", fmtPct(service.uptime_7d)],
      ["30d", fmtPct(service.uptime_30d)],
      ["Latency", service.latency_ms === null ? "—" : Math.round(service.latency_ms) + " ms"],
      ["SLO", service.slo_target + "%"],
    ];
    for (const [label, value] of pairs) {
      const item = el("span", "", label + " ");
      item.append(el("b", "", value));
      stats.append(item);
    }
    card.append(stats);
    return card;
  }

  function renderIncident(incident) {
    const item = el("li", "incident");
    const left = el("span");
    left.append(el("b", "", incident.service));
    item.append(left);
    const right = el("span", "muted");
    right.textContent = incident.resolved_at
      ? fmtDate(incident.started_at) + " · resolved after " + duration(incident.started_at, incident.resolved_at)
      : "since " + fmtDate(incident.started_at);
    item.append(right);
    return item;
  }

  function render(data) {
    const banner = $("banner");
    banner.className = "banner " + data.overall;
    banner.textContent = BANNERS[data.overall] || data.overall;
    $("updated").textContent = "Updated " + new Date(data.generated_at).toLocaleTimeString();

    $("services").replaceChildren(...data.services.map(renderService));

    const active = $("incident-list");
    active.replaceChildren(...data.active_incidents.map(renderIncident));
    $("incidents").classList.toggle("hidden", data.active_incidents.length === 0);

    const past = $("past-list");
    past.replaceChildren(...data.recent_incidents.map(renderIncident));
    $("past-empty").classList.toggle("hidden", data.recent_incidents.length > 0);
  }

  async function refresh() {
    try {
      const response = await fetch(API_URL, { cache: "no-store" });
      if (!response.ok) throw new Error("HTTP " + response.status);
      render(await response.json());
    } catch (error) {
      const banner = $("banner");
      banner.className = "banner no_data";
      banner.textContent = "Unable to load status right now";
    }
  }

  refresh();
  setInterval(refresh, REFRESH_MS);
})();
