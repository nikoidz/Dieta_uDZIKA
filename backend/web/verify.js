"use strict";
let token = location.hash.slice(1);
history.replaceState(null, "", location.pathname);
const statusText = document.getElementById("status");
const confirmButton = document.getElementById("confirm");
if (/^[a-zA-Z0-9_-]{43}$/.test(token)) {
  confirmButton.disabled = false;
} else {
  statusText.textContent = "Otwórz pełny link z najnowszej wiadomości weryfikacyjnej.";
}
confirmButton.addEventListener("click", async () => {
  confirmButton.disabled = true;
  statusText.textContent = "Trwa potwierdzanie adresu…";
  try {
    const response = await fetch("/api/v1/auth/verify-email", {
      method: "POST",
      credentials: "omit",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({token}),
    });
    if (response.status === 204) {
      token = "";
      confirmButton.hidden = true;
      statusText.textContent = "Adres potwierdzony. Twoje konto jest aktywne. Możesz wrócić do aplikacji.";
    } else if (response.status === 422) {
      token = "";
      confirmButton.hidden = true;
      statusText.textContent = "Link jest nieważny, został już użyty lub wygasł. W razie potrzeby poproś w aplikacji o nową wiadomość.";
    } else if (response.status === 429) {
      statusText.textContent = "Zbyt wiele prób. Spróbuj ponownie później.";
      confirmButton.disabled = false;
    } else {
      throw new Error();
    }
  } catch {
    statusText.textContent = "Nie udało się potwierdzić wyniku. Sprawdź połączenie i spróbuj ponownie.";
    confirmButton.disabled = false;
  }
});
