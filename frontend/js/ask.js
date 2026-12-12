// "Hỏi shop": send a question to POST /ask and show the answer, the rows and the SQL.
// Every value from the server is set with textContent, never innerHTML.

import { api, ApiError } from "./api.js";
import { shortDate } from "./format.js";
import "./session.js";

const form = document.getElementById("ask-form");
const input = document.getElementById("question");
const button = document.getElementById("ask-button");
const answer = document.getElementById("answer");
const $ = (id) => document.getElementById(id);

const numberFormat = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 });
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

// Which layer stopped the question, in words a shop owner understands
const BLOCKED_TEXT = {
  model: ["Trợ lý từ chối.", "Câu hỏi này đòi sửa hoặc xoá dữ liệu, hoặc không trả lời được từ số liệu bán hàng."],
  guard: ["Đã chặn ở lớp kiểm tra SQL.", "Câu SQL tạo ra không phải một câu SELECT trên các bảng được phép. Không có gì được chạy."],
  database: ["Đã chặn ở database.", "Tài khoản chỉ đọc không được phép làm việc này. Không có gì bị thay đổi."],
};
const OTHER_TEXT = {
  timeout: ["Câu hỏi chạy quá 3 giây nên đã dừng.", "Thử hỏi hẹp hơn, ví dụ giới hạn theo tháng."],
  failed: ["Chưa trả lời được.", "Câu SQL vẫn lỗi sau một lần sửa. Thử hỏi cách khác."],
};

function cell(value) {
  if (value === null || value === undefined) return "—";
  if (typeof value === "number") return numberFormat.format(value);
  if (typeof value === "string" && ISO_DATE.test(value)) return shortDate(value);
  return String(value);
}

function renderRows(columns, rows) {
  const head = $("result-head");
  const body = $("result-body");
  head.replaceChildren();
  body.replaceChildren();
  // Right-align a column when any of its values is a number
  const numeric = columns.map((_, i) => rows.some((r) => typeof r[i] === "number"));
  columns.forEach((name, i) => {
    const th = document.createElement("th");
    th.textContent = name;
    if (numeric[i]) th.className = "num";
    head.append(th);
  });
  for (const row of rows) {
    const tr = document.createElement("tr");
    row.forEach((value, i) => {
      const td = document.createElement("td");
      td.textContent = cell(value);
      if (numeric[i]) td.className = "num";
      tr.append(td);
    });
    body.append(tr);
  }
  $("result-title").textContent = `Kết quả · ${rows.length} dòng`;
}

function show(result) {
  // When a later layer blocked the SQL, the model's own explanation of it means nothing
  const explain = result.blocked_by === "guard" || result.blocked_by === "database"
    ? ""
    : result.explanation;
  $("explanation").textContent = explain || (result.answered ? "Đây là kết quả." : "");
  $("explanation").parentElement.hidden = !$("explanation").textContent;

  const stop = result.blocked_by ? BLOCKED_TEXT[result.blocked_by] : OTHER_TEXT[result.reason];
  $("blocked").hidden = !stop;
  if (stop) {
    const strong = document.createElement("b");
    strong.textContent = stop[0];
    $("blocked-text").replaceChildren(strong, " ", stop[1]);
  }

  $("result").hidden = !result.answered;
  if (result.answered) renderRows(result.columns, result.rows);

  $("sql-box").hidden = !result.sql;
  if (result.sql) {
    $("sql").textContent = result.sql;
    $("sql-title").textContent = result.answered ? "SQL đã chạy" : "SQL do AI viết";
    $("runmeta").textContent = result.answered
      ? `ai_reader · chỉ đọc · ${result.duration_ms} ms · đã qua kiểm tra sqlglot`
      : `${result.duration_ms} ms`;
  }
}

function showError(error) {
  $("explanation").parentElement.hidden = true;
  $("result").hidden = true;
  $("sql-box").hidden = true;
  $("blocked").hidden = false;
  const strong = document.createElement("b");
  strong.textContent = "Không hỏi được.";
  const detail = error instanceof ApiError && typeof error.detail === "string"
    ? error.detail
    : "Kiểm tra câu hỏi (3 đến 300 ký tự) rồi thử lại.";
  $("blocked-text").replaceChildren(strong, " ", detail);
}

async function ask(question) {
  button.disabled = true;
  button.textContent = "Đang hỏi…";
  answer.hidden = false;
  answer.classList.add("loading");
  try {
    show(await api("POST", "/ask", { question }));
  } catch (error) {
    showError(error);
  } finally {
    answer.classList.remove("loading");
    button.disabled = false;
    button.textContent = "Hỏi";
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = input.value.trim();
  if (question.length >= 3) ask(question);
});

document.getElementById("examples").addEventListener("click", (event) => {
  const chip = event.target.closest("button");
  if (!chip) return;
  input.value = chip.textContent;
  ask(chip.textContent);
});
