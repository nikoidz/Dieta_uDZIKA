"use strict";
let token = location.hash.slice(1);
history.replaceState(null, "", location.pathname);
const form = document.getElementById("reset");
const statusText = document.getElementById("status");
const password = document.getElementById("password");
const repeat = document.getElementById("repeat");
const submit = form.querySelector("button");
if (/^[a-zA-Z0-9_-]{43}$/.test(token)) {
  form.hidden = false;
} else {
  statusText.textContent = "Otwórz pełny link z najnowszej wiadomości resetującej.";
}
form.addEventListener("submit", async event => {
  event.preventDefault();
  if (submit.disabled) return;
  const length = Array.from(password.value).length;
  if (length < 12 || length > 1024 || password.value !== repeat.value) {
    statusText.textContent = "Wpisz dwukrotnie takie samo hasło o długości od 12 do 1024 znaków.";
    return;
  }
  submit.disabled = true;
  statusText.textContent = "Zapisywanie hasła…";
  try {
    const response = await fetch("/api/v1/auth/reset-password", {
      method: "POST", credentials: "omit", redirect: "error", cache: "no-store",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({token, new_password: password.value}),
    });
    if (response.status === 204 || response.status === 422) {
      token = "";
      form.reset();
      form.hidden = true;
      statusText.textContent = response.status === 204
        ? "Hasło zostało zmienione. Wróć do aplikacji i zaloguj się nowym hasłem."
        : "Link jest nieważny, został już użyty lub wygasł. Poproś w aplikacji o nową wiadomość.";
    } else if (response.status === 429) {
      statusText.textContent = "Zbyt wiele prób. Spróbuj ponownie później.";
    } else {
      throw new Error();
    }
  } catch {
    statusText.textContent = "Nie udało się potwierdzić wyniku. Sprawdź połączenie.";
  } finally { submit.disabled = false; }
});
