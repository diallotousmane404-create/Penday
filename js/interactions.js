/* ==========================================================================
   PENDAY — interactions.js
   Interactions transverses : apparition au défilement, notifications toast,
   boutons « bascule » (j'aime, enregistrer). Les états sont sauvegardés dans
   le stockage de DÉMONSTRATION (penday:demo:), jamais dans les vraies données.
   ========================================================================== */
(function () {
  "use strict";

  var Penday = (window.Penday = window.Penday || {});

  /* ---------- Toast ---------- */
  var region;

  function toast(message, isError) {
    if (!region) {
      region = document.createElement("div");
      region.className = "toast-region";
      region.setAttribute("role", "status");
      region.setAttribute("aria-live", "polite");
      document.body.appendChild(region);
    }
    var el = document.createElement("div");
    el.className = "toast" + (isError ? " toast--error" : "");
    el.innerHTML =
      '<svg class="icon" aria-hidden="true"><use href="#' + (isError ? "i-info" : "i-check") + '"></use></svg><span></span>';
    el.lastChild.textContent = message;
    region.appendChild(el);

    window.setTimeout(function () {
      el.classList.add("is-leaving");
      window.setTimeout(function () {
        if (el.parentNode) el.parentNode.removeChild(el);
      }, 220);
    }, 2400);
  }

  /* ---------- Apparition au défilement ---------- */
  function initReveal() {
    var items = Penday.qsa(".reveal");
    if (!items.length) return;

    if (!("IntersectionObserver" in window)) {
      items.forEach(function (el) { el.classList.add("is-visible"); });
      return;
    }
    var observer = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12, rootMargin: "0px 0px -40px 0px" }
    );
    items.forEach(function (el) { observer.observe(el); });
  }

  /* ---------- Boutons bascule (j'aime / enregistrer) ---------- */
  function renderToggle(btn, active) {
    btn.setAttribute("aria-pressed", String(active));
    var counter = btn.querySelector("[data-count]");
    if (counter) {
      var base = parseInt(btn.getAttribute("data-base"), 10) || 0;
      counter.textContent = base + (active ? 1 : 0);
    }
  }

  function initToggles() {
    Penday.qsa("[data-toggle]").forEach(function (btn) {
      var key = "toggle:" + btn.getAttribute("data-toggle");
      renderToggle(btn, Penday.demoStorage.get(key, false));

      btn.addEventListener("click", function () {
        var active = btn.getAttribute("aria-pressed") !== "true";
        renderToggle(btn, active);
        Penday.demoStorage.set(key, active);
        btn.classList.remove("is-popping");
        void btn.offsetWidth; // relance l'animation
        btn.classList.add("is-popping");
      });
    });
  }

  /* ---------- Actions de démonstration ---------- */
  function initDemoActions() {
    Penday.qsa("[data-demo-toast]").forEach(function (el) {
      el.addEventListener("click", function () {
        toast(el.getAttribute("data-demo-toast"));
      });
    });
  }

  /* ---------- Formulaires de connexion / inscription ----------
     1) validation dans le navigateur (confort de saisie) ;
     2) envoi au serveur PENDAY (server/app.py), qui revérifie tout.
     Si le serveur est injoignable, on l'indique sans rien simuler. */
  var EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
  var MIN_PASSWORD = 8;

  var validators = {
    name: function (value) {
      return value.trim().length >= 2 ? "" : "Saisissez votre nom complet (2 caractères minimum).";
    },
    email: function (value) {
      return EMAIL_RE.test(value.trim()) ? "" : "Saisissez une adresse e-mail valide.";
    },
    password: function (value) {
      return value.length ? "" : "Saisissez votre mot de passe.";
    },
    "new-password": function (value) {
      return value.length >= MIN_PASSWORD ? "" : "Le mot de passe doit contenir au moins " + MIN_PASSWORD + " caractères.";
    },
    confirm: function (value, form) {
      if (!value) return "Confirmez votre mot de passe.";
      var reference = form.querySelector('[data-validate="new-password"]');
      return reference && value === reference.value ? "" : "Les mots de passe ne correspondent pas.";
    }
  };

  /** Affiche ou efface le message d'erreur d'un champ. Retourne true si valide. */
  function validateField(input, form) {
    var check = validators[input.getAttribute("data-validate")];
    var message = check ? check(input.value, form) : "";
    var error = document.getElementById(input.id + "-error");

    input.setAttribute("aria-invalid", message ? "true" : "false");
    if (error) {
      error.textContent = message;
      error.hidden = !message;
    }
    return !message;
  }

  function initAuthForms() {
    Penday.qsa("[data-auth-form]").forEach(function (form) {
      var fields = Penday.qsa("[data-validate]", form);
      var notice = Penday.qs("[data-form-notice]", form);
      var noticeText = Penday.qs("[data-form-notice-text]", form);

      fields.forEach(function (input) {
        // Valide à la sortie du champ, puis en direct une fois l'erreur affichée
        input.addEventListener("blur", function () {
          if (input.value !== "") validateField(input, form);
        });
        input.addEventListener("input", function () {
          if (input.getAttribute("aria-invalid") === "true") validateField(input, form);
        });
      });

      // Afficher / masquer le mot de passe
      Penday.qsa("[data-toggle-password]", form).forEach(function (btn) {
        btn.addEventListener("click", function () {
          var input = btn.parentNode.querySelector("input");
          var show = input.type === "password";
          input.type = show ? "text" : "password";
          btn.setAttribute("aria-pressed", String(show));
          btn.setAttribute("aria-label", show ? "Masquer le mot de passe" : "Afficher le mot de passe");
          var use = btn.querySelector("use");
          if (use) use.setAttribute("href", show ? "#i-eye-off" : "#i-eye");
        });
      });

      function showNotice(message, isError) {
        if (!notice || !noticeText) return;
        noticeText.textContent = message;
        notice.classList.toggle("alert--error", !!isError);
        notice.setAttribute("role", isError ? "alert" : "status");
        notice.hidden = false;
      }

      function clearPasswords() {
        fields.forEach(function (input) {
          var kind = input.getAttribute("data-validate");
          if (kind === "password" || kind === "new-password" || kind === "confirm") input.value = "";
        });
      }

      form.addEventListener("submit", function (event) {
        event.preventDefault();
        if (notice) notice.hidden = true;

        var firstInvalid = null;
        fields.forEach(function (input) {
          if (!validateField(input, form) && !firstInvalid) firstInvalid = input;
        });
        if (firstInvalid) {
          firstInvalid.focus();
          return;
        }

        var submit = form.querySelector('[type="submit"]');
        if (submit.disabled) return; // évite le double envoi

        // La confirmation n'est vérifiée que dans le navigateur : on ne l'envoie pas.
        var payload = {};
        fields.forEach(function (input) {
          if (input.getAttribute("data-validate") !== "confirm") payload[input.name] = input.value;
        });

        submit.disabled = true;
        form.setAttribute("aria-busy", "true");

        fetch(form.getAttribute("data-endpoint"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify(payload)
        })
          .then(function (response) {
            return response
              .json()
              .catch(function () { return {}; })
              .then(function (body) { return { response: response, body: body }; });
          })
          .then(function (result) {
            var response = result.response;
            var body = result.body;

            if (response.ok) {
              clearPasswords();
              window.location.assign(form.getAttribute("data-success-url") || "index.html");
              return;
            }

            // Erreurs champ par champ renvoyées par le serveur (400, 409)
            var serverFields = body.fields || {};
            var firstField = null;
            fields.forEach(function (input) {
              var message = serverFields[input.name];
              var error = document.getElementById(input.id + "-error");
              if (!message || !error) return;
              input.setAttribute("aria-invalid", "true");
              error.textContent = message;
              error.hidden = false;
              if (!firstField) firstField = input;
            });
            if (firstField) {
              firstField.focus();
            } else if (body.error) {
              showNotice(body.error, true); // 401, 429, 500…
            } else {
              showNotice("Réponse inattendue du serveur (code " + response.status + ").", true);
            }
          })
          .catch(function () {
            showNotice(
              "Le serveur PENDAY est injoignable. Démarrez-le avec « python server/app.py », " +
                "puis ouvrez le site depuis http://localhost:5000.",
              true
            );
          })
          .then(function () {
            submit.disabled = false;
            form.removeAttribute("aria-busy");
          });
      });
    });
  }

  /* ---------- État de connexion (accueil) ----------
     Les éléments [data-auth-guest] ne s'affichent que si personne n'est connecté,
     les éléments [data-auth-user] que si quelqu'un l'est. Sans serveur, on reste
     en mode « invité ». */
  function initAuthState() {
    var guests = Penday.qsa("[data-auth-guest]");
    var users = Penday.qsa("[data-auth-user]");
    if ((!guests.length && !users.length) || !Penday.auth) return;

    Penday.auth.me().then(function (user) {
      if (!user) return;
      guests.forEach(function (el) { el.hidden = true; });
      users.forEach(function (el) { el.hidden = false; });
      Penday.qsa("[data-user-name]").forEach(function (el) { el.textContent = user.name; });
    });

    Penday.qsa("[data-logout]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        btn.disabled = true;
        Penday.auth.logout().then(function (ok) {
          if (ok) {
            window.location.reload();
          } else {
            btn.disabled = false;
            toast("Déconnexion impossible : le serveur est injoignable.", true);
          }
        });
      });
    });
  }

  /* ---------- Réel : lecture des vidéos verticales (pages/flash.html) ----------
     Une vidéo se lance (sans le son) quand elle est bien visible et s'arrête
     quand elle sort de l'écran. Un appui la met en pause ou la relance.
     Penday.reels.bind(éléments) branche aussi les vidéos ajoutées après coup
     (celles que js/flash.js reçoit du serveur). */
  var reelReduceMotion = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  var reelState = { items: [], soundOn: false, observer: null, started: false };

  function reelVideo(item) { return item.querySelector("video"); }

  function reelPlay(item) {
    var promise = reelVideo(item).play();
    // Le navigateur peut refuser la lecture : l'icône « lecture » reste affichée.
    if (promise && promise.catch) promise.catch(function () { item.classList.add("is-paused"); });
  }

  function reelApplySound() {
    reelState.items.forEach(function (item) {
      reelVideo(item).muted = !reelState.soundOn;
      var btn = item.querySelector("[data-reel-mute]");
      if (!btn) return;
      btn.setAttribute("aria-label", reelState.soundOn ? "Couper le son" : "Activer le son");
      var use = btn.querySelector("use");
      if (use) use.setAttribute("href", reelState.soundOn ? "#i-volume-2" : "#i-volume-x");
    });
  }

  function reelStart() {
    if (reelState.started) return;
    reelState.started = true;

    if ("IntersectionObserver" in window) {
      reelState.observer = new IntersectionObserver(
        function (entries) {
          entries.forEach(function (entry) {
            var item = entry.target;
            if (entry.isIntersecting) {
              item.dataset.visible = "1";
              if (!reelReduceMotion && !item.dataset.userPaused) reelPlay(item);
            } else {
              delete item.dataset.visible;
              delete item.dataset.userPaused;
              reelVideo(item).pause();
            }
          });
        },
        { threshold: 0.6 }
      );
    }

    // Onglet masqué : on met en pause ; au retour on relance la vidéo visible
    document.addEventListener("visibilitychange", function () {
      reelState.items.forEach(function (item) {
        if (!item.isConnected) return;
        if (document.hidden) reelVideo(item).pause();
        else if (item.dataset.visible && !item.dataset.userPaused && !reelReduceMotion) reelPlay(item);
      });
    });
  }

  function bindReels(items) {
    reelStart();
    items.forEach(function (item) {
      if (item.dataset.reelBound) return;
      item.dataset.reelBound = "1";
      var video = reelVideo(item);

      video.addEventListener("play", function () { item.classList.remove("is-paused"); });
      video.addEventListener("pause", function () { item.classList.add("is-paused"); });
      function showError() {
        var message = item.querySelector("[data-reel-error]");
        if (message) message.hidden = false;
        item.classList.remove("is-paused"); // pas d'icône « lecture » sur une vidéo absente
      }
      video.addEventListener("error", showError);
      // L'erreur a pu se produire avant que ce script soit prêt (vidéo introuvable)
      if (video.error) showError();

      var tap = item.querySelector("[data-reel-toggle]");
      if (tap) {
        tap.addEventListener("click", function () {
          if (video.paused) {
            delete item.dataset.userPaused;
            reelPlay(item);
          } else {
            item.dataset.userPaused = "1"; // pause voulue : pas de reprise automatique
            video.pause();
          }
        });
      }

      var mute = item.querySelector("[data-reel-mute]");
      if (mute) {
        mute.addEventListener("click", function () {
          reelState.soundOn = !reelState.soundOn;
          reelApplySound();
        });
      }

      reelState.items.push(item);
      if (reelState.observer) reelState.observer.observe(item);
    });
    reelApplySound();
  }

  function initReels() {
    var items = Penday.qsa("[data-reel]");
    if (items.length) bindReels(items);
  }

  function init() {
    initReveal();
    initReels();
    initAuthState();
    initToggles();
    initDemoActions();
    initAuthForms();
  }

  Penday.toast = toast;
  Penday.reels = { bind: bindReels };
  Penday.interactions = { init: init };
})();
