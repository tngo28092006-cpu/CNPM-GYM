// Điều hướng
function openLegacyLink() {
  const section = location.hash.slice(1);
  for (const link of document.querySelectorAll("nav a")) {
    if (section && link.search === "?section=" + section) {
      location.replace(link.href);
    }
  }
}
openLegacyLink();
window.addEventListener("hashchange", openLegacyLink);
window.addEventListener("pageshow", (event) => {
  if (event.persisted) location.reload();
});

// Menu
const mobile = matchMedia("(max-width:900px)");
function menu(toggle) {
  $(".layout").classList.toggle("toggle", toggle);
  $("#menu").setAttribute(
    "aria-expanded",
    String(mobile.matches ? toggle : !toggle),
  );
  $(".dash").inert = mobile.matches && toggle;
  if (mobile.matches && toggle) $("nav a").focus();
}
menu(false);
$("#menu").onclick = () => menu(!$(".layout").classList.contains("toggle"));
$("#shade").onclick = () => menu(false);
mobile.onchange = () => menu(false);
document.addEventListener("keydown", (e) => {
  if (
    e.key === "Escape" &&
    mobile.matches &&
    $(".layout").classList.contains("toggle")
  ) {
    menu(false);
    $("#menu").focus();
  }
});
// Bộ lọc
document.querySelectorAll(".filters select").forEach((select) => {
  select.onchange = () => select.form.requestSubmit();
});
const search = $(".search input[type=search]");
if (search) search.onsearch = (event) => {
  if (!event.target.value) event.target.form.requestSubmit();
};

// Thêm, sửa, xóa
for (const dialog of document.querySelectorAll(".editor")) {
  const form = dialog.querySelector("form");
  const error = dialog.querySelector("[role=alert]");
  const save = dialog.querySelector(".save");

  dialog.addEventListener("hidden.bs.modal", () => {
    form.reset();
    error.textContent = "";
  });

  form.onsubmit = async (event) => {
    event.preventDefault();
    if (save.disabled) return;
    save.disabled = true;
    try {
      const response = await fetch(form.getAttribute("action"), {
        method: "POST",
        body: new FormData(form)
      });
      if (response.redirected) return location.assign("/login");

      const result = await response.json();
      if (result.ok) location.reload();
      else error.textContent = result.error || "Không thể lưu.";
    } catch {
      error.textContent = "Không xác nhận được kết quả. Tải lại trang để kiểm tra.";
    } finally {
      save.disabled = false;
    }
  };
}
