// DineFlow Cart & Checkout Client (Phase 6)
(function () {
  const root = document.getElementById("dfOrderApp");
  if (!root) return;

  const restaurantId = parseInt(root.dataset.restaurantId, 10);
  const tableId = root.dataset.tableId ? parseInt(root.dataset.tableId, 10) : null;
  const taxPercent = parseFloat(root.dataset.taxPercent || "0");
  const deliveryFeeBase = parseFloat(root.dataset.deliveryFee || "0");

  const cart = new Map(); // menuItemId -> { id, name, price, qty }
  const cartList = document.getElementById("cartItems");
  const subtotalEl = document.getElementById("cartSubtotal");
  const taxEl = document.getElementById("cartTax");
  const deliveryEl = document.getElementById("cartDelivery");
  const totalEl = document.getElementById("cartTotal");
  const orderTypeEl = document.getElementById("orderType");
  const addrWrap = document.getElementById("deliveryAddressWrap");
  const addrEl = document.getElementById("deliveryAddress");
  const notesEl = document.getElementById("customerNotes");
  const placeBtn = document.getElementById("placeOrderBtn");
  const msgEl = document.getElementById("orderMessage");

  function renderCart() {
    cartList.innerHTML = "";
    let subtotal = 0;

    if (cart.size === 0) {
      cartList.innerHTML = `<div class="df-small text-muted py-2">Your cart is empty. Add dishes to begin.</div>`;
    } else {
      cart.forEach((item) => {
        const line = item.price * item.qty;
        subtotal += line;
        const row = document.createElement("div");
        row.className = "d-flex justify-content-between align-items-center py-2 border-bottom";
        row.innerHTML = `
          <div>
            <div class="fw-semibold small">${item.name}</div>
            <div class="df-small tabular-nums">₹${item.price.toFixed(2)} &times; ${item.qty}</div>
          </div>
          <div class="d-flex align-items-center gap-1">
            <button type="button" class="btn-df-secondary px-2 py-0" style="min-height:28px;" data-dec="${item.id}">-</button>
            <button type="button" class="btn-df-secondary px-2 py-0" style="min-height:28px;" data-inc="${item.id}">+</button>
          </div>
        `;
        cartList.appendChild(row);
      });
    }

    const orderType = orderTypeEl.value;
    const tax = subtotal * (taxPercent / 100);
    const delFee = orderType === "DELIVERY" && subtotal > 0 ? deliveryFeeBase : 0;
    const total = subtotal + tax + delFee;

    subtotalEl.textContent = `₹${subtotal.toFixed(2)}`;
    taxEl.textContent = `₹${tax.toFixed(2)}`;
    deliveryEl.textContent = `₹${delFee.toFixed(2)}`;
    totalEl.textContent = `₹${total.toFixed(2)}`;
    placeBtn.disabled = cart.size === 0;
    addrWrap.style.display = orderType === "DELIVERY" ? "block" : "none";
  }

  document.querySelectorAll("[data-add-item]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = parseInt(btn.dataset.id, 10);
      const name = btn.dataset.name;
      const price = parseFloat(btn.dataset.price);
      if (cart.has(id)) {
        cart.get(id).qty += 1;
      } else {
        cart.set(id, { id, name, price, qty: 1 });
      }
      renderCart();
    });
  });

  cartList.addEventListener("click", (e) => {
    const inc = e.target.getAttribute("data-inc");
    const dec = e.target.getAttribute("data-dec");
    if (inc) {
      const id = parseInt(inc, 10);
      if (cart.has(id)) cart.get(id).qty += 1;
      renderCart();
    } else if (dec) {
      const id = parseInt(dec, 10);
      if (cart.has(id)) {
        cart.get(id).qty -= 1;
        if (cart.get(id).qty <= 0) cart.delete(id);
      }
      renderCart();
    }
  });

  orderTypeEl.addEventListener("change", renderCart);

  placeBtn.addEventListener("click", async () => {
    msgEl.innerHTML = "";
    placeBtn.disabled = true;
    const payload = {
      restaurant_id: restaurantId,
      order_type: orderTypeEl.value,
      table_id: orderTypeEl.value === "DINE_IN" ? tableId : null,
      delivery_address: addrEl ? addrEl.value : "",
      customer_notes: notesEl ? notesEl.value : "",
      items: Array.from(cart.values()).map((i) => ({ menu_item_id: i.id, quantity: i.qty })),
    };

    try {
      const resp = await window.dfFetch("/api/orders", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) {
        msgEl.innerHTML = `<div class="df-badge df-badge-error w-100 py-2 justify-content-center">${data.error || "Could not place order."}</div>`;
        placeBtn.disabled = false;
        return;
      }
      cart.clear();
      renderCart();
      msgEl.innerHTML = `<div class="df-badge df-badge-success w-100 py-2 justify-content-center">Order ${data.order_code} placed! Total: ₹${data.total_amount}</div>`;
    } catch (err) {
      msgEl.innerHTML = `<div class="df-badge df-badge-error w-100 py-2 justify-content-center">Network error placing order.</div>`;
      placeBtn.disabled = false;
    }
  });

  renderCart();
})();
