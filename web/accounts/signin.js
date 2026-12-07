import { api, fail, me, notice } from "/accounts/accounts.js";
import { afterOwnerLogin } from "/accounts/redirect.js";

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
    const role = result.data && result.data.user ? result.data.user.role : null;
    let stationCount = null;
    if (role === "owner") {
      const stations = await api("GET", "/api/stations");
      if (stations.ok && Array.isArray(stations.data.stations)) stationCount = stations.data.stations.length;
    }
    location.href = afterOwnerLogin({ role, stationCount });
  } else {
    fail(msg, result);
    form.password.value = "";
    button.disabled = false;
  }
});
