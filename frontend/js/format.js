// Formatting helpers shared by every page.

// Prices are in Vietnamese dong: "4.850.000 ₫"
const moneyFormat = new Intl.NumberFormat("vi-VN", { style: "currency", currency: "VND" });

export function money(value) {
  return value === null || value === undefined || value === "" ? "—" : moneyFormat.format(Number(value));
}

// "2026-12-12" -> "12/12/2026", without time zone shifts
export function shortDate(iso) {
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
}

export function todayIso() {
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
}

export const CONDITION_LABEL = { new: "Mới", like_new: "Như mới", used: "Đã dùng" };
export const STATUS_LABEL = {
  in_stock: "Trong kho",
  listed: "Đang đăng",
  sold: "Đã bán",
  returned: "Trả lại",
};

// Men's US size -> [EU, CM], from a common brand size chart. Brands differ by
// half a size or so, which is why the US size is the one stored.
const SIZE_CHART = {
  7: [40, 25], 7.5: [40.5, 25.5], 8: [41, 26], 8.5: [42, 26.5], 9: [42.5, 27],
  9.5: [43, 27.5], 10: [44, 28], 10.5: [44.5, 28.5], 11: [45, 29], 11.5: [45.5, 29.5],
  12: [46, 30], 12.5: [47, 30.5], 13: [47.5, 31], 13.5: [48, 31.5], 14: [48.5, 32],
  14.5: [49, 32.5], 15: [49.5, 33],
};

export function sizeParts(us) {
  const [eu, cm] = SIZE_CHART[Number(us)] ?? ["—", "—"];
  return { us: String(Number(us)), eu: String(eu), cm: String(cm) };
}

// The shoebox end label: three cells US | EU | CM
export function sizeTag(us, large = false) {
  const tag = document.createElement("span");
  tag.className = large ? "size-tag lg" : "size-tag";
  const parts = sizeParts(us);
  for (const [label, value] of [["US", parts.us], ["EU", parts.eu], ["CM", parts.cm]]) {
    const cell = document.createElement("span");
    const caption = document.createElement("b");
    caption.textContent = label;
    cell.append(caption, value);
    tag.append(cell);
  }
  return tag;
}

// Money with an explicit sign, for profit: "+1.315.000 ₫" / "−120.000 ₫"
export function signedMoney(value) {
  const n = Number(value);
  return (n < 0 ? "−" : "+") + moneyFormat.format(Math.abs(n));
}

// Whole days from an ISO date until today
export function daysSince(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  const then = Date.UTC(y, m - 1, d);
  const [ty, tm, td] = todayIso().split("-").map(Number);
  return Math.round((Date.UTC(ty, tm - 1, td) - then) / 86400000);
}

// Work in whole hundredths so 0.1 + 0.2 style float errors never reach money,
// even though dong prices normally have no decimals
export const cents = (value) => Math.round(Number(value || 0) * 100);
