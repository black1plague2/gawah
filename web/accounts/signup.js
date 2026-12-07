import { api, fail, me } from "/accounts/accounts.js";

const form = document.getElementById("form");
const msg = document.getElementById("msg");
me();

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = form.querySelector("button");
  button.disabled = true;
  const result = await api("POST", "/api/auth/signup", {
    factory_name: form.factory.value, name: form.name.value, email: form.email.value, password: form.password.value,
  });
  if (result.ok) {
    location.href = "/setup"; /* a brand-new factory has no stations yet */
  } else {
    fail(msg, result);
    button.disabled = false;
  }
});
