const token = location.hash.slice(1);
history.replaceState(null, "", location.pathname);
if (/^[A-Za-z0-9_-]{43}$/.test(token)) {
  document.getElementById("info").textContent = "W aplikacji Dieta Udzika zaloguj się na konto, na które wysłaliśmy ofertę. Na ekranie Start wybierz „Otwórz ofertę z e-maila” i wklej poniższy kod.";
  const field = document.getElementById("token");
  field.value = token;
  field.addEventListener("focus", () => field.select());
  document.getElementById("code").hidden = false;
}
