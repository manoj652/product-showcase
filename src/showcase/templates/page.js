// Everything on the page works without this script. It adds presenting, the current step, and full printing.
(() => {
  const slides = [...document.querySelectorAll("[data-slide]")];
  const start = document.querySelector("[data-present]");
  if (!start) return;

  const controls = document.querySelector(".controls");
  const [back, next, close] = ["back", "next", "close"].map((name) => controls.querySelector(`[data-${name}]`));
  const place = controls.querySelector("p");
  const page = document.documentElement;
  let at = -1;

  const show = (index) => {
    at = Math.max(0, Math.min(index, slides.length - 1));
    page.classList.add("presenting");
    controls.hidden = false;
    slides.forEach((slide, n) => slide.classList.toggle("now", n === at));
    place.textContent = `${at + 1} of ${slides.length}`;
    back.disabled = at === 0;
    next.disabled = at === slides.length - 1;
    window.scrollTo(0, 0);
    slides[at].querySelector("[tabindex='-1']").focus({ preventScroll: true });
  };
  const stop = () => {
    const slide = slides[at];
    at = -1;
    page.classList.remove("presenting");
    controls.hidden = true;
    slide.classList.remove("now");
    slide.scrollIntoView({ behavior: "instant" });
  };

  start.hidden = false;
  start.addEventListener("click", () => show(0));
  back.addEventListener("click", () => show(at - 1));
  next.addEventListener("click", () => show(at + 1));
  close.addEventListener("click", stop);

  // Page Up and Page Down are what a presenter's clicker sends.
  document.addEventListener("keydown", (event) => {
    if (at < 0 || event.altKey || event.ctrlKey || event.metaKey) return;
    const inPrintout = event.target.closest?.("pre");
    if (event.key === "Escape") stop();
    else if (event.key === "PageDown" || (event.key === "ArrowRight" && !inPrintout)) show(at + 1);
    else if (event.key === "PageUp" || (event.key === "ArrowLeft" && !inPrintout)) show(at - 1);
    else return;
    event.preventDefault();
  });

  // A number links to the line it was printed on, which may be folded away or on another slide.
  const unfold = (line) => {
    const folds = [];
    for (let fold = line.closest("details"); fold; fold = fold.parentElement.closest("details")) folds.push(fold);
    const hidden = folds.some((fold) => !fold.open);
    folds.forEach((fold) => (fold.open = true));
    return hidden;
  };
  document.addEventListener("click", (event) => {
    const link = event.target.closest?.(".fact");
    if (!link) return;
    const line = document.getElementById(link.hash.slice(1));
    unfold(line);
    if (at >= 0) show(slides.indexOf(line.closest("[data-slide]")));
  });
  const linked = document.getElementById(location.hash.slice(1));
  if (linked && unfold(linked)) linked.scrollIntoView();

  const links = new Map([...document.querySelectorAll(".walk nav a")].map((link) => [link.hash.slice(1), link]));
  const seen = new IntersectionObserver(
    (entries) => {
      for (const { isIntersecting, target } of entries) {
        if (isIntersecting) links.forEach((link, id) => link.setAttribute("aria-current", id === target.id));
      }
    },
    { rootMargin: "-20% 0px -75% 0px" },
  );
  slides.filter((slide) => links.has(slide.id)).forEach((slide) => seen.observe(slide));

  window.addEventListener("beforeprint", () => {
    document.querySelectorAll("details").forEach((details) => (details.open = true));
  });
})();
