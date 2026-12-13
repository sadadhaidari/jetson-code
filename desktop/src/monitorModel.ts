import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { armPose, baseZ, lowerLength, panel, upperLength, type Point } from "./armGeometry";

const silver = new T.MeshStandardMaterial({ color: 0xd5dbe1, metalness: .32, roughness: .36 });
const rim = new T.MeshStandardMaterial({ color: 0x828c99, metalness: .45, roughness: .33 });
const rubber = new T.MeshStandardMaterial({ color: 0x262b32, roughness: .7 });
const graphite = new T.MeshStandardMaterial({ color: 0x434d5b, metalness: .25 });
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

function hinge(radius: number, width: number) {
  const joint = new T.Group();
  drum(joint, "x", radius, width, [0, 0, 0], silver);
  for (const side of [-1, 1]) {
    drum(joint, "x", radius - 3, 4, [side * width / 2, 0, 0], graphite);
    drum(joint, "x", radius - 6, 5, [side * (width / 2 + 2), 0, 0], rim);
    drum(joint, "x", radius - 8, 4, [side * (width / 2 + 4), 0, 0], silver);
    drum(joint, "x", 6, 2, [side * (width / 2 + 6), 0, 0], rim);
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

function placeLink(arm: T.Group, a: Point, b: Point, yaw: number) {
  arm.position.lerpVectors(new T.Vector3(...a), new T.Vector3(...b), .5);
  const forward = (b[0] - a[0]) * Math.sin(yaw) + (b[2] - a[2]) * Math.cos(yaw);
  arm.rotation.set(Math.atan2(forward, b[1] - a[1]), yaw, 0, "YXZ");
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
  drum(body, "y", 32, 74, [0, 0, -78], silver);
  for (const sign of [-1, 1]) {
    box(body, [14, 54, 58], [sign * 39, 0, -88], 7, silver);
    for (let i = 0; i < 14; i++) {
      box(body, [7, 19, 2], [sign * (100 + 10 * i), 99, -37], 1, graphite);
    }
  }
  const glass = new T.PlaneGeometry(width, height);
  const colors = [0x596879, 0x202b39, 0x202938, 0x101823].flatMap(c => new T.Color(c).toArray());
  glass.setAttribute("color", new T.Float32BufferAttribute(colors, 3));
  const face = new T.Mesh(glass, new T.MeshBasicMaterial({ vertexColors: true }));
  face.position.z = 1;
  body.add(face);
  box(body, [212, 4, 4], [0, -height / 2 - 4, 1], 2, led);
  return body;
}

export function buildMonitor(canvas: HTMLCanvasElement) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true });
  const scene = new T.Scene();
  const camera = new T.OrthographicCamera(-1, 1, 1, -1, 10, 5000);
  const key = new T.DirectionalLight(0xfffaf2, 2.5);
  key.position.set(4, 8, 5);
  const back = new T.DirectionalLight(0xd7e7ff, 1.8);
  back.position.set(-5, 3, -4);
  scene.add(key, back, new T.HemisphereLight(0xf4f8ff, 0x9ba6b9, 1.6));

  const foot = new T.Group();
  foot.position.z = baseZ;
  box(foot, [166, 14, 218], [0, 7, 0], 6, rubber);
  box(foot, [164, 49, 211], [0, 33, 0], 13, silver);
  box(foot, [130, 26, 5], [0, 31, 105], 2, graphite);
  box(foot, [98, 4, 3], [0, 31, 108], 1, led);
  drum(foot, "y", 63, 12, [0, 61, 0], rim);
  drum(foot, "y", 57, 7, [0, 70, 0], rubber);
  drum(foot, "y", 56, 22, [0, 83, 0], silver);

  const shadow = new T.Mesh(new T.PlaneGeometry(520, 580), new T.ShaderMaterial({
    transparent: true, depthWrite: false,
    vertexShader: "varying vec2 point; void main(){point=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0);}",
    fragmentShader: "varying vec2 point; void main(){vec2 d=point-0.5;gl_FragColor=vec4(0.06,0.10,0.16,0.32*exp(-dot(d,d)*20.0));}",
  }));
  shadow.rotation.x = -Math.PI / 2;
  foot.add(shadow);

  const column = new T.Group();
  box(column, [76, 1, 70], [0, .5, 0], .5, graphite);
  box(foot, [88, 76, 84], [0, 126, 0], 10, silver);
  box(foot, [90, 9, 86], [0, 157, 0], 4, rim);
  const shoulder = hinge(47, 97), elbow = hinge(48, 91), wrist = hinge(37, 68);
  const upper = link(upperLength, 58), lower = link(lowerLength, 70);
  const panelBody = display();
  scene.add(foot, column, lower, shoulder, elbow, upper, wrist, panelBody);

  let azimuth = 58, elevation = 14;
  let height = 500;
  function render() {
    const width = canvas.clientWidth, pixels = canvas.clientHeight;
    if (!width || !pixels) return;
    const ratio = width / pixels;
    const target = new T.Vector3(0, Math.max(370, (height + 176) / 2), -140);
    camera.position.setFromSphericalCoords(2200, (90-elevation)*Math.PI/180, azimuth*Math.PI/180).add(target);
    camera.lookAt(target);
    // Keep the desk still during seated moves. Zoom out only when a part
    // would leave the frame, including when viewing the rear or lifting high.
    camera.updateMatrixWorld();
    scene.updateMatrixWorld();
    const bounds = new T.Box3();
    const view = new T.Matrix4();
    const part = new T.Box3();
    scene.traverse(node => {
      if (!(node instanceof T.Mesh) || node === shadow) return;
      if (!node.geometry.boundingBox) node.geometry.computeBoundingBox();
      view.multiplyMatrices(camera.matrixWorldInverse, node.matrixWorld);
      bounds.union(part.copy(node.geometry.boundingBox).applyMatrix4(view));
    });
    const halfHeight = Math.max(446, -bounds.min.y + 33, bounds.max.y + 33,
      (Math.max(-bounds.min.x, bounds.max.x) + 33) / ratio);
    camera.left = -halfHeight * ratio;
    camera.right = -camera.left;
    camera.top = halfHeight;
    camera.bottom = -halfHeight;
    camera.updateProjectionMatrix();
    renderer.render(scene, camera);
  }

  function update(position: number[], color: number[]) {
    const pose = armPose(position);
    if (!pose) return;
    height = pose.screen[1];
    column.position.set(0, 88, baseZ);
    column.scale.y = pose.shoulder[1] - 88;
    shoulder.position.set(...pose.shoulder);
    elbow.position.set(...pose.elbow);
    wrist.position.set(...pose.wrist);
    shoulder.rotation.y = elbow.rotation.y = wrist.rotation.y = pose.yaw;
    placeLink(lower, pose.shoulder, pose.elbow, pose.yaw);
    placeLink(upper, pose.elbow, pose.wrist, pose.yaw);
    panelBody.position.set(...pose.screen);
    led.color.setRGB(color[0]/255, color[1]/255, color[2]/255, T.SRGBColorSpace);
    render();
  }

  const controls = document.querySelectorAll<HTMLButtonElement>("#angle button");
  function rotate(horizontal: number, vertical: number, view = "3D") {
    azimuth = horizontal;
    elevation = Math.max(0, Math.min(65, vertical));
    for (const button of controls) button.setAttribute("aria-pressed", String(button.textContent === view));
    render();
  }
  for (const button of controls) button.onclick = () => {
    const view = button.textContent!;
    if (view === "3D") rotate(58, 14);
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
  canvas.ondblclick = () => rotate(58, 14);
  canvas.onkeydown = event => {
    const keys: Record<string, number[]> = { ArrowLeft:[-10,0], ArrowRight:[10,0], ArrowUp:[0,5], ArrowDown:[0,-5] };
    if (event.key === "Home") rotate(58,14);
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
  canvas.addEventListener("webglcontextrestored", render);
  return update;
}
