// Dùng chung
const $ = (selector) => document.querySelector(selector);
// Đăng nhập và đăng ký
for (const eye of document.querySelectorAll("[data-password]")) {
  const password = document.getElementById(eye.dataset.password);
  eye.onclick = () => {
    const show = password.type === "password";
    password.type = show ? "text" : "password";
    eye.querySelector("i").className = show ? "bi bi-eye-slash" : "bi bi-eye";
    eye.setAttribute("aria-label", show ? "Ẩn mật khẩu" : "Hiện mật khẩu");
    password.focus({ preventScroll: true });
  };
}

// Thông báo dùng chung
const notification = $("#notification");
if (notification) bootstrap.Modal.getOrCreateInstance(notification).show();

// Đổi mật khẩu hội viên
const passwordDialog = $("#change-password");
if (passwordDialog) {
  const error = passwordDialog.querySelector('[role="alert"]');
  passwordDialog.addEventListener("shown.bs.modal", () => {
    passwordDialog.querySelector("[name=current]").focus();
  });
  passwordDialog.addEventListener("hidden.bs.modal", () => {
    passwordDialog.querySelector("form").reset();
    if (error) error.remove();
  });
  if (error) {
    const showPassword = () => bootstrap.Modal.getOrCreateInstance(passwordDialog).show();
    if (notification) notification.addEventListener("hidden.bs.modal", showPassword, { once: true });
    else showPassword();
  }
}
