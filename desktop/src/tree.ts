const get = (id: string) => document.getElementById(id)!;
const map = get("flowMap");
const stages = ["sense","verify","position","postureGate","axis","timing"];
const outputs = ["hold","wait","proposal"];
const lines: {from:string; to:string; line:SVGPathElement}[] = [];
function connect(from: string, to: string) {
  const line = document.createElementNS("http://www.w3.org/2000/svg","path");
  get("routes").append(line);
  lines.push({from,to,line});
}
for (let i=0;i<stages.length-1;i++) {
  connect(stages[i],stages[i+1]);
  connect(stages[i],"hold");
}
connect("timing","hold");
connect("timing","wait");
connect("axis","wait");
connect("timing","proposal");

function drawRoutes() {
  const box = map.getBoundingClientRect();
  if (!box.width) return;
  const fork = get("timing").getBoundingClientRect().bottom - box.top + 6;
  for (const {from,to,line} of lines) {
    const a = get(from).getBoundingClientRect(), b = get(to).getBoundingClientRect();
    const posture = map.classList.contains("posturePath");
    const visible = to === "wait" ? from === (posture ? "axis" : "timing")
      : to !== "hold" || from !== "timing" || posture;
    line.style.display = visible ? "" : "none";
    if (!visible) continue;
    const tip = b.left - box.left + b.width / 2;
    const bottom = a.bottom - box.top;
    const center = a.top - box.top + a.height / 2;
    const lane = to === "hold" ? 3 : box.width - 3;
    const edge = (to === "hold" ? a.left : a.right) - box.left;
    const path = to === "hold" || to === "wait"
      ? "M" + edge + " " + center + "H" + lane + "V" + fork + "H" + tip
      : "M" + tip + " " + bottom;
    line.setAttribute("d", path + "V" + (b.top - box.top - 4) + "m-4 -5l4 5 4 -5");
  }
}
const resize = new ResizeObserver(drawRoutes);
for (const item of [map,...map.querySelectorAll<HTMLElement>(".step")]) resize.observe(item);

let route: string[] = [];
let last = "";
const trace = get("runPath") as HTMLButtonElement;
export function pulse(start = "") {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  for (const node of map.querySelectorAll(".step")) {
    for (const animation of node.getAnimations()) animation.cancel();
  }
  const path = !start ? route : route.includes(start) ? route.slice(route.indexOf(start)) :
    [start, ...lines.filter(edge => edge.from === start && !edge.line.style.display).map(edge => edge.to)];
  path.forEach((id,i) => {
    get(id).animate([
      {boxShadow:"0 0 0 0 #77736a00"},
      {boxShadow:"0 0 0 5px #77736a4d",offset:.35},
      {boxShadow:"0 0 0 7px #77736a00"},
    ],{duration:520,delay:i*175});
  });
}
trace.onclick = () => pulse();
export function tracePath(stage: number, outcome: string) {
  const key = map.className + stage + outcome;
  if (last === key) return;
  last = key;
  drawRoutes();
  route = outcome ? [...stages.slice(0,stage+1),outcome] : [];
  trace.disabled = !route.length;
  for (const id of [...stages,...outputs]) {
    const node = get(id);
    for (const animation of node.getAnimations()) animation.cancel();
    node.classList.toggle("passed",route.includes(id));
    node.classList.toggle("active",id===outcome);
  }
  for (const {from,to,line} of lines) {
    const taken = route.includes(from) && route[route.indexOf(from)+1] === to;
    line.classList.toggle("taken",taken);
    if (taken) get("routes").append(line);
  }
}

export function showTip() {
  const tip = get("flowTip");
  let anchor: HTMLElement | null = null;
  function hide() {
    anchor?.removeAttribute("aria-describedby");
    anchor = null;
    tip.hidden = true;
  }
  function open(event: Event) {
    const button = (event.target as HTMLElement).closest<HTMLElement>("[data-tip]");
    if (!button || button === anchor) return;
    hide();
    anchor = button;
    tip.textContent = button.dataset.tip!;
    button.setAttribute("aria-describedby",tip.id);
    tip.hidden = false;
    const r = button.getBoundingClientRect();
    const x = r.left + (r.width-tip.offsetWidth)/2;
    tip.style.left = Math.max(8,Math.min(x,innerWidth-tip.offsetWidth-8)) + "px";
    const y = r.top > tip.offsetHeight + 12 ? r.top - tip.offsetHeight - 9 : r.bottom + 9;
    tip.style.top = Math.max(8, Math.min(y, innerHeight - tip.offsetHeight - 8)) + "px";
  }
  document.addEventListener("pointerover",open);
  document.addEventListener("focusin",open);
  const lamp = get("lamp");
  new MutationObserver(() => {
    if (anchor === lamp) tip.textContent = lamp.dataset.tip!;
  }).observe(lamp, { attributes: true, attributeFilter: ["data-tip"] });
  document.addEventListener("click",event=>{
    const button = (event.target as HTMLElement).closest("[data-tip]");
    if (button && !button.matches(".step, #jointList button")) open(event);
    else hide();
  });
  document.addEventListener("pointerout",event=>{
    if (anchor && !anchor.contains(event.relatedTarget as Node)) hide();
  });
  document.addEventListener("focusout",hide);
  document.addEventListener("keydown",e=>{if (e.key==="Escape") hide();});
  window.addEventListener("scroll",hide);
  window.addEventListener("resize",hide);
}
