// QTV
// Dữ liệu minh họa theo bảng MockFlow ngày 03/12/2026.
const members = [
  "Nguyễn An",
  "Trần Bình",
  "Lê Chi",
  "Phạm Duy",
  "Võ Hà",
  "Đỗ Khánh",
  "Bùi Linh",
  "Đặng Minh",
].map((name, i) => [
  "HV_" + (248 - i),
  name,
  "0900 000 " + (248 - i),
  [3, 6, 1, 1, 12, 3, 6, 1][i] + " tháng",
  ["03/12", "02/12", "01/12", "02/11", "28/11", "27/08", "25/11", "24/11"][i] +
    "/2026",
  [3, 5].includes(i) ? "Hết hạn" : "Hoạt động",
]);
const plans = ["Cơ bản", "Tiêu chuẩn", "Nâng cao", "Cả năm"].map((name, i) => [
  "GT_0" + (i + 1),
  name,
  [1, 3, 6, 12][i] + " tháng",
  ["500.000", "1.200.000", "2.000.000", "3.500.000"][i] + " ₫",
  "Tập tự do",
  "Đang hoạt động",
]);
const moves = [
  ["Squat", "Chân, mông", "Thanh tạ"],
  ["Bench Press", "Ngực", "Ghế tập, thanh tạ"],
  ["Lunge", "Chân, mông", "Tạ đơn"],
  ["Lat Pulldown", "Lưng", "Máy kéo cáp"],
  ["Deadlift", "Lưng, chân", "Thanh tạ"],
  ["Leg Press", "Chân", "Máy đạp chân"],
  ["Dumbbell Row", "Lưng", "Tạ đơn"],
  ["Push-up", "Ngực, tay sau", "Không cần"],
].map((row, i) => [
  "BT_00" + (i + 1),
  ...row,
  i === 5 ? "Ngừng sử dụng" : "Đang sử dụng",
]);
const pages = {
  // Tổng quan
  home: [
    "Tổng quan",
    "Chào mừng trở lại! Theo dõi tình hình phòng tập của bạn.",
  ],
  // Hội viên
  members: [
    "Danh sách hội viên",
    "Tìm, lọc và quản lý thông tin hội viên.",
    [
      "Mã HV",
      "Họ và tên",
      "Số điện thoại",
      "Gói tập",
      "Ngày đăng ký",
      "Trạng thái",
    ],
    members,
    [3, 5],
  ],
  // HLV
  trainers: [
    "Huấn luyện viên",
    "Danh sách huấn luyện viên.",
    ["Mã HLV", "Họ và tên"],
    [
      ["HLV_01", "Minh Khang"],
      ["HLV_02", "Thanh Mai"],
    ],
  ],
  // Lễ tân
  staff: ["Lễ tân", "Danh sách nhân viên lễ tân.", ["Mã NV", "Họ và tên"], []],
  // Gói tập
  plans: [
    "Bảng giá gói tập",
    "Cập nhật giá cho bốn gói tập theo thời hạn.",
    ["Mã gói", "Tên gói tập", "Thời hạn", "Giá (VNĐ)", "Mô tả", "Trạng thái"],
    plans,
    [2, 5],
  ],
  // Bài tập
  moves: [
    "Danh sách bài tập",
    "Quản lý danh mục bài tập dùng để lập kế hoạch tập luyện.",
    ["Mã bài tập", "Tên bài tập", "Nhóm cơ", "Dụng cụ", "Trạng thái"],
    moves,
    [2, 4],
  ],
  // Thống kê
  stats: ["Thống kê", "Doanh thu trong 7 ngày gần nhất."],
  // Lịch tập
  schedule: [
    "Lịch tập hôm nay",
    "Các buổi tập minh họa.",
    ["Giờ", "Hội viên", "Huấn luyện viên", "Trạng thái"],
    [
      ["08:00", "Nguyễn An", "Minh Khang", "Hoàn thành"],
      ["14:30", "Trần Bình", "Thanh Mai", "Đã xác nhận"],
      ["18:00", "Lê Chi", "Minh Khang", "Đã xác nhận"],
    ],
  ],
};
const content = $("#content"),
  search = $(".search input"),
  layout = $(".layout");
let key, page, offset;
const mobile = () => matchMedia("(max-width:800px)").matches;
$("#menu").onclick = () => layout.classList.toggle("toggle");
$("nav").onclick = () => {
  if (mobile()) layout.classList.remove("toggle");
};
document.body.classList.toggle("dark", localStorage.theme === "dark");
$("#theme").onclick = () =>
  (localStorage.theme = document.body.classList.toggle("dark")
    ? "dark"
    : "light");
// Bảng dữ liệu
function table(parent, headers, rows, edit = false) {
  const box = document.createElement("div");
  box.className = "scroll";
  const grid = document.createElement("table");
  box.append(grid);
  parent.append(box);
  const tr = grid.createTHead().insertRow();
  for (const title of edit ? [...headers, "Thao tác"] : headers) {
    const th = document.createElement("th");
    th.textContent = title;
    tr.append(th);
  }
  const body = grid.createTBody();
  for (const row of rows) {
    const line = body.insertRow();
    for (const value of row) line.insertCell().textContent = value;
    if (edit) {
      const td = line.insertCell();
      for (const action of key === "plans" ? ["Sửa giá"] : ["Sửa", "Xóa"]) {
        const btn = document.createElement("button");
        btn.textContent = action;
        btn.onclick = () => editRow(row, action);
        td.append(btn);
      }
    }
  }
  if (!rows.length) {
    const cell = body.insertRow().insertCell();
    cell.colSpan = tr.cells.length;
    cell.textContent = "Không có dữ liệu phù hợp.";
  }
}
// Chỉnh sửa
function editRow(row, action) {
  const dialog = $("#editor"),
    fields = $("#editor form div");
  $("#editor h2").textContent = action;
  fields.replaceChildren();
  const data = row ? [...row] : page[2].map(() => "");
  if (action === "Xóa")
    fields.textContent = "Bạn chắc chắn muốn xóa " + row[1] + "?";
  else
    page[2].forEach((name, i) => {
      if (key === "plans" && i !== 3) return;
      const label = document.createElement("label"),
        input = document.createElement("input");
      label.textContent = name;
      input.required = true;
      input.maxLength = 80;
      input.value = data[i];
      input.readOnly = !!row && i === 0;
      if (key === "plans") {
        input.type = "number";
        input.min = 1;
        input.value = data[i].replace(/\D/g, "");
      }
      input.oninput = () => {
        input.setCustomValidity("");
        data[i] =
          key === "plans"
            ? Number(input.value).toLocaleString("vi-VN") + " ₫"
            : input.value.trim();
      };
      label.append(input);
      fields.append(label);
    });
  $("#editor .save").textContent = action === "Xóa" ? "Xóa" : "Lưu";
  $("#editor form").onsubmit = (e) => {
    e.preventDefault();
    if (!row && page[3].some((r) => r[0] === data[0])) {
      const first = fields.querySelector("input");
      first.setCustomValidity("Mã đã tồn tại");
      first.reportValidity();
      return;
    }
    if (row)
      page[3].splice(
        page[3].indexOf(row),
        1,
        ...(action === "Xóa" ? [] : [data]),
      );
    else page[3].unshift(data);
    dialog.close();
    render();
  };
  dialog.showModal();
}
// Doanh thu
function chart() {
  const values = [5, 7, 6, 8, 12, 16, 20];
  content.insertAdjacentHTML(
    "beforeend",
    '<h3>Doanh thu 7 ngày (triệu ₫)</h3><div class="chart"><div class="axis">30<br>20<br>10<br>0</div>' +
      values
        .map(
          (n, i) =>
            '<div title="' +
            n +
            ' triệu ₫" style="height:' +
            (n / 30) * 100 +
            '%"><small>' +
            ["27/11", "28/11", "29/11", "30/11", "01/12", "02/12", "03/12"][i] +
            "</small></div>",
        )
        .join("") +
      "</div>",
  );
}
// Hiển thị
function render() {
  key = location.hash.slice(1);
  if (!Object.hasOwn(pages, key)) key = "home";
  page = pages[key];
  offset = 0;
  const active = $('nav a[href="#' + key + '"]');
  document
    .querySelectorAll("nav a")
    .forEach((a) => a.classList.toggle("active", a === active));
  $("#crumb").textContent = "Quản trị  ›  " + (active?.textContent || page[0]);
  $("h1").textContent = page[0];
  $("h1").insertAdjacentHTML(
    "afterbegin",
    icon(active?.querySelector("i").dataset.icon || "grid"),
  );
  $("#subtitle").textContent = page[1];
  content.replaceChildren();
  if (key === "home") {
    const cards = [
      ["Tổng hội viên", "248", "Tất cả hội viên"],
      ["Đang hoạt động", "196", "Gói tập còn hạn"],
      ["Lịch tập hôm nay", "12", "Buổi tập đã lên lịch"],
      ["Doanh thu tháng", "48.500.000₫", "Tháng 12/2026"],
    ];
    content.innerHTML =
      '<div class="cards">' +
      cards
        .map(
          ([a, b, c]) =>
            "<article>" + a + "<b>" + b + "</b>" + c + "</article>",
        )
        .join("") +
      '</div><div class="tables"></div>';
    for (const id of ["members", "schedule"]) {
      const section = document.createElement("section");
      section.innerHTML =
        '<div class="row"><h3>' +
        (id === "members" ? "Hội viên mới" : "Lịch tập hôm nay") +
        '</h3><a href="#' +
        id +
        '">Xem tất cả</a></div>';
      $(".tables").append(section);
      const cols = id === "members" ? [0, 1, 3, 4] : [0, 1, 2, 3];
      const pick = (row) => cols.map((i) => row[i]);
      table(section, pick(pages[id][2]), pages[id][3].slice(0, 3).map(pick));
    }
  }
  if (!page[2]) return chart();
  const editable = !!page[4];
  content.innerHTML =
    '<div class="filters"></div><div id="results"></div><div class="row" id="pager"></div>';
  for (const col of page[4] || []) {
    const select = document.createElement("select");
    select.dataset.col = col;
    select.add(new Option("Tất cả " + page[2][col].toLowerCase(), ""));
    for (const value of new Set(page[3].map((r) => r[col])))
      select.add(new Option(value, value));
    select.onchange = () => {
      offset = 0;
      filterRows();
    };
    $(".filters").append(select);
  }
  if (editable && key !== "plans") {
    const add = document.createElement("button");
    add.className = "save";
    add.textContent = key === "members" ? "+ Thêm hội viên" : "+ Thêm bài tập";
    add.onclick = () => editRow(null, add.textContent);
    $(".filters").append(add);
  }
  filterRows();
}
// Bộ lọc
function filterRows() {
  const rows = page[3].filter(
    (r) =>
      r.join(" ").toLowerCase().includes(search.value.trim().toLowerCase()) &&
      [...document.querySelectorAll("select")].every(
        (s) => !s.value || r[s.dataset.col] === s.value,
      ),
  );
  $("#results").replaceChildren();
  table($("#results"), page[2], rows.slice(offset, offset + 8), !!page[4]);
  $("#pager").textContent = rows.length + " kết quả mẫu";
  for (let i = 0; i < rows.length; i += 8) {
    const btn = document.createElement("button");
    btn.textContent = i / 8 + 1;
    btn.disabled = i === offset;
    btn.onclick = () => {
      offset = i;
      filterRows();
    };
    $("#pager").append(btn);
  }
}
search.oninput = () => {
  offset = 0;
  if (!page[2]) location.hash = "members";
  else filterRows();
};
window.onhashchange = () => {
  if (document.activeElement !== search) search.value = "";
  render();
};
render();
