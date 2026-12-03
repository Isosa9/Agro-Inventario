// Registra el service worker para que la app funcione como PWA (instalable y con modo sin conexión).
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch((error) => {
      console.error("No se pudo registrar el service worker:", error);
    });
  });
}

// Evita registrar dos veces la misma venta por un doble clic o una conexión lenta.
// No desactiva el botón: así el navegador sigue enviando cuál botón se presionó.
document.addEventListener("submit", (evento) => {
  const formulario = evento.target;
  if (!formulario.matches("form[data-un-solo-envio]")) return;
  if (formulario.dataset.enviando) {
    evento.preventDefault();
    return;
  }
  formulario.dataset.enviando = "true";
});

// Al volver con el botón "Atrás", el navegador puede restaurar la página tal cual: se reactiva.
window.addEventListener("pageshow", () => {
  document.querySelectorAll("form[data-enviando]").forEach((formulario) => {
    delete formulario.dataset.enviando;
  });
});
