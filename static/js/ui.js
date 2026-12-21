// Dùng chung
const $ = (selector) => document.querySelector(selector);
document.querySelectorAll("[data-tip]").forEach(
  (el) =>
    (el.onclick = () => {
      $("#info h2").textContent = el.ariaLabel || el.textContent;
      $("#info p").textContent = el.dataset.tip;
      $("#info").showModal();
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

// Lễ tân

// Thu ngân

// Hội viên

// HLV

const loginTheme = $("#login-theme");
if (loginTheme) {
  function setLoginTheme(dark) {
    document.body.classList.toggle("dark", dark);
    loginTheme.querySelector("i").className = dark ? "bi bi-sun" : "bi bi-moon-stars";
    loginTheme.setAttribute("aria-label", dark ? "Chế độ sáng" : "Chế độ tối");
  }
  setLoginTheme(localStorage.theme === "dark");
  loginTheme.onclick = () => {
    const dark = !document.body.classList.contains("dark");
    setLoginTheme(dark);
    localStorage.theme = dark ? "dark" : "light";
  };
}
