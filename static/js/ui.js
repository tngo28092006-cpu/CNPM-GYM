// Dùng chung
const $ = (selector) => document.querySelector(selector);
document.querySelectorAll("[data-tip]").forEach(
  (el) =>
    (el.onclick = () => {
      $("#info h2").textContent = el.ariaLabel || el.textContent;
      $("#info p").textContent = el.dataset.tip;
      bootstrap.Modal.getOrCreateInstance($("#info")).show();
    }),
);
// Đăng nhập
const eye = $("#eye");
if (eye) {
  const password = $("#password");
  eye.onclick = () => {
    const show = password.type === "password";
    password.type = show ? "text" : "password";
    eye.querySelector("i").className = show ? "bi bi-eye-slash" : "bi bi-eye";
    eye.setAttribute("aria-label", show ? "Ẩn mật khẩu" : "Hiện mật khẩu");
    eye.classList.toggle("on", show);
    password.focus({ preventScroll: true });
  };
}

// Giao diện
const theme = $("#login-theme, #theme");
function applyTheme(dark) {
  document.documentElement.dataset.bsTheme = dark ? "dark" : "light";
  theme.querySelector("i").className = dark ? "bi bi-sun" : "bi bi-moon-stars";
  theme.setAttribute("aria-label", dark ? "Chế độ sáng" : "Chế độ tối");
}
if (theme) {
  applyTheme(localStorage.theme === "dark");
  theme.onclick = () => {
    applyTheme(document.documentElement.dataset.bsTheme !== "dark");
    localStorage.theme = document.documentElement.dataset.bsTheme;
  };
}
