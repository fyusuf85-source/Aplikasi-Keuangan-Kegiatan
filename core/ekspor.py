"""Pembuat berkas PDF (ReportLab) dan Excel (openpyxl) dari struktur laporan.

Struktur laporan:
  {"judul": str, "kolom": [(nama, tipe)], "baris": [[nilai, ...]], "total": [..] | None,
   "catatan": [str]}
tipe kolom: teks | tgl | rp | angka | persen
"""
import io
from datetime import date, datetime

KOP_BAWAAN = {"baris": ["PESANTREN IMAM SYAFI'I", "Laporan Keuangan Kegiatan"], "logo": None}
RATA_KANAN = ("rp", "angka", "persen")


def rupiah(n):
    if n is None:
        return "—"
    n = int(n)
    teks = "Rp" + f"{abs(n):,}".replace(",", ".")
    return "-" + teks if n < 0 else teks


def format_nilai(nilai, tipe):
    if nilai is None or nilai == "":
        return "—" if tipe in ("rp", "persen") else ""
    if tipe == "rp":
        return rupiah(nilai)
    if tipe == "tgl":
        if isinstance(nilai, (date, datetime)):
            return nilai.strftime("%d-%m-%Y")
        return str(nilai)
    if tipe == "persen":
        return f"{nilai}%"
    if tipe == "angka":
        return f"{int(nilai):,}".replace(",", ".")
    return str(nilai)


# ------------------------------------------------------------------------ PDF

def ke_pdf(lap, ringkas_filter="", pembuat="", waktu=None, kop=None):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
    )
    from xml.sax.saxutils import escape

    kop = kop or KOP_BAWAAN
    waktu = waktu or datetime.now()
    hijau = colors.HexColor("#14532d")
    gaya = ParagraphStyle("sel", fontName="Helvetica", fontSize=8, leading=10)
    gaya_kanan = ParagraphStyle("kanan", parent=gaya, alignment=2)
    gaya_kepala = ParagraphStyle("kepala", parent=gaya, fontName="Helvetica-Bold",
                                 textColor=colors.white)
    gaya_kepala_kanan = ParagraphStyle("kepalak", parent=gaya_kepala, alignment=2)
    gaya_total = ParagraphStyle("total", parent=gaya, fontName="Helvetica-Bold")
    gaya_total_kanan = ParagraphStyle("totalk", parent=gaya_total, alignment=2)
    judul = ParagraphStyle("judul", fontName="Helvetica-Bold", fontSize=13, leading=16,
                           alignment=1)
    kop1 = ParagraphStyle("kop1", fontName="Helvetica-Bold", fontSize=14, leading=17,
                          alignment=1)
    kop2 = ParagraphStyle("kop2", fontName="Helvetica", fontSize=9, leading=12, alignment=1)
    kecil = ParagraphStyle("kecil", fontName="Helvetica", fontSize=8, leading=10,
                           textColor=colors.HexColor("#444444"))

    def p(teks, st):
        return Paragraph(escape(str(teks)).replace("\n", "<br/>"), st)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=15 * mm, title=lap["judul"],
                            author=pembuat or "Aplikasi Keuangan Kegiatan")
    lebar = landscape(A4)[0] - 24 * mm
    isi = []

    teks_kop = [p(kop["baris"][0], kop1)] + [p(b, kop2) for b in kop["baris"][1:]]
    if kop.get("logo"):
        try:
            logo = Image(kop["logo"], width=18 * mm, height=18 * mm, kind="proportional")
            kepala = Table([[logo, teks_kop, ""]], colWidths=[22 * mm, lebar - 44 * mm, 22 * mm])
            kepala.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
            isi.append(kepala)
        except Exception:
            isi.extend(teks_kop)
    else:
        isi.extend(teks_kop)
    garis = Table([[""]], colWidths=[lebar], rowHeights=[2])
    garis.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 1.2, hijau)]))
    isi += [Spacer(1, 3), garis, Spacer(1, 6), p(lap["judul"].upper(), judul)]
    if ringkas_filter:
        isi += [Spacer(1, 2), p(ringkas_filter, ParagraphStyle("f", parent=kop2))]
    isi.append(Spacer(1, 8))

    kolom = lap["kolom"]
    # lebar kolom proporsional terhadap isi (dibatasi agar tidak ada kolom terlalu sempit/lebar)
    panjang = []
    for i, (nama, tipe) in enumerate(kolom):
        isi_col = [len(format_nilai(r[i], tipe)) for r in lap["baris"][:200]] or [0]
        panjang.append(min(max(max(isi_col), len(nama) * 0.8, 6), 45))
    jumlah = sum(panjang)
    lebar_kol = [lebar * x / jumlah for x in panjang]

    data = [[p(nama, gaya_kepala_kanan if tipe in RATA_KANAN else gaya_kepala)
             for nama, tipe in kolom]]
    for r in lap["baris"]:
        data.append([p(format_nilai(v, t), gaya_kanan if t in RATA_KANAN else gaya)
                     for v, (_, t) in zip(r, kolom)])
    if lap.get("total"):
        data.append([p(format_nilai(v, t), gaya_total_kanan if t in RATA_KANAN else gaya_total)
                     for v, (_, t) in zip(lap["total"], kolom)])
    tabel = Table(data, colWidths=lebar_kol, repeatRows=1)
    st = [("BACKGROUND", (0, 0), (-1, 0), hijau),
          ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#9ca3af")),
          ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f4f6")]),
          ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if lap.get("total"):
        st.append(("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#dcfce7")))
    tabel.setStyle(TableStyle(st))
    isi.append(tabel)
    if not lap["baris"]:
        isi += [Spacer(1, 6), p("Tidak ada data untuk filter yang dipilih.", kecil)]
    for c in lap.get("catatan", []):
        isi += [Spacer(1, 4), p(c, kecil)]

    cap = f"Dicetak oleh {pembuat or '-'} pada {waktu.strftime('%d-%m-%Y %H:%M')}"

    def kaki(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(12 * mm, 8 * mm, cap)
        canvas.drawRightString(landscape(A4)[0] - 12 * mm, 8 * mm, f"Halaman {d.page}")
        canvas.restoreState()

    doc.build(isi, onFirstPage=kaki, onLaterPages=kaki)
    return buf.getvalue()


# ---------------------------------------------------------------------- Excel

def ke_excel(lap, ringkas_filter="", pembuat="", waktu=None, kop=None):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    kop = kop or KOP_BAWAAN
    waktu = waktu or datetime.now()
    wb = Workbook()
    ws = wb.active
    ws.title = lap["judul"][:31].replace("/", "-")
    kolom = lap["kolom"]
    n = len(kolom)
    baris_ke = 1

    def tulis(teks, tebal=False, ukuran=11, tengah=True):
        nonlocal baris_ke
        c = ws.cell(row=baris_ke, column=1, value=teks)
        c.font = Font(bold=tebal, size=ukuran)
        c.alignment = Alignment(horizontal="center" if tengah else "left")
        if n > 1:
            ws.merge_cells(start_row=baris_ke, start_column=1, end_row=baris_ke, end_column=n)
        baris_ke += 1

    tulis(kop["baris"][0], True, 14)
    for b in kop["baris"][1:]:
        tulis(b, False, 10)
    baris_ke += 1
    tulis(lap["judul"].upper(), True, 12)
    if ringkas_filter:
        tulis(ringkas_filter, False, 10)
    baris_ke += 1

    hijau = PatternFill("solid", fgColor="14532D")
    kepala = baris_ke
    for j, (nama, tipe) in enumerate(kolom, 1):
        c = ws.cell(row=baris_ke, column=j, value=nama)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = hijau
        c.alignment = Alignment(horizontal="right" if tipe in RATA_KANAN else "left",
                                vertical="center", wrap_text=True)
    baris_ke += 1

    def isi_baris(r, tebal=False, warna=None):
        nonlocal baris_ke
        for j, (v, (_, tipe)) in enumerate(zip(r, kolom), 1):
            if tipe == "persen" and v is not None:
                v = v / 100
            c = ws.cell(row=baris_ke, column=j, value=v if v != "" else None)
            if tipe == "rp":
                c.number_format = '"Rp"#,##0;[Red]-"Rp"#,##0'
            elif tipe == "tgl":
                c.number_format = "DD-MM-YYYY"
                c.alignment = Alignment(horizontal="left")
            elif tipe == "persen":
                c.number_format = "0%"
            elif tipe == "angka":
                c.number_format = "#,##0"
            else:
                c.alignment = Alignment(wrap_text=True, vertical="top")
            if tebal:
                c.font = Font(bold=True)
            if warna:
                c.fill = PatternFill("solid", fgColor=warna)
        baris_ke += 1

    for r in lap["baris"]:
        isi_baris(r)
    if lap.get("total"):
        isi_baris(lap["total"], True, "DCFCE7")
    if not lap["baris"]:
        ws.cell(row=baris_ke, column=1, value="Tidak ada data untuk filter yang dipilih.")
        baris_ke += 1
    baris_ke += 1
    for c in lap.get("catatan", []):
        ws.cell(row=baris_ke, column=1, value=c)
        baris_ke += 1
    ws.cell(row=baris_ke, column=1,
            value=f"Dicetak oleh {pembuat or '-'} pada {waktu.strftime('%d-%m-%Y %H:%M')}")

    for j, (nama, tipe) in enumerate(kolom, 1):
        ukur = [len(format_nilai(r[j - 1], tipe)) for r in lap["baris"][:300]] or [0]
        ws.column_dimensions[get_column_letter(j)].width = min(max(max(ukur), len(nama), 10) + 2, 50)
    ws.freeze_panes = ws.cell(row=kepala + 1, column=1)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ----------------------------------------------------------------- PDF dokumen

def ke_pdf_dokumen(dok, kop=None, pembuat="", waktu=None):
    """PDF dokumen bertahap (LPJ): bagian kv/teks/tabel + blok tanda tangan."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
    )
    from xml.sax.saxutils import escape

    kop = kop or KOP_BAWAAN
    waktu = waktu or datetime.now()
    hijau = colors.HexColor("#14532d")
    dasar = ParagraphStyle("d", fontName="Helvetica", fontSize=8.5, leading=11)
    kanan = ParagraphStyle("k", parent=dasar, alignment=2)
    kepala = ParagraphStyle("h", parent=dasar, fontName="Helvetica-Bold", textColor=colors.white)
    kepala_k = ParagraphStyle("hk", parent=kepala, alignment=2)
    tebal = ParagraphStyle("t", parent=dasar, fontName="Helvetica-Bold")
    tebal_k = ParagraphStyle("tk", parent=tebal, alignment=2)
    bagian_st = ParagraphStyle("b", fontName="Helvetica-Bold", fontSize=10, leading=13,
                               textColor=hijau, spaceBefore=8, spaceAfter=3)
    judul = ParagraphStyle("j", fontName="Helvetica-Bold", fontSize=13, leading=16, alignment=1)
    tengah = ParagraphStyle("c", parent=dasar, alignment=1)
    peringatan = ParagraphStyle("p", parent=dasar, alignment=1, textColor=colors.HexColor("#b91c1c"),
                                fontName="Helvetica-Bold")
    kop1 = ParagraphStyle("kp1", fontName="Helvetica-Bold", fontSize=14, leading=17, alignment=1)
    kop2 = ParagraphStyle("kp2", fontName="Helvetica", fontSize=9, leading=12, alignment=1)

    def p(teks, st):
        return Paragraph(escape(str(teks)).replace("\n", "<br/>"), st)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=12 * mm, bottomMargin=16 * mm, title=dok["judul"],
                            author=pembuat or "Aplikasi Keuangan Kegiatan")
    lebar = A4[0] - 30 * mm
    isi = []
    teks_kop = [p(kop["baris"][0], kop1)] + [p(b, kop2) for b in kop["baris"][1:]]
    if kop.get("logo"):
        try:
            logo = Image(kop["logo"], width=18 * mm, height=18 * mm, kind="proportional")
            t = Table([[logo, teks_kop, ""]], colWidths=[22 * mm, lebar - 44 * mm, 22 * mm])
            t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
            isi.append(t)
        except Exception:
            isi.extend(teks_kop)
    else:
        isi.extend(teks_kop)
    garis = Table([[""]], colWidths=[lebar], rowHeights=[2])
    garis.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 1.2, hijau)]))
    isi += [Spacer(1, 3), garis, Spacer(1, 6), p(dok["judul"].upper(), judul),
            p(dok.get("subjudul", ""), tengah)]
    if dok.get("peringatan"):
        isi += [Spacer(1, 3), p(dok["peringatan"], peringatan)]

    for b in dok["bagian"]:
        isi.append(Paragraph(escape(b["judul"]), bagian_st))
        if b["jenis"] == "teks":
            isi.append(p(b["isi"], dasar))
        elif b["jenis"] == "kv":
            t = Table([[p(a, tebal), p(v, dasar)] for a, v in b["baris"]],
                      colWidths=[lebar * 0.3, lebar * 0.7])
            t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#d1d5db")),
                                   ("TOPPADDING", (0, 0), (-1, -1), 2),
                                   ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
            isi.append(t)
        else:
            kol = b["kolom"]
            if not b["baris"]:
                isi.append(p("Tidak ada data.", dasar))
                continue
            panjang = []
            for i, (nama, tipe) in enumerate(kol):
                u = [len(format_nilai(r[i], tipe)) for r in b["baris"][:100]] or [0]
                panjang.append(min(max(max(u), len(nama) * 0.8, 6), 38))
            lb = [lebar * x / sum(panjang) for x in panjang]
            data = [[p(n, kepala_k if t in RATA_KANAN else kepala) for n, t in kol]]
            for r in b["baris"]:
                data.append([p(format_nilai(v, t), kanan if t in RATA_KANAN else dasar)
                             for v, (_, t) in zip(r, kol)])
            if b.get("total"):
                data.append([p(format_nilai(v, t), tebal_k if t in RATA_KANAN else tebal)
                             for v, (_, t) in zip(b["total"], kol)])
            t = Table(data, colWidths=lb, repeatRows=1)
            st = [("BACKGROUND", (0, 0), (-1, 0), hijau), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                  ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#9ca3af")),
                  ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f4f6")]),
                  ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
            if b.get("total"):
                st.append(("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#dcfce7")))
            t.setStyle(TableStyle(st))
            isi.append(t)

    # Blok tanda tangan (12)
    isi.append(Paragraph(dok.get("judul_ttd", "12. Pengesahan"), bagian_st))
    ttd = dok["ttd"]
    kolom_w = lebar / len(ttd)

    def tgl(d):
        return d.strftime("%d-%m-%Y") if d else ""
    sel = [[p(x["peran"], tengah) for x in ttd],
           [p(("Tanggal: " + tgl(x["tanggal"])) if x["tanggal"] else "", tengah) for x in ttd],
           [""] * len(ttd),
           [p("(" + (x["nama"] or "....................") + ")", tengah) for x in ttd]]
    t = Table(sel, colWidths=[kolom_w] * len(ttd), rowHeights=[14, 14, 48, 16])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#9ca3af")),
                           ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9ca3af")),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    isi.append(KeepTogether([t]))

    cap = f"Dicetak oleh {pembuat or '-'} pada {waktu.strftime('%d-%m-%Y %H:%M')}"

    def kaki(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(15 * mm, 8 * mm, cap)
        canvas.drawRightString(A4[0] - 15 * mm, 8 * mm, f"Halaman {d.page}")
        canvas.restoreState()

    doc.build(isi, onFirstPage=kaki, onLaterPages=kaki)
    return buf.getvalue()


def ke_pdf_kwitansi(k, kop=None, pembuat="", waktu=None):
    """Kwitansi A5 lanskap.

    k = {"judul", "nomor", "baris": [(label, isi)], "jumlah", "terbilang",
         "tempat_tanggal", "ttd": [(peran, nama)], "catatan": str, "meterai": bool}"""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A5, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    kop = kop or KOP_BAWAAN
    hijau = colors.HexColor("#14532d")
    dasar = ParagraphStyle("d", fontName="Helvetica", fontSize=9.5, leading=12.5)
    tebal = ParagraphStyle("t", parent=dasar, fontName="Helvetica-Bold")
    miring = ParagraphStyle("m", parent=dasar, fontName="Helvetica-Oblique")
    tengah = ParagraphStyle("c", parent=dasar, alignment=1)
    kecil = ParagraphStyle("s", parent=dasar, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#4b5563"))
    judul = ParagraphStyle("j", fontName="Helvetica-Bold", fontSize=14, leading=17, alignment=1)
    kop1 = ParagraphStyle("k1", fontName="Helvetica-Bold", fontSize=12, leading=14, alignment=1)
    kop2 = ParagraphStyle("k2", fontName="Helvetica", fontSize=8, leading=10, alignment=1)

    def p(teks, st):
        return Paragraph(escape(str(teks)).replace("\n", "<br/>"), st)

    ukuran = landscape(A5)
    lebar = ukuran[0] - 24 * mm
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=ukuran, leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=8 * mm, bottomMargin=8 * mm, title=k["judul"],
                            author=pembuat or "Aplikasi Keuangan Kegiatan")
    isi = []
    teks_kop = [p(kop["baris"][0], kop1)] + [p(b, kop2) for b in kop["baris"][1:]]
    if kop.get("logo"):
        try:
            logo = Image(kop["logo"], width=14 * mm, height=14 * mm, kind="proportional")
            t = Table([[logo, teks_kop, ""]], colWidths=[18 * mm, lebar - 36 * mm, 18 * mm])
            t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
            isi.append(t)
        except Exception:
            isi.extend(teks_kop)
    else:
        isi.extend(teks_kop)
    garis = Table([[""]], colWidths=[lebar], rowHeights=[2])
    garis.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 1.2, hijau)]))
    isi += [Spacer(1, 2), garis, Spacer(1, 4), p(k["judul"].upper(), judul),
            p(f"Nomor: {k['nomor']}", tengah), Spacer(1, 5)]

    baris = [[p(a, dasar), p(v, dasar)] for a, v in k["baris"]]
    baris.append([p("Uang sejumlah", dasar), p(k["jumlah"], tebal)])
    baris.append([p("Terbilang", dasar), p(k["terbilang"], miring)])
    t = Table(baris, colWidths=[36 * mm, lebar - 36 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#d1d5db"))]))
    isi += [t, Spacer(1, 6), p(k["tempat_tanggal"], ParagraphStyle("r", parent=dasar, alignment=2)),
            Spacer(1, 2)]

    ttd = k["ttd"]
    tengah_k = ParagraphStyle("mt", parent=kecil, alignment=1)
    sel = [[p(peran, tengah) for peran, _ in ttd],
           [p("Meterai Rp10.000", tengah_k) if (k.get("meterai") and i == 0) else ""
            for i in range(len(ttd))],
           [p("(" + (nama or "...................") + ")", tengah) for _, nama in ttd]]
    lt = Table(sel, colWidths=[lebar / len(ttd)] * len(ttd), rowHeights=[None, 17 * mm, None])
    gaya = [("VALIGN", (0, 0), (-1, 0), "TOP"), ("VALIGN", (0, 1), (-1, 1), "MIDDLE"),
            ("VALIGN", (0, 2), (-1, 2), "TOP")]
    if k.get("meterai"):
        gaya.append(("BOX", (0, 1), (0, 1), 0.4, colors.HexColor("#9ca3af")))
    lt.setStyle(TableStyle(gaya))
    isi.append(lt)
    if k.get("catatan"):
        isi += [Spacer(1, 3), p(k["catatan"], kecil)]
    doc.build(isi)
    return buf.getvalue()


# ----------------------------------------------------------------- Excel dokumen

def _format_excel(nilai, tipe):
    if nilai is None or nilai == "":
        return "" if tipe == "tgl" else "—"
    if tipe == "tgl":
        if isinstance(nilai, (date, datetime)):
            return nilai.strftime("%d-%m-%Y")
        return str(nilai)
    if tipe == "rp":
        return rupiah(nilai)
    if tipe == "persen":
        return f"{nilai}%"
    if tipe == "angka":
        return f"{int(nilai):,}".replace(",", ".")
    return str(nilai)


def ke_excel_dokumen(dok, kop=None, pembuat="", waktu=None):
    """Berkas Excel dari struktur dokumen bertahap (bagian kv/teks/tabel + ttd)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    kop = kop or KOP_BAWAAN
    waktu = waktu or datetime.now()
    wb = Workbook()
    ws = wb.active
    ws.title = dok["judul"][:31].replace("/", "-")

    hijau = PatternFill("solid", fgColor="14532D")
    putih = Font(bold=True, color="FFFFFF")
    tebal = Font(bold=True)
    tengah = Alignment(horizontal="center", vertical="center", wrap_text=True)
    kiri = Alignment(horizontal="left", vertical="top", wrap_text=True)
    kanan = Alignment(horizontal="right", vertical="top", wrap_text=True)

    baris_ke = 1

    def tulis(teks, tebal_font=False, ukuran=11, align="center"):
        nonlocal baris_ke
        c = ws.cell(row=baris_ke, column=1, value=teks)
        c.font = Font(bold=tebal_font, size=ukuran)
        c.alignment = Alignment(horizontal=align, vertical="center")
        baris_ke += 1

    tulis(kop["baris"][0], True, 14)
    for b in kop["baris"][1:]:
        tulis(b, False, 10)
    baris_ke += 1
    tulis(dok["judul"].upper(), True, 12)
    if dok.get("subjudul"):
        tulis(dok["subjudul"], False, 10)
    if dok.get("peringatan"):
        tulis(dok["peringatan"], False, 10, align="left")
    baris_ke += 1

    for bagian in dok.get("bagian", []):
        tulis(bagian["judul"], True, 11, align="left")
        jenis = bagian.get("jenis", "tabel")
        if jenis == "teks":
            tulis(bagian.get("isi", ""), False, 10, align="left")
            baris_ke += 1
            continue
        if jenis == "kv":
            for label, nilai in bagian.get("baris", []):
                c = ws.cell(row=baris_ke, column=1, value=label)
                c.font = tebal
                c.alignment = kiri
                c2 = ws.cell(row=baris_ke, column=2, value=str(nilai))
                c2.alignment = kiri
                baris_ke += 1
            baris_ke += 1
            continue
        # tabel
        kolom = bagian.get("kolom", [])
        for j, (nama, tipe) in enumerate(kolom, 1):
            c = ws.cell(row=baris_ke, column=j, value=nama)
            c.font = putih
            c.fill = hijau
            c.alignment = tengah
        baris_ke += 1
        for r in bagian.get("baris", []):
            for j, (v, (_, tipe)) in enumerate(zip(r, kolom), 1):
                c = ws.cell(row=baris_ke, column=j, value=_format_excel(v, tipe))
                c.alignment = kanan if tipe in RATA_KANAN else kiri
            baris_ke += 1
        if bagian.get("total"):
            for j, (v, (_, tipe)) in enumerate(zip(bagian["total"], kolom), 1):
                c = ws.cell(row=baris_ke, column=j, value=_format_excel(v, tipe))
                c.font = tebal
                c.alignment = kanan if tipe in RATA_KANAN else kiri
            baris_ke += 1
        baris_ke += 1

    # Tanda tangan
    tulis(dok.get("judul_ttd", "Pengesahan"), True, 11, align="left")
    ttd = dok.get("ttd", [])
    if ttd:
        for j, x in enumerate(ttd, 1):
            c = ws.cell(row=baris_ke, column=j, value=x["peran"])
            c.font = tebal
            c.alignment = tengah
        baris_ke += 1
        for j, x in enumerate(ttd, 1):
            c = ws.cell(row=baris_ke, column=j,
                        value=f"Tanggal: {x['tanggal'].strftime('%d-%m-%Y')}" if x.get("tanggal") else "")
            c.alignment = tengah
        baris_ke += 1
        baris_ke += 1  # spasi untuk ttd tangan
        for j, x in enumerate(ttd, 1):
            c = ws.cell(row=baris_ke, column=j, value=f"({x.get('nama') or ''})")
            c.alignment = tengah
        baris_ke += 2

    catat = f"Dicetak oleh {pembuat or '-'} pada {waktu.strftime('%d-%m-%Y %H:%M')}"
    tulis(catat, False, 9, align="left")

    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            try:
                if cell.value:
                    max_len = max(max_len, len(str(cell.value)))
            except Exception:
                pass
        ws.column_dimensions[col_letter].width = min(max(max_len + 2, 8), 60)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
