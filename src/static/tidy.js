// Folds the roadmap lists on phones so the page stays short. Everything stays in the HTML.
(() => {
  const road = document.getElementById("roadmap");
  if (!road) return;
  const live = road.querySelectorAll(".road-col:not(.next) li");
  const groups = road.querySelectorAll(".road-col.next .road-g");
  let hidden = 0;
  live.forEach((li, i) => { if (i >= 4) { li.classList.add("fold"); hidden++; } });
  groups.forEach((g, i) => { if (i >= 1) { g.classList.add("fold"); hidden += g.querySelectorAll("li").length; } });
  if (!hidden) return;
  road.classList.add("folded");
  const btn = document.createElement("button");
  btn.type = "button"; btn.className = "road-more";
  btn.textContent = `Show the full roadmap (${hidden} more)`;
  btn.setAttribute("aria-expanded", "false");
  btn.addEventListener("click", () => { road.classList.remove("folded"); btn.setAttribute("aria-expanded", "true"); });
  road.querySelector(".road-cols").after(btn);
})();

// Ask Si Dev: a placeholder that fits on one line on phones
(() => {
  const t = document.getElementById("chatText"); if (!t) return;
  const full = t.placeholder;
  const fit = () => { t.placeholder = innerWidth <= 640 ? "Ask Si Dev anything" : full; };
  fit(); addEventListener("resize", fit, { passive: true });
})();

// Pause looping animations in sections that are off screen, so phones stay smooth
(() => {
  if (!("IntersectionObserver" in window)) return;
  const io = new IntersectionObserver((es) => es.forEach((e) => e.target.classList.toggle("zz", !e.isIntersecting)), { rootMargin: "120px 0px" });
  const watch = () => document.querySelectorAll("main > section, footer").forEach((s) => { if (!s.dataset.zz) { s.dataset.zz = "1"; io.observe(s); } });
  watch();
  new MutationObserver(watch).observe(document.querySelector("main") || document.body, { childList: true });
})();
