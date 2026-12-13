import type { Decision } from "./flow";

const front = document.querySelector<HTMLCanvasElement>("#frontView")!;
const side = document.querySelector<HTMLCanvasElement>("#sideView")!;
let frame: Decision | null = null;
let screen: number[] | null = null;
let lamp = "rgb(255,247,232)";

// Project the same desk coordinates onto the front (X,Y) and side (Z,Y) planes.
// Panel size and support outline are schematic. Only the center travels.
function draw(canvas: HTMLCanvasElement, profile: boolean) {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  const c = canvas.getContext("2d")!;
  const ratio = Math.max(2,devicePixelRatio);
  if (canvas.width !== Math.round(w*ratio) || canvas.height !== Math.round(h*ratio)) {
    canvas.width = Math.round(w*ratio);
    canvas.height = Math.round(h*ratio);
  }
  c.setTransform(ratio,0,0,ratio,0,0);
  c.clearRect(0,0,w,h);
  const style = getComputedStyle(canvas);
  const color = (key:string) => style.getPropertyValue("--"+key).trim();
  const ink = color("ink"), sub = color("sub"), paper = color("sheet"), blue = color("blue");
  const k = Math.min((front.clientWidth-16)/835,(side.clientWidth-16)/1170,(h-22)/700);
  const origin = profile ? w/2-383*k : w/2+44*k;
  const X = (value:number) => origin + value*k;
  const Y = (value:number) => h-11-value*k;
  function line(x:number,y:number,x2:number,y2:number,stroke=ink,width=1,dash:number[]=[]){
    c.beginPath();
    c.moveTo(x,y);
    c.lineTo(x2,y2);
    c.lineWidth = width;
    c.strokeStyle = stroke;
    c.setLineDash(dash);
    c.stroke();
    c.setLineDash([]);
  }
  function text(value:string,x:number,y:number,fill=sub,align:CanvasTextAlign="center"){
    c.font = "500 " + (style.fontSize === "19px" ? 13 : 12) + "px Segoe UI, sans-serif";
    c.textAlign = align;
    c.textBaseline = "middle";
    c.lineWidth = 4;
    c.strokeStyle = paper;
    c.strokeText(value,x,y);
    c.fillStyle = fill;
    c.fillText(value,x,y);
  }
  function mark(x:number,y:number,r:number,fill=ink){
    c.beginPath();
    c.arc(x,y,r,0,Math.PI*2);
    c.fillStyle = fill;
    c.fill();
  }
  function arrow(x:number,y:number,x2:number,y2:number,stroke:string){
    line(x,y,x2,y2,stroke,1.3);
    const a = Math.atan2(y2-y,x2-x);
    for (const sign of [-1,1])
      line(x2,y2,x2-5*Math.cos(a+.48*sign),y2-5*Math.sin(a+.48*sign),stroke,1.3);
  }
  if (!frame || !screen || !frame.viewing || !frame.landmarks) {
    text(profile ? "No Desk Coordinates" : "No Screen Position",w/2,h/2);
    return;
  }
  const axis = profile ? 2 : 0;
  const x = X(screen[axis]), y = Y(screen[1]), base = Y(0);
  const half = (profile ? 12 : 267)*k;
  const top = y-150*k;
  const post = X(profile ? -90 : 0);
  const view = frame.viewing;
  const eyeX = X(view[axis]), eyeY = Y(view[1]);
  line(10,base,w-10,base,sub);
  // The fixed rail and carriage indicate screen travel without assuming joint angles.
  c.strokeStyle = sub;
  c.lineWidth = 1.2;
  c.strokeRect(post-4,y,8,base-y-5);
  if (profile) c.strokeRect(post-4,y-4,x-post+4,8);
  c.fillStyle = lamp;
  c.fillRect(post-76*k,base-5,152*k,5);
  c.strokeStyle = ink;
  c.strokeRect(post-76*k,base-5,152*k,5);
  const goal = frame.target ?? frame.bounded;
  const moving = frame.axis && frame.axis === (profile ? "z" : "x");
  const tx = goal && moving ? X(goal[axis]) : x;
  const ty = goal && frame.axis === "y" ? Y(goal[1]) : y;
  c.fillStyle = paper;
  c.fillRect(x-half,top,half*2,300*k);
  c.strokeStyle = ink;
  c.lineWidth = 1.6;
  c.strokeRect(x-half,top,half*2,300*k);
  if (!profile) {
    c.lineWidth = .8;
    c.strokeRect(x-half+3,top+3,half*2-6,300*k-6);
  }
  c.fillStyle = paper;
  c.lineWidth = 1.3;
  c.fillRect(x-7,top-7,14,7);
  c.strokeRect(x-7,top-7,14,7);
  mark(x,top-3.5,1.7);
  if (frame.axis && (tx!==x || ty!==y)) {
    c.strokeStyle = blue;
    c.setLineDash([4,3]);
    c.strokeRect(tx-half,ty-150*k,half*2,300*k);
    c.setLineDash([]);
    if (Math.abs(tx-x)>6) arrow(x,y+150*k+11,tx,y+150*k+11,blue);
    if (Math.abs(ty-y)>6) arrow(x+half+10,y,x+half+10,ty,blue);
  }
  if (profile) {
    const nose = frame.landmarks.nose;
    const left = frame.landmarks.left_shoulder, right = frame.landmarks.right_shoulder;
    if (!nose || !left || !right) return;
    const shoulderX = X((left[2]+right[2])/2), shoulderY = Y((left[1]+right[1])/2);
    // The head outline gives orientation. Only the eye, nose and shoulder marks are data.
    c.save();
    c.translate(eyeX,eyeY);
    c.scale(k,k);
    c.beginPath();
    c.moveTo(-6,-6);
    c.bezierCurveTo(-6,-116,159,-126,159,-4);
    c.quadraticCurveTo(159,54,110,78);
    c.lineTo(109,112);
    c.moveTo(53,114);
    c.lineTo(54,77);
    c.lineTo(11,76);
    c.lineTo(2,36);
    c.lineTo((X(nose[2])-eyeX)/k,(Y(nose[1])-eyeY)/k);
    c.lineTo(-6,-6);
    c.lineWidth=1.35/k;
    c.strokeStyle=ink;
    c.stroke();
    c.restore();
    c.strokeStyle = ink;
    c.lineWidth = 1.35;
    c.beginPath();
    c.moveTo(eyeX+109*k,eyeY+112*k);
    c.quadraticCurveTo(shoulderX+88*k,shoulderY-52*k,shoulderX+90*k,shoulderY+25*k);
    c.lineTo(shoulderX+95*k,base-4);
    c.moveTo(eyeX+53*k,eyeY+114*k);
    c.quadraticCurveTo(shoulderX-96*k,shoulderY-55*k,shoulderX-90*k,shoulderY+30*k);
    c.lineTo(shoulderX-74*k,base-4);
    c.stroke();
    line(eyeX,eyeY,shoulderX,shoulderY,sub,1,[2,3]);
    mark(shoulderX,shoulderY,2.7,blue);
    mark(X(nose[2]),Y(nose[1]),2.3,blue);
    line(x,eyeY,eyeX,eyeY,sub,1,[5,4]);
    line(x,y,eyeX,eyeY,ink,1.2);
    const angle = Math.atan2(y-eyeY,Math.hypot(eyeX-x,(view[0]-screen[0])*k));
    const radius = Math.min(53,(eyeX-x)*.32);
    c.beginPath();
    c.arc(eyeX,eyeY,radius,Math.PI-angle,Math.PI);
    c.strokeStyle = sub;
    c.lineWidth=1;
    c.stroke();
    text((angle*180/Math.PI).toFixed(1)+"°",eyeX-radius-17,eyeY-11,ink);
    const distance = Math.hypot(...view.map((v,i)=>v-screen![i]));
    text(Math.round(distance)+" mm",x+.42*(eyeX-x),y+.42*(eyeY-y),ink);
    text("Eye Level",x+1,eyeY-11,sub,"left");
    mark(eyeX,eyeY,2.8,blue);
    const bottom = base-17;
    line(x,y,x,bottom,sub,.9,[3,4]);
    line(eyeX,eyeY,eyeX,bottom,sub,.9,[3,4]);
    arrow(x,bottom,eyeX,bottom,sub);
    arrow(eyeX,bottom,x,bottom,sub);
    text("ΔZ "+Math.round(view[2]-screen[2])+" mm",(eyeX+x)/2,bottom,ink);
  } else {
    const dim = x-half-15;
    line(dim-5,y,x-half,y,sub);
    arrow(dim,base,dim,y,sub);
    arrow(dim,y,dim,base,sub);
    c.save();
    c.translate(dim,(y+base)/2);
    c.rotate(-Math.PI/2);
    text(Math.round(screen[1])+" mm",0,0,ink);
    c.restore();
    line(x,top-22,x,base-7,sub,.8,[5,4]);
    const labelY = Math.min(eyeY-8,top-17);
    line(eyeX,labelY,eyeX,y,sub,1,[2,3]);
    line(eyeX,labelY,eyeX+14,labelY,sub,1);
    mark(eyeX,labelY,2.4);
    text("Eye Axis",eyeX+17,labelY,sub,"left");
    text("ΔX "+Math.round(view[0]-screen[0])+" mm",x,y+20,ink);
  }
  line(x-6,y,x+6,y,ink);
  line(x,y-6,x,y+6,ink);
  mark(x,y,2);
}

function redraw() {
  draw(front,false);
  draw(side,true);
}
const resize = new ResizeObserver(redraw);
resize.observe(front);
resize.observe(side);
export function showMonitor(d:Decision|null,position:number[]|null,rgb:number[]) {
  frame = d;
  screen = position;
  lamp = "rgb("+rgb.join(",")+")";
  if (side.clientWidth) redraw();
}
