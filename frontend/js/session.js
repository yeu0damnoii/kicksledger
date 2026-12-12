// Shows who is logged in on the top bar, with a log-out button.
// Pages import this module; if nobody is logged in, api() sends them to the login page.

import { api } from "./api.js";

export async function showUser() {
  const me = await api("GET", "/auth/me");
  const who = document.createElement("div");
  who.className = "who";
  const name = document.createElement("span");
  name.textContent = me.username;
  const logout = document.createElement("button");
  logout.type = "button";
  logout.className = "linkish-inverse";
  logout.textContent = "Đăng xuất";
  logout.addEventListener("click", async () => {
    await api("POST", "/auth/logout");
    location.replace("/login.html");
  });
  who.append(name, logout);
  document.querySelector(".topbar").append(who);
}

showUser().catch(() => {});
