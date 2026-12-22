/* PENDAY — auth-redirect.js
   Pages de connexion et d'inscription : si la personne est déjà connectée,
   on l'envoie directement sur l'accueil du site. */
(function () {
  "use strict";
  function go() {
    var Penday = window.Penday;
    if (!Penday || !Penday.auth) return;
    Penday.auth.me().then(function (user) {
      if (user) window.location.replace("pages/pulse.html");
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go);
  else go();
})();
