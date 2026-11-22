// Apply the saved theme before first paint (avoids a light/dark flash).
// Lives in its own file so the Content-Security-Policy can forbid inline scripts.
try {
  var t = JSON.parse(localStorage.getItem("theme") || "null");
  if (t === "light" || t === "dark") document.documentElement.dataset.theme = t;
} catch (e) {
  /* storage blocked: follow the OS theme */
}
