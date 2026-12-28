"use strict";

/* Реестр операций. Поиск, фильтр, сортировка и страницы работают в браузере,
   анализ при этом не запускается заново. Оценки приходят готовыми из Python. */

const $ = (selector) => document.querySelector(selector);
const registry = $("#registry");
const body = $("#rows");
const detail = $("#detail");
const workspace = $("#workspace");
const search = $("#search");
const sizeSelect = $("#page-size");

const LEVELS = [
  { name: "высокий", title: "Высокий", css: "high" },
  { name: "средний", title: "Средний", css: "medium" },
  { name: "низкий", title: "Низкий", css: "low" },
];
const LEVEL_CSS = Object.fromEntries(LEVELS.map((level) => [level.name, level.css]));
const SIZES = [12, 50, 100];
const ALL = "all";
const narrow = window.matchMedia("(max-width: 1040px)");

const firstView = () => ({
  query: "", level: ALL, sort: "score", direction: -1, page: 1, size: SIZES[0], selected: null,
});
let view = firstView();
let rows = [];
let dataset = null;
let isOpen = false; // на узком экране сведения открываются поверх таблицы
let lastHeight = 0;
let clicks = 0;
let searchTimer;

function send(type, fields = {}) {
  window.parent.postMessage({ isStreamlitMessage: true, type, ...fields }, "*");
}

function fitHeight() {
  const height = Math.ceil(registry.getBoundingClientRect().height);
  if (height !== lastHeight) {
    lastHeight = height;
    send("streamlit:setFrameHeight", { height });
  }
}
new ResizeObserver(fitHeight).observe(registry);

/* Весь текст из файла попадает на страницу через textContent, не как разметка. */
function el(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = String(text);
  return element;
}

function button(className, text, onClick) {
  const element = el("button", className, text);
  element.type = "button";
  element.addEventListener("click", onClick);
  return element;
}

const number = (value) => value.toLocaleString("ru-RU");

/* Вид таблицы помнит вкладка браузера: после графа всё остаётся как было. */
const storageKey = () => "trace-registry:" + dataset;
function save() {
  try { sessionStorage.setItem(storageKey(), JSON.stringify(view)); } catch (_) { /* память недоступна */ }
}
function restore() {
  const fresh = firstView();
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey())) || {};
    if (typeof saved.query === "string") fresh.query = saved.query;
    if (saved.level === ALL || saved.level in LEVEL_CSS) fresh.level = saved.level;
    if (["score", "order", "amount"].includes(saved.sort)) fresh.sort = saved.sort;
    if ([1, -1].includes(saved.direction)) fresh.direction = saved.direction;
    if (SIZES.includes(saved.size)) fresh.size = saved.size;
    if (Number.isInteger(saved.page) && saved.page > 0) fresh.page = saved.page;
    if (typeof saved.selected === "string") fresh.selected = saved.selected;
  } catch (_) { /* начинаем с обычного вида */ }
  return fresh;
}

function matching() {
  const query = view.query.trim().toLowerCase();
  return rows.filter((row) => !query
    || [row.id, row.sender, row.receiver].some((text) => text.toLowerCase().includes(query)));
}

/* При равных значениях остаётся порядок анализа: сначала самое рискованное. */
function shown(found) {
  return found
    .filter((row) => view.level === ALL || row.level === view.level)
    .sort((a, b) => (a[view.sort] - b[view.sort]) * view.direction);
}

function showLevels(found) {
  const counts = Object.fromEntries(LEVELS.map((level) => [level.name, 0]));
  for (const row of found) counts[row.level] += 1;
  const choices = [{ name: ALL, title: "Все", css: "" }, ...LEVELS];
  $("#levels").replaceChildren(...choices.map((level) => {
    const choice = button(level.css, "", () => {
      view.level = level.name;
      changeView();
      $("#levels [aria-pressed=true]").focus();
    });
    choice.setAttribute("aria-pressed", String(view.level === level.name));
    choice.append(el("span", "", level.title),
      el("b", "", number(level.name === ALL ? found.length : counts[level.name])));
    return choice;
  }));
  $("#shares").replaceChildren(...LEVELS.filter((level) => counts[level.name]).map((level) => {
    const share = el("span", level.css);
    share.style.flexGrow = counts[level.name];
    share.classList.toggle("faded", view.level !== ALL && view.level !== level.name);
    return share;
  }));
}

function scoreCell(row) {
  const cell = el("td", "score " + LEVEL_CSS[row.level]);
  const track = el("span", "track");
  const fill = el("span");
  fill.style.width = row.score + "%";
  track.append(fill);
  cell.append(el("b", "", row.score), track);
  return cell;
}

function tableRow(row) {
  const line = el("tr");
  line.tabIndex = row.id === view.selected ? 0 : -1;
  line.dataset.id = row.id;
  line.setAttribute("aria-selected", String(row.id === view.selected));
  line.append(scoreCell(row));
  for (const [text, css] of [[row.id, ""], [row.time, ""], [row.sender, ""], [row.receiver, ""], [row.money, "number"]]) {
    const cell = el("td", css);
    const value = el("span", "", text);
    value.title = text;
    cell.append(value);
    line.append(cell);
  }
  line.addEventListener("click", () => { select(row.id); openDetail(); });
  return line;
}

function render() {
  const found = matching();
  const list = shown(found);
  const pages = Math.max(1, Math.ceil(list.length / view.size));
  view.page = Math.min(Math.max(1, view.page), pages);
  const start = (view.page - 1) * view.size;
  const page = list.slice(start, start + view.size);
  if (!page.some((row) => row.id === view.selected)) view.selected = page.length ? page[0].id : null;

  search.value = view.query;
  sizeSelect.value = String(view.size);
  showLevels(found);
  body.replaceChildren(...page.map(tableRow));
  for (const head of document.querySelectorAll("th[data-sort]")) {
    const active = head.dataset.sort === view.sort;
    head.querySelector("span").textContent = active ? (view.direction === -1 ? "↓" : "↑") : "";
    if (active) head.setAttribute("aria-sort", view.direction === -1 ? "descending" : "ascending");
    else head.removeAttribute("aria-sort");
  }
  $("#empty").hidden = list.length > 0;
  $("#range").textContent = list.length
    ? number(start + 1) + "–" + number(start + page.length) + " из " + number(list.length)
    : "0 операций";
  $("#page-label").textContent = view.page + " из " + pages;
  $("#prev").disabled = view.page === 1;
  $("#next").disabled = view.page === pages;
  showDetail();
  save();
}

function changeView() {
  view.page = 1;
  view.selected = null;
  isOpen = false;
  $("#table-scroll").scrollTop = 0;
  render();
}

function select(id) {
  view.selected = id;
  for (const line of body.children) {
    line.setAttribute("aria-selected", String(line.dataset.id === id));
    line.tabIndex = line.dataset.id === id ? 0 : -1;
  }
  showDetail();
  save();
}

function openDetail() {
  if (!narrow.matches) return;
  isOpen = true;
  showDetail();
  detail.querySelector(".close").focus();
}

function closeDetail() {
  isOpen = false;
  showDetail();
  body.querySelector("[aria-selected=true]")?.focus();
}

function openGraph(row, account) {
  clicks += 1;
  send("streamlit:setComponentValue", {
    dataType: "json",
    value: { dataset, transaction: row.id, account, click: Date.now() + "-" + clicks },
  });
}

function showDetail() {
  const row = rows.find((item) => item.id === view.selected);
  workspace.classList.toggle("open", isOpen && Boolean(row));
  detail.replaceChildren();
  if (!row) return;

  const head = el("div", "detail-head");
  head.append(el("h2", "", row.id), button("close", "Закрыть", closeDetail));
  const score = el("p", "detail-score " + LEVEL_CSS[row.level]);
  score.append(el("b", "", row.score), el("span", "", row.level + " риск"));
  const reasons = el("ul", "reasons");
  reasons.append(...row.reasons.map((reason) => el("li", "", reason)));
  detail.append(head, score, reasons);

  const facts = el("dl", "facts");
  for (const [name, value] of [
    ["Сумма", row.money], ["Время", row.time], ["Отправитель", row.sender], ["Получатель", row.receiver],
    ["Канал", row.channel], ["Город", row.city], ["Счёту отправителя", row.age],
  ]) {
    facts.append(el("dt", "", name), el("dd", "", value));
  }
  detail.append(facts);

  const graphs = el("div", "graphs");
  for (const account of new Set([row.sender, row.receiver])) {
    graphs.append(button("", "Граф " + account, () => openGraph(row, account)));
  }
  detail.append(graphs);
}

search.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { view.query = search.value; changeView(); }, 150);
});
for (const head of document.querySelectorAll("th[data-sort]")) {
  head.querySelector("button").addEventListener("click", () => {
    view.direction = view.sort === head.dataset.sort ? -view.direction : -1;
    view.sort = head.dataset.sort;
    changeView();
  });
}
sizeSelect.addEventListener("change", () => { view.size = Number(sizeSelect.value); changeView(); });
$("#prev").addEventListener("click", () => { view.page -= 1; render(); });
$("#next").addEventListener("click", () => { view.page += 1; render(); });
$("#reset").addEventListener("click", () => {
  view.query = "";
  view.level = ALL;
  changeView();
  search.focus();
});
$("#scrim").addEventListener("click", closeDetail);

/* Стрелки вверх и вниз ходят по строкам, Enter открывает сведения. */
body.addEventListener("keydown", (event) => {
  const line = event.target.closest("tr");
  const next = { ArrowDown: line?.nextElementSibling, ArrowUp: line?.previousElementSibling }[event.key];
  if (next) {
    event.preventDefault();
    select(next.dataset.id);
    next.focus();
  } else if (line && event.key === "Enter") {
    openDetail();
  }
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && isOpen) closeDetail();
});

window.addEventListener("message", (event) => {
  if (event.source !== window.parent || event.data?.type !== "streamlit:render") return;
  const args = event.data.args;
  rows = args.rows;
  if (dataset !== args.dataset) {
    dataset = args.dataset;
    view = restore();
  }
  render();
});
send("streamlit:componentReady", { apiVersion: 1 });
