/* ==========================================================================
   PENDAY — profil.js  (page pages/profil.html)
   Profil d'un utilisateur : photo, nom, présentation, publications et Réels.
   Sur son propre profil : modifier le nom et la présentation, changer ou
   retirer la photo. L'adresse  profil.html#u=<id>  ouvre le profil de quelqu'un ;
   sans #u=, c'est le sien.
   ========================================================================== */
(function () {
  "use strict";

  var Penday = (window.Penday = window.Penday || {});
  var AVATAR_MAX = 2 * 1024 * 1024;

  function init() {
    var root = Penday.qs("[data-profile]");
    if (!root || !Penday.ui || !Penday.api || !Penday.posts) return;

    var ui = Penday.ui;
    var el = ui.el;
    var api = Penday.api;

    var scroller = null;

    function route() {
      if (scroller) { scroller.stop(); scroller = null; }
      var match = /^#u=(\d+)$/.exec(window.location.hash);
      root.textContent = "";
      root.appendChild(ui.skeleton("row", 2));
      if (match) {
        show(parseInt(match[1], 10));
      } else {
        api.get("/api/me").then(function (data) { show(data.user.id); }, fail);
      }
    }

    function fail(err) {
      root.textContent = "";
      root.appendChild(ui.notice(err.status === 404 ? "Ce profil n'existe pas." : err.message, "Réessayer", route));
    }

    function show(userId) {
      api.get("/api/users/" + userId).then(function (data) { render(data.user); }, fail);
    }

    /* ------------------------------------------------------------ page */
    function render(user) {
      root.textContent = "";
      document.title = user.name + " — PENDAY";

      var avatarBox = el("div", { class: "profile__avatar" });
      var nameNode = el("h2", { class: "profile__name" });
      var bioNode = el("p", { class: "profile__bio" });
      var since = el("p", { class: "profile__since", text: "Membre depuis " + new Date(user.created_at).toLocaleDateString("fr-FR", { month: "long", year: "numeric" }) });
      var statPosts = el("strong", { text: String(user.posts) });
      var statReels = el("strong", { text: String(user.reels) });
      var stats = el("ul", { class: "profile__stats" }, [
        el("li", {}, [statPosts, " publications"]),
        el("li", {}, [statReels, " Réels"]),
        el("li", {}, [el("strong", { text: String(user.circles) }), " cercles"])
      ]);
      var actions = el("div", { class: "profile__actions" });

      var pickerEl = null;

      function paint() {
        avatarBox.textContent = "";
        if (user.mine) {
          // toucher la photo ouvre le choix d'une image
          var change = el("button", { class: "profile__avatar-btn", type: "button", "aria-label": user.avatar ? "Changer ma photo de profil" : "Ajouter une photo de profil" }, [
            ui.avatar(user.name, 88, user.avatar),
            el("span", { class: "profile__avatar-badge", "aria-hidden": "true" }, [ui.icon("image")])
          ]);
          change.addEventListener("click", function () { if (pickerEl) pickerEl.click(); });
          avatarBox.appendChild(change);
        } else {
          avatarBox.appendChild(ui.avatar(user.name, 88, user.avatar));
        }
        nameNode.textContent = user.name;
        bioNode.textContent = user.bio;
        bioNode.hidden = !user.bio;
        statPosts.textContent = String(user.posts);
        statReels.textContent = String(user.reels);
        paintActions();
      }

      function paintActions() {
        actions.textContent = "";
        if (!user.mine) {
          actions.appendChild(el("a", { class: "btn btn--primary", href: "messages.html#u=" + user.id }, [ui.icon("message-circle"), "Écrire un message"]));
          return;
        }
        var editBtn = el("button", { class: "btn btn--secondary", type: "button" }, [ui.icon("pencil"), "Modifier le profil"]);
        var photoBtn = el("button", { class: "btn btn--ghost", type: "button" }, [ui.icon("image"), user.avatar ? "Changer la photo" : "Ajouter une photo"]);
        var picker = pickerEl = el("input", { type: "file", accept: "image/jpeg,image/png,image/gif,image/webp", hidden: true, "aria-hidden": "true", tabindex: "-1" });
        actions.appendChild(editBtn);
        actions.appendChild(photoBtn);
        actions.appendChild(picker);
        if (user.avatar) {
          var removeBtn = el("button", { class: "btn btn--ghost", type: "button" }, [ui.icon("trash-2"), "Retirer la photo"]);
          actions.appendChild(removeBtn);
          removeBtn.addEventListener("click", function () {
            ui.confirm("Retirer votre photo de profil ?", "Retirer").then(function (yes) {
              if (!yes) return;
              api.del("/api/me/avatar").then(function (data) {
                user.avatar = data.user.avatar;
                paint();
                ui.toast("Photo retirée");
              }, function (err) { ui.toast(err.message, true); });
            });
          });
        }

        editBtn.addEventListener("click", function () {
          var win = ui.modal("Modifier le profil");
          var built = ui.buildForm([
            { name: "name", label: "Nom", required: true, maxlength: 100, value: user.name },
            { name: "bio", label: "Présentation", type: "textarea", maxlength: 160, rows: 3, value: user.bio, hint: "160 caractères maximum." }
          ], "Enregistrer", function (values) {
            return api.patch("/api/me", { name: values.name.trim(), bio: values.bio.trim() }).then(function (data) {
              user.name = data.user.name;
              user.bio = data.user.bio;
              document.title = user.name + " — PENDAY";
              paint();
              win.close();
              ui.toast("Profil modifié");
            });
          });
          win.body.appendChild(built.form);
          win.focusFirst();
        });

        photoBtn.addEventListener("click", function () { picker.click(); });
        picker.addEventListener("change", function () {
          var file = picker.files && picker.files[0];
          picker.value = "";
          if (!file) return;
          if (!/^image\//.test(file.type)) return ui.toast("Choisissez une image.", true);
          if (file.size > AVATAR_MAX) return ui.toast("Image trop volumineuse (2 Mo maximum).", true);
          photoBtn.disabled = true;
          var form = new FormData();
          form.append("file", file);
          api.request("POST", "/api/me/avatar", form, true).then(
            function (data) {
              user.avatar = data.user.avatar;
              paint();
              ui.toast("Photo mise à jour");
            },
            function (err) { photoBtn.disabled = false; ui.toast(err.message, true); }
          );
        });
      }

      root.appendChild(el("section", { class: "profile card" }, [
        avatarBox,
        el("div", { class: "profile__main" }, [nameNode, bioNode, since]),
        stats,
        actions
      ]));
      paint();

      /* ---- publications et Réels */
      var kind = "post";
      var nextBefore = null;
      var loading = false;
      var generation = 0;

      var tabPosts = el("button", { class: "tab", type: "button", role: "tab", "aria-selected": "true", text: "Publications" });
      var tabReels = el("button", { class: "tab", type: "button", role: "tab", "aria-selected": "false", text: "Réels" });
      var list = el("div", { class: "feed", "aria-live": "polite" });
      var moreBtn = el("button", { class: "btn btn--secondary feed__more", type: "button", text: "Voir plus", hidden: true });
      root.appendChild(el("div", { class: "tabs", role: "tablist", "aria-label": "Contenu du profil" }, [tabPosts, tabReels]));
      root.appendChild(list);
      root.appendChild(moreBtn);

      function clearNotices() {
        Penday.qsa(".notice, .skeletons", list).forEach(function (n) { n.parentNode.removeChild(n); });
      }

      function emptyIfNeeded() {
        if (list.querySelector("[data-post]")) return;
        clearNotices();
        list.appendChild(ui.notice(kind === "reel"
          ? (user.mine ? "Vous n'avez publié aucun Réel." : user.name + " n'a publié aucun Réel.")
          : (user.mine ? "Vous n'avez rien publié pour l'instant." : user.name + " n'a rien publié pour l'instant.")));
      }

      function load(reset) {
        if (loading && !reset) return;
        var mine = ++generation;
        loading = true;
        moreBtn.disabled = true;
        if (reset) { list.textContent = ""; nextBefore = null; moreBtn.hidden = true; }
        list.appendChild(ui.skeleton("post", reset ? 2 : 1));
        var params = { kind: kind, limit: 10 };
        if (nextBefore) params.before = nextBefore;
        api.get("/api/users/" + user.id + "/posts", params).then(
          function (data) {
            if (mine !== generation) return;
            loading = false;
            clearNotices();
            data.posts.forEach(function (post) {
              list.appendChild(Penday.posts.render(post, {
                mode: "profile",
                onRemoved: function () {
                  if (kind === "reel") user.reels = Math.max(0, user.reels - 1);
                  else user.posts = Math.max(0, user.posts - 1);
                  paint();
                  emptyIfNeeded();
                }
              }));
            });
            nextBefore = data.next_before;
            moreBtn.hidden = !nextBefore;
            moreBtn.disabled = false;
            emptyIfNeeded();
            if (nextBefore && scroller) scroller.recheck();
          },
          function (err) {
            if (mine !== generation) return;
            loading = false;
            moreBtn.disabled = false;
            clearNotices();
            list.appendChild(ui.notice(err.message, "Réessayer", function () { load(true); }));
          }
        );
      }

      function setKind(next) {
        if (next === kind) return;
        kind = next;
        tabPosts.setAttribute("aria-selected", String(kind === "post"));
        tabReels.setAttribute("aria-selected", String(kind === "reel"));
        loading = false;
        load(true);
      }
      tabPosts.addEventListener("click", function () { setKind("post"); });
      tabReels.addEventListener("click", function () { setKind("reel"); });
      moreBtn.addEventListener("click", function () { load(false); });
      scroller = ui.infinite(moreBtn, function () { if (nextBefore) load(false); });
      load(true);
    }

    window.addEventListener("hashchange", route);
    route();
  }

  Penday.ready(init);
})();
