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
