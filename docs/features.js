/* STORM PRINT RADAR 2.4.0 - Profiles, Watchlist, Price Alerts, Price History, Presets & UX */
(function () {
  "use strict";

  const API_BASE =
    typeof window.STORM_API_BASE === "string"
      ? window.STORM_API_BASE
      : window.location.origin;

  const ws = {
    authenticated: false,
    user: null,
    favorites: new Set(),
    alerts: [],
    specs: [],
    presets: [],
    activeProfileTab: "account",
  };

  function app() {
    return window.stormApp || {};
  }

  function toast(msg, type = "info") {
    if (app().showToast) app().showToast(msg, type);
  }

  function esc(str) {
    if (app().escapeHtml) return app().escapeHtml(str);
    return String(str || "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function fmtPrice(v) {
    if (app().formatPrice) return app().formatPrice(v);
    return Number(v || 0).toLocaleString("ru-RU") + " ₽";
  }

  function safeHttpUrl(raw) {
    const s = String(raw || "").trim();
    return /^https?:\/\//i.test(s) ? s : "";
  }

  function showInputDialog(title, labelText, defaultValue) {
    return new Promise((resolve) => {
      const overlay = document.createElement("div");
      overlay.className = "modal-backdrop open";
      overlay.setAttribute("role", "dialog");
      overlay.setAttribute("aria-modal", "true");
      overlay.style.zIndex = "1100";
      overlay.innerHTML = `
        <div class="modal-window" style="max-width:440px;">
          <div class="modal-header">
            <div class="modal-title"><span>${esc(title)}</span></div>
            <button type="button" class="modal-close-btn" data-dlg-cancel aria-label="Закрыть">&times;</button>
          </div>
          <div class="modal-body">
            <div class="profile-field">
              <label>${esc(labelText)}</label>
              <input type="text" class="storm-input" data-dlg-input value="${esc(defaultValue || "")}" maxlength="120" style="width:100%;">
            </div>
          </div>
          <div class="modal-footer">
            <button type="button" class="storm-btn storm-btn-secondary" data-dlg-cancel>Отмена</button>
            <button type="button" class="storm-btn storm-btn-primary" data-dlg-ok>Сохранить</button>
          </div>
        </div>
      `;
      const input = overlay.querySelector("[data-dlg-input]");
      const cleanup = (val) => {
        document.removeEventListener("keydown", onKey, true);
        overlay.remove();
        resolve(val);
      };
      const onKey = (e) => {
        if (e.key === "Escape") {
          e.stopPropagation();
          cleanup(null);
        } else if (e.key === "Enter" && document.activeElement === input) {
          e.preventDefault();
          e.stopPropagation();
          const v = input.value.trim();
          cleanup(v || null);
        }
      };
      overlay.querySelectorAll("[data-dlg-cancel]").forEach(b => b.addEventListener("click", () => cleanup(null)));
      overlay.querySelector("[data-dlg-ok]").addEventListener("click", () => cleanup(input.value.trim() || null));
      overlay.addEventListener("click", (e) => { if (e.target === overlay) cleanup(null); });
      document.addEventListener("keydown", onKey, true);
      document.body.appendChild(overlay);
      setTimeout(() => { input.focus(); input.select(); }, 10);
    });
  }

  // =========================================================================
  // 1. COLLAPSIBLE LOGISTICS & SUBCATEGORIES DEFAULTS
  // =========================================================================
  function initCollapsiblePanels() {
    // Subcategories default collapsed so products are visible immediately above the fold
    const subWrap = document.getElementById("subcatCollapsibleWrapper");
    const subBtnText = document.getElementById("btnToggleSubcatsText");
    if (subWrap && subWrap.classList.contains("is-collapsed") && subBtnText) {
      subBtnText.textContent = "Показать типы";
    }

    // Logistics panel toggle
    const logiWrap = document.getElementById("logisticsCollapsibleWrapper");
    const logiHeader = document.getElementById("logisticsHeaderToggle");
    const logiBtn = document.getElementById("btnToggleLogistics");
    const logiBtnText = document.getElementById("btnToggleLogisticsText");

    const setLogiCollapsed = (collapsed) => {
      if (!logiWrap) return;
      logiWrap.classList.toggle("is-collapsed", collapsed);
      if (logiBtn) logiBtn.setAttribute("aria-expanded", collapsed ? "false" : "true");
      if (logiBtnText) logiBtnText.textContent = collapsed ? "Настроить маршрут" : "Свернуть";
      try { localStorage.setItem("storm_logi_collapsed", collapsed ? "1" : "0"); } catch (_) {}
    };

    if (logiHeader) {
      const toggleFn = (e) => {
        if (e && e.target && e.target.closest("#btnToggleLogistics")) {
          // handled once
        }
        setLogiCollapsed(!logiWrap.classList.contains("is-collapsed"));
      };
      logiHeader.addEventListener("click", (e) => {
        if (e.target.closest("#btnToggleLogistics")) return;
        toggleFn(e);
      });
      if (logiBtn) {
        logiBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          toggleFn(e);
        });
      }
      // Restore saved state only if user explicitly expanded it or already has city/deadline
      const saved = localStorage.getItem("storm_logi_collapsed");
      const st = app().state || {};
      if (saved === "0" || st.destCity || st.deadlineDate) {
        setLogiCollapsed(false);
      } else {
        setLogiCollapsed(true);
      }
    }
  }

  function updateLogisticsCompactSummary() {
    const el = document.getElementById("logisticsCompactSummary");
    const st = app().state || {};
    if (!el) return;
    const city = st.destLabel || st.destCity || "";
    const dl = st.deadlineDate || "";
    if (!city && !dl) {
      el.textContent = "Город не выбран - без ограничения срока";
      return;
    }
    const parts = [];
    if (city) parts.push(`Доставка: ${city}`);
    if (dl) parts.push(`до ${dl}`);
    if (st.allowExpress) parts.push("Авиа-экспресс");
    el.textContent = parts.join(" | ");
  }

  // =========================================================================
  // 2. ACTIVE FILTER PILLS BAR
  // =========================================================================
  function renderActiveFilterPills() {
    const bar = document.getElementById("activeFiltersBar");
    const container = document.getElementById("activeFilterPills");
    const st = app().state;
    if (!bar || !container || !st) return;

    updateLogisticsCompactSummary();

    const pills = [];
    const catNames = {
      computers_laptops: "ПК, Ноутбуки и Серверы",
      pc_components: "Комплектующие ПК",
      printing_tech: "Печатающая техника",
      consumables: "Расходные материалы",
      parts_zip: "ЗИП печати и оргтехники",
    };

    if (st.searchQuery && st.searchQuery.trim()) {
      pills.push({ key: "q", label: `Поиск: ${st.searchQuery.trim()}` });
    }
    if (st.activeCategory && st.activeCategory !== "all") {
      pills.push({ key: "cat", label: `Категория: ${catNames[st.activeCategory] || st.activeCategory}` });
    }
    if (st.activeSubcategory && st.activeSubcategory !== "all") {
      pills.push({ key: "sub", label: `Тип: ${st.activeSubcategory}` });
    }
    if (st.activeBrand && st.activeBrand !== "all") {
      pills.push({ key: "brand", label: `Бренд: ${st.activeBrand}` });
    }
    if (st.activeSupplier && st.activeSupplier !== "all") {
      const sup = (st.sources || []).find(s => s.id === st.activeSupplier);
      pills.push({ key: "supplier", label: `Поставщик: ${sup ? sup.name : st.activeSupplier}` });
    }
    if (st.priceMin) pills.push({ key: "priceMin", label: `Цена от ${fmtPrice(st.priceMin)}` });
    if (st.priceMax) pills.push({ key: "priceMax", label: `Цена до ${fmtPrice(st.priceMax)}` });
    if (st.destCity) pills.push({ key: "dest", label: `Город: ${st.destLabel || st.destCity}` });
    if (st.deadlineDate) pills.push({ key: "deadline", label: `Срок до: ${st.deadlineDate}` });
    const tg = st.toggles || {};
    if (tg.inStock) pills.push({ key: "inStock", label: "В наличии" });
    if (tg.cardPay) pills.push({ key: "cardPay", label: "Карта / СБП" });
    if (tg.vatEdo) pills.push({ key: "vatEdo", label: "НДС 20% + ЭДО" });
    if (tg.deferral) pills.push({ key: "deferral", label: "Отсрочка" });
    if (tg.fastDelivery) pills.push({ key: "fast", label: "Доставка до 24ч" });
    if (tg.oemOnly) pills.push({ key: "oem", label: "Оригинал OEM" });
    if (tg.compatOnly) pills.push({ key: "compat", label: "Совместимые / ЗИП" });
    if (tg.liveOnly) pills.push({ key: "live", label: "Живой парсинг" });
    if (st.favoritesOnly) pills.push({ key: "fav", label: "Избранное" });
    if (st.priceDropOnly) pills.push({ key: "drop", label: "Снижение цены" });
    if (st.bulkOemList && st.bulkOemList.length) {
      pills.push({ key: "bulk", label: `Пакет OEM (${st.bulkOemList.length})` });
    }

    if (!pills.length) {
      bar.style.display = "none";
      return;
    }

    bar.style.display = "flex";
    container.innerHTML = pills.map(p => `
      <span class="active-filter-pill">
        <span>${esc(p.label)}</span>
        <button type="button" data-clear-filter="${p.key}" title="Снять фильтр">&times;</button>
      </span>
    `).join("");

    container.querySelectorAll("[data-clear-filter]").forEach(btn => {
      btn.onclick = () => clearSingleFilter(btn.getAttribute("data-clear-filter"));
    });
  }

  function clearSingleFilter(key) {
    const st = app().state;
    if (!st) return;
    if (key === "q") { st.searchQuery = ""; const el = document.getElementById("searchInput"); if (el) el.value = ""; }
    if (key === "cat") { st.activeCategory = "all"; st.activeSubcategory = "all"; document.querySelectorAll(".cat-tab-btn").forEach(b => b.classList.toggle("active", b.dataset.cat === "all")); }
    if (key === "sub") { st.activeSubcategory = "all"; }
    if (key === "brand") { st.activeBrand = "all"; const el = document.getElementById("filterBrand"); if (el) el.value = "all"; }
    if (key === "supplier") { st.activeSupplier = "all"; const el = document.getElementById("filterSupplier"); if (el) el.value = "all"; }
    if (key === "priceMin") { st.priceMin = ""; const el = document.getElementById("priceMin"); if (el) el.value = ""; }
    if (key === "priceMax") { st.priceMax = ""; const el = document.getElementById("priceMax"); if (el) el.value = ""; }
    if (key === "dest") { st.destCity = ""; st.destLabel = ""; const el = document.getElementById("destCityInput"); if (el) el.value = ""; }
    if (key === "deadline") { st.deadlineDate = ""; const el = document.getElementById("deadlineDateInput"); if (el) el.value = ""; }
    if (key === "inStock") { st.toggles.inStock = false; syncChip("chkInStock", "toggleInStock", false); }
    if (key === "cardPay") { st.toggles.cardPay = false; syncChip("chkCardPay", "toggleCardPay", false); }
    if (key === "vatEdo") { st.toggles.vatEdo = false; syncChip("chkVatEdo", "toggleVatEdo", false); }
    if (key === "deferral") { st.toggles.deferral = false; syncChip("chkDeferral", "toggleDeferral", false); }
    if (key === "fast") { st.toggles.fastDelivery = false; syncChip("chkFastDelivery", "toggleFastDelivery", false); }
    if (key === "oem") { st.toggles.oemOnly = false; syncChip("chkOemOnly", "toggleOemOnly", false); }
    if (key === "compat") { st.toggles.compatOnly = false; syncChip("chkCompatOnly", "toggleCompatOnly", false); }
    if (key === "live") { st.toggles.liveOnly = false; syncChip("chkLiveOnly", "toggleLiveOnly", false); }
    if (key === "fav") { st.favoritesOnly = false; syncChip("chkFavoritesOnly", "toggleFavoritesOnly", false); }
    if (key === "drop") { st.priceDropOnly = false; syncChip("chkPriceDrop", "togglePriceDrop", false); }
    if (key === "bulk") { st.bulkOemList = []; }
    app().fetchCatalog({ resetPage: true });
  }

  function syncChip(chkId, chipId, val) {
    const chk = document.getElementById(chkId);
    const chip = document.getElementById(chipId);
    if (chk) chk.checked = val;
    if (chip) chip.classList.toggle("active", val);
  }

  // =========================================================================
  // 3. PROFILE, AUTH, FAVORITES, ALERTS, SAVED SPECS & PRESETS
  // =========================================================================
  async function loadWorkspaceState() {
    try {
      const r = await fetch(`${API_BASE}/api/auth/me`);
      if (!r.ok) return;
      const d = await r.json();
      ws.authenticated = Boolean(d.authenticated);
      ws.user = d.user || null;
      ws.favorites = new Set(d.favorites || []);
      ws.alerts = d.alerts || [];
      ws.specs = d.specs || [];
      ws.presets = d.presets || [];
      updateWorkspaceBadges();
      refreshCardFavButtons();
    } catch (_) {}
  }

  function updateWorkspaceBadges() {
    const favBadge = document.getElementById("favoritesCountBadge");
    if (favBadge) favBadge.textContent = String(ws.favorites.size);

    const profLbl = document.getElementById("headerProfileLabel");
    if (profLbl) profLbl.textContent = ws.authenticated && ws.user ? ws.user.username : "Кабинет";

    const triggered = ws.alerts.filter(a => a.triggered).length;
    const dot = document.getElementById("headerAlertDot");
    if (dot) {
      dot.style.display = triggered > 0 ? "inline-flex" : "none";
      dot.textContent = String(triggered);
    }

    const ac = document.getElementById("profileAlertsCount");
    const sc = document.getElementById("profileSpecsCount");
    const pc = document.getElementById("profilePresetsCount");
    if (ac) ac.textContent = String(ws.alerts.length);
    if (sc) sc.textContent = String(ws.specs.length);
    if (pc) pc.textContent = String(ws.presets.length);
  }

  function isFavorite(itemId) {
    return ws.favorites.has(itemId);
  }

  function refreshCardFavButtons() {
    document.querySelectorAll("[data-fav-id]").forEach(btn => {
      const id = btn.getAttribute("data-fav-id");
      const active = ws.favorites.has(id);
      btn.classList.toggle("is-fav", active);
      btn.title = active ? "Убрать из избранного" : "Добавить в избранное";
    });
  }

  async function toggleFavorite(itemId, evt) {
    if (evt) evt.stopPropagation();
    if (!itemId) return;
    const wasFav = ws.favorites.has(itemId);
    if (wasFav) ws.favorites.delete(itemId);
    else ws.favorites.add(itemId);
    updateWorkspaceBadges();
    refreshCardFavButtons();

    try {
      const r = await fetch(`${API_BASE}/api/favorites/toggle`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ item_id: itemId }),
      });
      if (r.ok) {
        const d = await r.json();
        ws.favorites = new Set(d.favorites || []);
        updateWorkspaceBadges();
        refreshCardFavButtons();
        toast(d.favorited ? "Добавлено в избранное" : "Удалено из избранного", "info");
        if (app().state && app().state.favoritesOnly) {
          app().fetchCatalog({ resetPage: true });
        }
      }
    } catch (_) {}
  }

  // =========================================================================
  // 4. PRICE HISTORY SPARKLINE + ALERT CREATOR INSIDE DETAIL MODAL
  // =========================================================================
  async function onDetailOpened(item) {
    const body = document.getElementById("modalDetailBody");
    if (!body || !item) return;

    const existing = document.getElementById("detailAnalyticsStrip");
    if (existing) existing.remove();

    const strip = document.createElement("div");
    strip.id = "detailAnalyticsStrip";
    strip.className = "detail-analytics-strip";
    const suggestedTarget = Math.max(10, Math.round(Number(item.price_rub || 1000) * 0.92));

    strip.innerHTML = `
      <div class="detail-widget-box">
        <div class="detail-widget-title">
          <span>Динамика цены (история мониторинга)</span>
          <span id="sparkDeltaBadge" class="tabular-nums">Загрузка...</span>
        </div>
        <div id="sparklineContainer" style="min-height: 54px; display: flex; align-items: center; color: var(--storm-text-secondary); font-size: 12px;">
          Загрузка истории цен из SQLite...
        </div>
        <div id="sparklineMeta" class="sparkline-meta tabular-nums"></div>
      </div>
      <div class="detail-widget-box">
        <div class="detail-widget-title">
          <span>Ценовой алерт (уведомить при снижении)</span>
        </div>
        <div style="font-size: 12px; color: var(--storm-text-secondary); margin-bottom: 8px;">
          Текущая цена: <strong>${fmtPrice(item.price_rub)}</strong>. Укажите целевую цену:
        </div>
        <div class="alert-create-row">
          <input type="number" id="alertTargetInput" class="storm-input" value="${suggestedTarget}" min="1" step="10" placeholder="Целевая цена, ₽">
          <button type="button" id="btnCreatePriceAlert" class="storm-btn storm-btn-primary storm-btn-sm">Следить</button>
        </div>
      </div>
    `;

    const topGrid = body.querySelector(".detail-top-grid");
    if (topGrid && topGrid.nextSibling) {
      body.insertBefore(strip, topGrid.nextSibling);
    } else {
      body.appendChild(strip);
    }

    const btnAlert = document.getElementById("btnCreatePriceAlert");
    if (btnAlert) {
      btnAlert.onclick = async () => {
        const inp = document.getElementById("alertTargetInput");
        const target = Number(inp ? inp.value : 0);
        if (!target || target <= 0) {
          toast("Укажите целевую цену больше 0", "warning");
          return;
        }
        const r = await fetch(`${API_BASE}/api/alerts/create`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            item_id: item.id,
            oem_part: item.oem_part || "",
            title: item.title || "",
            target_price_rub: target,
            current_price_rub: item.price_rub || 0,
          }),
        });
        if (r.ok) {
          await loadWorkspaceState();
          toast(`Алерт создан: уведомим при цене <= ${fmtPrice(target)}`, "success");
        }
      };
    }

    // Fetch price history from SQLite
    try {
      const qs = new URLSearchParams({ id: item.id, oem: item.oem_part || "" });
      const r = await fetch(`${API_BASE}/api/price-history?${qs.toString()}`);
      if (!r.ok) return;
      const d = await r.json();
      const hist = d.history || [];
      renderSparkline(hist, item.price_rub);
    } catch (_) {}
  }

  function renderSparkline(history, currentPrice) {
    const box = document.getElementById("sparklineContainer");
    const meta = document.getElementById("sparklineMeta");
    const badge = document.getElementById("sparkDeltaBadge");
    if (!box) return;

    const pts = history.length ? history : [{ price_rub: Number(currentPrice || 0), recorded_at: new Date().toISOString() }];
    const vals = pts.map(p => Number(p.price_rub || 0)).filter(v => v > 0);
    if (!vals.length) {
      box.textContent = "Недостаточно данных";
      return;
    }
    const minV = Math.min(...vals);
    const maxV = Math.max(...vals);
    const firstV = vals[0];
    const lastV = vals[vals.length - 1];
    const diff = lastV - firstV;
    const pct = firstV > 0 ? ((diff / firstV) * 100).toFixed(1) : "0.0";

    if (badge) {
      if (diff < -1) {
        badge.style.color = "var(--storm-success)";
        badge.textContent = `${pct}% (${fmtPrice(diff)})`;
      } else if (diff > 1) {
        badge.style.color = "var(--storm-danger)";
        badge.textContent = `+${pct}% (+${fmtPrice(diff)})`;
      } else {
        badge.style.color = "var(--storm-accent-text)";
        badge.textContent = `Стабильно (${vals.length} точек)`;
      }
    }

    const w = 320;
    const h = 50;
    const pad = 6;
    const span = Math.max(1, maxV - minV);
    const coords = vals.map((v, i) => {
      const x = vals.length === 1 ? w / 2 : pad + (i / (vals.length - 1)) * (w - pad * 2);
      const y = h - pad - ((v - minV) / span) * (h - pad * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });

    const linePath = vals.length === 1
      ? `<line x1="${pad}" y1="${h / 2}" x2="${w - pad}" y2="${h / 2}" stroke="var(--storm-accent)" stroke-width="2" stroke-dasharray="4 3"/>`
      : `<polyline fill="none" stroke="var(--storm-accent)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" points="${coords.join(" ")}"/>`;

    const lastPt = coords[coords.length - 1].split(",");
    box.innerHTML = `
      <svg class="sparkline-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
        ${linePath}
        <circle cx="${lastPt[0]}" cy="${lastPt[1]}" r="3.5" fill="var(--storm-cyan)"/>
      </svg>
    `;
    if (meta) {
      meta.innerHTML = `<span>Мин: ${fmtPrice(minV)}</span><span>Макс: ${fmtPrice(maxV)}</span><span>Снимков: ${vals.length}</span>`;
    }
  }

  // =========================================================================
  // 5. PER-SOURCE REFRESH & PROBE ALL 109 SOURCES
  // =========================================================================
  async function refreshSingleSource(supplierId, btnEl) {
    if (!supplierId) return;
    if (btnEl) {
      btnEl.classList.add("is-busy");
      btnEl.textContent = "...";
    }
    try {
      const r = await fetch(`${API_BASE}/api/sources/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ supplier_id: supplierId }),
      });
      const d = await r.json();
      if (d.ok) {
        const src = d.source;
        if (src && app().state && Array.isArray(app().state.sources)) {
          const idx = app().state.sources.findIndex(s => s.id === supplierId);
          if (idx >= 0) {
            app().state.sources[idx] = {
              ...src,
              url: src.website || src.url || "",
              group: src.group_label || src.group || "",
            };
          }
        }
        toast(`${src ? src.name : supplierId}: загружено ${d.live_fetched || 0} поз. (новых ${d.added || 0}, обновлено ${d.updated || 0})`, "success");
        if (app().openSourcesModal) app().openSourcesModal();
        if ((d.added || 0) > 0 || (d.updated || 0) > 0) {
          app().fetchCatalog({ resetPage: false, preserveScroll: true });
        }
      } else {
        toast(d.message || "Ошибка обновления источника", "warning");
      }
    } catch (e) {
      toast("Сетевая ошибка при обновлении источника", "warning");
    } finally {
      if (btnEl) {
        btnEl.classList.remove("is-busy");
        btnEl.textContent = "Обновить";
      }
    }
  }

  async function probeAllSources() {
    toast("Запущена полная проверка доступности и обновление всех 109 источников РФ...", "info");
    try {
      await fetch(`${API_BASE}/api/sources/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ supplier_id: "all" }),
      });
    } catch (_) {}
  }

  // =========================================================================
  // 6. PROFILE / AUTH / ALERTS / SAVED SPECS / PRESETS MODAL
  // =========================================================================
  function openProfileModal(initialTab) {
    if (initialTab) ws.activeProfileTab = initialTab;
    const modal = document.getElementById("modalProfile");
    if (!modal) return;
    loadWorkspaceState().then(() => {
      renderProfileModalContent();
      if (app().openModal) app().openModal("modalProfile");
    });
  }

  function renderProfileModalContent() {
    const tabs = document.querySelectorAll("[data-profile-tab]");
    tabs.forEach(t => {
      t.classList.toggle("active", t.getAttribute("data-profile-tab") === ws.activeProfileTab);
      t.onclick = () => {
        ws.activeProfileTab = t.getAttribute("data-profile-tab") || "account";
        renderProfileModalContent();
      };
    });

    const box = document.getElementById("modalProfileContent");
    if (!box) return;

    if (ws.activeProfileTab === "account") {
      if (ws.authenticated && ws.user) {
        const u = ws.user;
        box.innerHTML = `
          <div class="profile-card">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
              <div>
                <h4 style="margin:0;">${esc(u.username)} <span class="version-badge">${esc(u.role)}</span></h4>
                <div style="font-size:12px; color:var(--storm-text-secondary); margin-top:2px;">${esc(u.email)}</div>
              </div>
              <button type="button" id="btnLogoutProfile" class="storm-btn storm-btn-outline storm-btn-sm">Выйти</button>
            </div>
            <div class="profile-grid-2">
              <div class="profile-field">
                <label>Имя / Контактное лицо</label>
                <input id="profUsername" class="storm-input" value="${esc(u.username)}">
              </div>
              <div class="profile-field">
                <label>Город доставки по умолчанию</label>
                <input id="profCity" class="storm-input" value="${esc(u.default_city || "Москва")}">
              </div>
              <div class="profile-field">
                <label>Организация (для экспорта XLSX / КП)</label>
                <input id="profCompany" class="storm-input" value="${esc(u.company_name || "")}" placeholder="ООО «Компания»">
              </div>
              <div class="profile-field">
                <label>ИНН организации</label>
                <input id="profInn" class="storm-input" value="${esc(u.company_inn || "")}" placeholder="7700000000">
              </div>
            </div>
            <div style="display:flex; gap:10px; align-items:center; margin-top:8px;">
              <button type="button" id="btnSaveProfile" class="storm-btn storm-btn-primary">Сохранить настройки профиля</button>
              <button type="button" id="btnApplyProfileCity" class="storm-btn storm-btn-secondary">Применить город доставки</button>
            </div>
          </div>
        `;
        document.getElementById("btnLogoutProfile").onclick = async () => {
          await fetch(`${API_BASE}/api/auth/logout`, { method: "POST" });
          await loadWorkspaceState();
          renderProfileModalContent();
          toast("Вы вышли из профиля (активен локальный гостевой режим)", "info");
        };
        document.getElementById("btnSaveProfile").onclick = async () => {
          const r = await fetch(`${API_BASE}/api/profile/update`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              username: document.getElementById("profUsername").value,
              default_city: document.getElementById("profCity").value,
              company_name: document.getElementById("profCompany").value,
              company_inn: document.getElementById("profInn").value,
              preferred_theme: (app().state && app().state.theme) || "LANTA",
            }),
          });
          if (r.ok) {
            await loadWorkspaceState();
            renderProfileModalContent();
            toast("Настройки профиля сохранены", "success");
          }
        };
        document.getElementById("btnApplyProfileCity").onclick = () => {
          const city = document.getElementById("profCity").value.trim();
          if (city && app().state) {
            app().state.destCity = city;
            app().state.destLabel = city;
            const inp = document.getElementById("destCityInput");
            if (inp) inp.value = city;
            app().closeModal("modalProfile");
            app().fetchCatalog({ resetPage: true });
          }
        };
      } else {
        box.innerHTML = `
          <div style="font-size:12.5px; color:var(--storm-text-secondary); margin-bottom:12px;">
            Локально вы можете пользоваться избранным, алертами и сохранением спецификаций сразу в гостевом режиме. Войдите или создайте профиль, чтобы разделять рабочие пространства сотрудников и подставлять реквизиты компании в XLSX.
          </div>
          <div class="profile-grid-2">
            <div class="profile-card">
              <h4>Вход в профиль</h4>
              <div class="profile-field"><label>Email</label><input id="loginEmail" type="email" class="storm-input" placeholder="buyer@company.ru"></div>
              <div class="profile-field"><label>Пароль</label><input id="loginPass" type="password" class="storm-input" placeholder="Минимум 6 символов"></div>
              <button type="button" id="btnDoLogin" class="storm-btn storm-btn-primary" style="width:100%;">Войти</button>
            </div>
            <div class="profile-card">
              <h4>Регистрация нового профиля</h4>
              <div class="profile-field"><label>Имя</label><input id="regName" class="storm-input" placeholder="Иван Петров"></div>
              <div class="profile-field"><label>Email</label><input id="regEmail" type="email" class="storm-input" placeholder="buyer@company.ru"></div>
              <div class="profile-field"><label>Пароль (от 6 символов)</label><input id="regPass" type="password" class="storm-input" placeholder="Пароль"></div>
              <div class="profile-field"><label>Компания / ИНН (опц.)</label><input id="regCompany" class="storm-input" placeholder="ООО «Альфа»"></div>
              <button type="button" id="btnDoRegister" class="storm-btn storm-btn-secondary" style="width:100%;">Создать профиль</button>
            </div>
          </div>
        `;
        document.getElementById("btnDoLogin").onclick = async () => {
          const r = await fetch(`${API_BASE}/api/auth/login`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              email: document.getElementById("loginEmail").value,
              password: document.getElementById("loginPass").value,
            }),
          });
          const d = await r.json();
          if (d.ok) {
            await loadWorkspaceState();
            renderProfileModalContent();
            toast(`Добро пожаловать, ${d.user.username}!`, "success");
          } else {
            toast(d.message || "Ошибка входа", "warning");
          }
        };
        document.getElementById("btnDoRegister").onclick = async () => {
          const r = await fetch(`${API_BASE}/api/auth/register`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              username: document.getElementById("regName").value,
              email: document.getElementById("regEmail").value,
              password: document.getElementById("regPass").value,
              company_name: document.getElementById("regCompany").value,
              default_city: (app().state && app().state.destCity) || "Москва",
            }),
          });
          const d = await r.json();
          if (d.ok) {
            await loadWorkspaceState();
            renderProfileModalContent();
            toast(`Профиль «${d.user.username}» создан!`, "success");
          } else {
            toast(d.message || "Ошибка регистрации", "warning");
          }
        };
      }
      return;
    }

    if (ws.activeProfileTab === "alerts") {
      if (!ws.alerts.length) {
        box.innerHTML = `<div class="profile-card" style="text-align:center; padding:28px;">Ценовых алертов пока нет. Откройте карточку любого товара и нажмите «Следить», чтобы получать сигнал при падении цены.</div>`;
        return;
      }
      box.innerHTML = `<div class="workspace-list">` + ws.alerts.map(a => `
        <div class="workspace-item-row ${a.triggered ? "alert-triggered" : ""}">
          <div>
            <div style="font-weight:700; font-size:13px;">${esc(a.title || a.oem_part)}</div>
            <div style="font-size:12px; color:var(--storm-text-secondary); margin-top:2px;">
              Цель: <strong><= ${fmtPrice(a.target_price_rub)}</strong> | Текущая: <strong>${fmtPrice(a.last_seen_price)}</strong>
              ${a.triggered ? ' | <span style="color:var(--storm-success); font-weight:700;">ЦЕЛЬ ДОСТИГНУТА</span>' : ""}
            </div>
          </div>
          <button type="button" class="storm-btn storm-btn-outline storm-btn-sm" data-del-alert="${esc(a.id)}">Удалить</button>
        </div>
      `).join("") + `</div>`;
      box.querySelectorAll("[data-del-alert]").forEach(btn => {
        btn.onclick = async () => {
          await fetch(`${API_BASE}/api/alerts/delete`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: Number(btn.getAttribute("data-del-alert")) }),
          });
          await loadWorkspaceState();
          renderProfileModalContent();
        };
      });
      return;
    }

    if (ws.activeProfileTab === "specs") {
      if (!ws.specs.length) {
        box.innerHTML = `<div class="profile-card" style="text-align:center; padding:28px;">Сохраненных спецификаций нет. Соберите позиции в Спецификации и нажмите «Сохранить в кабинет».</div>`;
        return;
      }
      box.innerHTML = `<div class="workspace-list">` + ws.specs.map(sp => `
        <div class="workspace-item-row">
          <div>
            <div style="font-weight:700; font-size:13.5px;">${esc(sp.name)}</div>
            <div style="font-size:12px; color:var(--storm-text-secondary); margin-top:2px;">
              Позиций: ${sp.items.length} | Итого: <strong>${fmtPrice(sp.total_rub)}</strong> ${sp.dest_city ? `| ${esc(sp.dest_city)}` : ""}
            </div>
          </div>
          <div style="display:flex; gap:6px;">
            <button type="button" class="storm-btn storm-btn-primary storm-btn-sm" data-load-spec="${esc(sp.id)}">Загрузить</button>
            <button type="button" class="storm-btn storm-btn-outline storm-btn-sm" data-del-spec="${esc(sp.id)}">Удалить</button>
          </div>
        </div>
      `).join("") + `</div>`;
      box.querySelectorAll("[data-load-spec]").forEach(btn => {
        btn.onclick = () => {
          const sp = ws.specs.find(x => x.id === Number(btn.getAttribute("data-load-spec")));
          if (sp && app().state) {
            app().state.cart = JSON.parse(JSON.stringify(sp.items || []));
            localStorage.setItem("storm_print_radar_cart", JSON.stringify(app().state.cart));
            if (app().updateCartBadge) app().updateCartBadge();
            app().closeModal("modalProfile");
            app().openCartModal();
            toast(`Спецификация «${sp.name}» загружена`, "success");
          }
        };
      });
      box.querySelectorAll("[data-del-spec]").forEach(btn => {
        btn.onclick = async () => {
          await fetch(`${API_BASE}/api/specs/delete`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: Number(btn.getAttribute("data-del-spec")) }),
          });
          await loadWorkspaceState();
          renderProfileModalContent();
        };
      });
      return;
    }

    if (ws.activeProfileTab === "presets") {
      if (!ws.presets.length) {
        box.innerHTML = `<div class="profile-card" style="text-align:center; padding:28px;">Сохраненных фильтров нет. Выберите нужные фильтры и нажмите «Сохранить фильтр».</div>`;
        return;
      }
      box.innerHTML = `<div class="workspace-list">` + ws.presets.map(pr => `
        <div class="workspace-item-row">
          <div>
            <div style="font-weight:700; font-size:13.5px;">${esc(pr.name)}</div>
            <div style="font-size:11.5px; color:var(--storm-text-secondary); margin-top:2px;">${esc(JSON.stringify(pr.filters).slice(0, 120))}</div>
          </div>
          <div style="display:flex; gap:6px;">
            <button type="button" class="storm-btn storm-btn-primary storm-btn-sm" data-apply-preset="${esc(pr.id)}">Применить</button>
            <button type="button" class="storm-btn storm-btn-outline storm-btn-sm" data-del-preset="${esc(pr.id)}">Удалить</button>
          </div>
        </div>
      `).join("") + `</div>`;
      box.querySelectorAll("[data-apply-preset]").forEach(btn => {
        btn.onclick = () => {
          const pr = ws.presets.find(x => x.id === Number(btn.getAttribute("data-apply-preset")));
          if (pr && pr.filters && app().state) {
            Object.assign(app().state, pr.filters);
            app().closeModal("modalProfile");
            app().fetchCatalog({ resetPage: true });
            toast(`Фильтр «${pr.name}» применен`, "success");
          }
        };
      });
      box.querySelectorAll("[data-del-preset]").forEach(btn => {
        btn.onclick = async () => {
          await fetch(`${API_BASE}/api/presets/delete`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: Number(btn.getAttribute("data-del-preset")) }),
          });
          await loadWorkspaceState();
          renderProfileModalContent();
        };
      });
      return;
    }

    if (ws.activeProfileTab === "network") {
      const net = window.stormNet || { getMode: () => "same_origin", getApiBase: () => "" };
      const curMode = net.getMode();
      const curBase = net.getApiBase() || "";
      const modeTitle =
        curMode === "static_snapshot"
          ? "GitHub Pages (автономный снапшот каталога)"
          : curMode === "remote_api"
            ? `Внешний живой сервер API (${curBase})`
            : `Собственный сервер (${window.location.origin})`;
      const ghPagesBase = "https://lantaservice.github.io/STORM_PRINT_RADAR/";
      const shareUrl = curBase
        ? `${ghPagesBase}?api=${encodeURIComponent(curBase)}`
        : (window.location.origin.startsWith("https://") && !window.location.hostname.endsWith("github.io")
            ? `${ghPagesBase}?api=${encodeURIComponent(window.location.origin)}`
            : ghPagesBase);

      box.innerHTML = `
        <div class="profile-card" style="margin-bottom:14px;">
          <h4>Текущий режим работы</h4>
          <div style="font-size:13px; color:var(--storm-text-primary); margin-bottom:8px;"><strong>${esc(modeTitle)}</strong></div>
          <div style="font-size:12px; color:var(--storm-text-secondary); line-height:1.5;">
            Страница на GitHub Pages работает сразу без настройки по ежедневному снапшоту каталога.
            Чтобы включить живой веб-поиск, мгновенное обновление всех 109 источников и общие профили сотрудников в SQLite,
            подключите адрес своего развернутого сервера (VPS с HTTPS, Render или Cloudflare Tunnel).
          </div>
        </div>
        <div class="profile-grid-2">
          <div class="profile-card">
            <h4>Подключить живой сервер API</h4>
            <div class="profile-field">
              <label>HTTPS-адрес сервера STORM PRINT RADAR</label>
              <input id="netApiUrlInput" type="url" class="storm-input" value="${esc(curBase)}" placeholder="https://radar.company.ru или https://xxxx.trycloudflare.com">
            </div>
            <div id="netTestStatus" style="font-size:12px; min-height:20px; margin-bottom:10px; color:var(--storm-text-secondary);"></div>
            <div style="display:flex; gap:8px; flex-wrap:wrap;">
              <button type="button" id="btnNetTest" class="storm-btn storm-btn-secondary">Проверить</button>
              <button type="button" id="btnNetConnect" class="storm-btn storm-btn-primary">Подключить</button>
              ${curMode === "remote_api" ? `<button type="button" id="btnNetDisconnect" class="storm-btn storm-btn-secondary">Вернуть снапшот</button>` : ""}
            </div>
          </div>
          <div class="profile-card">
            <h4>Быстрая ссылка для команды</h4>
            <div style="font-size:12px; color:var(--storm-text-secondary); margin-bottom:8px;">
              Отправьте коллегам ссылку с параметром <code>?api=...</code>, чтобы их GitHub Pages автоматически подключился к вашему серверу:
            </div>
            <div class="profile-field">
              <input id="netShareUrlInput" type="text" class="storm-input" readonly value="${esc(shareUrl)}">
            </div>
            <button type="button" id="btnNetCopyShare" class="storm-btn storm-btn-secondary" style="width:100%;">Скопировать ссылку</button>
          </div>
        </div>
      `;

      const statusEl = document.getElementById("netTestStatus");
      const urlInp = document.getElementById("netApiUrlInput");
      document.getElementById("btnNetTest").onclick = async () => {
        if (!net.testBackendUrl) return;
        statusEl.textContent = "Проверка /api/health...";
        const res = await net.testBackendUrl(urlInp.value);
        if (res.ok) {
          const h = res.health || {};
          statusEl.style.color = "var(--storm-success)";
          statusEl.textContent = `Сервер доступен: ${h.app || "STORM PRINT RADAR"} ${h.version || ""} (${h.items || 0} поз., ${h.sources || 109} источников)`;
        } else {
          statusEl.style.color = "var(--storm-danger)";
          statusEl.textContent = res.message || "Сервер недоступен";
        }
      };
      document.getElementById("btnNetConnect").onclick = async () => {
        if (!net.testBackendUrl || !net.connectBackendUrl) return;
        statusEl.textContent = "Проверка перед подключением...";
        const res = await net.testBackendUrl(urlInp.value);
        if (res.ok) {
          net.connectBackendUrl(res.url);
        } else {
          statusEl.style.color = "var(--storm-danger)";
          statusEl.textContent = res.message || "Не удалось подключиться";
        }
      };
      const btnDisc = document.getElementById("btnNetDisconnect");
      if (btnDisc && net.disconnectBackend) {
        btnDisc.onclick = () => net.disconnectBackend();
      }
      document.getElementById("btnNetCopyShare").onclick = async () => {
        const val = document.getElementById("netShareUrlInput").value;
        try {
          await navigator.clipboard.writeText(val);
          toast("Ссылка скопирована в буфер обмена", "success");
        } catch (_) {
          toast("Скопируйте ссылку из поля выше", "info");
        }
      };
    }
  }

  // =========================================================================
  // 7. SAVE SPEC, CSV EXPORT, SAVE PRESET & KEYBOARD SHORTCUTS
  // =========================================================================
  function bindExtraActions() {
    const btnProf = document.getElementById("btnProfileModal");
    if (btnProf) btnProf.addEventListener("click", () => openProfileModal("account"));

    const btnProbeAll = document.getElementById("btnProbeAllSources");
    if (btnProbeAll) btnProbeAll.addEventListener("click", probeAllSources);

    const btnFavQuick = document.getElementById("btnFavoritesQuick");
    if (btnFavQuick) {
      btnFavQuick.addEventListener("click", () => {
        const st = app().state;
        if (!st) return;
        st.favoritesOnly = !st.favoritesOnly;
        syncChip("chkFavoritesOnly", "toggleFavoritesOnly", st.favoritesOnly);
        btnFavQuick.classList.toggle("storm-btn-primary", st.favoritesOnly);
        btnFavQuick.classList.toggle("storm-btn-secondary", !st.favoritesOnly);
        app().fetchCatalog({ resetPage: true });
      });
    }

    const chkFav = document.getElementById("chkFavoritesOnly");
    if (chkFav) {
      chkFav.addEventListener("change", () => {
        if (!app().state) return;
        app().state.favoritesOnly = chkFav.checked;
        syncChip("chkFavoritesOnly", "toggleFavoritesOnly", chkFav.checked);
        app().fetchCatalog({ resetPage: true });
      });
    }

    const chkDrop = document.getElementById("chkPriceDrop");
    if (chkDrop) {
      chkDrop.addEventListener("change", () => {
        if (!app().state) return;
        app().state.priceDropOnly = chkDrop.checked;
        syncChip("chkPriceDrop", "togglePriceDrop", chkDrop.checked);
        app().fetchCatalog({ resetPage: true });
      });
    }

    const btnSaveSpec = document.getElementById("btnSaveSpecToProfile");
    if (btnSaveSpec) {
      btnSaveSpec.addEventListener("click", async () => {
        const st = app().state;
        if (!st || !st.cart || !st.cart.length) {
          toast("Спецификация пуста", "warning");
          return;
        }
        const defaultName = `Закупка ${new Date().toLocaleDateString("ru-RU")} (${st.cart.length} поз.)`;
        const name = await showInputDialog("Сохранить спецификацию", "Название спецификации:", defaultName);
        if (!name) return;
        const r = await fetch(`${API_BASE}/api/specs/save`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name,
            items: st.cart,
            dest_city: st.destLabel || st.destCity || "",
            deadline_date: st.deadlineDate || "",
          }),
        });
        if (r.ok) {
          await loadWorkspaceState();
          toast(`Спецификация «${name}» сохранена в кабинет`, "success");
        }
      });
    }

    const btnCsv = document.getElementById("btnExportRealCsv");
    if (btnCsv) {
      btnCsv.addEventListener("click", async () => {
        const st = app().state;
        if (!st || !st.cart || !st.cart.length) {
          toast("Спецификация пуста", "warning");
          return;
        }
        const r = await fetch(`${API_BASE}/api/export-csv`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ items: st.cart }),
        });
        if (r.ok) {
          const blob = await r.blob();
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = "STORM_PRINT_RADAR_BOM.csv";
          a.click();
          URL.revokeObjectURL(url);
          toast("Экспорт .CSV (UTF-8 для 1С / Excel) выполнен", "success");
        }
      });
    }

    const btnSavePreset = document.getElementById("btnSavePreset");
    if (btnSavePreset) {
      btnSavePreset.addEventListener("click", async () => {
        const st = app().state;
        if (!st) return;
        const name = await showInputDialog("Сохранить фильтр", "Название сохраненного фильтра:", st.searchQuery || st.activeSubcategory || "Мой фильтр");
        if (!name) return;
        const filters = {
          searchQuery: st.searchQuery || "",
          activeCategory: st.activeCategory || "all",
          activeSubcategory: st.activeSubcategory || "all",
          activeBrand: st.activeBrand || "all",
          activeSupplier: st.activeSupplier || "all",
          priceMin: st.priceMin || null,
          priceMax: st.priceMax || null,
          toggles: { ...(st.toggles || {}) },
          favoritesOnly: Boolean(st.favoritesOnly),
          priceDropOnly: Boolean(st.priceDropOnly),
        };
        const r = await fetch(`${API_BASE}/api/presets/save`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name, filters }),
        });
        if (r.ok) {
          await loadWorkspaceState();
          toast(`Фильтр «${name}» сохранен в кабинет`, "success");
        }
      });
    }

    // Keyboard shortcuts: / focus search, Alt+R refresh, Alt+C cart, Alt+P profile
    document.addEventListener("keydown", (e) => {
      const tag = (e.target && e.target.tagName) ? e.target.tagName.toLowerCase() : "";
      const typing = tag === "input" || tag === "textarea" || tag === "select" || Boolean(e.target && e.target.isContentEditable);
      if (!typing && e.key === "/" && !document.querySelector(".modal-backdrop.open")) {
        e.preventDefault();
        const s = document.getElementById("searchInput");
        if (s) { s.focus(); s.select(); }
      } else if (e.altKey && (e.key === "r" || e.key === "R" || e.key === "к" || e.key === "К")) {
        e.preventDefault();
        if (app().triggerManualRefresh) app().triggerManualRefresh();
      } else if (e.altKey && (e.key === "c" || e.key === "C" || e.key === "с" || e.key === "С")) {
        e.preventDefault();
        if (app().openCartModal) app().openCartModal();
      } else if (e.altKey && (e.key === "p" || e.key === "P" || e.key === "з" || e.key === "З")) {
        e.preventDefault();
        openProfileModal("account");
      }
    });
  }

  function updateSyncProgressBar(progress) {
    const wrap = document.getElementById("syncProgressWrap");
    const lbl = document.getElementById("syncProgressLabel");
    const stats = document.getElementById("syncProgressStats");
    const fill = document.getElementById("syncProgressFill");
    if (!wrap) return;
    if (!progress || !progress.total || progress.done >= progress.total) {
      wrap.style.display = "none";
      return;
    }
    wrap.style.display = "flex";
    const pct = Math.min(100, Math.round((progress.done / progress.total) * 100));
    if (lbl) lbl.textContent = `Синхронизация: ${progress.current || "источники РФ"} (+${progress.live_fetched || 0} поз.)`;
    if (stats) stats.textContent = `${progress.done} / ${progress.total} (${pct}%)`;
    if (fill) fill.style.width = `${pct}%`;
  }

  // =========================================================================
  // 8. SUPPLIER B2B ACCOUNT / API LOGIN MODAL (LOCAL ENCRYPTED STORAGE)
  // =========================================================================
  let cachedAccounts = {};

  async function openSupplierAccountModal(supplierId) {
    const modal = document.getElementById("modalSupplierAuth");
    const body = document.getElementById("modalSupplierAuthBody");
    const titleEl = document.getElementById("modalSupplierAuthTitle");
    if (!modal || !body) return;

    const st = app().state || {};
    const sup = (st.sources || []).find(s => s.id === supplierId);
    if (!sup) {
      toast("Поставщик не найден", "warning");
      return;
    }

    const isStatic = Boolean(window.stormNet && window.stormNet.isStaticMode && window.stormNet.isStaticMode());
    let acc = sup.account_info || cachedAccounts[supplierId] || null;
    if (!isStatic) {
      try {
        const r = await fetch(`${API_BASE}/api/supplier-accounts`);
        const d = await r.json();
        if (d.ok && d.accounts) {
          cachedAccounts = d.accounts;
          acc = d.accounts[supplierId] || null;
        }
      } catch (_) {}
    }

    const prof = sup.auth_profile || {
      auth_type: "login_password",
      title: `Аккаунт / API ${sup.name}`,
      portal_url: sup.website || "",
      fields: ["login", "password", "api_key", "feed_url"],
      hint: "Укажите логин и пароль от B2B-кабинета, API-ключ или защищенную ссылку на прайс-лист (YML/XML/CSV/JSON).",
    };
    const fields = Array.isArray(prof.fields) ? prof.fields : ["login", "password", "api_key", "feed_url"];
    const showLogin = fields.includes("login");
    const showPass = fields.includes("password");
    const showClientId = fields.includes("client_id");
    const showApiKey = fields.includes("api_key");

    if (titleEl) titleEl.textContent = `Вход / API: ${sup.name}`;

    body.innerHTML = `
      <div class="profile-card" style="margin-bottom:12px;">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:8px;">
          <div>
            <div style="font-size:14px; font-weight:700; color:var(--storm-text-primary);">${esc(prof.title || sup.name)}</div>
            <div style="font-size:12px; color:var(--storm-text-secondary); margin-top:2px;">${esc(prof.hint || "")}</div>
          </div>
          ${safeHttpUrl(prof.portal_url) ? `<a href="${esc(safeHttpUrl(prof.portal_url))}" target="_blank" rel="noopener noreferrer" class="storm-btn storm-btn-outline storm-btn-sm">Открыть ЛК</a>` : ""}
        </div>
        <div style="font-size:11.5px; color:var(--lanta-sky-text, var(--storm-accent-text)); background:var(--lanta-sky-tint, var(--storm-accent-soft)); padding:8px 10px; border-radius:10px;">
          Логины, пароли и API-ключи шифруются локально на вашем сервере (<code>data/radar.db</code> + <code>.vault.key</code>) и никогда не попадают в GitHub и снапшот.
        </div>
        ${acc ? `
          <div style="margin-top:10px; font-size:12px; color:var(--storm-text-primary); display:flex; gap:10px; flex-wrap:wrap; align-items:center;">
            <span class="badge-in-stock" style="padding:3px 9px;">Подключено${acc.last_items_count ? ` (${esc(acc.last_items_count)} поз.)` : ""}</span>
            ${acc.login_hint ? `<span>Логин: <strong>${esc(acc.login_hint)}</strong></span>` : ""}
            ${acc.has_api_key ? `<span>API-ключ сохранен</span>` : ""}
            ${acc.last_error ? `<span style="color:var(--storm-danger);">${esc(acc.last_error)}</span>` : ""}
          </div>
        ` : ""}
      </div>

      ${isStatic ? `
        <div class="profile-card" style="margin-bottom:12px; border-color:var(--storm-warning);">
          <div style="font-size:13px; font-weight:700; margin-bottom:6px;">Требуется подключенный сервер API</div>
          <div style="font-size:12.5px; color:var(--storm-text-secondary); margin-bottom:10px;">
            В целях безопасности страница GitHub Pages не хранит пароли и API-ключи поставщиков в браузере.
            Подключите свой локальный или VPS-сервер STORM PRINT RADAR в разделе «Сервер API», чтобы авторизовываться у B2B-поставщиков и загружать их прайсы.
          </div>
          <button type="button" id="btnSupAuthOpenNet" class="storm-btn storm-btn-primary">Настроить сервер API</button>
        </div>
      ` : `
        <div class="profile-card">
          ${showLogin ? `
            <div class="profile-field">
              <label>Логин B2B / Email</label>
              <input id="supAuthLogin" type="text" class="storm-input" autocomplete="off" placeholder="${acc && acc.login_hint ? `Сохранен (${esc(acc.login_hint)}) - введите для замены` : 'Логин из личного кабинета поставщика'}">
            </div>
          ` : ""}
          ${showPass ? `
            <div class="profile-field">
              <label>Пароль B2B</label>
              <input id="supAuthPass" type="password" class="storm-input" autocomplete="new-password" placeholder="${acc && acc.has_password ? 'Пароль сохранен - оставьте пустым, чтобы не менять' : 'Пароль от личного кабинета / API'}">
            </div>
          ` : ""}
          ${showClientId ? `
            <div class="profile-field">
              <label>Client-Id / Business ID</label>
              <input id="supAuthClientId" type="text" class="storm-input" autocomplete="off" placeholder="${acc && acc.client_id_hint ? `Сохранен (${esc(acc.client_id_hint)})` : 'Например: 123456'}">
            </div>
          ` : ""}
          ${showApiKey ? `
            <div class="profile-field">
              <label>API-ключ / Токен (X-API-Key / Bearer)</label>
              <input id="supAuthApiKey" type="password" class="storm-input" autocomplete="new-password" placeholder="${acc && acc.has_api_key ? 'API-ключ сохранен - оставьте пустым, чтобы не менять' : 'Вставьте ключ из кабинета поставщика'}">
            </div>
          ` : ""}
          <div class="profile-field">
            <label>Персональная ссылка на прайс-фид (YML / XML / CSV / JSON, опционально)</label>
            <input id="supAuthFeedUrl" type="url" class="storm-input" value="${esc((acc && acc.feed_url) || "")}" placeholder="https://b2b.supplier.ru/export/price.xml">
          </div>
          <div id="supAuthStatus" style="font-size:12.5px; min-height:20px; margin-bottom:10px;"></div>
          <div style="display:flex; gap:8px; flex-wrap:wrap;">
            <button type="button" id="btnSupAuthSave" class="storm-btn storm-btn-primary">Войти и загрузить товары</button>
            <button type="button" id="btnSupAuthFile" class="storm-btn storm-btn-secondary">Загрузить файл прайса</button>
            ${acc ? `<button type="button" id="btnSupAuthDisconnect" class="storm-btn storm-btn-outline" style="margin-left:auto; color:var(--storm-danger);">Удалить доступ</button>` : ""}
          </div>
        </div>
      `}
    `;

    if (isStatic) {
      const btnNet = document.getElementById("btnSupAuthOpenNet");
      if (btnNet) {
        btnNet.onclick = () => {
          if (app().closeModal) app().closeModal("modalSupplierAuth");
          openProfileModal("network");
        };
      }
    } else {
      const statusEl = document.getElementById("supAuthStatus");
      const btnSave = document.getElementById("btnSupAuthSave");
      const btnFile = document.getElementById("btnSupAuthFile");
      const btnDisc = document.getElementById("btnSupAuthDisconnect");

      if (btnFile) {
        btnFile.onclick = () => {
          if (app().closeModal) app().closeModal("modalSupplierAuth");
          if (app().openFeedsModalForSupplier) app().openFeedsModalForSupplier(supplierId);
        };
      }
      if (btnSave) {
        btnSave.onclick = async () => {
          btnSave.disabled = true;
          btnSave.textContent = "Подключение и загрузка...";
          statusEl.style.color = "var(--storm-text-secondary)";
          statusEl.textContent = "Авторизация и запрос каталога у поставщика...";
          try {
            const payload = {
              supplier_id: supplierId,
              auth_type: prof.auth_type || "login_password",
              login: (document.getElementById("supAuthLogin") || {}).value || "",
              password: (document.getElementById("supAuthPass") || {}).value || "",
              client_id: (document.getElementById("supAuthClientId") || {}).value || "",
              api_key: (document.getElementById("supAuthApiKey") || {}).value || "",
              feed_url: (document.getElementById("supAuthFeedUrl") || {}).value || "",
            };
            const r = await fetch(`${API_BASE}/api/supplier-accounts/connect`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(payload),
            });
            const d = await r.json();
            if (d.ok) {
              statusEl.style.color = d.connected_with_items ? "var(--storm-success)" : "var(--storm-warning)";
              statusEl.textContent = d.message || "Сохранено";
              toast(d.message || "Подключение сохранено", d.connected_with_items ? "success" : "info");
              if (app().fetchCatalog) await app().fetchCatalog({ resetPage: false });
              if (document.getElementById("modalSources")?.classList.contains("open") && app().openSourcesModal) {
                app().openSourcesModal();
              }
            } else {
              statusEl.style.color = "var(--storm-danger)";
              statusEl.textContent = d.message || "Ошибка подключения";
            }
          } catch (e) {
            statusEl.style.color = "var(--storm-danger)";
            statusEl.textContent = "Сетевая ошибка: " + (e.message || "недоступно");
          } finally {
            btnSave.disabled = false;
            btnSave.textContent = "Войти и загрузить товары";
          }
        };
      }
      if (btnDisc) {
        btnDisc.onclick = async () => {
          await fetch(`${API_BASE}/api/supplier-accounts/disconnect`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ supplier_id: supplierId }),
          });
          toast("Учетные данные поставщика удалены", "info");
          if (app().closeModal) app().closeModal("modalSupplierAuth");
          if (app().fetchCatalog) await app().fetchCatalog({ resetPage: false });
        };
      }
    }

    if (app().openModal) {
      app().openModal("modalSupplierAuth");
    } else {
      modal.classList.add("open");
      modal.setAttribute("aria-hidden", "false");
    }
  }

  window.stormFeatures = {
    ws,
    isFavorite,
    toggleFavorite,
    onDetailOpened,
    renderActiveFilterPills,
    refreshSingleSource,
    probeAllSources,
    openProfileModal,
    openSupplierAccountModal,
    updateSyncProgressBar,
    loadWorkspaceState,
  };

  function initStickyDock() {
    const dock = document.getElementById("stickyTopDock");
    if (!dock) return;

    const btn = document.getElementById("btnToggleFiltersCompact");
    const btnTxt = document.getElementById("btnToggleFiltersCompactText");
    const applyCompact = (collapsed) => {
      dock.classList.toggle("filters-collapsed", collapsed);
      if (btn) btn.setAttribute("aria-expanded", collapsed ? "false" : "true");
      if (btnTxt) btnTxt.textContent = collapsed ? "Показать фильтры" : "Свернуть фильтры";
      try { localStorage.setItem("storm_filters_compact", collapsed ? "1" : "0"); } catch (_) {}
    };

    if (btn) {
      btn.addEventListener("click", () => {
        applyCompact(!dock.classList.contains("filters-collapsed"));
      });
      const saved = localStorage.getItem("storm_filters_compact");
      applyCompact(saved === "1");
    }

    let rafPending = false;
    const onScroll = () => {
      if (rafPending) return;
      rafPending = true;
      window.requestAnimationFrame(() => {
        rafPending = false;
        dock.classList.toggle("is-scrolled", window.scrollY > 36);
      });
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  document.addEventListener("DOMContentLoaded", () => {
    initStickyDock();
    initCollapsiblePanels();
    bindExtraActions();
    loadWorkspaceState();
  });
})();
