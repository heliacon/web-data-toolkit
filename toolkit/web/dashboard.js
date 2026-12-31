// The dashboard's own controls: the metrics above the chart and the tiles, which both change it, the switches, the theme button and a CSV file for each table.
const choose = (metric) => {
  document.querySelectorAll(".tile").forEach((tile) => {
    tile.classList.toggle("on", tile.dataset.metric === metric);
    tile.querySelector(".pick").setAttribute("aria-pressed", tile.dataset.metric === metric);
  });
  document.querySelectorAll(".metrics button").forEach((button) => button.setAttribute("aria-pressed", button.dataset.metric === metric));
  document.querySelectorAll(".hero").forEach((chart) => chart.classList.toggle("on", chart.dataset.metric === metric));
};

document.querySelectorAll(".tile .pick").forEach((button) => {
  button.addEventListener("click", () => choose(button.closest(".tile").dataset.metric));
});

document.querySelectorAll(".metrics button").forEach((button) => button.addEventListener("click", () => choose(button.dataset.metric)));

document.querySelectorAll("[data-toggle]").forEach((box) => {
  box.addEventListener("change", () => document.body.classList.toggle("no-" + box.dataset.toggle, !box.checked));
});

const themeButton = document.querySelector("[data-theme-button]");
if (themeButton) {
  const root = document.documentElement;
  const isDark = () => (root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches);
  const label = () => { themeButton.textContent = isDark() ? "Switch to light" : "Switch to dark"; };
  themeButton.addEventListener("click", () => {
    root.dataset.theme = isDark() ? "light" : "dark";
    label();
  });
  label();
}

// Dates that somebody types only count when the list says so, so typing one chooses that.
document.querySelectorAll(".controls input[type=date]").forEach((box) => {
  const list = box.form.elements.period;
  if (list) box.addEventListener("change", () => { list.value = "own"; });
});

// A spreadsheet runs a cell that starts with one of these, and anyone can search for anything. Numbers are left alone.
const cellText = (text) => {
  const value = text.trim().replace(/\u2212/g, "-");
  const safe = /^[=+\-@\t]/.test(value) && !/^[+-]?[\d.,]+%?$/.test(value) ? "'" + value : value;
  return '"' + safe.replace(/"/g, '""') + '"';
};

document.querySelectorAll(".panel table").forEach((table) => {
  const title = table.closest(".panel").querySelector("h2");
  const button = document.createElement("button");
  button.className = "csv";
  button.type = "button";
  button.textContent = "CSV";
  button.setAttribute("aria-label", "Download as CSV: " + title.firstChild.textContent);
  button.addEventListener("click", () => {
    const lines = [...table.rows].filter((row) => !row.classList.contains("group")).map((row) =>
      [...row.cells].filter((cell) => !cell.querySelector(".vh, svg")).map((cell) => cellText(cell.dataset.csv ?? cell.textContent)).join(","));
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob(["\ufeff" + lines.join("\r\n")], { type: "text/csv" }));
    link.download = title.firstChild.textContent.toLowerCase().replace(/[^a-z0-9]+/g, "-") + ".csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  });
  title.append(button);
});
