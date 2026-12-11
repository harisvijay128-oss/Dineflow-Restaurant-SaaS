// DineFlow Live Socket.IO Owner Dashboard Client
(function () {
  if (typeof io === "undefined") return;

  const meta = document.querySelector('meta[name="restaurant-id"]');
  const restaurantId = meta && meta.content ? parseInt(meta.content, 10) : null;
  if (!restaurantId) return;

  const socket = io();

  function showLiveToast(message, type = "info") {
    let stack = document.querySelector(".df-toast-stack");
    if (!stack) {
      stack = document.createElement("div");
      stack.className = "df-toast-stack";
      stack.setAttribute("role", "status");
      stack.setAttribute("aria-live", "polite");
      document.body.appendChild(stack);
    }
    const toast = document.createElement("div");
    toast.className = `df-toast ${type}`;
    toast.innerHTML = `<span>${message}</span><button type="button" class="btn-close btn-sm" aria-label="Close"></button>`;
    toast.querySelector("button").addEventListener("click", () => toast.remove());
    stack.appendChild(toast);
    setTimeout(() => {
      if (toast.isConnected) toast.remove();
    }, 6000);
  }

  socket.on("connect", () => {
    socket.emit("join_restaurant_admin", { restaurant_id: restaurantId });
  });

  socket.on("table_availability_updated", (data) => {
    const label = data.reservation_code
      ? `Reservation ${data.reservation_code}: ${data.status}`
      : `Live table update: ${data.status || "Updated"}`;
    showLiveToast(label, "success");

    const path = window.location.pathname;
    if (path.startsWith("/owner/reservations") || path.startsWith("/owner/tables")) {
      setTimeout(() => window.location.reload(), 1200);
    }
  });

  socket.on("order_updated", (data) => {
    showLiveToast(`Order ${data.order_code}: ${data.status}`, "info");
    if (window.location.pathname.startsWith("/owner/orders")) {
      setTimeout(() => window.location.reload(), 1200);
    }
  });
})();
