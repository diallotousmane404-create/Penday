/* ==========================================================================
   PENDAY — cercle.js  (page pages/cercle.html — « Cercle »)
   Communautés : voir les cercles, en créer un, le rejoindre ou le quitter,
   publier dedans (membres seulement), modifier ou supprimer son cercle.
   Un cercle s'ouvre avec l'adresse  cercle.html#c=<id>.
   ========================================================================== */
(function () {
  "use strict";

  var Penday = (window.Penday = window.Penday || {});

  function init() {
    var root = Penday.qs("[data-circles]");
    if (!root || !Penday.ui || !Penday.api || !Penday.posts) return;

    var ui = Penday.ui;
    var el = ui.el;
    var api = Penday.api;

    var scroller = null;

    function route() {
      if (scroller) { scroller.stop(); scroller = null; }
      var match = /^#c=(\d+)$/.exec(window.location.hash);
      if (match) showCircle(parseInt(match[1], 10));
      else showList();
    }

    /* ------------------------------------------------------------ formulaire créer / modifier */
    function openForm(existing, onDone) {
      var win = ui.modal(existing ? "Modifier le cercle" : "Créer un cercle");
      var built = ui.buildForm([
        { name: "name", label: "Nom du cercle", required: true, maxlength: 60, value: existing ? existing.name : "" },
        { name: "description", label: "Description", type: "textarea", required: true, maxlength: 500, rows: 4,
          value: existing ? existing.description : "", hint: "10 caractères minimum : à quoi sert ce cercle ?" }
      ], existing ? "Enregistrer" : "Créer le cercle", function (values) {
        var body = { name: values.name.trim(), description: values.description.trim() };
        var call = existing ? api.put("/api/circles/" + existing.id, body) : api.post("/api/circles", body);
        return call.then(function (data) {
          win.close();
          ui.toast(existing ? "Cercle modifié" : "Cercle créé");
          onDone(data.circle);
        });
      });
      win.body.appendChild(built.form);
      win.focusFirst();
    }

    /* ------------------------------------------------------------ liste des cercles */
    function showList() {
      root.textContent = "";
      document.title = "Cercle — PENDAY";

      var searchInput = el("input", {
        class: "input", type: "search", maxlength: "100", autocomplete: "off",
        placeholder: "Chercher un cercle…", "aria-label": "Chercher un cercle"
      });
      var mineBox = el("input", { type: "checkbox" });
      var createBtn = el("button", { class: "btn btn--primary", type: "button" }, [ui.icon("plus"), "Créer un cercle"]);
      var results = el("ul", { class: "cards-list" });
      var status = el("div", { class: "cards-status", "aria-live": "polite" });
      var moreBtn = el("button", { class: "btn btn--secondary feed__more", type: "button", text: "Voir plus", hidden: true });

      root.appendChild(el("div", { class: "options__top" }, [createBtn]));
      root.appendChild(el("div", { class: "options__filters" }, [
        el("div", { class: "messages__search" }, [ui.icon("search"), searchInput]),
        el("label", { class: "check" }, [mineBox, el("span", { text: "Mes cercles" })])
      ]));
      root.appendChild(status);
      root.appendChild(results);
      root.appendChild(moreBtn);

      var nextBefore = null;
      var loading = false;
      var generation = 0;

      function card(c) {
        var open = el("button", { class: "btn btn--secondary", type: "button", text: "Ouvrir" });
        open.addEventListener("click", function () { window.location.hash = "c=" + c.id; });
        return el("li", { class: "offer card" }, [
          el("div", { class: "offer__badges" }, [
            c.mine ? el("span", { class: "badge badge--accent", text: "Créateur" }) : c.joined ? el("span", { class: "badge badge--accent", text: "Membre" }) : null
          ]),
          el("h2", { class: "offer__title", text: c.name }),
          el("p", { class: "offer__text", text: c.description }),
          el("div", { class: "offer__meta" }, [
            el("span", { class: "meta" }, [ui.icon("users"), c.members + (c.members > 1 ? " membres" : " membre")]),
            el("span", { class: "meta" }, [ui.icon("message-circle"), c.posts + (c.posts > 1 ? " publications" : " publication")])
          ]),
          el("div", { class: "offer__actions" }, [open])
        ]);
      }

      function load(reset) {
        if (loading && !reset) return;
        var mine = ++generation;
        loading = true;
        moreBtn.disabled = true;
        var params = { limit: 10, q: searchInput.value.trim(), mine: mineBox.checked };
        if (reset) {
          nextBefore = null;
          moreBtn.hidden = true;
          results.textContent = "";
          status.textContent = "";
          status.appendChild(ui.skeleton("post", 2));
        } else if (nextBefore) {
          params.before = nextBefore;
        }
        api.get("/api/circles", params).then(
          function (data) {
            if (mine !== generation) return;
            loading = false;
            status.textContent = "";
            data.circles.forEach(function (c) { results.appendChild(card(c)); });
            nextBefore = data.next_before;
            moreBtn.hidden = !nextBefore;
            moreBtn.disabled = false;
            if (!results.children.length) {
              status.appendChild(ui.notice(params.q || params.mine
                ? "Aucun cercle ne correspond."
                : "Aucun cercle pour l'instant. Créez le premier !"));
            }
            if (nextBefore && scroller) scroller.recheck();
          },
          function (err) {
            if (mine !== generation) return;
            loading = false;
            moreBtn.disabled = false;
            status.textContent = "";
            status.appendChild(ui.notice(err.message, "Réessayer", function () { load(true); }));
          }
        );
      }

      var timer = null;
      searchInput.addEventListener("input", function () {
        window.clearTimeout(timer);
        timer = window.setTimeout(function () { load(true); }, 350);
      });
      mineBox.addEventListener("change", function () { load(true); });
      moreBtn.addEventListener("click", function () { load(false); });
      createBtn.addEventListener("click", function () {
        openForm(null, function (circle) { window.location.hash = "c=" + circle.id; });
      });
      scroller = ui.infinite(moreBtn, function () { if (nextBefore) load(false); });
      load(true);
    }

    /* ------------------------------------------------------------ un cercle */
    function showCircle(circleId) {
      root.textContent = "";
      root.appendChild(ui.skeleton("post", 2));
      api.get("/api/circles/" + circleId).then(
        function (data) { renderCircle(data.circle); },
        function (err) {
          root.textContent = "";
          root.appendChild(el("button", { class: "btn btn--ghost", type: "button", onclick: function () { window.location.hash = ""; } }, [ui.icon("arrow-left"), "Tous les cercles"]));
          root.appendChild(ui.notice(err.status === 404 ? "Ce cercle n'existe pas (ou plus)." : err.message, "Réessayer", route));
        }
      );
    }

    function renderCircle(circle) {
      root.textContent = "";
      document.title = circle.name + " — PENDAY";

      var back = el("button", { class: "btn btn--ghost circle__back", type: "button" }, [ui.icon("arrow-left"), "Tous les cercles"]);
      back.addEventListener("click", function () { window.location.hash = ""; });

      var nameNode = el("h2", { class: "profile__name" });
      var descNode = el("p", { class: "circle__desc" });
      var membersBtn = el("button", { class: "meta meta--button", type: "button" });
      var joinBtn = el("button", { class: "btn btn--primary", type: "button" });
      var head = el("section", { class: "card circle" }, [
        nameNode, descNode,
        el("div", { class: "offer__meta" }, [
          membersBtn,
          el("span", { class: "meta" }, ["Créé par ", ui.profileLink(circle.creator, "", [circle.creator.name])])
        ]),
        el("div", { class: "offer__actions circle__actions" })
      ]);
      var actions = head.querySelector(".circle__actions");

      var composerBox = el("div", { class: "circle__composer" });
      var joinNotice = ui.notice("Rejoignez le cercle pour y publier.");
      var feed = el("div", { class: "feed", "aria-live": "polite" });
      var moreBtn = el("button", { class: "btn btn--secondary feed__more", type: "button", text: "Voir plus", hidden: true });

      root.appendChild(back);
      root.appendChild(head);
      root.appendChild(composerBox);
      root.appendChild(joinNotice);
      root.appendChild(feed);
      root.appendChild(moreBtn);

      var composer = Penday.posts.composer({
        endpoint: "/api/circles/" + circle.id + "/posts",
        placeholder: "Écrire dans ce cercle…",
        onPublished: function (post) {
          clearNotices();
          circle.posts += 1;
          feed.insertBefore(renderPost(post), feed.firstChild);
        }
      });
      composerBox.appendChild(composer.node);

      function renderPost(post) {
        return Penday.posts.render(post, {
          mode: "circle",
          onRemoved: function () { circle.posts = Math.max(0, circle.posts - 1); emptyIfNeeded(); }
        });
      }

      function paint() {
        nameNode.textContent = circle.name;
        descNode.textContent = circle.description;
        membersBtn.textContent = "";
        membersBtn.appendChild(ui.icon("users"));
        membersBtn.appendChild(document.createTextNode(circle.members + (circle.members > 1 ? " membres" : " membre")));
        joinBtn.textContent = circle.joined ? "Quitter le cercle" : "Rejoindre le cercle";
        joinBtn.className = "btn " + (circle.joined ? "btn--secondary" : "btn--primary");
        composerBox.hidden = !circle.joined;
        joinNotice.hidden = circle.joined;
      }

      actions.appendChild(joinBtn);
      if (circle.mine) {
        var editBtn = el("button", { class: "btn btn--ghost", type: "button" }, [ui.icon("pencil"), "Modifier"]);
        var delBtn = el("button", { class: "btn btn--ghost", type: "button" }, [ui.icon("trash-2"), "Supprimer"]);
        actions.appendChild(editBtn);
        actions.appendChild(delBtn);
        editBtn.addEventListener("click", function () {
          openForm(circle, function (updated) {
            circle.name = updated.name;
            circle.description = updated.description;
            document.title = circle.name + " — PENDAY";
            paint();
          });
        });
        delBtn.addEventListener("click", function () {
          ui.confirm("Supprimer le cercle « " + circle.name + " » et toutes ses publications ? Cette action est définitive.").then(function (yes) {
            if (!yes) return;
            delBtn.disabled = true;
            api.del("/api/circles/" + circle.id).then(
              function () { ui.toast("Cercle supprimé"); window.location.hash = ""; },
              function (err) { delBtn.disabled = false; ui.toast(err.message, true); }
            );
          });
        });
      }

      joinBtn.addEventListener("click", function () {
        if (joinBtn.disabled) return;
        joinBtn.disabled = true;
        (circle.joined ? api.del : api.put)("/api/circles/" + circle.id + "/membership").then(
          function (data) {
            joinBtn.disabled = false;
            circle.joined = data.joined;
            circle.members = data.members;
            paint();
            ui.toast(data.joined ? "Vous avez rejoint le cercle" : "Vous avez quitté le cercle");
          },
          function (err) { joinBtn.disabled = false; ui.toast(err.message, true); }
        );
      });

      membersBtn.addEventListener("click", function () {
        var win = ui.modal("Membres");
        var list = el("ul", { class: "people" });
        win.body.appendChild(ui.skeleton("row", 3));
        api.get("/api/circles/" + circle.id + "/members").then(
          function (data) {
            win.body.textContent = "";
            data.members.forEach(function (m) {
              list.appendChild(el("li", {}, [
                ui.profileLink(m, "person", [ui.avatar(m.name, 40, m.avatar), el("span", { text: m.name })])
              ]));
            });
            win.body.appendChild(list);
            if (circle.members > data.members.length) {
              win.body.appendChild(el("p", { class: "field__hint", text: "Les " + data.members.length + " premiers membres sont affichés." }));
            }
          },
          function (err) { win.body.textContent = ""; win.body.appendChild(ui.errorBox(err.message)); }
        );
      });

      /* ---- publications du cercle */
      var nextBefore = null;
      var loading = false;
      function clearNotices() { Penday.qsa(".notice, .skeletons", feed).forEach(function (n) { n.parentNode.removeChild(n); }); }
      function emptyIfNeeded() {
        if (feed.querySelector("[data-post]")) return;
        clearNotices();
        feed.appendChild(ui.notice("Aucune publication dans ce cercle pour l'instant."));
      }
      function load() {
        if (loading) return;
        loading = true;
        moreBtn.disabled = true;
        feed.appendChild(ui.skeleton("post", nextBefore ? 1 : 2));
        var params = { limit: 10 };
        if (nextBefore) params.before = nextBefore;
        api.get("/api/circles/" + circle.id + "/posts", params).then(
          function (data) {
            loading = false;
            clearNotices();
            data.posts.forEach(function (post) { feed.appendChild(renderPost(post)); });
            nextBefore = data.next_before;
            moreBtn.hidden = !nextBefore;
            moreBtn.disabled = false;
            emptyIfNeeded();
            if (nextBefore && scroller) scroller.recheck();
          },
          function (err) {
            loading = false;
            moreBtn.disabled = false;
            clearNotices();
            feed.appendChild(ui.notice(err.message, "Réessayer", load));
          }
        );
      }
      moreBtn.addEventListener("click", load);
      scroller = ui.infinite(moreBtn, function () { if (nextBefore) load(); });
      paint();
      load();
    }

    window.addEventListener("hashchange", route);
    route();
  }

  Penday.ready(init);
})();
