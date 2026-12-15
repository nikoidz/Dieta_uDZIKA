"use strict";
const token = location.hash.slice(1);
history.replaceState(null, "", location.pathname);
const statusText = document.getElementById("status");
const field = document.getElementById("code");
if (/^[a-zA-Z0-9_-]{43}$/.test(token)) {
  field.value = token;
  document.getElementById("instructions").hidden = false;
} else {
  statusText.textContent = "Otwórz pełny link z najnowszej wiadomości dotyczącej zmiany adresu.";
}
document.getElementById("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(field.value);
    statusText.textContent = "Kod skopiowany.";
  } catch {
    field.select();
    statusText.textContent = "Kod zaznaczony. Skopiuj go do aplikacji.";
  }
});
