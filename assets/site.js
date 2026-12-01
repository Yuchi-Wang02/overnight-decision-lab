(() => {
  "use strict";
  const data = window.SNDK_RESEARCH;
  const map = document.getElementById("month-map");
  if (!data?.calibration?.months?.length) {
    map.textContent = "The historical data file could not be loaded.";
    return;
  }
  const c = data.calibration;
  const find = (id) => document.getElementById(id);
  const groupNames = { all: "All nights", event: "Event nights", ordinary: "Ordinary nights" };
  const outcomes = [["down", "Large decline"], ["flat", "Inside the band"], ["up", "Large rise"]];
  const state = { mode: "group", group: "all", month: c.months[0].month };
  function monthName(month, style = "long") {
    return new Intl.DateTimeFormat("en-US", { month: style, timeZone: "UTC" })
      .format(new Date(month + "-01T00:00:00Z"));
  }
  function make(tag, className, value) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (value !== undefined) el.textContent = value;
    return el;
  }
  function populateSelect() {
    const choices = state.mode === "month"
      ? c.months.map((m) => [m.month, monthName(m.month) + " 2026"])
      : c.groups.map((g) => [g.id, groupNames[g.id]]);
    find("slice-select").replaceChildren(...choices.map(([value, label]) => new Option(label, value)));
    find("slice-select").value = state[state.mode];
  }
  function renderSelection() {
    const monthView = state.mode === "month";
    const selected = monthView
      ? c.months.find((m) => m.month === state.month)
      : c.groups.find((g) => g.id === state.group);
    const name = monthView ? monthName(selected.month) + " 2026" : groupNames[selected.id];
    find("group-mode").setAttribute("aria-pressed", String(!monthView));
    find("month-mode").setAttribute("aria-pressed", String(monthView));
    find("sample-title").textContent = name;
    find("sample-size").textContent = selected.nights + " nights";
    const rows = outcomes.map(([key, label]) => {
      const share = selected[key] / selected.nights * 100;
      const row = make("div", "outcome-row");
      const heading = make("div", "row-heading");
      heading.append(make("span", "", label), make("span", "detail", selected[key] + " nights · " + share.toFixed(1) + "%"));
      const track = make("div", "bar-track");
      const bar = make("div", "bar " + key);
      bar.style.width = share + "%";
      track.setAttribute("aria-hidden", "true");
      track.append(bar);
      row.append(heading, track);
      return row;
    });
    find("outcome-plot").replaceChildren(...rows);
    const tails = selected.down + selected.up;
    find("reading-title").textContent = tails + (tails === 1 ? " large move" : " large moves");
    let note;
    if (monthView) {
      note = monthName(selected.month) + " contributed " + selected.eventNights + " event nights and "
        + selected.ordinaryNights + " ordinary nights. Dates are grouped by the session when the forecast would start.";
    } else if (selected.id === "event") {
      note = "Six CPI releases, six employment reports and two SNDK earnings announcements fell within the overnight windows.";
    } else if (selected.id === "ordinary") {
      note = "The historical calendar assigned these nights no SNDK earnings, CPI or U.S. employment report within the observation window.";
    } else {
      note = "The threshold is the 75th percentile of absolute overnight returns across the full historical sample. A move exactly at the boundary counts in its corresponding tail.";
    }
    find("sample-note").textContent = note;
    const benchmark = find("benchmark");
    if (monthView) {
      benchmark.replaceChildren(make("strong", "", "Shared threshold"), document.createTextNode(
        "All months use the same frozen boundary of ±" + c.thresholdPct.toFixed(2) + "%. Select an event group to see its probability benchmark."));
    } else {
      const p = selected.probPct;
      const note = selected.id === "all" ? "Overall historical probabilities" : "Smoothed group probabilities";
      benchmark.replaceChildren(make("strong", "", note), document.createTextNode(
        p.down.toFixed(1) + "% decline · " + p.flat.toFixed(1) + "% inside · " + p.up.toFixed(1) + "% rise."));
      if (selected.id !== "all") {
        benchmark.append(make("p", "", "Each group includes the equivalent of ten nights at the full-sample frequencies."));
      }
    }
    map.querySelectorAll(".map-row").forEach((button) => {
      if (monthView && button.dataset.month === state.month) button.setAttribute("aria-current", "true");
      else button.removeAttribute("aria-current");
    });
    find("plot-status").textContent = name + ", " + selected.nights + " nights. " + tails + " large moves.";
  }
  function setMode(mode, value) {
    state.mode = mode;
    if (value) state[mode] = value;
    populateSelect();
    renderSelection();
  }
  const maxNights = Math.max(...c.months.map((row) => row.nights));
  map.style.setProperty("--columns", maxNights);
  for (const month of c.months) {
    const button = make("button", "map-row");
    button.type = "button";
    button.dataset.month = month.month;
    button.setAttribute("aria-label", "Explore " + monthName(month.month) + ". " + month.nights + " nights, "
      + month.down + " large declines, " + month.flat + " inside the band, " + month.up + " large rises.");
    button.title = monthName(month.month) + " · " + month.down + " declines · " + month.flat + " inside · " + month.up + " rises";
    const tiles = make("span", "tiles");
    tiles.setAttribute("aria-hidden", "true");
    for (const [key] of outcomes) {
      for (let i = 0; i < month[key]; i++) tiles.append(make("span", "tile " + key));
    }
    button.append(make("span", "map-month", monthName(month.month, "short")), tiles, make("span", "map-count", month.nights));
    button.addEventListener("click", () => {
      setMode("month", month.month);
      const select = find("slice-select");
      select.focus({ preventScroll: true });
      find("calibration").scrollIntoView({ block: "start" });
    });
    map.append(button);
  }
  find("group-mode").addEventListener("click", () => setMode("group"));
  find("month-mode").addEventListener("click", () => setMode("month"));
  find("slice-select").addEventListener("change", (event) => {
    state[state.mode] = event.target.value;
    renderSelection();
  });
  const history = find("legacy-table");
  for (const method of data.legacy.methods) {
    const row = make("tr");
    const label = make("th", "method-name", method.label);
    label.scope = "row";
    row.append(label, make("td", "", method.hits + " / " + method.scored), make("td", "", method.hitPct.toFixed(1) + "%"));
    history.append(row);
  }
  populateSelect();
  renderSelection();
})();
