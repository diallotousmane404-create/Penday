/* ==========================================================================
   PENDAY — navigation.js
   1) En-tête du site (accueil) : état « défilé », menu mobile accessible.
   2) Navigation du bas des pages de l'application : 4 boutons
        Accueil · Réel · Discussions · Option (Opportunités et Projets).
      Elle s'ajoute toute seule sur toute page située dans pages/ qui charge
      main.js et navigation.js : il n'y a rien à copier dans chaque page.
   ========================================================================== */
(function () {
  "use strict";

  var Penday = (window.Penday = window.Penday || {});
  var MOBILE_BREAKPOINT = 860;

  /* ======================================================================
     1) En-tête du site
     ====================================================================== */
  var header, nav, toggle;

  function setOpen(open) {
    nav.classList.toggle("is-open", open);
    toggle.setAttribute("aria-expanded", String(open));
    toggle.setAttribute("aria-label", open ? "Fermer le menu" : "Ouvrir le menu");
    var use = toggle.querySelector("use");
    if (use) use.setAttribute("href", open ? "#i-x" : "#i-menu");
  }

  function isOpen() {
    return nav.classList.contains("is-open");
  }

  function onScroll() {
    header.classList.toggle("is-scrolled", window.scrollY > 8);
  }

  function initHeader() {
    header = document.querySelector("[data-header]");
    nav = document.querySelector("[data-nav]");
    toggle = document.querySelector("[data-nav-toggle]");
    if (!header || !nav || !toggle) return;

    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });

    toggle.addEventListener("click", function () {
      setOpen(!isOpen());
    });

    // Ferme le menu après un clic sur un lien
    nav.addEventListener("click", function (event) {
      if (event.target.closest("a")) setOpen(false);
    });

    // Échap ferme le menu et rend le focus au bouton
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && isOpen()) {
        setOpen(false);
        toggle.focus();
      }
    });

    // Clic en dehors du menu
    document.addEventListener("click", function (event) {
      if (isOpen() && !header.contains(event.target)) setOpen(false);
    });

    // Repasse en affichage bureau : on réinitialise
    window.addEventListener("resize", function () {
      if (window.innerWidth > MOBILE_BREAKPOINT && isOpen()) setOpen(false);
    });
  }

  /* ======================================================================
     2) Navigation du bas (pages de l'application)
     Les liens sont relatifs : ils fonctionnent depuis pages/.
     ====================================================================== */
  var BOTTOM_ITEMS = [
    { id: "accueil", label: "Accueil", icon: "home", href: "pulse.html" },
    { id: "reel", label: "Réel", icon: "circle-play", href: "flash.html" },
    { id: "discussions", label: "Discussions", icon: "message-circle", href: "messages.html" },
    {
      id: "option",
      label: "Option",
      icon: "layout-grid",
      menu: [
        { label: "Opportunités", icon: "briefcase", href: "opportunites.html" },
        { label: "Projets", icon: "rocket", href: "projets.html" },
        { label: "Cercle", icon: "users", href: "cercle.html" }
      ]
    }
  ];

  function iconMarkup(name) {
    return '<svg class="icon" aria-hidden="true"><use href="#i-' + name + '"></use></svg>';
  }

  function currentFile() {
    return window.location.pathname.split("/").pop();
  }

  function isInAppFolder() {
    return window.location.pathname.indexOf("/pages/") !== -1;
  }

  function buildBottomNav() {
    var file = currentFile();
    var navEl = document.createElement("nav");
    navEl.className = "bottom-nav";
    navEl.setAttribute("aria-label", "Navigation principale");

    var html = '<div class="bottom-nav__inner"><ul class="bottom-nav__list">';
    BOTTOM_ITEMS.forEach(function (item) {
      if (item.menu) {
        var inMenu = item.menu.some(function (entry) { return entry.href === file; });
        html +=
          '<li><button class="bottom-nav__item" type="button" data-sheet-toggle ' +
          'aria-haspopup="true" aria-expanded="false" aria-controls="bottom-sheet"' +
          (inMenu ? ' aria-current="page"' : "") + ">" +
          '<span class="bottom-nav__icon">' + iconMarkup(item.icon) + "</span>" +
          "<span>" + item.label + "</span></button></li>";
      } else {
        html +=
          '<li><a class="bottom-nav__item" href="' + item.href + '"' +
          (item.href === file ? ' aria-current="page"' : "") + ">" +
          '<span class="bottom-nav__icon">' + iconMarkup(item.icon) + "</span>" +
          "<span>" + item.label + "</span></a></li>";
      }
    });
    html += "</ul>";

    var option = BOTTOM_ITEMS[BOTTOM_ITEMS.length - 1];
    html += '<ul class="bottom-sheet" id="bottom-sheet" aria-label="' + option.label + '">';
    option.menu.forEach(function (entry) {
      html +=
        '<li><a href="' + entry.href + '"' + (entry.href === file ? ' aria-current="page"' : "") + ">" +
        iconMarkup(entry.icon) + "<span>" + entry.label + "</span></a></li>";
    });
    html += "</ul></div>";

    navEl.innerHTML = html; // contenu entièrement défini ci-dessus (aucune donnée externe)
    return navEl;
  }

  function initBottomNav() {
    if (!isInAppFolder() || document.querySelector(".bottom-nav")) return;

    var navEl = buildBottomNav();
    document.body.appendChild(navEl);
    document.body.classList.add("has-bottom-nav");

    var button = navEl.querySelector("[data-sheet-toggle]");
    var sheet = navEl.querySelector(".bottom-sheet");

    function setSheet(open) {
      sheet.classList.toggle("is-open", open);
      button.setAttribute("aria-expanded", String(open));
    }

    button.addEventListener("click", function () {
      setSheet(button.getAttribute("aria-expanded") !== "true");
    });

    // Un clic sur un lien du menu le referme
    sheet.addEventListener("click", function (event) {
      if (event.target.closest("a")) setSheet(false);
    });

    // Échap referme le menu et rend le focus au bouton
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && sheet.classList.contains("is-open")) {
        setSheet(false);
        button.focus();
      }
    });

    // Clic en dehors du menu
    document.addEventListener("click", function (event) {
      if (sheet.classList.contains("is-open") && !sheet.contains(event.target) && !button.contains(event.target)) {
        setSheet(false);
      }
    });
  }

  function init() {
    initHeader();
    initBottomNav();
  }

  Penday.navigation = { init: init };
})();
