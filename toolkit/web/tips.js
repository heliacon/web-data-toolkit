// Tooltips and the line that follows the pointer on a daily chart. The dashboard and the HTML report share this.
const tip = document.querySelector(".tip");

const show = (event, text) => {
  tip.textContent = text;
  tip.style.display = "block";
  tip.style.left = Math.min(event.clientX + 12, innerWidth - 280) + "px";
  tip.style.top = event.clientY + 12 + "px";
};

const hide = () => { tip.style.display = "none"; };

document.querySelectorAll("[data-tip]").forEach((mark) => {
  mark.addEventListener("mousemove", (event) => show(event, mark.dataset.tip));
  mark.addEventListener("mouseleave", hide);
});

document.querySelectorAll("svg[data-series]").forEach((svg) => {
  const { left, step, rows } = JSON.parse(svg.dataset.series);
  const line = svg.querySelector(".cross");

  svg.addEventListener("mousemove", (event) => {
    if (event.target.dataset.tip) return;                      // a mark with its own tooltip keeps it
    const box = svg.getBoundingClientRect();
    const x = (event.clientX - box.left) * svg.viewBox.baseVal.width / box.width;
    const day = Math.max(0, Math.min(rows.length - 1, Math.round((x - left) / step)));
    line.setAttribute("x1", left + day * step);
    line.setAttribute("x2", left + day * step);
    line.style.display = "";
    show(event, rows[day]);
  });
  svg.addEventListener("mouseleave", () => {
    line.style.display = "none";
    hide();
  });
});
