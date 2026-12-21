/* ==========================================================================
   PENDAY — options.js  (pages/opportunites.html et pages/projets.html)
   « Option » du menu du bas : Opportunités (emploi, stage, bourse, concours,
   formation, appel à projets) et Projets. Recherche, filtres, détail,
   publication et suppression de ses propres annonces. Les données viennent
   du serveur (server/API.md) ; rien n'est préparé d'avance dans la page.
   La page lit l'attribut data-options="opportunites" ou "projets".
   ========================================================================== */
(function () {
  "use strict";

  var Penday = (window.Penday = window.Penday || {});

  function init() {
    var root = Penday.qs("[data-options]");
    if (!root || !Penday.ui || !Penday.api) return;

    var ui = Penday.ui;
    var el = ui.el;
    var api = Penday.api;

    var isOpp = root.getAttribute("data-options") === "opportunites";
    var endpoint = isOpp ? "/api/opportunities" : "/api/projects";
    var listKey = isOpp ? "opportunities" : "projects";
    var itemKey = isOpp ? "opportunity" : "project";

    var nextBefore = null;
    var loading = false;
    var seq = 0; // ignore les réponses d'une recherche dépassée

    /* ------------------------------------------------------------ filtres */
    var searchInput = el("input", {
      class: "input", type: "search", maxlength: "100", autocomplete: "off",
      placeholder: isOpp ? "Chercher une opportunité…" : "Chercher un projet…",
      "aria-label": isOpp ? "Chercher une opportunité" : "Chercher un projet"
    });
    var select = el("select", { class: "input", "aria-label": isOpp ? "Type d'opportunité" : "Catégorie" }, [
      el("option", { value: "", text: isOpp ? "Tous les types" : "Toutes les catégories" })
    ]);
    var countryInput = isOpp
      ? el("input", { class: "input", type: "text", maxlength: "60", placeholder: "Pays", "aria-label": "Pays", autocomplete: "off" })
      : null;
    var flag = el("input", { type: "checkbox" });
    var flagLabel = el("label", { class: "check" }, [
      flag, el("span", { text: isOpp ? "Encore ouvertes" : "Cherchent des partenaires" })
    ]);
    var publishBtn = el("button", { class: "btn btn--primary", type: "button" }, [
      ui.icon("plus"), isOpp ? "Publier une opportunité" : "Publier un projet"
    ]);

    var results = el("ul", { class: "cards-list" });
    var status = el("div", { class: "cards-status", "aria-live": "polite" });
    var moreBtn = el("button", { class: "btn btn--secondary feed__more", type: "button", text: "Voir plus", hidden: true });

    root.appendChild(el("div", { class: "options__top" }, [publishBtn]));
    root.appendChild(el("div", { class: "options__filters" }, [
      el("div", { class: "messages__search" }, [ui.icon("search"), searchInput]),
      el("div", { class: "options__row" }, [select, countryInput]),
      flagLabel
    ]));
    root.appendChild(status);
    root.appendChild(results);
    root.appendChild(moreBtn);

    function params() {
      var p = { limit: 10, q: searchInput.value.trim() };
      if (isOpp) {
        p.type = select.value;
        p.country = countryInput.value.trim();
        p.open = flag.checked;
      } else {
        p.category = select.value;
        p.partners = flag.checked;
      }
      return p;
    }

    /* ------------------------------------------------------------ cartes */
    function metaLine(iconName, text) {
      return text ? el("span", { class: "meta" }, [ui.icon(iconName), text]) : null;
    }

    function badges(item) {
      if (isOpp) {
        return [
          el("span", { class: "badge badge--accent", text: item.type_label }),
          item.expired ? el("span", { class: "badge", text: "Date limite passée" }) : null
        ];
      }
      return [
        el("span", { class: "badge badge--accent", text: item.category }),
        item.partners_wanted ? el("span", { class: "badge", text: "Cherche des partenaires" }) : null
      ];
    }

    function place(item) {
      return [item.location, isOpp ? item.country : ""].filter(Boolean).join(", ");
    }

    function renderCard(item) {
      var open = el("button", { class: "btn btn--secondary", type: "button", text: "Voir le détail" });
      open.addEventListener("click", function () { openDetail(item.id); });
      return el("li", { class: "offer card" }, [
        el("div", { class: "offer__badges" }, badges(item)),
        el("h2", { class: "offer__title", text: item.title }),
        isOpp ? el("p", { class: "offer__org", text: item.organization }) : el("p", { class: "offer__org", text: "Par " + item.author.name }),
        el("div", { class: "offer__meta" }, [
          metaLine("map-pin", place(item)),
          isOpp && item.deadline ? metaLine("calendar", "Date limite : " + ui.formatDate(item.deadline)) : null
        ]),
        el("p", { class: "offer__text", text: item.description }),
        el("div", { class: "offer__actions" }, [open])
      ]);
    }

    /* ------------------------------------------------------------ détail */
    function safeLink(url) {
      return /^https?:\/\//i.test(url || "") ? url : "";
    }

    function openDetail(id) {
      var win = ui.modal("Détail");
      win.body.appendChild(el("p", { class: "notice notice--plain", text: "Chargement…" }));
      api.get(endpoint + "/" + id).then(
        function (data) {
          var item = data[itemKey];
          win.body.textContent = "";

          var facts = [];
          if (isOpp) {
            facts.push(["Organisation", item.organization]);
            facts.push(["Lieu", place(item)]);
            facts.push(["Date limite", item.deadline ? ui.formatDate(item.deadline) + (item.expired ? " (passée)" : "") : ""]);
          } else {
            facts.push(["Lieu", item.location]);
            facts.push(["Profil de partenaire recherché", item.partners_wanted ? item.partner_profile || "Non précisé" : ""]);
          }
          var dl = el("dl", { class: "facts" });
          facts.forEach(function (f) {
            if (!f[1]) return;
            dl.appendChild(el("dt", { text: f[0] }));
            dl.appendChild(el("dd", { text: f[1] }));
          });

          var actions = [];
          var link = isOpp ? safeLink(item.link) : "";
          if (link) {
            actions.push(el("a", { class: "btn btn--primary", href: link, target: "_blank", rel: "noopener noreferrer" },
              ["Voir l'annonce", ui.icon("external-link")]));
          }
          if (item.mine) {
            var edit = el("button", { class: "btn btn--secondary", type: "button" }, [ui.icon("pencil"), "Modifier"]);
            edit.addEventListener("click", function () { win.close(); openPublish(item); });
            var del = el("button", { class: "btn btn--ghost", type: "button" }, [ui.icon("trash-2"), "Supprimer"]);
            del.addEventListener("click", function () {
              ui.confirm("Supprimer cette annonce ? Cette action est définitive.").then(function (yes) {
                if (!yes) return;
                del.disabled = true;
                api.del(endpoint + "/" + item.id).then(
                  function () { win.close(); ui.toast("Annonce supprimée"); load(true); if (!isOpp) loadCategories(); },
                  function (err) { del.disabled = false; ui.toast(err.message, true); }
                );
              });
            });
            actions.push(edit);
            actions.push(del);
          }

          win.body.appendChild(el("div", { class: "offer__badges" }, badges(item)));
          win.body.appendChild(el("h3", { class: "detail__title", text: item.title }));
          win.body.appendChild(dl);
          win.body.appendChild(el("p", { class: "detail__text", text: item.description }));
          win.body.appendChild(el("p", { class: "detail__author" }, ["Publié par ", ui.profileLink(item.author, "", [item.author.name]), " · " + ui.timeAgo(item.created_at)]));
          if (actions.length) win.body.appendChild(el("div", { class: "offer__actions" }, actions));
        },
        function (err) {
          win.body.textContent = "";
          win.body.appendChild(ui.errorBox(err.status === 404 ? "Cette annonce n'existe plus." : err.message));
        }
      );
    }

    /* ------------------------------------------------------------ chargement */
    function load(reset) {
      if (loading && !reset) return;
      var mine = ++seq;
      loading = true;
      moreBtn.disabled = true;
      var query = params();
      if (reset) {
        nextBefore = null;
        moreBtn.hidden = true;
        status.textContent = "";
        results.textContent = "";
        status.appendChild(el("p", { class: "notice notice--plain", text: "Chargement…" }));
      } else if (nextBefore) {
        query.before = nextBefore;
      }
      api.get(endpoint, query).then(
        function (data) {
          if (mine !== seq) return;
          loading = false;
          status.textContent = "";
          data[listKey].forEach(function (item) { results.appendChild(renderCard(item)); });
          nextBefore = data.next_before;
          moreBtn.hidden = !nextBefore;
          moreBtn.disabled = false;
          if (!results.children.length) {
            var filtered = query.q || query.type || query.country || query.open || query.category || query.partners;
            status.appendChild(ui.notice(filtered
              ? "Aucun résultat pour cette recherche."
              : isOpp ? "Aucune opportunité publiée pour l'instant." : "Aucun projet publié pour l'instant."));
          }
        },
        function (err) {
          if (mine !== seq) return;
          loading = false;
          moreBtn.disabled = false;
          status.textContent = "";
          status.appendChild(ui.notice(err.message, "Réessayer", function () { load(true); }));
        }
      );
    }

    /* ------------------------------------------------------------ listes de filtres */
    var knownCategories = [];

    function fillSelect(options) {
      var current = select.value;
      while (select.options.length > 1) select.remove(1);
      options.forEach(function (o) { select.appendChild(el("option", { value: o.value, text: o.label })); });
      select.value = options.some(function (o) { return o.value === current; }) ? current : "";
    }

    var opportunityTypes = [];
    function loadTypes() {
      api.get("/api/opportunities/types").then(function (data) {
        opportunityTypes = data.types;
        fillSelect(data.types.map(function (t) { return { value: t.id, label: t.label }; }));
      }, function () { /* le message d'erreur est déjà donné par la liste */ });
    }

    function loadCategories() {
      api.get("/api/projects/categories").then(function (data) {
        knownCategories = data.categories.map(function (c) { return c.name; });
        fillSelect(data.categories.map(function (c) { return { value: c.name, label: c.name + " (" + c.count + ")" }; }));
      }, function () { /* idem */ });
    }

    /* ------------------------------------------------------------ publier / modifier */
    function openPublish(existing) {
      var win = ui.modal(existing ? "Modifier l'annonce" : (isOpp ? "Publier une opportunité" : "Publier un projet"));
      var fields;

      if (isOpp) {
        fields = [
          { name: "type", label: "Type", type: "select", required: true,
            options: [{ value: "", label: "Choisir…" }].concat(opportunityTypes.map(function (t) { return { value: t.id, label: t.label }; })) },
          { name: "title", label: "Titre", required: true, maxlength: 150 },
          { name: "organization", label: "Organisation", required: true, maxlength: 150 },
          { name: "description", label: "Description", type: "textarea", required: true, maxlength: 3000, rows: 5, hint: "10 caractères minimum." },
          { name: "location", label: "Lieu", maxlength: 100 },
          { name: "country", label: "Pays", maxlength: 60 },
          { name: "deadline", label: "Date limite", type: "date" },
          { name: "link", label: "Lien de l'annonce", type: "url", maxlength: 500, hint: "Adresse commençant par http:// ou https://" }
        ];
      } else {
        fields = [
          { name: "title", label: "Titre", required: true, maxlength: 150 },
          { name: "category", label: "Catégorie", required: true, maxlength: 50, list: "project-categories",
            hint: "Choisissez une catégorie existante ou écrivez la vôtre." },
          { name: "description", label: "Description", type: "textarea", required: true, maxlength: 3000, rows: 5, hint: "10 caractères minimum." },
          { name: "location", label: "Lieu", maxlength: 100 },
          { name: "partners_wanted", label: "Je cherche des partenaires", type: "checkbox" },
          { name: "partner_profile", label: "Profil de partenaire recherché", type: "textarea", maxlength: 1000, rows: 3 }
        ];
      }

      if (existing) {
        fields.forEach(function (f) {
          var v = existing[f.name];
          f.value = v === undefined || v === null ? "" : v;
        });
      }

      var built = ui.buildForm(fields, existing ? "Enregistrer" : "Publier", function (values) {
        var body = {};
        Object.keys(values).forEach(function (key) {
          var v = values[key];
          if (typeof v === "string") v = v.trim();
          if (v !== "" ) body[key] = v;
        });
        var call = existing ? api.put(endpoint + "/" + existing.id, body) : api.post(endpoint, body);
        return call.then(function () {
          win.close();
          ui.toast(existing ? "Annonce modifiée" : "Annonce publiée");
          load(true);
          if (!isOpp) loadCategories();
        });
      });

      if (!isOpp) {
        var list = el("datalist", { id: "project-categories" }, knownCategories.map(function (c) { return el("option", { value: c }); }));
        built.form.appendChild(list);
        var profileBox = built.wrapper("partner_profile");
        profileBox.hidden = !(existing && existing.partners_wanted);
        built.field("partners_wanted").addEventListener("change", function (event) {
          profileBox.hidden = !event.target.checked;
          if (!event.target.checked) built.field("partner_profile").value = "";
        });
      }
      win.body.appendChild(built.form);
      win.focusFirst();
    }

    /* ------------------------------------------------------------ branchements */
    var searchTimer = null;
    searchInput.addEventListener("input", function () {
      window.clearTimeout(searchTimer);
      searchTimer = window.setTimeout(function () { load(true); }, 350);
    });
    if (countryInput) {
      countryInput.addEventListener("input", function () {
        window.clearTimeout(searchTimer);
        searchTimer = window.setTimeout(function () { load(true); }, 350);
      });
    }
    select.addEventListener("change", function () { load(true); });
    flag.addEventListener("change", function () { load(true); });
    moreBtn.addEventListener("click", function () { load(false); });
    publishBtn.addEventListener("click", function () { openPublish(null); });

    if (isOpp) loadTypes(); else loadCategories();
    load(true);

    var deep = /^#(\d+)$/.exec(window.location.hash);
    if (deep) openDetail(parseInt(deep[1], 10));
  }

  Penday.ready(init);
})();
