import * as T from "three";
import { armPose, panel } from "./armGeometry";
import { fadeTime, type Ghost } from "./monitor";

export function monitorTrail(canvas: HTMLCanvasElement) {
  const pen = canvas.getContext("2d")!;
  const previous = document.getElementById("previous")!;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let animation = 0;
  let views: { matrix: T.Matrix4; left: number; width: number }[] = [];
  let height = 0;

  function begin(width: number, pixels: number) {
    cancelAnimationFrame(animation);
    views = [];
    height = pixels;
    if (canvas.width !== width * 2 || canvas.height !== height * 2) {
      canvas.width = width * 2;
      canvas.height = height * 2;
      pen.setTransform(2, 0, 0, 2, 0, 0);
    }
  }

  function addView(camera: T.Camera, left: number, width: number) {
    const matrix = new T.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
    views.push({ matrix, left, width });
  }

  function draw(home: number[] | undefined, trail: Ghost[], screen: number[]) {
    const dark = document.documentElement.dataset.theme === "dark";
    function frame(now: number) {
      pen.clearRect(0, 0, canvas.width, height);
      const recent = trail.filter(g => now - g.time < fadeTime);
      previous.hidden = !home || !recent.length;
      if (!home) return;
      for (const { matrix, left, width } of views) {
        pen.save();
        pen.beginPath();
        pen.rect(left, 0, width, height);
        pen.clip();
        const project = (xyz: number[]) => {
          const p = new T.Vector3(...xyz).applyMatrix4(matrix);
          return [left + (1 + p.x) * width / 2, (1 - p.y) * height / 2] as const;
        };
        function outline(position: number[], opacity: number, origin = false) {
          const pose = armPose(position);
          if (!pose) return;
          const [x, y, z] = pose.screen;
          const w = panel.width / 2 + 7, h = panel.height / 2 + 8;
          pen.globalAlpha = opacity;
          pen.lineWidth = origin ? 1.6 : 2.2;
          pen.strokeStyle = origin ? (dark ? "#5be8d7" : "#007565") : (dark ? "#c5b8ff" : "#7051ba");
          pen.setLineDash(origin ? [5, 4] : []);
          pen.beginPath();
          pen.moveTo(...project([x - w, y - h, z]));
          pen.lineTo(...project([x + w, y - h, z]));
          pen.lineTo(...project([x + w, y + h, z]));
          pen.lineTo(...project([x - w, y + h, z]));
          pen.closePath();
          if (origin) {
            pen.save();
            pen.lineWidth = 3.6;
            pen.strokeStyle = dark ? "#162632" : "#ffffff";
            pen.stroke();
            pen.restore();
          }
          pen.moveTo(...project(pose.shoulder));
          pen.lineTo(...project(pose.elbow));
          pen.lineTo(...project(pose.wrist));
          pen.lineTo(...project(pose.swivel));
          pen.stroke();
          if (origin) {
            const [cx, cy] = project(pose.screen);
            pen.beginPath();
            pen.setLineDash([]);
            pen.globalAlpha = 1;
            pen.lineWidth = 2;
            pen.moveTo(cx - 6, cy);
            pen.lineTo(cx + 6, cy);
            pen.moveTo(cx, cy - 6);
            pen.lineTo(cx, cy + 6);
            pen.stroke();
          }
        }
        for (const ghost of recent) {
          const remaining = 1 - (now - ghost.time) / fadeTime;
          outline(ghost.position, reduced.matches ? .5 : .85 * remaining);
        }
        outline(home, .62, true);
        const origin = armPose(home), current = armPose(screen);
        if (origin && current) {
          const [x, y] = project(origin.screen);
          const [cx, cy] = project(current.screen);
          const distance = Math.hypot(cx - x, cy - y);
          if (distance > 3) {
            pen.translate(x, y);
            pen.rotate(Math.atan2(cy - y, cx - x));
            pen.globalAlpha = 1;
            pen.fillStyle = pen.strokeStyle;
            pen.beginPath();
            pen.moveTo(0, 0);
            pen.lineTo(distance, 0);
            pen.stroke();
            pen.beginPath();
            pen.moveTo(distance, 0);
            pen.lineTo(distance - 5, -3);
            pen.lineTo(distance - 5, 3);
            pen.fill();
          }
        }
        pen.restore();
      }
      if (recent.length && canvas.clientWidth) animation = requestAnimationFrame(frame);
    }
    frame(performance.now());
  }
  return { begin, addView, draw };
}
