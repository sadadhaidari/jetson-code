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
  const slim = get("verify").offsetTop > get("sense").offsetTop;
  for (const {from,to,line} of lines) {
    const a = get(from).getBoundingClientRect(), b = get(to).getBoundingClientRect();
    const posture = map.classList.contains("posturePath");
    const visible = to === "wait" ? from === (posture ? "axis" : "timing")
      : to !== "hold" || from !== "timing" || posture;
    line.style.display = visible ? "" : "none";
    if (!visible) continue;
    const end = outputs.includes(to);
    // On narrow windows the diagram turns 90 degrees.
    const across = slim ? end : !end;
    const x = a.right - box.left, y = a.bottom - box.top;
    const cx = x - a.width / 2, cy = y - a.height / 2;
    const left = b.left - box.left, top = b.top - box.top;
    const fraction = to === "wait" ? .72 : to === "hold" ? .34 : .5;
    if (across) {
      line.setAttribute("d",`M${x} ${cy}H${x+(left-x)*fraction}V${top+b.height/2}H${left-3}m-5 -4l5 4 -5 4`);
    } else {
      line.setAttribute("d",`M${cx} ${y}V${y+(top-y)*fraction}H${left+b.width/2}V${top-3}m-4 -5l4 5 4 -5`);
    }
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
      {boxShadow:"0 0 0 0 #3885ff00"},
      {boxShadow:"0 0 0 5px #3885ff4d",offset:.35},
      {boxShadow:"0 0 0 7px #3885ff00"},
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
  pulse();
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
    if (button && !button.classList.contains("step")) open(event);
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
