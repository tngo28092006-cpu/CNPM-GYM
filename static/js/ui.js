// Dùng chung
const $ = (selector) => document.querySelector(selector);
for (const button of document.querySelectorAll("[data-tip]")) {
  button.onclick = () => {
    $("#info h2").textContent = button.textContent;
    $("#info p").textContent = button.dataset.tip;
    bootstrap.Modal.getOrCreateInstance($("#info")).show();
  };
}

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
