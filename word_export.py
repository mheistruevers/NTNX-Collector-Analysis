from io import BytesIO
from datetime import datetime
import os
import re
import pandas as pd
import streamlit as st
from PIL import Image

from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.patches import Polygon, Rectangle

from docx import Document
from docx.shared import Inches, Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls


NUTANIX_BLUE = "034EA2"
HEADER_BG = "034EA2"
ZEBRA_BG = "F7F9FC"
KPI_BG = "F0F4F8"
WARN_BG = "FFF4E5"
BORDER_COLOR = "D9E1EC"


# ==========================================
# 1. Diagramm-Renderer (gecacht für Speed)
# ==========================================
def _add_watermark(fig):
    logo_path = "images/nutanix-x.png"
    if os.path.exists(logo_path):
        try:
            img = Image.open(logo_path).convert("RGBA")
            ax_bg = fig.add_axes([0.25, 0.15, 0.5, 0.7], zorder=0)
            ax_bg.imshow(img, alpha=0.05)
            ax_bg.axis("off")
        except Exception:
            pass


@st.cache_data
def _make_donut_png(used_pct: float, center_text: str) -> bytes:
    pct = max(0.0, min(100.0, float(used_pct if pd.notna(used_pct) else 0.0)))
    values = [pct, max(0.0, 100.0 - pct)]

    fig = Figure(figsize=(2.2, 1.7), dpi=200)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    ax.pie(
        values,
        colors=["#034EA2", "#BBE3F3"],
        startangle=90,
        counterclock=False,
        wedgeprops=dict(width=0.18, edgecolor="white", linewidth=1),
    )
    ax.text(0, 0, center_text, ha="center", va="center", fontsize=13, fontweight="bold", color="#000000")
    ax.set_aspect("equal")
    fig.subplots_adjust(left=0.02, right=0.98, top=0.98, bottom=0.02)

    buf = BytesIO()
    fig.savefig(buf, format="png", transparent=True)
    return buf.getvalue()


@st.cache_data
def _make_bar_png(values_tuple: tuple, y_label: str) -> bytes:
    labels = ["Provisioned", "Peak", "Average", "Median", "95th Percentile"]
    colors = ["#F36D21", "#4C4C4E", "#6560AB", "#3ABFEF", "#034EA2"]
    vals = [float(v) if pd.notna(v) else 0.0 for v in values_tuple]

    fig = Figure(figsize=(6.2, 2.7), dpi=200)
    FigureCanvasAgg(fig)
    _add_watermark(fig)

    ax = fig.add_subplot(111, zorder=2)
    ax.patch.set_alpha(0.0)
    bars = ax.bar(range(len(labels)), vals, color=colors, width=0.62, zorder=3)

    max_val = max(vals) if vals and max(vals) > 0 else 1.0
    ax.set_ylim(0, max_val * 1.25)
    ax.set_ylabel(y_label, fontsize=9, color="#333333")
    ax.set_xticks([])
    ax.yaxis.grid(True, linestyle="-", alpha=0.3, color="#CCCCCC", zorder=1)
    ax.tick_params(axis="y", labelsize=8, colors="#555555")

    for spine in ["top", "right", "left"]:
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color("#CCCCCC")

    for bar, name, val in zip(bars, labels, vals):
        val_str = f"{val:.0f}" if y_label == "vCPUs" else f"{val:.2f}"
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + (max_val * 0.03),
            f"{name}\n({val_str})",
            ha="center",
            va="bottom",
            fontsize=8,
            color="#222222",
            fontweight="bold",
        )

    fig.subplots_adjust(left=0.11, right=0.98, top=0.92, bottom=0.06)
    buf = BytesIO()
    fig.savefig(buf, format="png", facecolor="white")
    return buf.getvalue()


@st.cache_data
def _make_storage_funnel_png(prov_tib: float, cons_tib: float) -> bytes:
    fig = Figure(figsize=(5.5, 2.3), dpi=200)
    FigureCanvasAgg(fig)
    _add_watermark(fig)

    ax = fig.add_subplot(111, zorder=2)
    ax.patch.set_alpha(0.0)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 4)
    ax.axis("off")

    max_v = max(prov_tib, cons_tib, 0.01)
    h1 = max(0.8, 3.2 * (prov_tib / max_v))
    h2 = max(0.8, 3.2 * (cons_tib / max_v))
    y1_bot, y1_top = 2.0 - h1 / 2, 2.0 + h1 / 2
    y2_bot, y2_top = 2.0 - h2 / 2, 2.0 + h2 / 2

    # Linker Block (Provisioned)
    ax.add_patch(Rectangle((0.4, y1_bot), 3.8, h1, facecolor="#F36D21", edgecolor="none", zorder=3))
    # Verbindungs-Trapez
    ax.add_patch(
        Polygon(
            [[4.2, y1_top], [5.8, y2_top], [5.8, y2_bot], [4.2, y1_bot]],
            closed=True,
            facecolor="#8C8C8C",
            edgecolor="none",
            zorder=2,
        )
    )
    # Rechter Block (Consumed)
    ax.add_patch(Rectangle((5.8, y2_bot), 3.8, h2, facecolor="#034EA2", edgecolor="none", zorder=3))

    ax.text(2.3, 2.0, f"Provisioned:\n{prov_tib:.2f} TiB", ha="center", va="center", fontsize=10, fontweight="bold", color="#000000", zorder=4)
    ax.text(7.7, 2.0, f"Consumed:\n{cons_tib:.2f} TiB", ha="center", va="center", fontsize=10, fontweight="bold", color="#FFFFFF", zorder=4)

    fig.subplots_adjust(left=0.01, right=0.99, top=0.98, bottom=0.02)
    buf = BytesIO()
    fig.savefig(buf, format="png", facecolor="white")
    return buf.getvalue()


# ==========================================
# 2. Word-XML & Tabellen-Hilfsfunktionen
# ==========================================
def _set_cell_bg(cell, hex_color: str):
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shd)


def _set_cell_margins(cell, top=90, bottom=90, left=140, right=140):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tcPr.append(tcMar)


def _set_table_borders(table, color=BORDER_COLOR):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def _prevent_row_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))


def _repeat_header_row(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))


def _add_section_heading(doc, title: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(title)
    run.bold = True
    run.font.size = Pt(14)
    run.font.color.rgb = RGBColor.from_string(NUTANIX_BLUE)

    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:bottom w:val="single" w:sz="8" w:space="3" w:color="{NUTANIX_BLUE}"/>'
        f'</w:pBdr>'
    )
    p._p.get_or_add_pPr().append(pBdr)


def _add_sub_heading(doc, title: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(9)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(title)
    run.bold = True
    run.font.size = Pt(11)
    run.font.color.rgb = RGBColor(0x22, 0x22, 0x22)


def _add_info_box(doc, text: str, bg_color=KPI_BG, bold_prefix=""):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl, color=BORDER_COLOR)
    cell = tbl.cell(0, 0)
    _set_cell_bg(cell, bg_color)
    _set_cell_margins(cell, top=110, bottom=110, left=160, right=160)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        r_pre.bold = True
        r_pre.font.size = Pt(9.5)
    r_txt = p.add_run(text)
    r_txt.font.size = Pt(9.5)


def _add_df_table(doc, df: pd.DataFrame, title: str = None):
    if title:
        _add_sub_heading(doc, title)

    cols = list(df.columns)
    tbl = doc.add_table(rows=1, cols=len(cols))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl)

    # Header
    hdr_row = tbl.rows[0]
    _repeat_header_row(hdr_row)
    _prevent_row_split(hdr_row)
    for idx, col_name in enumerate(cols):
        cell = hdr_row.cells[idx]
        _set_cell_bg(cell, HEADER_BG)
        _set_cell_margins(cell, top=90, bottom=90, left=130, right=130)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if idx == len(cols) - 1 and len(cols) > 1 else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(str(col_name))
        run.bold = True
        run.font.size = Pt(9.5)
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    # Datenzeilen
    for r_idx, (_, row_data) in enumerate(df.iterrows()):
        row = tbl.add_row()
        _prevent_row_split(row)
        bg = ZEBRA_BG if r_idx % 2 == 1 else "FFFFFF"
        for c_idx, val in enumerate(row_data):
            cell = row.cells[c_idx]
            if bg != "FFFFFF":
                _set_cell_bg(cell, bg)
            _set_cell_margins(cell, top=75, bottom=75, left=130, right=130)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if c_idx == len(cols) - 1 and len(cols) > 1 else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_after = Pt(0)
            run = p.add_run(str(val))
            run.font.size = Pt(9.5)
            run.font.color.rgb = RGBColor(0x1F, 0x29, 0x37)


def _add_note(doc, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(6)
    parts = re.split(r"(\*\*.*?\*\*)", text)
    for part in parts:
        if part.startswith("**") and part.endswith("**"):
            r = p.add_run(part[2:-2])
            r.bold = True
        else:
            r = p.add_run(part.replace("`", ""))
        r.font.size = Pt(9)
        r.font.color.rgb = RGBColor(0x4B, 0x55, 0x63)


# ==========================================
# 3. Hauptfunktion: Word-Dokument bauen
# ==========================================
def generate_word_report(
    source_filename: str,
    selected_clusters: list,
    has_cvms: bool,
    datacenter_count: int,
    cluster_count: int,
    host_count: int,
    vm_count: int,
    cpu_infos: tuple,
    memory_infos: tuple,
    storage_infos: tuple,
    iops_95th: float,
    rw_ratio: tuple,
    pCPU_df: pd.DataFrame,
    memory_df: pd.DataFrame,
    hardware_df: pd.DataFrame,
    vm_counts: tuple,
    top_vms_vCPU: pd.DataFrame,
    top_vms_vMemory: pd.DataFrame,
    top_vms_vStorage_consumed: pd.DataFrame,
    guest_os_df: pd.DataFrame,
    vCPU_provisioned_df: pd.DataFrame,
    vCPU_overview_df: pd.DataFrame,
    vRAM_provisioned_df: pd.DataFrame,
    vMemory_overview_df: pd.DataFrame,
    vPartition_df: pd.DataFrame,
    vDisk_df: pd.DataFrame,
    vmList_df: pd.DataFrame,
    vSnapshot_df: pd.DataFrame,
    sizing_state: dict,
) -> bytes:
    doc = Document()

    # Seitenränder (A4)
    for section in doc.sections:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(1.8)
        section.bottom_margin = Cm(1.8)
        section.left_margin = Cm(1.8)
        section.right_margin = Cm(1.8)

    style_normal = doc.styles["Normal"]
    style_normal.font.name = "Calibri"
    style_normal.font.size = Pt(10)

    # --- Header / Titel ---
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_after = Pt(2)
    r_title = p_title.add_run("Nutanix Collector Analyse")
    r_title.bold = True
    r_title.font.size = Pt(22)
    r_title.font.color.rgb = RGBColor.from_string(NUTANIX_BLUE)

    p_meta = doc.add_paragraph()
    p_meta.paragraph_format.space_after = Pt(8)
    r_meta = p_meta.add_run(
        f"Exportiert am: {datetime.now().strftime('%d.%m.%Y %H:%M')} Uhr  |  "
        f"Quelldatei: {source_filename}\n"
        f"Selektierte vCluster: {', '.join(str(c) for c in selected_clusters)}"
    )
    r_meta.font.size = Pt(9.5)
    r_meta.font.color.rgb = RGBColor(0x55, 0x55, 0x55)

    _add_info_box(
        doc,
        "Hierbei handelt es sich lediglich um ein privates Hobby-Projekt – keine Garantie auf Vollständigkeit oder Korrektheit der Auswertung / Daten.",
        bg_color=KPI_BG,
        bold_prefix="Disclaimer: ",
    )

    if has_cvms:
        doc.add_paragraph().paragraph_format.space_after = Pt(2)
        _add_info_box(
            doc,
            "Die Collector Auswertung scheint Nutanix CVMs zu enthalten, welche die Auswertung (insbesondere im Storage-Bereich) stark verfälschen können. Es wird empfohlen, Auswertungen von Nutanix-Umgebungen über Prism abzuziehen oder CVMs manuell aus der Collector-Excel-Datei zu entfernen.",
            bg_color=WARN_BG,
            bold_prefix="Achtung (CVMs erkannt): ",
        )

    # --- 1. vCluster Übersicht ---
    _add_section_heading(doc, "1. vCluster Übersicht")
    p_sum = doc.add_paragraph()
    p_sum.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sum.paragraph_format.space_after = Pt(8)
    r_sum = p_sum.add_run(
        f"Die Auswertung umfasst {datacenter_count} Rechenzentren, {cluster_count} Cluster, {host_count} Hosts und {vm_count} VMs."
    )
    r_sum.bold = True
    r_sum.font.size = Pt(11)

    total_ghz, consumed_ghz, cpu_pct = cpu_infos
    total_mem, consumed_mem, mem_pct = memory_infos
    stor_prov, stor_cons, stor_pct = storage_infos

    donut_tbl = doc.add_table(rows=1, cols=3)
    donut_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    donut_specs = [
        ("pCPU", cpu_pct[0], f"{consumed_ghz} GHz verwendet\n{total_ghz} GHz verfügbar"),
        ("pMemory", mem_pct[0], f"{consumed_mem} GiB verwendet\n{total_mem} GiB verfügbar"),
        ("vStorage", stor_pct[0], f"{stor_cons} TiB verwendet\n{stor_prov} TiB zugewiesen"),
    ]
    for idx, (label, pct_val, sub_txt) in enumerate(donut_specs):
        cell = donut_tbl.cell(0, idx)
        _set_cell_margins(cell, top=60, bottom=60, left=60, right=60)
        p_h = cell.paragraphs[0]
        p_h.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_h.paragraph_format.space_after = Pt(2)
        rh = p_h.add_run(f"{label}:")
        rh.bold = True
        rh.font.size = Pt(10.5)

        png_bytes = _make_donut_png(round(float(pct_val), 2), f"{round(float(pct_val), 2)} %")
        p_img = cell.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_after = Pt(2)
        p_img.add_run().add_picture(BytesIO(png_bytes), width=Inches(1.65))

        p_sub = cell.add_paragraph()
        p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_sub.paragraph_format.space_after = Pt(0)
        rs = p_sub.add_run(sub_txt)
        rs.font.size = Pt(9)

    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    io_tbl = doc.add_table(rows=1, cols=2)
    io_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(io_tbl)
    for idx, (k_title, k_val) in enumerate([
        ("IOPS (95th Percentile)", f"{iops_95th}"),
        ("Read / Write Verhältnis", f"{rw_ratio[0]} % / {rw_ratio[1]} %"),
    ]):
        c = io_tbl.cell(0, idx)
        _set_cell_bg(c, KPI_BG)
        _set_cell_margins(c, top=80, bottom=80, left=120, right=120)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        r1 = p.add_run(f"{k_title}:  ")
        r1.bold = True
        r2 = p.add_run(k_val)
        r2.bold = True
        r2.font.color.rgb = RGBColor.from_string(NUTANIX_BLUE)

    # --- 2. vHosts Details ---
    _add_section_heading(doc, "2. vHosts Details")
    _add_df_table(doc, pCPU_df, "pCPU Details")
    _add_df_table(doc, memory_df, "pMemory Details")
    _add_df_table(doc, hardware_df, "vHost Details")

    # --- 3. VM Details ---
    _add_section_heading(doc, "3. VM Details")
    vm_on, vm_off, vm_tot = vm_counts
    vm_kpi_tbl = doc.add_table(rows=1, cols=3)
    vm_kpi_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(vm_kpi_tbl)
    for idx, txt in enumerate([f"VMs On: {vm_on}", f"VMs Off: {vm_off}", f"VMs Gesamt: {vm_tot}"]):
        c = vm_kpi_tbl.cell(0, idx)
        _set_cell_bg(c, KPI_BG)
        _set_cell_margins(c, top=80, bottom=80, left=100, right=100)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(txt)
        r.bold = True

    _add_df_table(doc, top_vms_vCPU, "Top 10 VMs: vCPU (On)")
    _add_df_table(doc, top_vms_vMemory, "Top 10 VMs: vMemory (On)")
    _add_df_table(doc, top_vms_vStorage_consumed, "Top 10 VMs: vStorage consumed")

    # --- 4. VM Gastbetriebssystem Details ---
    _add_section_heading(doc, "4. VM Gastbetriebssystem Details")
    _add_df_table(doc, guest_os_df)
    _add_note(
        doc,
        "Ein Auslesen der Gastbetriebssysteme setzt u.A. voraus, dass die passenden Guest Tools in den VMs installiert sind und diese eingeschaltet sind/waren. Dies ist i.d.R. nicht überall der Fall, daher zeigt die obige Tabelle nur die Gastbetriebssysteme von den VMs, bei welchen solch ein Auslesen möglich war.",
    )

    # --- 5. vCPU Details ---
    _add_section_heading(doc, "5. vCPU Details")
    _add_df_table(doc, vCPU_provisioned_df, "Generelle vCPU Auswertung")
    _add_df_table(doc, vCPU_overview_df, "Nutzungs-basierte vCPU Auswertung (On)")

    vcpu_vals = tuple(pd.to_numeric(vCPU_overview_df["vCPUs"], errors="coerce").fillna(0.0).tolist())
    p_vcpu_chart = doc.add_paragraph()
    p_vcpu_chart.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_vcpu_chart.paragraph_format.space_before = Pt(6)
    p_vcpu_chart.add_run().add_picture(BytesIO(_make_bar_png(vcpu_vals, "vCPUs")), width=Inches(5.4))

    _add_note(
        doc,
        "Der Nutanix Collector kann neben den zugewiesenen vCPU Ressourcen an die VMs ebenfalls die Performance Werte der letzten 7 Tage in 30 Minuten Intervallen aus vCenter/Prism auslesen und bietet anhand dessen eine Möglichkeit für Rückschlüsse auf tatsächlich verwendete / benötigte vCPU Ressourcen. Bei der Nutzungs-basierten Auswertung wird die jeweils prozentuale Auslastung pro angeschalteter VM mit den zugewiesenen vCPU Werten multipliziert und mit zusätzlich 20% Puffer versehen. **Da vCPU überprovisioniert werden kann, bietet es sich an die tatsächlich benötigten vCPU Werte zu verwenden (95th Percentile empfohlen).**",
    )

    # --- 6. vRAM Details ---
    _add_section_heading(doc, "6. vRAM Details")
    _add_df_table(doc, vRAM_provisioned_df, "Generelle vMemory Auswertung")
    _add_df_table(doc, vMemory_overview_df, "Nutzungs-basierte vMemory Auswertung (On)")

    vram_vals = tuple(pd.to_numeric(vMemory_overview_df["GiB"], errors="coerce").fillna(0.0).tolist())
    p_vram_chart = doc.add_paragraph()
    p_vram_chart.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_vram_chart.paragraph_format.space_before = Pt(6)
    p_vram_chart.add_run().add_picture(BytesIO(_make_bar_png(vram_vals, "GiB")), width=Inches(5.4))

    _add_note(
        doc,
        "Der Nutanix Collector kann neben den zugewiesenen vMemory Ressourcen an die VMs ebenfalls die Performance Werte der letzten 7 Tage in 30 Minuten Intervallen aus vCenter/Prism auslesen und bietet anhand dessen eine Möglichkeit für Rückschlüsse auf tatsächlich verwendete / benötigte vMemory Ressourcen. Bei der Nutzungs-basierten Auswertung wird die jeweils prozentuale Auslastung pro angeschalteter VM mit den zugewiesenen vMemory Werten multipliziert und mit zusätzlich 20% Puffer versehen. **Da vMemory nicht überprovisioniert werden sollte, sollte beim Sizing lediglich die konfigurierten/provisioned Werte verwendet werden.** Die tatsächliche Auslastung kann aber Rückschlüsse auf ein potenzielles Optimierungspotenzial und damit verbundene Kosteneinsparungen aufzeigen.",
    )

    # --- 7. vStorage Details ---
    _add_section_heading(doc, "7. vStorage Details")
    _add_df_table(doc, vPartition_df, "vPartition Auswertung")
    _add_df_table(doc, vDisk_df, "vDisk Auswertung")
    _add_df_table(doc, vSnapshot_df, "vSnapshot Auswertung")
    _add_note(doc, "Die vSnapshots werden beim Sizing nicht berücksichtigt und dienen nur als Zusatzinformation.")

    _add_sub_heading(doc, "VM Storage Auswertung")
    _add_note(
        doc,
        "In der Regel werden bei einer Auswertung die vPartition Daten herangezogen. Jedoch kann es sein, dass nicht für alle VMs die vPartition Daten vorliegen (z.B. durch fehlende Guest Tools), daher wird für diese VMs auf die vDisk Daten zurückgegriffen, um so für alle VMs den Storage Bedarf bestmöglich erfassen zu können. Für eine `provisioned` Storage Berechnung wird 100% der vDisk Kapazität angenommen, für eine `consumed` Storage Berechnung wird 80% der vDisk Kapazität angenommen.",
    )
    _add_df_table(doc, vmList_df)

    prov_overall = float(vmList_df.iloc[8]["Werte"].replace(" TiB", ""))
    cons_overall = float(vmList_df.iloc[5]["Werte"].replace(" TiB", ""))
    p_stor_chart = doc.add_paragraph()
    p_stor_chart.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_stor_chart.paragraph_format.space_before = Pt(6)
    p_stor_chart.add_run().add_picture(BytesIO(_make_storage_funnel_png(prov_overall, cons_overall)), width=Inches(4.8))

    # --- 8. Sizing-Eckdaten (Berechnung & Ergebnis) ---
    _add_section_heading(doc, "8. Sizing-Eckdaten-Berechnung & Ergebnis")
    sizing_params_df = pd.DataFrame({
        "Ressource": ["vCPU Sizing", "vMemory Sizing", "vStorage Sizing"],
        "Gewählte Sizing-Grundlage": [
            sizing_state["vCPU_selectbox"],
            sizing_state["vRAM_selectbox"],
            sizing_state["vStorage_selectbox"],
        ],
        "Wachstum": [
            f"{sizing_state['vCPU_slider']} %",
            f"{sizing_state['vRAM_slider']} %",
            f"{sizing_state['vStorage_slider']} %",
        ],
    })
    _add_df_table(doc, sizing_params_df, "Gewählte Sizing-Parameter")
    _add_note(doc, "Hinweis: Die mit * markierten Optionen stellen die jeweilige Empfehlung für vCPU, vRAM und vStorage dar.")

    _add_sub_heading(doc, "Sizing-Eckdaten-Ergebnis")
    res_tbl = doc.add_table(rows=4, cols=4)
    res_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(res_tbl)

    headers = [
        ("", None),
        ("vCPU", "images/vCPU.png"),
        ("vRAM", "images/vRAM.png"),
        ("vStorage", "images/vStorage.png"),
    ]
    for col_idx, (h_text, icon_path) in enumerate(headers):
        cell = res_tbl.cell(0, col_idx)
        _set_cell_bg(cell, KPI_BG)
        _set_cell_margins(cell, top=90, bottom=90, left=100, right=100)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if col_idx > 0 else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_after = Pt(0)
        if icon_path and os.path.exists(icon_path):
            p.add_run().add_picture(icon_path, width=Inches(0.35))
            p.add_run("\n")
        r = p.add_run(h_text)
        r.bold = True
        r.font.size = Pt(11)
        r.font.color.rgb = RGBColor.from_string(NUTANIX_BLUE)

    result_rows = [
        ("Ausgangswert", f"{sizing_state['vCPU_basis']} vCPUs", f"{sizing_state['vRAM_basis']} GiB", f"{sizing_state['vStorage_basis']} TiB", False),
        ("Wachstum (+)", f"+ {sizing_state['vCPU_growth']} vCPUs", f"+ {sizing_state['vRAM_growth']} GiB", f"+ {sizing_state['vStorage_growth']} TiB", False),
        ("Endwert", f"{sizing_state['vCPU_final']} vCPUs", f"{sizing_state['vRAM_final']} GiB", f"{sizing_state['vStorage_final']} TiB", True),
    ]
    for r_offset, (row_label, c_val, m_val, s_val, is_final) in enumerate(result_rows, start=1):
        row = res_tbl.rows[r_offset]
        _prevent_row_split(row)
        for c_idx, val_txt in enumerate([row_label, c_val, m_val, s_val]):
            cell = row.cells[c_idx]
            if is_final:
                _set_cell_bg(cell, ZEBRA_BG)
            _set_cell_margins(cell, top=85, bottom=85, left=110, right=110)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx > 0 else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(val_txt)
            r.bold = is_final or (c_idx == 0)
            r.font.size = Pt(11 if is_final else 10)
            if is_final and c_idx > 0:
                r.font.color.rgb = RGBColor.from_string(NUTANIX_BLUE)

    out_buf = BytesIO()
    doc.save(out_buf)
    return out_buf.getvalue()