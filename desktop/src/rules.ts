import type { Decision } from "./flow";
import { CircleCheck, Clock3, TriangleAlert, createElement } from "lucide";

const gradeIcons = { Good: CircleCheck, Checking: Clock3, Bad: TriangleAlert };

export function showGrade(element: HTMLElement, label: string, grade?: keyof typeof gradeIcons) {
  if (element.dataset.grade === grade && element.textContent === label) return;
  element.textContent = label;
  if (grade === "Checking") element.title = "EAMA is checking how long the reading stays over the limit.";
  else element.removeAttribute("title");
  if (!grade) {
    delete element.dataset.grade;
    return;
  }
  element.dataset.grade = grade;
  const icon = createElement(gradeIcons[grade]);
  icon.setAttribute("aria-hidden", "true");
  element.prepend(icon);
}

const get = (id:string) => document.getElementById(id)!;
function row(parent: string, name: string, tip: string, count: number) {
  const tr = (get(parent) as HTMLTableSectionElement).insertRow();
  const button = document.createElement("button");
  button.className = "rule";
  button.textContent = name;
  button.dataset.tip = tip;
  tr.insertCell().append(button);
  const cells = Array.from({length:count},()=>tr.insertCell());
  return {button,cells};
}
function set(el: Element, value: string) {
  if (el.textContent!==value) el.textContent=value;
}
const checks = [
  ["distance_mm","Viewing Distance","500–1,000 mm","Straight-line distance from the viewing point to the center of the display."],
  ["downward_angle_deg","Downward Angle","15–20°","How far below the horizontal line of sight the screen center sits."],
  ["screen_in_front","In Front","> 0 mm","The screen must be in front of the viewing point along the desk depth axis."],
  ["lateral_offset_mm","Side Offset","—","The side gap between the viewing point and the screen center. This tolerance comes from the setup."],
  ["screen_top_above_reference_mm","Top Edge","≤ 0 mm","The top edge should be at or below eye level."],
].map(([key,name,goal,tip])=>({key,goal,...row("screenRules",name,tip,3)}));

const axes = ["Side","Height","Depth"].map((name,i)=>({
  id:"xyz"[i], name, ...row("axisRules",name,"",4),
}));
const gates = ["Side Lean","Forward or Back"].map(name=>{
  const el=document.createElement("div");
  el.innerHTML="<b>"+name+"</b><span></span>";
  get("gates").append(el);
  return el.querySelector("span")!;
});
const mm = (n?: number|null) => n==null ? "—" : Number(n.toFixed(1))+" mm";

export function showRules(d: Decision|null) {
  let passed = 0, measured = 0;
  for (const {key,goal,cells} of checks) {
    const check = d?.placement?.[key];
    const value = check?.value;
    const status = check?.status;
    if (status === "pass") passed++;
    if (status === "pass" || status === "fail") measured++;
    set(cells[0],key==="downward_angle_deg" && value!=null ? value.toFixed(1)+"°" : mm(value));
    set(cells[1],key==="lateral_offset_mm" && d?.bands?.x ? "±"+mm(d.bands.x) : goal);
    if (status === "pass") showGrade(cells[2], "Pass", "Good");
    else if (status === "fail") showGrade(cells[2], "Adjust", "Bad");
    else showGrade(cells[2], "—");
  }
  set(get("placementStatus"),measured ? "Simulation ("+passed+" of "+measured+" Passed)" : "No Desk Data");
  for (const [i,{id,name,button,cells}] of axes.entries()) {
    const score = d?.scores?.[id];
    const limits = d?.limits?.[id];
    set(cells[0],mm(d?.error?.[i]));
    set(cells[1],score==null ? "—" : score.toFixed(2)+"×");
    set(cells[2],limits ? limits.join(" to ")+" mm" : "—");
    const lean = d?.posture === "forward_offset" || d?.posture === "backward_offset";
    const status = !d || score==null ? "—" : !d.enabled.includes(id) ? "Disabled" :
      d.axis===id ? "Selected" : d.posture==="side_offset" || (id==="z" && lean) ? "Blocked" :
      score<=1 ? "In Range" : d.screen?.[i]===d.bounded?.[i] ? "At Limit" : "Eligible";
    set(cells[3],status);
    button.dataset.tip = d?.bands?.[id] ?
      name + " score uses the absolute error minus " + mm(d.uncertainty[id]) + " of uncertainty, divided by " +
      mm(d.bands[id]) + ". The score must exceed 1. Desired position " + mm(d.desired?.[i]) +
      ". After travel limits " + mm(d.bounded?.[i]) + "." : "The desk reference and axis limits are unavailable.";
  }
  const side = d?.offset?.head_side_mm, forward = d?.offset?.head_forward_mm;
  set(gates[0],mm(side)+" (limit ±"+mm(d?.sideLimit)+"). A larger shift blocks all axes.");
  set(gates[1],mm(forward)+" (limit ±"+mm(d?.leanLimit)+"). A larger shift blocks depth.");
  if (!d?.sideLimit) for (const gate of gates) set(gate,"No Desk Reference");
  const bypass = d?.axis && d.scores && d.scores[d.axis] > 2;
  set(get("cooldown"),d?.cooldown ? bypass ? "Cooldown Bypassed" : d.cooldown.toFixed(1)+" s Cooldown" : "");
  set(get("timerRule"),"Hold one direction for 3 s. After a move, wait 5 s unless the selected score exceeds 2×.");
  const events = d?.rgb?.events ?? [];
  const reminder = events.map(key=>key === "alignment_reminder" ? "Side Alignment" : "Posture").join(", ");
  set(get("motorNote"), reminder ? reminder+" reminder active." :
    d?.target ? "Simulation only. The controller and route are unverified." : "");
}
