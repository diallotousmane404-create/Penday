/* ==========================================================================
   PENDAY — messages.js  (page pages/messages.html — « Discussions »)
   Liste des conversations, recherche d'une personne par son nom, conversation
   à deux. Pas de temps réel : tant que la page est ouverte et visible, elle
   demande les nouveaux messages au serveur toutes les quelques secondes.
   Une conversation s'ouvre avec l'adresse  messages.html#u=<id>.
   ========================================================================== */
(function () {
  "use strict";

  var Penday = (window.Penday = window.Penday || {});
  var THREAD_POLL_MS = 4000;
  var LIST_POLL_MS = 10000;
  var MESSAGE_MAX = 2000;

  function init() {
    var root = Penday.qs("[data-messages]");
    if (!root || !Penday.ui || !Penday.api) return;

    var ui = Penday.ui;
    var el = ui.el;
    var api = Penday.api;

    var timer = null;
    var view = null; // { stop: function }

    function stopTimer() {
      if (timer) { window.clearInterval(timer); timer = null; }
    }

    function every(ms, fn) {
      stopTimer();
      timer = window.setInterval(function () { if (!document.hidden) fn(); }, ms);
    }

    /* ============================================================ liste */
    function showList() {
      root.textContent = "";
      root.classList.remove("is-thread");

      var searchInput = el("input", {
        class: "input", type: "search", placeholder: "Chercher une personne par son nom…",
        "aria-label": "Chercher une personne par son nom", autocomplete: "off", maxlength: "100"
      });
      var results = el("ul", { class: "people", "aria-live": "polite" });
      var convs = el("ul", { class: "convs" });
      var status = el("div", { class: "convs__status" });

      root.appendChild(el("div", { class: "messages__search" }, [ui.icon("search"), searchInput]));
      root.appendChild(results);
      root.appendChild(status);
      root.appendChild(convs);

      /* ---- recherche d'une personne */
      var searchTimer = null;
      var searchSeq = 0;
      searchInput.addEventListener("input", function () {
        window.clearTimeout(searchTimer);
        var q = searchInput.value.trim();
        results.textContent = "";
        if (q.length < 2) return;
        searchTimer = window.setTimeout(function () {
          var seq = ++searchSeq;
          api.get("/api/users", { q: q }).then(
            function (data) {
              if (seq !== searchSeq) return; // une recherche plus récente a pris le relais
              results.textContent = "";
              if (!data.users.length) {
                results.appendChild(el("li", { class: "people__none", text: "Personne ne correspond à « " + q + " »." }));
                return;
              }
              data.users.forEach(function (user) {
                var btn = el("button", { class: "person", type: "button" }, [
                  ui.avatar(user.name, 40, user.avatar),
                  el("span", { text: user.name }),
                  el("span", { class: "person__cta", text: "Écrire" })
                ]);
                btn.addEventListener("click", function () { window.location.hash = "u=" + user.id; });
                results.appendChild(el("li", {}, [btn]));
              });
            },
            function (err) {
              if (seq !== searchSeq) return;
              results.textContent = "";
              results.appendChild(el("li", { class: "people__none", text: err.message }));
            }
          );
        }, 300);
      });

      /* ---- conversations */
      function renderConversation(c) {
        var last = c.last_message;
        var preview = (last.from_me ? "Vous : " : "") + last.body;
        var label = c.user.name + (c.unread ? ", " + c.unread + " message(s) non lu(s)" : "");
        var btn = el("button", { class: "conv" + (c.unread ? " is-unread" : ""), type: "button", "aria-label": label }, [
          ui.avatar(c.user.name, 48, c.user.avatar),
          el("span", { class: "conv__main" }, [
            el("strong", { text: c.user.name }),
            el("span", { class: "conv__preview", text: preview })
          ]),
          el("span", { class: "conv__side" }, [
            el("span", { class: "conv__time", text: ui.timeAgo(last.created_at) }),
            c.unread ? el("span", { class: "badge badge--accent", text: String(c.unread) }) : null
          ])
        ]);
        btn.addEventListener("click", function () { window.location.hash = "u=" + c.user.id; });
        return el("li", {}, [btn]);
      }

      function loadConversations(silent) {
        api.get("/api/conversations", { limit: 50 }).then(
          function (data) {
            status.textContent = "";
            convs.textContent = "";
            data.conversations.forEach(function (c) { convs.appendChild(renderConversation(c)); });
            if (!data.conversations.length) {
              status.appendChild(ui.notice("Aucune discussion pour l'instant. Cherchez une personne par son nom pour lui écrire."));
            }
          },
          function (err) {
            if (silent && convs.children.length) return; // on garde l'affichage actuel
            status.textContent = "";
            status.appendChild(ui.notice(err.message, "Réessayer", function () { loadConversations(false); }));
          }
        );
      }

      status.appendChild(el("p", { class: "notice notice--plain", text: "Chargement…" }));
      loadConversations(false);
      every(LIST_POLL_MS, function () { loadConversations(true); });
    }

    /* ============================================================ conversation */
    function showThread(userId) {
      root.textContent = "";
      root.classList.add("is-thread");

      var seen = {}; // ids déjà affichés
      var lastId = 0;
      var oldestId = null;
      var nextBefore = null;
      var peer = null;

      var back = el("button", { class: "icon-btn", type: "button", "aria-label": "Retour aux discussions" }, [ui.icon("arrow-left")]);
      var title = el("strong", { class: "chat__name", text: "…" });
      var head = el("div", { class: "chat__head" }, [back, title]);
      var olderBtn = el("button", { class: "btn btn--ghost chat__older", type: "button", text: "Messages précédents", hidden: true });
      var log = el("div", { class: "chat__log", role: "log", "aria-live": "polite", "aria-label": "Messages" });
      var input = el("textarea", {
        class: "input chat__input", rows: "1", maxlength: String(MESSAGE_MAX),
        placeholder: "Écrire un message…", "aria-label": "Votre message"
      });
      var send = el("button", { class: "icon-btn chat__send", type: "submit", "aria-label": "Envoyer le message" }, [ui.icon("send")]);
      var form = el("form", { class: "chat__form" }, [input, send]);
      var chat = el("div", { class: "chat" }, [head, log, form]);
      log.appendChild(olderBtn);
      root.appendChild(chat);

      back.addEventListener("click", function () { window.location.hash = ""; });

      function nearBottom() { return log.scrollHeight - log.scrollTop - log.clientHeight < 80; }
      function toBottom() { log.scrollTop = log.scrollHeight; }

      function renderMessage(m) {
        return el("div", { class: "msg " + (m.from_me ? "msg--me" : "msg--them"), "data-id": m.id }, [
          el("p", { class: "msg__text", text: m.body }),
          el("span", { class: "msg__time", text: ui.timeAgo(m.created_at) + (m.from_me && m.read ? " · Lu" : "") })
        ]);
      }

      function append(messages) {
        var stick = nearBottom();
        messages.forEach(function (m) {
          if (seen[m.id]) return;
          seen[m.id] = true;
          log.appendChild(renderMessage(m));
          if (m.id > lastId) lastId = m.id;
          if (oldestId === null || m.id < oldestId) oldestId = m.id;
        });
        if (stick) toBottom();
      }

      function prepend(messages) {
        var before = log.scrollHeight;
        var anchor = olderBtn.nextSibling;
        messages.forEach(function (m) {
          if (seen[m.id]) return;
          seen[m.id] = true;
          log.insertBefore(renderMessage(m), anchor);
          if (oldestId === null || m.id < oldestId) oldestId = m.id;
        });
        log.scrollTop += log.scrollHeight - before; // l'écran ne saute pas
      }

      function fail(err) {
        log.textContent = "";
        log.appendChild(ui.notice(err.message, "Retour aux discussions", function () { window.location.hash = ""; }));
        form.hidden = true;
      }

      api.get("/api/messages/" + userId, { limit: 30 }).then(
        function (data) {
          peer = data.user;
          title.textContent = peer.name;
          head.insertBefore(ui.avatar(peer.name, 36, peer.avatar), title);
          append(data.messages);
          if (!data.messages.length) {
            log.appendChild(el("p", { class: "chat__empty", text: "Pas encore de message. Dites bonjour à " + peer.name + " !" }));
          }
          nextBefore = data.next_before;
          olderBtn.hidden = !nextBefore;
          toBottom();
          input.focus();
          every(THREAD_POLL_MS, poll);
        },
        fail
      );

      olderBtn.addEventListener("click", function () {
        olderBtn.disabled = true;
        api.get("/api/messages/" + userId, { limit: 30, before: nextBefore }).then(
          function (data) {
            prepend(data.messages);
            nextBefore = data.next_before;
            olderBtn.hidden = !nextBefore;
            olderBtn.disabled = false;
          },
          function (err) { olderBtn.disabled = false; ui.toast(err.message, true); }
        );
      });

      var polling = false;
      function poll() {
        if (polling || !lastId) return;
        polling = true;
        api.get("/api/messages/" + userId, { after: lastId, limit: 50 }).then(
          function (data) {
            polling = false;
            if (data.messages.length) {
              var empty = log.querySelector(".chat__empty");
              if (empty) empty.parentNode.removeChild(empty);
              append(data.messages);
            }
          },
          function () { polling = false; } // erreur passagère : on réessaiera au prochain tour
        );
      }

      function submit() {
        var body = input.value.trim();
        if (!body || send.disabled) return;
        send.disabled = true;
        api.post("/api/messages/" + userId, { body: body }).then(
          function (data) {
            send.disabled = false;
            input.value = "";
            autosize();
            var empty = log.querySelector(".chat__empty");
            if (empty) empty.parentNode.removeChild(empty);
            append([data.message]);
            toBottom();
            input.focus();
          },
          function (err) {
            send.disabled = false;
            ui.toast((err.fields && err.fields.body) || err.message, true);
          }
        );
      }

      function autosize() {
        input.style.height = "auto";
        input.style.height = Math.min(input.scrollHeight, 140) + "px";
      }

      form.addEventListener("submit", function (event) { event.preventDefault(); submit(); });
      input.addEventListener("input", autosize);
      // Entrée = nouvelle ligne ; Ctrl+Entrée (ou Cmd+Entrée) envoie
      input.addEventListener("keydown", function (event) {
        if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); submit(); }
      });
    }

    /* ============================================================ routage */
    function route() {
      stopTimer();
      var match = /^#u=(\d+)$/.exec(window.location.hash);
      if (match) showThread(parseInt(match[1], 10));
      else showList();
    }

    window.addEventListener("hashchange", route);
    route();
  }

  Penday.ready(init);
})();
