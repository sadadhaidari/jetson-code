import { invoke } from "@tauri-apps/api/core";

const dialog = document.querySelector<HTMLDialogElement>("#screenGuide")!;
const form = document.querySelector<HTMLFormElement>("#mountForm")!;
const input = (id: string) => document.querySelector<HTMLInputElement>("#" + id)!;
const position = input("lensPosition");
const diagonal = input("diagonal");
const gap = input("lensGap");
const align = document.getElementById("alignScreen")!;
let wasFullscreen = false;

function displayKey() {
  return "mount:" + screen.width + "x" + screen.height + "@" + window.devicePixelRatio;
}

function measurements() {
  const mm = diagonal.valueAsNumber * 25.4 / Math.hypot(screen.width, screen.height);
  const x = (position.valueAsNumber / 10000 - .5) * screen.width * mm;
  const halfHeight = screen.height * mm / 2;
  return [x, halfHeight + gap.valueAsNumber, halfHeight];
}

export function savedMount(): number[] | null {
  const data = localStorage.getItem(displayKey());
  return data ? JSON.parse(data).mount : null;
}

function refresh() {
  const [x, y] = measurements();
  const distance = Math.round(Math.abs(x));
  const side = distance === 0 ? "Centered" : distance + " mm " + (x > 0 ? "right" : "left");
  position.setAttribute("aria-valuetext", side);
  document.getElementById("lensLabel")!.style.left = "clamp(3rem, " + position.valueAsNumber / 100 + "%, 100% - 3rem)";
  document.getElementById("mountReadout")!.textContent = diagonal.validity.valid && gap.validity.valid
    ? side + ", " + Math.round(y) + " mm above center" : "Check the screen measurements.";
}

function showAdjustment() {
  align.textContent = savedMount() ? "Adjust Screen Center" : "Set Screen Center";
}
showAdjustment();
window.addEventListener("resize", () => {
  if (dialog.open) refresh();
  else showAdjustment();
});

align.onclick = async () => {
  try {
    wasFullscreen = await invoke<boolean>("screen_setup", { fullscreen: true });
  } catch {
    align.textContent = "Couldn’t Enter Full Screen. Retry";
    return;
  }
  const data = JSON.parse(localStorage.getItem(displayKey()) || "{}");
  position.value = data.position ?? "5000";
  diagonal.value = data.diagonal ?? "27";
  gap.value = data.gap ?? "0";
  dialog.showModal();
  refresh();
  position.focus();
};

form.oninput = refresh;
position.oninput = refresh;
document.getElementById("resetMount")!.onclick = () => {
  position.value = "5000";
  refresh();
};
document.getElementById("exitMount")!.onclick = () => dialog.close();
form.onsubmit = event => {
  event.preventDefault();
  localStorage.setItem(displayKey(), JSON.stringify({
    position: position.value, diagonal: diagonal.value, gap: gap.value, mount: measurements(),
  }));
  dialog.close();
};
dialog.onclose = () => {
  if (!wasFullscreen) void invoke("screen_setup", { fullscreen: false });
  showAdjustment();
  align.focus();
};
