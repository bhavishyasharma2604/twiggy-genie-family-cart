const state = {
  token: localStorage.getItem("twiggy_token") || "",
  user: null,
  sessionId: null,
  currentPreview: null,
  orderSource: null,
  familyCode: new URLSearchParams(window.location.search).get("family") || "",
  familyLedger: null,
};

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function authHeaders() {
  return state.token
    ? { Authorization: `Bearer ${state.token}`, "Content-Type": "application/json" }
    : { "Content-Type": "application/json" };
}

function switchTab(tab) {
  document.getElementById("chat-view").classList.toggle("hidden", tab !== "chat");
  document.getElementById("family-view").classList.toggle("hidden", tab !== "family");
  document.getElementById("tab-chat-btn").classList.toggle("active", tab === "chat");
  document.getElementById("tab-family-btn").classList.toggle("active", tab === "family");
}

function toggleAuthModal(show) {
  document.getElementById("auth-modal").classList.toggle("hidden", !show);
}

async function quickDemoLogin(email) {
  await loginWithCredentials(email, "DemoPass123!");
}

async function loginWithCredentials(email, password) {
  const resp = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const data = await resp.json();
  if (!resp.ok) {
    document.getElementById("auth-error").textContent = data.detail || "Login failed";
    return;
  }
  state.token = data.token;
  state.user = data.user;
  localStorage.setItem("twiggy_token", state.token);
  toggleAuthModal(false);
  renderProfile();
  await refreshCart();
}

async function submitAuth(mode) {
  const email = document.getElementById("auth-email").value.trim();
  const password = document.getElementById("auth-password").value;
  if (mode === "login") {
    await loginWithCredentials(email, password);
    return;
  }
  const allergensRaw = document.getElementById("auth-allergens").value;
  const allergens = allergensRaw.split(",").map((s) => s.trim()).filter(Boolean);
  const budgetVal = document.getElementById("auth-budget").value;
  const resp = await fetch("/api/auth/signup", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email,
      password,
      name: document.getElementById("auth-name").value.trim() || "User",
      city: document.getElementById("auth-city").value,
      diet: document.getElementById("auth-diet").value,
      allergens,
      budget: budgetVal ? Number(budgetVal) : null,
    }),
  });
  const data = await resp.json();
  if (!resp.ok) {
    document.getElementById("auth-error").textContent = data.detail || "Signup failed";
    return;
  }
  state.token = data.token;
  state.user = data.user;
  localStorage.setItem("twiggy_token", state.token);
  toggleAuthModal(false);
  renderProfile();
  await refreshCart();
}

async function loadProfile() {
  if (!state.token) return;
  const resp = await fetch("/api/profile", { headers: authHeaders() });
  if (!resp.ok) {
    state.token = "";
    localStorage.removeItem("twiggy_token");
    return;
  }
  state.user = await resp.json();
  renderProfile();
  await refreshCart();
}

function renderProfile() {
  const badge = document.getElementById("user-badge");
  const panel = document.getElementById("profile-summary");
  if (!state.user) {
    badge.textContent = "Not signed in";
    panel.textContent = "Sign in to inspect your guardrails.";
    return;
  }
  badge.textContent = `${state.user.name} (${state.user.diet}, ${state.user.city})`;
  const alls = (state.user.allergens || []).length ? state.user.allergens.join(", ") : "none";
  const budget = state.user.budget_rupees ? `₹${state.user.budget_rupees}` : "none";
  panel.innerHTML = `
    <div><strong>City:</strong> ${esc(state.user.city)} | <strong>Diet:</strong> ${esc(state.user.diet)}</div>
    <div><strong>Allergens:</strong> ${esc(alls)} | <strong>Budget:</strong> ${esc(budget)}</div>
    <div class="muted">Address: ${esc(state.user.address)}</div>
  `;
}

function fillPrompt(text) {
  document.getElementById("chat-input").value = text;
}

function appendMessage(role, text) {
  const container = document.getElementById("chat-messages");
  const el = document.createElement("div");
  el.className = `msg ${role}`;
  el.textContent = text;
  container.appendChild(el);
  container.scrollTop = container.scrollHeight;
  return el;
}

async function sendChat(event, overrides = {}) {
  if (event) event.preventDefault();
  if (!state.token) {
    appendMessage("assistant", "Please click a Demo login button or Login/Signup first.");
    return;
  }
  const input = document.getElementById("chat-input");
  const text = overrides.message || input.value.trim();
  if (!text) return;
  if (!overrides.message) input.value = "";

  appendMessage("user", text);
  const assistantEl = appendMessage("assistant", "Thinking...");
  const traceEl = document.getElementById("tool-trace");
  traceEl.innerHTML = "";

  const resp = await fetch("/api/chat/stream", {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({
      message: text,
      session_id: state.sessionId,
      confirm_high_value: Boolean(overrides.confirm_high_value),
      confirm_over_budget: Boolean(overrides.confirm_over_budget),
    }),
  });
  if (!resp.ok) {
    assistantEl.textContent = `Error: ${resp.status}`;
    return;
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let streamed = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() || "";
    for (const chunk of parts) {
      const lines = chunk.split("\n");
      let evName = "message";
      let dataStr = "";
      for (const ln of lines) {
        if (ln.startsWith("event:")) evName = ln.slice(6).trim();
        if (ln.startsWith("data:")) dataStr += ln.slice(5).trim();
      }
      if (!dataStr) continue;
      const payload = JSON.parse(dataStr);
      if (evName === "meta") {
        state.sessionId = payload.session_id;
        document.getElementById("session-label").textContent = `${payload.provider} | ${payload.session_id}`;
      } else if (evName === "tool_call") {
        const item = document.createElement("div");
        item.className = `trace-item ${payload.ok ? "" : "err"}`;
        item.textContent = `${payload.tool}(${JSON.stringify(payload.args)}) -> ${payload.summary} (${payload.duration_ms}ms)`;
        traceEl.appendChild(item);
      } else if (evName === "cart") {
        renderCart(payload);
      } else if (evName === "preview") {
        renderPreview(payload);
      } else if (evName === "order") {
        renderOrder(payload);
        subscribeOrderEvents(payload.id);
      } else if (evName === "token") {
        streamed += payload.text;
        assistantEl.textContent = streamed;
      } else if (evName === "done") {
        assistantEl.textContent = payload.reply;
      }
    }
  }
}

async function refreshCart() {
  if (!state.token) return;
  const resp = await fetch("/api/cart", { headers: authHeaders() });
  if (resp.ok) renderCart(await resp.json());
}

async function clearCart() {
  if (!state.token) return;
  const resp = await fetch("/api/cart", { method: "DELETE", headers: authHeaders() });
  if (resp.ok) {
    state.currentPreview = null;
    document.getElementById("preview-panel").classList.add("hidden");
    renderCart(await resp.json());
  }
}

function renderCart(cart) {
  const panel = document.getElementById("cart-panel");
  if (!cart || !cart.items || !cart.items.length) {
    panel.textContent = "Cart is empty.";
    return;
  }
  const itemsHtml = cart.items
    .map(
      (i) =>
        `<div>${i.quantity}x ${esc(i.name)} (${esc(i.veg_type)}, spice ${i.spice_level}) — ₹${i.line_total_rupees}</div>`
    )
    .join("");
  panel.innerHTML = `
    <div><strong>${esc(cart.restaurant.name)}</strong> (${esc(cart.restaurant.city)})</div>
    ${itemsHtml}
    <div class="muted">Subtotal ₹${cart.subtotal_rupees} + GST ₹${cart.gst_rupees} + Delivery ₹${cart.delivery_fee_rupees}</div>
    <div><strong>Total: ${esc(cart.total_display)}</strong> | ETA ~${cart.eta_minutes} min</div>
  `;
}

function renderPreview(preview) {
  state.currentPreview = preview;
  const box = document.getElementById("preview-panel");
  box.classList.remove("hidden");
  const warnHtml = (preview.warnings || [])
    .map((w) => `<div class="error-text">${esc(w)}</div>`)
    .join("");
  const needsSecond = preview.requires_high_value_confirm || preview.requires_budget_confirm;
  box.innerHTML = `
    <div><strong>Order Preview (${esc(preview.confirmation_id)})</strong></div>
    <div>Total: <strong>${esc(preview.total_display)}</strong> | Address: ${esc(preview.address)}</div>
    ${warnHtml}
    <div class="row" style="margin-top:8px;">
      <button class="btn success" onclick="approvePreviewOrder(${Boolean(needsSecond)})">
        ${needsSecond ? "Confirm High-Value / Over-Budget Order" : "Confirm & Place Order"}
      </button>
    </div>
  `;
}

async function approvePreviewOrder(withSecondConfirm) {
  if (!state.currentPreview) return;
  const resp = await fetch("/api/orders/place", {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({
      confirmation_id: state.currentPreview.confirmation_id,
      confirm_high_value: withSecondConfirm,
      confirm_over_budget: withSecondConfirm,
    }),
  });
  const data = await resp.json();
  if (!resp.ok) {
    appendMessage("assistant", `Could not place order: ${data.detail}`);
    return;
  }
  state.currentPreview = null;
  document.getElementById("preview-panel").classList.add("hidden");
  appendMessage("assistant", `Confirmed! Order ${data.id} is ${data.status} (${data.total_display}).`);
  renderOrder(data);
  await refreshCart();
  subscribeOrderEvents(data.id);
}

function renderOrder(order) {
  const el = document.getElementById("order-tracker");
  const canCancel = order.status === "PLACED" || order.status === "ACCEPTED";
  el.innerHTML = `
    <div><strong>${esc(order.id)}</strong> — <span class="status-pill">${esc(order.status)}</span></div>
    <div>${esc(order.restaurant_name)} | Total: ${esc(order.total_display)} | ETA ~${order.eta_minutes} min</div>
    ${canCancel ? `<button class="btn danger small" onclick="cancelOrder('${esc(order.id)}')">Cancel Order</button>` : ""}
  `;
}

async function cancelOrder(orderId) {
  const resp = await fetch(`/api/orders/${orderId}/cancel`, { method: "POST", headers: authHeaders() });
  const data = await resp.json();
  if (resp.ok) renderOrder(data);
}

async function subscribeOrderEvents(orderId) {
  if (state.orderSource) {
    clearInterval(state.orderSource);
  }
  state.orderSource = setInterval(async () => {
    if (!state.token) return;
    const resp = await fetch(`/api/orders/${orderId}`, { headers: authHeaders() });
    if (!resp.ok) return;
    const order = await resp.json();
    renderOrder(order);
    if (order.status === "DELIVERED" || order.status === "CANCELLED") {
      clearInterval(state.orderSource);
      state.orderSource = null;
    }
  }, 5000);
}

// --- Genie Family Cart ---

function showFamilyFeedback(msg, ok = false) {
  const el = document.getElementById("fam-feedback");
  el.textContent = msg;
  el.classList.remove("hidden", "ok");
  if (ok) el.classList.add("ok");
}

async function createFamilyTable() {
  if (!state.token) {
    showFamilyFeedback("Please sign in first to host a Family Table.");
    return;
  }
  const resp = await fetch("/api/family/tables", {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({
      title: document.getElementById("fam-title").value.trim(),
      city: document.getElementById("fam-city").value.trim(),
    }),
  });
  const data = await resp.json();
  if (!resp.ok) {
    showFamilyFeedback(data.detail || "Failed to create table.");
    return;
  }
  state.familyCode = data.share_code;
  document.getElementById("fam-code-input").value = state.familyCode;
  renderFamilyLedger(data.ledger);
  showFamilyFeedback(`Created family table! Share code: ${state.familyCode}`, true);
}

async function loadFamilyTable() {
  const code = document.getElementById("fam-code-input").value.trim() || state.familyCode;
  if (!code) return;
  const resp = await fetch(`/api/family/tables/${encodeURIComponent(code)}`);
  const data = await resp.json();
  if (!resp.ok) {
    showFamilyFeedback(data.detail || "Could not load table.");
    return;
  }
  state.familyCode = code;
  renderFamilyLedger(data);
}

async function joinFamilyMember() {
  if (!state.familyCode) {
    showFamilyFeedback("Create or load a family table first.");
    return;
  }
  const allergens = document.getElementById("mem-allergens").value.split(",").map((s) => s.trim()).filter(Boolean);
  const subBudget = document.getElementById("mem-budget").value;
  const resp = await fetch(`/api/family/tables/${encodeURIComponent(state.familyCode)}/join`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      nickname: document.getElementById("mem-nick").value.trim(),
      diet: document.getElementById("mem-diet").value,
      allergens,
      max_spice: Number(document.getElementById("mem-spice").value || 5),
      sub_budget_rupees: subBudget ? Number(subBudget) : null,
    }),
  });
  const data = await resp.json();
  if (!resp.ok) {
    showFamilyFeedback(data.detail || "Could not add member.");
    return;
  }
  renderFamilyLedger(data.ledger);
  showFamilyFeedback(`Added ${data.nickname} (${data.diet}).`, true);
}

async function addFamilyItem() {
  if (!state.familyCode) return;
  const actorId = document.getElementById("fam-actor").value;
  const dishId = document.getElementById("fam-dish-id").value.trim();
  const qty = Number(document.getElementById("fam-qty").value || 1);
  const checks = Array.from(document.querySelectorAll(".fam-ben-chk:checked")).map((c) => c.value);
  const resp = await fetch(`/api/family/tables/${encodeURIComponent(state.familyCode)}/items`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      member_id: actorId,
      dish_id: dishId,
      quantity: qty,
      beneficiary_member_ids: checks.length ? checks : [actorId],
    }),
  });
  const data = await resp.json();
  if (!resp.ok) {
    showFamilyFeedback(data.detail || "Conflict detected.");
    return;
  }
  renderFamilyLedger(data.ledger);
  showFamilyFeedback("Dish added cleanly after verifying all family constraints!", true);
}

async function approveFamilyMember(memberId) {
  const resp = await fetch(`/api/family/tables/${encodeURIComponent(state.familyCode)}/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ member_id: memberId }),
  });
  const data = await resp.json();
  if (resp.ok) renderFamilyLedger(data);
}

async function placeFamilyOrder(confirmHighValue) {
  const resp = await fetch(`/api/family/tables/${encodeURIComponent(state.familyCode)}/place`, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({ confirm_high_value: confirmHighValue }),
  });
  const data = await resp.json();
  if (!resp.ok) {
    showFamilyFeedback(data.detail || "Could not place family order.");
    return;
  }
  renderFamilyLedger(data.ledger);
  renderOrder(data.order);
  showFamilyFeedback(`Family order ${data.order.id} placed!`, true);
}

function renderFamilyLedger(ledger) {
  state.familyLedger = ledger;
  document.getElementById("family-share-badge").textContent = `${ledger.share_code} (${ledger.status})`;

  const actorSel = document.getElementById("fam-actor");
  actorSel.innerHTML = ledger.members
    .map((m) => `<option value="${esc(m.id)}">${esc(m.nickname)} (${esc(m.diet)})</option>`)
    .join("");

  const benRow = document.getElementById("fam-beneficiaries");
  benRow.innerHTML =
    `<span class="muted">Share with:</span>` +
    ledger.members
      .map(
        (m) =>
          `<label><input type="checkbox" class="fam-ben-chk" value="${esc(m.id)}" checked /> ${esc(m.nickname)}</label>`
      )
      .join("");

  const ledgerEl = document.getElementById("family-ledger");
  const membersHtml = ledger.members
    .map((m) => {
      const budgetFlag = m.over_sub_budget ? `<span class="error-text">OVER SUB-BUDGET</span>` : "Within limit";
      return `
        <div class="ledger-member">
          <div class="row" style="justify-content:space-between;">
            <strong>${esc(m.nickname)} ${m.is_host ? "(Host)" : ""}</strong>
            <span>${esc(m.total_share_display)}</span>
          </div>
          <div class="muted">Diet: ${esc(m.diet)} | Allergens: ${esc(m.allergens.join(", ") || "none")} | Max spice: ${m.max_spice} | ${budgetFlag}</div>
          <div class="row" style="justify-content:space-between; margin-top:6px;">
            <span class="status-pill">${m.approved ? "Approved" : "Pending approval"}</span>
            ${ledger.status === "OPEN" && !m.approved ? `<button class="btn tiny success" onclick="approveFamilyMember('${esc(m.id)}')">Approve Share</button>` : ""}
          </div>
        </div>
      `;
    })
    .join("");

  ledgerEl.innerHTML = `
    <div><strong>${esc(ledger.title)}</strong> (${esc(ledger.city)}) — Version ${ledger.version}</div>
    <div>Subtotal: ₹${(ledger.subtotal_paise / 100).toFixed(2)} | 5% GST: ₹${(ledger.gst_paise / 100).toFixed(2)} | Delivery: ₹${(ledger.delivery_fee_paise / 100).toFixed(2)}</div>
    <div><strong>Grand Total: ${esc(ledger.grand_total_display)}</strong></div>
    ${membersHtml}
    ${
      ledger.status === "OPEN"
        ? `<button class="btn primary" onclick="placeFamilyOrder(${Boolean(ledger.requires_high_value_confirm)})">
            ${ledger.requires_high_value_confirm ? "Host Confirm High-Value (>₹2,000) & Place" : "Host Place Family Order"}
           </button>`
        : `<div class="status-pill">Order ${esc(ledger.order_id)} Placed</div>`
    }
  `;
}

window.addEventListener("DOMContentLoaded", async () => {
  await loadProfile();
  if (state.familyCode) {
    switchTab("family");
    document.getElementById("fam-code-input").value = state.familyCode;
    await loadFamilyTable();
  }
});
