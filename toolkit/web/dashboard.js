// The dashboard's own controls: tiles that change the chart, the two switches and the theme button.
const pick = (metric) => {
  document.querySelectorAll(".tile").forEach((tile) => tile.setAttribute("aria-pressed", tile.dataset.metric === metric));
  document.querySelectorAll(".hero").forEach((chart) => chart.classList.toggle("on", chart.dataset.metric === metric));
};

document.querySelectorAll(".tile").forEach((tile) => {
  tile.addEventListener("click", () => pick(tile.dataset.metric));
  tile.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    pick(tile.dataset.metric);
  });
});

document.querySelectorAll("[data-toggle]").forEach((box) => {
  box.addEventListener("change", () => document.body.classList.toggle("no-" + box.dataset.toggle, !box.checked));
});

const themeButton = document.querySelector("button.theme");
if (themeButton) {
  themeButton.addEventListener("click", () => {
    const page = document.documentElement;
    const dark = page.dataset.theme ? page.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    page.dataset.theme = dark ? "light" : "dark";
  });
}
