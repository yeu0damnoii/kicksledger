// Inventory page: list, filter and search pairs; add and edit them.
// Selling happens on sell.html.
// Every value from the API is written with textContent, never innerHTML,
// so text such as a pair's source can never run as HTML.

import "./session.js";
import { api } from "./api.js";
import { checkRequired, clearErrors, showErrors } from "./forms.js";
import {
  CONDITION_LABEL, STATUS_LABEL, daysSince, money, shortDate, sizeParts, sizeTag, todayIso,
} from "./format.js";

const PAGE_SIZE = 100;
const SELLABLE = new Set(["in_stock", "listed"]);
const STALE_DAYS = 90; // matches the oldest bucket on the dashboard

const EMPTY_TEXT = {
  "": "Kho chưa có đôi nào. Bấm \"Nhập đôi mới\" để thêm đôi đầu tiên.",
  in_stock: "Không có đôi nào đang nằm trong kho.",
  listed: "Chưa có đôi nào đang đăng bán. Chuyển một đôi từ Trong kho sang Đang đăng.",
  sold: "Chưa bán đôi nào.",
  returned: "Không có đôi nào bị trả lại.",
};

const state = {
  status: "",
  query: "",
  olderThan: null, // days; set from the dashboard link /?older_than=90
  offset: 0,
  pairs: new Map(), // pair_id -> pair, for the rows on screen
  models: [],
  editing: null, // pair being edited, or null when adding
};

const $ = (selector) => document.querySelector(selector);

// ---- Loading and drawing the table ---------------------------------------

async function loadSummary() {
  const { counts, stock_value: stockValue } = await api("GET", "/pairs/summary");
  const total = Object.values(counts).reduce((a, b) => a + b, 0);
  for (const [key, value] of Object.entries({ ...counts, all: total })) {
    $(`[data-count="${key}"]`).textContent = value;
  }
  const owned = counts.in_stock + counts.listed;
  const summary = $("#summary");
  const value = document.createElement("span");
  value.className = "data";
  value.textContent = money(stockValue);
  summary.replaceChildren(`${owned} đôi còn bán được · vốn đang nằm trong kho `, value);
}

async function loadPairs({ append = false } = {}) {
  if (!append) state.offset = 0;
  const params = new URLSearchParams({ limit: PAGE_SIZE, offset: state.offset });
  if (state.status) params.set("status", state.status);
  if (state.query) params.set("q", state.query);
  if (state.olderThan !== null) params.set("older_than", state.olderThan);
  const pairs = await api("GET", `/pairs?${params}`);

  const tbody = $("#pairs");
  if (!append) {
    tbody.replaceChildren();
    state.pairs.clear();
  }
  for (const pair of pairs) {
    state.pairs.set(pair.pair_id, pair);
    tbody.append(pairRow(pair));
  }
  state.offset += pairs.length;

  const empty = $("#empty");
  empty.hidden = state.pairs.size > 0;
  empty.textContent = state.olderThan !== null
    ? `Không có đôi nào nằm kho quá ${state.olderThan} ngày.`
    : state.query
    ? `Không có đôi nào khớp “${state.query}”. Thử tên mẫu ngắn hơn hoặc mã SKU.`
    : EMPTY_TEXT[state.status];
  $("#load-more").hidden = pairs.length < PAGE_SIZE;
}

function cell(content, className) {
  const td = document.createElement("td");
  if (className) td.className = className;
  if (content instanceof Node) td.append(content);
  else td.textContent = content ?? "";
  return td;
}

function pairRow(pair) {
  const tr = document.createElement("tr");
  tr.dataset.id = pair.pair_id;

  const name = document.createElement("div");
  const model = document.createElement("span");
  model.className = "model";
  model.textContent = `${pair.brand} ${pair.model}`;
  const colorway = document.createElement("span");
  colorway.className = "brand-line";
  colorway.textContent = pair.colorway ?? "";
  const sku = document.createElement("span");
  sku.className = "sku";
  sku.textContent = `#${pair.pair_id} · ${pair.sku}`;
  name.append(model, colorway, sku);

  // Days in stock only means something while the pair is still ours to sell
  let age = "—";
  let ageClass = "num data";
  if (SELLABLE.has(pair.status)) {
    const days = daysSince(pair.purchased_at);
    age = `${days} ngày`;
    if (days > STALE_DAYS) ageClass += " money-loss";
  }

  const status = document.createElement("span");
  status.className = `status ${pair.status}`;
  status.textContent = STATUS_LABEL[pair.status];

  const actions = document.createElement("td");
  actions.className = "actions";
  const buttons = document.createElement("div");
  buttons.className = "row-actions";
  actions.append(buttons);
  const edit = document.createElement("button");
  edit.type = "button";
  edit.className = "btn";
  edit.dataset.action = "edit";
  edit.textContent = "Sửa";
  edit.setAttribute("aria-label", `Sửa đôi #${pair.pair_id}`);
  buttons.append(edit);
  if (SELLABLE.has(pair.status)) {
    const sell = document.createElement("a");
    sell.className = "btn";
    sell.href = `/sell.html?pair=${pair.pair_id}`;
    sell.textContent = "Bán";
    sell.setAttribute("aria-label", `Bán đôi #${pair.pair_id}`);
    buttons.append(sell);
  }

  tr.append(
    cell(name),
    cell(sizeTag(pair.size)),
    cell(CONDITION_LABEL[pair.condition] ?? pair.condition),
    cell(money(pair.purchase_price), "num"),
    cell(shortDate(pair.purchased_at), "num"),
    cell(age, ageClass),
    cell(status),
    actions,
  );
  return tr;
}

async function refresh(highlightId) {
  await Promise.all([loadSummary(), loadPairs()]);
  if (highlightId) {
    const row = document.querySelector(`tr[data-id="${highlightId}"]`);
    row?.classList.add("flash");
    row?.scrollIntoView({ block: "nearest" });
  }
}

function notify(text) {
  const notice = $("#notice");
  notice.textContent = text;
  notice.hidden = !text;
}

// ---- Form helpers --------------------------------------------------------

// Empty inputs become null; numbers stay strings so prices keep their cents exactly
function formValues(form, names) {
  const values = {};
  for (const name of names) {
    const input = form.elements[name];
    if (input.disabled) continue;
    const value = input.value.trim();
    values[name] = value === "" ? null : value;
  }
  return values;
}

// ---- Add and edit --------------------------------------------------------

const PAIR_FIELDS = ["model_id", "size", "condition", "purchase_price", "purchased_at", "source", "status"];

function fillModelSelect() {
  const select = $("#f-model");
  select.replaceChildren();
  let group = null;
  for (const model of state.models) {
    if (group?.label !== model.brand) {
      group = document.createElement("optgroup");
      group.label = model.brand;
      select.append(group);
    }
    const option = document.createElement("option");
    option.value = model.model_id;
    option.textContent = `${model.name} · ${model.colorway ?? ""} (${model.sku})`;
    group.append(option);
  }
}

function updateSizeHint() {
  const value = $("#f-size").value;
  const { eu, cm } = sizeParts(value);
  $("#f-size-tag").textContent = value ? `EU ${eu} · CM ${cm}` : "";
}

function openPairDialog(pair = null) {
  state.editing = pair;
  const form = $("#pair-form");
  form.reset();
  clearErrors(form);

  $("#pair-dialog-title").textContent = pair ? `Sửa đôi #${pair.pair_id}` : "Nhập đôi mới";
  $("#pair-submit").textContent = pair ? "Lưu thay đổi" : "Lưu đôi giày";

  const model = form.elements.model_id;
  const status = form.elements.status;
  status.querySelector('option[value="sold"]')?.remove();
  // The model of an existing pair never changes; a new pair cannot start as returned
  model.disabled = Boolean(pair);
  status.querySelector('[value="returned"]').hidden = !pair;
  status.disabled = pair?.status === "sold";
  $("#f-status-hint").textContent = status.disabled ? "Đôi đã bán, không đổi trạng thái được." : "";

  if (pair) {
    for (const name of PAIR_FIELDS) {
      if (name === "status" && pair.status === "sold") {
        const sold = new Option(STATUS_LABEL.sold, "sold", true, true);
        status.append(sold);
        continue;
      }
      form.elements[name].value = pair[name] ?? "";
    }
    form.elements.size.value = Number(pair.size);
  } else {
    form.elements.purchased_at.value = todayIso();
  }
  updateSizeHint();
  $("#pair-dialog").showModal();
}

async function submitPair(event) {
  event.preventDefault();
  const form = event.target;
  clearErrors(form);
  if (!checkRequired(form)) return;
  const values = formValues(form, PAIR_FIELDS);
  try {
    let saved;
    if (state.editing) {
      delete values.model_id;
      saved = await api("PATCH", `/pairs/${state.editing.pair_id}`, values);
      notify(`Đã lưu thay đổi cho đôi #${saved.pair_id}.`);
    } else {
      saved = await api("POST", "/pairs", values);
      notify(`Đã nhập đôi #${saved.pair_id}: ${saved.model}, size ${Number(saved.size)}.`);
    }
    $("#pair-dialog").close();
    await refresh(saved.pair_id);
  } catch (error) {
    showErrors(form, error);
  }
}

// ---- Wiring --------------------------------------------------------------

function setFilter(status) {
  state.status = status;
  for (const button of document.querySelectorAll("#status-filter button")) {
    button.setAttribute("aria-pressed", String(button.dataset.status === status));
  }
  loadPairs().catch(showLoadError);
}

// Banner for the filter that comes from the dashboard's oldest-stock bar
function showAgeFilter() {
  const banner = $("#age-filter");
  const clear = document.createElement("a");
  clear.href = "/";
  clear.textContent = "Bỏ lọc";
  banner.replaceChildren(`Đang xem các đôi chưa bán, nằm kho quá ${state.olderThan} ngày. `, clear);
  banner.hidden = false;
}

function showLoadError(error) {
  $("#summary").textContent = `Không tải được dữ liệu: ${error.message}. Kiểm tra API và database đang chạy.`;
}

async function init() {
  $("#status-filter").addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (button) setFilter(button.dataset.status);
  });

  $("#pairs").addEventListener("click", (event) => {
    const button = event.target.closest('button[data-action="edit"]');
    if (button) openPairDialog(state.pairs.get(Number(button.closest("tr").dataset.id)));
  });

  let searchTimer;
  $("#search").addEventListener("input", (event) => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.query = event.target.value.trim();
      loadPairs().catch(showLoadError);
    }, 250);
  });

  $("#add-pair").addEventListener("click", () => openPairDialog());
  $("#load-more").addEventListener("click", () => loadPairs({ append: true }).catch(showLoadError));
  $("#pair-form").addEventListener("submit", submitPair);
  $("#f-size").addEventListener("input", updateSizeHint);
  for (const button of document.querySelectorAll("[data-close]")) {
    button.addEventListener("click", () => button.closest("dialog").close());
  }

  const olderThan = new URLSearchParams(location.search).get("older_than");
  if (olderThan !== null && /^\d+$/.test(olderThan)) {
    state.olderThan = Number(olderThan);
    showAgeFilter();
  }

  try {
    state.models = await api("GET", "/models");
    fillModelSelect();
    await refresh();
  } catch (error) {
    showLoadError(error);
  }
}

init();
