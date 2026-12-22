// Bài tập trong một buổi
const exercises = document.getElementById("exercises");
if (exercises) {
  document.getElementById("add-exercise").onclick = () => {
    const row = exercises.firstElementChild.cloneNode(true);
    row.querySelector("select").value = "";
    for (const input of row.querySelectorAll("input")) input.value = "";
    row.querySelector("button").disabled = false;
    exercises.append(row);
    row.querySelector("select").focus();
  };
  exercises.onclick = (event) => {
    const button = event.target.closest("button");
    if (button && !button.disabled) button.closest(".row").remove();
  };
}
