import { invoke } from "@tauri-apps/api/core";
import {
  createIcons,
  CircleUserRound,
  Monitor,
  Workflow,
  LayoutDashboard,
  ScanFace,
  History,
  Settings2,
  ChevronDown,
  ChevronRight,
  Terminal,
  Maximize2,
  ArrowUpRight,
} from "lucide";
import { trendPoints } from "./trend";
import type { Snapshot } from "./hub";

createIcons({
  icons: {
    CircleUserRound,
    Monitor,
    Workflow,
    LayoutDashboard,
    ScanFace,
    History,
    Settings2,
    ChevronDown,
    ChevronRight,
    Terminal,
    Maximize2,
    ArrowUpRight,
  },
});

type Source = "demo" | "webcam" | "camera";
type Interval = { kind: string; start: number; end: number };
interface Timeline {
  source: Source;
  started: number;
  elapsed: number;
  intervals: Interval[];
  samples: [number, number | null][];
}
const names: Record<string, string> = {
  demo: "Demo",
  webcam: "Webcam",
  camera: "OAK-D",
  upright: "Upright",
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
  upright: "#12896E", aligned: "#12896E", reclined: "#5982CA", checking: "#DA8C20",
  slouch: "#E56854", forward: "#C54258", side: "#795CC7", pitch: "#B44585",
  roll: "#936632", turn: "#5563AB", shoulders: "#AA514A", missing: "#98A5B6",
  paused: "#BBC1C9", setup: "#489AB1",
};
const eventKinds = ["slouch", "forward", "side", "pitch", "roll", "turn", "shoulders"];
const isEvent = (row: Interval) => eventKinds.includes(row.kind);
const lengthOf = (row: Interval) => row.end - row.start;
const byId = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const select = (id: string) => byId<HTMLSelectElement>(id);
const range = select("range");
const filter = select("filter");
const choice = select("sessionChoice");
const other = select("otherSession");
const cursor = byId<HTMLInputElement>("cursor");
const tracking = byId<HTMLButtonElement>("tracking-toggle");
const workspace = byId("workspace");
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
let lastReminder = "";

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
  return names[log.source] + " · " + clock(log, 0, true) + " · " + duration(log.elapsed);
}

const tabs = Array.from(document.querySelectorAll<HTMLButtonElement>("#ruleTabs button"));
function selectDetail(id: string) {
  if (id !== "flow" && !byId("follow").hidden) byId("follow").click();
  for (const tab of tabs) {
    const panel = byId(tab.getAttribute("aria-controls")!);
    const active = panel.id === id;
    tab.setAttribute("aria-selected", String(active));
    tab.tabIndex = active ? 0 : -1;
    panel.hidden = !active;
  }
}

tabs.forEach((tab, index) => {
  tab.onclick = () => selectDetail(tab.getAttribute("aria-controls")!);
  tab.onkeydown = (event) => {
    const keys: Record<string, number> = {
      ArrowLeft: (index + tabs.length - 1) % tabs.length,
      ArrowRight: (index + 1) % tabs.length,
      Home: 0,
      End: tabs.length - 1,
    };
    const next = tabs[keys[event.key]];
    if (!next) return;
    event.preventDefault();
    next.click();
    next.focus();
  };
});

byId("reviewPosture").onclick = () => {
  if (latest.posture === "uncalibrated") {
    go("calibration");
    byId("guided").click();
  } else {
    go("flow");
    selectDetail("postureScores");
    byId("tab-postureScores").focus();
  }
};

function go(view: string, kind = "all", rows?: Interval[]) {
  page = view;
  document.querySelectorAll<HTMLButtonElement>("nav button").forEach((button) => {
    if (button.dataset.view === view) {
      button.setAttribute("aria-current", "page");
      document.querySelector("h1")!.textContent = button.textContent;
    } else button.removeAttribute("aria-current");
  });
  byId<HTMLDetailsElement>("tools").open = false;
  if (view === "tracking") document.querySelector("h1")!.textContent = "Tracking Data";
  document.querySelector<HTMLElement>(".home")!.dataset.page = view;
  const preview = view === "overview" || view === "calibration" || view === "tracking" || view === "flow";
  workspace.hidden = !preview;
  workspace.classList.toggle("flowView", view === "flow");
  for (const id of ["devicePanel", "deviceBody", "result", "inspector"])
    byId(id).hidden = view !== "flow";
  if (view === "flow") {
    if (!byId("follow").hidden) byId("follow").click();
    selectDetail("flow");
  }
  byId("readout").hidden = view === "overview";
  byId(view === "overview" ? "currentState" : "readout").prepend(document.querySelector(".condition")!);
  setExpanded(false);
  document.querySelector<HTMLElement>(".source")!.hidden = !preview;
  document.querySelector<HTMLElement>(".transport")!.hidden = !preview;
  byId("devices").hidden = !preview || source() === "demo";
  for (const id of ["overview", "history", "calibration", "settings", "tracking"])
    byId(id).hidden = id !== view;
  byId("current").hidden = view !== "overview";
  if (view === "overview") renderOverview();
  if (view === "history") renderSessions(kind, rows);
  window.scrollTo(0, 0);
}

function setExpanded(expanded: boolean) {
  workspace.classList.toggle("expanded", expanded);
  const button = byId("expand");
  button.title = expanded ? "Restore preview" : "Expand preview";
  button.setAttribute("aria-label", button.title);
  button.setAttribute("aria-pressed", String(expanded));
}

for (const button of document.querySelectorAll<HTMLButtonElement>("[data-view],[data-go]")) {
  button.onclick = () => go(button.dataset.view ?? button.dataset.go!);
}
byId("expand").onclick = () => setExpanded(!workspace.classList.contains("expanded"));
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") setExpanded(false);
});

function source() {
  return document.querySelector<HTMLInputElement>("input[name=source]:checked")!.value as Source;
}

function position() {
  if (source() === "webcam")
    return { title: "Sideways Shift", unit: "%", low: -20, high: 20, ref: 0, scale: 1 };
  const scale = select("units").value === "cm" ? 10 : 1;
  if (source() === "camera")
    return { title: "Forward Shift", unit: select("units").value, low: -150, high: 150, ref: 0, scale };
  return { title: "Viewing Distance", unit: select("units").value, low: 500, high: 1000, ref: Math.hypot(650, 200), scale };
}

function format(value: number) {
  const { scale, unit } = position();
  return Number((value / scale).toFixed(1)) + (unit === "%" ? "" : " ") + unit;
}

export function showReading(snapshot: Snapshot) {
  if (breakRequested && snapshot.state === "paused" && session) {
    lastBreak = breakTime(session).spent;
    lastReminder = "";
    breakRequested = false;
  }
  latest = snapshot;
  const mode = source();
  const { title, low, high, ref } = position();
  const reading = snapshot.readings;
  const measurement = mode === "demo" ? reading?.distanceMm : mode === "webcam" ? reading?.side : reading?.forward;
  const value = snapshot.state === "live" ? measurement ?? null : null;
  text("measureTitle", title);
  text("chartTitle", title);
  text("referenceKey", (mode === "demo" ? "Target " : "Reference ") + format(ref));
  text("measureValue", value === null ? "—" : format(value));
  text(
    "measureStatus",
    value !== null
      ? (mode === "demo" ? "Target " : "Ref. ") + format(ref)
      : snapshot.posture === "uncalibrated"
        ? "Set reference"
        : "No reading",
  );
  const angle = (degrees?: number | null) =>
    degrees == null || snapshot.state !== "live" ? "—" : Number(degrees.toFixed(1)) + "°";
  text("tilt", angle(reading?.roll));
  text("shoulders", angle(reading?.shoulders));
  text("low", format(low));
  text("high", format(high));
  const pointer = document.querySelector<HTMLElement>(".gauge i")!;
  pointer.hidden = value === null;
  const percent = (n: number) => Math.min(100, Math.max(0, ((n - low) * 100) / (high - low))) + "%";
  if (value !== null) pointer.style.left = percent(value);
  document.querySelector<HTMLElement>(".gauge b")!.style.left = percent(ref);
  if (snapshot.state !== "live") byId("reminder").hidden = true;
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
  lastReminder = "";
  byId("reminder").hidden = true;
  renderOverview();
}

export function startTimeline() {
  const version = revision;
  async function refresh() {
    const result = await invoke<Timeline | null>("session_timeline").catch(() => null);
    if (!result || version !== revision || result.source !== source()) return;
    if (session && result.elapsed < session.elapsed) return;
    if (result.source === "demo") {
      for (const row of result.intervals) if (row.kind === "aligned") row.kind = "upright";
    }
    const first = !session;
    if (session) Object.assign(session, result);
    else session = result;
    if (page === "history") {
      if (first) renderSessions();
      else updateHistory();
    }
    if (page === "overview") renderOverview();
    checkReminders(result);
    if (latest.state === "failed" || latest.state === "off") window.clearInterval(tick);
  }
  void refresh();
  tick = window.setInterval(refresh, 1000);
}

function totals(log: Timeline) {
  const events = log.intervals.filter(isEvent);
  const seconds = events.reduce((sum, row) => sum + lengthOf(row), 0);
  const tracked = log.intervals
    .filter((row) => !["missing", "setup", "paused"].includes(row.kind))
    .reduce((sum, row) => sum + lengthOf(row), 0);
  return { events, seconds, tracked };
}

function breakTime(log: Timeline) {
  const interval = Number(select("interval").value) * 60;
  const spent = totals(log).tracked;
  return { interval, spent, remaining: Math.max(0, interval - (spent - lastBreak)) };
}

function checkReminders(log: Timeline) {
  const { interval, remaining } = breakTime(log);
  const last = log.intervals.at(-1);
  const delay = Number(select("remind").value);
  if (latest.state !== "live" || !latest.readings) {
    byId("reminder").hidden = true;
    return;
  }
  const due = interval && !remaining;
  const reminder = due
    ? "Break Due"
    : last && delay && isEvent(last) && lengthOf(last) >= delay
      ? names[last.kind] + " · Check your posture"
      : "";
  const key = due ? "break" : reminder + last?.start;
  if (!reminder) byId("reminder").hidden = true;
  else if (key !== lastReminder) {
    byId("reminder").querySelector("span")!.textContent = reminder;
    byId("reminder").hidden = false;
    lastReminder = key;
  }
}

byId("dismiss").onclick = () => (byId("reminder").hidden = true);
byId("breakAction").onclick = () => {
  if (!session || tracking.getAttribute("aria-disabled") === "true") return;
  breakRequested = latest.state !== "paused";
  tracking.click();
};

function renderOverview() {
  const log = session;
  const { events, seconds, tracked } = log ? totals(log) : { events: [], seconds: 0, tracked: 0 };
  const elapsed = log?.elapsed ?? 0;
  const { interval, remaining } = log ? breakTime(log) : { interval: 0, remaining: 0 };
  const paused = latest.state === "paused";
  const off = !log || !["live", "paused"].includes(latest.state);
  text("breakTitle", paused ? "Paused" : interval && !remaining ? "Break Due" : "Next Break");
  text("breakInfo", interval ? "Every " + duration(interval) : "Reminders off");
  text("minutes", interval ? String(Math.ceil(remaining / 60)) : "—");
  byId("breakUnit").hidden = !interval;
  byId("breakRing").title = interval ? duration(remaining) + " remaining" : "Reminders off";
  byId("breakRing").style.background =
    "conic-gradient(var(--plot) " + (interval ? 100 - (remaining * 100) / interval : 0) + "%,var(--fill) 0)";
  text("breakAction", paused ? "Resume" : "Take a Break");
  byId<HTMLButtonElement>("breakAction").disabled = off;
  text(
    "sessionTime",
    log
      ? clock(log, 0) +
          " – " +
          clock(log, elapsed) +
          (log.source === "demo" ? " · Includes 24 min of sample data" : "")
      : "No active session",
  );
  const stats = [
    ["Tracked Time", duration(tracked)],
    ["Posture Events", events.length],
    ["Time in Events", duration(seconds)],
    ["Longest Event", duration(events.reduce((max, row) => Math.max(max, lengthOf(row)), 0))],
  ];
  byId("totals").innerHTML = stats
    .map(([label, value]) => `<div><span>${label}</span><strong>${value}</strong></div>`)
    .join("");
  drawBars();
  drawTrend();
}

function renderBreakdown(log?: Timeline) {
  const elapsed = log?.elapsed ?? 0;
  byId("clearFilter").hidden = filter.value === "all";
  const groups = new Map<string, number>();
  for (const row of log?.intervals ?? []) {
    const kind = row.kind;
    groups.set(kind, (groups.get(kind) ?? 0) + lengthOf(row));
  }
  let start = 0;
  const slices = [];
  const legend = byId("legend");
  for (const item of Array.from(legend.children)) {
    if (!groups.has((item as HTMLElement).dataset.kind!)) item.remove();
  }
  for (const [kind, amount] of groups) {
    const end = start + (amount * 100) / Math.max(1, elapsed);
    const gap = groups.size === 1 ? 0 : Math.min(0.34, (end - start) / 5);
    slices.push(colors[kind] + " " + start + "% " + (end - gap) + "%", "var(--panel) 0 " + end + "%");
    start = end;
    let button = legend.querySelector<HTMLButtonElement>('[data-kind="' + kind + '"]');
    if (!button) {
      button = document.createElement("button");
      button.dataset.kind = kind;
      button.innerHTML = `<i></i><span>${names[kind]}</span><b></b>`;
      button.querySelector("i")!.style.backgroundColor = colors[kind];
      button.onclick = () => {
        filter.value = filter.value === kind ? "all" : kind;
        renderHistory();
      };
      legend.append(button);
    }
    button.setAttribute("aria-pressed", String(filter.value === kind));
    button.querySelector("b")!.textContent = duration(amount);
    button.title = duration(amount);
  }
  byId("postureRing").style.background = slices.length
    ? "conic-gradient(" + slices.join(",") + ")"
    : "var(--fill)";
  text("totalTime", elapsed < 60 ? String(elapsed) : String(Math.floor(elapsed / 60)));
  text("timeUnits", elapsed < 60 ? "seconds" : "minutes");
}

byId("clearFilter").onclick = () => {
  filter.value = "all";
  renderHistory();
};

const canvas = byId<HTMLCanvasElement>("line");
const pen = canvas.getContext("2d")!;
let inspecting = false;
function drawTrend() {
  const log = session;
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
  const { scale, unit, ref } = position();
  const values = samples.flatMap(([, value]) => (value === null ? [] : [value]));
  pen.font = "12px Segoe UI, sans-serif";
  pen.fillStyle = color("sub");
  cursor.disabled = !values.length;
  byId("hint").hidden = !inspecting || !values.length;
  if (!log || !values.length) {
    pen.textAlign = "center";
    pen.fillText("Waiting for readings", width / 2, height / 2);
    return;
  }
  const step = source() === "webcam" ? 5 : 20;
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
    pen.fillText(value / scale + " " + unit, 0, y(value) + 4);
  }
  pen.fillText(clock(log, start, true), 46, height - 4);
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
    " · " +
    (value === null ? "Unavailable" : format(value)) +
    (interval ? " · " + names[interval.kind] : "");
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
  const log = session;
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
      ? names[rows[0].kind] + " · " + duration(value)
      : value + (value === 1 ? " event" : " events");
    button.title = label + " · " + title;
    button.setAttribute("aria-label", button.title);
    button.onclick = () => go("history", "events", rows);
  });
}
for (const id of ["count", "duration"])
  byId(id).onclick = () => {
    durations = id === "duration";
    for (const name of ["count", "duration"]) byId(name).setAttribute("aria-pressed", String(id === name));
    drawBars();
  };

function renderSessions(kind = "all", rows?: Interval[]) {
  inspected = rows;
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
    if (rows) filter.add(new Option("Selected Events", "selected"));
    filter.value = rows ? "selected" : kind;
    other.value = String(index === 0 ? 1 : 0);
    for (const entry of Array.from(other.options)) entry.disabled = entry.index === index;
    renderHistory();
    compare();
  }
  choice.onchange = () => {
    kind = "all";
    rows = undefined;
    inspected = undefined;
    setLog(choice.selectedIndex);
  };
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
      ["Session", names[selected.source] + " · " + clock(selected, 0, true), names[b.source] + " · " + clock(b, 0, true)],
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
  text("historyScope", log ? (rows?.length ?? 0) + " of " + log.intervals.length + " intervals" : "No saved sessions");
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
  showReading(latest);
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
    lastReminder = "";
    byId("reminder").hidden = true;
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
  remove.textContent = "Remove profile";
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
  if (remove.textContent === "Remove profile") {
    remove.textContent = "Confirm removal";
    text("profileStatus", "This removes the profile, settings and session history.");
    return;
  }
  const id = profile.value;
  for (const control of settings) localStorage.removeItem(key(control.id));
  localStorage.removeItem("introSeen." + id);
  delete profiles[id];
  localStorage.setItem("profiles", JSON.stringify(profiles));
  profile.remove(profile.selectedIndex);
  profile.value = "";
  switchProfile();
  sessions.delete(id);
};
restore();
go("overview");
