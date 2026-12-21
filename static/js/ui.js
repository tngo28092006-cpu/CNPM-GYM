// Dùng chung
const $ = (selector) => document.querySelector(selector);
const paths = {
  arrow: "M4 12h16m-7-7 7 7-7 7",
  plus: "M12 4v16M4 12h16",
  people:
    "M13 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M2 21a7 7 0 0 1 14 0M17 5q6 3 0 7m1 3q4 1 4 6",
  calendar: "M3 5h18v16H3zM7 3v4m10-4v4M3 10h18M8 15h2m4 0h2",
  pulse: "M2 12h5l3-9 4 18 3-9h5",
  wallet: "M3 7h18v13H3V6l14-3v4m4 5h-6v4h6",
  badge: "M4 6h16v15H4zM10 3h4v5h-4zM8 13h8m-8 4h5",
  sun: "M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1",
  weight: "M2 10v4m3-7v10m3-12v14m0-7h8m0-7v14m3-12v10m3-7v4",
  lock: "M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3",
  user: "M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21a8 8 0 0 1 16 0",
  eyeOff: "M3 3l18 18M9.5 5.3Q17 3.5 22 12q-1.2 2.1-3.2 3.8M6 6.8Q3.4 9 2 12q7 11 15 5M10 10a3 3 0 0 0 4 4",
  eye: "M2 12Q12 -3 22 12Q12 27 2 12M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  card: "M2 5h20v14H2zM2 10h20M6 15h4",
  chart: "M3 21h18M6 17v-7M12 17V3M18 17v-4",
  menu: "M3 6h18M3 12h18M3 18h18",
  moon: "M9 3a9.3 9.3 0 1 0 12 12A9.6 9.6 0 0 1 9 3ZM17 2v6m-3-3h6m1 4v2m-1-1h2",
  bell: "M4 17h16l-2-4V9a6 6 0 0 0-12 0v4zM10 20q2 3 4 0",
  out: "M10 3H3v18h7M9 12h12m-5-5 5 5-5 5",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0M15 15l6 6",
};
function icon(name) {
  return (
    '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="' +
    paths[name] +
    '"/></svg>'
  );
}
document
  .querySelectorAll("[data-icon]")
  .forEach((el) => (el.innerHTML = icon(el.dataset.icon)));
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
    eye.dataset.icon = show ? "eyeOff" : "eye";
    eye.innerHTML = icon(eye.dataset.icon);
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
    loginTheme.innerHTML = icon(dark ? "sun" : "moon");
    loginTheme.setAttribute("aria-label", dark ? "Chế độ sáng" : "Chế độ tối");
  }
  setLoginTheme(localStorage.theme === "dark");
  loginTheme.onclick = () => {
    const dark = !document.body.classList.contains("dark");
    setLoginTheme(dark);
    localStorage.theme = dark ? "dark" : "light";
  };
}
