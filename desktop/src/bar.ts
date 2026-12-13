import { invoke } from "@tauri-apps/api/core";
import "./bar.css";

const bar = document.querySelector("main")!;
const motion = matchMedia("(prefers-reduced-motion: no-preference)");
const label = document.querySelector("span")!;
const restore = document.querySelector<HTMLButtonElement>("#restore")!;
const dismiss = document.querySelector<HTMLButtonElement>("#quiet")!;
restore.onclick = () => void invoke("restore_home");
dismiss.onclick = () => void invoke("dismiss_notification");
window.onkeydown = event => {
  if (event.key === "Escape") (dismiss.hidden ? restore : dismiss).click();
};

async function refresh() {
  try {
    const [message, alert] = await invoke<[string, boolean]>("bar_status");
    const text = message || "EAMA";
    if (label.textContent === text && dismiss.hidden === !alert) return;
    const width = bar.offsetWidth;
    for (const animation of bar.getAnimations()) animation.cancel();
    label.textContent = text;
    restore.setAttribute("aria-label", text + " Open EAMA");
    dismiss.hidden = !alert;
    document.body.classList.toggle("alerting", alert);
    if (message && motion.matches) {
      bar.animate([
        { width: width + "px" }, { width: bar.offsetWidth + "px" },
      ], { duration: 340, easing: "cubic-bezier(.2,.85,.32,1.06)" });
      label.animate([
        { opacity: 0, transform: "translateY(-4px)" }, { opacity: 1, transform: "none" },
      ], { delay: 65, duration: 200, fill: "backwards", easing: "ease-out" });
    }
  } finally {
    window.setTimeout(refresh, 250);
  }
}
void refresh();
