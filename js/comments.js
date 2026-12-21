/* ==========================================================================
   PENDAY — comments.js
   Liste et saisie des commentaires d'une publication ou d'un Réel
   (utilisé par pages/pulse.html, flash.html, cercle.html et profil.html).
   On peut modifier et supprimer ses propres commentaires.

   Penday.comments.mount(container, postId, { onCount: function (total) {} })
   ========================================================================== */
(function () {
  "use strict";

  var Penday = (window.Penday = window.Penday || {});

  function mount(container, postId, options) {
    var u = Penday.ui;
    var el = u.el;
    var onCount = (options && options.onCount) || function () {};
    var total = 0;
    var nextAfter = null;

    var list = el("ul", { class: "comments__list" });
    var status = el("div", { class: "comments__status", "aria-live": "polite" });
    var more = el("button", { class: "btn btn--ghost comments__more", type: "button", text: "Voir plus de commentaires", hidden: true });
    var input = el("input", {
      class: "input", type: "text", maxlength: "1000", placeholder: "Écrire un commentaire…",
      "aria-label": "Votre commentaire", autocomplete: "off"
    });
    var send = el("button", { class: "icon-btn comments__send", type: "submit", "aria-label": "Publier le commentaire" }, [u.icon("send")]);
    var form = el("form", { class: "comments__form" }, [input, send]);

    container.textContent = "";
    container.appendChild(el("div", { class: "comments" }, [list, status, more, form]));

    function renderComment(c) {
      var textNode = el("p", { class: "comment__text", text: c.body });
      var metaTime = el("span", { text: " · " + u.timeAgo(c.created_at) + (c.edited ? " · modifié" : "") });
      var main = el("div", { class: "comment__main" }, [
        el("p", { class: "comment__meta" }, [u.profileLink(c.author, "comment__author", [el("strong", { text: c.author.name })]), metaTime]),
        textNode
      ]);
      var item = el("li", { class: "comment" }, [u.avatar(c.author.name, 32, c.author.avatar), main]);

      if (c.mine) {
        var edit = el("button", { class: "icon-btn comments__tool", type: "button", "aria-label": "Modifier mon commentaire" }, [u.icon("pencil")]);
        var remove = el("button", { class: "icon-btn comments__tool", type: "button", "aria-label": "Supprimer mon commentaire" }, [u.icon("trash-2")]);
        item.appendChild(el("div", { class: "comments__tools" }, [edit, remove]));

        edit.addEventListener("click", function () {
          var field = el("input", { class: "input", type: "text", maxlength: "1000", "aria-label": "Modifier le commentaire" });
          field.value = c.body;
          var save = el("button", { class: "btn btn--primary", type: "submit", text: "Enregistrer" });
          var cancel = el("button", { class: "btn btn--ghost", type: "button", text: "Annuler" });
          var editor = el("form", { class: "comment__editor" }, [field, el("div", { class: "comment__editor-actions" }, [cancel, save])]);
          textNode.hidden = true;
          main.appendChild(editor);
          field.focus();

          function close() { main.removeChild(editor); textNode.hidden = false; }
          cancel.addEventListener("click", close);
          editor.addEventListener("keydown", function (e) { if (e.key === "Escape") { e.stopPropagation(); close(); } });
          editor.addEventListener("submit", function (event) {
            event.preventDefault();
            var body = field.value.trim();
            if (!body) return u.toast("Le commentaire ne peut pas être vide.", true);
            if (body === c.body) return close();
            save.disabled = true;
            Penday.api.request("PATCH", "/api/comments/" + c.id, { body: body }).then(
              function (data) {
                c = data.comment;
                textNode.textContent = c.body;
                metaTime.textContent = " · " + u.timeAgo(c.created_at) + " · modifié";
                close();
              },
              function (err) { save.disabled = false; u.toast((err.fields && err.fields.body) || err.message, true); }
            );
          });
        });

        remove.addEventListener("click", function () {
          u.confirm("Supprimer ce commentaire ?").then(function (yes) {
            if (!yes) return;
            remove.disabled = true;
            Penday.api.del("/api/comments/" + c.id).then(
              function () {
                item.parentNode && item.parentNode.removeChild(item);
                total = Math.max(0, total - 1);
                onCount(total);
                if (!list.children.length) status.textContent = "Aucun commentaire pour l'instant.";
              },
              function (err) { remove.disabled = false; u.toast(err.message, true); }
            );
          });
        });
      }
      return item;
    }

    function load() {
      more.disabled = true;
      var params = { limit: 20 };
      if (nextAfter) params.after = nextAfter;
      Penday.api.get("/api/posts/" + postId + "/comments", params).then(
        function (data) {
          status.textContent = "";
          data.comments.forEach(function (c) { list.appendChild(renderComment(c)); });
          total = data.total;
          onCount(total);
          nextAfter = data.next_after;
          more.hidden = !nextAfter;
          more.disabled = false;
          if (!list.children.length) status.textContent = "Aucun commentaire pour l'instant. Soyez le premier.";
        },
        function (err) {
          more.disabled = false;
          status.textContent = "";
          status.appendChild(u.errorBox(err.message));
        }
      );
    }

    more.addEventListener("click", load);

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var body = input.value.trim();
      if (!body || send.disabled) return;
      send.disabled = true;
      Penday.api.post("/api/posts/" + postId + "/comments", { body: body }).then(
        function (data) {
          send.disabled = false;
          input.value = "";
          status.textContent = "";
          list.appendChild(renderComment(data.comment));
          total = data.total;
          onCount(total);
          input.focus();
        },
        function (err) {
          send.disabled = false;
          u.toast((err.fields && err.fields.body) || err.message, true);
        }
      );
    });

    status.appendChild(u.skeleton("row", 2));
    load();
    return { reload: function () { list.textContent = ""; nextAfter = null; load(); } };
  }

  Penday.comments = { mount: mount };
})();
