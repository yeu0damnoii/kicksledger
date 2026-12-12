// KicksLedger Chart.js theme. Load after Chart.js and tokens.css.
// Reads colors from CSS variables so charts and UI never drift apart.

const css = (name) =>
  getComputedStyle(document.documentElement).getPropertyValue(name).trim();

function applyChartTheme() {
  const d = Chart.defaults;
  d.font.family = css("--font-data");
  d.font.size = 12;
  d.color = css("--ink-2");
  d.borderColor = css("--chart-grid");
  d.animation.duration = 0; // data tool: draw immediately

  d.plugins.legend.display = false; // single-series charts: title says what it is
  d.plugins.tooltip.backgroundColor = css("--ink");
  d.plugins.tooltip.titleColor = css("--ink-inverse");
  d.plugins.tooltip.bodyColor = css("--ink-inverse");
  d.plugins.tooltip.cornerRadius = 3;
  d.plugins.tooltip.padding = 8;
  d.plugins.tooltip.displayColors = false;

  d.elements.bar.borderRadius = 2;
  d.elements.bar.borderSkipped = "start"; // flat at the baseline
  d.datasets.bar.maxBarThickness = 28;
  d.datasets.bar.categoryPercentage = 0.7;
}

// VND with dot thousands separator, compact on axes: 12,4 tr
const vnd = new Intl.NumberFormat("vi-VN");
const vndAxis = (v) =>
  Math.abs(v) >= 1e6 ? `${(v / 1e6).toLocaleString("vi-VN")} tr` : vnd.format(v);

// Shared scale options: grid on the value axis only, no axis border.
function valueScale() {
  return {
    // zero line in ink so losses read as "below zero"
    grid: {
      color: (c) => (c.tick && c.tick.value === 0 ? css("--ink") : css("--chart-grid")),
      drawTicks: false,
    },
    border: { display: false },
    ticks: { callback: vndAxis, padding: 6, color: css("--chart-axis") },
  };
}
function categoryScale() {
  return {
    grid: { display: false },
    border: { display: false },
    ticks: { color: css("--ink-2"), padding: 6 },
  };
}

// Bar colors for profit: negative = loss red, the highlighted index = accent.
function profitColors(values, highlightIndex = -1) {
  return values.map((v, i) =>
    i === highlightIndex
      ? css("--chart-highlight")
      : v < 0
        ? css("--chart-bar-loss")
        : css("--chart-bar")
  );
}

const AGE_BUCKETS = ["0–30 ngày", "31–60", "61–90", "Trên 90"];
const ageColors = () =>
  ["--age-0-30", "--age-31-60", "--age-61-90", "--age-90-plus"].map(css);
