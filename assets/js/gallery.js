/* ===========================================================================
   Verdensteatret — minimal gallery lightbox (vanilla JS, no dependencies)
   Progressive enhancement: gallery <a> links still work with JS disabled.
   =========================================================================== */
(function () {
  "use strict";

  var box = document.getElementById("vt-lightbox");
  if (!box) return;

  var img = box.querySelector(".vt-lb-img");
  var cap = box.querySelector(".vt-lb-caption");
  var btnClose = box.querySelector(".vt-lb-close");
  var btnPrev = box.querySelector(".vt-lb-prev");
  var btnNext = box.querySelector(".vt-lb-next");

  var items = [];   // [{href, title, desc}]
  var index = -1;

  function isGalleryLink(el) {
    return el && el.tagName === "A" &&
      (el.closest(".vt-grid") || el.closest(".vt-stacked"));
  }

  function collect(anchor) {
    var container = anchor.closest(".vt-grid") || anchor.closest(".vt-stacked");
    if (!container) { items = []; return; }
    var links = Array.prototype.slice.call(container.querySelectorAll("a"))
      .filter(function (a) { return a.getAttribute("href"); });
    items = links.map(function (a) {
      return {
        href: a.getAttribute("href"),
        title: a.getAttribute("data-title") || "",
        desc: a.getAttribute("data-desc") || "",
      };
    });
    index = links.indexOf(anchor);
  }

  function render() {
    if (index < 0 || index >= items.length) return;
    var it = items[index];
    img.src = it.href;
    var text = [it.title, it.desc].filter(Boolean).join(" — ");
    cap.textContent = text;
    var multi = items.length > 1;
    btnPrev.style.display = multi ? "" : "none";
    btnNext.style.display = multi ? "" : "none";
  }

  function open(anchor) {
    collect(anchor);
    if (!items.length) return;
    render();
    box.classList.add("open");
    box.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
  }

  function close() {
    box.classList.remove("open");
    box.setAttribute("aria-hidden", "true");
    img.src = "";
    document.body.style.overflow = "";
    index = -1;
    items = [];
  }

  function step(delta) {
    if (!items.length) return;
    index = (index + delta + items.length) % items.length;
    render();
  }

  // Delegated click handling
  document.addEventListener("click", function (e) {
    var a = e.target && e.target.closest ? e.target.closest("a") : null;
    if (isGalleryLink(a)) {
      e.preventDefault();
      open(a);
      return;
    }
    if (box.classList.contains("open") && e.target === box) {
      close(); // click on backdrop
    }
  });

  btnClose.addEventListener("click", close);
  btnPrev.addEventListener("click", function (e) { e.stopPropagation(); step(-1); });
  btnNext.addEventListener("click", function (e) { e.stopPropagation(); step(1); });

  document.addEventListener("keydown", function (e) {
    if (!box.classList.contains("open")) return;
    if (e.key === "Escape") close();
    else if (e.key === "ArrowLeft") step(-1);
    else if (e.key === "ArrowRight") step(1);
  });
})();
