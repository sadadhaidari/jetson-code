import { invoke } from "@tauri-apps/api/core";
import {
  createIcons, Activity, Camera, ChartNoAxesColumn, ChevronDown, Coffee, Crosshair, Ellipsis,
  Maximize2, Minimize2, Monitor, Pause, Play, ScanFace, Settings2, Square, Terminal,
  Move3d, Workflow, ListChecks, ListOrdered, RefreshCw, Download, Cable, PanelTop, X, Bell,
} from "lucide";
import { updateNotifications, resetNotifications } from "./notifications";
import { openGuide, leaveGuide } from "./guide";
import { trendPoints } from "./trend";
import { totals, isEvent, lengthOf, type Interval } from "./sessionStats";
import type { Snapshot } from "./hub";

createIcons({ icons: {
  Activity, Camera, ChartNoAxesColumn, ChevronDown, Coffee, Crosshair, Ellipsis,
  Maximize2, Minimize2, Monitor, Pause, Play, ScanFace, Settings2, Square, Terminal,
  Move3d, Workflow, ListChecks, ListOrdered, RefreshCw, Download, Cable, PanelTop, X, Bell,
} });

interface Timeline {
  started: number;
  elapsed: number;
  intervals: Interval[];
  samples: [number, number | null][];
}
const names: Record<string, string> = {
  aligned: "Aligned",
  reclined: "Reclined",
  checking: "Checking",
  slouch: "Slouching",
  forward: "Forward Shift",
  side: "Off-Center",
  pitch: "Head Pitch",
  roll: "Head Tilt",
  turn: "Head Turn",
  shoulders: "Shoulder Tilt",
  missing: "Untracked",
  paused: "Paused",
  setup: "Calibration",
};
const colors: Record<string, string> = {
  upright: "#247a66", aligned: "#278675", reclined: "#6982b4", checking: "#dba04d",
  slouch: "#c55b4f", forward: "#bc5263", side: "#7865b1", pitch: "#b35481",
  roll: "#996832", turn: "#4b6caa", shoulders: "#b35843", missing: "#a7adb6",
  paused: "#c8c9ce", setup: "#568fa6",
};
const byId = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const select = (id: string) => byId<HTMLSelectElement>(id);
const range = select("range");
const filter = select("filter");
const choice = select("sessionChoice");
const other = select("otherSession");
const cursor = byId<HTMLInputElement>("cursor");
const tracking = byId<HTMLButtonElement>("tracking-toggle");
const workspace = byId("workspace");
const points = byId<HTMLDetailsElement>("pointReadings");
let showPosturePoints = true;
let showCameraPoints = false;
const profile = select("profile");
const sessions = new Map<string, Timeline[]>();
let history: Timeline[] = [];
sessions.set("", history);
let session: Timeline | undefined;
let selected: Timeline | undefined;
let latest: Snapshot = { state: "off" };
let page = "overview";
let durations = false;
let inspected: Interval[] | undefined;
let tick: number | undefined;
let revision = 0;
let lastBreak = 0;
let breakRequested = false;
let updateHistory = () => {};
let remainingBreak: number | null = null;

function text(id: string, content: string) {
  const element = byId(id);
  if (element.textContent !== content) element.textContent = content;
}

function duration(seconds: number) {
  const mins = Math.floor(seconds / 60);
  if (!mins) return seconds + " s";
  return mins + " min" + (seconds % 60 ? " " + (seconds % 60) + " s" : "");
}

function clock(log: Timeline, second: number, precise = false) {
  return new Date(log.started + second * 1000).toTimeString().slice(0, precise ? 8 : 5);
}

function sessionName(log: Timeline) {
  const live = log === session && latest.state === "live";
  return (live ? "Live   " : "") + clock(log, 0, true) + " (" + duration(log.elapsed) + ")";
}

const tabs = Array.from(document.querySelectorAll<HTMLButtonElement>('header button[aria-controls]'));

function selectDetail(id: string) {
  workspace.dataset.detail = id;
  const monitor = byId("result");
  byId(id === "monitorPanel" ? "monitorPanel" : "drawingSlot").append(monitor);
  monitor.hidden = !["monitorPanel", "flow", "motionRules"].includes(id);
  if (id !== "flow" && !byId("follow").hidden) byId("follow").click();
  for (const tab of tabs) {
    const panel = byId(tab.getAttribute("aria-controls")!);
    const active = panel.id === id;
    if (active) {
      tab.setAttribute("aria-current", "page");
      document.querySelector("h1")!.textContent = tab.textContent;
    } else tab.removeAttribute("aria-current");
    panel.hidden = !active;
  }
}

for (const tab of tabs) {
  tab.onclick = () => go("flow", tab.getAttribute("aria-controls")!);
}

byId("setOrigin").onclick = () => {
  go("calibration");
  openGuide("flow");
};

byId("reviewPosture").onclick = () => {
  if (latest.posture === "uncalibrated") {
    go("calibration");
    openGuide();
  } else {
    go("flow", "postureScores");
  }
};

const navigation = byId("navigation");
function moveSelection() {
  const active = navigation.querySelector<HTMLElement>("[aria-current]");
  if (!active || !active.offsetWidth) return;
  navigation.style.setProperty("--tabX", active.offsetLeft + "px");
  navigation.style.setProperty("--tabWidth", active.offsetWidth + "px");
}
new ResizeObserver(moveSelection).observe(navigation);

function go(view: string, detail = "monitorPanel") {
  if (page === "calibration") leaveGuide();
  const compact = view === "overview";
  if (compact !== (page === "overview")) {
    void invoke("size_workspace", { compact }).catch(console.warn);
  }
  page = view;
  document.body.classList.toggle("compact", compact);
  document.querySelectorAll<HTMLButtonElement>("header button").forEach((button) => {
    if (button.dataset.view === view) {
      button.setAttribute("aria-current", "page");
      document.querySelector("h1")!.textContent = button.textContent;
    } else button.removeAttribute("aria-current");
  });
  byId<HTMLDetailsElement>("tools").open = false;
  if (view === "tracking" || view === "settings") document.querySelector("h1")!.textContent = view === "tracking" ? "Tracking Data" : "Settings";
  document.querySelector<HTMLElement>(".home")!.dataset.page = view;
  const preview = view === "overview" || view === "calibration" || view === "tracking" || view === "flow";
  workspace.hidden = !preview;
  workspace.classList.toggle("flowView", view === "flow");
  const inspector = byId("inspector");
  inspector.hidden = view !== "flow";
  // Posture has room beside the camera. Other views share the space below it.
  const besideCamera = view === "flow" && detail === "postureScores";
  if (besideCamera && points.parentElement !== inspector) {
    showCameraPoints = points.open;
    byId("postureScores").after(points);
    points.open = showPosturePoints;
  } else if (!besideCamera && points.parentElement === inspector) {
    showPosturePoints = points.open;
    byId("guideDistance").after(points);
    points.open = showCameraPoints;
  }
  byId("result").hidden = view !== "flow";
  if (view === "flow") {
    if (!byId("follow").hidden) byId("follow").click();
    selectDetail(detail);
  }
  byId("readout").hidden = view === "overview";
  byId(view === "overview" ? "currentState" : "readout").prepend(document.querySelector(".condition")!);
  setExpanded(false);
  document.querySelector<HTMLElement>(".transport")!.hidden = !preview;
  for (const id of ["history", "calibration", "settings", "tracking"])
    byId(id).hidden = id !== view;
  byId("currentState").hidden = !compact;
  if (view !== "tracking") byId<HTMLDetailsElement>("packets").open = false;
  if (view === "history") {
    byId<HTMLDetailsElement>("intervals").open = false;
    renderSessions();
  }
  if (view === "overview") renderOverview();
  if (!compact && !byId("navigation").contains(document.activeElement)) document.querySelector("h1")!.focus();
  moveSelection();
  window.scrollTo(0, 0);
}

const splitter = byId("splitter");
function setCameraWidth(percent: number) {
  const width = Math.min(58, Math.max(40, Math.round(percent)));
  workspace.style.setProperty("--cameraWidth", width + "%");
  splitter.setAttribute("aria-valuenow", String(width));
}
splitter.onpointerdown = event => {
  if (event.button === 0) splitter.setPointerCapture(event.pointerId);
};
splitter.onpointermove = event => {
  if (!splitter.hasPointerCapture(event.pointerId)) return;
  const rect = workspace.getBoundingClientRect();
  setCameraWidth(100 * (event.clientX - rect.left) / rect.width);
};
splitter.ondblclick = () => setCameraWidth(52);
splitter.onkeydown = event => {
  const width = Number(splitter.getAttribute("aria-valuenow"));
  const keys: Record<string, number> = { ArrowLeft:width-2, ArrowRight:width+2, Home:40, End:58, Enter:52 };
  if (event.key in keys) {
    event.preventDefault();
    setCameraWidth(keys[event.key]);
  }
};

function setExpanded(expanded: boolean) {
  workspace.classList.toggle("expanded", expanded);
  const button = byId("expand");
  button.title = expanded ? "Restore preview" : "Expand preview";
  button.setAttribute("aria-label", button.title);
  button.setAttribute("aria-pressed", String(expanded));
}

for (const button of document.querySelectorAll<HTMLButtonElement>("[data-view],[data-go]")) {
  button.onclick = () => {
    go(button.dataset.view ?? button.dataset.go!);
    if (button.id === "scoreSetup") openGuide("flow");
    else if (button.dataset.view === "calibration" && !latest.hasReference) openGuide();
  };
}
byId("expand").onclick = () => setExpanded(!workspace.classList.contains("expanded"));
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  setExpanded(false);
});

function format(value: number) {
  return Number(value.toFixed(1)) + "%";
}

export function showReading(snapshot: Snapshot) {
  if (breakRequested && snapshot.state === "paused" && session) {
    lastBreak = breakTime(session).spent;
    remainingBreak = null;
    breakRequested = false;
  }
  const stateChanged = latest.state !== snapshot.state;
  latest = snapshot;
  if (stateChanged) renderOverview();
  updateNotifications(snapshot, remainingBreak);
}

export function cancelBreak() {
  breakRequested = false;
}

export function stopTimeline() {
  cancelBreak();
  revision++;
  window.clearInterval(tick);
  if (session && session.elapsed > 0) {
    history.unshift(session);
    history.splice(12);
  }
  session = undefined;
  lastBreak = 0;
  remainingBreak = null;
  resetNotifications();
  renderOverview();
}

export function startTimeline() {
  const version = revision;
  async function refresh() {
    const result = await invoke<Timeline | null>("session_timeline").catch(() => null);
    if (version !== revision) return;
    if (latest.state === "failed" || latest.state === "off") window.clearInterval(tick);
    if (!result?.elapsed) return;
    if (session && result.elapsed < session.elapsed) return;
    const first = !session;
    if (session) Object.assign(session, result);
    else session = result;
    if (page === "history") {
      if (first) renderSessions();
      else updateHistory();
    }
    if (!first || page !== "history") renderOverview();
    const time = breakTime(result);
    remainingBreak = time.interval ? time.remaining : null;
    updateNotifications(latest, remainingBreak);
  }
  void refresh();
  tick = window.setInterval(refresh, 1000);
}

function breakTime(log: Timeline) {
  const interval = Number(select("interval").value) * 60;
  const spent = totals(log).tracked;
  return { interval, spent, remaining: Math.max(0, interval - (spent - lastBreak)) };
}

byId("editAlerts").onclick = () => {
  go("settings");
  byId<HTMLDetailsElement>("alertTypes").open = true;
  byId("alertTypes").scrollIntoView({ block: "nearest" });
};
byId("openLogic").onclick = () => go("flow", "notifications");
byId("breakAction").onclick = () => {
  if (!session || tracking.getAttribute("aria-disabled") === "true") return;
  breakRequested = latest.state !== "paused";
  byId<HTMLDetailsElement>("tools").open = false;
  tracking.click();
};

function renderOverview() {
  const log = session;
  const { interval, remaining } = log ? breakTime(log) : { interval: 0, remaining: 0 };
  const paused = latest.state === "paused";
  const off = !log || !["live", "paused"].includes(latest.state);
  text("breakInfo", paused || !interval ? "" : remaining ? "Break in " + Math.ceil(remaining / 60) + " min" : "Break Due");
  text("breakLabel", paused ? "Resume" : "Take a Break");
  byId("breakAction").classList.toggle("play", paused);
  document.querySelector<HTMLElement>(".breakRow")!.hidden = off || (!paused && !interval);
  byId<HTMLButtonElement>("breakAction").disabled = off;
  if (page !== "history") return;
  const report = selected;
  byId("noSession").hidden = !!report;
  byId("sessionStats").hidden = choice.hidden = !report;
  if (!report) return;
  const { tracked, aligned, seconds, longest, events, percent } = totals(report);
  const elapsed = report.elapsed;
  text("sessionTime", clock(report, 0, true) + " – " + clock(report, elapsed, true));
  text("totalTime", percent === null ? "—" : percent + "%");
  byId("postureRing").style.background = "conic-gradient(var(--green) " + (percent ?? 0) + "%, var(--fill) 0)";
  const stats = [
    ["Tracked Time", duration(tracked), "of " + duration(elapsed)],
    ["Time Aligned", tracked ? duration(aligned) : "—", "of tracked time"],
    ["Longest Stretch", tracked ? duration(longest) : "—", "continuously aligned"],
    ["Posture Events", tracked ? events.length : "—", tracked ? duration(seconds) + " in events" : "No readings"],
  ];
  byId("totals").innerHTML = stats
    .map(([label, value, note]) => `<div><span>${label}</span><strong>${value}</strong><span>${note}</span></div>`)
    .join("");
  byId("charts").hidden = !tracked;
  if (!tracked) return;
  drawBars();
  drawTrend();
}

function revealIntervals() {
  const log = byId<HTMLDetailsElement>("intervals");
  log.open = true;
  renderHistory();
  log.scrollIntoView({ block: "nearest" });
  filter.focus({ preventScroll: true });
}

function renderBreakdown(log?: Timeline) {
  const elapsed = log?.elapsed ?? 0;
  byId("clearFilter").hidden = filter.value === "all";
  const groups = new Map<string, number>();
  for (const row of log?.intervals ?? []) {
    const kind = row.kind;
    groups.set(kind, (groups.get(kind) ?? 0) + lengthOf(row));
  }
  const stops = log?.intervals.map(row =>
    colors[row.kind] + " " + row.start * 100 / elapsed + "% " + row.end * 100 / elapsed + "%"
  );
  byId("ribbon").style.background = stops?.length
    ? "linear-gradient(to right," + stops.join(",") + ")" : "var(--fill)";
  const legend = byId("legend");
  for (const item of Array.from(legend.children)) {
    if (!groups.has((item as HTMLElement).dataset.kind!)) item.remove();
  }
  for (const [kind, amount] of groups) {
    let button = legend.querySelector<HTMLButtonElement>('[data-kind="' + kind + '"]');
    if (!button) {
      button = document.createElement("button");
      button.dataset.kind = kind;
      button.innerHTML = `<i></i><span>${names[kind]}</span><b></b>`;
      button.querySelector("i")!.style.backgroundColor = colors[kind];
      button.onclick = () => {
        filter.value = filter.value === kind ? "all" : kind;
        revealIntervals();
      };
      legend.append(button);
    }
    button.setAttribute("aria-pressed", String(filter.value === kind));
    button.querySelector("b")!.textContent = duration(amount);
    button.title = duration(amount);
  }
}

byId("clearFilter").onclick = () => {
  filter.value = "all";
  renderHistory();
};

const canvas = byId<HTMLCanvasElement>("line");
const pen = canvas.getContext("2d")!;
let inspecting = false;
function drawTrend() {
  const log = selected;
  const width = canvas.clientWidth,
    height = canvas.clientHeight;
  if (!width || !height) return;
  const ratio = window.devicePixelRatio;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  pen.scale(ratio, ratio);
  const css = getComputedStyle(canvas);
  const color = (key: string) => css.getPropertyValue("--" + key).trim();
  const end = log?.elapsed ?? 0;
  const start = Math.max(0, end - (Number(range.value) || end));
  const samples = log?.samples.filter(([second]) => second >= start) ?? [];
  const ref = 0;
  const values = samples.flatMap(([, value]) => (value === null ? [] : [value]));
  pen.font = "14px " + css.fontFamily;
  pen.fillStyle = color("sub");
  cursor.disabled = !values.length;
  byId("hint").hidden = !inspecting || !values.length;
  if (!log || !values.length) {
    pen.textAlign = "center";
    pen.fillText("Waiting for readings", width / 2, height / 2);
    return;
  }
  const step = 5;
  const min = Math.floor(values.reduce((a, b) => Math.min(a, b), ref - step) / step) * step;
  const max = Math.ceil(values.reduce((a, b) => Math.max(a, b), ref + step) / step) * step;
  const x = (second: number) => 46 + ((width - 57) * (second - start)) / Math.max(1, end - start);
  const y = (value: number) => 12 + ((height - 43) * (max - value)) / (max - min);
  const activeBar = document.querySelector<HTMLButtonElement>(
    "#bars button:is(:hover,:focus-visible):enabled",
  );
  if (activeBar) {
    const from = Math.max(start, Number(activeBar.dataset.start));
    const to = Math.min(end, Number(activeBar.dataset.end));
    pen.fillStyle = color("fill");
    if (to > from) pen.fillRect(x(from), 12, Math.max(2, x(to) - x(from)), height - 43);
  }
  for (const value of [min, (min + max) / 2, max]) {
    pen.strokeStyle = color("line");
    pen.beginPath();
    pen.moveTo(46, y(value));
    pen.lineTo(width - 10, y(value));
    pen.stroke();
    pen.fillText(format(value), 0, y(value) + 4);
  }
  pen.fillText(clock(log, start, true), 46, height - 4);
  if (width > 340 && end - start > 2) {
    pen.textAlign = "center";
    const mid = Math.floor((start + end) / 2);
    pen.fillText(clock(log, mid, true), x(mid), height - 4);
  }
  pen.textAlign = "right";
  pen.fillText(clock(log, end, true), width - 8, height - 4);
  pen.setLineDash([4, 4]);
  pen.strokeStyle = color("sub");
  pen.beginPath();
  pen.moveTo(46, y(ref));
  pen.lineTo(width - 10, y(ref));
  pen.stroke();
  pen.setLineDash([]);
  pen.strokeStyle = color("plot");
  pen.lineWidth = 2;
  pen.beginPath();
  let connected = false;
  for (const [second, value] of trendPoints(samples, width - 57)) {
    if (value === null) {
      connected = false;
      continue;
    }
    if (connected) pen.lineTo(x(second), y(value));
    else pen.moveTo(x(second), y(value));
    connected = true;
  }
  // The latest marker uses the raw sample, even when the line is averaged.
  const last = samples.at(-1);
  if (connected && last && last[1] !== null) pen.lineTo(x(last[0]), y(last[1]));
  pen.stroke();
  cursor.max = String(end);
  cursor.min = String(start);
  if (!inspecting) cursor.value = String(end);
  const time = Number(cursor.value);
  const [second, value] = samples.reduce((near, next) =>
    Math.abs(next[0] - time) < Math.abs(near[0] - time) ? next : near,
  );
  const interval = log.intervals.find((row) => second <= row.end);
  const label =
    clock(log, second, true) +
    "   " +
    (value === null ? "Unavailable" : format(value)) +
    (interval ? " (" + names[interval.kind] + ")" : "");
  cursor.setAttribute("aria-valuetext", label);
  text("hint", label);
  if (inspecting) {
    pen.beginPath();
    pen.moveTo(x(second), 12);
    pen.lineTo(x(second), height - 31);
    pen.lineWidth = 1;
    pen.strokeStyle = color("sub");
    pen.stroke();
  }
  if (value !== null) {
    pen.fillStyle = color("plot");
    pen.beginPath();
    pen.arc(x(second), y(value), 4, 0, Math.PI * 2);
    pen.fill();
  }
}

new ResizeObserver(drawTrend).observe(canvas);
cursor.onpointermove = (event) => {
  inspecting = true;
  const fraction = (event.offsetX - 46) / (cursor.clientWidth - 57);
  cursor.value = String(Number(cursor.min) + fraction * (Number(cursor.max) - Number(cursor.min)));
  drawTrend();
};
cursor.oninput = cursor.onfocus = () => {
  inspecting = true;
  drawTrend();
};
cursor.onblur = cursor.onpointerleave = () => {
  inspecting = false;
  drawTrend();
};
range.onchange = () => {
  drawBars();
  drawTrend();
};

function drawBars() {
  const log = selected;
  const bars = byId("bars");
  const end = log?.elapsed ?? 0;
  const start = Math.max(0, end - (Number(range.value) || end));
  const events = log?.intervals.filter((row) => isEvent(row) && row.start >= start) ?? [];
  const key = byId("eventKey");
  if (!log || !events.length) {
    key.replaceChildren();
    bars.removeAttribute("title");
    bars.removeAttribute("aria-label");
    bars.innerHTML = '<p class="empty">No events in this interval</p>';
    return;
  }
  const bins: { rows: Interval[]; value: number; label: string }[] = [];
  if (durations) {
    for (const row of events.slice(-5))
      bins.push({ rows: [row], value: lengthOf(row), label: clock(log, row.start, true) });
  } else {
    const size = Math.ceil((end - start) / 4);
    for (let i = 0; i < 4; i++) {
      const from = start + i * size;
      if (from >= end) break;
      const rows = events.filter((row) => row.start >= from && row.start < from + size);
      bins.push({ rows, value: rows.length, label: clock(log, from, end - start < 240) });
    }
  }
  const kinds = new Set(bins.flatMap(bin => bin.rows.map(row => row.kind)));
  key.replaceChildren(...Array.from(kinds, kind => {
    const item = document.createElement("span");
    const swatch = document.createElement("i");
    swatch.className = "swatch";
    swatch.style.backgroundColor = colors[kind];
    item.append(swatch, names[kind]);
    return item;
  }));
  const max = Math.max(...bins.map((bin) => bin.value));
  const heading = durations ? "Duration in seconds, latest five events" : "Events by start time";
  bars.setAttribute("aria-label", heading);
  bars.title = heading;
  while (bars.children.length > bins.length || bars.firstElementChild?.className === "empty")
    bars.lastElementChild?.remove();
  bins.forEach(({ rows, value, label }, i) => {
    const button = (bars.children[i] as HTMLButtonElement) ?? document.createElement("button");
    if (!button.parentElement) bars.append(button);
    button.disabled = !value;
    const amount = value + (durations ? "s" : "");
    const segments = rows.map(
      (row, i) =>
        colors[row.kind] + " " + (100 * i) / rows.length + "% " + (100 * (i + 1)) / rows.length + "%",
    );
    const fill = segments.length ? "linear-gradient(to top," + segments.join(",") + ")" : "var(--line)";
    button.innerHTML = `<b>${amount}</b><i></i><span>${label}</span>`;
    const bar = button.querySelector("i")!;
    bar.style.height = (value / max) * 65 + "%";
    bar.style.background = fill;
    const size = Math.ceil((end - start) / 4);
    button.dataset.start = String(durations ? rows[0].start : start + i * size);
    button.dataset.end = String(durations ? rows[0].end : start + (i + 1) * size);
    button.onpointerenter = button.onpointerleave = button.onfocus = button.onblur = () => drawTrend();
    const title = durations
      ? names[rows[0].kind] + " for " + duration(value)
      : value + (value === 1 ? " event" : " events");
    button.title = title + " at " + label;
    button.setAttribute("aria-label", button.title);
    button.onclick = () => {
      inspected = rows;
      if (!filter.querySelector('[value="selected"]')) filter.add(new Option("Selected Events", "selected"));
      filter.value = "selected";
      revealIntervals();
    };
  });
}
for (const id of ["count", "duration"])
  byId(id).onclick = () => {
    durations = id === "duration";
    for (const name of ["count", "duration"]) byId(name).setAttribute("aria-pressed", String(id === name));
    drawBars();
  };

function renderSessions() {
  const logs = session ? [session, ...history] : [...history];
  choice.replaceChildren(...logs.map((log, i) => new Option(sessionName(log), String(i))));
  other.replaceChildren(...logs.map((log, i) => new Option(sessionName(log), String(i))));
  byId("compare").hidden = logs.length < 2;
  byId("comparison").hidden = true;
  function setLog(index: number) {
    selected = logs[index];
    const kinds = new Set(selected?.intervals.map((row) => row.kind));
    filter.replaceChildren(new Option("All Intervals", "all"), new Option("Posture Events", "events"));
    for (const key of kinds) filter.add(new Option(names[key], key));
    inspected = undefined;
    other.value = String(index === 0 ? 1 : 0);
    for (const entry of Array.from(other.options)) entry.disabled = entry.index === index;
    renderHistory();
    renderOverview();
    compare();
  }
  choice.onchange = () => setLog(choice.selectedIndex);
  filter.onchange = () => renderHistory();
  byId("compare").onclick = () => {
    byId("comparison").hidden = !byId("comparison").hidden;
    compare();
  };
  function compare() {
    const b = logs[other.selectedIndex];
    if (!selected || !b) return;
    const aStats = totals(selected),
      bStats = totals(b);
    const rows = [
      ["Session", clock(selected, 0, true), clock(b, 0, true)],
      ["Aligned", ...[aStats, bStats].map(s => s.percent == null ? "—" : s.percent + "%")],
      ["Tracked", duration(aStats.tracked), duration(bStats.tracked)],
      ["Events", aStats.events.length, bStats.events.length],
      ["Time in Events", duration(aStats.seconds), duration(bStats.seconds)],
    ];
    byId("compareTable").innerHTML = rows
      .map(([name, a, b]) => `<div><span>${name}</span><b>${a}</b><b>${b}</b></div>`)
      .join("");
  }
  updateHistory = () => {
    if (!session) return;
    choice.options[0].text = other.options[0].text = sessionName(session);
    if (selected === session) {
      const last = session.intervals.at(-1);
      if (last && !Array.from(filter.options).some((option) => option.value === last.kind)) {
        filter.add(new Option(names[last.kind], last.kind));
      }
      renderHistory(true);
    }
    if (!byId("comparison").hidden) compare();
  };
  other.onchange = compare;
  setLog(0);
}

function renderHistory(live = false) {
  const log = selected;
  const kind = filter.value;
  const rows =
    kind === "selected"
      ? log?.intervals.filter((row) => inspected?.some((event) => event.start === row.start))
      : log?.intervals.filter((row) => {
          if (kind === "events") return isEvent(row);
          return kind === "all" || row.kind === kind;
        });
  renderBreakdown(log);
  text("historyScope", log ? (rows?.length ?? 0) + " of " + log.intervals.length + (log.intervals.length === 1 ? " interval" : " intervals") : "No saved sessions");
  document.querySelector<HTMLElement>(".logHead")!.hidden = !rows?.length;
  if (!log || !rows?.length) {
    byId("historyList").innerHTML = '<p class="empty">No matching intervals</p>';
    return;
  }
  const list = byId("historyList");
  const update = (item: Element, row: Interval) => {
    item.querySelector("b")!.textContent = duration(lengthOf(row));
    item.querySelector(".end")!.textContent = clock(log, row.end, true);
  };
  const entry = (row: Interval) => {
    const item = document.createElement("div");
    item.dataset.start = String(row.start);
    item.innerHTML = `<span>${clock(log, row.start, true)}</span><span><i class="swatch"></i>${names[row.kind]}</span><span class="end"></span><b></b>`;
    item.querySelector("i")!.style.backgroundColor = colors[row.kind];
    update(item, row);
    return item;
  };
  if (live && list.firstElementChild instanceof HTMLElement) {
    const first = list.firstElementChild;
    const index = rows.findIndex((row) => String(row.start) === first.dataset.start);
    if (index >= 0) {
      update(first, rows[index]);
      for (const row of rows.slice(index + 1)) list.prepend(entry(row));
      return;
    }
  }
  list.replaceChildren(...[...rows].reverse().map(entry));
}

function preferences() {
  document.documentElement.dataset.theme = select("theme").value;
  document.documentElement.style.fontSize = select("size").value + "px";
  document.documentElement.classList.toggle("large", select("size").value === "19");
  updateNotifications(latest, remainingBreak, true);
  renderOverview();
}
const settings = document.querySelectorAll<HTMLSelectElement>("#settings select:not(#profile)");
const key = (id: string) => (profile.value ? profile.value + "." + id : id);
function restore() {
  for (const control of settings) {
    const saved = localStorage.getItem(key(control.id));
    control.selectedIndex = Array.from(control.options).findIndex((option) => option.defaultSelected);
    if (control.selectedIndex < 0) control.selectedIndex = 0;
    if (saved && Array.from(control.options).some((option) => option.value === saved)) control.value = saved;
  }
  preferences();
}
for (const control of settings) {
  control.onchange = () => {
    localStorage.setItem(key(control.id), control.value);
    if (control.id === "interval" && session) {
      const time = breakTime(session);
      remainingBreak = time.interval ? time.remaining : null;
    }
    preferences();
  };
}
const remove = byId<HTMLButtonElement>("removeProfile");
const namesInput = byId<HTMLInputElement>("name");
const profiles: Record<string, string> = JSON.parse(localStorage.getItem("profiles") ?? "{}");
for (const [id, name] of Object.entries(profiles)) profile.add(new Option(name, id));
function switchProfile() {
  document.dispatchEvent(new Event("profileChange"));
  if (!sessions.has(profile.value)) sessions.set(profile.value, []);
  history = sessions.get(profile.value)!;
  text("profileName", profile.selectedOptions[0].text);
  remove.hidden = !profile.value;
  remove.textContent = "Remove Profile";
  text("profileStatus", "Switching profiles starts a new session.");
  restore();
}
profile.onchange = switchProfile;
byId("newProfile").onsubmit = (event) => {
  event.preventDefault();
  const name = namesInput.value.trim();
  if (!name || Array.from(profile.options).some((item) => item.text.toLowerCase() === name.toLowerCase())) {
    text("profileStatus", "Choose a different name.");
    return;
  }
  const id = crypto.randomUUID();
  profiles[id] = name;
  localStorage.setItem("profiles", JSON.stringify(profiles));
  profile.add(new Option(name, id));
  profile.value = id;
  namesInput.value = "";
  switchProfile();
};
remove.onclick = () => {
  if (!profile.value) return;
  if (remove.textContent === "Remove Profile") {
    remove.textContent = "Confirm Removal";
    text("profileStatus", "This removes the profile, settings and session history.");
    return;
  }
  const id = profile.value;
  for (const control of settings) localStorage.removeItem(key(control.id));
  delete profiles[id];
  localStorage.setItem("profiles", JSON.stringify(profiles));
  profile.remove(profile.selectedIndex);
  profile.value = "";
  switchProfile();
  sessions.delete(id);
};
restore();
go("calibration");
openGuide();
