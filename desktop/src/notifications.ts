import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { alertChecks, reminders, ReminderDelivery } from "./alerts";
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

const delivery = new ReminderDelivery();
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
  delivery.dismiss();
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
  const modes = rows.map(({ select }, i) => {
    const enabled = reminders[i].id === "break" ? value("interval") !== "0" : delay > 0;
    if (!enabled || select.value === "off") return "off";
    return value("alertSound") === "on" ? select.value : "text";
  });
  const { active: next, statuses, play } = delivery.update(checks, modes, now, setup);
  for (const [i, { rule, reading }] of checks.entries()) {
    const { row } = rows[i];
    setText(row.cells[1], modes[i] === "off" ? "—" : reading);
    setText(row.cells[2], statuses[i]);
    row.classList.toggle("notifying", next === rule);
  }
  if (play) void chime();
  const status = delivery.status(s, now);
  const message = next?.message ?? (testing ? "This is a test reminder." : status);
  const alert = !!next || testing;
  const desktop = value("desktopAlerts") === "on";
  const key = [message, desktop, next?.id].join();
  if (key === previous) return;
  previous = key;
  banner.dataset.branch = !next ? "" : next.id === "break" ? "breakDue" : "postureDue";
  setText(banner.querySelector("span")!, alert ? message : "");
  setText(get("delivery"), next?.message ?? "No reminder due.");
  banner.hidden = !alert || desktop;
  void invoke<boolean>("show_notification", { message: desktop ? message : status, alert: alert && desktop })
    .catch(() => false).then(shown => {
      if (!shown && key === previous && alert) banner.hidden = false;
    });
}

export function resetNotifications() {
  testing = false;
  delivery.reset();
  previous = "";
  updateNotifications({ state: "off" }, null, true);
}
