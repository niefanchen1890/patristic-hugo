(function () {
  "use strict";

  var metaBase = document.querySelector("meta[name="patristic-base"]");
  var BASE = (metaBase ? metaBase.getAttribute("content") : "/").replace(/\/+$/, "");
  function withBase(path) {
    if (!path) return "";
    if (/^https?:\/\//.test(path)) return path;
    if (BASE && path.indexOf(BASE + "/") === 0) return path;
    return BASE + (path.charAt(0) === "/" ? path : "/" + path);
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    try { localStorage.setItem("patristic-theme", theme); } catch (e) {}
    document.querySelectorAll("[data-theme-set]").forEach(function (btn) {
      btn.classList.toggle("active", btn.getAttribute("data-theme-set") === theme);
    });
  }

  function applyFontSize(size) {
    size = Math.max(15, Math.min(26, size));
    document.documentElement.style.setProperty("--reader-font-size", size + "px");
    var lbl = document.getElementById("patristic-font-label");
    if (lbl) lbl.textContent = size + "px";
    try { localStorage.setItem("patristic-font-size", String(size)); } catch (e) {}
  }

  document.addEventListener("DOMContentLoaded", function () {
    // 1. Theme & Font controls
    var savedTheme = "parchment";
    var savedSize = 19;
    try {
      savedTheme = localStorage.getItem("patristic-theme") || "parchment";
      savedSize = parseInt(localStorage.getItem("patristic-font-size") || "19", 10) || 19;
    } catch (e) {}
    applyTheme(savedTheme);
    applyFontSize(savedSize);

    document.querySelectorAll("[data-theme-set]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        applyTheme(btn.getAttribute("data-theme-set"));
      });
    });

    var decBtn = document.getElementById("patristic-font-dec");
    var incBtn = document.getElementById("patristic-font-inc");
    if (decBtn) decBtn.addEventListener("click", function () { savedSize = Math.max(15, savedSize - 1); applyFontSize(savedSize); });
    if (incBtn) incBtn.addEventListener("click", function () { savedSize = Math.min(26, savedSize + 1); applyFontSize(savedSize); });

    // 2. Keyboard shortcut '/' to focus sidebar search
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "/" && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
        var tag = (ev.target && ev.target.tagName || "").toLowerCase();
        if (tag === "input" || tag === "textarea" || tag === "select") return;
        var s = document.getElementById("sidebar-search-input");
        if (s) { ev.preventDefault(); s.focus(); }
      }
    });

    // 3. Save reading progress on chapter pages
    var body = document.body;
    if (body.dataset.bookId && body.dataset.chapterUrl) {
      try {
        localStorage.setItem("patristic-last-read", JSON.stringify({
          bookId: body.dataset.bookId,
          bookTitle: body.dataset.bookTitle,
          chapterTitle: body.dataset.chapterTitle,
          url: body.dataset.chapterUrl,
          ts: Date.now()
        }));
      } catch (e) {}
    }

    // 4. Restore reading progress banner on homepage
    var resumeBanner = document.getElementById("home-resume-banner");
    if (resumeBanner) {
      try {
        var last = JSON.parse(localStorage.getItem("patristic-last-read") || "null");
        if (last && last.url) {
          document.getElementById("resume-book-title").textContent = last.bookTitle || "";
          document.getElementById("resume-chap-title").textContent = last.chapterTitle || "";
          document.getElementById("resume-chap-link").setAttribute("href", last.url);
          resumeBanner.classList.remove("hidden");
        }
      } catch (e) {}
    }

    // 5. Daily Quotes widget + full list page
    var dqText = document.getElementById("dq-text");
    var dqMeta = document.getElementById("dq-meta");
    var dqNext = document.getElementById("dq-next-btn");
    var quotesListEl = document.getElementById("quotes-list");
    if (dqText || quotesListEl) {
      fetch(withBase("/data/daily_quotes.json"))
        .then(function (r) { return r.json(); })
        .then(function (data) {
          var quotes = (data && data.quotes) || [];
          if (!quotes.length) return;
          var idx = Math.floor((Date.now() / 86400000) % quotes.length);

          function renderSpotlight(i) {
            if (!dqText) return;
            var q = quotes[i];
            dqText.textContent = "「" + q.quote + "」";
            dqMeta.innerHTML = "";
            var label = document.createTextNode(q.author + (q.work ? " · " + q.work : ""));
            dqMeta.appendChild(label);
            if (q.url) {
              dqMeta.appendChild(document.createTextNode("　"));
              var a = document.createElement("a");
              a.href = withBase(q.url);
              a.textContent = "閱讀出處 →";
              dqMeta.appendChild(a);
            }
          }
          renderSpotlight(idx);
          if (dqNext) {
            dqNext.addEventListener("click", function () {
              idx = (idx + 1 + Math.floor(Math.random() * 7)) % quotes.length;
              renderSpotlight(idx);
            });
          }

          if (quotesListEl) {
            var qSearch = document.getElementById("quotes-search-input");
            var qAuthor = document.getElementById("quotes-author-select");
            var qCount = document.getElementById("quotes-visible-count");
            var authors = Array.from(new Set(quotes.map(function (q) { return q.author; }).filter(Boolean))).sort();
            authors.forEach(function (au) {
              var opt = document.createElement("option");
              opt.value = au;
              opt.textContent = au;
              qAuthor.appendChild(opt);
            });

            function renderAll() {
              var kw = (qSearch.value || "").trim().toLowerCase();
              var au = qAuthor.value;
              var filtered = quotes.filter(function (q) {
                if (au !== "all" && q.author !== au) return false;
                if (!kw) return true;
                return (q.quote + " " + q.author + " " + q.work).toLowerCase().indexOf(kw) !== -1;
              });
              qCount.textContent = String(filtered.length);
              quotesListEl.innerHTML = "";
              filtered.slice(0, 200).forEach(function (q) {
                var card = document.createElement("div");
                card.className = "quote-item-card";
                var p = document.createElement("p");
                p.className = "quote-item-text";
                p.textContent = "「" + q.quote + "」";
                var m = document.createElement("div");
                m.className = "quote-item-meta";
                m.appendChild(document.createTextNode(q.author + (q.work ? " · " + q.work : "")));
                if (q.url) {
                  m.appendChild(document.createTextNode("　"));
                  var a = document.createElement("a");
                  a.href = withBase(q.url);
                  a.textContent = "閱讀出處 →";
                  m.appendChild(a);
                }
                card.appendChild(p);
                card.appendChild(m);
                quotesListEl.appendChild(card);
              });
              if (filtered.length > 200) {
                var hint = document.createElement("p");
                hint.className = "book-meta-line";
                hint.textContent = "（為保持流暢先顯示前 200 則，可輸入關鍵字或選擇作者縮小範圍。）";
                quotesListEl.appendChild(hint);
              }
            }
            qSearch.addEventListener("input", renderAll);
            qAuthor.addEventListener("change", renderAll);
            renderAll();
          }
        })
        .catch(function () {
          if (dqText) dqText.textContent = "暫時無法載入每日教言。";
        });
    }

    // 6. Catalog interactive table filter
    var catBody = document.getElementById("catalog-tbody");
    if (catBody) {
      var catInput = document.getElementById("catalog-filter-input");
      var catCount = document.getElementById("catalog-visible-count");
      var activePeriod = "all";
      var activeLang = "all";

      function applyCatalogFilter() {
        var kw = (catInput.value || "").trim().toLowerCase();
        var visible = 0;
        catBody.querySelectorAll("tr").forEach(function (tr) {
          var ok = true;
          if (activePeriod !== "all" && tr.dataset.period !== activePeriod) ok = false;
          if (activeLang !== "all" && tr.dataset.lang !== activeLang) ok = false;
          if (kw && (tr.dataset.search || "").toLowerCase().indexOf(kw) === -1) ok = false;
          tr.style.display = ok ? "" : "none";
          if (ok) visible++;
        });
        catCount.textContent = String(visible);
      }

      catInput.addEventListener("input", applyCatalogFilter);
      document.querySelectorAll("#catalog-period-pills .pill").forEach(function (btn) {
        btn.addEventListener("click", function () {
          document.querySelectorAll("#catalog-period-pills .pill").forEach(function (b) { b.classList.remove("active"); });
          btn.classList.add("active");
          activePeriod = btn.dataset.period;
          applyCatalogFilter();
        });
      });
      document.querySelectorAll("#catalog-lang-pills .pill").forEach(function (btn) {
        btn.addEventListener("click", function () {
          document.querySelectorAll("#catalog-lang-pills .pill").forEach(function (b) { b.classList.remove("active"); });
          btn.classList.add("active");
          activeLang = btn.dataset.lang;
          applyCatalogFilter();
        });
      });
    }
  });
})();
