import { invoke } from "@tauri-apps/api/core";
import { changePreview } from "./hub";

const dialog = document.querySelector<HTMLDialogElement>("#signIn")!;
const form = document.querySelector<HTMLFormElement>("#loginForm")!;
const button = document.querySelector<HTMLButtonElement>("#loginSubmit")!;
const profile = document.querySelector<HTMLSelectElement>("#profile")!;
const choice = document.querySelector<HTMLSelectElement>("#loginProfile")!;
const input = (id: string) => document.querySelector<HTMLInputElement>("#" + id)!;
const host = input("hostName");
const user = input("sshUser");
const hint = document.getElementById("loginHint")!;
const connect = document.getElementById("connectMac")!;
let firstCheck = true;
let waiting = false;
let retry = 0;

function showLogin() {
  choice.replaceChildren(...Array.from(profile.options, o => new Option(o.text, o.value)));
  choice.add(new Option("New Profile…", "new"));
  choice.value = profile.value;
  document.getElementById("addUser")!.hidden = true;
  input("loginName").required = false;
  hint.textContent = "Join the same Tailscale network. Terminal will ask you to sign in.";
  dialog.showModal();
}

choice.onchange = () => {
  const add = choice.value === "new";
  document.getElementById("addUser")!.hidden = !add;
  input("loginName").required = add;
};
connect.onclick = () => {
  document.querySelector<HTMLDetailsElement>("#connection")!.open = false;
  showLogin();
};
document.getElementById("loginLater")!.onclick = () => dialog.close();
dialog.onclose = () => {
  clearTimeout(retry);
  waiting = false;
  button.disabled = false;
  host.disabled = user.disabled = choice.disabled = false;
  button.textContent = "Sign In with Terminal";
};

export function loginStatus(connected: boolean, issue: string | null) {
  connect.hidden = false;
  if (firstCheck && !connected && !dialog.open) showLogin();
  firstCheck = false;
  if (!waiting || !dialog.open) return;
  if (!connected) {
    if (issue?.includes("Jetson name")) hint.textContent = issue;
    return;
  }
  localStorage.setItem("jetsonHost", host.value.trim());
  localStorage.setItem("jetsonUser", user.value.trim());
  waiting = false;
  dialog.close();
  void changePreview(true);
}

export async function restoreLogin() {
  const saved = localStorage.getItem("jetsonHost");
  if (!saved) return;
  host.value = saved;
  user.value = localStorage.getItem("jetsonUser") || "eama";
  await invoke("jetson_login", { host: saved, user: user.value, signIn: false });
}

form.onsubmit = async event => {
  event.preventDefault();
  if (button.disabled) return;
  if (choice.value === "new") {
    input("name").value = input("loginName").value.trim();
    const before = profile.length;
    document.querySelector<HTMLFormElement>("#newProfile")!.requestSubmit();
    if (profile.length === before) {
      hint.textContent = "Choose another name or select an existing profile.";
      return;
    }
    choice.add(new Option(profile.selectedOptions[0].text, profile.value));
    choice.value = profile.value;
    document.getElementById("addUser")!.hidden = true;
    input("loginName").required = false;
  } else if (profile.value !== choice.value) {
    profile.value = choice.value;
    profile.dispatchEvent(new Event("change"));
  }
  button.disabled = true;
  try {
    await changePreview(false);
    await invoke("jetson_login", { host: host.value.trim(), user: user.value.trim(), signIn: true });
    if (!dialog.open) return;
    hint.textContent = "Finish signing in through Terminal. The camera opens when you connect.";
    waiting = true;
    host.disabled = user.disabled = choice.disabled = true;
    button.textContent = "Waiting for Terminal…";
    const deadline = Date.now() + 90000;
    const check = () => {
      if (!waiting) return;
      if (Date.now() >= deadline) {
        waiting = false;
        host.disabled = user.disabled = choice.disabled = false;
        button.textContent = "Try Again";
        button.disabled = false;
        hint.textContent = "Check the address and Terminal message, then try again.";
        return;
      }
      document.getElementById("refresh")!.click();
      retry = window.setTimeout(check, 2200);
    };
    check();
  } catch (error) {
    hint.textContent = String(error);
    button.disabled = false;
  }
};
