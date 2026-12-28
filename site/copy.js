// A copy button on each block you can run or paste. Output has none. The page works the same without it.
document.querySelectorAll("main pre:not(.output)").forEach((pre) => {
  if (!navigator.clipboard) return;
  const button = document.createElement("button");
  button.type = "button";
  button.className = "copy";
  button.textContent = "Copy";
  button.setAttribute("aria-live", "polite");

  const say = (text, wait) => {
    button.textContent = text;
    setTimeout(() => { button.textContent = "Copy"; }, wait);
  };
  const refused = () => {
    getSelection().selectAllChildren(pre);                     // the browser said no, so it's selected for you to copy
    say("Selected, now press " + (/Mac|iPhone|iPad/.test(navigator.platform) ? "\u2318C" : "Ctrl+C"), 6000);
  };
  button.onclick = () => navigator.clipboard.writeText(pre.innerText).then(() => say("Copied", 1500), refused);

  const box = document.createElement("div");
  box.className = "copybox";
  pre.before(box);
  box.append(pre, button);
});

// The sidebar opens at the page you are on.
const side = document.querySelector(".side");
const here = side && side.querySelector("[aria-current]");
if (here) side.scrollTop = here.offsetTop - side.clientHeight / 2;

// The example dashboard is as tall as its content.
document.querySelectorAll("iframe.live").forEach((frame) => {
  const body = () => frame.contentDocument && frame.contentDocument.body;
  const fit = () => { if (body()) frame.style.height = body().scrollHeight + 40 + "px"; };
  const watch = () => {
    fit();
    if (body()) new ResizeObserver(fit).observe(body());
  };
  frame.addEventListener("load", watch);
  addEventListener("resize", fit);
  watch();
});

// "On this page" marks the section you are reading.
const contents = [...document.querySelectorAll(".toc a")];
const heads = contents.map((link) => document.getElementById(decodeURIComponent(link.hash.slice(1))));
const mark = () => {
  let reading = 0;
  heads.forEach((head, i) => { if (head && head.getBoundingClientRect().top < 140) reading = i; });
  contents.forEach((link, i) => {
    if (i === reading) link.setAttribute("aria-current", "true");
    else link.removeAttribute("aria-current");
  });
};
if (contents.length) {
  addEventListener("scroll", mark, { passive: true });
  mark();
}
