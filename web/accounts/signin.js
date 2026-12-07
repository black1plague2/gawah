import { api, fail, me, notice } from "/accounts/accounts.js";

const form = document.getElementById("form");
const msg = document.getElementById("msg");
me();

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = form.querySelector("button");
  button.disabled = true;
  const result = await api("POST", "/api/auth/login", { email: form.email.value, password: form.password.value });
  if (result.ok) {
    notice(msg, "ok", "");
    location.href = "/team";
  } else {
    fail(msg, result);
    form.password.value = "";
    button.disabled = false;
  }
});
