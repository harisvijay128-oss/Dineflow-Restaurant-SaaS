// DineFlow Reservation Availability Picker (Phase 5)
(function () {
  const form = document.getElementById("dfReserveForm");
  if (!form) return;

  const restaurantId = form.dataset.restaurantId;
  const dateInput = document.getElementById("resDate");
  const timeInput = document.getElementById("resTime");
  const guestsInput = document.getElementById("resGuests");
  const methodAuto = document.getElementById("methodAuto");
  const methodSpecific = document.getElementById("methodSpecific");
  const tablePanel = document.getElementById("specificTablePanel");
  const tableGrid = document.getElementById("availableTablesGrid");
  const statusBox = document.getElementById("availabilityStatus");
  const selectedTableInput = document.getElementById("selectedTableId");

  async function checkAvailability() {
    if (!dateInput.value || !timeInput.value || !guestsInput.value) return;
    statusBox.innerHTML = `<span class="df-small">Checking live table availability...</span>`;
    tableGrid.innerHTML = "";
    selectedTableInput.value = "";

    const url = `/api/restaurants/${restaurantId}/availability?date=${encodeURIComponent(
      dateInput.value
    )}&time=${encodeURIComponent(timeInput.value)}&guests=${encodeURIComponent(guestsInput.value)}`;
    try {
      const resp = await fetch(url);
      const data = await resp.json();
      if (!data.available) {
        statusBox.innerHTML = `<span class="df-badge df-badge-error">${data.message || "No tables available for this slot."}</span>`;
        return;
      }
      statusBox.innerHTML = `<span class="df-badge df-badge-success">${data.tables.length} table(s) available (${data.start_time}–${data.end_time})</span>`;
      data.tables.forEach((t) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn-df-secondary flex-column align-items-start p-2";
        btn.style.minWidth = "130px";
        btn.innerHTML = `<span class="fw-bold">${t.table_number}</span><span class="df-small tabular-nums">${t.capacity} seats &bull; ${t.section}</span>`;
        btn.addEventListener("click", () => {
          tableGrid.querySelectorAll("button").forEach((b) => {
            b.style.borderColor = "";
            b.style.backgroundColor = "";
          });
          btn.style.borderColor = "var(--accent-amber)";
          btn.style.backgroundColor = "var(--accent-amber-soft)";
          selectedTableInput.value = t.id;
        });
        tableGrid.appendChild(btn);
      });
    } catch (e) {
      statusBox.innerHTML = `<span class="df-badge df-badge-error">Could not check availability.</span>`;
    }
  }

  function toggleMethod() {
    tablePanel.style.display = methodSpecific.checked ? "block" : "none";
  }

  [dateInput, timeInput, guestsInput].forEach((el) => el.addEventListener("change", checkAvailability));
  methodAuto.addEventListener("change", toggleMethod);
  methodSpecific.addEventListener("change", toggleMethod);
  toggleMethod();
  checkAvailability();
})();
