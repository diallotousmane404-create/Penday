/* ==========================================================================
   PENDAY — pulse.js  (page pages/pulse.html — « Accueil »)
   Fil de publications (défilement infini) et publications enregistrées.
   Les cartes et l'éditeur viennent de js/posts.js ; les données du serveur
   (server/API.md). Sans serveur, la page affiche une erreur claire.
   ========================================================================== */
(function () {
  "use strict";

  var Penday = (window.Penday = window.Penday || {});

  function init() {
    var root = Penday.qs("[data-pulse]");
    if (!root || !Penday.ui || !Penday.api || !Penday.posts) return;

    var ui = Penday.ui;
    var el = ui.el;
    var api = Penday.api;

    var mode = "feed"; // « feed » = publications, « saved » = enregistrées
    var nextBefore = null;
    var loading = false;
    var generation = 0; // ignore les réponses d'un onglet quitté

    var tabFeed = el("button", { class: "tab", type: "button", role: "tab", "aria-selected": "true", text: "Publications" });
    var tabSaved = el("button", { class: "tab", type: "button", role: "tab", "aria-selected": "false", text: "Enregistrées" });
    var tabs = el("div", { class: "tabs", role: "tablist", "aria-label": "Affichage" }, [tabFeed, tabSaved]);

    var composer = Penday.posts.composer({
      onPublished: function (post) {
        removeNotices();
        feed.insertBefore(Penday.posts.render(post, { mode: "feed", onRemoved: showEmptyIfNeeded }), feed.firstChild);
      }
    });
    var feed = el("div", { class: "feed", "aria-live": "polite" });
    var moreBtn = el("button", { class: "btn btn--secondary feed__more", type: "button", text: "Voir plus", hidden: true });

    root.appendChild(tabs);
    root.appendChild(composer.node);
    root.appendChild(feed);
    root.appendChild(moreBtn);

    var scroller = ui.infinite(moreBtn, function () { if (nextBefore) load(false); });

    function removeNotices() {
      Penday.qsa(".notice, .skeletons", feed).forEach(function (n) { n.parentNode.removeChild(n); });
    }

    function showEmptyIfNeeded() {
      if (feed.querySelector("[data-post]")) return;
      removeNotices();
      feed.appendChild(ui.notice(
        mode === "saved"
          ? "Vous n'avez enregistré aucune publication."
          : "Aucune publication pour l'instant. Soyez le premier à publier !"
      ));
    }

    function load(reset) {
      if (loading && !reset) return;
      var mine = ++generation;
      loading = true;
      moreBtn.disabled = true;
      if (reset) {
        feed.textContent = "";
        nextBefore = null;
        moreBtn.hidden = true;
      }
      feed.appendChild(ui.skeleton("post", reset ? 3 : 1));
      var params = { limit: 10 };
      if (nextBefore) params.before = nextBefore;
      api.get(mode === "saved" ? "/api/saved" : "/api/posts", params).then(
        function (data) {
          if (mine !== generation) return;
          loading = false;
          removeNotices();
          data.posts.forEach(function (post) {
            feed.appendChild(Penday.posts.render(post, {
              mode: mode,
              onRemoved: showEmptyIfNeeded,
              onUnsaved: function (card) { card.parentNode && card.parentNode.removeChild(card); showEmptyIfNeeded(); }
            }));
          });
          nextBefore = data.next_before;
          moreBtn.hidden = !nextBefore;
          moreBtn.disabled = false;
          showEmptyIfNeeded();
          if (nextBefore) scroller.recheck();
        },
        function (err) {
          if (mine !== generation) return;
          loading = false;
          moreBtn.disabled = false;
          removeNotices();
          feed.appendChild(ui.notice(err.message, "Réessayer", function () { load(true); }));
        }
      );
    }

    function setMode(next) {
      if (next === mode) return;
      mode = next;
      tabFeed.setAttribute("aria-selected", String(mode === "feed"));
      tabSaved.setAttribute("aria-selected", String(mode === "saved"));
      composer.node.hidden = mode !== "feed";
      loading = false;
      load(true);
    }

    tabFeed.addEventListener("click", function () { setMode("feed"); });
    tabSaved.addEventListener("click", function () { setMode("saved"); });
    moreBtn.addEventListener("click", function () { load(false); });

    load(true);
  }

  Penday.pulse = { init: init };
  Penday.ready(init);
})();
