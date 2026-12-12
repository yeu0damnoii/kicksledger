// Dashboard: three charts and a strip of figures, all read from the database views
// through /dashboard/*. Chart.js and chart-theme.js are loaded as classic scripts
// before this module, so Chart, applyChartTheme, valueScale... are globals.

import "./session.js";
import { api } from "./api.js";
import { money, shortDate, todayIso } from "./format.js";

const $ = (selector) => document.querySelector(selector);
const charts = {};
let months = 12;

const PERIOD_TEXT = { 3: "3 tháng", 12: "12 tháng", 0: "toàn bộ thời gian" };
const AGE_LABELS = { "0-30": "0–30 ngày", "31-60": "31–60", "61-90": "61–90", "90+": "Trên 90" };


function monthLabel(iso, withYear) {
  const [y, m] = iso.split("-");
  return withYear ? `T${Number(m)}/${y.slice(2)}` : `T${Number(m)}`;
}

function draw(id, config) {
  charts[id]?.destroy();
  charts[id] = new Chart(document.getElementById(id), config);
}

// ---- "Xem bảng": the same numbers as a table, for reading exact values ----

function fillTable(section, headers, rows) {
  const table = document.createElement("table");
  const head = table.createTHead().insertRow();
  headers.forEach(([text, numeric]) => {
    const th = document.createElement("th");
    th.textContent = text;
    if (numeric) th.className = "num";
    head.append(th);
  });
  const body = table.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    row.forEach((value, i) => {
      const td = tr.insertCell();
      td.textContent = value;
      if (headers[i][1]) td.className = "num";
    });
  }
  section.querySelector(".chart-table").replaceChildren(table);
}

function setupToggles() {
  for (const button of document.querySelectorAll("[data-toggle]")) {
    button.addEventListener("click", () => {
      const section = button.closest("section");
      const table = section.querySelector(".chart-table");
      const box = section.querySelector(".chart-box");
      const showTable = table.hidden;
      table.hidden = !showTable;
      box.hidden = showTable;
      button.textContent = showTable ? "Xem biểu đồ" : "Xem bảng";
    });
  }
}

// ---- Figures and headline -------------------------------------------------

function showFigures(monthly, age) {
  const current = monthly[monthly.length - 1];
  const previous = monthly[monthly.length - 2];
  const m = Number(current.month.slice(5, 7));
  const profit = Number(current.profit);
  const revenue = Number(current.revenue);

  $("#fig-month-label").textContent = `Lãi tháng ${m}`;
  $("#fig-profit").textContent = money(profit);
  $("#fig-revenue").textContent = money(revenue);
  $("#fig-margin").textContent = revenue > 0
    ? `${((profit / revenue) * 100).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}%`
    : "—";
  $("#fig-sold").textContent = current.pairs_sold;

  const stale = age[age.length - 1].pairs;
  const staleBox = $("#fig-stale");
  staleBox.textContent = `${stale} đôi`;
  staleBox.className = stale > 0 ? "money-loss" : "";

  let headline = `Tháng ${m} lãi ${money(profit)}`;
  const delta = $("#fig-delta");
  delta.textContent = "";
  if (previous) {
    const pm = Number(previous.month.slice(5, 7));
    const prevProfit = Number(previous.profit);
    if (prevProfit > 0) {
      const pct = Math.round(((profit - prevProfit) / prevProfit) * 100);
      delta.textContent = `${pct >= 0 ? "+" : "−"}${Math.abs(pct)}% so với cả tháng ${pm}`;
      delta.classList.toggle("down", pct < 0);
    }
    headline += profit > prevProfit
      ? `, đã cao hơn cả tháng ${pm}`
      : `, cả tháng ${pm} được ${money(prevProfit)}`;
  }
  $("#headline").textContent = headline;
  $("#as-of").textContent = `Số liệu đến ${shortDate(todayIso())}, đọc từ v_monthly_summary, v_pair_profit và v_inventory_age.`;
}

// ---- Charts ---------------------------------------------------------------

function drawMonthly(monthly) {
  const withYear = new Set(monthly.map((r) => r.month.slice(0, 4))).size > 1;
  const labels = monthly.map((r) => monthLabel(r.month, withYear));
  const values = monthly.map((r) => Number(r.profit));
  const last = values.length - 1;

  const best = values.indexOf(Math.max(...values));
  const losses = values.map((v, i) => (v < 0 ? labels[i] : null)).filter(Boolean);
  let title = `${labels[best].replace("T", "Tháng ")} lãi cao nhất trong ${PERIOD_TEXT[months]}`;
  if (losses.length) title += `, ${losses.length} tháng lỗ`;
  $("#t-month").textContent = title;

  const canvas = $("#ch-month");
  canvas.setAttribute("aria-label", `Lãi theo tháng. ${title}. Tháng này ${money(values[last])}.`);
  draw("ch-month", {
    type: "bar",
    data: { labels, datasets: [{ data: values, backgroundColor: profitColors(values, last) }] },
    options: {
      maintainAspectRatio: false,
      scales: { x: categoryScale(), y: valueScale() },
      plugins: { tooltip: { callbacks: { label: (c) => `Lãi ${money(c.raw)}` } } },
    },
  });

  fillTable(
    $('[data-chart="month"]'),
    [["Tháng", false], ["Đôi bán", true], ["Doanh thu", true], ["Lãi", true]],
    monthly.map((r) => [monthLabel(r.month, true), r.pairs_sold, money(r.revenue), money(r.profit)]),
  );
}

function drawBrands(brands) {
  const labels = brands.map((r) => r.brand);
  const values = brands.map((r) => Number(r.profit));
  if (!brands.length) {
    $("#t-brand").textContent = `Chưa bán đôi nào trong ${PERIOD_TEXT[months]}`;
  } else {
    const losing = labels.filter((_, i) => values[i] < 0);
    $("#t-brand").textContent =
      `${labels[0]} lãi nhiều nhất` + (losing.length ? `, ${losing.join(", ")} đang lỗ` : "");
  }
  $("#ch-brand").setAttribute("aria-label", `Lãi theo hãng trong ${PERIOD_TEXT[months]}. ${$("#t-brand").textContent}.`);
  draw("ch-brand", {
    type: "bar",
    data: { labels, datasets: [{ data: values, backgroundColor: profitColors(values) }] },
    options: {
      indexAxis: "y",
      maintainAspectRatio: false,
      scales: { x: valueScale(), y: categoryScale() },
      plugins: { tooltip: { callbacks: { label: (c) => `Lãi ${money(c.raw)} · ${brands[c.dataIndex].pairs_sold} đôi` } } },
    },
  });
  fillTable(
    $('[data-chart="brand"]'),
    [["Hãng", false], ["Đôi bán", true], ["Lãi", true]],
    brands.map((r) => [r.brand, r.pairs_sold, money(r.profit)]),
  );
}

function drawAge(age) {
  const stale = age[age.length - 1].pairs;
  $("#t-age").textContent = stale
    ? `${stale} đôi nằm kho quá 90 ngày`
    : "Không có đôi nào nằm kho quá 90 ngày";
  $("#ch-age").setAttribute("aria-label", `Số đôi tồn theo nhóm tuổi. ${$("#t-age").textContent}.`);
  draw("ch-age", {
    type: "bar",
    data: {
      labels: age.map((r) => AGE_LABELS[r.bucket]),
      datasets: [{ data: age.map((r) => r.pairs), backgroundColor: ageColors() }],
    },
    options: {
      maintainAspectRatio: false,
      scales: { x: categoryScale(), y: { ...valueScale(), ticks: { precision: 0, color: css("--chart-axis") } } },
      plugins: {
        tooltip: { callbacks: { label: (c) => `${c.raw} đôi · vốn ${money(age[c.dataIndex].cost)}` } },
      },
      // The oldest bucket opens the inventory filtered to those pairs
      onClick: (_event, elements) => {
        if (elements[0]?.index === age.length - 1) location.href = "/?older_than=90";
      },
      onHover: (event, elements) => {
        event.native.target.style.cursor = elements[0]?.index === age.length - 1 ? "pointer" : "default";
      },
    },
  });
  fillTable(
    $('[data-chart="age"]'),
    [["Nhóm tuổi", false], ["Số đôi", true], ["Vốn", true]],
    age.map((r) => [AGE_LABELS[r.bucket], r.pairs, money(r.cost)]),
  );
}

// ---- Loading --------------------------------------------------------------

async function loadPeriod() {
  const [monthly, brands] = await Promise.all([
    api("GET", `/dashboard/monthly?months=${months}`),
    api("GET", `/dashboard/brands?months=${months}`),
  ]);
  drawMonthly(monthly);
  drawBrands(brands);
  return monthly;
}

function showError(error) {
  const box = $("#load-error");
  box.textContent = `Không tải được dữ liệu: ${error.message}. Kiểm tra API và database đang chạy.`;
  box.hidden = false;
}

async function init() {
  if (typeof Chart === "undefined") {
    showError(new Error("không tải được Chart.js (cần mạng để lấy thư viện)"));
    return;
  }
  applyChartTheme();
  setupToggles();

  $("#period").addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    months = Number(button.dataset.months);
    for (const b of $("#period").querySelectorAll("button")) {
      b.setAttribute("aria-pressed", String(b === button));
    }
    loadPeriod().catch(showError);
  });

  try {
    const [monthly, age] = await Promise.all([
      loadPeriod(),
      api("GET", "/dashboard/inventory-age"),
    ]);
    showFigures(monthly, age);
    drawAge(age);
  } catch (error) {
    showError(error);
  }
}

init();
