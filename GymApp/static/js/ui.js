// Dùng chung
const $ = (selector) => document.querySelector(selector);
for (const button of document.querySelectorAll("[data-tip]")) {
  button.onclick = () => {
    $("#info h2").textContent = button.textContent;
    $("#info p").textContent = button.dataset.tip;
    bootstrap.Modal.getOrCreateInstance($("#info")).show();
  };
}

// Đăng nhập và đăng ký
for (const eye of document.querySelectorAll("[data-password]")) {
  const password = document.getElementById(eye.dataset.password);
  eye.onclick = () => {
    const show = password.type === "password";
    password.type = show ? "text" : "password";
    eye.querySelector("i").className = show ? "bi bi-eye-slash" : "bi bi-eye";
    eye.setAttribute("aria-label", show ? "Ẩn mật khẩu" : "Hiện mật khẩu");
    eye.classList.toggle("on", show);
    password.focus({ preventScroll: true });
  };
}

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
  if (error) bootstrap.Modal.getOrCreateInstance(passwordDialog).show();
}
