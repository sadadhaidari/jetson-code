import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { alertChecks, barLabel, reminders, type Reminder } from "./alerts";
import type { Snapshot } from "./hub";

const get = (id: string) => document.getElementById(id)!;
const value = (id: string) => (get(id) as HTMLSelectElement).value;
const banner = get("reminder");
const table = get("notificationRows") as HTMLTableSectionElement;
const rows = reminders.map(rule => {
  const label = document.createElement("label");
  const select = document.createElement("select");
  select.id = "notify" + rule.id;
  select.add(new Option("Sound and Text", "sound"));
  select.add(new Option("Text Only", "text"));
  select.add(new Option("Off", "off"));
  label.append(rule.name, select);
  get("alertTypes").append(label);
  const row = table.insertRow();
  row.insertCell().textContent = rule.name;
  row.insertCell();
  row.insertCell();
  return { select, row };
});

const dismissed = new Set<string>();
let active: Reminder | undefined;
let lastSound = -Infinity;
let playedFor: Reminder | undefined;
let previous = "";
let last: Snapshot = { state: "off" };
let remaining: number | null = null;
let lastUpdate = 0;

function setText(node: Element, text: string) {
  if (node.textContent !== text) node.textContent = text;
}

async function chime() {
  if (!await invoke<boolean>("play_chime").catch(() => false)) {
    get("soundIssue").hidden = false;
  } else get("soundIssue").hidden = true;
}
let testing = false;
get("previewSound").onclick = () => {
  testing = true;
  if (value("alertSound") === "on") void chime();
  updateNotifications(last, remaining, true);
  window.setTimeout(() => {
    testing = false;
    updateNotifications(last, remaining, true);
  }, 4000);
};

function dismiss() {
  testing = false;
  if (active) dismissed.add(active.id);
  updateNotifications(last, remaining, true);
}
get("dismiss").onclick = dismiss;
void listen("dismiss-notification", dismiss);

export function updateNotifications(s: Snapshot, seconds: number | null, force = false) {
  const now = performance.now();
  if (!force && now - lastUpdate < 130 && last.state === s.state && last.posture === s.posture &&
      last.readings?.cause === s.readings?.cause && remaining === seconds) return;
  last = s;
  remaining = seconds;
  lastUpdate = now;
  const delay = Number(value("remind"));
  const setup = !get("guide").hidden;
  const checks = alertChecks(s, delay, seconds);
  let next: Reminder | undefined;
  let audible = false;
  for (const [i, { rule, reading, due }] of checks.entries()) {
    const { select, row } = rows[i];
    const off = select.value === "off" || (rule.id === "break" ? value("interval") === "0"
      : rule.id !== "alignment" && !delay);
    if (!due && (rule.id !== "break" || seconds !== 0)) dismissed.delete(rule.id);
    let status = off ? "Off" : setup ? "Setup" : reading === "—" ? "No data" : "Waiting";
    if (!off && !setup && due) {
      if (dismissed.has(rule.id)) status = "Dismissed";
      else if (next) status = "Queued";
      else {
        next = rule;
        audible = select.value === "sound" && value("alertSound") === "on";
        status = audible && (next === active ? next === playedFor : now - lastSound >= 30000) ? "Sound and Text" : "Text Only";
      }
    }
    setText(row.cells[1], off ? "—" : reading);
    setText(row.cells[2], status);
    row.classList.toggle("notifying", next === rule);
  }
  if (next !== active) playedFor = undefined;
  if (next && audible && next !== active && now - lastSound >= 30000) {
    lastSound = now;
    playedFor = next;
    void chime();
  }
  active = next;
  const message = next?.message ?? (testing ? "This is a test reminder." : barLabel(s));
  const alert = !!next || testing;
  const desktop = value("desktopAlerts") === "on";
  const key = [message, desktop, next?.id].join();
  if (key === previous) return;
  previous = key;
  banner.dataset.branch = !next ? "" : next.id === "break" ? "breakDue" : "postureDue";
  setText(banner.querySelector("span")!, alert ? message : "");
  setText(get("delivery"), next?.message ?? "No reminder due.");
  banner.hidden = !alert || desktop;
  void invoke<boolean>("show_notification", { message: desktop ? message : barLabel(s), alert: alert && desktop })
    .catch(() => false).then(shown => {
      if (!shown && key === previous && alert) banner.hidden = false;
    });
}

export function resetNotifications() {
  testing = false;
  dismissed.clear();
  active = undefined;
  playedFor = undefined;
  previous = "";
  updateNotifications({ state: "off" }, null, true);
}
