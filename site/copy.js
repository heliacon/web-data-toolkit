// A copy button on each block you can run or paste. Output has none. The page works the same without it.
document.querySelectorAll("main pre:not(.output)").forEach((pre) => {
  if (!navigator.clipboard) return;
  const b = document.createElement("button");
  b.type = "button"; b.className = "copy"; b.textContent = "Copy";
  b.onclick = () => navigator.clipboard.writeText(pre.innerText).then(() => {
    b.textContent = "Copied"; setTimeout(() => { b.textContent = "Copy"; }, 1500);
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
  f.addEventListener("load", fit); addEventListener("resize", fit); fit();
});
// "On this page" marks the section you are reading.
const toc = [...document.querySelectorAll(".toc a")], heads = toc.map((a) => document.getElementById(decodeURIComponent(a.hash.slice(1))));
const mark = () => {
  let at = 0; heads.forEach((h, i) => { if (h && h.getBoundingClientRect().top < 140) at = i; });
  toc.forEach((a, i) => i === at ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current"));
};
if (toc.length) { addEventListener("scroll", mark, { passive: true }); mark(); }
