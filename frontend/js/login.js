// Login page. On success the server sets an HttpOnly session cookie, which this
// script never sees; it only moves on to the page the user wanted.

import { api } from "./api.js";
import { checkRequired, clearErrors, showErrors } from "./forms.js";

// Only allow going back to a page on this site, never to another domain
function nextPage() {
  const next = new URLSearchParams(location.search).get("next") ?? "/";
  return next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

const form = document.querySelector("#login-form");
form.elements.username.focus();

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearErrors(form);
  if (!checkRequired(form)) return;
  const submit = form.querySelector('button[type="submit"]');
  submit.disabled = true;
  try {
    await api("POST", "/auth/login", {
      username: form.elements.username.value.trim(),
      password: form.elements.password.value,
    });
    location.replace(nextPage());
  } catch (error) {
    showErrors(form, error, (e) =>
      e.status === 401 ? "Sai tên đăng nhập hoặc mật khẩu." : e.message,
    );
    form.elements.password.value = "";
    form.elements.password.focus();
    submit.disabled = false;
  }
});
