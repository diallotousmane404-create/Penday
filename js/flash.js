/* ==========================================================================
   PENDAY — flash.js  (page pages/flash.html — « Réel »)
   Liste les vidéos publiées (GET /api/reels), permet d'en ajouter une,
   de l'aimer, de la commenter et de supprimer les siennes. La lecture
   automatique, la pause et le son sont gérés par Penday.reels (interactions.js).
   ========================================================================== */
(function () {
  "use strict";

  var Penday = (window.Penday = window.Penday || {});
  var VIDEO_MAX = 50 * 1024 * 1024;
  var PAGE = 5; // les vidéos sont lourdes : on les charge par petits groupes

  function init() {
    var list = Penday.qs("[data-reel-list]");
    if (!list || !Penday.ui || !Penday.api || !Penday.reels) return;

    var ui = Penday.ui;
    var el = ui.el;
    var api = Penday.api;

    var nextBefore = null;
    var loading = false;
    var lastCount = 0; // vidéos du serveur affichées
    var staticItems = Penday.qsa("[data-reel]", list).length; // vidéo(s) écrite(s) dans la page
    var anchor = null; // dernier bloc : quand il devient visible, on charge la suite

    /* ------------------------------------------------------------ un Réel */
    function sideButton(iconName, label, count, pressed) {
      var counter = el("span", { text: count === null ? "" : String(count) });
      var btn = el("button", {
        class: "reel__btn", type: "button", "aria-label": label,
        "aria-pressed": pressed === undefined ? null : String(!!pressed)
      }, [ui.icon(iconName), counter]);
      return { btn: btn, setCount: function (n) { counter.textContent = String(n); } };
    }

    function renderReel(post) {
      var video = post.media[0];
      var like = sideButton("heart", "J'aime", post.likes, post.liked);
      var comment = sideButton("message-circle", "Commentaires", post.comments);
      var save = sideButton("bookmark", post.saved ? "Retirer des favoris" : "Ajouter aux favoris", null, post.saved);
      var remove = post.mine ? sideButton("trash-2", "Supprimer ma vidéo", null) : null;
      var edit = post.mine ? sideButton("pencil", "Modifier la légende", null) : null;
      var caption = el("p", { text: post.body || "", hidden: !post.body });
      var timeNode = el("span", { text: ui.timeAgo(post.created_at) + (post.edited ? " · modifié" : "") });

      var item = el("article", { class: "reel__item", "data-reel": true, "data-post": post.id, "aria-label": "Vidéo de " + post.author.name }, [
        el("video", { class: "reel__video", src: video.url, muted: true, loop: true, playsinline: true, preload: "metadata" }),
        el("button", { class: "reel__tap", type: "button", "data-reel-toggle": true, "aria-label": "Lire ou mettre en pause la vidéo" }),
        el("span", { class: "reel__state", "aria-hidden": "true" }, [ui.icon("play")]),
        el("button", { class: "reel__mute", type: "button", "data-reel-mute": true, "aria-label": "Activer le son" }, [ui.icon("volume-x")]),
        el("p", { class: "reel__error", "data-reel-error": true, role: "alert", hidden: true, text: "Cette vidéo n'a pas pu être chargée." }),
        el("div", { class: "reel__info" }, [
          ui.profileLink(post.author, "reel__author", [el("strong", { text: post.author.name })]),
          caption,
          timeNode
        ]),
        el("div", { class: "reel__side" }, [like.btn, comment.btn, save.btn, edit ? edit.btn : null, remove ? remove.btn : null])
      ]);
      // Le <video> muted « en attribut » ne suffit pas pour la propriété : on la fixe aussi
      item.querySelector("video").muted = true;

      like.btn.addEventListener("click", function () {
        if (like.btn.disabled) return;
        var on = like.btn.getAttribute("aria-pressed") !== "true";
        like.btn.disabled = true;
        (on ? api.put : api.del)("/api/posts/" + post.id + "/like").then(
          function (data) {
            like.btn.disabled = false;
            like.btn.setAttribute("aria-pressed", String(data.liked));
            like.setCount(data.likes);
          },
          function (err) { like.btn.disabled = false; ui.toast(err.message, true); }
        );
      });

      save.btn.addEventListener("click", function () {
        if (save.btn.disabled) return;
        var on = save.btn.getAttribute("aria-pressed") !== "true";
        save.btn.disabled = true;
        (on ? api.put : api.del)("/api/posts/" + post.id + "/save").then(
          function (data) {
            save.btn.disabled = false;
            save.btn.setAttribute("aria-pressed", String(data.saved));
            save.btn.setAttribute("aria-label", data.saved ? "Retirer des favoris" : "Ajouter aux favoris");
            ui.toast(data.saved ? "Ajoutée à vos favoris (Accueil, onglet Enregistrées)" : "Retirée de vos favoris");
          },
          function (err) { save.btn.disabled = false; ui.toast(err.message, true); }
        );
      });

      comment.btn.addEventListener("click", function () {
        var win = ui.modal("Commentaires");
        Penday.comments.mount(win.body, post.id, { onCount: comment.setCount });
      });

      if (edit) {
        edit.btn.addEventListener("click", function () {
          var win = ui.modal("Modifier la légende");
          var built = ui.buildForm([
            { name: "body", label: "Légende", type: "textarea", maxlength: 2000, rows: 4, value: post.body || "" }
          ], "Enregistrer", function (values) {
            return api.patch("/api/posts/" + post.id, { body: values.body.trim() }).then(function (data) {
              post.body = data.post.body;
              post.edited = data.post.edited;
              caption.textContent = post.body;
              caption.hidden = !post.body;
              timeNode.textContent = ui.timeAgo(post.created_at) + " · modifié";
              win.close();
              ui.toast("Légende modifiée");
            });
          });
          win.body.appendChild(built.form);
          win.focusFirst();
        });
      }

      if (remove) {
        remove.btn.addEventListener("click", function () {
          ui.confirm("Supprimer cette vidéo ? Cette action est définitive.").then(function (yes) {
            if (!yes) return;
            remove.btn.disabled = true;
            api.del("/api/posts/" + post.id).then(
              function () {
                item.parentNode && item.parentNode.removeChild(item);
                lastCount = Math.max(0, lastCount - 1);
                ui.toast("Vidéo supprimée");
              },
              function (err) { remove.btn.disabled = false; ui.toast(err.message, true); }
            );
          });
        });
      }
      return item;
    }

    /* ------------------------------------------------------------ chargement */
    function endBlock(message, label, onClick) {
      var children = [el("p", { text: message })];
      if (label) children.push(el("button", { class: "btn btn--primary", type: "button", text: label, onclick: onClick }));
      return el("div", { class: "reel__item reel__end", "data-end": true }, [el("div", { class: "reel__end-inner" }, children)]);
    }

    function clearEnd() {
      Penday.qsa("[data-end]", list).forEach(function (n) { n.parentNode.removeChild(n); });
    }

    var sentinelObserver = "IntersectionObserver" in window
      ? new IntersectionObserver(function (entries) {
          entries.forEach(function (entry) {
            if (entry.isIntersecting && nextBefore) {
              sentinelObserver.unobserve(entry.target);
              load();
            }
          });
        }, { root: list, threshold: 0.6 })
      : null;

    function load() {
      if (loading) return;
      loading = true;
      clearEnd();
      var params = { limit: PAGE };
      if (nextBefore) params.before = nextBefore;
      api.get("/api/reels", params).then(
        function (data) {
          loading = false;
          var added = data.posts.map(renderReel);
          added.forEach(function (node) { list.appendChild(node); });
          lastCount += added.length;
          nextBefore = data.next_before;
          if (added.length) {
            Penday.reels.bind(added);
            anchor = added[added.length - 1];
            if (nextBefore && sentinelObserver) sentinelObserver.observe(anchor);
          }
          if (!nextBefore && lastCount === 0) {
            list.appendChild(endBlock(
              staticItems ? "Aucune autre vidéo pour l'instant." : "Aucune vidéo pour l'instant.",
              "Ajouter une vidéo", openAddForm
            ));
          }
        },
        function (err) {
          loading = false;
          list.appendChild(endBlock(err.message, "Réessayer", load));
        }
      );
    }

    /* ------------------------------------------------------------ ajouter une vidéo */
    function openAddForm() {
      var win = ui.modal("Ajouter une vidéo");
      var file = el("input", { class: "input", type: "file", accept: "video/mp4,video/webm", id: "reel-file", "aria-describedby": "reel-file-error" });
      var fileError = el("p", { class: "field__error", id: "reel-file-error", hidden: true });
      var caption = el("textarea", { class: "input", rows: "3", maxlength: "2000", id: "reel-caption", placeholder: "Décrivez votre vidéo…" });
      var capError = el("p", { class: "field__error", hidden: true });
      var notices = el("div", { class: "form__notice" });
      var submit = el("button", { class: "btn btn--primary btn--block", type: "submit", text: "Publier la vidéo" });

      var form = el("form", { class: "form", novalidate: true }, [
        notices,
        el("div", { class: "field" }, [
          el("label", { class: "field__label", for: "reel-file", text: "Vidéo" }),
          file,
          el("p", { class: "field__hint", text: "MP4 ou WebM, 50 Mo maximum." }),
          fileError
        ]),
        el("div", { class: "field" }, [
          el("label", { class: "field__label", for: "reel-caption", text: "Légende (facultatif)" }),
          caption, capError
        ]),
        submit
      ]);
      win.body.appendChild(form);
      file.focus();

      function fail(message) {
        fileError.textContent = message;
        fileError.hidden = false;
        file.setAttribute("aria-invalid", "true");
      }

      form.addEventListener("submit", function (event) {
        event.preventDefault();
        if (submit.disabled) return;
        fileError.hidden = true; capError.hidden = true; notices.textContent = "";
        file.removeAttribute("aria-invalid");
        var chosen = file.files && file.files[0];
        if (!chosen) return fail("Choisissez une vidéo.");
        if (!/^video\//.test(chosen.type)) return fail("Ce fichier n'est pas une vidéo.");
        if (chosen.size > VIDEO_MAX) return fail("Vidéo trop volumineuse (50 Mo maximum).");

        submit.disabled = true;
        submit.textContent = "Envoi de la vidéo…";
        api.upload(chosen)
          .then(function (media) {
            return api.post("/api/reels", { body: caption.value.trim(), media_ids: [media.id] });
          })
          .then(
            function (data) {
              win.close();
              clearEnd();
              var node = renderReel(data.post);
              var first = Penday.qs("[data-post]", list);
              list.insertBefore(node, first || Penday.qs("[data-end]", list));
              lastCount++;
              Penday.reels.bind([node]);
              node.scrollIntoView({ block: "start" });
              ui.toast("Vidéo publiée");
            },
            function (err) {
              submit.disabled = false;
              submit.textContent = "Publier la vidéo";
              if (err.fields && err.fields.body) { capError.textContent = err.fields.body; capError.hidden = false; }
              else if (err.fields && err.fields.media_ids) fail(err.fields.media_ids);
              else notices.appendChild(ui.errorBox(err.message));
            }
          );
      });
    }

    var addBtn = Penday.qs("[data-reel-add]");
    if (addBtn) addBtn.addEventListener("click", openAddForm);

    load();
  }

  Penday.ready(init);
})();
