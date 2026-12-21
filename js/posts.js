/* ==========================================================================
   PENDAY — posts.js
   Éléments partagés par les pages qui affichent des publications
   (Accueil, Cercle, Profil) :
     Penday.posts.render(post, options)   → carte d'une publication
     Penday.posts.composer(options)       → éditeur (texte, images ou vidéo)

   render : j'aime (instantané), commentaires, partage, enregistrement,
            modification et suppression de ses propres publications.
     options.mode        "feed" | "saved" | "circle" | "profile"
     options.onRemoved   fonction(carte) appelée après suppression
     options.onUnsaved   fonction(carte) appelée quand on retire l'enregistrement (mode "saved")
   composer : options.endpoint (défaut /api/posts), options.onPublished(post)
   ========================================================================== */
(function () {
  "use strict";

  var Penday = (window.Penday = window.Penday || {});

  var BODY_MAX = 2000;
  var MAX_IMAGES = 4;
  var IMAGE_MAX = 5 * 1024 * 1024;
  var VIDEO_MAX = 50 * 1024 * 1024;
  var ACCEPT = "image/jpeg,image/png,image/gif,image/webp,video/mp4,video/webm";

  /* ------------------------------------------------------------------ outils */
  function actionButton(iconName, label, count, pressed) {
    var u = Penday.ui;
    var counter = u.el("span", { "data-count": true, text: count === null ? "" : String(count) });
    var btn = u.el("button", {
      class: "action", type: "button", "aria-label": label,
      "aria-pressed": pressed === undefined ? null : String(!!pressed)
    }, [u.icon(iconName), counter]);
    return { btn: btn, setCount: function (n) { counter.textContent = String(n); } };
  }

  function pop(btn) {
    btn.classList.remove("is-popping");
    void btn.offsetWidth; // relance l'animation
    btn.classList.add("is-popping");
  }

  function renderMedia(media) {
    var u = Penday.ui;
    if (!media.length) return null;
    if (media[0].kind === "video") {
      return u.el("div", { class: "post__gallery post__gallery--video" }, [
        u.el("video", { src: media[0].url, controls: true, playsinline: true, preload: "metadata" })
      ]);
    }
    return u.el("div", { class: "post__gallery post__gallery--" + media.length }, media.map(function (m) {
      var img = u.el("img", { src: m.url, alt: "Image de la publication", loading: "lazy" });
      var open = u.el("button", { class: "post__image", type: "button", "aria-label": "Agrandir l'image" }, [img]);
      open.addEventListener("click", function () {
        var win = u.modal("Image");
        win.body.appendChild(u.el("img", { class: "modal__image", src: m.url, alt: "Image de la publication" }));
      });
      return open;
    }));
  }

  function sharePost(post, counter) {
    var u = Penday.ui;
    var text = post.body ? post.body.slice(0, 200) : "Publication de " + post.author.name;
    var url = window.location.origin + "/";
    function count() {
      return Penday.api.post("/api/posts/" + post.id + "/share").then(function (data) { counter.setCount(data.shares); });
    }
    function fail(err) {
      if (err && err.name === "AbortError") return; // partage annulé : rien à compter
      u.toast((err && err.message) || "Partage impossible.", true);
    }
    if (navigator.share) return navigator.share({ title: "PENDAY", text: text, url: url }).then(count, fail);
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text + " — " + url).then(function () {
        u.toast("Texte copié : collez-le où vous voulez.");
        return count();
      }, function () { u.toast("Partage indisponible sur cet appareil.", true); });
    }
    u.toast("Partage indisponible sur cet appareil.", true);
  }

  /* ------------------------------------------------------------------ une publication */
  function render(post, options) {
    options = options || {};
    var u = Penday.ui;
    var el = u.el;
    var api = Penday.api;
    var mode = options.mode || "feed";

    var likes = post.likes;
    var like = actionButton("heart", "J'aime", likes, post.liked);
    var comment = actionButton("message-circle", "Commentaires", post.comments);
    comment.btn.setAttribute("aria-expanded", "false");
    var share = actionButton("share-2", "Partager", post.shares);
    var save = actionButton("bookmark", "Enregistrer", null, post.saved);
    save.btn.classList.add("push");

    var timeLabel = el("span", { text: u.timeAgo(post.created_at) + (post.edited ? " · modifié" : "") });
    var circleTag = post.circle && mode !== "circle"
      ? el("a", { class: "tag", href: "cercle.html#c=" + post.circle.id }, [u.icon("users"), post.circle.name])
      : null;

    var edit = post.mine ? el("button", { class: "icon-btn post__tool", type: "button", "aria-label": "Modifier ma publication" }, [u.icon("pencil")]) : null;
    var remove = post.mine ? el("button", { class: "icon-btn post__tool post__delete", type: "button", "aria-label": "Supprimer ma publication" }, [u.icon("trash-2")]) : null;

    var textNode = post.body ? el("p", { class: "post__text", text: post.body }) : null;
    var commentsBox = el("div", { class: "post__comments", hidden: true });
    var body = post.body;

    var card = el("article", { class: "post", "data-post": post.id }, [
      el("div", { class: "post__head" }, [
        u.profileLink(post.author, "post__avatar", [u.avatar(post.author.name, 40, post.author.avatar)]),
        el("div", { class: "post__meta" }, [
          u.profileLink(post.author, "post__author", [el("strong", { text: post.author.name })]),
          el("span", {}, [timeLabel, circleTag ? " " : null, circleTag])
        ]),
        post.mine ? el("span", { class: "push post__tools" }, [edit, remove]) : null
      ]),
      textNode,
      renderMedia(post.media),
      el("div", { class: "post__actions" }, [like.btn, comment.btn, share.btn, save.btn]),
      commentsBox
    ]);

    /* ---- j'aime : l'affichage change tout de suite, le serveur confirme ensuite */
    var likeBusy = false;
    like.btn.addEventListener("click", function () {
      if (likeBusy) return;
      var on = like.btn.getAttribute("aria-pressed") !== "true";
      var before = { pressed: !on, count: likes };
      likes = Math.max(0, likes + (on ? 1 : -1));
      like.btn.setAttribute("aria-pressed", String(on));
      like.setCount(likes);
      pop(like.btn);
      likeBusy = true;
      (on ? api.put : api.del)("/api/posts/" + post.id + "/like").then(
        function (data) {
          likeBusy = false;
          likes = data.likes;
          like.btn.setAttribute("aria-pressed", String(data.liked));
          like.setCount(likes);
        },
        function (err) {
          likeBusy = false;
          likes = before.count;
          like.btn.setAttribute("aria-pressed", String(before.pressed));
          like.setCount(likes);
          u.toast(err.message, true);
        }
      );
    });

    /* ---- enregistrer */
    save.btn.addEventListener("click", function () {
      if (save.btn.disabled) return;
      var on = save.btn.getAttribute("aria-pressed") !== "true";
      save.btn.disabled = true;
      (on ? api.put : api.del)("/api/posts/" + post.id + "/save").then(
        function (data) {
          save.btn.disabled = false;
          save.btn.setAttribute("aria-pressed", String(data.saved));
          pop(save.btn);
          u.toast(data.saved ? "Publication enregistrée" : "Retirée des enregistrées");
          if (mode === "saved" && !data.saved && options.onUnsaved) options.onUnsaved(card);
        },
        function (err) { save.btn.disabled = false; u.toast(err.message, true); }
      );
    });

    /* ---- commentaires */
    var mounted = false;
    comment.btn.addEventListener("click", function () {
      var open = commentsBox.hidden;
      commentsBox.hidden = !open;
      comment.btn.setAttribute("aria-expanded", String(open));
      if (open && !mounted) {
        mounted = true;
        Penday.comments.mount(commentsBox, post.id, { onCount: comment.setCount });
      }
    });

    share.btn.addEventListener("click", function () { sharePost(post, share); });

    /* ---- modifier mon texte */
    if (edit) {
      edit.addEventListener("click", function () {
        if (card.querySelector(".post__editor")) return;
        var field = el("textarea", { class: "input", rows: "4", maxlength: String(BODY_MAX), "aria-label": "Modifier le texte" });
        field.value = body;
        var error = el("p", { class: "field__error", hidden: true });
        var cancel = el("button", { class: "btn btn--ghost", type: "button", text: "Annuler" });
        var saveBtn = el("button", { class: "btn btn--primary", type: "submit", text: "Enregistrer" });
        var editor = el("form", { class: "post__editor" }, [field, error, el("div", { class: "post__editor-actions" }, [cancel, saveBtn])]);
        if (textNode) textNode.hidden = true;
        card.insertBefore(editor, textNode ? textNode.nextSibling : card.querySelector(".post__head").nextSibling);
        field.focus();

        function close() { editor.parentNode.removeChild(editor); if (textNode) textNode.hidden = false; }
        cancel.addEventListener("click", close);
        editor.addEventListener("keydown", function (e) { if (e.key === "Escape") { e.stopPropagation(); close(); } });
        editor.addEventListener("submit", function (event) {
          event.preventDefault();
          var next = field.value.trim();
          if (next === body) return close();
          saveBtn.disabled = true;
          error.hidden = true;
          api.patch("/api/posts/" + post.id, { body: next }).then(
            function (data) {
              body = data.post.body;
              if (!textNode && body) {
                textNode = el("p", { class: "post__text" });
                card.insertBefore(textNode, editor);
              }
              if (textNode) { textNode.textContent = body; textNode.hidden = !body; }
              timeLabel.textContent = u.timeAgo(data.post.created_at) + " · modifié";
              close();
              u.toast("Publication modifiée");
            },
            function (err) {
              saveBtn.disabled = false;
              error.textContent = (err.fields && err.fields.body) || err.message;
              error.hidden = false;
            }
          );
        });
      });
    }

    /* ---- supprimer */
    if (remove) {
      remove.addEventListener("click", function () {
        u.confirm("Supprimer cette publication ? Cette action est définitive.").then(function (yes) {
          if (!yes) return;
          remove.disabled = true;
          api.del("/api/posts/" + post.id).then(
            function () {
              card.parentNode && card.parentNode.removeChild(card);
              u.toast("Publication supprimée");
              if (options.onRemoved) options.onRemoved(card);
            },
            function (err) { remove.disabled = false; u.toast(err.message, true); }
          );
        });
      });
    }
    return card;
  }

  /* ------------------------------------------------------------------ l'éditeur */
  function composer(options) {
    options = options || {};
    var u = Penday.ui;
    var el = u.el;
    var api = Penday.api;
    var endpoint = options.endpoint || "/api/posts";

    var files = []; // { id, kind, preview, node }
    var busy = 0; // envois en cours

    var textarea = el("textarea", {
      class: "input composer__text", rows: "3", maxlength: String(BODY_MAX),
      placeholder: options.placeholder || "Quoi de neuf ?", "aria-label": "Texte de la publication"
    });
    var count = el("span", { class: "composer__count", "aria-live": "polite" });
    var tray = el("ul", { class: "composer__files", hidden: true });
    var picker = el("input", { type: "file", accept: ACCEPT, multiple: true, hidden: true, "aria-hidden": "true", tabindex: "-1" });
    var addBtn = el("button", { class: "btn btn--ghost", type: "button" }, [u.icon("image"), "Photo ou vidéo"]);
    var publish = el("button", { class: "btn btn--primary", type: "submit", text: "Publier" });
    var form = el("form", { class: "composer card" }, [
      textarea, tray,
      el("div", { class: "composer__bar" }, [addBtn, picker, count, publish])
    ]);

    function hasVideo() { return files.some(function (f) { return f.kind === "video"; }); }

    function refresh() {
      tray.hidden = files.length === 0;
      publish.disabled = busy > 0;
      var left = BODY_MAX - textarea.value.length;
      count.textContent = left <= 200 ? String(left) : "";
      count.classList.toggle("is-low", left <= 20);
    }

    function removeFile(item) {
      files.splice(files.indexOf(item), 1);
      if (item.preview) URL.revokeObjectURL(item.preview);
      if (item.node.parentNode) item.node.parentNode.removeChild(item.node);
      refresh();
    }

    function addFile(file) {
      var isVideo = /^video\//.test(file.type);
      var isImage = /^image\//.test(file.type);
      if (!isVideo && !isImage) return u.toast("« " + file.name + " » : format non pris en charge.", true);
      if (file.size > (isVideo ? VIDEO_MAX : IMAGE_MAX)) {
        return u.toast("« " + file.name + " » est trop volumineux (" + (isVideo ? "50" : "5") + " Mo maximum).", true);
      }
      if (isVideo && files.length > 0) return u.toast("Une vidéo se publie seule : retirez d'abord les autres fichiers.", true);
      if (isImage && hasVideo()) return u.toast("Une vidéo se publie seule : retirez-la pour ajouter des images.", true);
      if (isImage && files.length >= MAX_IMAGES) return u.toast("4 images au maximum par publication.", true);

      var preview = URL.createObjectURL(file);
      var thumb = isVideo
        ? el("video", { src: preview, muted: true, preload: "metadata", "aria-label": "Aperçu de la vidéo" })
        : el("img", { src: preview, alt: "Aperçu de l'image" });
      var state = el("span", { class: "composer__state", text: "Envoi…" });
      var removeBtn = el("button", { class: "composer__remove", type: "button", "aria-label": "Retirer ce fichier" }, [u.icon("x")]);
      var node = el("li", { class: "composer__file" }, [thumb, state, removeBtn]);
      var item = { id: null, kind: isVideo ? "video" : "image", preview: preview, node: node };
      files.push(item);
      tray.appendChild(node);
      removeBtn.addEventListener("click", function () { item.removed = true; removeFile(item); });

      busy++;
      refresh();
      api.upload(file).then(
        function (media) {
          busy--;
          if (item.removed) return refresh();
          item.id = media.id;
          node.classList.add("is-ready");
          state.hidden = true;
          refresh();
        },
        function (err) {
          busy--;
          if (!item.removed) removeFile(item);
          u.toast("« " + file.name + " » : " + err.message, true);
          refresh();
        }
      );
    }

    addBtn.addEventListener("click", function () { picker.click(); });
    picker.addEventListener("change", function () {
      Array.prototype.slice.call(picker.files).forEach(addFile);
      picker.value = "";
    });
    textarea.addEventListener("input", refresh);

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      if (busy > 0 || publish.disabled) return;
      var body = textarea.value.trim();
      if (!body && !files.length) return u.toast("Écrivez un texte ou ajoutez une image ou une vidéo.", true);
      publish.disabled = true;
      publish.textContent = "Publication…";
      api.post(endpoint, { body: body, media_ids: files.map(function (f) { return f.id; }) }).then(
        function (data) {
          files.slice().forEach(removeFile);
          textarea.value = "";
          publish.textContent = "Publier";
          refresh();
          u.toast("Publication envoyée");
          if (options.onPublished) options.onPublished(data.post);
        },
        function (err) {
          publish.textContent = "Publier";
          refresh();
          u.toast((err.fields && (err.fields.body || err.fields.media_ids)) || err.message, true);
        }
      );
    });

    refresh();
    return { node: form };
  }

  Penday.posts = { render: render, composer: composer };
})();
