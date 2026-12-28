// A copy button on each block you can run or paste. Output has none. The page works the same without it.
document.querySelectorAll("main pre:not(.output)").forEach((pre) => {
  if (!navigator.clipboard) return;
  const b = document.createElement("button");
  b.type = "button"; b.className = "copy"; b.textContent = "Copy";
  b.setAttribute("aria-live", "polite");
  const say = (text, wait) => { b.textContent = text; setTimeout(() => { b.textContent = "Copy"; }, wait); };
  b.onclick = () => navigator.clipboard.writeText(pre.innerText).then(() => say("Copied", 1500), () => {
    getSelection().selectAllChildren(pre);                     // the browser said no, so it's selected for you to copy
    say("Selected, now press " + (/Mac|iPhone|iPad/.test(navigator.platform) ? "\u2318C" : "Ctrl+C"), 6000);
  });
  const box = document.createElement("div");
  box.className = "copybox"; pre.before(box); box.append(pre, b);
});

// The sidebar opens at the page you are on.
const side = document.querySelector(".side"), here = side && side.querySelector("[aria-current]");
if (here) side.scrollTop = here.offsetTop - side.clientHeight / 2;
// The example dashboard is as tall as its content.
document.querySelectorAll("iframe.live").forEach((f) => {
  const fit = () => { const d = f.contentDocument; if (d && d.body) f.style.height = d.body.scrollHeight + 40 + "px"; };
  const watch = () => { fit(); if (f.contentDocument && f.contentDocument.body) new ResizeObserver(fit).observe(f.contentDocument.body); };
  f.addEventListener("load", watch); addEventListener("resize", fit); watch();
});
// "On this page" marks the section you are reading.
const toc = [...document.querySelectorAll(".toc a")], heads = toc.map((a) => document.getElementById(decodeURIComponent(a.hash.slice(1))));
const mark = () => {
  let at = 0; heads.forEach((h, i) => { if (h && h.getBoundingClientRect().top < 140) at = i; });
  toc.forEach((a, i) => i === at ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current"));
};
if (toc.length) { addEventListener("scroll", mark, { passive: true }); mark(); }
