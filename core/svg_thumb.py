# -*- coding: utf-8 -*-
"""Technical SVG thumbnail fallback when no real supplier photo exists."""

import html


def generate_svg_thumb(cat: str, sub: str, brand: str, code: str) -> str:
    """Generates clean 320x200 SVG technical illustration as last-resort photo fallback."""
    b_text = html.escape((brand or "STORM").strip())[:14]
    c_text = html.escape((code or "OEM").strip())[:16]
    cat_l = (cat or "").lower()
    sub_l = (sub or "").lower()

    if cat_l == "computers_laptops" or any(w in sub_l for w in ("ноутбук", "пк", "моноблок", "сервер", "монитор", "ибп")):
        if "ноутбук" in sub_l:
            art = """
            <rect x="85" y="48" width="150" height="86" rx="6" fill="url(#metalGrad)" stroke="#38bdf8" stroke-width="2"/>
            <rect x="93" y="56" width="134" height="70" rx="3" fill="#0f172a"/>
            <path d="M 65 134 L 255 134 L 242 144 L 78 144 Z" fill="#334155" stroke="#64748b" stroke-width="1.5"/>"""
            accent = "#38bdf8"
        elif "монитор" in sub_l:
            art = """
            <rect x="75" y="44" width="170" height="92" rx="6" fill="url(#metalGrad)" stroke="#06b6d4" stroke-width="2"/>
            <rect x="83" y="52" width="154" height="76" rx="2" fill="#0f172a"/>
            <rect x="148" y="136" width="24" height="10" fill="#475569"/>
            <rect x="122" y="145" width="76" height="5" rx="2" fill="#64748b"/>"""
            accent = "#06b6d4"
        else:
            art = """
            <rect x="105" y="42" width="110" height="104" rx="6" fill="url(#metalGrad)" stroke="#6366f1" stroke-width="2"/>
            <rect x="117" y="54" width="86" height="14" rx="2" fill="#0f172a" stroke="#38bdf8" stroke-width="1"/>
            <rect x="117" y="74" width="86" height="14" rx="2" fill="#0f172a" stroke="#334155" stroke-width="1"/>
            <circle cx="160" cy="116" r="16" fill="#0f172a" stroke="#6366f1" stroke-width="1.5"/>"""
            accent = "#6366f1"
    elif cat_l == "pc_components" or any(w in sub_l for w in ("процессор", "материн", "видеокарт", "память", "ssd", "hdd", "блок", "кулер", "корпус", "матриц")):
        art = """
        <rect x="72" y="50" width="176" height="92" rx="8" fill="#0f172a" stroke="#a855f7" stroke-width="2"/>
        <rect x="92" y="66" width="60" height="60" rx="6" fill="url(#metalGrad)" stroke="#38bdf8" stroke-width="1.5"/>
        <rect x="166" y="66" width="64" height="12" rx="2" fill="#1e293b" stroke="#34d399" stroke-width="1"/>
        <rect x="166" y="86" width="64" height="12" rx="2" fill="#1e293b" stroke="#34d399" stroke-width="1"/>"""
        accent = "#a855f7"
    elif "картридж" in sub_l or "тонер" in sub_l:
        art = """
        <path d="M 65 75 L 85 55 L 235 55 L 255 75 L 250 120 L 70 120 Z" fill="url(#metalGrad)" stroke="#475569" stroke-width="2"/>
        <rect x="120" y="45" width="80" height="14" rx="4" fill="#0f172a" stroke="#64748b" stroke-width="1.5"/>
        <rect x="80" y="112" width="160" height="12" rx="6" fill="url(#opcGrad)" stroke="#0284c7" stroke-width="1"/>"""
        accent = "#3b82f6"
    elif "мфу" in sub_l or "принтер" in sub_l or "плоттер" in sub_l or cat_l == "printing_tech":
        art = """
        <rect x="70" y="65" width="180" height="75" rx="8" fill="url(#metalGrad)" stroke="#475569" stroke-width="2"/>
        <rect x="65" y="45" width="190" height="18" rx="4" fill="#1e293b" stroke="#64748b" stroke-width="1.5"/>
        <rect x="180" y="70" width="55" height="30" rx="3" fill="#0f172a" stroke="#38bdf8" stroke-width="1"/>
        <rect x="85" y="85" width="85" height="12" rx="2" fill="#090d16"/>"""
        accent = "#6366f1"
    elif "термо" in sub_l or "печк" in sub_l:
        art = """
        <rect x="55" y="55" width="210" height="70" rx="8" fill="#1e293b" stroke="#64748b" stroke-width="2"/>
        <rect x="75" y="67" width="170" height="18" rx="9" fill="#ea580c"/>
        <rect x="75" y="89" width="170" height="18" rx="9" fill="#0f172a" stroke="#475569" stroke-width="1.5"/>"""
        accent = "#f97316"
    else:
        art = """
        <rect x="70" y="60" width="180" height="70" rx="8" fill="url(#metalGrad)" stroke="#475569" stroke-width="2"/>
        <circle cx="100" cy="95" r="16" fill="#1e293b" stroke="#38bdf8" stroke-width="1.5"/>
        <rect x="130" y="80" width="95" height="10" rx="2" fill="#0f172a"/>
        <rect x="130" y="98" width="60" height="8" rx="2" fill="#334155"/>"""
        accent = "#8b5cf6"

    badge_w = min(280, max(140, len(b_text) * 8 + len(c_text) * 8 + 36))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200" width="320" height="200">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0b0f17"/><stop offset="100%" stop-color="#141a24"/>
    </linearGradient>
    <linearGradient id="metalGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#334155"/><stop offset="50%" stop-color="#1e293b"/><stop offset="100%" stop-color="#0f172a"/>
    </linearGradient>
    <linearGradient id="opcGrad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#065f46"/><stop offset="50%" stop-color="#10b981"/><stop offset="100%" stop-color="#064e3b"/>
    </linearGradient>
  </defs>
  <rect width="320" height="200" fill="url(#bgGrad)"/>
  <rect x="4" y="4" width="312" height="192" rx="10" fill="none" stroke="#1e293b" stroke-width="1.5"/>
  {art}
  <g transform="translate(16, 156)">
    <rect x="0" y="0" width="{badge_w}" height="28" rx="6" fill="#0f172a" stroke="{accent}" stroke-width="1.5"/>
    <text x="12" y="18" font-family="Segoe UI, Roboto, sans-serif" font-size="11" font-weight="700" fill="{accent}">{b_text}</text>
    <line x1="{len(b_text) * 8 + 18}" y1="6" x2="{len(b_text) * 8 + 18}" y2="22" stroke="#334155" stroke-width="1"/>
    <text x="{len(b_text) * 8 + 26}" y="18" font-family="Consolas, monospace" font-size="11" font-weight="600" fill="#ffffff">{c_text}</text>
  </g>
</svg>""".strip()
