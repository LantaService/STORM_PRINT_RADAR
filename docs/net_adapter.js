/**
 * STORM PRINT RADAR 2.4.0 - External Network, Bearer Auth & GitHub Pages Static Snapshot Adapter
 * Loaded before app.js and features.js.
 *
 * Modes:
 *  1) same_origin     - served directly by Python app.py (localhost, LAN, VPS, Docker, Render)
 *  2) remote_api      - GitHub Pages (or static frontend) connected to a live backend via ?api=https://...
 *  3) static_snapshot - GitHub Pages standalone mode powered by ./snapshot.json + localStorage profiles
 */
(function () {
  "use strict";

  const LS_API_BASE_STORAGE = "storm_radar_api_base";
  const LS_TOKEN_KEY = "storm_radar_session_token";
  const LS_WS_KEY = "storm_radar_static_workspace_v1";

  function sanitizeApiUrl(raw) {
    const s = String(raw || "").trim().replace(/\/+$/, "");
    if (!s) return "";
    if (!/^https?:\/\/[^/\s]+/i.test(s)) return "";
    return s;
  }

  // Handle ?api=https://... or ?api=static query parameter
  (function parseQueryOverride() {
    try {
      const sp = new URLSearchParams(window.location.search || "");
      const qApi = sp.get("api");
      if (qApi !== null) {
        const low = qApi.trim().toLowerCase();
        if (low === "static" || low === "off" || low === "none" || low === "") {
          localStorage.removeItem(LS_API_BASE_STORAGE);
          localStorage.removeItem(LS_TOKEN_KEY);
        } else {
          const clean = sanitizeApiUrl(qApi);
          if (clean) {
            localStorage.setItem(LS_API_BASE_STORAGE, clean);
          }
        }
      }
    } catch (_) {}
  })();

  const isStaticHost = Boolean(
    window.STORM_FORCE_STATIC ||
    window.location.hostname.endsWith(".github.io") ||
    window.location.hostname === "github.io" ||
    window.location.protocol === "file:"
  );

  const savedApiBase = sanitizeApiUrl(localStorage.getItem(LS_API_BASE_STORAGE) || "");
  let mode = "same_origin";
  let apiBase = "";

  if (savedApiBase && savedApiBase !== window.location.origin) {
    mode = "remote_api";
    apiBase = savedApiBase;
  } else if (isStaticHost) {
    mode = "static_snapshot";
    apiBase = "";
  } else {
    mode = "same_origin";
    apiBase = "";
  }

  window.STORM_API_BASE = apiBase;

  const nativeFetch = window.fetch.bind(window);

  function getStoredToken() {
    try {
      return localStorage.getItem(LS_TOKEN_KEY) || "";
    } catch (_) {
      return "";
    }
  }

  function setStoredToken(tok) {
    try {
      if (tok) localStorage.setItem(LS_TOKEN_KEY, String(tok));
      else localStorage.removeItem(LS_TOKEN_KEY);
    } catch (_) {}
  }

  // =========================================================================
  // STATIC SNAPSHOT ENGINE (runs only in GitHub Pages standalone mode)
  // =========================================================================

  let snapshotPromise = null;
  let snapshotData = null;

  async function ensureSnapshot() {
    if (snapshotData) return snapshotData;
    if (!snapshotPromise) {
      snapshotPromise = nativeFetch("./snapshot.json", { cache: "no-cache" })
        .then(async (r) => {
          if (!r.ok) throw new Error("snapshot.json HTTP " + r.status);
          const raw = await r.json();
          const sources = Array.isArray(raw.sources) ? raw.sources : [];
          const sourcesMap = {};
          sources.forEach((s) => {
            sourcesMap[s.id] = s;
          });
          const items = (Array.isArray(raw.items) ? raw.items : []).map((it) => {
            const sup = it.supplier || sourcesMap[it.supplier_id] || {
              id: it.supplier_id || "unknown",
              name: it.supplier_id || "Поставщик РФ",
              city: it.warehouse_city || "Москва",
              payment_score: 8.5,
              rating: 4.7,
              card_payment: true,
              vat_20: true,
              edo: true,
              deferral_days: 0,
              delivery_hours: 24,
              integration_mode: "live_http",
              gateway_status_label: "Прямой LIVE-склад",
            };
            return Object.assign({}, it, { supplier: sup });
          });
          snapshotData = {
            version: raw.version || "2.4.0",
            generated_at: raw.generated_at || new Date().toISOString(),
            total_full_catalog: raw.total_full_catalog || items.length,
            sources,
            sourcesMap,
            items,
            itemsById: Object.fromEntries(items.map((x) => [x.id, x])),
            settlements: (Array.isArray(raw.settlements) ? raw.settlements : []).map((c) => {
              const tier = c.tier || "city";
              const fd = c.fd || c.federal_district || "";
              return Object.assign({}, c, {
                fd,
                federal_district: c.federal_district || fd,
                has_tk_terminal: c.has_tk_terminal !== undefined ? Boolean(c.has_tk_terminal) : ["macro", "regional", "city", "air"].includes(tier),
                has_cdek_pvz: c.has_cdek_pvz !== undefined ? Boolean(c.has_cdek_pvz) : ["macro", "regional", "city", "town", "air"].includes(tier),
              });
            }),
          };
          updateNetBanner();
          return snapshotData;
        })
        .catch((err) => {
          console.warn("STORM static snapshot load failed:", err);
          snapshotData = {
            version: "2.4.0",
            generated_at: new Date().toISOString(),
            total_full_catalog: 0,
            sources: [],
            sourcesMap: {},
            items: [],
            itemsById: {},
            settlements: [],
          };
          return snapshotData;
        });
    }
    return snapshotPromise;
  }

  // LocalStorage-backed workspace for GitHub Pages static mode
  function loadLocalWs() {
    try {
      const raw = JSON.parse(localStorage.getItem(LS_WS_KEY) || "{}");
      return {
        users: Array.isArray(raw.users) ? raw.users : [],
        activeEmail: raw.activeEmail || "",
        favorites: Array.isArray(raw.favorites) ? raw.favorites : [],
        alerts: Array.isArray(raw.alerts) ? raw.alerts : [],
        specs: Array.isArray(raw.specs) ? raw.specs : [],
        presets: Array.isArray(raw.presets) ? raw.presets : [],
        nextId: Number(raw.nextId || 1),
      };
    } catch (_) {
      return { users: [], activeEmail: "", favorites: [], alerts: [], specs: [], presets: [], nextId: 1 };
    }
  }

  function saveLocalWs(ws) {
    try {
      localStorage.setItem(LS_WS_KEY, JSON.stringify(ws));
    } catch (_) {}
  }

  function normCode(s) {
    return String(s || "").toUpperCase().replace(/[^A-Z0-9А-ЯЁ]/g, "");
  }

  function haversineKm(lat1, lon1, lat2, lon2) {
    const R = 6371.0;
    const toRad = (d) => (d * Math.PI) / 180;
    const dLat = toRad(lat2 - lat1);
    const dLon = toRad(lon2 - lon1);
    const a =
      Math.sin(dLat / 2) ** 2 +
      Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
    return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  }

  function resolveCity(snap, q) {
    const needle = String(q || "").trim().toLowerCase();
    if (!needle) return null;
    for (const c of snap.settlements) {
      if (c.id === needle || c.name.toLowerCase() === needle) return c;
    }
    for (const c of snap.settlements) {
      if (c.name.toLowerCase().startsWith(needle)) return c;
    }
    for (const c of snap.settlements) {
      if (c.name.toLowerCase().includes(needle) || (c.region || "").toLowerCase().includes(needle)) return c;
    }
    return null;
  }

  function calcLogistics(snap, item, destObj, allowedDays, allowExpress) {
    if (!destObj) return null;
    const rawOrigin = String(item.warehouse_city || (item.supplier && item.supplier.city) || "Москва");
    const originParts = rawOrigin.split(/[/,;]+/).map((x) => x.trim()).filter(Boolean);
    let bestHub = resolveCity(snap, originParts[0] || "Москва") || { id: "msk", name: "Москва", lat: 55.7558, lon: 37.6173, tier: "macro" };
    let bestDist = haversineKm(bestHub.lat, bestHub.lon, destObj.lat, destObj.lon);
    for (const p of originParts.slice(1)) {
      const cand = resolveCity(snap, p);
      if (cand) {
        const d = haversineKm(cand.lat, cand.lon, destObj.lat, destObj.lon);
        if (d < bestDist) {
          bestDist = d;
          bestHub = cand;
        }
      }
    }
    const roadKm = Math.round(bestDist * 1.18);
    const sameCity = Boolean((bestHub.id && destObj.id && bestHub.id === destObj.id) || roadKm < 35);
    const inStock = Number(item.stock_qty || 0) > 0 || item.stock_status === "В наличии";
    const dispatchDays = inStock ? 0 : 4;
    const titleLow = String(item.title || "").toLowerCase();
    const cat = String(item.category || "");
    let weightKg = 1.2;
    let cargoClass = "Стандартный груз";
    if (cat === "printing_tech" || titleLow.includes("мфу") || titleLow.includes("принтер")) {
      weightKg = titleLow.includes("а3") || titleLow.includes("a3") ? 28.0 : 10.5;
      cargoClass = weightKg > 15 ? "Крупногабарит (ТК)" : "Оргтехника";
    } else if (cat === "computers_laptops") {
      weightKg = titleLow.includes("ноутбук") ? 2.6 : 7.5;
      cargoClass = "Техника (хрупкий)";
    } else if (cat === "parts_zip") {
      weightKg = titleLow.includes("печк") || titleLow.includes("термоузел") || titleLow.includes("fuser") ? 2.2 : 0.6;
      cargoClass = "ЗИП / комплектующие";
    } else if (cat === "pc_components") {
      weightKg = 0.8;
      cargoClass = "Комплектующие ПК";
    }

    let stdMin = 1;
    let stdMax = 2;
    let stdShip = 390;
    let carrier = "СДЭК";
    let isExpress = false;

    if (sameCity) {
      stdMin = 0;
      stdMax = 1;
      stdShip = Math.round(320 + weightKg * 15);
      carrier = "Курьер / Самовывоз";
    } else if (destObj.tier === "air") {
      stdMin = Math.max(2, Math.round(roadKm / 1800) + 1);
      stdMax = stdMin + 2;
      stdShip = Math.round(920 + roadKm * 0.35 + weightKg * 140);
      carrier = "СДЭК Авиа";
      isExpress = true;
    } else {
      stdMin = Math.max(1, Math.round(roadKm / 650));
      stdMax = stdMin + 2;
      stdShip = Math.round(420 + roadKm * 0.2 + weightKg * 35);
      carrier = roadKm > 1200 ? "Деловые Линии / ПЭК" : "СДЭК / ПЭК";
    }

    const totalStdMin = dispatchDays + stdMin;
    const totalStdMax = dispatchDays + stdMax;
    let totalMin = totalStdMin;
    let totalMax = totalStdMax;
    let shipRub = stdShip;
    let deadlineMode = "standard";
    let meets = true;

    if (allowedDays !== null && allowedDays !== undefined) {
      if (totalStdMax <= allowedDays) {
        meets = true;
        deadlineMode = isExpress ? "express" : "standard";
      } else if (allowExpress && !sameCity) {
        const expMin = dispatchDays + Math.max(1, Math.round(roadKm / 2000) + 1);
        const expMax = expMin + 1;
        if (expMax <= allowedDays) {
          totalMin = expMin;
          totalMax = expMax;
          shipRub = Math.round(950 + roadKm * 0.45 + weightKg * 160);
          carrier = "СДЭК Авиа-экспресс";
          deadlineMode = "express";
          meets = true;
        } else {
          meets = false;
          deadlineMode = "missed";
        }
      } else {
        meets = false;
        deadlineMode = "missed";
      }
    } else if (isExpress) {
      deadlineMode = "express";
    }

    const price = Number(item.price_rub || 0);
    const totalRub = Math.round((price + shipRub) * 100) / 100;
    const transitLabel = totalMin === totalMax ? `${totalMin} дн.` : `${totalMin}-${totalMax} дн.`;
    const etaLabel = totalMin === 0 ? "Сегодня-завтра" : `через ${transitLabel}`;
    const slackDays = (allowedDays !== null && allowedDays !== undefined) ? (allowedDays - totalMax) : null;
    const distanceLabel = sameCity ? "В черте города" : `${roadKm} км`;
    const originHubLabel = `${bestHub.name}${sameCity ? " (локальный склад)" : " -> " + destObj.name}`;
    const quotes = [
      {
        name: carrier,
        cost_rub: shipRub,
        days_label: transitLabel,
        note: sameCity ? "Доставка курьером или самовывоз со склада" : (deadlineMode === "express" ? "Ускоренная авиа-доставка" : "Расчетный тариф по маршруту"),
      },
    ];
    if (!sameCity) {
      quotes.push({
        name: "Деловые Линии / ПЭК (авто)",
        cost_rub: Math.round(480 + roadKm * 0.16 + weightKg * 28),
        days_label: `${totalStdMin + 1}-${totalStdMax + 2} дн.`,
        note: "Терминал-терминал для сборного груза",
      });
    }

    return {
      dest_id: destObj.id || "",
      dest_city: destObj.name,
      dest_region: destObj.region || "",
      origin_city: bestHub.name,
      origin_hub_label: originHubLabel,
      same_city: sameCity,
      distance_km: roadKm,
      distance_label: distanceLabel,
      weight_kg: weightKg,
      cargo_class: cargoClass,
      carrier,
      shipping_rub: shipRub,
      total_rub: totalRub,
      landed_price_rub: totalRub,
      transit_days_min: totalMin,
      transit_days_max: totalMax,
      transit_label: transitLabel,
      eta_label: etaLabel,
      meets_deadline: meets,
      deadline_mode: deadlineMode,
      slack_days: slackDays,
      quotes,
    };
  }

  function parseDeadlineDays(deadlineStr) {
    if (!deadlineStr) return null;
    const d = new Date(deadlineStr + "T23:59:59");
    if (isNaN(d.getTime())) return null;
    const diff = Math.ceil((d.getTime() - Date.now()) / 86400000);
    return Math.max(0, diff);
  }

  function makeJsonResponse(obj, status = 200) {
    return new Response(JSON.stringify(obj), {
      status,
      headers: { "Content-Type": "application/json; charset=utf-8" },
    });
  }

  // Minimal valid OOXML (.xlsx) generator using uncompressed ZIP (store method 0) + CRC32
  const CRC_TABLE = (() => {
    const t = new Uint32Array(256);
    for (let n = 0; n < 256; n++) {
      let c = n;
      for (let k = 0; k < 8; k++) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
      t[n] = c >>> 0;
    }
    return t;
  })();

  function crc32(bytes) {
    let c = 0xffffffff;
    for (let i = 0; i < bytes.length; i++) c = CRC_TABLE[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  }

  function buildStoredZip(entries) {
    const enc = new TextEncoder();
    const localParts = [];
    const centralParts = [];
    let offset = 0;

    for (const [name, content] of entries) {
      const nameBytes = enc.encode(name);
      const dataBytes = typeof content === "string" ? enc.encode(content) : content;
      const crc = crc32(dataBytes);
      const lh = new Uint8Array(30 + nameBytes.length);
      const dv = new DataView(lh.buffer);
      dv.setUint32(0, 0x04034b50, true);
      dv.setUint16(4, 20, true);
      dv.setUint16(6, 0x0800, true);
      dv.setUint32(14, crc, true);
      dv.setUint32(18, dataBytes.length, true);
      dv.setUint32(22, dataBytes.length, true);
      dv.setUint16(26, nameBytes.length, true);
      lh.set(nameBytes, 30);
      localParts.push(lh, dataBytes);

      const ch = new Uint8Array(46 + nameBytes.length);
      const cdv = new DataView(ch.buffer);
      cdv.setUint32(0, 0x02014b50, true);
      cdv.setUint16(4, 20, true);
      cdv.setUint16(6, 20, true);
      cdv.setUint16(8, 0x0800, true);
      cdv.setUint32(16, crc, true);
      cdv.setUint32(20, dataBytes.length, true);
      cdv.setUint32(24, dataBytes.length, true);
      cdv.setUint16(28, nameBytes.length, true);
      cdv.setUint32(42, offset, true);
      ch.set(nameBytes, 46);
      centralParts.push(ch);

      offset += lh.length + dataBytes.length;
    }

    const centralSize = centralParts.reduce((s, p) => s + p.length, 0);
    const eocd = new Uint8Array(22);
    const edv = new DataView(eocd.buffer);
    edv.setUint32(0, 0x06054b50, true);
    edv.setUint16(8, entries.length, true);
    edv.setUint16(10, entries.length, true);
    edv.setUint32(12, centralSize, true);
    edv.setUint32(16, offset, true);

    const totalLen = offset + centralSize + eocd.length;
    const out = new Uint8Array(totalLen);
    let pos = 0;
    for (const p of localParts) { out.set(p, pos); pos += p.length; }
    for (const p of centralParts) { out.set(p, pos); pos += p.length; }
    out.set(eocd, pos);
    return out;
  }

  function xmlEsc(v) {
    return String(v == null ? "" : v)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&apos;");
  }

  function buildStaticXlsxBytes(items) {
    const list = Array.isArray(items) ? items : [];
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
      ["L", "Прямая ссылка на сайт поставщика"],
    ];

    let rowsXml = `<row r="1" ht="26" customHeight="1"><c r="A1" s="1" t="inlineStr"><is><t>СПЕЦИФИКАЦИЯ НА ЗАКУПКУ B2B / B2C - STORM PRINT RADAR</t></is></c></row><row r="2" ht="8" customHeight="1"/>`;
    rowsXml += `<row r="3" ht="24" customHeight="1">` + headers.map(([col, lbl]) => `<c r="${col}3" s="2" t="inlineStr"><is><t>${xmlEsc(lbl)}</t></is></c>`).join("") + `</row>`;

    let totalQty = 0;
    let totalSum = 0;
    let totalVat = 0;
    const startRow = 4;

    list.forEach((c, idx) => {
      const r = startRow + idx;
      const price = Number(Number(c.price_rub || 0).toFixed(2));
      const qty = Math.max(1, parseInt(c.qty || 1, 10));
      const sum = Number((price * qty).toFixed(2));
      const vat = Number((sum * 20 / 120).toFixed(2));
      const supName = c.supplier_name || (c.supplier && c.supplier.name) || "";
      totalQty += qty;
      totalSum = Number((totalSum + sum).toFixed(2));
      totalVat = Number((totalVat + vat).toFixed(2));

      rowsXml += `<row r="${r}" ht="21" customHeight="1">` +
        `<c r="A${r}" t="n"><v>${idx + 1}</v></c>` +
        `<c r="B${r}" t="inlineStr"><is><t>${xmlEsc(c.id || "")}</t></is></c>` +
        `<c r="C${r}" t="inlineStr"><is><t>${xmlEsc(c.title || "")}</t></is></c>` +
        `<c r="D${r}" t="inlineStr"><is><t>${xmlEsc(c.oem_part || "")}</t></is></c>` +
        `<c r="E${r}" t="inlineStr"><is><t>${xmlEsc(c.sku || "")}</t></is></c>` +
        `<c r="F${r}" t="inlineStr"><is><t>${xmlEsc(supName)}</t></is></c>` +
        `<c r="G${r}" t="inlineStr"><is><t>${xmlEsc(c.edo || "")}</t></is></c>` +
        `<c r="H${r}" s="3" t="n"><v>${price.toFixed(2)}</v></c>` +
        `<c r="I${r}" t="n"><v>${qty}</v></c>` +
        `<c r="J${r}" s="3" t="n"><f>ROUND(H${r}*I${r},2)</f><v>${sum.toFixed(2)}</v></c>` +
        `<c r="K${r}" s="3" t="n"><f>ROUND(J${r}*20/120,2)</f><v>${vat.toFixed(2)}</v></c>` +
        `<c r="L${r}" t="inlineStr"><is><t>${xmlEsc(c.product_url || "")}</t></is></c>` +
        `</row>`;
    });

    const lastRow = Math.max(startRow, startRow + list.length - 1);
    const sumRow = lastRow + 1;
    rowsXml += `<row r="${sumRow}" ht="24" customHeight="1">` +
      `<c r="A${sumRow}" s="2" t="inlineStr"><is><t>ИТОГО ПО СПЕЦИФИКАЦИИ (с НДС 20%):</t></is></c>` +
      `<c r="I${sumRow}" s="2" t="n"><f>SUM(I${startRow}:I${lastRow})</f><v>${totalQty}</v></c>` +
      `<c r="J${sumRow}" s="3" t="n"><f>SUM(J${startRow}:J${lastRow})</f><v>${totalSum.toFixed(2)}</v></c>` +
      `<c r="K${sumRow}" s="3" t="n"><f>SUM(K${startRow}:K${lastRow})</f><v>${totalVat.toFixed(2)}</v></c>` +
      `</row>`;

    const contentTypes = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>`;
    const rels = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>`;
    const wbXml = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Спецификация B2B" sheetId="1" r:id="rId1"/></sheets></workbook>`;
    const wbRels = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`;
    const stylesXml = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="1"><numFmt numFmtId="164" formatCode="#,##0.00\ &quot;₽&quot;"/></numFmts><fonts count="2"><font><sz val="10"/><name val="Segoe UI"/></font><font><b/><sz val="10"/><name val="Segoe UI"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/><xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs></styleSheet>`;
    const sheetXml = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cols><col min="1" max="1" width="6" customWidth="1"/><col min="2" max="2" width="18" customWidth="1"/><col min="3" max="3" width="52" customWidth="1"/><col min="4" max="5" width="18" customWidth="1"/><col min="6" max="6" width="28" customWidth="1"/><col min="7" max="7" width="22" customWidth="1"/><col min="8" max="11" width="18" customWidth="1"/><col min="12" max="12" width="46" customWidth="1"/></cols><sheetData>${rowsXml}</sheetData></worksheet>`;

    return buildStoredZip([
      ["[Content_Types].xml", contentTypes],
      ["_rels/.rels", rels],
      ["xl/workbook.xml", wbXml],
      ["xl/_rels/workbook.xml.rels", wbRels],
      ["xl/styles.xml", stylesXml],
      ["xl/worksheets/sheet1.xml", sheetXml],
    ]);
  }

  function buildStaticXlsxBlob(items) {
    return new Blob([buildStaticXlsxBytes(items)], {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    });
  }

  function buildStaticCsvBytes(items) {
    const cols = ["№", "Наименование", "OEM / Артикул", "Бренд", "Поставщик", "Кол-во", "Цена, руб.", "Сумма, руб.", "Ссылка"];
    const escCsv = (v) => {
      const s = String(v == null ? "" : v).replace(/"/g, '""');
      return /[;"\n\r]/.test(s) ? `"${s}"` : s;
    };
    const lines = [cols.map(escCsv).join(";")];
    (items || []).forEach((it, idx) => {
      const qty = Math.max(1, Number(it.qty || 1));
      const price = Number(it.price_rub || 0);
      lines.push([
        idx + 1,
        it.title || "",
        it.oem_part || it.sku || "",
        it.brand || "",
        (it.supplier && it.supplier.name) || it.supplier_name || "",
        qty,
        price.toFixed(2).replace(".", ","),
        (qty * price).toFixed(2).replace(".", ","),
        it.product_url || "",
      ].map(escCsv).join(";"));
    });
    return "\uFEFF" + lines.join("\r\n");
  }

  async function handleStaticApi(urlObj, init) {
    const snap = await ensureSnapshot();
    const path = urlObj.pathname.replace(/^.*(?=\/api\/)/, "");
    const sp = urlObj.searchParams;
    const method = ((init && init.method) || "GET").toUpperCase();
    let body = {};
    if (init && init.body && typeof init.body === "string") {
      try { body = JSON.parse(init.body); } catch (_) { body = {}; }
    }

    if (path === "/api/health") {
      return makeJsonResponse({
        ok: true,
        app: "STORM PRINT RADAR",
        version: snap.version,
        mode: "static_snapshot",
        sources: snap.sources.length,
        live_sources_ok: snap.sources.filter((s) => s.status === "live_ok").length,
        items: snap.items.length,
        is_syncing: false,
        next_refresh_in_sec: 0,
        generated_at: snap.generated_at,
      });
    }

    if (path === "/api/sources") {
      return makeJsonResponse({
        ok: true,
        total: snap.sources.length,
        is_syncing: false,
        sources: snap.sources,
      });
    }

    if (path === "/api/feeds") {
      return makeJsonResponse({ ok: true, feeds: [] });
    }

    if (path === "/api/supplier-accounts") {
      return makeJsonResponse({ ok: true, accounts: {}, profiles: {} });
    }

    if (path.startsWith("/api/supplier-accounts/")) {
      return makeJsonResponse({
        ok: false,
        message: "Подключение B2B-аккаунтов поставщиков требует подключенного живого сервера API (пароли не хранятся в GitHub Pages).",
      }, 400);
    }

    if (path === "/api/logistics/settlements") {
      const q = (sp.get("q") || "").trim().toLowerCase();
      const lim = Math.min(80, Number(sp.get("limit") || 35) || 35);
      const list = q
        ? snap.settlements.filter((c) => c.name.toLowerCase().includes(q) || (c.region || "").toLowerCase().includes(q))
        : snap.settlements;
      return makeJsonResponse({ ok: true, settlements: list.slice(0, lim) });
    }

    if (path === "/api/logistics/resolve") {
      const rec = resolveCity(snap, sp.get("q") || "");
      if (rec) return makeJsonResponse({ ok: true, settlement: rec });
      return makeJsonResponse({ ok: false, message: "Населенный пункт не найден в справочнике РФ" }, 404);
    }

    if (path === "/api/catalog") {
      const page = Math.max(1, Number(sp.get("page") || 1) || 1);
      const perPage = Math.max(1, Math.min(200, Number(sp.get("per_page") || 60) || 60));
      const cat = sp.get("cat") || "all";
      const sub = sp.get("sub") || "all";
      const brand = sp.get("brand") || "all";
      const supplier = sp.get("supplier") || "all";
      const q = (sp.get("q") || "").trim().toLowerCase();
      const bulkRaw = (sp.get("bulk_oems") || "").trim();
      const bulkTokens = bulkRaw
        ? bulkRaw.split(/[\s,;|\n\r]+/).map(normCode).filter((t) => t.length >= 3)
        : [];
      const minP = sp.get("min_price") ? Number(sp.get("min_price")) : null;
      const maxP = sp.get("max_price") ? Number(sp.get("max_price")) : null;
      const inStock = sp.get("in_stock") === "1";
      const cardPay = sp.get("card_pay") === "1";
      const vatEdo = sp.get("vat_edo") === "1";
      const deferral = sp.get("deferral") === "1";
      const fastDelivery = sp.get("fast_delivery") === "1";
      const oemOnly = sp.get("oem_only") === "1";
      const compatOnly = sp.get("compat_only") === "1";
      const liveOnly = sp.get("live_only") === "1";
      const favOnly = sp.get("favorites_only") === "1";
      const dropOnly = sp.get("price_drop") === "1";
      const sort = sp.get("sort") || "b2b_best";
      const destCity = (sp.get("dest") || "").trim();
      const deadlineDate = (sp.get("deadline") || "").trim();
      const allowExpress = sp.get("allow_express") === "1";
      const destObj = destCity ? resolveCity(snap, destCity) : null;
      const allowedDays = deadlineDate ? parseDeadlineDays(deadlineDate) : null;

      const ws = loadLocalWs();
      const favSet = new Set(ws.favorites);
      const qTerms = q ? q.split(/\s+/).filter(Boolean) : [];

      let matched = snap.items.filter((it) => {
        if (cat !== "all" && it.category !== cat) return false;
        if (sub !== "all" && it.subcategory !== sub) return false;
        if (brand !== "all" && it.brand !== brand) return false;
        const sid = it.supplier && it.supplier.id;
        if (supplier !== "all" && sid !== supplier) return false;
        const p = Number(it.price_rub || 0);
        if (minP !== null && !isNaN(minP) && p < minP) return false;
        if (maxP !== null && !isNaN(maxP) && p > maxP) return false;
        if (inStock && !(Number(it.stock_qty || 0) > 0 || it.stock_status === "В наличии")) return false;
        if (cardPay && !(it.supplier && it.supplier.card_payment)) return false;
        if (vatEdo && !(it.supplier && it.supplier.vat_20 && it.supplier.edo)) return false;
        if (deferral && !(it.supplier && Number(it.supplier.deferral_days || 0) > 0)) return false;
        if (fastDelivery && !(it.supplier && Number(it.supplier.delivery_hours || 72) <= 24)) return false;
        if (oemOnly && it.origin_type !== "oem") return false;
        if (compatOnly && it.origin_type !== "compatible") return false;
        if (liveOnly && it.supplier && it.supplier.status !== "live_ok") return false;
        if (favOnly && !favSet.has(it.id)) return false;
        if (dropOnly && !(Number(it.price_change_pct || 0) < 0)) return false;
        if (bulkTokens.length) {
          const hay = normCode(`${it.oem_part || ""} ${it.sku || ""} ${it.title || ""}`);
          if (!bulkTokens.some((bt) => hay.includes(bt))) return false;
        }
        if (qTerms.length) {
          const hay = `${it.title || ""} ${it.oem_part || ""} ${it.sku || ""} ${it.brand || ""} ${it.subcategory || ""} ${(it.supplier && it.supplier.name) || ""}`.toLowerCase();
          if (!qTerms.every((t) => hay.includes(t))) return false;
        }
        return true;
      });

      const logMap = {};
      if (destObj) {
        const filtered = [];
        for (const it of matched) {
          const lg = calcLogistics(snap, it, destObj, allowedDays, allowExpress);
          if (lg) {
            logMap[it.id] = lg;
            if (allowedDays !== null && !lg.meets_deadline) continue;
          }
          filtered.push(it);
        }
        matched = filtered;
      }

      const getTotal = (x) => (logMap[x.id] ? logMap[x.id].total_rub : Number(x.price_rub || 0));
      if (sort === "landed_asc" && destObj) {
        matched.sort((a, b) => getTotal(a) - getTotal(b));
      } else if (sort === "landed_desc" && destObj) {
        matched.sort((a, b) => getTotal(b) - getTotal(a));
      } else if (sort === "price_asc") {
        matched.sort((a, b) => Number(a.price_rub || 0) - Number(b.price_rub || 0));
      } else if (sort === "price_desc") {
        matched.sort((a, b) => Number(b.price_rub || 0) - Number(a.price_rub || 0));
      } else if (sort === "delivery_asc") {
        if (destObj) {
          matched.sort((a, b) => {
            const la = logMap[a.id];
            const lb = logMap[b.id];
            const dMin = (la ? la.transit_days_min : 99) - (lb ? lb.transit_days_min : 99);
            if (dMin !== 0) return dMin;
            const dMax = (la ? la.transit_days_max : 99) - (lb ? lb.transit_days_max : 99);
            if (dMax !== 0) return dMax;
            return getTotal(a) - getTotal(b);
          });
        } else {
          matched.sort((a, b) => Number((a.supplier && a.supplier.delivery_hours) || 72) - Number((b.supplier && b.supplier.delivery_hours) || 72));
        }
      } else if (sort === "payment_desc") {
        matched.sort((a, b) => Number(b.payment_score || (b.supplier && b.supplier.payment_score) || 0) - Number(a.payment_score || (a.supplier && a.supplier.payment_score) || 0));
      } else if (sort === "card_pay") {
        matched.sort((a, b) => {
          const ca = (a.has_card_payment !== false && (!a.supplier || a.supplier.card_payment !== false)) ? 0 : 1;
          const cb = (b.has_card_payment !== false && (!b.supplier || b.supplier.card_payment !== false)) ? 0 : 1;
          if (ca !== cb) return ca - cb;
          const sa = (Number(a.stock_qty || 0) > 0 ? 0 : 1) - (Number(b.stock_qty || 0) > 0 ? 0 : 1);
          if (sa !== 0) return sa;
          return Number(a.price_rub || 0) - Number(b.price_rub || 0);
        });
      } else if (sort === "stock_desc") {
        matched.sort((a, b) => {
          const ea = (b.stock_exact ? 1 : 0) - (a.stock_exact ? 1 : 0);
          if (ea !== 0) return ea;
          const qa = Number(b.stock_qty || 0) - Number(a.stock_qty || 0);
          if (qa !== 0) return qa;
          return (b.in_stock ? 1 : 0) - (a.in_stock ? 1 : 0);
        });
      } else if (sort === "rating_desc") {
        matched.sort((a, b) => Number((b.supplier && b.supplier.rating) || 0) - Number((a.supplier && a.supplier.rating) || 0));
      } else {
        matched.sort((a, b) => {
          const sa = (Number(a.stock_qty || 0) > 0 ? 0 : 1) - (Number(b.stock_qty || 0) > 0 ? 0 : 1);
          if (sa !== 0) return sa;
          const ia = (a.external_image_url ? 0 : 1) - (b.external_image_url ? 0 : 1);
          if (ia !== 0) return ia;
          if (destObj) {
            const ta = (logMap[a.id] ? logMap[a.id].transit_days_min : 5) - (logMap[b.id] ? logMap[b.id].transit_days_min : 5);
            if (ta !== 0) return ta;
          }
          const pa = Math.round(Number(b.payment_score || (b.supplier && b.supplier.payment_score) || 0) * 10) - Math.round(Number(a.payment_score || (a.supplier && a.supplier.payment_score) || 0) * 10);
          if (pa !== 0) return pa;
          return getTotal(a) - getTotal(b);
        });
      }

      const filteredCount = matched.length;
      const totalPages = Math.max(1, Math.ceil(filteredCount / perPage));
      const slice = matched.slice((page - 1) * perPage, page * perPage);
      const pageItems = destObj
        ? slice.map((it) => Object.assign({}, it, { logistics: logMap[it.id] || calcLogistics(snap, it, destObj, allowedDays, allowExpress) }))
        : slice;

      const catCounts = { computers_laptops: 0, pc_components: 0, printing_tech: 0, consumables: 0, parts_zip: 0 };
      const supCounts = {};
      for (const it of snap.items) {
        if (it.category in catCounts) catCounts[it.category]++;
        const sid = it.supplier && it.supplier.id;
        if (sid) supCounts[sid] = (supCounts[sid] || 0) + 1;
      }

      const targetSubItems = cat === "all" ? snap.items : snap.items.filter((i) => i.category === cat);
      const subCounts = {};
      const brandSet = new Set();
      for (const it of targetSubItems) {
        if (it.subcategory) subCounts[it.subcategory] = (subCounts[it.subcategory] || 0) + 1;
        if (it.brand) brandSet.add(it.brand);
      }

      const suppliersWithCounts = snap.sources.map((s) => ({
        id: s.id,
        name: s.name,
        count: supCounts[s.id] || 0,
        direct_count: supCounts[s.id] || 0,
        integration_mode: s.integration_mode || "live_http",
        gateway_status_label: s.gateway_status_label || "Витрина OEM",
      }));

      return makeJsonResponse({
        app: "STORM PRINT RADAR",
        version: snap.version,
        mode: "static_snapshot",
        refresh_interval_sec: 0,
        next_refresh_in_sec: 0,
        last_sync_iso: snap.generated_at,
        sync_count: 1,
        is_syncing: false,
        page,
        per_page: perPage,
        total_pages: totalPages,
        filtered_count: filteredCount,
        in_stock_filtered_count: matched.filter((i) => Number(i.stock_qty || 0) > 0 || i.stock_status === "В наличии").length,
        active_suppliers_filtered_count: new Set(matched.map((i) => i.supplier && i.supplier.id).filter(Boolean)).size,
        destination: destObj,
        deadline_date: deadlineDate,
        allowed_days: allowedDays,
        allow_express: allowExpress,
        eligible_suppliers_count: suppliersWithCounts.length,
        stats: {
          total_items: snap.items.length,
          total_sources: snap.sources.length,
          live_http_sources_ok: snap.sources.filter((s) => (supCounts[s.id] || 0) > 0).length,
          live_verified_now: snap.sources.filter((s) => s.status === "live_ok").length,
          categories: catCounts,
          subcategories: subCounts,
          brands: Array.from(brandSet).sort(),
          suppliers_with_counts: suppliersWithCounts,
        },
        items: pageItems,
        sources: snap.sources,
      });
    }

    if (path === "/api/compare") {
      const targetId = sp.get("id") || "";
      const oem = normCode(sp.get("oem") || "");
      const destObj = resolveCity(snap, sp.get("dest") || "");
      const allowedDays = parseDeadlineDays(sp.get("deadline") || "");
      const allowExpress = sp.get("allow_express") === "1";
      const target = snap.itemsById[targetId] || snap.items.find((x) => normCode(x.oem_part) === oem) || null;
      const code = oem || (target ? normCode(target.oem_part) : "");
      let offers = [];
      if (target) offers.push(target);
      if (code && code.length >= 4) {
        for (const it of snap.items) {
          if (target && it.id === target.id) continue;
          if (target && target.category && it.category !== target.category) continue;
          if (normCode(it.oem_part) === code || normCode(it.sku) === code || normCode(it.title).includes(code)) {
            offers.push(it);
          }
        }
      }
      offers.sort((a, b) => Number(a.price_rub || 0) - Number(b.price_rub || 0));
      let enrichedTarget = target;
      if (destObj) {
        if (target) {
          enrichedTarget = Object.assign({}, target, { logistics: calcLogistics(snap, target, destObj, allowedDays, allowExpress) });
        }
        offers = offers
          .map((o) => Object.assign({}, o, { logistics: calcLogistics(snap, o, destObj, allowedDays, allowExpress) }))
          .filter((o) => allowedDays === null || !o.logistics || o.logistics.meets_deadline);
        offers.sort((a, b) => {
          const sa = (a.in_stock !== false ? 0 : 1) - (b.in_stock !== false ? 0 : 1);
          if (sa !== 0) return sa;
          const ta = a.logistics ? a.logistics.total_rub : Number(a.price_rub || 0);
          const tb = b.logistics ? b.logistics.total_rub : Number(b.price_rub || 0);
          return ta - tb;
        });
      }
      const prices = offers.map((o) => Number(o.price_rub || 0)).filter((p) => p > 0);
      return makeJsonResponse({
        ok: true,
        oem: sp.get("oem") || (target && target.oem_part) || "",
        target: enrichedTarget,
        item: enrichedTarget,
        offers,
        items: offers,
        count: offers.length,
        min_price_rub: prices.length ? Math.min(...prices) : 0,
        max_price_rub: prices.length ? Math.max(...prices) : 0,
        savings_rub: prices.length > 1 ? Math.round((Math.max(...prices) - Math.min(...prices)) * 100) / 100 : 0,
      });
    }

    if (path === "/api/price-history") {
      const id = sp.get("id") || "";
      const it = snap.itemsById[id];
      const hist = it
        ? [{ recorded_at: snap.generated_at, price_rub: Number(it.price_rub || 0), supplier_id: it.supplier && it.supplier.id }]
        : [];
      return makeJsonResponse({ ok: true, item_id: id, oem: sp.get("oem") || "", history: hist });
    }

    if (path === "/api/live-search") {
      const q = (sp.get("q") || "").trim().toLowerCase();
      const terms = q.split(/\s+/).filter(Boolean);
      const found = terms.length
        ? snap.items.filter((it) => {
            const hay = `${it.title || ""} ${it.oem_part || ""} ${it.sku || ""} ${it.brand || ""}`.toLowerCase();
            return terms.every((t) => hay.includes(t));
          }).slice(0, 60)
        : [];
      return makeJsonResponse({
        ok: true,
        query: sp.get("q") || "",
        live_found: found.length,
        items: found,
        message: "Поиск выполнен по снапшоту GitHub Pages. Подключите живой сервер API для реального веб-парсинга.",
      });
    }

    if (path === "/api/refresh" || path === "/api/sources/refresh") {
      return makeJsonResponse({
        ok: true,
        is_syncing: false,
        message: "GitHub Pages работает по ежедневному снапшоту. Для живого обновления подключите свой сервер в разделе «Сеть и API».",
      });
    }

    if (path === "/api/feeds/import") {
      return makeJsonResponse({
        ok: false,
        message: "Импорт серверных B2B-прайсов доступен при подключении живого сервера API (Docker / VPS / локальный запуск).",
      }, 400);
    }

    if (path === "/api/export-csv" && method === "POST") {
      const csvStr = buildStaticCsvBytes(body.items || []);
      return new Response(csvStr, {
        status: 200,
        headers: {
          "Content-Type": "text/csv; charset=utf-8",
          "Content-Disposition": 'attachment; filename="STORM_PRINT_RADAR_BOM.csv"',
        },
      });
    }

    if (path === "/api/export-xlsx" && method === "POST") {
      const xlsxBytes = buildStaticXlsxBytes(body.items || []);
      return new Response(xlsxBytes, {
        status: 200,
        headers: {
          "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
          "Content-Disposition": 'attachment; filename="STORM_PRINT_RADAR_BOM.xlsx"',
        },
      });
    }

    // Local browser workspace auth/favorites/alerts/specs/presets
    const ws = loadLocalWs();
    const activeUser = ws.users.find((u) => u.email === ws.activeEmail) || null;

    if (path === "/api/auth/me") {
      const alertsEnriched = ws.alerts.map((a) => {
        const cur = snap.itemsById[a.item_id];
        const fallbackP = a.last_seen_price !== undefined ? a.last_seen_price : a.current_price_rub;
        const curP = cur ? Number(cur.price_rub || 0) : Number(fallbackP || 0);
        return Object.assign({}, a, {
          last_seen_price: curP,
          current_price_rub: curP,
          triggered: curP > 0 && curP <= Number(a.target_price_rub || 0),
        });
      });
      return makeJsonResponse({
        ok: true,
        authenticated: Boolean(activeUser),
        allow_register: true,
        static_mode: true,
        user: activeUser ? Object.assign({ preferred_theme: "LANTA" }, activeUser) : null,
        favorites: ws.favorites,
        alerts: alertsEnriched,
        triggered_alerts_count: alertsEnriched.filter((a) => a.triggered).length,
        specs: ws.specs,
        presets: ws.presets,
      });
    }

    if (path === "/api/auth/register" && method === "POST") {
      const email = String(body.email || "").trim().toLowerCase();
      const pass = String(body.password || "");
      const username = String(body.username || email.split("@")[0] || "Закупщик").trim();
      if (!email.includes("@")) return makeJsonResponse({ ok: false, message: "Укажите корректный email" }, 400);
      if (pass.length < 6) return makeJsonResponse({ ok: false, message: "Пароль должен быть не короче 6 символов" }, 400);
      if (ws.users.some((u) => u.email === email)) return makeJsonResponse({ ok: false, message: "Профиль с таким email уже создан в этом браузере" }, 400);
      const user = {
        id: ws.nextId++,
        email,
        username,
        company_name: String(body.company_name || ""),
        company_inn: String(body.company_inn || ""),
        default_city: String(body.default_city || "Москва"),
        preferred_theme: String(body.preferred_theme || "LANTA"),
        _pass_len: pass.length,
      };
      ws.users.push(user);
      ws.activeEmail = email;
      saveLocalWs(ws);
      return makeJsonResponse({ ok: true, user });
    }

    if (path === "/api/auth/login" && method === "POST") {
      const email = String(body.email || "").trim().toLowerCase();
      const user = ws.users.find((u) => u.email === email);
      if (!user) return makeJsonResponse({ ok: false, message: "Локальный профиль не найден в этом браузере. Создайте его справа или подключите живой сервер API." }, 401);
      ws.activeEmail = email;
      saveLocalWs(ws);
      return makeJsonResponse({ ok: true, user });
    }

    if (path === "/api/auth/logout" && method === "POST") {
      ws.activeEmail = "";
      saveLocalWs(ws);
      return makeJsonResponse({ ok: true });
    }

    if (path === "/api/profile/update" && method === "POST") {
      if (!activeUser) return makeJsonResponse({ ok: false, message: "Войдите в профиль" }, 401);
      if (body.username !== undefined) activeUser.username = String(body.username);
      if (body.company_name !== undefined) activeUser.company_name = String(body.company_name);
      if (body.company_inn !== undefined) activeUser.company_inn = String(body.company_inn);
      if (body.default_city !== undefined) activeUser.default_city = String(body.default_city);
      if (body.preferred_theme !== undefined) activeUser.preferred_theme = String(body.preferred_theme || "LANTA");
      if (body.vat_only !== undefined) activeUser.vat_only = Boolean(body.vat_only);
      saveLocalWs(ws);
      return makeJsonResponse({ ok: true, user: activeUser });
    }

    if (path === "/api/favorites/toggle" && method === "POST") {
      const id = String(body.item_id || "");
      const idx = ws.favorites.indexOf(id);
      let isFav = false;
      if (idx >= 0) {
        ws.favorites.splice(idx, 1);
      } else if (id) {
        ws.favorites.push(id);
        isFav = true;
      }
      saveLocalWs(ws);
      return makeJsonResponse({
        ok: true,
        item_id: id,
        favorited: isFav,
        favorites: ws.favorites.slice(),
        is_favorite: isFav,
        count: ws.favorites.length,
      });
    }

    if (path === "/api/alerts/create" && method === "POST") {
      const target = Number(body.target_price_rub || 0);
      if (!target || target <= 0) return makeJsonResponse({ ok: false, message: "Укажите целевую цену больше 0" }, 400);
      const curItem = snap.itemsById[String(body.item_id || "")];
      const curPrice = curItem ? Number(curItem.price_rub || 0) : Number(body.current_price_rub || body.last_seen_price || 0);
      const trig = curPrice > 0 && curPrice <= target;
      const alertId = ws.nextId++;
      ws.alerts.unshift({
        id: alertId,
        item_id: String(body.item_id || ""),
        oem_part: String(body.oem_part || ""),
        title: String(body.title || ""),
        target_price_rub: target,
        last_seen_price: curPrice,
        current_price_rub: curPrice,
        triggered: trig,
        created_at: new Date().toISOString(),
      });
      saveLocalWs(ws);
      return makeJsonResponse({ ok: true, id: alertId, triggered: trig, last_seen_price: curPrice, current_price_rub: curPrice });
    }

    if (path === "/api/alerts/delete" && method === "POST") {
      ws.alerts = ws.alerts.filter((a) => a.id !== Number(body.id));
      saveLocalWs(ws);
      return makeJsonResponse({ ok: true });
    }

    if (path === "/api/specs/save" && method === "POST") {
      const items = Array.isArray(body.items) ? body.items : [];
      const totalRub = items.reduce((s, x) => s + Number(x.price_rub || 0) * Math.max(1, Number(x.qty || 1)), 0);
      ws.specs.unshift({
        id: ws.nextId++,
        name: String(body.name || "Спецификация"),
        items,
        items_count: items.length,
        total_rub: Math.round(totalRub * 100) / 100,
        dest_city: String(body.dest_city || ""),
        deadline_date: String(body.deadline_date || ""),
        created_at: new Date().toISOString(),
      });
      saveLocalWs(ws);
      return makeJsonResponse({ ok: true });
    }

    if (path === "/api/specs/delete" && method === "POST") {
      ws.specs = ws.specs.filter((s) => s.id !== Number(body.id));
      saveLocalWs(ws);
      return makeJsonResponse({ ok: true });
    }

    if (path === "/api/presets/save" && method === "POST") {
      ws.presets.unshift({
        id: ws.nextId++,
        name: String(body.name || "Фильтр"),
        filters: body.filters || {},
        created_at: new Date().toISOString(),
      });
      saveLocalWs(ws);
      return makeJsonResponse({ ok: true });
    }

    if (path === "/api/presets/delete" && method === "POST") {
      ws.presets = ws.presets.filter((p) => p.id !== Number(body.id));
      saveLocalWs(ws);
      return makeJsonResponse({ ok: true });
    }

    return makeJsonResponse({ ok: false, message: "Неизвестный метод API в режиме снапшота" }, 404);
  }

  // =========================================================================
  // FETCH INTERCEPTOR (Bearer token + Static Snapshot Router)
  // =========================================================================

  window.fetch = async function stormFetch(input, init) {
    const rawUrl = typeof input === "string" ? input : (input && input.url) || "";
    const urlObj = new URL(rawUrl, window.location.href);
    const isApiCall = urlObj.pathname.includes("/api/");

    if (mode === "static_snapshot" && isApiCall) {
      return handleStaticApi(urlObj, init || {});
    }

    if (isApiCall) {
      const nextInit = Object.assign({}, init || {});
      const headers = new Headers(nextInit.headers || {});
      const tok = getStoredToken();
      if (tok && !headers.has("Authorization")) {
        headers.set("Authorization", "Bearer " + tok);
      }
      nextInit.headers = headers;

      const resp = await nativeFetch(input, nextInit);

      // Capture or clear cross-origin session Bearer token automatically
      if (urlObj.pathname.endsWith("/api/auth/login") || urlObj.pathname.endsWith("/api/auth/register")) {
        try {
          const clone = resp.clone();
          const data = await clone.json();
          if (data && data.ok && data.token) {
            setStoredToken(data.token);
          }
        } catch (_) {}
      } else if (urlObj.pathname.endsWith("/api/auth/logout")) {
        setStoredToken("");
      }
      return resp;
    }

    return nativeFetch(input, init);
  };

  // =========================================================================
  // UI BANNER & CONNECTION HELPERS
  // =========================================================================

  function updateNetBanner() {
    const btn = document.getElementById("btnNetBannerConfig");
    const lbl = document.getElementById("btnNetBannerLabel");
    if (!btn) return;
    if (mode === "same_origin") {
      btn.style.display = "none";
      return;
    }
    btn.style.display = "inline-flex";
    if (mode === "static_snapshot") {
      const dt = snapshotData && snapshotData.generated_at
        ? new Date(snapshotData.generated_at).toLocaleString("ru-RU", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" })
        : "...";
      const cnt = snapshotData ? snapshotData.items.length.toLocaleString("ru-RU") : "...";
      if (lbl) lbl.textContent = "Сервер API";
      btn.classList.remove("header-api-online");
      btn.title = `Режим GitHub Pages (снапшот от ${dt}, ${cnt} позиций из 109 источников РФ). Нажмите, чтобы подключить живой сервер API.`;
    } else {
      if (lbl) lbl.textContent = "API онлайн";
      btn.classList.add("header-api-online");
      btn.title = `Подключен живой сервер API: ${apiBase}. Нажмите для настройки.`;
    }
  }

  async function testBackendUrl(rawUrl) {
    const clean = sanitizeApiUrl(rawUrl);
    if (!clean) {
      return { ok: false, message: "Введите корректный адрес вида https://radar.example.ru" };
    }
    try {
      const r = await nativeFetch(clean + "/api/health", { mode: "cors", cache: "no-cache" });
      if (!r.ok) return { ok: false, message: `Сервер ответил HTTP ${r.status}` };
      const d = await r.json();
      if (!d || !d.ok) return { ok: false, message: "Некорректный ответ /api/health" };
      return { ok: true, url: clean, health: d };
    } catch (e) {
      return { ok: false, message: "Не удалось подключиться (проверьте HTTPS и CORS): " + (e.message || "ошибка сети") };
    }
  }

  function connectBackendUrl(rawUrl) {
    const clean = sanitizeApiUrl(rawUrl);
    if (!clean) return false;
    localStorage.setItem(LS_API_BASE_STORAGE, clean);
    localStorage.removeItem(LS_TOKEN_KEY);
    const u = new URL(window.location.href);
    u.searchParams.delete("api");
    window.location.href = u.toString();
    return true;
  }

  function disconnectBackend() {
    localStorage.removeItem(LS_API_BASE_STORAGE);
    localStorage.removeItem(LS_TOKEN_KEY);
    const u = new URL(window.location.href);
    u.searchParams.delete("api");
    window.location.href = u.toString();
  }

  window.stormNet = {
    getMode: () => mode,
    isStaticMode: () => mode === "static_snapshot",
    isRemoteApi: () => mode === "remote_api",
    getApiBase: () => apiBase,
    getSnapshotInfo: () => snapshotData,
    buildXlsxBytes: buildStaticXlsxBytes,
    buildXlsxBlob: buildStaticXlsxBlob,
    testBackendUrl,
    connectBackendUrl,
    disconnectBackend,
    openNetworkSettings: () => {
      if (window.stormFeatures && window.stormFeatures.openProfileModal) {
        window.stormFeatures.openProfileModal("network");
      }
    },
  };

  document.addEventListener("DOMContentLoaded", () => {
    updateNetBanner();
    const btn = document.getElementById("btnNetBannerConfig");
    if (btn) {
      btn.addEventListener("click", () => window.stormNet.openNetworkSettings());
    }
    if (mode === "static_snapshot") {
      ensureSnapshot();
    }
  });
})();
