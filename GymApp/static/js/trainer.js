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

// Hiển thị ngày thật của từng thứ trong tuần đã chọn
const dayInput = document.getElementById("workout-day");
const weekdays = document.querySelectorAll(".weekday");
if (dayInput && weekdays.length) {
  function showWeek() {
    const monday = new Date(dayInput.value + "T00:00:00Z");
    if (Number.isNaN(monday.getTime())) return;
    monday.setUTCDate(monday.getUTCDate() - (monday.getUTCDay() + 6) % 7);
    for (const checkbox of weekdays) {
      const day = new Date(monday);
      day.setUTCDate(monday.getUTCDate() + Number(checkbox.value));
      const iso = day.toISOString().slice(0, 10);
      checkbox.disabled = iso < dayInput.min;
      if (checkbox.disabled) checkbox.checked = false;
      checkbox.closest("label").querySelector(".weekday-date").textContent =
        iso.slice(8, 10) + "/" + iso.slice(5, 7);
    }
  }
  dayInput.addEventListener("change", showWeek);
  showWeek();
}
