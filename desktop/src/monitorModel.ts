import { monitorTrail } from "./monitorTrail";
import type { Ghost } from "./monitor";
import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { armPose, baseZ, lowerLength, panel, shoulderHeight, swivelDepth, upperLength, wristLength, type Point } from "./armGeometry";
import { inkEdges, setPaper, sketch } from "./sketch";

const silver = sketch(.015);
const rim = sketch(.22);
const rubber = sketch(.65);
const graphite = sketch(.37);
const led = new T.MeshBasicMaterial({ color: 0xfff7e8 });

function box(parent: T.Object3D, size: Point, at: Point, radius: number, material: T.Material) {
  const part = new T.Mesh(new RoundedBoxGeometry(...size, 3, radius), material);
  part.position.set(...at);
  parent.add(part);
}

function drum(parent: T.Object3D, axis: "x" | "y" | "z", radius: number, width: number, at: Point, material: T.Material) {
  const part = new T.Mesh(new T.CylinderGeometry(radius, radius, width, 48), material);
  if (axis === "x") part.rotation.z = Math.PI / 2;
  if (axis === "z") part.rotation.x = Math.PI / 2;
  part.position.set(...at);
  parent.add(part);
}

function hinge(radius: number, width: number, marker: T.Material) {
  const joint = new T.Group();
  drum(joint, "x", radius, width, [0, 0, 0], silver);
  for (const side of [-1, 1]) {
    drum(joint, "x", radius - 3, 4, [side * width / 2, 0, 0], graphite);
    drum(joint, "x", radius - 5, 5, [side * (width / 2 + 2), 0, 0], marker);
    drum(joint, "x", radius - 10, 4, [side * (width / 2 + 4), 0, 0], silver);
    drum(joint, "x", 6, 2, [side * (width / 2 + 6), 0, 0], rim);
    box(joint, [3, 12, 5], [side * (width / 2 + 6), radius - 17, 0], 1, marker);
  }
  return joint;
}

function link(length: number, width: number) {
  const arm = new T.Group();
  box(arm, [width, length, width * .93], [0, 0, 0], 14, silver);
  box(arm, [width - 23, length - 80, 7], [0, 0, -width * .46], 3, graphite);
  for (const side of [-1, 1]) {
    box(arm, [3, length - 76, width * .45], [side * width / 2, 0, 0], 1, rim);
  }
  return arm;
}

function attachLink(parent: T.Group, length: number, width: number, next: T.Group) {
  const bar = link(length, width);
  bar.rotation.x = Math.PI / 2;
  bar.position.z = length / 2;
  next.position.z = length;
  parent.add(bar, next);
}

function display() {
  const body = new T.Group();
  const { width, height } = panel;
  box(body, [width + 14, height + 16, 23], [0, 0, -12], 7, rim);
  box(body, [width + 11, height + 13, 7], [0, 0, -3], 3, rubber);
  box(body, [width - 60, height - 62, 22], [0, 0, -26], 11, silver);
  box(body, [152, 152, 12], [0, 0, -40], 6, graphite);
  for (const x of [-50, 50]) for (const y of [-50, 50]) {
    drum(body, "z", 5, 5, [x, y, -48], rim);
  }
  // Swivel collar and mounting plate behind the glass.
  drum(body, "z", 47, 13, [0, 0, -52], rim);
  drum(body, "z", 40, 9, [0, 0, -62], rubber);

  for (const sign of [-1, 1]) {
    box(body, [14, 54, 58], [sign * 39, 0, -88], 7, silver);
    for (let i = 0; i < 14; i++) {
      box(body, [7, 19, 2], [sign * (100 + 10 * i), 99, -37], 1, graphite);
    }
  }
  const glass = new T.PlaneGeometry(width, height);
  const face = new T.Mesh(glass, sketch(.04));
  face.position.z = 1;
  body.add(face);
  box(body, [212, 4, 4], [0, -height / 2 - 4, 1], 2, led);
  return body;
}

export function buildMonitor(canvas: HTMLCanvasElement) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true });
  const scene = new T.Scene();
  const camera = new T.OrthographicCamera(-1, 1, 1, -1, 10, 5000);

  const foot = new T.Group();
  foot.position.z = baseZ;
  box(foot, [166, 14, 218], [0, 7, 0], 6, rubber);
  box(foot, [164, 49, 211], [0, 33, 0], 13, silver);
  box(foot, [130, 26, 5], [0, 31, 105], 2, graphite);
  box(foot, [98, 4, 3], [0, 31, 108], 1, led);
  drum(foot, "y", 63, 12, [0, 61, 0], rim);
  drum(foot, "y", 57, 7, [0, 70, 0], rubber);

  // Each motor turns everything downstream of its pivot.
  const markers = Array.from({ length: 5 }, () => new T.MeshBasicMaterial({ color: 0x364354 }));
  const base = new T.Group();
  base.position.y = 83;
  foot.add(base);
  drum(base, "y", 56, 22, [0, 0, 0], silver);
  box(base, [9, 16, 4], [0, 0, 56], 2, markers[0]);
  box(base, [86, shoulderHeight - 83, 82], [0, (shoulderHeight - 83) / 2, 0], 10, silver);
  box(base, [89, 8, 85], [0, 46, 0], 3, rim);
  const shoulder = hinge(50, 100, markers[1]);
  const elbow = hinge(46, 92, markers[2]);
  const wrist = hinge(37, 72, markers[3]);
  const swivel = new T.Group();
  shoulder.position.y = shoulderHeight - 83;
  base.add(shoulder);
  attachLink(shoulder, lowerLength, 70, elbow);
  attachLink(elbow, upperLength, 58, wrist);
  box(wrist, [48, 44, wristLength], [0, 0, wristLength / 2], 8, graphite);
  swivel.position.z = wristLength;
  wrist.add(swivel);
  drum(swivel, "y", 30, 82, [0, 0, 0], silver);
  drum(swivel, "y", 31, 8, [0, 34, 0], markers[4]);
  const panelBody = display();
  panelBody.position.z = swivelDepth;
  swivel.add(panelBody);
  inkEdges(foot);
  scene.add(foot);

  const joints = [base, shoulder, elbow, wrist, swivel];
  const pin = document.getElementById("jointPin")!;
  let selected = -1;
  let motion: number[] = [];
  const traces = monitorTrail(document.getElementById("armTrail") as HTMLCanvasElement);
  let home: number[] | undefined;
  let trail: Ghost[] = [];
  let both = true;
  let azimuth = 59, elevation = 12;
  let height = 500;
  let screen = [0, 300, 60];
  function render() {
    const width = canvas.clientWidth, pixels = canvas.clientHeight;
    if (!width || !pixels) return;
    traces.begin(width, pixels);
    const split = both ? Math.floor(width / 2) : 0;
    scene.updateMatrixWorld();
    renderer.setScissorTest(true);
    if (both) drawView(0, split, pixels, 0, 0);
    drawView(split, width - split, pixels, azimuth, elevation);
    traces.draw(home, trail, screen);
  }

  function drawView(left: number, width: number, pixels: number, angle: number, tilt: number) {
    renderer.setViewport(left, 0, width, pixels);
    renderer.setScissor(left, 0, width, pixels);
    const ratio = width / pixels;
    const target = new T.Vector3(0, Math.max(395, (height + 176) / 2), -140);
    camera.position.setFromSphericalCoords(2200, (90-tilt)*Math.PI/180, angle*Math.PI/180).add(target);
    camera.lookAt(target);
    // Keep the desk still during seated moves. Zoom out only when a part
    // would leave the frame, including when viewing the rear or lifting high.
    camera.updateMatrixWorld();
    const bounds = new T.Box3();
    const view = new T.Matrix4();
    const part = new T.Box3();
    scene.traverse(node => {
      if (!(node instanceof T.Mesh) || node.parent instanceof T.Mesh) return;
      if (!node.geometry.boundingBox) node.geometry.computeBoundingBox();
      view.multiplyMatrices(camera.matrixWorldInverse, node.matrixWorld);
      bounds.union(part.copy(node.geometry.boundingBox).applyMatrix4(view));
    });
    // Keep the reference and recent outlines in frame as well as the arm.
    for (const position of [...(home ? [home] : []), ...trail.map(g => g.position)]) {
      const pose = armPose(position);
      if (!pose) continue;
      const [x, y, z] = pose.screen;
      for (const dx of [-306, 306]) for (const dy of [-177, 177]) {
        bounds.expandByPoint(new T.Vector3(x + dx, y + dy, z).applyMatrix4(camera.matrixWorldInverse));
      }
      bounds.expandByPoint(new T.Vector3(...pose.elbow).applyMatrix4(camera.matrixWorldInverse));
    }
    const halfHeight = Math.max(448, -bounds.min.y + 33, bounds.max.y + 33,
      (Math.max(-bounds.min.x, bounds.max.x) + 33) / ratio);
    camera.left = -halfHeight * ratio;
    camera.right = -camera.left;
    camera.top = halfHeight;
    camera.bottom = -halfHeight;
    camera.updateProjectionMatrix();
    traces.addView(camera, left, width);
    setPaper(width, pixels);
    const dark = document.documentElement.dataset.theme === "dark";
    markers.forEach((material, i) => {
      const active = selected === i || Math.abs(motion[i] ?? 0) >= Math.PI / 3600;
      const blue = dark ? 0xfffbee : 0x201f1a;
      const ink = dark ? 0xc8c6be : 0x55544e;
      material.color.set(active ? blue : ink);
    });
    renderer.render(scene, camera);
    pin.hidden = selected < 0;
    if (selected >= 0) {
      const point = joints[selected].getWorldPosition(new T.Vector3()).project(camera);
      pin.style.left = left + (1 + point.x) * width / 2 + "px";
      pin.style.top = (1 - point.y) * pixels / 2 + "px";
      pin.textContent = "M" + (selected + 1);
    }
  }

  function update(position: number[], color: number[], motor: number, changes: number[], origin: number[] | undefined, ghosts: Ghost[]) {
    const pose = armPose(position);
    if (!pose) return;
    screen = position;
    home = origin;
    trail = ghosts;
    height = pose.screen[1];
    const [yaw, lift, bend, tilt, turn] = pose.angles;
    base.rotation.y = yaw;
    shoulder.rotation.x = -lift;
    elbow.rotation.x = -bend;
    wrist.rotation.x = -tilt;
    swivel.rotation.y = turn;
    selected = motor;
    motion = changes;
    led.color.setRGB(color[0]/255, color[1]/255, color[2]/255, T.SRGBColorSpace);
    render();
  }

  const controls = document.querySelectorAll<HTMLButtonElement>("#angle button");
  function rotate(horizontal: number, vertical: number, view = "Angle") {
    both = view === "Both";
    document.getElementById("viewNames")!.hidden = !both;
    azimuth = horizontal;
    elevation = Math.max(0, Math.min(65, vertical));
    for (const button of controls) button.setAttribute("aria-pressed", String(button.textContent === view));
    render();
  }
  for (const button of controls) button.onclick = () => {
    const view = button.textContent!;
    if (view === "Both" || view === "Angle") rotate(59, 12, view);
    else rotate(view === "Side" ? 90 : 0, 0, view);
  };
  let drag: {x:number; y:number} | null = null;
  canvas.onpointerdown = event => {
    if (event.button !== 0) return;
    canvas.setPointerCapture(event.pointerId);
    drag = {x:event.clientX, y:event.clientY};
  };
  canvas.onpointermove = event => {
    if (!drag) return;
    rotate(azimuth - (event.clientX - drag.x) * .55, elevation + (event.clientY - drag.y) * .45);
    drag = {x:event.clientX, y:event.clientY};
  };
  canvas.onlostpointercapture = () => { drag = null; };
  canvas.ondblclick = () => rotate(59, 12, "Both");
  canvas.onkeydown = event => {
    const keys: Record<string, number[]> = { ArrowLeft:[-10,0], ArrowRight:[10,0], ArrowUp:[0,5], ArrowDown:[0,-5] };
    if (event.key === "Home") rotate(59, 12, "Both");
    else if (keys[event.key]) rotate(azimuth + keys[event.key][0], elevation + keys[event.key][1]);
    else return;
    event.preventDefault();
  };
  const resize = new ResizeObserver(() => {
    if (!canvas.clientWidth || !canvas.clientHeight) return;
    renderer.setPixelRatio(2);
    renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);
    render();
  });
  resize.observe(canvas);
  new MutationObserver(render).observe(document.documentElement, { attributeFilter: ["data-theme"] });
  canvas.addEventListener("webglcontextrestored", render);
  return update;
}
