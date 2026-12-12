// Sell page: record one sale for the pair given in ?pair=<id>.
// The database function record_sale() does the real work in one transaction.

import "./session.js";
import { api } from "./api.js";
import { checkRequired, clearErrors, markField, showErrors } from "./forms.js";
import {
  CONDITION_LABEL, STATUS_LABEL, cents, daysSince, money, shortDate, signedMoney, sizeTag, todayIso,
} from "./format.js";

const $ = (selector) => document.querySelector(selector);
let pair = null;

function showPair() {
  $("#p-name").textContent = `${pair.brand} ${pair.model}${pair.colorway ? ` “${pair.colorway}”` : ""}`;
  $("#p-tag").replaceChildren(sizeTag(pair.size, true));
  $("#p-id").textContent = `#${pair.pair_id}`;
  $("#p-sku").textContent = pair.sku;
  $("#p-condition").textContent = CONDITION_LABEL[pair.condition] ?? pair.condition;
  $("#p-date").textContent = `${shortDate(pair.purchased_at)} · ${daysSince(pair.purchased_at)} ngày`;
  $("#p-source").textContent = pair.source ?? "—";
  $("#p-cost").textContent = money(pair.purchase_price);
  const status = $("#p-status");
  status.className = `status ${pair.status}`;
  status.textContent = STATUS_LABEL[pair.status];
}

function recalc() {
  const form = $("#sale-form");
  const price = cents(form.elements.sale_price.value);
  const fees = cents(form.elements.fee.value) + cents(form.elements.shipping.value);
  const cost = cents(pair.purchase_price);
  const profit = price - fees - cost;

  $("#c-price").textContent = money(price / 100);
  $("#c-cost").textContent = money(cost / 100);
  $("#c-fees").textContent = money(fees / 100);
  const out = $("#c-profit");
  if (form.elements.sale_price.value === "") {
    out.textContent = "—";
    out.className = "";
    return;
  }
  out.textContent = signedMoney(profit / 100);
  out.className = profit < 0 ? "money-loss" : "money-gain";
}

// Plain-language messages for the errors record_sale() can raise
function errorText(error) {
  if (error.status === 409) return `Đôi này không bán được nữa (${error.message}). Tải lại trang để xem trạng thái mới.`;
  if (error.status === 404) return "Không tìm thấy đôi giày này.";
  return error.message;
}

async function submitSale(event) {
  event.preventDefault();
  const form = event.target;
  clearErrors(form);
  if (!checkRequired(form)) return;
  const value = (name) => form.elements[name].value.trim();
  const body = {
    pair_id: pair.pair_id,
    channel_id: Number(value("channel_id")),
    sale_price: value("sale_price") || null,
    fee: value("fee") || "0",
    shipping: value("shipping") || "0",
    sold_at: value("sold_at") || null,
  };
  const submit = form.querySelector('button[type="submit"]');
  submit.disabled = true; // a double click must not send two sales
  try {
    const sale = await api("POST", "/sales", body);
    $("#sell").hidden = true;
    $("#done").hidden = false;
    $("#done-title").textContent = `Đã ghi đơn bán #${sale.sale_id}`;
    $("#done-text").textContent =
      `${pair.brand} ${pair.model}, size ${Number(pair.size)}, bán qua ${sale.channel} ngày ` +
      `${shortDate(sale.sold_at)} giá ${money(sale.sale_price)}. Lãi ${signedMoney(sale.profit)}.`;
  } catch (error) {
    // record_sale() checks the date against the purchase date: show it under the date input
    if (error.message?.includes("before purchase date")) {
      markField(form, "sold_at", `Ngày bán không được trước ngày nhập (${shortDate(pair.purchased_at)}).`);
    } else {
      showErrors(form, error, errorText);
    }
    submit.disabled = false;
  }
}

function showPicker() {
  $("#pick-form").hidden = false;
  $("#pick-id").focus();
}

async function init() {
  const id = new URLSearchParams(location.search).get("pair");
  if (!id) return showPicker();

  try {
    const [loaded, channels] = await Promise.all([api("GET", `/pairs/${encodeURIComponent(id)}`), api("GET", "/channels")]);
    pair = loaded;
    $("#s-channel").replaceChildren(...channels.map((c) => new Option(c.name, c.channel_id)));
  } catch (error) {
    const box = $("#load-error");
    box.textContent = error.status === 404 || error.status === 422
      ? `Không có đôi giày mã ${id}.`
      : `Không tải được dữ liệu: ${error.message}`;
    box.hidden = false;
    return showPicker();
  }

  showPair();
  if (pair.status !== "in_stock" && pair.status !== "listed") {
    const box = $("#load-error");
    box.textContent = `Đôi #${pair.pair_id} đang ở trạng thái “${STATUS_LABEL[pair.status]}”, không ghi đơn bán được.`;
    box.hidden = false;
    $("#sell").hidden = false;
    $("#sale-form").hidden = true;
    return;
  }

  const form = $("#sale-form");
  form.elements.sold_at.value = todayIso();
  form.elements.sold_at.min = pair.purchased_at;
  form.addEventListener("input", recalc);
  form.addEventListener("submit", submitSale);
  $("#sell").hidden = false;
  recalc();
  form.elements.sale_price.focus();
}

init();
