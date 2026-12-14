(() => {
  "use strict";
  const deck = document.getElementById("deck");
  const slides = Array.from(deck.querySelectorAll(".slide"));
  const chapters = Array.from(deck.querySelectorAll(".chapter"));
  const count = document.getElementById("counter");
  const previous = document.getElementById("previous");
  const next = document.getElementById("next");
  const digits = number => String(number).padStart(2, "0");
  let active = 0;
  function show(number, updateUrl = true) {
    if (!Number.isInteger(number)) return;
    const target = (number % slides.length + slides.length) % slides.length;
    const slide = slides[target];
    const restoreFocus = slides[active].contains(document.activeElement);
    slides[active].hidden = true;
    slide.hidden = false;
    active = target;
    const hue = slide.dataset.hue;
    document.documentElement.style.setProperty("--accent", hue);
    count.firstElementChild.textContent = digits(active + 1);
    count.setAttribute("aria-label", digits(active + 1) + " / " + slides.length + " · " + slide.querySelector("h2").textContent);
    for (const chapter of chapters) {
      if (chapter.dataset.chapter === slide.dataset.chapter) {
        chapter.setAttribute("aria-current", "step");
        if (chapter.parentElement.scrollWidth > chapter.parentElement.clientWidth) {
          chapter.parentElement.scrollLeft = chapter.offsetLeft - 12;
        }
      } else {
        chapter.removeAttribute("aria-current");
      }
    }
    if (updateUrl) {
      try {
        history.replaceState(null, "", "#slide-" + (active + 1));
      } catch (_) {
        // Some file viewers restrict local history. Navigation stays available.
      }
      if (restoreFocus) slide.querySelector("h2").focus({preventScroll:true});
      if (scrollY > 0) window.scrollTo(0, 0);
    }
  }
  function fromHash() {
    const match = /^#slide-(\d{1,4})$/.exec(location.hash);
    const number = match ? Number(match[1]) : 1;
    show(number > 0 && number <= slides.length ? number - 1 : 0, false);
  }
  previous.addEventListener("click", () => show(active - 1));
  next.addEventListener("click", () => show(active + 1));
  window.addEventListener("hashchange", fromHash);
  deck.addEventListener("click", event => {
    const target = event.target.closest("button");
    if (!target) return;
    if (target.hasAttribute("data-go")) show(Number(target.dataset.go));
    if (target.hasAttribute("data-answer")) {
      const choices = target.closest(".choices");
      const correct = target.dataset.answer === "true";
      target.dataset.state = correct ? "yes" : "no";
      choices.querySelector("output").textContent = correct ? deck.dataset.right : deck.dataset.again;
    }
  });
  document.addEventListener("keydown", event => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.defaultPrevented) return;
    const map = { ArrowRight: active + 1, ArrowLeft: active - 1, Home: 0, End: slides.length - 1 };
    if (Object.hasOwn(map, event.key)) {
      event.preventDefault();
      show(map[event.key]);
    }
  });
  let start = null;
  deck.addEventListener("touchstart", e => {
    start = e.touches.length === 1 && !e.target.closest(".chapters") ? e.touches[0] : null;
  }, {passive:true});
  deck.addEventListener("touchcancel", () => { start = null; }, {passive:true});
  deck.addEventListener("touchend", e => {
    if (!start || !e.changedTouches.length) return;
    const dx = e.changedTouches[0].clientX - start.clientX;
    const dy = e.changedTouches[0].clientY - start.clientY;
    start = null;
    if (Math.abs(dx) > 55 && Math.abs(dx) > Math.abs(dy) * 1.7) show(active + (dx > 0 ? -1 : 1));
  }, {passive:true});
  fromHash();
})();