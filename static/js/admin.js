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
$("#menu").onclick = () => $(".layout").classList.toggle("toggle");
document.body.classList.toggle("dark", localStorage.theme === "dark");
$("#theme").onclick = () => {
  localStorage.theme = document.body.classList.toggle("dark")
    ? "dark"
    : "light";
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
      save.disabled = false;
    }
  };
});
