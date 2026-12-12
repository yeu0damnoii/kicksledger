// Form helpers shared by the pages: required-field checks and error messages
// placed under the input they belong to.

import { ApiError } from "./api.js";

// Pydantic error types -> plain Vietnamese. Anything not listed shows the API's own text.
const MESSAGES = {
  missing: "Bắt buộc nhập.",
  decimal_parsing: "Nhập một con số, ví dụ 4850000.",
  decimal_type: "Nhập một con số, ví dụ 4850000.",
  decimal_max_places: "Tối đa 2 chữ số sau dấu chấm.",
  decimal_max_digits: "Số quá lớn.",
  greater_than_equal: "Không được là số âm.",
  greater_than: "Phải lớn hơn 0.",
  less_than_equal: "Số quá lớn.",
  multiple_of: "Size đi theo bước 0.5, ví dụ 10 hoặc 10.5.",
  date_parsing: "Ngày không hợp lệ.",
  date_from_datetime_parsing: "Ngày không hợp lệ.",
  literal_error: "Chọn một giá trị trong danh sách.",
  int_parsing: "Chọn một giá trị trong danh sách.",
  string_too_long: "Quá dài, tối đa 100 ký tự.",
};

export function clearErrors(form) {
  form.querySelectorAll(".field.invalid").forEach((field) => field.classList.remove("invalid"));
  form.querySelectorAll(".field .error").forEach((message) => message.remove());
  const formError = form.querySelector(".form-error");
  formError.hidden = true;
  formError.textContent = "";
}

export function markField(form, name, message) {
  const field = form.querySelector(`[data-field="${name}"]`);
  if (!field) return false;
  field.classList.add("invalid");
  const note = document.createElement("span");
  note.className = "error";
  note.textContent = message;
  field.append(note);
  field.querySelector("input, select")?.setAttribute("aria-invalid", "true");
  return true;
}

// Checks required inputs before anything is sent. Returns true when all are filled.
export function checkRequired(form) {
  let ok = true;
  for (const input of form.querySelectorAll("[required]")) {
    if (!input.disabled && input.value.trim() === "") {
      markField(form, input.name, MESSAGES.missing);
      ok = false;
    }
  }
  if (!ok) form.querySelector(".field.invalid input, .field.invalid select")?.focus();
  return ok;
}

// Shows an API error: under each field for 422 validation errors,
// otherwise as one message above the buttons.
export function showErrors(form, error, describe = (e) => e.message) {
  let placed = false;
  if (error instanceof ApiError && Array.isArray(error.detail)) {
    for (const item of error.detail) {
      const name = item.loc[item.loc.length - 1];
      placed = markField(form, name, MESSAGES[item.type] ?? item.msg) || placed;
    }
  }
  if (!placed) {
    const formError = form.querySelector(".form-error");
    formError.textContent =
      error instanceof ApiError ? describe(error) : "Không kết nối được tới máy chủ. Thử lại sau.";
    formError.hidden = false;
  }
}
