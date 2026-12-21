// Điều hướng
function openLegacyLink() {
  const section = location.hash.slice(1);
  if (
    [
      "home",
      "members",
      "trainers",
      "staff",
      "cashiers",
      "plans",
      "stats",
      "moves",
      "schedule",
    ].includes(section)
  )
    location.replace("/admin?section=" + section);
}
openLegacyLink();
window.addEventListener("hashchange", openLegacyLink);
window.addEventListener("pageshow", (event) => {
  if (event.persisted) location.reload();
});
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
function theme(dark) {
  document.body.classList.toggle("dark", dark);
  $("#theme").querySelector("i").className = dark ? "bi bi-sun" : "bi bi-moon-stars";
  $("#theme").ariaLabel = dark ? "Chế độ sáng" : "Chế độ tối";
}
theme(localStorage.theme === "dark");
$("#theme").onclick = () => {
  const dark = !document.body.classList.contains("dark");
  theme(dark);
  localStorage.theme = dark ? "dark" : "light";
};

// Bộ lọc
document.querySelectorAll(".filters select").forEach((select) => {
  select.onchange = () => select.form.requestSubmit();
});
$(".search input[type=search]").onsearch = (event) => {
  if (!event.target.value) event.target.form.requestSubmit();
};

// Chỉnh sửa
document.querySelectorAll("[data-open]").forEach((button) => {
  button.onclick = () =>
    document.getElementById(button.dataset.open).showModal();
});
document.querySelectorAll(".editor").forEach((dialog) => {
  dialog.setAttribute("aria-label", dialog.querySelector("h2").textContent);
  const form = dialog.querySelector("form");
  const error = dialog.querySelector("[role=alert]");
  const save = dialog.querySelector(".save");
  dialog.querySelector("[data-close]").onclick = () => dialog.close();
  dialog.onclose = () => {
    form.reset();
    error.textContent = "";
  };
  form.onsubmit = async (event) => {
    event.preventDefault();
    if (save.disabled) return;
    const caption = save.textContent;
    save.textContent = "Đang lưu…";
    save.disabled = true;
    try {
      const response = await fetch(form.getAttribute("action"), {
        method: "POST",
        body: new FormData(form),
      });
      if (response.redirected) return location.assign("/login");
      const result = await response.json();
      if (response.ok && result.ok) return location.reload();
      error.textContent = result.error || "Không thể lưu.";
    } catch {
      error.textContent =
        "Không xác nhận được kết quả. Tải lại trang để kiểm tra.";
    } finally {
      save.textContent = caption;
      save.disabled = false;
    }
  };
});
