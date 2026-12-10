// Shows a thank-you after a coffee: on return from PayPal or a Razorpay page (?thanks=1),
// or when a reader who paid by UPI QR says so. Nothing is sent anywhere.
const dialog = document.getElementById("coffee-thanks");
const paid = document.getElementById("coffee-paid");
const close = document.getElementById("coffee-thanks-close");

function showThanks(trigger) {
  if (!dialog) return;
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
  dialog.dataset.returnFocus = trigger ? trigger.id : "";
}

if (dialog) {
  close?.addEventListener("click", () => dialog.close?.() ?? dialog.removeAttribute("open"));
  dialog.addEventListener("close", () => {
    const id = dialog.dataset.returnFocus;
    if (id) document.getElementById(id)?.focus();
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close?.();
  });
}

paid?.addEventListener("click", () => showThanks(paid));

const params = new URLSearchParams(location.search);
if (params.has("thanks")) {
  params.delete("thanks");
  const query = params.toString();
  history.replaceState(null, "", `${location.pathname}${query ? `?${query}` : ""}${location.hash}`);
  showThanks(null);
}
