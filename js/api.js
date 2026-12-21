/* ==========================================================================
   PENDAY — api.js
   Client du serveur (server/API.md) et petits outils d'interface partagés par
   les pages de l'application. Aucune donnée n'est gardée dans le navigateur :
   tout vient du serveur.

   Penday.api  : get / post / put / del / upload → Promesse ; en cas d'erreur la
                 promesse est rejetée avec { message, status, fields }.
                 Session expirée (401) : retour automatique vers login.html.
   Penday.ui   : el(), icon(), avatar(), timeAgo(), formatDate(), modal(), …
   Les textes venant du serveur sont toujours insérés avec textContent
   (jamais innerHTML) : un texte contenant du HTML s'affiche tel quel, sans effet.
   ========================================================================== */
(function () {
  "use strict";

  var Penday = (window.Penday = window.Penday || {});
  var LOGIN_URL = "/login.html";

  /* ---------------------------------------------------------------- requêtes */
  function ApiError(message, status, fields) {
    this.name = "ApiError";
    this.message = message;
    this.status = status;
    this.fields = fields || null;
  }
  ApiError.prototype = Object.create(Error.prototype);

  function request(method, url, body, isForm) {
    var options = { method: method, credentials: "same-origin", headers: { Accept: "application/json" } };
    if (isForm) {
      options.body = body; // FormData : le navigateur ajoute lui-même le Content-Type
    } else if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }

    return fetch(url, options).then(
      function (response) {
        if (response.status === 204) return null;
        return response
          .json()
          .then(null, function () { return null; })
          .then(function (data) {
            if (response.ok) return data;
            if (response.status === 401) window.location.replace(LOGIN_URL);
            throw new ApiError(
              (data && data.error) || "Erreur du serveur (" + response.status + ").",
              response.status,
              data && data.fields
            );
          });
      },
      function () {
        throw new ApiError("Serveur injoignable. Vérifiez que le serveur PENDAY est lancé.", 0);
      }
    );
  }

  function withQuery(path, params) {
    if (!params) return path;
    var parts = [];
    Object.keys(params).forEach(function (key) {
      var value = params[key];
      if (value === undefined || value === null || value === "" || value === false) return;
      parts.push(encodeURIComponent(key) + "=" + encodeURIComponent(value === true ? "1" : value));
    });
    return parts.length ? path + "?" + parts.join("&") : path;
  }

  Penday.api = {
    get: function (path, params) { return request("GET", withQuery(path, params)); },
    post: function (path, body) { return request("POST", path, body === undefined ? {} : body); },
    put: function (path, body) { return request("PUT", path, body === undefined ? {} : body); },
    patch: function (path, body) { return request("PATCH", path, body); },
    del: function (path) { return request("DELETE", path); },
    request: request,
    /** Envoie une image ou une vidéo ; résout avec { id, kind, url, … }. */
    upload: function (file) {
      var form = new FormData();
      form.append("file", file);
      return request("POST", "/api/media", form, true).then(function (data) { return data.media; });
    }
  };

  /* ---------------------------------------------------------------- interface */
  var SVG_NS = "http://www.w3.org/2000/svg";

  /** <svg class="icon"><use href="#i-nom"></use></svg> (icônes du sprite de main.js) */
  function icon(name) {
    var svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", "icon");
    svg.setAttribute("aria-hidden", "true");
    var use = document.createElementNS(SVG_NS, "use");
    use.setAttribute("href", "#i-" + name);
    svg.appendChild(use);
    return svg;
  }

  /**
   * Crée un élément. props : class, text (textContent), onclick… (écouteurs),
   * et tout autre nom = attribut (true = attribut vide, false/null = ignoré).
   * children : nœuds ou chaînes (insérées comme texte).
   */
  function el(tag, props, children) {
    var node = document.createElement(tag);
    Object.keys(props || {}).forEach(function (key) {
      var value = props[key];
      if (value === null || value === undefined || value === false) return;
      if (key === "class") node.className = value;
      else if (key === "text") node.textContent = value;
      else if (key.indexOf("on") === 0 && typeof value === "function") node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value === true ? "" : value);
    });
    (children || []).forEach(function (child) {
      if (child === null || child === undefined || child === false) return;
      node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
    });
    return node;
  }

  function initials(name) {
    var words = String(name || "?").trim().split(/\s+/).slice(0, 2);
    return words.map(function (w) { return w.charAt(0); }).join("").toUpperCase() || "?";
  }

  /** Pastille ronde : la photo de profil si elle existe (url), sinon les initiales. */
  function avatar(name, size, url) {
    var node;
    if (url) {
      node = el("img", { class: "avatar avatar--img", src: url, alt: "", loading: "lazy", "aria-hidden": "true" });
    } else {
      node = el("span", { class: "avatar", "aria-hidden": "true", text: initials(name) });
    }
    if (size) node.style.setProperty("--size", size + "px");
    return node;
  }

  /** Adresse du profil d'un utilisateur (les pages de l'application sont toutes dans pages/). */
  function profileUrl(userId) {
    return "profil.html#u=" + userId;
  }

  /** Nom (ou pastille) qui mène au profil. */
  function profileLink(user, className, children) {
    return el("a", { class: className || "", href: profileUrl(user.id) }, children || [user.name]);
  }

  function timeAgo(iso) {
    var time = Date.parse(iso);
    if (isNaN(time)) return "";
    var seconds = Math.max(0, Math.round((Date.now() - time) / 1000));
    if (seconds < 60) return "à l'instant";
    var minutes = Math.floor(seconds / 60);
    if (minutes < 60) return "il y a " + minutes + " min";
    var hours = Math.floor(minutes / 60);
    if (hours < 24) return "il y a " + hours + " h";
    var days = Math.floor(hours / 24);
    if (days < 7) return "il y a " + days + " j";
    return new Date(time).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
  }

  /** « 2026-12-31 » → « 31 décembre 2026 » */
  function formatDate(day) {
    var match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day || "");
    if (!match) return "";
    return new Date(+match[1], +match[2] - 1, +match[3]).toLocaleDateString("fr-FR", {
      day: "numeric", month: "long", year: "numeric"
    });
  }

  function toast(message, isError) {
    if (Penday.toast) Penday.toast(message, isError);
  }

  /** Message d'erreur visible dans la page (rôle alert). */
  function errorBox(message) {
    return el("div", { class: "alert alert--error", role: "alert" }, [icon("info"), el("span", { text: message })]);
  }

  /** Bloc « vide » ou « erreur » avec bouton facultatif. */
  function notice(message, actionLabel, onAction) {
    var children = [el("p", { text: message })];
    if (actionLabel) children.push(el("button", { class: "btn btn--secondary", type: "button", text: actionLabel, onclick: onAction }));
    return el("div", { class: "notice" }, children);
  }

  /* ---------------------------------------------------------------- chargement */
  /** Faux blocs gris animés affichés pendant qu'une liste se charge. kind : "post" ou "row". */
  function skeleton(kind, count) {
    var box = el("div", { class: "skeletons", "aria-hidden": "true" });
    for (var i = 0; i < (count || 3); i++) box.appendChild(el("div", { class: "skeleton skeleton--" + (kind || "post") }));
    return box;
  }

  /**
   * Défilement infini : appelle fn() quand `sentinel` approche de l'écran.
   * Après chaque chargement, appeler .recheck() (la page peut être encore trop courte).
   */
  function infinite(sentinel, fn) {
    if (!("IntersectionObserver" in window)) return { recheck: function () {}, stop: function () {} };
    var observer = new IntersectionObserver(
      function (entries) { if (entries[0].isIntersecting) fn(); },
      { rootMargin: "400px" }
    );
    observer.observe(sentinel);
    return {
      recheck: function () { observer.unobserve(sentinel); observer.observe(sentinel); },
      stop: function () { observer.disconnect(); }
    };
  }

  /* ---------------------------------------------------------------- fenêtre */
  var FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled])';

  /**
   * Fenêtre (feuille du bas sur mobile). Se ferme avec ×, Échap ou un clic à côté.
   * Renvoie { close, body } ; `body` est l'élément où placer le contenu.
   */
  function modal(title, options) {
    options = options || {};
    var previous = document.activeElement;
    var body = el("div", { class: "modal__body" });
    var closeBtn = el("button", { class: "icon-btn", type: "button", "aria-label": "Fermer" }, [icon("x")]);
    var panel = el("div", { class: "modal__panel" }, [
      el("div", { class: "modal__head" }, [el("h2", { class: "modal__title", text: title }), closeBtn]),
      body
    ]);
    var overlay = el("div", { class: "modal", role: "dialog", "aria-modal": "true", "aria-label": title }, [panel]);

    function onKey(event) {
      if (event.key === "Escape") {
        event.stopPropagation();
        close();
      } else if (event.key === "Tab") {
        var items = Array.prototype.slice.call(panel.querySelectorAll(FOCUSABLE));
        if (!items.length) return;
        var first = items[0], last = items[items.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      }
    }

    function close() {
      if (!overlay.parentNode) return;
      document.removeEventListener("keydown", onKey, true);
      overlay.parentNode.removeChild(overlay);
      if (!document.querySelector(".modal")) document.body.classList.remove("modal-open");
      if (previous && previous.focus) previous.focus();
      if (options.onClose) options.onClose();
    }

    closeBtn.addEventListener("click", close);
    overlay.addEventListener("mousedown", function (event) { if (event.target === overlay) close(); });
    document.addEventListener("keydown", onKey, true);
    document.body.appendChild(overlay);
    document.body.classList.add("modal-open");
    closeBtn.focus();

    return { close: close, body: body, focusFirst: function () {
      var field = body.querySelector("input, textarea, select");
      if (field) field.focus();
    } };
  }

  /** Confirmation dans la page (remplace window.confirm). Résout avec true ou false. */
  function confirmDialog(message, label, danger) {
    return new Promise(function (resolve) {
      var decided = false;
      var win = modal("Confirmation", {
        onClose: function () { if (!decided) { decided = true; resolve(false); } }
      });
      var no = el("button", { class: "btn btn--secondary", type: "button", text: "Annuler" });
      var yes = el("button", { class: "btn " + (danger === false ? "btn--primary" : "btn--danger"), type: "button", text: label || "Supprimer" });
      win.body.appendChild(el("p", { class: "confirm__text", text: message }));
      win.body.appendChild(el("div", { class: "confirm__actions" }, [no, yes]));
      no.addEventListener("click", function () { win.close(); });
      yes.addEventListener("click", function () { decided = true; resolve(true); win.close(); });
      no.focus();
    });
  }

  /* ---------------------------------------------------------------- formulaire */
  /**
   * Construit un formulaire à partir d'une liste de champs :
   *   { name, label, type: "text|textarea|select|date|url|checkbox", required, maxlength,
   *     options: [{value,label}], hint, rows, list }
   * `onSubmit(values, form)` doit renvoyer une promesse ; une erreur de validation du serveur
   * (err.fields) s'affiche sous le champ concerné. Renvoie { form, setValue, getField }.
   */
  function buildForm(fields, submitLabel, onSubmit) {
    var notices = el("div", { class: "form__notice" });
    var inputs = {};
    var errors = {};
    var wrappers = {};
    var submit = el("button", { class: "btn btn--primary btn--block", type: "submit", text: submitLabel });
    var form = el("form", { class: "form", novalidate: true }, [notices]);

    fields.forEach(function (spec) {
      var id = "f-" + spec.name + "-" + Math.random().toString(36).slice(2, 7);
      var input;
      if (spec.type === "textarea") {
        input = el("textarea", { class: "input", rows: spec.rows || 4, maxlength: spec.maxlength });
      } else if (spec.type === "select") {
        input = el("select", { class: "input" }, (spec.options || []).map(function (opt) {
          return el("option", { value: opt.value, text: opt.label });
        }));
      } else if (spec.type === "checkbox") {
        input = el("input", { type: "checkbox" });
      } else {
        input = el("input", { class: "input", type: spec.type || "text", maxlength: spec.maxlength, list: spec.list, autocomplete: "off" });
      }
      input.id = id;
      input.name = spec.name;
      if (spec.value !== undefined && spec.value !== null) {
        if (spec.type === "checkbox") input.checked = !!spec.value;
        else input.value = spec.value;
      }
      if (spec.required) input.setAttribute("aria-required", "true");
      var error = el("p", { class: "field__error", id: id + "-error", hidden: true });
      input.setAttribute("aria-describedby", id + "-error");
      inputs[spec.name] = input;
      errors[spec.name] = error;

      var wrapper;
      if (spec.type === "checkbox") {
        wrapper = el("div", { class: "field field--check" }, [
          el("label", { class: "check", for: id }, [input, el("span", { text: spec.label })]),
          error
        ]);
      } else {
        wrapper = el("div", { class: "field" }, [
          el("label", { class: "field__label", for: id, text: spec.label + (spec.required ? "" : " (facultatif)") }),
          input,
          spec.hint ? el("p", { class: "field__hint", text: spec.hint }) : null,
          error
        ]);
      }
      wrappers[spec.name] = wrapper;
      form.appendChild(wrapper);
    });
    form.appendChild(submit);

    function clearErrors() {
      notices.textContent = "";
      Object.keys(errors).forEach(function (name) {
        errors[name].hidden = true;
        errors[name].textContent = "";
        inputs[name].removeAttribute("aria-invalid");
      });
    }

    function values() {
      var out = {};
      fields.forEach(function (spec) {
        var input = inputs[spec.name];
        out[spec.name] = spec.type === "checkbox" ? input.checked : input.value;
      });
      return out;
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      if (submit.disabled) return;
      clearErrors();
      submit.disabled = true;
      var label = submit.textContent;
      submit.textContent = "Envoi…";
      var done = function () { submit.disabled = false; submit.textContent = label; };
      Promise.resolve(onSubmit(values(), form)).then(done, function (err) {
        done();
        var shown = false;
        Object.keys((err && err.fields) || {}).forEach(function (name) {
          if (!errors[name]) return;
          errors[name].textContent = err.fields[name];
          errors[name].hidden = false;
          inputs[name].setAttribute("aria-invalid", "true");
          if (!shown) { inputs[name].focus(); shown = true; }
        });
        if (!shown) notices.appendChild(errorBox((err && err.message) || "Une erreur est survenue."));
      });
    });

    return {
      form: form,
      wrapper: function (name) { return wrappers[name]; },
      field: function (name) { return inputs[name]; }
    };
  }

  Penday.ui = {
    el: el, icon: icon, avatar: avatar, profileUrl: profileUrl, profileLink: profileLink, timeAgo: timeAgo,
    formatDate: formatDate, toast: toast, errorBox: errorBox, notice: notice, modal: modal, confirm: confirmDialog,
    buildForm: buildForm, skeleton: skeleton, infinite: infinite
  };

  /* ---------------------------------------------------------------- déconnexion */
  function initLogout() {
    Penday.qsa("[data-logout]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        btn.disabled = true;
        Penday.auth.logout().then(function (ok) {
          if (ok) window.location.href = "/login.html";
          else { btn.disabled = false; toast("Déconnexion impossible : serveur injoignable.", true); }
        });
      });
    });
  }

  /* ---------------------------------------------------------------- cloche, profil, pastilles */
  var badgeState = { messages: 0, notifications: 0 };

  function paintBadges() {
    Penday.qsa("[data-bell-badge]").forEach(function (badge) {
      badge.hidden = badgeState.notifications === 0;
      badge.textContent = badgeState.notifications > 99 ? "99+" : String(badgeState.notifications);
    });
    Penday.qsa("[data-nav-badge]").forEach(function (badge) {
      badge.hidden = badgeState.messages === 0;
      badge.textContent = badgeState.messages > 99 ? "99+" : String(badgeState.messages);
    });
    var bell = Penday.qs("[data-bell]");
    if (bell) {
      bell.setAttribute("aria-label", badgeState.notifications
        ? "Notifications (" + badgeState.notifications + " non lue" + (badgeState.notifications > 1 ? "s" : "") + ")"
        : "Notifications");
    }
  }

  function refreshBadges() {
    Penday.api.get("/api/unread").then(function (data) {
      badgeState.messages = data.messages;
      badgeState.notifications = data.notifications;
      paintBadges();
    }, function () { /* serveur injoignable : on garde l'affichage */ });
  }

  function openNotifications() {
    var win = ui().modal("Notifications");
    var list = el("ul", { class: "notifs" });
    var status = el("div", { class: "notifs__status" });
    var more = el("button", { class: "btn btn--secondary", type: "button", text: "Voir plus", hidden: true });
    win.body.appendChild(status);
    win.body.appendChild(list);
    win.body.appendChild(more);
    status.appendChild(skeleton("row", 3));
    var next = null;
    var markedRead = false;

    function render(n) {
      var what = n.post.kind === "reel" ? "votre vidéo" : "votre publication";
      var verb = n.type === "like" ? "a aimé " : "a commenté ";
      return el("li", { class: "notif" + (n.read ? "" : " is-unread") }, [
        avatar(n.actor.name, 40, n.actor.avatar),
        el("div", { class: "notif__main" }, [
          el("p", {}, [profileLink(n.actor, "notif__name", [n.actor.name]), " " + verb + what]),
          n.post.excerpt ? el("p", { class: "notif__excerpt", text: "« " + n.post.excerpt + " »" }) : null,
          el("span", { class: "notif__time", text: timeAgo(n.created_at) })
        ])
      ]);
    }

    function load() {
      more.disabled = true;
      var params = { limit: 20 };
      if (next) params.before = next;
      Penday.api.get("/api/notifications", params).then(
        function (data) {
          status.textContent = "";
          data.notifications.forEach(function (n) { list.appendChild(render(n)); });
          next = data.next_before;
          more.hidden = !next;
          more.disabled = false;
          if (!list.children.length) status.appendChild(notice("Aucune notification pour l'instant."));
          if (!markedRead) {
            markedRead = true;
            Penday.api.post("/api/notifications/read").then(function () {
              badgeState.notifications = 0;
              paintBadges();
            }, function () {});
          }
        },
        function (err) {
          status.textContent = "";
          more.disabled = false;
          status.appendChild(errorBox(err.message));
        }
      );
    }
    more.addEventListener("click", load);
    load();
  }

  function ui() { return Penday.ui; }

  function initAppBar() {
    var inner = Penday.qs(".app-bar__inner");
    if (!inner) return;
    var logout = Penday.qs("[data-logout]", inner);

    var bell = el("button", { class: "icon-btn bell", type: "button", "data-bell": true, "aria-label": "Notifications" }, [
      icon("bell"),
      el("span", { class: "count-badge", "data-bell-badge": true, hidden: true })
    ]);
    bell.addEventListener("click", openNotifications);
    var me = el("a", { class: "icon-btn", href: "profil.html", "aria-label": "Mon profil" }, [icon("user")]);
    inner.insertBefore(bell, logout);
    inner.insertBefore(me, logout);
  }

  function initNavBadge() {
    var link = Penday.qs('.bottom-nav a[href$="messages.html"] .bottom-nav__icon');
    if (!link || Penday.qs("[data-nav-badge]", link)) return;
    link.appendChild(el("span", { class: "count-badge count-badge--nav", "data-nav-badge": true, hidden: true }));
  }

  function initBadges() {
    initAppBar();
    initNavBadge();
    if (!Penday.qs("[data-bell]") && !Penday.qs("[data-nav-badge]")) return;
    refreshBadges();
    window.setInterval(function () { if (!document.hidden) refreshBadges(); }, 30000);
    document.addEventListener("visibilitychange", function () { if (!document.hidden) refreshBadges(); });
  }

  Penday.refreshBadges = refreshBadges;
  Penday.ready(function () {
    initLogout();
    initBadges();
  });
})();
