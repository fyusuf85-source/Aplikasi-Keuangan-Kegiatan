"""Isi dokumen LPJ: 12 bagian sesuai spesifikasi, dibangun otomatis dari data transaksi."""
from django.utils import timezone

from .ekspor import RATA_KANAN, format_nilai
from .keuangan import dana_cair, rab_berlaku, realisasi_kegiatan, ringkas_sumber
from .models import Dokumen, LPJ, Penerimaan, Pengeluaran


def _tgl(dt):
    return timezone.localtime(dt).date() if dt else None


def dokumen_lpj(k, lpj):
    """Struktur dokumen:
    {"judul", "subjudul", "peringatan", "bagian": [kv|teks|tabel], "ttd": [..]}"""
    rab = rab_berlaku(k)
    rekap, tot = realisasi_kegiatan(k)
    ks_list = list(k.sumber_dana_list.select_related("sumber_dana"))
    ringkas = {ks.pk: ringkas_sumber(ks) for ks in ks_list}
    pen = list(Penerimaan.objects.filter(
        kegiatan=k, status=Penerimaan.Status.TERVERIFIKASI).select_related(
        "sumber__sumber_dana", "kas").order_by("tanggal", "id"))
    peng = list(Pengeluaran.objects.filter(
        kegiatan=k, status=Pengeluaran.Status.TERVERIFIKASI).select_related(
        "kategori", "kas").order_by("tanggal", "id"))
    jml_berkas = {}
    for jenis, oid in Dokumen.objects.filter(
            kegiatan=k, objek_jenis__in=("penerimaan", "pengeluaran")).values_list(
            "objek_jenis", "objek_id"):
        jml_berkas[(jenis, oid)] = jml_berkas.get((jenis, oid), 0) + 1

    bagian = []
    bagian.append({"jenis": "kv", "judul": "1. Identitas Kegiatan", "baris": [
        ("Kode kegiatan", k.kode), ("Nama kegiatan", k.nama),
        ("Jenis kegiatan", k.jenis.nama if k.jenis_id else "-"),
        ("Tahun anggaran", str(k.tahun_anggaran)),
        ("Pelaksanaan", f"{k.tanggal_mulai:%d-%m-%Y} s.d. {k.tanggal_selesai:%d-%m-%Y}"),
        ("Lokasi", k.lokasi or "-"), ("Ketua panitia", k.ketua.nama_tampil),
        ("Penanggung jawab", k.penanggung_jawab or "-")]})
    bagian.append({"jenis": "teks", "judul": "2. Ringkasan Pelaksanaan Kegiatan",
                   "isi": lpj.ringkasan_pelaksanaan.strip() or "(belum diisi)"})

    items = []
    if rab:
        for it in rab.items.select_related("kategori"):
            from decimal import Decimal
            vol = f"{Decimal(it.volume).normalize():f}".replace(".", ",")
            items.append([it.kategori.nama, it.uraian, vol, it.satuan, it.harga_satuan, it.jumlah])
    bagian.append({"jenis": "tabel", "judul": f"3. RAB yang Disetujui" + (f" (versi {rab.versi})" if rab else ""),
                   "kolom": [("Kategori", "teks"), ("Uraian", "teks"), ("Volume", "teks"),
                             ("Satuan", "teks"), ("Harga satuan", "rp"), ("Jumlah", "rp")],
                   "baris": items,
                   "total": ["TOTAL", "", "", "", None, rab.total] if rab else None})

    per_sumber = [[ks.sumber_dana.nama, ringkas[ks.pk]["diterima"]] for ks in ks_list]
    bagian.append({"jenis": "tabel", "judul": "4. Total Penerimaan Berdasarkan Sumber Dana",
                   "kolom": [("Sumber dana", "teks"), ("Diterima (terverifikasi)", "rp")],
                   "baris": per_sumber,
                   "total": ["TOTAL", sum(r[1] for r in per_sumber)] if per_sumber else None})

    total_peng = sum(x.nominal for x in peng)
    bagian.append({"jenis": "kv", "judul": "5. Total Pengeluaran",
                   "baris": [("Total dana dicairkan", format_nilai(dana_cair(k)["cair"], "rp")),
                             ("Total pengeluaran terverifikasi", format_nilai(total_peng, "rp")),
                             ("Dana cair belum terpakai (di bendahara kegiatan)",
                              format_nilai(dana_cair(k)["cair"] - dana_cair(k)["dipakai"], "rp")),
                             ("Jumlah transaksi", str(len(peng)))]})

    rinci = []
    for kat in sorted({x.kategori for x in peng}, key=lambda c: c.nama):
        sub = [x for x in peng if x.kategori_id == kat.pk]
        for x in sub:
            rinci.append([kat.nama, x.tanggal, x.nomor_bukti, x.uraian, x.penerima, x.nominal])
    bagian.append({"jenis": "tabel", "judul": "6. Rincian Pengeluaran Berdasarkan Kategori",
                   "kolom": [("Kategori", "teks"), ("Tanggal", "tgl"), ("Nomor bukti", "teks"),
                             ("Uraian", "teks"), ("Dibayarkan kepada", "teks"), ("Nominal", "rp")],
                   "baris": rinci,
                   "total": ["TOTAL", None, "", "", "", total_peng] if rinci else None})

    bagian.append({"jenis": "tabel", "judul": "7. Perbandingan RAB dan Realisasi",
                   "kolom": [("Kategori", "teks"), ("Anggaran RAB", "rp"), ("Realisasi", "rp"),
                             ("Sisa anggaran", "rp"), ("Serapan", "persen")],
                   "baris": [[b["kategori"].nama, b["anggaran"], b["realisasi"], b["sisa"], b["persen"]]
                             for b in rekap],
                   "total": ["TOTAL", tot["anggaran"], tot["realisasi"], tot["sisa"], tot["persen"]]
                   if rekap else None})

    total_terima = sum(r["diterima"] for r in ringkas.values())
    sisa_dana = total_terima - total_peng
    bagian.append({"jenis": "kv", "judul": "8. Sisa Dana",
                   "baris": [("Total penerimaan", format_nilai(total_terima, "rp")),
                             ("Total pengeluaran", format_nilai(total_peng, "rp")),
                             ("Sisa dana", format_nilai(sisa_dana, "rp"))]})

    sis = []
    for ks in ks_list:
        r = ringkas[ks.pk]
        sis.append([ks.sumber_dana.nama, r["diterima"], r["terpakai"], r["diterima"] - r["terpakai"]])
    bagian.append({"jenis": "tabel", "judul": "9. Saldo Masing-masing Sumber Dana",
                   "kolom": [("Sumber dana", "teks"), ("Diterima", "rp"), ("Terpakai", "rp"),
                             ("Sisa dana", "rp")],
                   "baris": sis,
                   "total": ["TOTAL", sum(r[1] for r in sis), sum(r[2] for r in sis),
                             sum(r[3] for r in sis)] if sis else None})

    tindak = [[s.sumber.sumber_dana.nama, s.get_tindak_lanjut_display(), s.kas.nama,
               s.kegiatan_tujuan.kode if s.kegiatan_tujuan_id else "", s.keterangan, s.nominal]
              for s in lpj.sisa_list.select_related("sumber__sumber_dana", "kas", "kegiatan_tujuan")]
    bagian.append({"jenis": "tabel", "judul": "Tindak Lanjut Sisa Dana",
                   "kolom": [("Sumber dana", "teks"), ("Tindak lanjut", "teks"),
                             ("Kas/rekening", "teks"), ("Kegiatan tujuan", "teks"),
                             ("Keterangan", "teks"), ("Nominal", "rp")],
                   "baris": tindak,
                   "total": ["TOTAL", "", "", "", "", sum(r[5] for r in tindak)] if tindak else None})

    bukti = [[p.nomor_bukti, p.tanggal, "Penerimaan", p.uraian, p.nominal,
              jml_berkas.get(("penerimaan", p.pk), 0)] for p in pen]
    bukti += [[x.nomor_bukti, x.tanggal, "Pengeluaran", x.uraian, x.nominal,
               jml_berkas.get(("pengeluaran", x.pk), 0)] for x in peng]
    bukti.sort(key=lambda r: (r[1], r[0]))
    bagian.append({"jenis": "tabel", "judul": "10. Daftar Bukti Transaksi",
                   "kolom": [("Nomor bukti", "teks"), ("Tanggal", "tgl"), ("Jenis", "teks"),
                             ("Uraian", "teks"), ("Nominal", "rp"), ("Jumlah lampiran", "angka")],
                   "baris": bukti, "total": None})

    lamp = [[d.get_jenis_display(), d.nomor_terkait or "-", d.nama_asli, d.dibuat.date()]
            for d in Dokumen.objects.filter(kegiatan=k, jenis=Dokumen.Jenis.PENDUKUNG)]
    bagian.append({"jenis": "tabel", "judul": "11. Lampiran Dokumen Pendukung",
                   "kolom": [("Jenis", "teks"), ("Keterangan", "teks"), ("Nama berkas", "teks"),
                             ("Diunggah", "tgl")],
                   "baris": lamp, "total": None})

    ttd = [
        {"peran": "Ketua Panitia", "nama": k.ketua.nama_tampil,
         "tanggal": _tgl(lpj.diajukan_pada)},
        {"peran": "Bagian Keuangan",
         "nama": lpj.diperiksa_oleh.nama_tampil if lpj.diperiksa_oleh_id else "",
         "tanggal": _tgl(lpj.diperiksa_pada)},
        {"peran": "Pimpinan",
         "nama": lpj.disahkan_oleh.nama_tampil if lpj.disahkan_oleh_id else "",
         "tanggal": _tgl(lpj.disahkan_pada)},
    ]
    peringatan = ""
    if lpj.status != LPJ.Status.DISAHKAN:
        peringatan = f"DRAFT - belum disahkan (status: {lpj.get_status_display()})"
    return {"judul": "Laporan Pertanggungjawaban Keuangan", "subjudul": f"{k.kode} - {k.nama}",
            "peringatan": peringatan, "bagian": bagian, "ttd": ttd}


def siapkan_tampilan(dok):
    """Memformat nilai tabel untuk ditampilkan di HTML."""
    hasil = []
    for b in dok["bagian"]:
        b = dict(b)
        if b["jenis"] == "tabel":
            kol = b["kolom"]

            def rapi(r, kol=kol):
                return [{"teks": format_nilai(v, t), "kanan": t in RATA_KANAN}
                        for v, (_, t) in zip(r, kol)]
            b["tampil"] = [rapi(r) for r in b["baris"]]
            b["tampil_total"] = rapi(b["total"]) if b.get("total") else None
        hasil.append(b)
    return hasil
