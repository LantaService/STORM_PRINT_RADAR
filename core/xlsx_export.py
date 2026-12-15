# -*- coding: utf-8 -*-
"""
Export Builders for STORM PRINT RADAR:
- ECMA-376 OpenXML (.xlsx) BOM with Excel formulas & clickable supplier links
- UTF-8 BOM CSV (.csv) for 1C / Excel import
- Print-ready HTML Commercial Procurement Sheet
"""

import csv
import html
import io
import zipfile
from datetime import datetime
from typing import Dict, List


def _xml_escape(val: str) -> str:
    return (
        str(val or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def build_bom_xlsx_bytes(
    cart_items: List[Dict],
    dest_city: str = "",
    deadline_date: str = "",
    company_name: str = "",
    company_inn: str = "",
) -> bytes:
    """Generates genuine ECMA-376 OpenXML (.xlsx) specification with formulas & links."""
    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")

    content_types_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>"""

    root_rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

    workbook_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
          xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="Спецификация B2B" sheetId="1" r:id="rId1"/>
  </sheets>
</workbook>"""

    workbook_rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""

    styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <numFmts count="2">
    <numFmt numFmtId="164" formatCode="#,##0.00 &quot;₽&quot;"/>
    <numFmt numFmtId="165" formatCode="#,##0"/>
  </numFmts>
  <fonts count="6">
    <font><sz val="10"/><color rgb="FF18181B"/><name val="Segoe UI"/></font>
    <font><b/><sz val="13"/><color rgb="FFFFFFFF"/><name val="Segoe UI"/></font>
    <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Segoe UI"/></font>
    <font><b/><sz val="10"/><color rgb="FF18181B"/><name val="Segoe UI"/></font>
    <font><u/><sz val="10"/><color rgb="FF2563EB"/><name val="Segoe UI"/></font>
    <font><b/><sz val="11"/><color rgb="FF1E1035"/><name val="Segoe UI"/></font>
  </fonts>
  <fills count="5">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1E1035"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF3B1D7A"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF3E8FF"/><bgColor indexed="64"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFD4D4D8"/></left>
      <right style="thin"><color rgb="FFD4D4D8"/></right>
      <top style="thin"><color rgb="FFD4D4D8"/></top>
      <bottom style="thin"><color rgb="FFD4D4D8"/></bottom>
      <diagonal/>
    </border>
  </borders>
  <cellStyleXfs count="1">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
  </cellStyleXfs>
  <cellXfs count="11">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1">
      <alignment horizontal="left" vertical="center" indent="1"/>
    </xf>
    <xf numFmtId="0" fontId="2" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center" wrapText="1"/>
    </xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="left" vertical="center" wrapText="1"/>
    </xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center"/>
    </xf>
    <xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="right" vertical="center"/>
    </xf>
    <xf numFmtId="165" fontId="3" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center"/>
    </xf>
    <xf numFmtId="0" fontId="4" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="left" vertical="center"/>
    </xf>
    <xf numFmtId="0" fontId="5" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="right" vertical="center"/>
    </xf>
    <xf numFmtId="164" fontId="5" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="right" vertical="center"/>
    </xf>
    <xf numFmtId="165" fontId="5" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center"/>
    </xf>
  </cellXfs>
</styleSheet>"""

    headers = [
        ("A", "№"),
        ("B", "ID позиции"),
        ("C", "Наименование товара"),
        ("D", "OEM / Партномер"),
        ("E", "Артикул (SKU)"),
        ("F", "Поставщик / Площадка"),
        ("G", "ЭДО / Оплата"),
        ("H", "Откуда едет (Склад)"),
        ("I", "Перевозчик / ТК"),
        ("J", "Срок доставки"),
        ("K", "Цена с НДС, ₽"),
        ("L", "Количество, шт."),
        ("M", "Сумма товаров, ₽"),
        ("N", "Доставка, ₽"),
        ("O", "Итого с доставкой, ₽"),
        ("P", "В т.ч. НДС 20%, ₽"),
        ("Q", "Прямая ссылка на сайт поставщика"),
    ]

    rows_xml = []
    meta_parts = [f"Сформирована: {now_str}"]
    if company_name:
        meta_parts.append(f"Заказчик: {company_name}" + (f" (ИНН {company_inn})" if company_inn else ""))
    if dest_city:
        meta_parts.append(f"Пункт доставки: {dest_city}")
    if deadline_date:
        meta_parts.append(f"Плановая дата заявки: {deadline_date}")
    title_str = f"СПЕЦИФИКАЦИЯ НА ЗАКУПКУ B2B / B2C - STORM PRINT RADAR ({' | '.join(meta_parts)})"

    rows_xml.append(
        f'<row r="1" ht="28" customHeight="1">'
        f'<c r="A1" s="1" t="inlineStr"><is><t>{_xml_escape(title_str)}</t></is></c>'
        + "".join(f'<c r="{col}1" s="1"/>' for col, _ in headers[1:])
        + "</row>"
    )
    rows_xml.append('<row r="2" ht="8" customHeight="1"/>')
    h_cells = "".join(
        f'<c r="{col}3" s="2" t="inlineStr"><is><t>{_xml_escape(label)}</t></is></c>'
        for col, label in headers
    )
    rows_xml.append(f'<row r="3" ht="26" customHeight="1">{h_cells}</row>')

    hyperlinks = []
    sheet_rels = []
    start_row = 4
    total_qty = 0
    total_goods_sum = 0.0
    total_ship_sum = 0.0
    total_grand_sum = 0.0
    total_vat = 0.0

    for idx, c in enumerate(cart_items):
        r_num = start_row + idx
        price = round(float(c.get("price_rub") or 0.0), 2)
        qty = max(1, int(c.get("qty") or 1))
        ship_rub = round(float(c.get("shipping_rub") or 0.0), 2)
        line_sum = round(price * qty, 2)
        line_grand = round(line_sum + ship_rub, 2)
        line_vat = round(line_grand * 20.0 / 120.0, 2)
        purl = str(c.get("product_url") or "").strip()

        total_qty += qty
        total_goods_sum = round(total_goods_sum + line_sum, 2)
        total_ship_sum = round(total_ship_sum + ship_rub, 2)
        total_grand_sum = round(total_grand_sum + line_grand, 2)
        total_vat = round(total_vat + line_vat, 2)

        if purl.startswith("http"):
            rel_id = f"rLink{idx + 1}"
            hyperlinks.append(f'<hyperlink ref="Q{r_num}" r:id="{rel_id}" display="{_xml_escape(purl)}"/>')
            sheet_rels.append(
                f'<Relationship Id="{rel_id}" '
                f'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
                f'Target="{_xml_escape(purl)}" TargetMode="External"/>'
            )

        row_cells = [
            f'<c r="A{r_num}" s="4" t="n"><v>{idx + 1}</v></c>',
            f'<c r="B{r_num}" s="4" t="inlineStr"><is><t>{_xml_escape(c.get("id", ""))}</t></is></c>',
            f'<c r="C{r_num}" s="3" t="inlineStr"><is><t>{_xml_escape(c.get("title", ""))}</t></is></c>',
            f'<c r="D{r_num}" s="4" t="inlineStr"><is><t>{_xml_escape(c.get("oem_part", ""))}</t></is></c>',
            f'<c r="E{r_num}" s="4" t="inlineStr"><is><t>{_xml_escape(c.get("sku", ""))}</t></is></c>',
            f'<c r="F{r_num}" s="3" t="inlineStr"><is><t>{_xml_escape(c.get("supplier_name", ""))}</t></is></c>',
            f'<c r="G{r_num}" s="4" t="inlineStr"><is><t>{_xml_escape(c.get("edo") or "Счет / ЭДО")}</t></is></c>',
            f'<c r="H{r_num}" s="3" t="inlineStr"><is><t>{_xml_escape(c.get("origin_city") or c.get("warehouse_city") or "Москва")}</t></is></c>',
            f'<c r="I{r_num}" s="3" t="inlineStr"><is><t>{_xml_escape(c.get("carrier") or "ТК / Самовывоз")}</t></is></c>',
            f'<c r="J{r_num}" s="4" t="inlineStr"><is><t>{_xml_escape(c.get("transit_label") or c.get("delivery_label") or "1-3 дн.")}</t></is></c>',
            f'<c r="K{r_num}" s="5" t="n"><v>{price:.2f}</v></c>',
            f'<c r="L{r_num}" s="6" t="n"><v>{qty}</v></c>',
            f'<c r="M{r_num}" s="5" t="n"><f>ROUND(K{r_num}*L{r_num},2)</f><v>{line_sum:.2f}</v></c>',
            f'<c r="N{r_num}" s="5" t="n"><v>{ship_rub:.2f}</v></c>',
            f'<c r="O{r_num}" s="5" t="n"><f>ROUND(M{r_num}+N{r_num},2)</f><v>{line_grand:.2f}</v></c>',
            f'<c r="P{r_num}" s="5" t="n"><f>ROUND(O{r_num}*20/120,2)</f><v>{line_vat:.2f}</v></c>',
            f'<c r="Q{r_num}" s="7" t="inlineStr"><is><t>{_xml_escape(purl)}</t></is></c>',
        ]
        rows_xml.append(f'<row r="{r_num}" ht="22" customHeight="1">{"".join(row_cells)}</row>')

    last_item_row = max(start_row, start_row + len(cart_items) - 1)
    sum_row = last_item_row + 1
    sum_cells = (
        f'<c r="A{sum_row}" s="8" t="inlineStr"><is><t>ИТОГО ПО СПЕЦИФИКАЦИИ С ДОСТАВКОЙ (с НДС 20%):</t></is></c>'
        + "".join(f'<c r="{col}{sum_row}" s="8"/>' for col in ["B", "C", "D", "E", "F", "G", "H", "I", "J", "K"])
        + f'<c r="L{sum_row}" s="10" t="n"><f>SUM(L{start_row}:L{last_item_row})</f><v>{total_qty}</v></c>'
        + f'<c r="M{sum_row}" s="9" t="n"><f>SUM(M{start_row}:M{last_item_row})</f><v>{total_goods_sum:.2f}</v></c>'
        + f'<c r="N{sum_row}" s="9" t="n"><f>SUM(N{start_row}:N{last_item_row})</f><v>{total_ship_sum:.2f}</v></c>'
        + f'<c r="O{sum_row}" s="9" t="n"><f>SUM(O{start_row}:O{last_item_row})</f><v>{total_grand_sum:.2f}</v></c>'
        + f'<c r="P{sum_row}" s="9" t="n"><f>SUM(P{start_row}:P{last_item_row})</f><v>{total_vat:.2f}</v></c>'
        + f'<c r="Q{sum_row}" s="8"/>'
    )
    rows_xml.append(f'<row r="{sum_row}" ht="25" customHeight="1">{sum_cells}</row>')

    hyperlinks_block = f'<hyperlinks>{"".join(hyperlinks)}</hyperlinks>' if hyperlinks else ""
    sheet1_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
           xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheetViews>
    <sheetView tabSelected="1" workbookViewId="0">
      <pane ySplit="3" topLeftCell="A4" activePane="bottomLeft" state="frozen"/>
    </sheetView>
  </sheetViews>
  <cols>
    <col min="1" max="1" width="6" customWidth="1"/>
    <col min="2" max="2" width="18" customWidth="1"/>
    <col min="3" max="3" width="50" customWidth="1"/>
    <col min="4" max="4" width="18" customWidth="1"/>
    <col min="5" max="5" width="18" customWidth="1"/>
    <col min="6" max="6" width="28" customWidth="1"/>
    <col min="7" max="7" width="20" customWidth="1"/>
    <col min="8" max="8" width="24" customWidth="1"/>
    <col min="9" max="9" width="26" customWidth="1"/>
    <col min="10" max="10" width="18" customWidth="1"/>
    <col min="11" max="11" width="17" customWidth="1"/>
    <col min="12" max="12" width="14" customWidth="1"/>
    <col min="13" max="13" width="18" customWidth="1"/>
    <col min="14" max="14" width="16" customWidth="1"/>
    <col min="15" max="15" width="20" customWidth="1"/>
    <col min="16" max="16" width="18" customWidth="1"/>
    <col min="17" max="17" width="46" customWidth="1"/>
  </cols>
  <sheetData>{"".join(rows_xml)}</sheetData>
  <autoFilter ref="A3:Q{last_item_row}"/>
  <mergeCells count="2">
    <mergeCell ref="A1:Q1"/>
    <mergeCell ref="A{sum_row}:K{sum_row}"/>
  </mergeCells>
  {hyperlinks_block}
</worksheet>"""

    sheet1_rels_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  {"".join(sheet_rels)}
</Relationships>"""

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml)
        zf.writestr("xl/styles.xml", styles_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1_xml)
        if sheet_rels:
            zf.writestr("xl/worksheets/_rels/sheet1.xml.rels", sheet1_rels_xml)
    return buf.getvalue()


def build_bom_csv_bytes(cart_items: List[Dict]) -> bytes:
    """Generates UTF-8-SIG semicolon-delimited CSV compatible with Russian Excel and 1C."""
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow([
        "№", "Наименование", "OEM / Партномер", "Артикул", "Поставщик",
        "Склад", "Доставка", "Цена, ₽", "Количество", "Сумма товаров, ₽",
        "Доставка, ₽", "Итого, ₽", "Ссылка"
    ])
    for idx, c in enumerate(cart_items, 1):
        price = round(float(c.get("price_rub") or 0), 2)
        qty = max(1, int(c.get("qty") or 1))
        ship = round(float(c.get("shipping_rub") or 0), 2)
        writer.writerow([
            idx,
            c.get("title", ""),
            c.get("oem_part", ""),
            c.get("sku", ""),
            c.get("supplier_name", ""),
            c.get("origin_city") or c.get("warehouse_city") or "Москва",
            c.get("transit_label") or c.get("delivery_label") or "",
            f"{price:.2f}".replace(".", ","),
            qty,
            f"{price * qty:.2f}".replace(".", ","),
            f"{ship:.2f}".replace(".", ","),
            f"{price * qty + ship:.2f}".replace(".", ","),
            c.get("product_url", ""),
        ])
    return buf.getvalue().encode("utf-8-sig")
