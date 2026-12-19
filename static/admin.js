// QTV
let summary;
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
    [],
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
    "Các buổi tập trong ngày.",
    ["Giờ", "Hội viên", "Huấn luyện viên", "Trạng thái"],
    [],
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
  const member = key === "members";
  const data = row ? [...row] : page[2].map(() => "");
  if (member && !row) {
    data[3] = "1 tháng";
    data[4] = summary.today;
  }
  if (action === "Xóa")
    fields.textContent =
      "Bạn chắc chắn muốn xóa " +
      row[1] +
      (member
        ? " và lịch tập liên quan? Các khoản đã thu sẽ được giữ lại."
        : "?");
  else
    page[2].forEach((name, i) => {
      if ((key === "plans" && i !== 3) || (member && i === 5)) return;
      if (member && i === 3) {
        const label = document.createElement("label"),
          select = document.createElement("select");
        label.textContent = name + " ";
        for (const plan of plans) select.add(new Option(plan[2], plan[2]));
        select.value = data[i];
        select.onchange = () => (data[i] = select.value);
        label.append(select);
        fields.append(label);
        return;
      }
      const label = document.createElement("label"),
        input = document.createElement("input");
      label.textContent =
        member && i === 4 ? "Ngày đăng ký (dd/mm/yyyy)" : name;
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
  const errorBox = document.createElement("p");
  errorBox.setAttribute("role", "alert");
  fields.append(errorBox);
  const save = $("#editor .save");
  $("#editor form").onsubmit = async (e) => {
    e.preventDefault();
    if (!row && page[3].some((r) => r[0] === data[0])) {
      const first = fields.querySelector("input");
      first.setCustomValidity("Mã đã tồn tại");
      first.reportValidity();
      return;
    }
    if (member) {
      if (save.disabled) return;
      save.disabled = true;
      try {
        const [code, name, phone, plan, registered] = data;
        const response = await fetch("/admin/members", {
          method: "POST",
          body: new URLSearchParams({
            csrf_token: $('[name="csrf_token"]').value,
            action: action === "Xóa" ? "delete" : row ? "update" : "create",
            code,
            name,
            phone,
            months: parseInt(plan),
            registered,
          }),
        });
        const result = await response.json();
        if (!response.ok || !result.ok) {
          errorBox.textContent = result.error || "Không thể lưu.";
          return;
        }
        dialog.close();
        await refresh();
      } catch {
        errorBox.textContent =
          "Không xác nhận được kết quả. Tải lại trang để kiểm tra.";
      } finally {
        save.disabled = false;
      }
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
  const values = summary.week.map(([, amount]) => amount / 1000000);
  const step = Math.max(1, Math.ceil(Math.max(...values) / 3));
  content.insertAdjacentHTML(
    "beforeend",
    `<h3>Doanh thu 7 ngày (triệu ₫)</h3>
    <div class="chart"><div class="axis">${3 * step}<br>${2 * step}<br>${step}<br>0</div>
    ${values.map((n, i) => `<div title="${n.toLocaleString("vi-VN")} triệu ₫" style="height:${(n / (3 * step)) * 100}%"><small>${summary.week[i][0]}</small></div>`).join("")}</div>`,
  );
  if (key === "stats") {
    content.insertAdjacentHTML("beforeend", "<h3>Khoản thu theo ngày</h3>");
    table(
      content,
      ["Ngày", "Đã thu"],
      summary.week.map(([date, n]) => [date, n.toLocaleString("vi-VN") + " ₫"]),
    );
  }
}
let version = 0;
async function refresh() {
  const requestId = ++version;
  try {
    const res = await fetch("/admin/data", { cache: "no-store" });
    if (res.redirected) {
      location.href = "/login";
      return;
    }
    if (!res.ok) throw Error();
    const data = await res.json();
    if (requestId !== version) return;
    summary = data;
    pages.members[3] = data.members;
    pages.schedule[3] = data.schedule;
    $("#today").textContent = data.today;
    render();
  } catch {
    if (requestId === version)
      content.textContent =
        "Không tải được dữ liệu. Kiểm tra kết nối và khởi tạo bảng bằng python -m flask --app index init-db.";
  }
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
      ["Tổng hội viên", summary.members.length, "Tất cả hội viên"],
      [
        "Đang hoạt động",
        summary.members.filter((r) => r[5] === "Hoạt động").length,
        "Gói tập còn hạn",
      ],
      ["Lịch tập hôm nay", summary.schedule.length, "Buổi tập đã lên lịch"],
      [
        "Doanh thu tháng",
        summary.month.toLocaleString("vi-VN") + "₫",
        "Tháng " + summary.today.slice(3),
      ],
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
      [...document.querySelectorAll(".filters select")].every(
        (s) => !s.value || r[s.dataset.col] === s.value,
      ),
  );
  $("#results").replaceChildren();
  table($("#results"), page[2], rows.slice(offset, offset + 8), !!page[4]);
  $("#pager").textContent = rows.length + " kết quả";
  for (let i = 0; i < rows.length; i += 8) {
    if (i !== 0 && i + 8 < rows.length && Math.abs(i - offset) > 16) continue;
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
  if (!page || !page[2]) location.hash = "members";
  else filterRows();
};
window.onhashchange = () => {
  if (document.activeElement !== search) search.value = "";
  refresh();
};
window.addEventListener("pageshow", (e) => {
  if (e.persisted) refresh();
});
document.addEventListener("visibilitychange", () => {
  if (
    !document.hidden &&
    !$("#editor").open &&
    ["home", "stats", "schedule", "members"].includes(key)
  )
    refresh();
});
refresh();
