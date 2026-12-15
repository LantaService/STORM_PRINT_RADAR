/**
 * STORM PRINT RADAR 2.0.0 - Application Core
 * STRICT MANDATES: ZERO TRUNCATION, ZERO EMOJIS, 100% EXPLICIT GPU MOTION, WCAG AA CONTRAST
 * SQLITE WAL BACKEND | 112 RF SOURCES | MULTI-USER PROFILES & LIVE TELEMETRY
 */

(function () {
  "use strict";

  const API_BASE =
    typeof window.STORM_API_BASE === "string"
      ? window.STORM_API_BASE
      : (window.location.protocol === "file:" ? "http://127.0.0.1:8765" : "");

  // ==========================================================================
  // 1. STATE MANAGEMENT
  // ==========================================================================

  const state = {
    items: [],
    sources: [],
    cart: JSON.parse(localStorage.getItem("storm_print_radar_cart") || "[]"),
    theme: localStorage.getItem("storm_theme_v22") || "LANTA",
    viewMode: localStorage.getItem("storm_view_mode") || "cards", // 'cards', 'compact', 'table'
    activeCategory: "all",
    activeSubcategory: "all",
    activeBrand: "all",
    activeSupplier: "all",
    searchQuery: "",
    priceMin: null,
    priceMax: null,
    sortBy: "b2b_best",
    toggles: {
      inStock: false,
      cardPay: false,
      vatEdo: false,
      deferral: false,
      fastDelivery: false,
      oemOnly: false,
      compatOnly: false,
      liveOnly: false
    },
    favoritesOnly: false,
    priceDropOnly: false,
    // Server-side pagination & stats
    page: 1,
    perPage: 60,
    totalPages: 1,
    totalFilteredCount: 0,
    inStockFilteredCount: 0,
    activeSuppliersFilteredCount: 0,
    stats: null,
    isLoading: false,
    isLoadingMore: false,
    autoScrollPagesCount: 0,
    maxAutoScrollPages: 5,
    countdownSec: (() => { try { const dl = Number(localStorage.getItem("storm_refresh_deadline_ms") || 0); return dl > Date.now() ? Math.max(0, Math.round((dl - Date.now()) / 1000)) : 300; } catch (_) { return 300; } })(),
    countdownTotal: 300,
    isSyncing: false,
    lastSyncIso: null,
    bulkOemList: [],
    destCity: localStorage.getItem("storm_dest_city") || "",
    destLabel: localStorage.getItem("storm_dest_label") || "",
    destSettlement: null,
    deadlineDate: localStorage.getItem("storm_deadline_date") || "",
    allowExpress: localStorage.getItem("storm_allow_express") === "1",
    allowedDays: null,
    eligibleSuppliersCount: 0
  };

  // ==========================================================================
  // 2. SVG ICON REGISTRY (SINGLE ICON MANDATE - ZERO EMOJIS)
  // ==========================================================================

  function getSvg(name, size = 16) {
    const icons = {
      search: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg>`,
      refresh: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 4 23 10 17 10"></polyline><polyline points="1 20 1 14 7 14"></polyline><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"></path></svg>`,
      copy: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>`,
      check: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>`,
      cart: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 2L3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z"></path><line x1="3" y1="6" x2="21" y2="6"></line><path d="M16 10a4 4 0 0 1-8 0"></path></svg>`,
      truck: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="1" y="3" width="15" height="13"></rect><polygon points="16 8 20 8 23 11 23 16 16 16 16 8"></polygon><circle cx="5.5" cy="18.5" r="2.5"></circle><circle cx="18.5" cy="18.5" r="2.5"></circle></svg>`,
      shield: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path></svg>`,
      external: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path><polyline points="15 3 21 3 21 9"></polyline><line x1="10" y1="14" x2="21" y2="3"></line></svg>`,
      phone: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"></path></svg>`,
      mail: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"></path><polyline points="22,6 12,13 2,6"></polyline></svg>`,
      trash: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>`,
      compare: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="16 3 21 3 21 8"></polyline><line x1="4" y1="20" x2="21" y2="3"></line><polyline points="21 16 21 21 16 21"></polyline><line x1="15" y1="15" x2="21" y2="21"></line><line x1="4" y1="4" x2="9" y2="9"></line></svg>`,
      pulse: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"></polyline></svg>`,
      chevronDown: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"></polyline></svg>`,
      chevronLeft: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6"></polyline></svg>`,
      chevronRight: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"></polyline></svg>`,
      chevronsLeft: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="11 17 6 12 11 7"></polyline><polyline points="18 17 13 12 18 7"></polyline></svg>`,
      chevronsRight: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="13 17 18 12 13 7"></polyline><polyline points="6 17 11 12 6 7"></polyline></svg>`,
      mapPin: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"></path><circle cx="12" cy="10" r="3"></circle></svg>`,
      calendar: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg>`,
      route: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="6" cy="19" r="3"></circle><path d="M9 19h8.5a4.5 4.5 0 0 0 0-9H6.5a4.5 4.5 0 0 1 0-9H18"></path><circle cx="18" cy="5" r="3"></circle></svg>`
    };
    return icons[name] || "";
  }

  // ==========================================================================
  // 3. UTILITY & FORMATTERS (RUSSIAN NUMBER SPACING & CURRENCY)
  // ==========================================================================

  function formatRuNumber(val) {
    if (val === undefined || val === null || isNaN(val)) return "0";
    return Number(val).toLocaleString("ru-RU");
  }

  function formatPrice(val) {
    const num = Number(val);
    if (val === undefined || val === null || isNaN(num)) return "0,00 ₽";
    return new Intl.NumberFormat("ru-RU", {
      style: "currency",
      currency: "RUB",
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    }).format(num);
  }

  function syncCountdownFromServer(sec) {
    if (sec === undefined || sec === null || isNaN(Number(sec))) return;
    const cleanSec = Math.max(0, Math.round(Number(sec)));
    state.countdownSec = cleanSec;
    try {
      localStorage.setItem("storm_refresh_deadline_ms", String(Date.now() + cleanSec * 1000));
    } catch (_) {}
    updateCountdownRing();
  }

  function escapeHtml(str) {
    if (!str) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function resolveDirectProductUrl(item) {
    if (!item) return "";
    const raw = (item.product_url || item.url || item.link || "").trim();
    if (raw && /^https?:\/\//i.test(raw)) {
      return raw;
    }
    const supId = (item.supplier_id || (item.supplier && item.supplier.id) || "").toLowerCase();
    const sku = String(item.sku || "").trim();
    const oem = String(item.oem_part || sku || item.title || "").trim();
    const q = encodeURIComponent(oem);

    if (supId === "zipzip" || sku.startsWith("ZZ-") || sku.startsWith("ZIPZIP-")) {
      const m = sku.match(/(?:ZZ-|ZIPZIP-)(\d+)/i);
      if (m) return `https://zipzip.ru/prod/?pid=${m[1]}`;
      return `https://zipzip.ru/find/?model=${q}`;
    }
    if (supId === "xcom" || sku.startsWith("XCOM-")) {
      return `https://www.xcom-shop.ru/search/?s=${q}`;
    }
    if (supId === "ink_market") {
      return `https://ink-market.ru/search?q=${q}`;
    }
    if (supId === "pantum_shop") {
      return `https://pantum-shop.ru/search?q=${q}`;
    }
    if (supId === "lazerka" || sku.startsWith("LAZERKA-")) {
      return `https://www.lazerka.net/search-advanced?search_query=${q}`;
    }
    if (supId === "kns" || sku.startsWith("KNS-")) {
      return `https://www.kns.ru/multi/search/?q=${q}`;
    }
    if (supId === "standardcopy" || sku.startsWith("SC-")) {
      return `https://www.standardcopy.ru/products?keyword=${q}`;
    }
    if (supId === "chipdip" || sku.startsWith("CHIPDIP-")) {
      return `https://www.chipdip.ru/search?searchtext=${q}`;
    }
    if (supId === "printmall") {
      return `https://printmall.ru/catalog/?q=${q}`;
    }
    if (supId === "rapid") {
      return `https://rapid1.ru/catalog/?q=${q}`;
    }
    if (supId === "rm_company") {
      return `https://www.rm-company.ru/catalog/?q=${q}`;
    }
    if (supId === "resource_media") {
      return `https://resource-media.ru/catalog/?q=${q}`;
    }
    const base = item.supplier && (item.supplier.website || item.supplier.url);
    if (base && /^https?:\/\//i.test(base)) {
      return base;
    }
    return `https://yandex.ru/search/?text=${encodeURIComponent((item.brand || "") + " " + oem)}`;
  }

  function isItemInStock(item) {
    if (!item) return false;
    if (item.in_stock !== undefined) return Boolean(item.in_stock);
    return Number(item.stock_count !== undefined ? item.stock_count : (item.stock_qty || 0)) > 0 || item.stock_status === "В наличии";
  }

  function formatStockDisplay(item, compact = false) {
    if (!item) return "Под заказ";
    const inSt = isItemInStock(item);
    if (!inSt) {
      return compact ? "Под заказ" : (item.stock_label && String(item.stock_label).toLowerCase().includes("заказ") ? String(item.stock_label) : "Под заказ");
    }
    const exact = item.stock_exact === true;
    const cnt = Number(item.stock_count !== undefined ? item.stock_count : item.stock_qty) || 0;
    if (exact && cnt > 0) {
      return compact ? `${formatRuNumber(cnt)} шт.` : `В наличии: ${formatRuNumber(cnt)} шт.`;
    }
    const cleanLbl = String(item.stock_label || "В наличии").replace(/:\s*\d[\d\s]*шт\.?/gi, "").trim();
    return cleanLbl || "В наличии";
  }

  function normalizeItem(item) {
    if (!item) return item;
    const stock = item.stock_count !== undefined ? item.stock_count : (item.stock_qty !== undefined ? item.stock_qty : 0);
    const city = item.stock_city || item.warehouse_city || (item.supplier && item.supplier.city) || "Москва";
    const wholesale = item.wholesale_tier || (item.wholesale_price_rub ? `от ${item.wholesale_min_qty || 3} шт.: ${formatPrice(item.wholesale_price_rub)}` : "");
    return {
      ...item,
      product_url: resolveDirectProductUrl(item),
      stock_count: stock,
      in_stock: item.in_stock !== undefined ? Boolean(item.in_stock) : (Number(stock) > 0 || item.stock_status === "В наличии"),
      stock_exact: item.stock_exact === true,
      stock_city: city,
      wholesale_tier: wholesale,
      supplier: item.supplier ? {
        ...item.supplier,
        edo_provider: item.supplier.edo_provider || item.supplier.edo || "Диадок",
        phone: item.supplier.phone || "",
        email: item.supplier.email || "",
        url: item.supplier.website || item.supplier.url || ""
      } : null
    };
  }

  // ZERO SLICING: Renders 100% of all specs without limits
  function renderItemSpecs(specs) {
    if (!specs || typeof specs !== "object") return "";
    const entries = Object.entries(specs);
    return entries.map(([k, v]) => `<span class="spec-item">${escapeHtml(k)}: <strong>${escapeHtml(v)}</strong></span>`).join("");
  }

  const SUBCAT_DICTIONARY = {
    "laser_mfu": "МФУ лазерные",
    "laser_printers": "Принтеры лазерные",
    "inkjet_ciss": "Струйные МФУ / СНПЧ",
    "plotters_wide": "Широкоформатные плоттеры",
    "label_thermal": "Термопринтеры этикеток",
    "mfp_hardware": "Оргтехника и МФУ",
    "toner_cartridges_oem": "Картриджи OEM",
    "toner_cartridges_compat": "Картриджи совместимые",
    "bulk_toner": "Фасованный тонер",
    "drum_units": "Драм-юниты и блоки барабана",
    "inks_ciss": "Чернила и контейнеры СНПЧ",
    "fuser_films": "Термопленки и термоблоки",
    "pickup_rollers": "Ролики захвата бумаги",
    "developer_units": "Блоки проявки и девелопер",
    "chips_reset": "Чипы и ресеттеры",
    "gears_bushings": "Шестерни и бушинги",
    "cartridges": "Картриджи",
    "toner": "Тонер",
    "printers": "Принтеры",
    "parts": "Комплектующие и ЗИП"
  };

  // ==========================================================================
  // 4. SERVER-SIDE CATALOG FETCHING & FACETS (GET /api/catalog)
  // ==========================================================================

  let searchDebounceTimer = null;
  let catalogReqSeq = 0;
  let catalogAbortCtrl = null;

  async function fetchCatalog(options = {}) {
    const isAppend = Boolean(options.append);
    const shouldResetPage = options.resetPage !== undefined ? options.resetPage : !isAppend;
    const preserveScroll = Boolean(options.preserveScroll);

    if (!isAppend && catalogAbortCtrl) {
      try { catalogAbortCtrl.abort(); } catch (_) {}
    }
    const localCtrl = !isAppend && typeof AbortController !== "undefined" ? new AbortController() : null;
    if (!isAppend) catalogAbortCtrl = localCtrl;
    const reqSeq = ++catalogReqSeq;

    if (shouldResetPage) {
      state.page = 1;
      state.autoScrollPagesCount = 0;
    }

    if (isAppend) {
      state.isLoadingMore = true;
      const btnMore = document.getElementById("btnLoadMore");
      if (btnMore) {
        btnMore.disabled = true;
        btnMore.innerHTML = `${getSvg("refresh", 14)} <span>Загрузка...</span>`;
      }
    } else {
      state.isLoading = true;
      if (!preserveScroll) {
        renderLoadingSkeleton();
      }
    }

    try {
      const params = new URLSearchParams();
      params.set("page", String(state.page));
      params.set("per_page", String(state.perPage));

      if (state.activeCategory && state.activeCategory !== "all") {
        params.set("cat", state.activeCategory);
      }
      if (state.activeSubcategory && state.activeSubcategory !== "all") {
        params.set("sub", state.activeSubcategory);
      }
      if (state.activeBrand && state.activeBrand !== "all") {
        params.set("brand", state.activeBrand);
      }
      if (state.activeSupplier && state.activeSupplier !== "all") {
        params.set("supplier", state.activeSupplier);
      }
      if (state.searchQuery && state.searchQuery.trim()) {
        params.set("q", state.searchQuery.trim());
      }
      if (state.bulkOemList && state.bulkOemList.length) {
        params.set("bulk_oems", state.bulkOemList.join(","));
      }
      if (state.priceMin !== null && !isNaN(state.priceMin)) {
        params.set("min_price", String(state.priceMin));
      }
      if (state.priceMax !== null && !isNaN(state.priceMax)) {
        params.set("max_price", String(state.priceMax));
      }

      // Fast Toggles (1 when active)
      if (state.toggles.inStock) params.set("in_stock", "1");
      if (state.toggles.cardPay) params.set("card_pay", "1");
      if (state.toggles.vatEdo) params.set("vat_edo", "1");
      if (state.toggles.deferral) params.set("deferral", "1");
      if (state.toggles.fastDelivery) params.set("fast_delivery", "1");
      if (state.toggles.oemOnly) params.set("oem_only", "1");
      if (state.toggles.compatOnly) params.set("compat_only", "1");
      if (state.toggles.liveOnly) params.set("live_only", "1");
      if (state.favoritesOnly) params.set("favorites_only", "1");
      if (state.priceDropOnly) params.set("price_drop", "1");

      if (state.sortBy) {
        params.set("sort", state.sortBy);
      }
      if (state.destCity && state.destCity.trim()) {
        params.set("dest", state.destCity.trim());
      }
      if (state.deadlineDate && state.deadlineDate.trim()) {
        params.set("deadline", state.deadlineDate.trim());
      }
      if (state.allowExpress) {
        params.set("allow_express", "1");
      }

      const res = await fetch(`${API_BASE}/api/catalog?${params.toString()}`, localCtrl ? { signal: localCtrl.signal } : undefined);
      if (!res.ok) throw new Error("HTTP " + res.status);
      const data = await res.json();
      if (!isAppend && reqSeq !== catalogReqSeq) return;

      handleCatalogResponse(data, isAppend);
      updateSyncIndicator(false, "Синхронизировано");
    } catch (e) {
      if (e && e.name === "AbortError") return;
      console.warn("STORM: /api/catalog fetch error:", e.message);
      updateSyncIndicator(false, "Ошибка связи");
      showToast("Ошибка загрузки данных каталога", "warning");
    } finally {
      state.isLoading = false;
      state.isLoadingMore = false;
      const btnMore = document.getElementById("btnLoadMore");
      if (btnMore) {
        btnMore.disabled = false;
        btnMore.innerHTML = `${getSvg("chevronDown", 16)} <span id="btnLoadMoreText">Загрузить ещё 60 предложений</span>`;
      }
    }
  }

  function handleCatalogResponse(data, isAppend) {
    if (!data) return;

    // 1. Process server stats (Categories totals, brands, suppliers)
    if (data.stats) {
      state.stats = data.stats;
      updateCategoryBadges(data.stats);
      populateDynamicDropdownsFromStats(data.stats);
    }

    // 2. Sources directory
    if (data.sources && Array.isArray(data.sources)) {
      state.sources = data.sources.map(s => ({
        ...s,
        url: s.website || s.url || "",
        group: s.group_label || s.group || "ЗИП и расходные",
        items_count: s.items_count !== undefined ? s.items_count : 0
      }));
      const sourcesBadge = document.getElementById("sourcesCountBadge");
      if (sourcesBadge) sourcesBadge.textContent = String(state.sources.length);
      const brandSourcesCount = document.getElementById("brandSourcesCount");
      if (brandSourcesCount) brandSourcesCount.textContent = String(state.sources.length);
      const modalSourcesTitle = document.getElementById("modalSourcesTitle");
      if (modalSourcesTitle) modalSourcesTitle.textContent = `Реестр ${state.sources.length} поставщиков и онлайн-источников РФ`;
      const syncText = document.getElementById("syncStatusText");
      const liveOkCount = state.sources.filter(s => s.status === "live_ok" || Number(s.direct_items_count || 0) > 0).length;
      if (syncText && !state.isSyncing) syncText.textContent = `${liveOkCount} / ${state.sources.length} источников РФ`;
    }
    if (data.sync_progress && window.stormFeatures) {
      window.stormFeatures.updateSyncProgressBar(data.is_syncing ? data.sync_progress : null);
    }
    if (window.stormFeatures) {
      window.stormFeatures.renderActiveFilterPills();
    }

    // 3. Sync & Countdown info
    if (data.next_refresh_in_sec !== undefined) syncCountdownFromServer(data.next_refresh_in_sec);
    if (data.refresh_interval_sec) state.countdownTotal = data.refresh_interval_sec;
    if (data.last_sync_iso) state.lastSyncIso = data.last_sync_iso;

    // 4. Server-Side Filtered Counts & Pagination math
    const totalFiltered = data.filtered_count !== undefined
      ? Number(data.filtered_count)
      : (data.items ? data.items.length : 0);

    const inStockFiltered = data.in_stock_filtered_count !== undefined
      ? Number(data.in_stock_filtered_count)
      : (data.items ? data.items.filter(i => i.stock_count > 0).length : 0);

    const suppliersFiltered = data.active_suppliers_filtered_count !== undefined
      ? Number(data.active_suppliers_filtered_count)
      : (state.sources ? state.sources.length : 0);

    state.totalFilteredCount = totalFiltered;
    state.inStockFilteredCount = inStockFiltered;
    state.activeSuppliersFilteredCount = suppliersFiltered;
    state.totalPages = Math.max(1, Math.ceil(totalFiltered / state.perPage));
    state.destSettlement = data.destination || null;
    state.allowedDays = data.allowed_days !== undefined ? data.allowed_days : null;
    state.eligibleSuppliersCount = data.eligible_suppliers_count !== undefined ? Number(data.eligible_suppliers_count) : suppliersFiltered;

    if (state.destSettlement && state.destSettlement.name) {
      state.destLabel = state.destSettlement.name;
      localStorage.setItem("storm_dest_label", state.destLabel);
      const destInp = document.getElementById("destCityInput");
      if (destInp && document.activeElement !== destInp) {
        destInp.value = state.destSettlement.name;
      }
    }

    // Auto-fallback if currently selected supplier cannot deliver by target deadline
    if (
      state.activeSupplier &&
      state.activeSupplier !== "all" &&
      state.deadlineDate &&
      data.stats &&
      Array.isArray(data.stats.suppliers_with_counts) &&
      !data.stats.suppliers_with_counts.some(s => s.id === state.activeSupplier)
    ) {
      state.activeSupplier = "all";
      const suppSel = document.getElementById("filterSupplier");
      if (suppSel) suppSel.value = "all";
      showToast("Выбранный поставщик не успевает доставить к плановой дате - показаны доступные склады", "info");
      setTimeout(() => fetchCatalog({ resetPage: true }), 10);
      return;
    }

    renderLogisticsSummaryBanner(data);

    // Update Stats Summary Bar
    updateStatsSummaryBar();

    // 5. Items handling (replace or append)
    const newItems = (data.items || []).map(normalizeItem);

    if (isAppend) {
      // Append unique items by ID
      const existingIds = new Set(state.items.map(it => it.id));
      const trulyNew = newItems.filter(it => !existingIds.has(it.id));
      state.items = state.items.concat(trulyNew);
      appendItemsToDom(trulyNew);
    } else {
      state.items = newItems;
      renderCatalog();
    }

    // Update Pagination Bar
    updateStatsSummaryBar();
    if (data.stats) populateDynamicDropdownsFromStats(data.stats);
    renderPaginationBar();
  }

  function updateCategoryBadges(stats) {
    const total = stats.total_items || 0;
    const cats = stats.categories || {};

    const elAll = document.getElementById("countAll");
    const elComp = document.getElementById("countComputers");
    const elPcComp = document.getElementById("countPcComponents");
    const elPrint = document.getElementById("countPrintingTech");
    const elCons = document.getElementById("countConsumables");
    const elParts = document.getElementById("countPartsZip");

    if (elAll) elAll.textContent = formatRuNumber(total);
    if (elComp) elComp.textContent = formatRuNumber(cats.computers_laptops || 0);
    if (elPcComp) elPcComp.textContent = formatRuNumber(cats.pc_components || 0);
    if (elPrint) elPrint.textContent = formatRuNumber(cats.printing_tech || 0);
    if (elCons) elCons.textContent = formatRuNumber(cats.consumables || 0);
    if (elParts) elParts.textContent = formatRuNumber(cats.parts_zip || 0);
  }

  function updateStatsSummaryBar() {
    const elFiltered = document.getElementById("statFilteredCount");
    const elShown = document.getElementById("statShownCount");
    const elInStock = document.getElementById("statInStockCount");
    const elSuppliers = document.getElementById("statSuppliersCount");

    if (elFiltered) elFiltered.textContent = formatRuNumber(state.totalFilteredCount);
    if (elShown) elShown.textContent = formatRuNumber(state.items.length);
    if (elInStock) elInStock.textContent = formatRuNumber(state.inStockFilteredCount);
    if (elSuppliers) elSuppliers.textContent = formatRuNumber(state.activeSuppliersFilteredCount);
  }

  function populateDynamicDropdownsFromStats(stats) {
    // 1. Brands Dropdown
    const brandSel = document.getElementById("filterBrand");
    if (brandSel && stats.brands && Array.isArray(stats.brands)) {
      const currentVal = state.activeBrand;
      brandSel.innerHTML = `<option value="all">Все бренды (${stats.brands.length})</option>` +
        stats.brands.map(b => `<option value="${escapeHtml(b)}">${escapeHtml(b)}</option>`).join("");
      if (currentVal && stats.brands.includes(currentVal)) {
        brandSel.value = currentVal;
      }
    }

    // 2. Suppliers Dropdown (Grouped into Direct Live Warehouses vs Marketplaces & B2B Showcase)
    const suppSel = document.getElementById("filterSupplier");
    if (suppSel && stats.suppliers_with_counts && Array.isArray(stats.suppliers_with_counts)) {
      const currentSupp = state.activeSupplier;
      const directList = stats.suppliers_with_counts
        .filter(s => Number(s.direct_count || 0) > 0)
        .sort((a, b) => Number(b.direct_count || 0) - Number(a.direct_count || 0));
      const bridgeList = stats.suppliers_with_counts
        .filter(s => Number(s.direct_count || 0) === 0)
        .sort((a, b) => Number(b.count || 0) - Number(a.count || 0));

      const fmtSupRoute = (s) => s.origin_city && s.transit_label ? ` (из г. ${escapeHtml(s.origin_city)}, ${escapeHtml(s.transit_label)})` : "";
      const allLabel = state.deadlineDate
        ? `Поставщики, успевающие к дате (${stats.suppliers_with_counts.length})`
        : `Все поставщики и площадки РФ (${stats.suppliers_with_counts.length})`;
      suppSel.innerHTML =
        `<option value="all">${allLabel}</option>` +
        `<optgroup label="Прямые сайты РФ - собственные цены и остатки (${directList.length})">` +
        directList.map(s => `<option value="${escapeHtml(s.id)}">${escapeHtml(s.name)}${fmtSupRoute(s)} - ${formatRuNumber(s.direct_count)} уник. поз.</option>`).join("") +
        `</optgroup>` +
        `<optgroup label="Закрытые B2B-порталы и маркетплейсы - прямой поиск / прайс (${bridgeList.length})">` +
        bridgeList.map(s => `<option value="${escapeHtml(s.id)}">${escapeHtml(s.name)}${fmtSupRoute(s)} - прямой поиск / прайс</option>`).join("") +
        `</optgroup>`;
      if (currentSupp) {
        suppSel.value = currentSupp;
      }
    }

    // 3. Subcategories Dynamic Wrap Pills
    renderSubcategoryPillsFromStats(stats.subcategories);
  }

  function renderSubcategoryPillsFromStats(subcatMap) {
    const container = document.getElementById("subcatPillsRow");
    if (!container) return;

    let subcatEntries = [];
    if (subcatMap && typeof subcatMap === "object") {
      subcatEntries = Object.entries(subcatMap);
    } else {
      const counts = {};
      state.items.forEach(it => {
        if (it.subcategory) counts[it.subcategory] = (counts[it.subcategory] || 0) + 1;
      });
      subcatEntries = Object.entries(counts);
    }

    let html = `
      <button class="subcat-pill ${state.activeSubcategory === 'all' ? 'active' : ''}" data-subcat="all">
        Все типы (${formatRuNumber(subcatEntries.reduce((acc, e) => acc + Number(e[1] || 0), 0) || state.totalFilteredCount || state.items.length)})
      </button>
    `;

    subcatEntries.forEach(([subId, count]) => {
      const label = SUBCAT_DICTIONARY[subId] || subId;
      html += `
        <button class="subcat-pill ${state.activeSubcategory === subId ? 'active' : ''}" data-subcat="${escapeHtml(subId)}">
          ${escapeHtml(label)} (${formatRuNumber(count)})
        </button>
      `;
    });

    container.innerHTML = html;

    // Update collapsible header counters and active badge
    const countBadge = document.getElementById("subcatTypesCountBadge");
    if (countBadge) {
      countBadge.textContent = `${subcatEntries.length} типов`;
    }
    const activeLbl = document.getElementById("subcatActiveLabel");
    if (activeLbl) {
      const actText = state.activeSubcategory === "all"
        ? "Все типы"
        : (SUBCAT_DICTIONARY[state.activeSubcategory] || state.activeSubcategory);
      activeLbl.textContent = `Выбрано: ${actText}`;
    }

    container.querySelectorAll(".subcat-pill").forEach(btn => {
      btn.onclick = () => {
        state.activeSubcategory = btn.getAttribute("data-subcat");
        container.querySelectorAll(".subcat-pill").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        if (activeLbl) {
          const actText = state.activeSubcategory === "all"
            ? "Все типы"
            : (SUBCAT_DICTIONARY[state.activeSubcategory] || state.activeSubcategory);
          activeLbl.textContent = `Выбрано: ${actText}`;
        }
        fetchCatalog({ resetPage: true });
      };
    });
  }

  // ==========================================================================
  // 5. RENDERING & PROGRESSIVE INFINITE SCROLL
  // ==========================================================================

  function renderLoadingSkeleton() {
    const grid = document.getElementById("catalogGrid");
    const tbody = document.getElementById("catalogTableBody");
    if (grid && state.viewMode !== "table") {
      grid.innerHTML = Array(6).fill(0).map(() => `
        <div class="product-card skeleton-card">
          <div class="skeleton-box" style="height: 140px; margin-bottom: 12px; border-radius: 8px;"></div>
          <div class="skeleton-box" style="height: 18px; width: 85%; margin-bottom: 8px; border-radius: 4px;"></div>
          <div class="skeleton-box" style="height: 14px; width: 60%; margin-bottom: 14px; border-radius: 4px;"></div>
          <div class="skeleton-box" style="height: 24px; width: 45%; border-radius: 4px;"></div>
        </div>
      `).join("");
    }
    if (tbody && state.viewMode === "table") {
      tbody.innerHTML = `<tr><td colspan="9" style="text-align: center; padding: 36px; color: var(--storm-text-primary);">Загрузка данных каталога...</td></tr>`;
    }
  }


  function renderActiveSupplierBanner() {
    if (!state.activeSupplier || state.activeSupplier === "all") return "";
    const sup = (state.sources || []).find(s => s.id === state.activeSupplier);
    if (!sup) return "";
    const directCount = Number(sup.direct_items_count || 0);
    const isDirect = directCount > 0;
    const payMethods = Array.isArray(sup.payment_methods) ? sup.payment_methods.join(" · ") : "Оплата картой МИР / СБП · Счёт с НДС 20%";
    const searchUrl = (sup.search_url_tpl || (sup.url ? sup.url + "/?q={query}" : "")).replace("{query}", encodeURIComponent(state.searchQuery || "картридж"));

    return `
      <div class="supplier-active-dossier" style="grid-column: 1 / -1;">
        <div class="supplier-dossier-top">
          <div class="supplier-dossier-title-group">
            <span class="badge ${isDirect ? 'badge-live' : 'badge-card-pay'}">${isDirect ? 'ПРЯМОЙ LIVE-САЙТ · СОБСТВЕННЫЕ ЦЕНЫ И ОСТАТКИ' : 'ЗАКРЫТЫЙ B2B-ПОРТАЛ / МАРКЕТПЛЕЙС'}</span>
            <h2 class="supplier-dossier-name">${escapeHtml(sup.name)}</h2>
            <span class="supplier-dossier-legal">${escapeHtml(sup.legal_name || "")} · ИНН ${escapeHtml(sup.inn || "-")} · г. ${escapeHtml(sup.city || "Москва")}</span>
          </div>
          <div class="supplier-dossier-actions">
            <a href="${escapeHtml(searchUrl)}" target="_blank" rel="noopener noreferrer" class="storm-btn storm-btn-supplier-link storm-btn-sm">
              ${getSvg("external", 13)}
              <span>Открыть поиск на сайте площадки</span>
            </a>
            <button class="storm-btn storm-btn-secondary storm-btn-sm" onclick="window.stormApp.openFeedsModalForSupplier('${escapeHtml(sup.id)}')">
              <span>Импорт прайса XML/CSV/XLSX</span>
            </button>
            <button class="storm-btn storm-btn-outline storm-btn-sm" onclick="window.stormApp.selectSupplierFromModal('all')">
              <span>Показать все склады РФ</span>
            </button>
          </div>
        </div>
        <div class="supplier-dossier-meta-grid">
          <div><strong>Собственная база сайта:</strong> ${isDirect ? `${formatRuNumber(directCount)} уник. поз. (реальные цены и собственные остатки сайта)` : 'Требуется авторизация в дилерском ЛК / API или загрузка прайс-листа (чужие цены не клонируются)'}</div>
          <div><strong>Ассортимент:</strong> ${escapeHtml(sup.assortment || sup.group || "Принтеры, МФУ, картриджи, тонер, драм-юниты и сервисный ЗИП")}</div>
          <div><strong>Оплата и ЭДО:</strong> ${escapeHtml(payMethods)} (${escapeHtml(sup.edo || "Диадок, СБИС")})</div>
          <div><strong>Логистика и контакты:</strong> ${escapeHtml(sup.delivery_label || "1-2 дня")} · Тел.: ${escapeHtml(sup.phone || "-")} · ${escapeHtml(sup.email || "-")}</div>
        </div>
      </div>
    `;
  }

  function renderCatalog() {
    const grid = document.getElementById("catalogGrid");
    const tableWrap = document.getElementById("catalogTableWrap");
    const tbody = document.getElementById("catalogTableBody");

    if (state.viewMode === "table") {
      if (grid) grid.style.display = "none";
      if (tableWrap) tableWrap.style.display = "block";
      renderTableView(tbody, state.items);
    } else {
      if (tableWrap) tableWrap.style.display = "none";
      if (grid) {
        grid.style.display = "grid";
        grid.className = state.viewMode === "compact" ? "catalog-grid compact-view" : "catalog-grid";

        if (!state.items.length) {
          const bannerEmptyHtml = renderActiveSupplierBanner();
          const portalSelected = state.activeSupplier && state.activeSupplier !== "all" && bannerEmptyHtml;
          const deadlineHint = state.deadlineDate
            ? `<div style="margin-top: 10px; font-size: 12.5px; color: var(--storm-accent-text);">Ни один склад с текущими фильтрами не успевает доставить к ${escapeHtml(formatRuDateLabel(state.deadlineDate))}. Включите «Срочный авиа-тариф» или сдвиньте плановую дату.</div>`
            : "";
          grid.innerHTML = bannerEmptyHtml + `
            <div style="grid-column: 1 / -1; text-align: center; padding: 40px 18px; color: var(--storm-text-primary);">
              <div style="font-size: 17px; font-weight: 700; color: var(--storm-text-primary); margin-bottom: 6px;">${portalSelected ? "Прямые публичные карточки без авторизации отсутствуют" : "Предложений не найдено"}</div>
              <div style="font-size: 13px; color: var(--storm-text-primary);">${portalSelected ? "Система отображает только подлинные собственные цены и остатки каждого сайта. Используйте кнопку «Открыть поиск на сайте площадки» или загрузите дилерский прайс-лист (XML/CSV/XLSX) выше." : "Попробуйте смягчить поисковый запрос или сбросить фильтры"}</div>
              ${deadlineHint}
            </div>
          `;
          return;
        }

        const bannerHtml = renderActiveSupplierBanner();
        grid.innerHTML = bannerHtml + state.items.map(createCardHtml).join("");
        attachCardListeners(grid);
      }
    }
  }

  function appendItemsToDom(newItems) {
    if (!newItems || !newItems.length) return;

    const grid = document.getElementById("catalogGrid");
    const tbody = document.getElementById("catalogTableBody");

    if (state.viewMode === "table" && tbody) {
      const fragment = document.createRange().createContextualFragment(
        newItems.map(createTableRowHtml).join("")
      );
      tbody.appendChild(fragment);
    } else if (grid) {
      const fragment = document.createRange().createContextualFragment(
        newItems.map(createCardHtml).join("")
      );
      grid.appendChild(fragment);
      attachCardListeners(grid);
    }

    updateStatsSummaryBar();
  }

  // ==========================================================================
  // 6. CARD TEMPLATE (ZERO SLICING, 100% COMPLETE INFO, PURE WHITE TEXT)
  // ==========================================================================

  function renderConsumerMarketplacesRow(item) {
    const queryRaw = (item.oem_part && !/^(ZZ|REG|KNS|SC|POS|CM|CD|LAZ)-/i.test(item.oem_part))
      ? `${item.brand || ""} ${item.oem_part}`.trim()
      : (item.title || item.oem_part || "").slice(0, 65).trim();
    const q = encodeURIComponent(queryRaw);
    const mps = [
      { label: "WB", title: "Найти и оплатить картой на Wildberries", url: `https://www.wildberries.ru/catalog/0/search.aspx?search=${q}` },
      { label: "Ozon", title: "Найти и оплатить картой на Ozon (розница)", url: `https://www.ozon.ru/search/?text=${q}` },
      { label: "Я.Маркет", title: "Найти и оплатить картой / Сплит на Яндекс Маркете", url: `https://market.yandex.ru/search?text=${q}` },
      { label: "Мегамаркет", title: "Найти и оплатить картой / СберСпасибо на Мегамаркете", url: `https://megamarket.ru/catalog/?q=${q}` },
      { label: "Авито", title: "Найти с безопасной оплатой картой в Авито Доставке", url: `https://www.avito.ru/rossiya/orgtehnika_i_rashodniki?q=${q}` }
    ];
    return `
      <div class="card-mp-quick-row">
        <span class="card-mp-label">По карте на МП:</span>
        <div class="card-mp-pills">
          ${mps.map(m => `<a class="mp-quick-pill" href="${escapeHtml(m.url)}" target="_blank" rel="noopener noreferrer" title="${escapeHtml(m.title)}">${escapeHtml(m.label)}</a>`).join("")}
        </div>
      </div>
    `;
  }

  function resolveItemImagePair(item) {
    const cat = String(item.category || "parts_zip").toLowerCase();
    const sub = String(item.subcategory || "").toLowerCase();
    const brand = String(item.brand || "OEM").slice(0, 14).replace(/[<>&"']/g, "");
    const code = String(item.oem_part || item.sku || "PART").slice(0, 16).replace(/[<>&"']/g, "");

    let accent = "#6366f1";
    let art = `<rect x="70" y="56" width="180" height="72" rx="8" fill="#1e293b" stroke="#475569" stroke-width="2"/><rect x="92" y="74" width="136" height="14" rx="3" fill="#0f172a" stroke="#6366f1" stroke-width="1.2"/><rect x="92" y="96" width="90" height="10" rx="2" fill="#334155"/>`;

    if (cat === "computers_laptops" || sub.includes("ноутбук") || sub.includes("монитор") || sub.includes("пк") || sub.includes("сервер")) {
      accent = "#38bdf8";
      if (sub.includes("ноутбук")) {
        art = `<rect x="85" y="46" width="150" height="84" rx="6" fill="#1e293b" stroke="#38bdf8" stroke-width="2"/><rect x="93" y="54" width="134" height="68" rx="3" fill="#0f172a"/><path d="M65 132 L255 132 L242 142 L78 142 Z" fill="#334155" stroke="#64748b" stroke-width="1.5"/>`;
      } else if (sub.includes("монитор")) {
        art = `<rect x="75" y="42" width="170" height="90" rx="6" fill="#1e293b" stroke="#06b6d4" stroke-width="2"/><rect x="83" y="50" width="154" height="74" rx="2" fill="#0f172a"/><rect x="148" y="132" width="24" height="10" fill="#475569"/><rect x="122" y="141" width="76" height="5" rx="2" fill="#64748b"/>`;
      } else {
        art = `<rect x="105" y="40" width="110" height="102" rx="6" fill="#1e293b" stroke="#38bdf8" stroke-width="2"/><rect x="117" y="52" width="86" height="14" rx="2" fill="#0f172a" stroke="#38bdf8" stroke-width="1"/><rect x="117" y="72" width="86" height="14" rx="2" fill="#0f172a" stroke="#334155" stroke-width="1"/><circle cx="160" cy="114" r="15" fill="#0f172a" stroke="#38bdf8" stroke-width="1.5"/>`;
      }
    } else if (cat === "pc_components") {
      accent = "#a855f7";
      art = `<rect x="72" y="48" width="176" height="88" rx="8" fill="#0f172a" stroke="#a855f7" stroke-width="2"/><rect x="92" y="64" width="58" height="56" rx="6" fill="#1e293b" stroke="#38bdf8" stroke-width="1.5"/><rect x="104" y="76" width="34" height="32" rx="3" fill="#1e1b4b" stroke="#a855f7" stroke-width="1.5"/><rect x="164" y="64" width="64" height="12" rx="2" fill="#1e293b" stroke="#34d399" stroke-width="1"/><rect x="164" y="82" width="64" height="12" rx="2" fill="#1e293b" stroke="#34d399" stroke-width="1"/><rect x="164" y="102" width="48" height="18" rx="3" fill="#311042" stroke="#c084fc" stroke-width="1"/>`;
    } else if (cat === "consumables") {
      accent = "#3b82f6";
      art = `<path d="M65 72 L85 52 L235 52 L255 72 L250 118 L70 118 Z" fill="#1e293b" stroke="#3b82f6" stroke-width="2"/><rect x="80" y="110" width="160" height="12" rx="6" fill="#10b981"/>`;
    }

    const svgRaw = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200" width="320" height="200"><rect width="320" height="200" rx="10" fill="#0b0f17"/>${art}<rect x="16" y="154" width="288" height="28" rx="6" fill="#0f172a" stroke="${accent}" stroke-width="1.5"/><text x="28" y="172" font-family="Segoe UI, sans-serif" font-size="11" font-weight="700" fill="${accent}">${brand}</text><text x="135" y="172" font-family="Consolas, monospace" font-size="11" font-weight="600" fill="#ffffff">${code}</text></svg>`;
    const svgThumbUrl = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svgRaw);
    let ext = (item.external_image_url || "").trim();
    if (ext) {
      ext = ext
        .replace("://cdn.insales-shop.ru/", "://static.insales.ru/")
        .replace("://static-eu.insales.ru/", "://static.insales.ru/");
      try {
        ext = encodeURI(decodeURI(ext));
      } catch (_) {}
    }
    const isStaticMode = Boolean(window.stormNet && window.stormNet.isStaticMode && window.stormNet.isStaticMode());
    const proxyUrl = isStaticMode
      ? ""
      : `${API_BASE}/api/image-proxy?url=${encodeURIComponent(ext)}&cat=${encodeURIComponent(cat)}&sub=${encodeURIComponent(sub)}&brand=${encodeURIComponent(brand)}&code=${encodeURIComponent(code)}&title=${encodeURIComponent(String(item.title || "").slice(0, 90))}`;
    // Prefer direct verified CDN URL -> fallback Stage 1: backend /api/image-proxy -> Stage 2: SVG only if no real photo exists
    const needsProxyPrimary = !isStaticMode && ext && (ext.includes("cdn.kns.ru/") || ext.includes("zipzip.ru/") || ext.includes("rm-company.ru/"));
    const imgSrc = (ext && ext.startsWith("http")) ? (needsProxyPrimary ? proxyUrl : ext) : (isStaticMode ? svgThumbUrl : proxyUrl);
    return { imgSrc, proxyUrl, svgThumbUrl };
  }

  function handleImgError(imgEl) {
    if (!imgEl) return;
    const stage = Number(imgEl.dataset.fbStage || "0");
    const proxyUrl = imgEl.dataset.proxy || "";
    const svgUrl = imgEl.dataset.svg || "";
    if (stage === 0 && proxyUrl && imgEl.getAttribute("src") !== proxyUrl) {
      imgEl.dataset.fbStage = "1";
      imgEl.removeAttribute("referrerpolicy");
      imgEl.src = proxyUrl;
      return;
    }
    imgEl.onerror = null;
    if (svgUrl) {
      imgEl.src = svgUrl;
    }
  }

  function createCardHtml(item) {
    const originBadge = getOriginBadgeHtml(item.origin_type);
    const liveBadge = item.is_oem_bridge
      ? `<span class="badge badge-live" title="Эталонная позиция OEM с прямым переходом на выбранную площадку">${getSvg("external", 11)} OEM-МОСТ РФ</span>`
      : (item.is_live_scraped ? `<span class="badge badge-live">${getSvg("pulse", 11)} LIVE РФ</span>` : "");
    const cardPayBadge = item.has_card_payment !== false ? `<span class="badge badge-card-pay">Картой / СБП</span>` : "";
    const priceDelta = (item.prev_price_rub && item.prev_price_rub > item.price_rub)
      ? `<span class="badge badge-price-drop">-${Math.round((1 - item.price_rub / item.prev_price_rub) * 100)}%</span>`
      : "";

    // Image fallback SVG Studio & Image Proxy
    const { imgSrc, proxyUrl, svgThumbUrl } = resolveItemImagePair(item);

    // ZERO SLICING: Render 100% of all compatibility printer models
    const compatTags = Array.isArray(item.compatibility) && item.compatibility.length
      ? item.compatibility.map(c => `<span class="compat-tag">${escapeHtml(c)}</span>`).join("")
      : `<span class="compat-tag">Универсальная совместимость</span>`;

    // ZERO SLICING: Render 100% of payment methods
    const paymentChips = Array.isArray(item.payment_methods) && item.payment_methods.length
      ? item.payment_methods.map(p => escapeHtml(p)).join(" · ")
      : "Безнал с НДС 20%";

    // ZERO SLICING: Wholesale prices
    const wholesaleRow = item.wholesale_tier
      ? `<div class="price-wholesale">${escapeHtml(item.wholesale_tier)}</div>`
      : (item.wholesale_price_rub ? `<div class="price-wholesale">Опт от ${item.wholesale_min_qty || 3} шт.: ${formatPrice(item.wholesale_price_rub)}</div>` : "");

    // Honest per-site Stock details (exact piece count ONLY when website publishes it)
    const itemInStock = isItemInStock(item);
    const stockText = escapeHtml(formatStockDisplay(item, false));

    return `
      <article class="product-card" data-item-id="${item.id}">
        <!-- Top Badges -->
        <div class="card-header-row">
          <div class="card-badges-left">
            ${originBadge}
            ${cardPayBadge}
            ${liveBadge}
            ${priceDelta}
          </div>
          <div style="display:flex; align-items:center; gap:6px;">
            <span class="brand-pill copy-pill">${escapeHtml(item.brand || "ЗИП")}</span>
            <button type="button" class="fav-star-btn ${(window.stormFeatures && window.stormFeatures.isFavorite(item.id)) ? 'is-fav' : ''}" data-fav-id="${escapeHtml(item.id)}" onclick="window.stormFeatures && window.stormFeatures.toggleFavorite('${escapeHtml(item.id)}', event)" title="Добавить в избранное">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon></svg>
            </button>
          </div>
        </div>

        <!-- Contain Image -->
        <div class="card-image-box" onclick="window.stormApp.openDetailModal('${item.id}')">
          <img src="${imgSrc}" data-proxy="${escapeHtml(proxyUrl)}" data-svg="${svgThumbUrl}" alt="${escapeHtml(item.title)}" loading="lazy" onerror="window.stormApp.handleImgError(this)">
        </div>

        <!-- Full Title (Zero Truncation) -->
        <h3 class="product-title no-truncate" onclick="window.stormApp.openDetailModal('${item.id}')">
          ${escapeHtml(item.title)}
        </h3>

        <!-- Copyable Article & SKU Row -->
        <div class="card-articles-row">
          <button class="copy-pill" onclick="window.stormApp.copyText('${escapeHtml(item.oem_part)}', 'OEM')" title="Нажмите, чтобы скопировать OEM">
            ${getSvg("copy", 12)}
            <span>OEM: <strong class="oem-part-val">${escapeHtml(item.oem_part || "-")}</strong></span>
          </button>
          <button class="copy-pill" onclick="window.stormApp.copyText('${escapeHtml(item.sku)}', 'Артикул')" title="Нажмите, чтобы скопировать артикул">
            ${getSvg("copy", 12)}
            <span>Арт.: <strong class="sku-val">${escapeHtml(item.sku || "-")}</strong></span>
          </button>
        </div>

        <!-- Compatibility Box (100% of all models) -->
        <div class="card-compat-block">
          <div class="compat-label">Совместимость:</div>
          <div class="compat-tags-container">
            ${compatTags}
          </div>
        </div>

        <!-- Specs Row (100% of specs) -->
        <div class="card-specs-row">
          ${renderItemSpecs(item.specs)}
        </div>

        <!-- Bottom Financial, Logistics, Supplier & Actions Stack (Zero Overlap) -->
        <div class="card-bottom-stack">
          <div class="card-price-section">
            <div class="price-main-wrap">
              <div class="price-row-top">
                <span class="price-val tabular-nums">${formatPrice(item.price_rub)}</span>
                ${item.prev_price_rub && item.prev_price_rub > item.price_rub ? `<span class="price-prev tabular-nums">${formatPrice(item.prev_price_rub)}</span>` : ""}
              </div>
              <span class="price-vat-label">${escapeHtml(item.vat_label || "С НДС 20%")}</span>
              ${wholesaleRow}
            </div>
            <div class="stock-badge-wrap">
              <span class="stock-val tabular-nums ${itemInStock ? 'in-stock' : 'on-order'}">${stockText}</span>
              <span class="stock-city">${escapeHtml(item.stock_city || "Москва")}</span>
            </div>
          </div>

          ${renderCardLogisticsPanel(item)}
          <div class="card-logistics-bar">
            <div class="logistics-item">
              <span class="logistics-label">${getSvg("truck", 13)}<span>${item.logistics ? "Доставка до пункта:" : "Срок поставки:"}</span></span>
              <span class="logistics-val">${escapeHtml(item.logistics ? `${item.logistics.transit_label} (к ${item.logistics.eta_label})` : (item.delivery_label || "1-2 дня"))}</span>
            </div>
            <div class="logistics-item">
              <span class="logistics-label">${getSvg("shield", 13)}<span>Условия оплаты:</span></span>
              <span class="logistics-val">${paymentChips} (<span class="payment-score-pill">${item.payment_score || 9.5}/10</span>)</span>
            </div>
          </div>

          <div class="card-supplier-box">
            <div class="supplier-header-line">
              <a class="supplier-direct-link" href="${escapeHtml(resolveDirectProductUrl(item))}" target="_blank" rel="noopener noreferrer" title="Перейти сразу к выбранной позиции на сайте поставщика">
                <span>${escapeHtml(item.supplier ? item.supplier.name : "Федеральный склад")}</span>
                ${getSvg("external", 11)}
              </a>
              <span class="supplier-rating tabular-nums">Рейтинг: ${item.supplier && item.supplier.rating ? item.supplier.rating : "4.9"}</span>
            </div>
            <div class="supplier-contacts-line">
              <a class="contact-link supplier-phone tabular-nums" href="tel:${escapeHtml((item.supplier && item.supplier.phone ? item.supplier.phone : '+74951000000').replace(/[^+0-9]/g, ''))}">
                ${getSvg("phone", 12)}
                <span>${escapeHtml(item.supplier && item.supplier.phone ? item.supplier.phone : "+7 (495) 100-00-00")}</span>
              </a>
              ${item.supplier && item.supplier.email ? `
              <a class="contact-link supplier-email" href="mailto:${escapeHtml(item.supplier.email)}">
                ${getSvg("mail", 12)}
                <span>${escapeHtml(item.supplier.email)}</span>
              </a>` : ""}
            </div>
            <div class="supplier-meta-row">
              <span>г. ${escapeHtml(item.supplier && item.supplier.city ? item.supplier.city : "Москва")}</span>
              ${renderEdoPills(item.supplier ? (item.supplier.edo_provider || item.supplier.edo || "Диадок, СБИС") : "Диадок, СБИС", true)}
            </div>
          </div>

          ${renderConsumerMarketplacesRow(item)}

          <div class="card-bottom-actions">
            <button class="storm-btn storm-btn-outline" onclick="window.stormApp.openDetailModal('${item.id}')" title="Сравнить цены и характеристики по OEM">
              ${getSvg("compare", 13)}
              <span>Сравнить</span>
            </button>
            <button class="storm-btn storm-btn-primary" onclick="window.stormApp.addToCart('${item.id}')" title="Добавить в спецификацию">
              ${getSvg("cart", 13)}
              <span>В заявку</span>
            </button>
            <a class="storm-btn storm-btn-supplier-link" href="${escapeHtml(resolveDirectProductUrl(item))}" target="_blank" rel="noopener noreferrer" title="Быстрый переход к выбранной позиции на сайте поставщика «${escapeHtml(item.supplier ? item.supplier.name : 'Поставщик')}»">
              ${getSvg("external", 13)}
              <span>На сайт</span>
            </a>
          </div>
        </div>
      </article>
    `;
  }

  function createTableRowHtml(item) {
    const { imgSrc, proxyUrl, svgThumbUrl } = resolveItemImagePair(item);

    return `
      <tr>
        <td>
          <div class="table-thumb">
            <img src="${imgSrc}" data-proxy="${escapeHtml(proxyUrl)}" data-svg="${svgThumbUrl}" alt="" loading="lazy" onerror="window.stormApp.handleImgError(this)">
          </div>
        </td>
        <td>
          <div style="font-weight: 700; color: var(--storm-text-primary); cursor: pointer;" onclick="window.stormApp.openDetailModal('${item.id}')">
            ${escapeHtml(item.title)}
          </div>
          <div style="font-size: 11.5px; color: var(--storm-text-primary); margin-top: 3px;">
            OEM: <strong style="color: var(--storm-accent);">${escapeHtml(item.oem_part || '-')}</strong> · Арт: ${escapeHtml(item.sku || '-')}
          </div>
        </td>
        <td style="color: var(--storm-text-primary);">${escapeHtml(item.brand || '-')}</td>
        <td>
          <div style="font-weight: 700; color: ${isItemInStock(item) ? 'var(--storm-success)' : 'var(--storm-text-secondary)'};">${escapeHtml(formatStockDisplay(item, true))}</div>
          <div style="font-size: 11px; color: var(--storm-text-primary);">${escapeHtml(item.logistics ? `Откуда: г. ${item.logistics.origin_city}` : (item.stock_city || 'Москва'))}</div>
          ${item.logistics && !item.logistics.same_city ? `<div style="font-size: 10.5px; color: var(--storm-text-secondary);">${escapeHtml(item.logistics.distance_label)}</div>` : ""}
        </td>
        <td style="color: var(--storm-text-primary);">
          ${item.logistics ? `
            <div style="font-weight: 700;">${escapeHtml(item.logistics.transit_label)} (к ${escapeHtml(item.logistics.eta_label)})</div>
            <div style="font-size: 11px; color: var(--storm-text-secondary);">${escapeHtml(item.logistics.carrier)}</div>
          ` : escapeHtml(item.delivery_label || '1-2 дня')}
        </td>
        <td>
          <div style="color: var(--storm-text-primary);">${escapeHtml(item.vat_label || 'С НДС 20%')}</div>
          <div style="font-size: 11px; color: var(--storm-text-primary);">${escapeHtml(item.payment_label || 'Отсрочка 30 дней')}</div>
        </td>
        <td>
          <a class="supplier-direct-link" href="${escapeHtml(resolveDirectProductUrl(item))}" target="_blank" rel="noopener noreferrer" title="Перейти к выбранной позиции на сайте поставщика">
            <span>${escapeHtml(item.supplier ? item.supplier.name : '-')}</span>
            ${getSvg("external", 11)}
          </a>
          <div style="font-size: 11px; color: var(--storm-text-primary); margin-top: 2px;">${escapeHtml(item.supplier ? item.supplier.phone : '')}</div>
        </td>
        <td style="white-space: nowrap;">
          ${item.logistics ? `
            <div class="tabular-nums" style="font-weight: 800; font-size: 14.5px; color: var(--storm-accent-text);">Итого: ${formatPrice(item.logistics.total_rub)}</div>
            <div class="tabular-nums" style="font-size: 11px; color: var(--storm-text-primary);">Товар ${formatPrice(item.price_rub)} + дост. ${item.logistics.shipping_rub <= 0 ? '0 ₽' : formatPrice(item.logistics.shipping_rub)}</div>
          ` : `
            <div class="tabular-nums" style="font-weight: 700; font-size: 14.5px; color: var(--storm-text-primary);">${formatPrice(item.price_rub)}</div>
            ${item.wholesale_tier ? `<div style="font-size: 10.5px; color: var(--storm-accent-text);">${escapeHtml(item.wholesale_tier)}</div>` : ''}
          `}
        </td>
        <td style="white-space: nowrap;">
          <div class="table-actions-group">
            <button class="storm-btn storm-btn-outline storm-btn-sm" onclick="window.stormApp.openDetailModal('${item.id}')" title="Сравнить цены по OEM">
              ${getSvg("compare", 12)}
              <span>Сравнить</span>
            </button>
            <button class="storm-btn storm-btn-primary storm-btn-sm" onclick="window.stormApp.addToCart('${item.id}')" title="В спецификацию">
              ${getSvg("cart", 12)}
              <span>В заявку</span>
            </button>
            <a class="storm-btn storm-btn-supplier-link storm-btn-sm" href="${escapeHtml(resolveDirectProductUrl(item))}" target="_blank" rel="noopener noreferrer" title="Перейти к позиции на сайте поставщика «${escapeHtml(item.supplier ? item.supplier.name : 'Поставщик')}»">
              ${getSvg("external", 12)}
              <span>На сайт</span>
            </a>
          </div>
        </td>
      </tr>
    `;
  }

  function renderTableView(tbody, items) {
    if (!tbody) return;
    if (!items || !items.length) {
      tbody.innerHTML = `<tr><td colspan="9" style="text-align: center; padding: 24px; color: var(--storm-text-primary);">Предложений не найдено</td></tr>`;
      return;
    }
    tbody.innerHTML = items.map(createTableRowHtml).join("");
  }

  function renderEdoPills(edoRaw, wrapMode = false) {
    const raw = String(edoRaw || "Диадок").trim();
    const parts = raw.split(/[,;+/]+/).map(p => p.trim()).filter(Boolean);
    const cls = wrapMode ? "edo-pills-wrap" : "edo-pills-group";
    if (!parts.length) return `<span class="${cls}"><span class="edo-pill">Диадок</span></span>`;
    return `<span class="${cls}">${parts.map(p => `<span class="edo-pill">${escapeHtml(p)}</span>`).join("")}</span>`;
  }

  function getOriginBadgeHtml(origin) {
    if (origin === "oem") return `<span class="badge badge-oem">Оригинал OEM</span>`;
    if (origin === "service_part") return `<span class="badge badge-service-part">ЗИП Узел</span>`;
    return `<span class="badge badge-compatible">Совместимый</span>`;
  }

  function attachCardListeners(container) {
    // 3D tactile button effects
    container.querySelectorAll(".storm-btn, .copy-pill").forEach(btn => {
      btn.addEventListener("mousedown", () => btn.classList.add("btn-pressed"));
      btn.addEventListener("mouseup", () => btn.classList.remove("btn-pressed"));
      btn.addEventListener("mouseleave", () => btn.classList.remove("btn-pressed"));
    });
  }

  // ==========================================================================
  // 7. BOTTOM PAGINATION BAR & INFINITE SCROLL SENTINEL
  // ==========================================================================

  function renderPaginationBar() {
    const bar = document.getElementById("catalogPaginationBar");
    const infoText = document.getElementById("paginationInfoText");
    const btnLoadMore = document.getElementById("btnLoadMore");
    const btnLoadMoreText = document.getElementById("btnLoadMoreText");
    const pagesGroup = document.getElementById("paginationNavPages");
    if (!bar) return;

    const total = state.totalFilteredCount;
    const currentCount = state.items.length;
    const curPage = state.page;
    const totalPages = Math.max(1, Math.ceil(total / state.perPage));
    state.totalPages = totalPages;

    if (total === 0) {
      if (infoText) infoText.textContent = "Предложений не найдено";
      if (btnLoadMore) btnLoadMore.style.display = "none";
      if (pagesGroup) pagesGroup.innerHTML = "";
      return;
    }

    if (infoText) {
      infoText.textContent = `Показано ${formatRuNumber(currentCount)} из ${formatRuNumber(total)} предложений (Страница ${curPage} из ${totalPages})`;
    }

    // Load More Button
    if (btnLoadMore && btnLoadMoreText) {
      if (currentCount >= total || curPage >= totalPages) {
        btnLoadMore.style.display = "none";
      } else {
        btnLoadMore.style.display = "inline-flex";
        const remaining = total - currentCount;
        const nextBatch = Math.min(state.perPage, remaining);
        btnLoadMoreText.textContent = `Загрузить ещё ${nextBatch} предложений`;
      }
    }

    // Explicit Page Navigation Group
    if (pagesGroup) {
      if (totalPages <= 1) {
        pagesGroup.innerHTML = "";
        return;
      }

      let html = "";
      // First & Prev
      if (curPage > 1) {
        html += `<button class="pagination-page-btn" data-page="1" title="Первая страница">${getSvg("chevronsLeft", 14)}</button>`;
        html += `<button class="pagination-page-btn" data-page="${curPage - 1}" title="Предыдущая страница">${getSvg("chevronLeft", 14)}</button>`;
      }

      // Page numbers window (e.g. up to 5 surrounding pages)
      const windowRange = 2;
      const startPage = Math.max(1, curPage - windowRange);
      const endPage = Math.min(totalPages, curPage + windowRange);

      if (startPage > 1) {
        html += `<button class="pagination-page-btn" data-page="1">1</button>`;
        if (startPage > 2) html += `<span class="pagination-ellipsis">…</span>`;
      }

      for (let p = startPage; p <= endPage; p++) {
        html += `<button class="pagination-page-btn ${p === curPage ? 'active' : ''}" data-page="${p}">${p}</button>`;
      }

      if (endPage < totalPages) {
        if (endPage < totalPages - 1) html += `<span class="pagination-ellipsis">…</span>`;
        html += `<button class="pagination-page-btn" data-page="${totalPages}">${totalPages}</button>`;
      }

      // Next & Last
      if (curPage < totalPages) {
        html += `<button class="pagination-page-btn" data-page="${curPage + 1}" title="Следующая страница">${getSvg("chevronRight", 14)}</button>`;
        html += `<button class="pagination-page-btn" data-page="${totalPages}" title="Последняя страница">${getSvg("chevronsRight", 14)}</button>`;
      }

      pagesGroup.innerHTML = html;

      pagesGroup.querySelectorAll(".pagination-page-btn").forEach(btn => {
        btn.onclick = () => {
          const targetPage = Number(btn.getAttribute("data-page"));
          if (targetPage && targetPage !== state.page) {
            state.page = targetPage;
            state.autoScrollPagesCount = 0;
            fetchCatalog({ append: false, resetPage: false });
            const grid = document.getElementById("catalogGrid");
            if (grid) grid.scrollIntoView({ behavior: "smooth", block: "start" });
          }
        };
      });
    }
  }

  function setupScrollSentinel() {
    const sentinel = document.getElementById("scrollSentinel");
    if (!sentinel || typeof IntersectionObserver === "undefined") return;

    const observer = new IntersectionObserver((entries) => {
      const entry = entries[0];
      if (entry && entry.isIntersecting) {
        if (
          !state.isLoading &&
          !state.isLoadingMore &&
          state.items.length < state.totalFilteredCount &&
          state.page < state.totalPages &&
          state.autoScrollPagesCount < state.maxAutoScrollPages
        ) {
          state.autoScrollPagesCount++;
          state.page++;
          fetchCatalog({ append: true, resetPage: false });
        }
      }
    }, {
      rootMargin: "350px 0px"
    });

    observer.observe(sentinel);
  }

  // ==========================================================================
  // 8. MODAL 1: PRODUCT DETAIL & SERVER-SIDE OEM PRICE COMPARISON
  // ==========================================================================

  async function openDetailModal(itemId) {
    const item = state.items.find(it => it.id === itemId);
    if (!item) return;

    const modal = document.getElementById("modalDetail");
    const body = document.getElementById("modalDetailBody");
    const title = document.getElementById("modalDetailTitle");
    if (!modal || !body) return;

    if (title) title.textContent = item.title;

    // Initial comparison matching from current in-memory items
    const inMemoryMatches = state.items.filter(it => it.oem_part && it.oem_part.toLowerCase() === (item.oem_part || "").toLowerCase());
    inMemoryMatches.sort((a, b) => a.price_rub - b.price_rub);

    body.innerHTML = renderModalDetailContent(item, inMemoryMatches);
    openModal("modalDetail");
    if (window.stormFeatures && window.stormFeatures.onDetailOpened) {
      window.stormFeatures.onDetailOpened(item);
    }

    // Server-side OEM comparison across the entire 8,500+ items catalog
    if (item.oem_part) {
      try {
        const cmpParams = new URLSearchParams({ oem: item.oem_part, id: item.id });
        if (state.destCity) cmpParams.set("dest", state.destCity);
        if (state.deadlineDate) cmpParams.set("deadline", state.deadlineDate);
        if (state.allowExpress) cmpParams.set("allow_express", "1");
        const compareUrl = `${API_BASE}/api/compare?${cmpParams.toString()}`;
        const res = await fetch(compareUrl);
        if (res.ok) {
          const cmpData = await res.json();
          const serverOffers = (cmpData.items || cmpData.offers || []).map(normalizeItem);
          if (serverOffers && serverOffers.length > 0) {
            serverOffers.sort((a, b) => {
              const ta = a.logistics ? a.logistics.total_rub : a.price_rub;
              const tb = b.logistics ? b.logistics.total_rub : b.price_rub;
              return ta - tb;
            });
            state.lastComparedOffers = serverOffers;
            const container = document.getElementById("modalCompareTableContainer");
            if (container) {
              container.innerHTML = renderComparisonTable(item, serverOffers);
            }
          }
        }
      } catch (err) {
        console.warn("STORM: /api/compare fallback to in-memory:", err.message);
      }
    }
  }

  function renderPortalOemLinksBar(item) {
    const oem = String(item.oem_part || item.sku || item.title || "").trim();
    if (!oem) return "";
    const q = encodeURIComponent(oem);
    const portals = (state.sources || []).filter(s => Number(s.items_count || 0) === 0 && s.search_url_tpl);
    if (!portals.length) return "";
    return `
      <div style="margin-top: 18px; padding: 14px 16px; background: var(--storm-bg-input); border: 1px solid var(--storm-border-subtle); border-radius: 10px;">
        <div style="font-size: 12.5px; font-weight: 700; color: var(--storm-text-primary); margin-bottom: 8px;">
          Быстрый переход к позиции «${escapeHtml(oem)}» на маркетплейсах с оплатой по карте (Wildberries, Ozon, Яндекс Маркет, Мегамаркет, М.Видео, Эльдорадо, Авито) и B2B-площадках (${portals.length}):
        </div>
        <div style="display: flex; flex-wrap: wrap; gap: 6px;">
          ${portals.map(p => {
            const href = String(p.search_url_tpl).replace("{query}", q);
            return `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer" class="storm-btn storm-btn-supplier-link storm-btn-sm" title="Открыть поиск «${escapeHtml(oem)}» напрямую на площадке «${escapeHtml(p.name)}»">${getSvg("external", 11)}<span>${escapeHtml(p.name)}</span></a>`;
          }).join("")}
        </div>
      </div>
    `;
  }

  function renderModalDetailContent(item, offers) {
    const { imgSrc, proxyUrl, svgThumbUrl } = resolveItemImagePair(item);

    // ZERO SLICING: Render 100% of specs in spacious 2-column grid
    const specsList = item.specs && typeof item.specs === "object" && Object.keys(item.specs).length
      ? `<div class="detail-specs-grid">` + Object.entries(item.specs).map(([k, v]) => `
          <div class="detail-spec-row">
            <span>${escapeHtml(k)}:</span>
            <strong style="text-align: right;">${escapeHtml(v)}</strong>
          </div>
        `).join("") + `</div>`
      : "<div style='color: var(--storm-text-primary);'>Характеристики уточняются у поставщика</div>";

    // ZERO SLICING: Render 100% of compatibility
    const compatList = Array.isArray(item.compatibility) && item.compatibility.length
      ? item.compatibility.map(c => `<span class="compat-tag">${escapeHtml(c)}</span>`).join("")
      : `<span class="compat-tag">Универсальная совместимость</span>`;

    // Wholesale tiers
    const wholesaleRow = item.wholesale_tier
      ? `<div style="font-size: 13px; color: var(--storm-accent-text); margin-top: 4px;">${escapeHtml(item.wholesale_tier)}</div>`
      : (item.wholesale_price_rub ? `<div style="font-size: 13px; color: var(--storm-accent-text); margin-top: 4px;">Опт от ${item.wholesale_min_qty || 3} шт.: ${formatPrice(item.wholesale_price_rub)}</div>` : "");

    return `
      <div class="detail-top-grid">
        <div>
          <div class="card-image-box" style="height: 220px; margin-bottom: 12px; background: var(--storm-bg-input); border-radius: 8px;">
            <img src="${imgSrc}" data-proxy="${escapeHtml(proxyUrl)}" data-svg="${svgThumbUrl}" alt="${escapeHtml(item.title)}" style="max-height: 100%; object-fit: contain;" onerror="window.stormApp.handleImgError(this)">
          </div>
          <div style="background: var(--storm-bg-solid); border: 1px solid var(--storm-border-subtle); border-radius: 8px; padding: 12px; color: var(--storm-text-primary);">
            <div style="font-size: 12px; color: var(--storm-text-primary); margin-bottom: 6px;">Поставщик:</div>
            <div style="font-size: 14px; font-weight: 700; color: var(--storm-text-primary);">${escapeHtml(item.supplier ? item.supplier.name : 'Федеральный дистрибьютор')}</div>
            <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; font-size: 12px; color: var(--storm-text-primary); margin-top: 6px;"><span>г. ${escapeHtml(item.supplier ? item.supplier.city : 'Москва')}</span>${renderEdoPills(item.supplier ? (item.supplier.edo_provider || item.supplier.edo || 'Диадок') : 'Диадок', true)}</div>
            <div style="font-size: 12px; color: var(--storm-text-primary); margin-top: 4px;">Тел: <a href="tel:${escapeHtml(item.supplier ? item.supplier.phone : '')}" style="color: var(--storm-accent-text);">${escapeHtml(item.supplier && item.supplier.phone ? item.supplier.phone : '-')}</a></div>
            <div style="font-size: 12px; color: var(--storm-text-primary); margin-top: 2px;">Email: <a href="mailto:${escapeHtml(item.supplier ? item.supplier.email : '')}" style="color: var(--storm-accent-text);">${escapeHtml(item.supplier && item.supplier.email ? item.supplier.email : '-')}</a></div>
          </div>
        </div>

        <div>
          <div style="font-size: 26px; font-weight: 800; color: var(--storm-text-primary); margin-bottom: 4px;" class="tabular-nums">
            ${formatPrice(item.price_rub)}
            <span style="font-size: 13px; font-weight: 600; color: var(--storm-success); margin-left: 8px;">${escapeHtml(item.vat_label || "С НДС 20%")}</span>
          </div>
          ${wholesaleRow}

          <div style="margin: 12px 0; display: flex; gap: 8px; flex-wrap: wrap;">
            <div class="copy-pill">
              <span>OEM: <strong>${escapeHtml(item.oem_part || "-")}</strong></span>
            </div>
            <div class="copy-pill">
              <span>Артикул: <strong>${escapeHtml(item.sku || "-")}</strong></span>
            </div>
            <div class="copy-pill">
              <span>Наличие на сайте: <strong style="color: ${isItemInStock(item) ? 'var(--storm-success)' : 'var(--storm-text-secondary)'};">${escapeHtml(formatStockDisplay(item, true))}</strong></span>
            </div>
          </div>

          <div class="detail-actions-bar">
            <button class="storm-btn storm-btn-primary" onclick="window.stormApp.addToCart('${item.id}')">
              ${getSvg("cart", 15)}
              <span>Добавить в заявку</span>
            </button>
            <a class="storm-btn storm-btn-supplier-link" href="${escapeHtml(resolveDirectProductUrl(item))}" target="_blank" rel="noopener noreferrer" title="Открыть именно эту выбранную позицию на сайте поставщика">
              ${getSvg("external", 15)}
              <span>Открыть позицию на сайте «${escapeHtml(item.supplier ? item.supplier.name : 'поставщика')}»</span>
            </a>
          </div>

          <div style="margin-top: 14px;">
            <h4 style="font-size: 13px; font-weight: 700; color: var(--storm-text-primary); margin-bottom: 6px;">Полные технические характеристики (100%):</h4>
            <div style="font-size: 12.5px;">${specsList}</div>
          </div>

          <div style="margin-top: 14px;">
            <h4 style="font-size: 13px; font-weight: 700; color: var(--storm-text-primary); margin-bottom: 6px;">Полный список совместимых устройств:</h4>
            <div class="compat-tags-container" style="max-height: 140px; overflow-y: auto;">${compatList}</div>
          </div>
        </div>
      </div>

      ${renderModalLogisticsSection(item)}
      <!-- OEM Comparison Table Section -->
      <div id="modalCompareTableContainer" style="margin-top: 20px;">
        ${renderComparisonTable(item, offers)}
      </div>
      ${renderPortalOemLinksBar(item)}
    `;
  }

  function renderComparisonTable(currentItem, offers) {
    const cleanOffers = Array.isArray(offers) && offers.length ? offers : (currentItem ? [currentItem] : []);
    if (!cleanOffers.length) {
      return "";
    }
    const singleNote = cleanOffers.length === 1
      ? `<div style="margin-top: 8px; font-size: 12px; color: var(--storm-text-secondary);">В открытых каталогах прямого парсинга артикул «${escapeHtml(currentItem.oem_part || currentItem.sku)}» представлен у 1 поставщика с собственной публичной ценой. Для проверки цены на закрытых B2B-порталах и маркетплейсах используйте прямые ссылки ниже.</div>`
      : "";

    return `
      <div>
        <h4 style="font-size: 14px; font-weight: 700; color: var(--storm-text-primary); margin-bottom: 8px;">
          Собственные цены и остатки сайтов по артикулу «${escapeHtml(currentItem.oem_part || currentItem.sku)}» (${cleanOffers.length} ${cleanOffers.length === 1 ? 'прямое предложение' : 'прямых предложений'}):
        </h4>
        <div style="overflow-x: auto;">
          <table class="storm-table">
            <thead>
              <tr>
                <th>Поставщик и позиция на сайте</th>
                <th>Тип</th>
                <th>Остаток сайта</th>
                <th>Срок и ТК</th>
                <th>Оплата</th>
                <th>Цена сайта</th>
                ${cleanOffers.some(o => o.logistics) ? `<th>Доставка / Итого</th>` : ""}
                <th>Действие</th>
              </tr>
            </thead>
            <tbody>
              ${cleanOffers.map(offer => `
                <tr class="${offer.id === currentItem.id ? 'compare-row-current' : ''}">
                  <td>
                    <a class="supplier-direct-link" href="${escapeHtml(resolveDirectProductUrl(offer))}" target="_blank" rel="noopener noreferrer" title="Перейти к этой уникальной карточке на сайте поставщика">
                      <span>${escapeHtml(offer.supplier ? offer.supplier.name : '-')}</span>
                      ${getSvg("external", 11)}
                    </a>
                    <div style="font-size: 11.5px; color: var(--storm-text-primary); margin-top: 2px;">${escapeHtml(offer.title || '')}</div>
                    <div style="font-size: 11px; color: var(--storm-text-secondary); margin-top: 1px;">Арт. сайта: ${escapeHtml(offer.sku || '-')} · ${escapeHtml(offer.logistics ? `Склад: г. ${offer.logistics.origin_city}` : (offer.supplier ? offer.supplier.city : ''))}</div>
                  </td>
                  <td>${getOriginBadgeHtml(offer.origin_type)}</td>
                  <td><strong style="color: ${isItemInStock(offer) ? 'var(--storm-success)' : 'var(--storm-text-secondary)'};">${escapeHtml(formatStockDisplay(offer, true))}</strong></td>
                  <td style="color: var(--storm-text-primary);">
                    ${offer.logistics
                      ? `<div><strong>${escapeHtml(offer.logistics.transit_label)}</strong> (к ${escapeHtml(offer.logistics.eta_label)})</div><div style="font-size:11px;color:var(--storm-text-secondary);">${escapeHtml(offer.logistics.carrier)}</div>`
                      : escapeHtml(offer.delivery_label || '1-2 дн')}
                  </td>
                  <td>${renderEdoPills(offer.supplier && (offer.supplier.edo_provider || offer.supplier.edo) ? (offer.supplier.edo_provider || offer.supplier.edo) : "Диадок")}</td>
                  <td><strong class="tabular-nums" style="font-size: 14px; color: var(--storm-text-primary);">${formatPrice(offer.price_rub)}</strong></td>
                  ${cleanOffers.some(o => o.logistics) ? `
                    <td style="white-space: nowrap;">
                      ${offer.logistics ? `
                        <div class="tabular-nums" style="font-weight:800;color:var(--storm-accent-text);">${formatPrice(offer.logistics.total_rub)}</div>
                        <div class="tabular-nums" style="font-size:11px;color:var(--storm-text-secondary);">дост. ${offer.logistics.shipping_rub <= 0 ? '0 ₽' : formatPrice(offer.logistics.shipping_rub)}</div>
                      ` : '-'}
                    </td>
                  ` : ""}
                  <td style="white-space: nowrap;">
                    <div class="table-actions-group">
                      <button class="storm-btn storm-btn-primary storm-btn-sm" onclick="window.stormApp.addToCart('${offer.id}')">
                        ${getSvg("cart", 12)}
                        <span>В заявку</span>
                      </button>
                      <a class="storm-btn storm-btn-supplier-link storm-btn-sm" href="${escapeHtml(resolveDirectProductUrl(offer))}" target="_blank" rel="noopener noreferrer" title="Перейти именно на эту позицию на сайте поставщика «${escapeHtml(offer.supplier ? offer.supplier.name : 'Поставщик')}»">
                        ${getSvg("external", 12)}
                        <span>На сайт</span>
                      </a>
                    </div>
                  </td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
        ${singleNote}
      </div>
    `;
  }

  // ==========================================================================
  // 9. MODAL 2: SOURCES DIRECTORY & CONTACTS (100% REAL DETAILS, COUNTS & ACTIONS)
  // ==========================================================================

  let activeSourcesTab = "all";

  function openSourcesModal() {
    const modal = document.getElementById("modalSources");
    const tbody = document.getElementById("sourcesTableBody");
    const filterInput = document.getElementById("sourcesFilterInput");
    const titleEl = document.getElementById("modalSourcesTitle");
    if (!modal || !tbody) return;

    if (titleEl && state.sources.length) {
      const directTotal = state.sources.filter(s => Number(s.direct_items_count || 0) > 0).length;
      const liveOkTotal = state.sources.filter(s => s.status === "live_ok").length;
      titleEl.textContent = `Реестр ${state.sources.length} источников РФ (${directTotal} с базой цен, ${liveOkTotal} обновлены LIVE)`;
    }

    // Dynamic counts on tabs
    const cAll = state.sources.length;
    const cDirect = state.sources.filter(s => Number(s.direct_items_count || 0) > 0).length;
    const cLiveOk = state.sources.filter(s => s.status === "live_ok").length;
    const cMp = state.sources.filter(s => s.integration_mode === "api_marketplace").length;
    const cB2b = state.sources.filter(s => s.integration_mode === "vpn_or_feed").length;
    const cIssues = state.sources.filter(s => s.status === "waf" || s.status === "error").length;
    const tabLabels = {
      all: `Все источники (${cAll})`,
      direct: `С ценами и складом (${cDirect})`,
      live_ok: `Живой парсинг OK (${cLiveOk})`,
      marketplaces: `Маркетплейсы (${cMp})`,
      b2b: `B2B-порталы (${cB2b})`,
      issues: `WAF / Ошибки (${cIssues})`,
    };
    modal.querySelectorAll("[data-sources-tab]").forEach(btn => {
      const k = btn.getAttribute("data-sources-tab");
      if (tabLabels[k]) btn.textContent = tabLabels[k];
    });

    const getSortedAndFiltered = () => {
      const q = (filterInput ? filterInput.value : "").toLowerCase().trim();
      return [...state.sources]
        .filter(s => {
          if (activeSourcesTab === "direct" && Number(s.direct_items_count || 0) === 0) return false;
          if (activeSourcesTab === "live_ok" && s.status !== "live_ok") return false;
          if (activeSourcesTab === "marketplaces" && s.integration_mode !== "api_marketplace") return false;
          if (activeSourcesTab === "b2b" && s.integration_mode !== "vpn_or_feed") return false;
          if (activeSourcesTab === "issues" && s.status !== "waf" && s.status !== "error") return false;
          if (!q) return true;
          return (
            (s.name && s.name.toLowerCase().includes(q)) ||
            (s.legal_name && s.legal_name.toLowerCase().includes(q)) ||
            (s.group && s.group.toLowerCase().includes(q)) ||
            (s.group_label && s.group_label.toLowerCase().includes(q)) ||
            (s.assortment && s.assortment.toLowerCase().includes(q)) ||
            (s.city && s.city.toLowerCase().includes(q)) ||
            (s.inn && String(s.inn).toLowerCase().includes(q)) ||
            (s.edo && String(s.edo).toLowerCase().includes(q)) ||
            (s.phone && String(s.phone).toLowerCase().includes(q)) ||
            (s.email && String(s.email).toLowerCase().includes(q))
          );
        })
        .sort((a, b) => {
          const la = a.status === "live_ok" ? 1 : 0;
          const lb = b.status === "live_ok" ? 1 : 0;
          if (la !== lb) return lb - la;
          const da = Number(a.direct_items_count || 0);
          const db = Number(b.direct_items_count || 0);
          if ((da > 0) !== (db > 0)) return db > 0 ? 1 : -1;
          if (db !== da) return db - da;
          return Number(a.latency_ms || 999) - Number(b.latency_ms || 999);
        });
    };

    const tabBtns = modal.querySelectorAll("[data-sources-tab]");
    tabBtns.forEach(btn => {
      btn.classList.toggle("active", btn.getAttribute("data-sources-tab") === activeSourcesTab);
      btn.onclick = () => {
        activeSourcesTab = btn.getAttribute("data-sources-tab") || "all";
        tabBtns.forEach(b => b.classList.toggle("active", b === btn));
        renderSourcesTable(tbody, getSortedAndFiltered());
      };
    });

    if (filterInput) {
      filterInput.value = "";
      filterInput.oninput = () => {
        renderSourcesTable(tbody, getSortedAndFiltered());
      };
    }

    renderSourcesTable(tbody, getSortedAndFiltered());
    openModal("modalSources");
  }

  function renderSourcesTable(tbody, sourcesList) {
    if (!sourcesList || !sourcesList.length) {
      tbody.innerHTML = `<tr><td colspan="9" style="text-align: center; padding: 28px; color: var(--storm-text-primary);">Источников по фильтру не найдено</td></tr>`;
      return;
    }

    tbody.innerHTML = sourcesList.map(s => {
      const directNum = Number(s.direct_items_count || 0);
      const isDirect = directNum > 0;
      const st = s.status || (isDirect ? "cached_ok" : "b2b_ready");
      const msTxt = s.latency_ms ? `${s.latency_ms} мс` : "-";
      const badgeMap = {
        live_ok: `LIVE OK · ${msTxt}`,
        cached_ok: `КЭШ · ${msTxt}`,
        b2b_ready: s.http_code === 200 ? `B2B 200 · ${msTxt}` : `B2B / Поиск`,
        waf: `WAF (${s.http_code || "Антибот"})`,
        error: `ОШИБКА ${s.http_code || ""}`,
      };
      const statusBadge = `<span class="src-status-pill src-status-${escapeHtml(st)} tabular-nums" title="${escapeHtml(s.error_message || s.gateway_status_label || '')}">${escapeHtml(badgeMap[st] || s.gateway_status_label || st)}</span>`;
      const syncMeta = s.live_fetched > 0
        ? `Свежий опрос: +${formatRuNumber(s.live_fetched)} поз. | Всего в базе: ${formatRuNumber(directNum)}`
        : (isDirect
            ? `В базе SQLite: ${formatRuNumber(directNum)} уник. поз.`
            : (s.error_message ? `Диагностика: ${s.error_message}` : `Портал B2B / Маркетплейс - прямой поиск или импорт YML/CSV`));
      const paySummary = Array.isArray(s.payment_methods) && s.payment_methods.length
        ? s.payment_methods.slice(0, 2).join(" · ")
        : (s.has_card_payment !== false ? "Оплата картой МИР / СБП" : "Счет с НДС 20%");
      const siteHref = s.website || s.url || "";

      return `
      <tr>
        <td>
          ${statusBadge}
        </td>
        <td>
          <div style="font-weight: 700; font-size: 13.5px; color: var(--storm-text-primary); cursor: pointer;" onclick="window.stormApp.selectSupplierFromModal('${escapeHtml(s.id)}')" title="Открыть каталог поставщика">
            ${escapeHtml(s.name)}
          </div>
          <div style="font-size: 11.5px; font-weight: 600; color: var(--storm-accent-text); margin-top: 3px;">${escapeHtml(syncMeta)}</div>
          <div style="font-size: 11px; color: var(--storm-text-secondary); margin-top: 2px;">${escapeHtml(s.legal_name || "")} · ${escapeHtml(paySummary)}</div>
        </td>
        <td>
          <div style="font-size: 12px; font-weight: 600; color: var(--storm-text-primary);">${escapeHtml(s.group_label || s.group || 'ЗИП и расходные материалы')}</div>
        </td>
        <td style="color: var(--storm-text-primary); font-weight: 600;">
          <div>${escapeHtml(s.city || 'Москва')}</div>
          <div style="font-size: 11px; color: var(--storm-text-secondary); font-weight: 500;">${escapeHtml(s.delivery_label || '1-2 дня')}</div>
        </td>
        <td><span class="tabular-nums" style="font-size: 12px; color: var(--storm-text-primary);">${escapeHtml(s.inn || '-')}</span></td>
        <td>${renderEdoPills(s.edo || s.edo_provider || 'Диадок')}</td>
        <td class="col-phone">
          <a href="tel:${escapeHtml((s.phone || '').replace(/[^+0-9]/g, ''))}" class="contact-link tabular-nums" style="font-size: 12px; font-weight: 600; white-space: nowrap; color: var(--storm-text-primary);">
            ${getSvg("phone", 12)}
            <span>${escapeHtml(s.phone || '-')}</span>
          </a>
        </td>
        <td class="col-email">
          <a href="mailto:${escapeHtml(s.email || '')}" class="contact-link" style="font-size: 12px; white-space: nowrap; color: var(--storm-accent-text);">
            ${getSvg("mail", 12)}
            <span>${escapeHtml(s.email || '-')}</span>
          </a>
        </td>
        <td style="text-align: right; white-space: nowrap;">
          <div class="table-actions-group" style="justify-content: flex-end;">
            <button class="storm-btn storm-btn-outline storm-btn-sm btn-refresh-src" onclick="window.stormFeatures && window.stormFeatures.refreshSingleSource('${escapeHtml(s.id)}', this)" title="Немедленно проверить и обновить «${escapeHtml(s.name)}»">
              <span>Обновить</span>
            </button>
            <button class="storm-btn storm-btn-primary storm-btn-sm" onclick="window.stormApp.selectSupplierFromModal('${escapeHtml(s.id)}')" title="Открыть каталог или досье поставщика">
              <span>${isDirect ? `Товары (${formatRuNumber(directNum)})` : "Досье"}</span>
            </button>
            <button class="storm-btn ${s.account_connected ? 'storm-btn-primary' : 'storm-btn-secondary'} storm-btn-sm" onclick="window.stormFeatures && window.stormFeatures.openSupplierAccountModal('${escapeHtml(s.id)}')" title="${s.account_connected ? 'B2B-аккаунт подключен - настроить или обновить' : 'Войти в B2B-аккаунт поставщика, указать API-ключ или защищенный URL прайса'}">
              <span>${s.account_connected ? "Аккаунт OK" : "Войти / API"}</span>
            </button>
            ${siteHref ? `<a href="${escapeHtml(siteHref)}" target="_blank" rel="noopener noreferrer" class="storm-btn storm-btn-outline storm-btn-sm" style="color: var(--storm-text-primary); gap: 4px;">${getSvg("external", 12)}<span>Сайт</span></a>` : ''}
          </div>
        </td>
      </tr>`;
    }).join("");
  }

  function selectSupplierFromModal(supplierId) {
    state.activeSupplier = supplierId || "all";
    const suppSel = document.getElementById("filterSupplier");
    if (suppSel) suppSel.value = state.activeSupplier;
    closeModal("modalSources");
    fetchCatalog({ resetPage: true });
    if (supplierId && supplierId !== "all") {
      const sup = (state.sources || []).find(s => s.id === supplierId);
      if (sup) {
        const dc = Number(sup.direct_items_count || 0);
        showToast(dc > 0 ? `Открыт каталог сайта «${sup.name}» (${formatRuNumber(dc)} уник. поз.)` : `Открыто досье площадки «${sup.name}» (прямой поиск / импорт прайса)`, "info");
      }
    }
  }

  function openFeedsModalForSupplier(supplierId) {
    closeModal("modalSources");
    openFeedsModal();
    if (supplierId) {
      const sel = document.getElementById("feedSupplierSelect");
      if (sel) sel.value = supplierId;
    }
  }

  // ==========================================================================
  // 10. MODAL 3: BOM CART & B2B COMMERCIAL SPECIFICATION EXPORT
  // ==========================================================================

  function openCartModal() {
    const modal = document.getElementById("modalCart");
    const body = document.getElementById("modalCartBody");
    if (!modal || !body) return;

    renderCartBody(body);
    openModal("modalCart");
  }

  function renderCartBody(body) {
    if (!state.cart || !state.cart.length) {
      body.innerHTML = `
        <div style="text-align: center; padding: 48px 18px; color: var(--storm-text-primary);">
          <div style="font-size: 16px; font-weight: 700; color: var(--storm-text-primary); margin-bottom: 6px;">Спецификация пуста</div>
          <div style="font-size: 13px; color: var(--storm-text-primary);">Добавляйте позиции из каталога для пакетного расчета и выгрузки</div>
        </div>
      `;
      return;
    }

    let totalSum = 0;
    let totalShip = 0;
    let hasLogi = false;
    state.cart.forEach(c => {
      totalSum += (c.price_rub * c.qty);
      const liveIt = state.items.find(it => it.id === c.id);
      const lg = (liveIt && liveIt.logistics) ? liveIt.logistics : c.logistics;
      if (lg && state.destCity) {
        hasLogi = true;
        totalShip += Number(lg.shipping_rub || 0);
      }
    });

    body.innerHTML = `
      <div style="overflow-x: auto; margin-bottom: 16px;">
        <table class="storm-table">
          <thead>
            <tr>
              <th>Наименование</th>
              <th>OEM / Артикул</th>
              <th>Поставщик</th>
              <th>Цена с НДС</th>
              <th>Количество</th>
              <th>Сумма</th>
              <th style="text-align: right;">Переход и действия</th>
            </tr>
          </thead>
          <tbody>
            ${state.cart.map((c, idx) => {
              const matchedItem = state.items.find(it => it.id === c.id);
              const itemUrl = c.product_url || (matchedItem ? resolveDirectProductUrl(matchedItem) : resolveDirectProductUrl(c));
              return `
              <tr>
                <td>
                  <a class="supplier-direct-link" href="${escapeHtml(itemUrl)}" target="_blank" rel="noopener noreferrer" title="Открыть эту позицию на сайте поставщика">
                    <span>${escapeHtml(c.title)}</span>
                  </a>
                </td>
                <td><span style="font-size: 12px; color: var(--storm-text-primary);">${escapeHtml(c.oem_part || c.sku || '-')}</span></td>
                <td style="color: var(--storm-text-primary);">${escapeHtml(c.supplier_name || 'Дистрибьютор')}</td>
                <td style="white-space: nowrap;"><span class="tabular-nums" style="font-weight: 700; color: var(--storm-text-primary);">${formatPrice(c.price_rub)}</span></td>
                <td>
                  <div style="display: flex; align-items: center; gap: 6px;">
                    <button class="storm-btn storm-btn-outline storm-btn-sm" style="width: 24px; height: 24px; padding: 0;" onclick="window.stormApp.updateCartQty(${idx}, ${c.qty - 1})">-</button>
                    <span class="tabular-nums" style="font-weight: 700; min-width: 20px; text-align: center; color: var(--storm-text-primary);">${c.qty}</span>
                    <button class="storm-btn storm-btn-outline storm-btn-sm" style="width: 24px; height: 24px; padding: 0;" onclick="window.stormApp.updateCartQty(${idx}, ${c.qty + 1})">+</button>
                  </div>
                </td>
                <td style="white-space: nowrap;"><strong class="tabular-nums" style="color: var(--storm-success); font-size: 14px;">${formatPrice(c.price_rub * c.qty)}</strong></td>
                <td style="white-space: nowrap; text-align: right;">
                  <div class="table-actions-group" style="justify-content: flex-end;">
                    <a class="storm-btn storm-btn-supplier-link storm-btn-sm" href="${escapeHtml(itemUrl)}" target="_blank" rel="noopener noreferrer" title="Быстрый переход к позиции на сайте поставщика">
                      ${getSvg("external", 12)}
                      <span>На сайт</span>
                    </a>
                    <button class="storm-btn storm-btn-outline storm-btn-sm" style="color: var(--storm-danger);" onclick="window.stormApp.removeFromCart(${idx})" title="Удалить из спецификации">
                      ${getSvg("trash", 12)}
                    </button>
                  </div>
                </td>
              </tr>`;
            }).join("")}
          </tbody>
        </table>
      </div>

      <div style="display: flex; flex-wrap: wrap; justify-content: flex-end; align-items: center; gap: 18px; padding-top: 14px; border-top: 1px solid var(--storm-border-subtle);">
        ${hasLogi ? `
          <div style="font-size: 12.5px; color: var(--storm-text-secondary);" class="tabular-nums">Товары: <strong>${formatPrice(totalSum)}</strong> · Доставка до г. ${escapeHtml(state.destLabel || state.destCity)}: <strong>${formatPrice(totalShip)}</strong></div>
          <div style="font-size: 13px; color: var(--storm-text-primary); font-weight: 700;">Итого с доставкой:</div>
          <div style="font-size: 22px; font-weight: 800; color: var(--storm-accent-text);" class="tabular-nums">${formatPrice(totalSum + totalShip)}</div>
        ` : `
          <div style="font-size: 13px; color: var(--storm-text-primary);">Итого по спецификации:</div>
          <div style="font-size: 22px; font-weight: 800; color: var(--storm-text-primary);" class="tabular-nums">${formatPrice(totalSum)}</div>
        `}
      </div>
    `;
  }

  function addToCart(itemId) {
    const item = state.items.find(i => i.id === itemId) || (state.lastComparedOffers || []).find(i => i.id === itemId);
    if (!item) return;

    const directUrl = resolveDirectProductUrl(item);
    const existing = state.cart.find(c => c.id === item.id);
    if (existing) {
      existing.qty += 1;
      if (!existing.product_url && directUrl) existing.product_url = directUrl;
    } else {
      state.cart.push({
        id: item.id,
        title: item.title,
        oem_part: item.oem_part,
        sku: item.sku,
        price_rub: item.price_rub,
        qty: 1,
        supplier_name: item.supplier ? item.supplier.name : "Дистрибьютор",
        supplier_id: item.supplier ? item.supplier.id : "",
        edo: item.supplier ? item.supplier.edo_provider : "Диадок",
        product_url: directUrl,
        category: item.category || "consumables",
        subcategory: item.subcategory || "",
        warehouse_city: item.stock_city || "Москва",
        supplier: item.supplier || null,
        logistics: item.logistics || null
      });
    }

    saveCart();
    updateCartBadge();
    showToast(`«${item.title}» добавлен в спецификацию`, "success");
  }

  function updateCartQty(idx, newQty) {
    if (newQty <= 0) {
      state.cart.splice(idx, 1);
    } else {
      state.cart[idx].qty = newQty;
    }
    saveCart();
    updateCartBadge();
    const body = document.getElementById("modalCartBody");
    if (body) renderCartBody(body);
  }

  function removeFromCart(idx) {
    state.cart.splice(idx, 1);
    saveCart();
    updateCartBadge();
    const body = document.getElementById("modalCartBody");
    if (body) renderCartBody(body);
  }

  function clearCart() {
    state.cart = [];
    saveCart();
    updateCartBadge();
    const body = document.getElementById("modalCartBody");
    if (body) renderCartBody(body);
  }

  function saveCart() {
    localStorage.setItem("storm_print_radar_cart", JSON.stringify(state.cart));
  }

  function updateCartBadge() {
    const badge = document.getElementById("cartCountBadge");
    if (badge) {
      const count = state.cart.reduce((sum, it) => sum + it.qty, 0);
      badge.textContent = String(count);
    }
  }

  function buildClientXlsxBlob(enrichedItems) {
    // Pure-JS uncompressed ZIP ECMA-376 OpenXML (.xlsx) fallback builder
    const enc = new TextEncoder();
    const xmlEsc = (s) => String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&apos;");

    const headers = [
      ["A", "№"],
      ["B", "ID позиции"],
      ["C", "Наименование товара"],
      ["D", "OEM / Партномер"],
      ["E", "Артикул (SKU)"],
      ["F", "Поставщик / Площадка"],
      ["G", "ЭДО / Оплата"],
      ["H", "Цена с НДС, ₽"],
      ["I", "Кол-во, шт."],
      ["J", "Сумма с НДС, ₽"],
      ["K", "В т.ч. НДС 20%, ₽"],
      ["L", "Прямая ссылка на сайт поставщика"]
    ];

    let rowsXml = `<row r="1" ht="26" customHeight="1"><c r="A1" s="1" t="inlineStr"><is><t>СПЕЦИФИКАЦИЯ НА ЗАКУПКУ B2B / B2C - STORM PRINT RADAR</t></is></c></row><row r="2" ht="8" customHeight="1"/>`;
    rowsXml += `<row r="3" ht="24" customHeight="1">` + headers.map(([col, lbl]) => `<c r="${col}3" s="2" t="inlineStr"><is><t>${xmlEsc(lbl)}</t></is></c>`).join("") + `</row>`;

    let totalQty = 0;
    let totalSum = 0;
    let totalVat = 0;
    const startRow = 4;

    enrichedItems.forEach((c, idx) => {
      const r = startRow + idx;
      const price = Number(Number(c.price_rub || 0).toFixed(2));
      const qty = Math.max(1, parseInt(c.qty || 1, 10));
      const sum = Number((price * qty).toFixed(2));
      const vat = Number((sum * 20 / 120).toFixed(2));
      totalQty += qty;
      totalSum = Number((totalSum + sum).toFixed(2));
      totalVat = Number((totalVat + vat).toFixed(2));

      rowsXml += `<row r="${r}" ht="21" customHeight="1">` +
        `<c r="A${r}" t="n"><v>${idx + 1}</v></c>` +
        `<c r="B${r}" t="inlineStr"><is><t>${xmlEsc(c.id)}</t></is></c>` +
        `<c r="C${r}" t="inlineStr"><is><t>${xmlEsc(c.title)}</t></is></c>` +
        `<c r="D${r}" t="inlineStr"><is><t>${xmlEsc(c.oem_part)}</t></is></c>` +
        `<c r="E${r}" t="inlineStr"><is><t>${xmlEsc(c.sku)}</t></is></c>` +
        `<c r="F${r}" t="inlineStr"><is><t>${xmlEsc(c.supplier_name)}</t></is></c>` +
        `<c r="G${r}" t="inlineStr"><is><t>${xmlEsc(c.edo)}</t></is></c>` +
        `<c r="H${r}" s="3" t="n"><v>${price.toFixed(2)}</v></c>` +
        `<c r="I${r}" t="n"><v>${qty}</v></c>` +
        `<c r="J${r}" s="3" t="n"><f>ROUND(H${r}*I${r},2)</f><v>${sum.toFixed(2)}</v></c>` +
        `<c r="K${r}" s="3" t="n"><f>ROUND(J${r}*20/120,2)</f><v>${vat.toFixed(2)}</v></c>` +
        `<c r="L${r}" t="inlineStr"><is><t>${xmlEsc(c.product_url)}</t></is></c>` +
        `</row>`;
    });

    const lastRow = Math.max(startRow, startRow + enrichedItems.length - 1);
    const sumRow = lastRow + 1;
    rowsXml += `<row r="${sumRow}" ht="24" customHeight="1">` +
      `<c r="A${sumRow}" s="2" t="inlineStr"><is><t>ИТОГО ПО СПЕЦИФИКАЦИИ (с НДС 20%):</t></is></c>` +
      `<c r="I${sumRow}" s="2" t="n"><f>SUM(I${startRow}:I${lastRow})</f><v>${totalQty}</v></c>` +
      `<c r="J${sumRow}" s="3" t="n"><f>SUM(J${startRow}:J${lastRow})</f><v>${totalSum.toFixed(2)}</v></c>` +
      `<c r="K${sumRow}" s="3" t="n"><f>SUM(K${startRow}:K${lastRow})</f><v>${totalVat.toFixed(2)}</v></c>` +
      `</row>`;

    const files = [
      ["[Content_Types].xml", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>`],
      ["_rels/.rels", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>`],
      ["xl/workbook.xml", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Спецификация B2B" sheetId="1" r:id="rId1"/></sheets></workbook>`],
      ["xl/_rels/workbook.xml.rels", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`],
      ["xl/styles.xml", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="1"><numFmt numFmtId="164" formatCode="#,##0.00\ &quot;₽&quot;"/></numFmts><fonts count="2"><font><sz val="10"/><name val="Segoe UI"/></font><font><b/><sz val="10"/><name val="Segoe UI"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/><xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs></styleSheet>`],
      ["xl/worksheets/sheet1.xml", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cols><col min="1" max="1" width="6" customWidth="1"/><col min="2" max="2" width="18" customWidth="1"/><col min="3" max="3" width="52" customWidth="1"/><col min="4" max="5" width="18" customWidth="1"/><col min="6" max="6" width="28" customWidth="1"/><col min="7" max="7" width="22" customWidth="1"/><col min="8" max="11" width="18" customWidth="1"/><col min="12" max="12" width="46" customWidth="1"/></cols><sheetData>${rowsXml}</sheetData></worksheet>`]
    ];

    const crcTable = new Uint32Array(256);
    for (let n = 0; n < 256; n++) {
      let c = n;
      for (let k = 0; k < 8; k++) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
      crcTable[n] = c >>> 0;
    }
    const crc32 = (bytes) => {
      let c = 0xffffffff;
      for (let i = 0; i < bytes.length; i++) c = crcTable[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
      return (c ^ 0xffffffff) >>> 0;
    };

    const localParts = [];
    const centralParts = [];
    let offset = 0;

    files.forEach(([name, content]) => {
      const nameBytes = enc.encode(name);
      const dataBytes = enc.encode(content);
      const crc = crc32(dataBytes);
      const size = dataBytes.length;

      const localHeader = new Uint8Array(30 + nameBytes.length);
      const lv = new DataView(localHeader.buffer);
      lv.setUint32(0, 0x04034b50, true);
      lv.setUint16(4, 20, true);
      lv.setUint16(6, 0x0800, true);
      lv.setUint16(8, 0, true);
      lv.setUint32(14, crc, true);
      lv.setUint32(18, size, true);
      lv.setUint32(22, size, true);
      lv.setUint16(26, nameBytes.length, true);
      localHeader.set(nameBytes, 30);

      const centralHeader = new Uint8Array(46 + nameBytes.length);
      const cv = new DataView(centralHeader.buffer);
      cv.setUint32(0, 0x02014b50, true);
      cv.setUint16(4, 20, true);
      cv.setUint16(6, 20, true);
      cv.setUint16(8, 0x0800, true);
      cv.setUint16(10, 0, true);
      cv.setUint32(16, crc, true);
      cv.setUint32(20, size, true);
      cv.setUint32(24, size, true);
      cv.setUint16(28, nameBytes.length, true);
      cv.setUint32(42, offset, true);
      centralHeader.set(nameBytes, 46);

      localParts.push(localHeader, dataBytes);
      centralParts.push(centralHeader);
      offset += localHeader.length + dataBytes.length;
    });

    const centralSize = centralParts.reduce((s, b) => s + b.length, 0);
    const eocd = new Uint8Array(22);
    const ev = new DataView(eocd.buffer);
    ev.setUint32(0, 0x06054b50, true);
    ev.setUint16(8, files.length, true);
    ev.setUint16(10, files.length, true);
    ev.setUint32(12, centralSize, true);
    ev.setUint32(16, offset, true);

    return new Blob([...localParts, ...centralParts, eocd], {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    });
  }

  async function exportBOMCsv() {
    if (!state.cart.length) {
      showToast("Спецификация пуста для выгрузки", "warning");
      return;
    }

    const enrichedItems = state.cart.map(c => {
      const matched = state.items.find(it => it.id === c.id);
      const purl = c.product_url || (matched ? resolveDirectProductUrl(matched) : resolveDirectProductUrl(c));
      const lg = (matched && matched.logistics) ? matched.logistics : (c.logistics || null);
      return {
        ...c,
        product_url: purl || "",
        origin_city: lg ? lg.origin_city : (c.warehouse_city || "Москва"),
        carrier: lg ? lg.carrier : "",
        transit_label: lg ? lg.transit_label : "",
        shipping_rub: lg ? lg.shipping_rub : 0
      };
    });

    const fileName = `STORM_PRINT_RADAR_BOM_${new Date().toISOString().substring(0, 10)}.xlsx`;
    let blob = null;

    try {
      const res = await fetch(`${API_BASE}/api/export-xlsx`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          items: enrichedItems,
          dest_city: state.destCity || "",
          deadline_date: state.deadlineDate || ""
        })
      });
      if (res.ok) {
        blob = await res.blob();
      }
    } catch (e) {
      // Fallback to instant client-side OpenXML .xlsx generator
    }

    if (!blob) {
      blob = buildClientXlsxBlob(enrichedItems);
    }

    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = fileName;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    showToast("Спецификация .XLSX успешно выгружена", "success");
  }

  function copyBOMRequestText() {
    if (!state.cart.length) {
      showToast("Спецификация пуста", "warning");
      return;
    }

    let text = "Запрос коммерческого предложения (STORM PRINT RADAR):\n\n";
    state.cart.forEach((c, idx) => {
      const matched = state.items.find(it => it.id === c.id);
      const purl = c.product_url || (matched ? resolveDirectProductUrl(matched) : resolveDirectProductUrl(c));
      text += `${idx + 1}. ${c.title} [OEM: ${c.oem_part || c.sku || 'б/н'}] - ${c.qty} шт. (Поставщик: ${c.supplier_name}) - ${purl}\n`;
    });
    text += "\nПрошу выставить счет с НДС 20% и направить через ЭДО.";

    navigator.clipboard.writeText(text).then(() => {
      showToast("Текст запроса скопирован в буфер", "success");
    }).catch(() => {
      showToast("Не удалось скопировать текст", "warning");
    });
  }

  // ==========================================================================
  // 11. MODAL 4: BULK OEM BATCH SPECIFICATION FILTER
  // ==========================================================================

  function openFeedsModal() {
    const sel = document.getElementById("feedSupplierSelect");
    if (sel && state.sources && state.sources.length) {
      sel.innerHTML = state.sources.map(s => `<option value="${escapeHtml(s.id)}">${escapeHtml(s.name)} (${escapeHtml(s.city || 'РФ')})</option>`).join("");
    }
    openModal("modalFeeds");
  }

  async function submitFeedImport() {
    const sel = document.getElementById("feedSupplierSelect");
    const fileInput = document.getElementById("feedFileInput");
    const urlInput = document.getElementById("feedUrlInput");
    const keyInput = document.getElementById("feedApiKeyInput");
    const cidInput = document.getElementById("feedClientIdInput");
    const btn = document.getElementById("btnSubmitFeedImport");

    const supplierId = sel ? sel.value : "custom_b2b";
    const feedUrl = urlInput ? urlInput.value.trim() : "";
    const apiKey = keyInput ? keyInput.value.trim() : "";
    const clientId = cidInput ? cidInput.value.trim() : "";
    const file = fileInput && fileInput.files && fileInput.files[0] ? fileInput.files[0] : null;

    if (!file && !feedUrl) {
      showToast("Выберите файл прайс-листа (.yml/.xml/.csv/.json) или укажите URL фида", "warning");
      return;
    }

    let content = "";
    let filename = "";
    if (file) {
      filename = file.name;
      content = await file.text();
    }

    if (btn) btn.disabled = true;
    try {
      const res = await fetch(`${API_BASE}/api/feeds/import`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          supplier_id: supplierId,
          content,
          filename,
          feed_url: feedUrl,
          api_key: apiKey,
          client_id: clientId
        })
      });
      const data = await res.json();
      if (data && data.ok) {
        showToast(`Импортировано ${formatRuNumber(data.imported)} позиций (добавлено: ${data.added}, обновлено: ${data.updated})`, "success");
        closeModal("modalFeeds");
        fetchCatalog({ resetPage: true });
      } else {
        showToast((data && data.message) || "Ошибка разбора прайс-листа", "warning");
      }
    } catch (e) {
      showToast("Ошибка отправки фида на сервер", "warning");
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function openBulkModal() {
    const input = document.getElementById("bulkArticlesInput");
    if (input) input.value = state.bulkOemList.join("\n");
    openModal("modalBulk");
  }

  function applyBulkSearch() {
    const input = document.getElementById("bulkArticlesInput");
    if (!input) return;

    const raw = input.value || "";
    const lines = raw.split(/[\r\n,;]+/).map(s => s.trim()).filter(Boolean);
    state.bulkOemList = Array.from(new Set(lines));

    closeModal("modalBulk");

    if (state.bulkOemList.length > 0) {
      showToast(`Применен пакетный фильтр по ${state.bulkOemList.length} артикулам`, "success");
    } else {
      showToast("Пакетный фильтр сброшен", "info");
    }

    fetchCatalog({ resetPage: true });
  }

  // ==========================================================================
  // 12. LIVE WEB SEARCH ACROSS RUSSIAN ENDPOINTS
  // ==========================================================================

  async function triggerLiveSearch(q) {
    const query = (q || state.searchQuery || "").trim();
    if (!query) {
      showToast("Введите артикул, модель или OEM для живого поиска", "info");
      return;
    }

    const btnLive = document.getElementById("btnLiveSearch");
    if (btnLive) {
      btnLive.disabled = true;
      btnLive.innerHTML = `${getSvg("pulse", 14)} <span>Ищем в РФ...</span>`;
    }

    showToast(`Запущен параллельный опрос складов РФ по запросу «${query}»…`, "info");

    try {
      const res = await fetch(`${API_BASE}/api/live-search?q=${encodeURIComponent(query)}`);
      if (!res.ok) throw new Error("HTTP " + res.status);
      const data = await res.json();
      if (data && data.items && data.items.length) {
        showToast(`Найдено ${data.items.length} живых предложений от поставщиков РФ!`, "success");
        // Prepend fresh live items to state
        const liveItems = data.items.map(normalizeItem);
        const existingIds = new Set(liveItems.map(it => it.id));
        state.items = liveItems.concat(state.items.filter(it => !existingIds.has(it.id)));
        state.totalFilteredCount = state.items.length;
        renderCatalog();
        renderPaginationBar();
      } else {
        showToast("По запросу на внешних складах позиций не найдено", "info");
      }
    } catch (e) {
      console.warn("STORM: Live search error:", e.message);
      showToast("Ошибка связи с сервером live-поиска", "warning");
    } finally {
      if (btnLive) {
        btnLive.disabled = false;
        btnLive.innerHTML = `${getSvg("search", 14)} <span>Живой веб-поиск РФ</span>`;
      }
    }
  }

  // ==========================================================================
  // 13. SERVER-SENT EVENTS (SSE) & COUNTDOWN TIMER
  // ==========================================================================

  function initEventStream() {
    if (window.stormNet && window.stormNet.isStaticMode && window.stormNet.isStaticMode()) {
      updateSyncIndicator(false, "Снапшот GitHub Pages");
      return;
    }
    if (typeof EventSource === "undefined") return;

    try {
      const evtSource = new EventSource(`${API_BASE}/api/events`);

      evtSource.addEventListener("connected", (e) => {
        try {
          const d = JSON.parse(e.data);
          if (d.next_refresh_in_sec !== undefined) {
            syncCountdownFromServer(d.next_refresh_in_sec);
          }
        } catch (_) {}
      });

      evtSource.addEventListener("tick", (e) => {
        try {
          const d = JSON.parse(e.data);
          if (d.next_refresh_in_sec !== undefined) {
            syncCountdownFromServer(d.next_refresh_in_sec);
          }
        } catch (_) {}
      });

      evtSource.addEventListener("sync_start", () => {
        state.isSyncing = true;
        updateSyncIndicator(true, "Синхронизация...");
      });

      evtSource.addEventListener("sync_progress", (e) => {
        try {
          const d = JSON.parse(e.data);
          if (window.stormFeatures) window.stormFeatures.updateSyncProgressBar(d);
          if (d.current) updateSyncIndicator(true, `${d.done}/${d.total}: ${d.current}`);
        } catch (_) {}
      });

      evtSource.addEventListener("sync_complete", (e) => {
        state.isSyncing = false;
        let fetched = 0;
        let liveOk = 0;
        try {
          const d = JSON.parse(e.data);
          if (d.next_refresh_in_sec !== undefined) syncCountdownFromServer(d.next_refresh_in_sec);
          fetched = Number(d.live_fetched || 0);
          liveOk = Number(d.live_sources_ok || 0);
        } catch (_) {}
        if (window.stormFeatures) {
          window.stormFeatures.updateSyncProgressBar(null);
          window.stormFeatures.loadWorkspaceState();
        }
        updateSyncIndicator(false, `${liveOk || state.sources.length} / ${state.sources.length || 112} источников РФ`);
        showToast(`Синхронизация завершена: ${liveOk} живых сайтов, обработано ${formatRuNumber(fetched)} свежих позиций`, "success");
        fetchCatalog({ append: false, resetPage: false, preserveScroll: true });
      });

      evtSource.onerror = () => {
        updateSyncIndicator(false, "Переподключение...");
      };
    } catch (e) {
      console.warn("STORM: SSE EventSource failed:", e);
    }

    // Smooth 1-second countdown synced with storm_refresh_deadline_ms
    updateCountdownRing();
    setInterval(() => {
      if (state.countdownSec > 0) {
        state.countdownSec = Math.max(0, state.countdownSec - 1);
        try {
          localStorage.setItem("storm_refresh_deadline_ms", String(Date.now() + state.countdownSec * 1000));
        } catch (_) {}
        updateCountdownRing();
      }
    }, 1000);
  }

  function updateCountdownRing() {
    const valEl = document.getElementById("countdownVal");
    const ringEl = document.getElementById("countdownProgressRing");
    if (!valEl) return;

    const totalSec = Math.max(0, Math.floor(Number(state.countdownSec) || 0));
    const mins = String(Math.floor(totalSec / 60)).padStart(2, "0");
    const secs = String(totalSec % 60).padStart(2, "0");
    valEl.textContent = `${mins}:${secs}`;

    if (ringEl) {
      const circumference = 2 * Math.PI * 9;
      const progress = state.countdownTotal > 0 ? Math.min(1, Math.max(0, totalSec / state.countdownTotal)) : 1;
      const offset = circumference - progress * circumference;
      ringEl.style.strokeDashoffset = String(offset.toFixed(2));
    }
  }

  function updateSyncIndicator(isSyncing, text) {
    const dot = document.getElementById("syncPulseDot");
    const label = document.getElementById("syncStatusText");
    if (dot) {
      if (isSyncing) dot.classList.add("syncing");
      else dot.classList.remove("syncing");
    }
    if (label && text) {
      label.textContent = text;
    }
  }

  async function triggerManualRefresh() {
    const btn = document.getElementById("btnRefresh");
    if (btn) btn.classList.add("spinning");
    updateSyncIndicator(true, "Живой опрос складов РФ...");
    showToast("Запущен живой опрос российских источников (обновление цен и остатков)...", "info");

    try {
      const rSync = await fetch(`${API_BASE}/api/refresh`, { method: "POST" });
      if (rSync.ok) {
        const dSync = await rSync.json();
        if (dSync.next_refresh_in_sec !== undefined) syncCountdownFromServer(dSync.next_refresh_in_sec);
      }
    } catch (e) {
      console.warn("STORM: POST /api/refresh error:", e);
    }

    fetchCatalog({ resetPage: false, preserveScroll: true }).finally(() => {
      setTimeout(() => {
        if (btn) btn.classList.remove("spinning");
      }, 600);
    });
  }

  // ==========================================================================
  // 14. MODAL MANAGEMENT (ESC DISMISSAL & FOCUS TRAP)
  // ==========================================================================

  function openModal(modalId) {
    const modal = document.getElementById(modalId);
    if (!modal) return;
    modal.classList.add("open");
    modal.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
  }

  function closeModal(modalId) {
    const modal = document.getElementById(modalId);
    if (!modal) return;
    modal.classList.remove("open");
    modal.setAttribute("aria-hidden", "true");
    if (!document.querySelector(".modal-backdrop.open")) {
      document.body.style.overflow = "";
    }
  }

  function closeAllModals() {
    document.querySelectorAll(".modal-backdrop.open").forEach(m => {
      m.classList.remove("open");
      m.setAttribute("aria-hidden", "true");
    });
    document.body.style.overflow = "";
  }

  // ==========================================================================
  // 15. TOAST NOTIFICATIONS (TAURUS TACTILE FEEDBACK)
  // ==========================================================================

  function showToast(message, type = "info") {
    const container = document.getElementById("toastContainer");
    if (!container) return;

    const toast = document.createElement("div");
    toast.className = `storm-toast storm-toast-${type}`;
    toast.innerHTML = `
      <div style="display: flex; align-items: center; gap: 8px;">
        ${type === "success" ? getSvg("check", 14) : getSvg("pulse", 14)}
        <span style="color: var(--storm-text-primary);">${escapeHtml(message)}</span>
      </div>
    `;

    container.appendChild(toast);
    setTimeout(() => toast.classList.add("show"), 10);
    setTimeout(() => {
      toast.classList.remove("show");
      setTimeout(() => toast.remove(), 250);
    }, 3200);
  }

  function copyText(text, label = "Текст") {
    if (!text) return;
    navigator.clipboard.writeText(text).then(() => {
      showToast(`${label} скопирован в буфер: ${text}`, "success");
    }).catch(() => {
      showToast("Не удалось скопировать", "warning");
    });
  }

  // ==========================================================================
  // 16. THEME SWITCHING (10 LANTASERVICE-STYLED THEMES, LANTA DEFAULT)
  // ==========================================================================

  const THEME_META_COLORS = {
    LANTA: "#1A6FB5",
    DAY: "#15568F",
    STORM: "#0D3B66",
    MIDNIGHT: "#312E81",
    OCEAN: "#0B4F6C",
    DARK: "#1E293B",
    NIGHT: "#081221",
    EMERALD: "#0B5336",
    CRIMSON: "#7F1D1D",
    CYBERPUNK: "#4A044E",
  };

  function applyTheme(themeName) {
    const valid = THEME_META_COLORS[themeName] ? themeName : "LANTA";
    state.theme = valid;
    document.documentElement.setAttribute("data-storm-theme", state.theme);
    localStorage.setItem("storm_theme", state.theme);
    localStorage.setItem("storm_theme_v22", state.theme);
    const metaTheme = document.getElementById("metaThemeColor");
    if (metaTheme) metaTheme.setAttribute("content", THEME_META_COLORS[state.theme]);
    const sel = document.getElementById("themeSelector");
    if (sel) sel.value = state.theme;
  }

  function setViewMode(mode) {
    state.viewMode = mode;
    localStorage.setItem("storm_view_mode", mode);
    document.querySelectorAll(".view-mode-btn").forEach(b => b.classList.remove("active"));

    const btnCards = document.getElementById("btnViewCards");
    const btnCompact = document.getElementById("btnViewCompact");
    const btnTable = document.getElementById("btnViewTable");

    if (mode === "cards" && btnCards) btnCards.classList.add("active");
    if (mode === "compact" && btnCompact) btnCompact.classList.add("active");
    if (mode === "table" && btnTable) btnTable.classList.add("active");

    renderCatalog();
  }

  // ==========================================================================
  // 17. EVENT LISTENERS SETUP
  // ==========================================================================

  function setupEventListeners() {
    // Search input with 160ms debounce
    const searchInput = document.getElementById("searchInput");
    const clearBtn = document.getElementById("btnSearchClear");
    if (searchInput) {
      searchInput.oninput = () => {
        clearTimeout(searchDebounceTimer);
        const val = searchInput.value;
        if (clearBtn) {
          if (val.length > 0) clearBtn.classList.add("visible");
          else clearBtn.classList.remove("visible");
        }
        searchDebounceTimer = setTimeout(() => {
          state.searchQuery = val;
          fetchCatalog({ resetPage: true });
        }, 160);
      };
      searchInput.onkeydown = (e) => {
        if (e.key === "Enter") {
          clearTimeout(searchDebounceTimer);
          state.searchQuery = searchInput.value;
          triggerLiveSearch(searchInput.value);
        }
      };
    }

    if (clearBtn) {
      clearBtn.onclick = () => {
        if (searchInput) searchInput.value = "";
        state.searchQuery = "";
        clearBtn.classList.remove("visible");
        fetchCatalog({ resetPage: true });
      };
    }

    // Refresh & Live Search Buttons
    const btnRefresh = document.getElementById("btnRefresh");
    if (btnRefresh) btnRefresh.onclick = triggerManualRefresh;

    const btnLiveSearch = document.getElementById("btnLiveSearch");
    if (btnLiveSearch) {
      btnLiveSearch.onclick = () => {
        const val = searchInput ? searchInput.value : "";
        triggerLiveSearch(val);
      };
    }

    // Collapsible Subcategories Block Toggle
    const subcatWrapper = document.getElementById("subcatCollapsibleWrapper");
    const subcatHeader = document.getElementById("subcatHeaderToggle");
    const btnToggleSubcatsText = document.getElementById("btnToggleSubcatsText");

    function applySubcatsCollapsedState(isCollapsed) {
      if (!subcatWrapper) return;
      subcatWrapper.classList.toggle("is-collapsed", isCollapsed);
      if (subcatHeader) subcatHeader.setAttribute("aria-expanded", String(!isCollapsed));
      if (btnToggleSubcatsText) {
        btnToggleSubcatsText.textContent = isCollapsed ? "Развернуть блок" : "Свернуть блок";
      }
      localStorage.setItem("storm_subcats_collapsed", isCollapsed ? "1" : "0");
    }

    const savedCollapsed = localStorage.getItem("storm_subcats_collapsed") !== "0";
    applySubcatsCollapsedState(savedCollapsed);

    if (subcatHeader) {
      subcatHeader.onclick = () => {
        const nextState = !subcatWrapper.classList.contains("is-collapsed");
        applySubcatsCollapsedState(nextState);
      };
    }

    // Top Category Tabs
    document.querySelectorAll(".cat-tab-btn").forEach(btn => {
      btn.onclick = () => {
        document.querySelectorAll(".cat-tab-btn").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        state.activeCategory = btn.getAttribute("data-cat");
        state.activeSubcategory = "all";
        fetchCatalog({ resetPage: true });
      };
    });

    // Select dropdowns
    const brandSel = document.getElementById("filterBrand");
    if (brandSel) {
      brandSel.onchange = () => {
        state.activeBrand = brandSel.value;
        fetchCatalog({ resetPage: true });
      };
    }

    const suppSel = document.getElementById("filterSupplier");
    if (suppSel) {
      suppSel.onchange = () => {
        state.activeSupplier = suppSel.value;
        fetchCatalog({ resetPage: true });
      };
    }

    const sortSel = document.getElementById("sortSelect");
    if (sortSel) {
      sortSel.onchange = () => {
        state.sortBy = sortSel.value;
        fetchCatalog({ resetPage: true });
      };
    }

    // Price range inputs
    let priceTimer = null;
    const pMin = document.getElementById("priceMin");
    const pMax = document.getElementById("priceMax");
    if (pMin) {
      pMin.oninput = () => {
        clearTimeout(priceTimer);
        priceTimer = setTimeout(() => {
          state.priceMin = pMin.value ? Number(pMin.value) : null;
          fetchCatalog({ resetPage: true });
        }, 220);
      };
    }
    if (pMax) {
      pMax.oninput = () => {
        clearTimeout(priceTimer);
        priceTimer = setTimeout(() => {
          state.priceMax = pMax.value ? Number(pMax.value) : null;
          fetchCatalog({ resetPage: true });
        }, 220);
      };
    }

    // Checkbox Toggles
    const toggleMap = [
      { id: "chkInStock", key: "inStock", wrap: "toggleInStock" },
      { id: "chkCardPay", key: "cardPay", wrap: "toggleCardPay" },
      { id: "chkVatEdo", key: "vatEdo", wrap: "toggleVatEdo" },
      { id: "chkDeferral", key: "deferral", wrap: "toggleDeferral" },
      { id: "chkFastDelivery", key: "fastDelivery", wrap: "toggleFastDelivery" },
      { id: "chkOemOnly", key: "oemOnly", wrap: "toggleOemOnly" },
      { id: "chkCompatOnly", key: "compatOnly", wrap: "toggleCompatOnly" },
      { id: "chkLiveOnly", key: "liveOnly", wrap: "toggleLiveOnly" }
    ];

    toggleMap.forEach(({ id, key, wrap }) => {
      const chk = document.getElementById(id);
      const wrapEl = document.getElementById(wrap);
      if (chk) {
        chk.onchange = () => {
          state.toggles[key] = chk.checked;
          if (wrapEl) {
            if (chk.checked) wrapEl.classList.add("active");
            else wrapEl.classList.remove("active");
          }
          fetchCatalog({ resetPage: true });
        };
      }
    });

    // Reset All Filters Button
    const btnReset = document.getElementById("btnResetFilters");
    if (btnReset) {
      btnReset.onclick = () => {
        state.activeCategory = "all";
        state.activeSubcategory = "all";
        state.activeBrand = "all";
        state.activeSupplier = "all";
        state.searchQuery = "";
        state.priceMin = null;
        state.priceMax = null;
        state.bulkOemList = [];
        state.sortBy = "b2b_best";
        Object.keys(state.toggles).forEach(k => state.toggles[k] = false);
        state.favoritesOnly = false;
        state.priceDropOnly = false;
        const cf = document.getElementById("chkFavoritesOnly"); if (cf) cf.checked = false;
        const tf = document.getElementById("toggleFavoritesOnly"); if (tf) tf.classList.remove("active");
        const cd = document.getElementById("chkPriceDrop"); if (cd) cd.checked = false;
        const td = document.getElementById("togglePriceDrop"); if (td) td.classList.remove("active");

        if (searchInput) {
          searchInput.value = "";
          if (clearBtn) clearBtn.classList.remove("visible");
        }
        if (pMin) pMin.value = "";
        if (pMax) pMax.value = "";
        if (brandSel) brandSel.value = "all";
        if (suppSel) suppSel.value = "all";
        if (sortSel) sortSel.value = "b2b_best";

        toggleMap.forEach(({ id, wrap }) => {
          const chk = document.getElementById(id);
          const wrapEl = document.getElementById(wrap);
          if (chk) chk.checked = false;
          if (wrapEl) wrapEl.classList.remove("active");
        });

        document.querySelectorAll(".cat-tab-btn").forEach(b => {
          if (b.getAttribute("data-cat") === "all") b.classList.add("active");
          else b.classList.remove("active");
        });

        resetLogisticsState(false);
        showToast("Все фильтры и параметры доставки сброшены", "info");
        fetchCatalog({ resetPage: true });
      };
    }

    // View Mode Switchers
    const btnCards = document.getElementById("btnViewCards");
    const btnCompact = document.getElementById("btnViewCompact");
    const btnTable = document.getElementById("btnViewTable");
    if (btnCards) btnCards.onclick = () => setViewMode("cards");
    if (btnCompact) btnCompact.onclick = () => setViewMode("compact");
    if (btnTable) btnTable.onclick = () => setViewMode("table");

    // Theme selector
    const themeSel = document.getElementById("themeSelector");
    if (themeSel) {
      themeSel.value = state.theme;
      themeSel.onchange = () => applyTheme(themeSel.value);
    }

    // Modals buttons
    const btnSources = document.getElementById("btnSourcesModal");
    if (btnSources) btnSources.onclick = openSourcesModal;

    const btnCart = document.getElementById("btnCartModal");
    if (btnCart) btnCart.onclick = openCartModal;

    const btnBulk = document.getElementById("btnBulkModal");
    if (btnBulk) btnBulk.onclick = openBulkModal;

    const btnFeeds = document.getElementById("btnFeedsModal");
    if (btnFeeds) btnFeeds.onclick = openFeedsModal;

    const btnSubmitFeed = document.getElementById("btnSubmitFeedImport");
    if (btnSubmitFeed) btnSubmitFeed.onclick = submitFeedImport;

    const btnClearCartEl = document.getElementById("btnClearCart");
    if (btnClearCartEl) btnClearCartEl.onclick = clearCart;

    const btnExport = document.getElementById("btnExportCsv");
    if (btnExport) btnExport.onclick = exportBOMCsv;

    const btnCopyReq = document.getElementById("btnCopyBOMRequest");
    if (btnCopyReq) btnCopyReq.onclick = copyBOMRequestText;

    const btnApplyBulk = document.getElementById("btnApplyBulkSearch");
    if (btnApplyBulk) btnApplyBulk.onclick = applyBulkSearch;

    // Load More Button
    const btnLoadMore = document.getElementById("btnLoadMore");
    if (btnLoadMore) {
      btnLoadMore.onclick = () => {
        if (!state.isLoading && !state.isLoadingMore && state.items.length < state.totalFilteredCount) {
          state.page++;
          fetchCatalog({ append: true, resetPage: false });
        }
      };
    }

    // Close Modals (ESC & backdrop & close button)
    document.querySelectorAll("[data-close-modal]").forEach(btn => {
      btn.onclick = closeAllModals;
    });

    document.querySelectorAll(".modal-backdrop").forEach(backdrop => {
      backdrop.onclick = (e) => {
        if (e.target === backdrop) closeAllModals();
      };
    });

    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        closeAllModals();
      }
      if (e.key === "/" && document.activeElement !== searchInput && !document.querySelector(".modal-backdrop.open")) {
        e.preventDefault();
        if (searchInput) searchInput.focus();
      }
    });

    // Logistics & Target Deadline controls
    setupLogisticsControls();

    // Drag-and-Drop BOM upload
    setupDragAndDrop();

    // Setup progressive infinite scroll sentinel
    setupScrollSentinel();
  }


  function formatRuDateLabel(isoDate) {
    if (!isoDate) return "";
    const parts = String(isoDate).split("-");
    if (parts.length === 3) return `${parts[2]}.${parts[1]}.${parts[0]}`;
    return isoDate;
  }

  function renderCardLogisticsPanel(item) {
    const lg = item && item.logistics;
    if (!lg) return "";
    const shipText = lg.shipping_rub <= 0 ? "Бесплатно (0 ₽)" : formatPrice(lg.shipping_rub);
    let dlBadge = "";
    if (state.deadlineDate) {
      if (lg.deadline_mode === "express_air") {
        dlBadge = `<span class="deadline-badge-express">Успевает авиа-тарифом к ${escapeHtml(formatRuDateLabel(state.deadlineDate))}</span>`;
      } else if (lg.meets_deadline) {
        const slackTxt = lg.slack_days > 0 ? ` (запас +${lg.slack_days} дн.)` : " (точно в срок)";
        dlBadge = `<span class="deadline-badge-ok">Успевает к дате${escapeHtml(slackTxt)}</span>`;
      }
    }
    return `
      <div class="card-logistics-panel">
        <div class="landed-total-row">
          <span class="landed-total-label">${getSvg("route", 13)}<span>Итого в г. ${escapeHtml(lg.dest_city)}:</span></span>
          <span class="landed-total-val tabular-nums">${formatPrice(lg.total_rub)}</span>
        </div>
        <div class="card-logistics-meta tabular-nums">
          Товар ${formatPrice(item.price_rub)} + доставка ${shipText} · Вес ~${lg.weight_kg} кг (${escapeHtml(lg.cargo_class)})
        </div>
        <div class="card-logistics-line">
          <span><strong>Откуда едет:</strong> г. ${escapeHtml(lg.origin_city)} (${escapeHtml(lg.origin_hub_label)}${lg.same_city ? "" : ", " + escapeHtml(lg.distance_label)})</span>
        </div>
        <div class="card-logistics-line">
          <span><strong>Сколько едет:</strong> ${escapeHtml(lg.transit_label)} (прибытие ${escapeHtml(lg.eta_label)}) · ${escapeHtml(lg.carrier)}</span>
        </div>
        ${dlBadge ? `<div style="margin-top:4px;">${dlBadge}</div>` : ""}
      </div>
    `;
  }

  function renderModalLogisticsSection(item) {
    const lg = item && item.logistics;
    if (!lg) return "";
    const quotes = Array.isArray(lg.quotes) ? lg.quotes : [];
    return `
      <div class="modal-logistics-section" style="margin-top: 18px;">
        <div class="modal-logistics-header">
          <div class="modal-logistics-title">
            ${getSvg("route", 16)}
            <span>Полная логистика доставки до г. ${escapeHtml(lg.dest_city)} (${escapeHtml(lg.dest_region || "РФ")})</span>
          </div>
          <div class="tabular-nums" style="font-size: 15px; font-weight: 800; color: var(--storm-accent-text);">
            Итого с доставкой: ${formatPrice(lg.total_rub)}
          </div>
        </div>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px; margin: 10px 0 12px 0; font-size: 12.5px; color: var(--storm-text-primary);">
          <div><strong>Откуда отправляется:</strong> г. ${escapeHtml(lg.origin_city)} (${escapeHtml(lg.origin_hub_label)})</div>
          <div><strong>Расстояние маршрута:</strong> ${lg.same_city ? "Внутри города (0 км)" : escapeHtml(lg.distance_label)}</div>
          <div><strong>Срок и дата прибытия:</strong> ${escapeHtml(lg.transit_label)} (ориентир: ${escapeHtml(lg.eta_label)})</div>
          <div><strong>Габариты и вес брутто:</strong> ~${lg.weight_kg} кг · ${escapeHtml(lg.cargo_class)}</div>
        </div>
        ${quotes.length ? `
          <div style="font-size: 12px; font-weight: 700; color: var(--storm-text-secondary); margin-bottom: 6px;">Расчетные тарифы транспортных компаний и служб доставки:</div>
          <div class="carrier-quotes-grid">
            ${quotes.map((q, idx) => `
              <div class="carrier-quote-card ${idx === 0 ? 'carrier-selected' : ''}">
                <div class="carrier-quote-name">${escapeHtml(q.name)}</div>
                <div class="carrier-quote-price tabular-nums">${q.cost_rub <= 0 ? "Бесплатно (0 ₽)" : formatPrice(q.cost_rub)}</div>
                <div class="carrier-quote-days tabular-nums">Срок: ${escapeHtml(q.days_label)} · С товаром: ${formatPrice(Number(item.price_rub || 0) + Number(q.cost_rub || 0))}</div>
                <div class="carrier-quote-note">${escapeHtml(q.note || "")}</div>
              </div>
            `).join("")}
          </div>
        ` : ""}
      </div>
    `;
  }

  function renderLogisticsSummaryBanner(data) {
    const banner = document.getElementById("logisticsSummaryBanner");
    const content = document.getElementById("logisticsSummaryContent");
    if (!banner || !content) return;

    const dest = data && data.destination ? data.destination : state.destSettlement;
    const dl = state.deadlineDate;
    if (!dest && !dl) {
      banner.style.display = "none";
      return;
    }

    banner.style.display = "flex";
    const destText = dest
      ? `Пункт назначения: <strong>г. ${escapeHtml(dest.name)}</strong> (${escapeHtml(dest.region || "РФ")})`
      : `Пункт назначения: <strong>г. Москва</strong> (по умолчанию для расчета срока)`;

    let dlText = "";
    if (dl) {
      const daysRem = state.allowedDays !== null && state.allowedDays !== undefined ? ` (${state.allowedDays <= 0 ? 'сегодня' : 'до ' + state.allowedDays + ' дн.'})` : "";
      dlText = ` · Плановая дата заявки: <strong>до ${escapeHtml(formatRuDateLabel(dl))}${escapeHtml(daysRem)}</strong>${state.allowExpress ? " (с учетом авиа-тарифа)" : ""}`;
    }

    const supsCount = data && data.eligible_suppliers_count !== undefined ? data.eligible_suppliers_count : state.activeSuppliersFilteredCount;
    const itemsCount = state.totalFilteredCount;

    content.innerHTML = `
      <div class="logistics-banner-title">${destText}${dlText}</div>
      <div class="logistics-banner-sub tabular-nums">
        ${dl ? "Успевают доставить в срок:" : "Доступно по маршруту:"}
        <strong>${formatRuNumber(supsCount)} поставщиков</strong> - <strong>${formatRuNumber(itemsCount)} предложений</strong>
      </div>
    `;
  }

  function resetLogisticsState(triggerFetch = true) {
    state.destCity = "";
    state.destLabel = "";
    state.destSettlement = null;
    state.deadlineDate = "";
    state.allowExpress = false;
    state.allowedDays = null;
    localStorage.removeItem("storm_dest_city");
    localStorage.removeItem("storm_dest_label");
    localStorage.removeItem("storm_deadline_date");
    localStorage.removeItem("storm_allow_express");

    const destInp = document.getElementById("destCityInput");
    const clearDest = document.getElementById("btnClearDestCity");
    const dlInp = document.getElementById("deadlineDateInput");
    const clearDl = document.getElementById("btnClearDeadline");
    const chkExp = document.getElementById("chkAllowExpress");
    const wrapExp = document.getElementById("toggleAllowExpress");
    const dd = document.getElementById("destCityDropdown");

    if (destInp) destInp.value = "";
    if (clearDest) clearDest.style.display = "none";
    if (dlInp) dlInp.value = "";
    if (clearDl) clearDl.style.display = "none";
    if (chkExp) chkExp.checked = false;
    if (wrapExp) wrapExp.classList.remove("active");
    if (dd) dd.style.display = "none";

    document.querySelectorAll(".dest-chip-btn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".deadline-preset-btn").forEach(b => {
      if ((b.getAttribute("data-days") || "") === "") b.classList.add("active");
      else b.classList.remove("active");
    });

    const banner = document.getElementById("logisticsSummaryBanner");
    if (banner) banner.style.display = "none";

    if (triggerFetch) fetchCatalog({ resetPage: true });
  }

  function setupLogisticsControls() {
    const destInp = document.getElementById("destCityInput");
    const dd = document.getElementById("destCityDropdown");
    const clearDest = document.getElementById("btnClearDestCity");
    const resolveBtn = document.getElementById("btnResolveDestCity");
    const dlInp = document.getElementById("deadlineDateInput");
    const clearDl = document.getElementById("btnClearDeadline");
    const chkExp = document.getElementById("chkAllowExpress");
    const wrapExp = document.getElementById("toggleAllowExpress");
    const resetLogiBtn = document.getElementById("btnResetLogistics");

    const toLocalIso = (d) => {
      const y = d.getFullYear();
      const m = String(d.getMonth() + 1).padStart(2, "0");
      const day = String(d.getDate()).padStart(2, "0");
      return `${y}-${m}-${day}`;
    };

    if (dlInp) {
      dlInp.min = toLocalIso(new Date());
      if (state.deadlineDate) {
        dlInp.value = state.deadlineDate;
        if (clearDl) clearDl.style.display = "inline-flex";
        document.querySelectorAll(".deadline-preset-btn").forEach(b => b.classList.remove("active"));
      }
    }

    if (destInp && (state.destLabel || state.destCity)) {
      destInp.value = state.destLabel || state.destCity;
      if (clearDest) clearDest.style.display = "inline-flex";
      document.querySelectorAll(".dest-chip-btn").forEach(b => {
        if ((b.getAttribute("data-city") || "").toLowerCase() === (state.destLabel || state.destCity).toLowerCase()) {
          b.classList.add("active");
        }
      });
    }

    if (chkExp) {
      chkExp.checked = !!state.allowExpress;
      if (wrapExp && state.allowExpress) wrapExp.classList.add("active");
      chkExp.addEventListener("change", () => {
        state.allowExpress = chkExp.checked;
        localStorage.setItem("storm_allow_express", state.allowExpress ? "1" : "0");
        if (wrapExp) wrapExp.classList.toggle("active", state.allowExpress);
        fetchCatalog({ resetPage: true });
      });
    }

    const applyDestSelection = (cityIdOrName, displayLabel) => {
      state.destCity = cityIdOrName;
      state.destLabel = displayLabel || cityIdOrName;
      localStorage.setItem("storm_dest_city", state.destCity);
      localStorage.setItem("storm_dest_label", state.destLabel);
      if (destInp) destInp.value = state.destLabel;
      if (clearDest) clearDest.style.display = state.destCity ? "inline-flex" : "none";
      if (dd) dd.style.display = "none";
      document.querySelectorAll(".dest-chip-btn").forEach(b => {
        b.classList.toggle("active", (b.getAttribute("data-city") || "").toLowerCase() === state.destLabel.toLowerCase());
      });
      fetchCatalog({ resetPage: true });
    };

    const resolveCustomSettlement = async (rawQuery) => {
      const q = (rawQuery || "").trim();
      if (!q) {
        resetLogisticsState(true);
        return;
      }
      try {
        const res = await fetch(`${API_BASE}/api/logistics/resolve?q=${encodeURIComponent(q)}`);
        const data = await res.json();
        if (res.ok && data.ok && data.settlement) {
          applyDestSelection(data.settlement.id || data.settlement.name, data.settlement.name);
          showToast(`Маршрут рассчитан до: ${data.settlement.name} (${data.settlement.region || "РФ"})`, "success");
        } else {
          showToast(data.message || "Населенный пункт не найден в справочнике РФ", "warning");
        }
      } catch (err) {
        applyDestSelection(q, q);
      }
    };

    let ddTimer = null;
    const loadDropdownSuggestions = async (q) => {
      if (!dd) return;
      try {
        const res = await fetch(`${API_BASE}/api/logistics/settlements?q=${encodeURIComponent(q || "")}&limit=30`);
        if (!res.ok) return;
        const data = await res.json();
        const list = data.settlements || [];
        if (!list.length && !q) {
          dd.style.display = "none";
          return;
        }
        const itemsHtml = list.map(s => {
          const badge = s.tier === "air" ? "Авиа / ТК" : (s.has_tk_terminal ? "Терминал ТК + ПВЗ" : (s.has_cdek_pvz ? "ПВЗ СДЭК / Почта" : "Почта / Курьер"));
          return `
            <div class="dest-dropdown-item" data-id="${escapeHtml(s.id)}" data-name="${escapeHtml(s.name)}">
              <div class="dest-dropdown-main">
                <span class="dest-dropdown-name">${escapeHtml(s.name)}</span>
                <span class="dest-dropdown-region">${escapeHtml(s.region || "")}${s.fd ? " · " + escapeHtml(s.fd) : ""}</span>
              </div>
              <span class="dest-dropdown-badge">${badge}</span>
            </div>
          `;
        }).join("");
        const footerHtml = q && q.trim().length >= 2
          ? `<div class="dest-dropdown-footer" data-resolve="${escapeHtml(q.trim())}">Найти поселок / город «${escapeHtml(q.trim())}» по всей базе РФ...</div>`
          : "";
        dd.innerHTML = itemsHtml + footerHtml;
        dd.style.display = (itemsHtml || footerHtml) ? "block" : "none";

        dd.querySelectorAll(".dest-dropdown-item").forEach(el => {
          el.addEventListener("mousedown", (ev) => {
            ev.preventDefault();
            applyDestSelection(el.getAttribute("data-id"), el.getAttribute("data-name"));
          });
        });
        const foot = dd.querySelector(".dest-dropdown-footer");
        if (foot) {
          foot.addEventListener("mousedown", (ev) => {
            ev.preventDefault();
            resolveCustomSettlement(foot.getAttribute("data-resolve"));
          });
        }
      } catch (_) {}
    };

    if (destInp) {
      destInp.addEventListener("focus", () => loadDropdownSuggestions(destInp.value.trim()));
      destInp.addEventListener("input", () => {
        const v = destInp.value.trim();
        if (clearDest) clearDest.style.display = v ? "inline-flex" : "none";
        clearTimeout(ddTimer);
        ddTimer = setTimeout(() => loadDropdownSuggestions(v), 170);
      });
      destInp.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          if (dd) dd.style.display = "none";
          resolveCustomSettlement(destInp.value);
        } else if (e.key === "Escape" && dd) {
          dd.style.display = "none";
        }
      });
      destInp.addEventListener("blur", () => {
        setTimeout(() => { if (dd) dd.style.display = "none"; }, 180);
      });
    }

    if (resolveBtn && destInp) {
      resolveBtn.addEventListener("click", () => resolveCustomSettlement(destInp.value));
    }

    if (clearDest) {
      clearDest.addEventListener("click", () => {
        state.destCity = "";
        state.destLabel = "";
        state.destSettlement = null;
        localStorage.removeItem("storm_dest_city");
        localStorage.removeItem("storm_dest_label");
        if (destInp) destInp.value = "";
        clearDest.style.display = "none";
        document.querySelectorAll(".dest-chip-btn").forEach(b => b.classList.remove("active"));
        fetchCatalog({ resetPage: true });
      });
    }

    document.querySelectorAll(".dest-chip-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        const city = btn.getAttribute("data-city") || "";
        if (city) applyDestSelection(city, city);
      });
    });

    const applyDeadline = (isoStr, activeBtn) => {
      state.deadlineDate = isoStr || "";
      if (state.deadlineDate) localStorage.setItem("storm_deadline_date", state.deadlineDate);
      else localStorage.removeItem("storm_deadline_date");
      if (dlInp) dlInp.value = state.deadlineDate;
      if (clearDl) clearDl.style.display = state.deadlineDate ? "inline-flex" : "none";
      document.querySelectorAll(".deadline-preset-btn").forEach(b => b.classList.remove("active"));
      if (activeBtn) activeBtn.classList.add("active");
      else if (!state.deadlineDate) {
        const unlim = document.querySelector('.deadline-preset-btn[data-days=""]');
        if (unlim) unlim.classList.add("active");
      }
      fetchCatalog({ resetPage: true });
    };

    if (dlInp) {
      dlInp.addEventListener("change", () => applyDeadline(dlInp.value, null));
    }
    if (clearDl) {
      clearDl.addEventListener("click", () => applyDeadline("", null));
    }
    document.querySelectorAll(".deadline-preset-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        const rawDays = btn.getAttribute("data-days");
        if (rawDays === null || rawDays === "") {
          applyDeadline("", btn);
        } else {
          const d = new Date();
          d.setDate(d.getDate() + parseInt(rawDays, 10));
          applyDeadline(toLocalIso(d), btn);
        }
      });
    });

    if (resetLogiBtn) {
      resetLogiBtn.addEventListener("click", () => {
        resetLogisticsState(true);
        showToast("Параметры доставки и плановой даты сброшены", "info");
      });
    }
  }

  function setupDragAndDrop() {
    const overlay = document.getElementById("dndOverlay");
    let dragCounter = 0;

    window.addEventListener("dragenter", (e) => {
      e.preventDefault();
      dragCounter++;
      if (overlay) overlay.classList.add("active");
    });

    window.addEventListener("dragleave", (e) => {
      e.preventDefault();
      dragCounter--;
      if (dragCounter <= 0 && overlay) {
        overlay.classList.remove("active");
        dragCounter = 0;
      }
    });

    window.addEventListener("dragover", (e) => e.preventDefault());

    window.addEventListener("drop", (e) => {
      e.preventDefault();
      dragCounter = 0;
      if (overlay) overlay.classList.remove("active");

      const files = e.dataTransfer ? e.dataTransfer.files : null;
      if (files && files.length > 0) {
        const file = files[0];
        const reader = new FileReader();
        reader.onload = (event) => {
          const content = event.target.result;
          const tokens = content.split(/[\r\n,;\t\s]+/)
            .map(t => t.trim())
            .filter(t => t.length >= 3 && /[A-Za-z0-9]/.test(t));
          const uniqueTokens = Array.from(new Set(tokens));
          if (uniqueTokens.length) {
            state.bulkOemList = uniqueTokens;
            showToast(`Файл «${file.name}» распознан: ${uniqueTokens.length} артикулов`, "success");
            fetchCatalog({ resetPage: true });
          } else {
            showToast("В файле не найдено валидных артикулов", "warning");
          }
        };
        reader.readAsText(file, "UTF-8");
      }
    });
  }

  // ==========================================================================
  // 18. GLOBAL NAMESPACE EXPORT & INITIALIZATION
  // ==========================================================================

  window.stormApp = {
    state,
    fetchCatalog,
    openDetailModal,
    selectSupplierFromModal,
    openFeedsModalForSupplier,
    openSourcesModal,
    openCartModal,
    openBulkModal,
    openModal,
    closeModal,
    showToast,
    formatPrice,
    escapeHtml,
    updateCartBadge,
    addToCart,
    updateCartQty,
    removeFromCart,
    clearCart,
    copyText,
    applyTheme,
    setViewMode,
    triggerManualRefresh,
    triggerLiveSearch,
    handleImgError
  };

  document.addEventListener("DOMContentLoaded", () => {
    applyTheme(state.theme);
    setViewMode(state.viewMode);
    updateCartBadge();
    setupEventListeners();
    fetchCatalog({ resetPage: true });
    initEventStream();
  });

})();
