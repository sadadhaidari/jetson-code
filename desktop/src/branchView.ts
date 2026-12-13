import type { Snapshot } from "./hub";
import type { Decision } from "./flow";
import { activeBranches, groups } from "./branches";

const list = document.getElementById("branchList")!;
const toggle = document.getElementById("branchToggle")!;
const map = document.getElementById("flowMap")!;
const trace = document.getElementById("runPath")!;
const rows = new Map<string, HTMLTableRowElement>();

for (const [name, source, branches] of groups) {
  const section = document.createElement("details");
  const title = document.createElement("summary");
  const tag = document.createElement("span");
  tag.textContent = source === "Design" ? "Design Only" : source;
  title.append(name, tag);
  const table = document.createElement("table");
  table.setAttribute("aria-label", name);
  table.innerHTML = "<thead><tr><th>Condition</th><th>Next Step</th></tr></thead>";
  const body = table.createTBody();
  for (const [key, condition, action] of branches) {
    const row = body.insertRow();
    row.insertCell().textContent = condition;
    row.insertCell().textContent = action;
    if (key) rows.set(key, row);
  }
  section.dataset.group = branches[0][0];
  section.append(title, table);
  list.append(section);
}

toggle.onclick = () => {
  const open = list.hidden;
  list.hidden = !open;
  map.hidden = trace.hidden = open;
  toggle.setAttribute("aria-expanded", String(open));
  toggle.textContent = open ? "Live Path" : "All Branches";
  if (open) {
    for (const section of list.querySelectorAll("details")) section.open = false;
    list.scrollTop = 0;
  } else {
    document.getElementById("follow")!.click();
  }
};

document.getElementById("viewOptions")!.onclick = () => {
  const id = map.querySelector(".step[aria-pressed=true]")?.id;
  if (!id) return;
  const posture = map.classList.contains("posturePath");
  const links: Record<string, string> = {
    sense:"off", verify:"off", position:posture ? "off" : "height",
    postureGate:posture ? "unknown" : "person_not_tracked",
    axis:posture ? "unknown" : "height", timing:posture ? "unknown" : "qualifying",
    hold:posture ? "off" : "person_not_tracked", wait:posture ? "unknown" : "qualifying",
    proposal:posture ? "unknown" : "height",
  };
  toggle.click();
  const section = list.querySelector<HTMLDetailsElement>(`[data-group="${links[id]}"]`)!;
  section.open = true;
  const summary = section.querySelector("summary")!;
  summary.focus({preventScroll:true});
  if (list.scrollHeight > list.clientHeight) {
    list.scrollTop += summary.getBoundingClientRect().top - list.getBoundingClientRect().top;
  } else summary.scrollIntoView({block:"start"});
};

let previous = new Set<string>();
export function showBranches(s: Snapshot, stage: number, decision?: Decision | null) {
  const current = activeBranches(s, stage, decision);
  const reminder = document.getElementById("reminder")!;
  if (!reminder.hidden && reminder.dataset.branch) current.add(reminder.dataset.branch);
  for (const [key, row] of rows) {
    if (previous.has(key) === current.has(key)) continue;
    row.classList.toggle("current", current.has(key));
    if (current.has(key)) row.setAttribute("aria-current", "true");
    else row.removeAttribute("aria-current");
  }
  previous = current;
}
