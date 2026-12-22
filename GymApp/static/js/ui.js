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

// Menu
if ($("#menu")) {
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
}
