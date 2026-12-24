// A copy button on each code block. The page works the same without it.
document.querySelectorAll("main pre").forEach((pre) => {
  if (!navigator.clipboard) return;
  const b = document.createElement("button");
  b.type = "button"; b.className = "copy"; b.textContent = "Copy";
  b.onclick = () => navigator.clipboard.writeText(pre.innerText).then(() => {
    b.textContent = "Copied"; setTimeout(() => { b.textContent = "Copy"; }, 1500);
  });
  const box = document.createElement("div");
  box.className = "copybox"; pre.before(box); box.append(pre, b);
});
