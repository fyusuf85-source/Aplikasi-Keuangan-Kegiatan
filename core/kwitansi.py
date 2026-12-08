"""Penyusunan data kwitansi dan laporan uang muka (PDF)."""
from django.utils import timezone

from .alur_dana import rp
from .terbilang import terbilang_rupiah

BATAS_METERAI = 5_000_000  # dokumen bernilai di atas Rp5 juta dikenai meterai


def _tgl(d):
    return f"{d:%d-%m-%Y}" if d else "-"


def _nama(u):
    return u.nama_tampil if u else ""


def _bendahara(k):
    a = k.panitia.filter(bendahara=True).select_related("pengguna").first()
    return _nama(a.pengguna) if a else ""


def _umum(k, judul, nomor, baris, nominal, ttd, tanggal, catatan=""):
    return {
        "judul": judul, "nomor": nomor, "baris": baris, "jumlah": rp(nominal),
        "terbilang": terbilang_rupiah(nominal), "tempat_tanggal": f"Tanggal {_tgl(tanggal)}",
        "ttd": ttd, "meterai": nominal > BATAS_METERAI,
        "catatan": (catatan + " " if catatan else "")
        + ("Tempelkan meterai Rp10.000 pada kolom yang tersedia (nilai di atas Rp5.000.000)."
           if nominal > BATAS_METERAI else ""),
    }


def kwitansi_uang_muka(um):
    k = um.kegiatan
    tanggal = um.tanggal_serah or timezone.localdate()
    batas = f" Wajib dipertanggungjawabkan paling lambat {_tgl(um.batas_lapor)}." if um.batas_lapor else ""
    baris = [
        ("Telah terima dari", f"Bendahara Kegiatan {_bendahara(k) or '-'}"),
        ("Kegiatan", f"{k.kode} · {k.nama}"),
        ("Untuk keperluan", f"Uang muka: {um.keperluan}.{batas}"),
    ]
    if um.penerima_keterangan:
        baris.insert(1, ("Seksi/jabatan penerima", um.penerima_keterangan))
    return _umum(k, "Kwitansi Penerimaan Uang Muka", um.nomor, baris, um.nominal,
                 [("Yang menerima", um.penerima_nama), ("Bendahara Kegiatan", _bendahara(k)),
                  ("Mengetahui, Ketua Panitia", _nama(k.ketua))], tanggal,
                 "Uang muka bukan biaya; biaya dicatat setelah dipertanggungjawabkan dengan nota.")


def kwitansi_pengeluaran(p):
    k = p.kegiatan
    return _umum(k, "Kwitansi Pengeluaran Uang", p.nomor_bukti, [
        ("Telah dibayarkan kepada", p.penerima),
        ("Kegiatan", f"{k.kode} · {k.nama}"),
        ("Untuk pembayaran", f"{p.uraian} (kategori {p.kategori.nama})"),
        ("Dibayar dari", f"{p.kas.nama} ({p.get_metode_display()})"
         + (f"; uang muka {p.uang_muka.nomor}" if p.uang_muka_id else "")),
    ], p.nominal, [("Yang menerima", p.penerima), ("Bendahara Kegiatan", _nama(p.dibuat_oleh)),
                   ("Mengetahui, Ketua Panitia", _nama(p.disetujui_oleh or p.diverifikasi_oleh or k.ketua))],
        p.tanggal)


def kwitansi_pencairan(c):
    k = c.kegiatan
    return _umum(k, "Tanda Terima Pencairan Dana", c.nomor, [
        ("Telah terima dari", f"Bendahara Pesantren (Bagian Keuangan) {_nama(c.dicairkan_oleh)}"),
        ("Kegiatan", f"{k.kode} · {k.nama}"),
        ("Pencairan", f"Tahap ke-{c.tahap} · {c.keperluan}"),
        ("Dicairkan dari", c.kas.nama if c.kas_id else "-"),
    ], c.nominal, [("Yang menerima, Bendahara Kegiatan", _nama(c.dibuat_oleh)),
                   ("Yang menyerahkan, Bagian Keuangan", _nama(c.dicairkan_oleh)),
                   ("Mengetahui, Ketua Panitia", _nama(c.disetujui_oleh or k.ketua))],
        c.tanggal_cair or timezone.localdate())


def dokumen_laporan_uang_muka(um):
    """Struktur dokumen (dipakai ke_pdf_dokumen) untuk laporan pertanggungjawaban uang muka."""
    from .ekspor import format_nilai
    k = um.kegiatan
    peng = list(um.pengeluaran_list.filter(status="terverifikasi").select_related("kategori"))
    total = sum(x.nominal for x in peng)
    selisih = um.nominal - total
    if selisih > 0:
        hasil = f"Sisa uang muka {rp(selisih)} dikembalikan kepada Bendahara Kegiatan."
    elif selisih < 0:
        hasil = f"Kekurangan {rp(-selisih)} dibayarkan kepada penerima."
    else:
        hasil = "Uang muka terpakai seluruhnya (tidak ada sisa/kekurangan)."
    bagian = [
        {"jenis": "kv", "judul": "1. Uang Muka", "baris": [
            ("Nomor", um.nomor), ("Kegiatan", f"{k.kode} · {k.nama}"),
            ("Penerima", um.penerima_nama + (f" ({um.penerima_keterangan})" if um.penerima_keterangan else "")),
            ("Keperluan", um.keperluan), ("Nominal uang muka", format_nilai(um.nominal, "rp")),
            ("Tanggal diserahkan", _tgl(um.tanggal_serah)), ("Batas pelaporan", _tgl(um.batas_lapor))]},
        {"jenis": "tabel", "judul": "2. Rincian Belanja dengan Bukti",
         "kolom": [("Tanggal", "tgl"), ("Nomor bukti", "teks"), ("Uraian", "teks"),
                   ("Dibayar kepada", "teks"), ("Kategori", "teks"), ("Jumlah", "rp")],
         "baris": [[x.tanggal, x.nomor_bukti, x.uraian, x.penerima, x.kategori.nama, x.nominal] for x in peng],
         "total": ["", "", "", "", "TOTAL", total]},
        {"jenis": "kv", "judul": "3. Penyelesaian", "baris": [
            ("Uang muka diterima", format_nilai(um.nominal, "rp")),
            ("Total belanja terbukti", format_nilai(total, "rp")),
            ("Selisih", format_nilai(selisih, "rp")), ("Penyelesaian", hasil),
            ("Catatan", um.catatan_laporan or "-")]},
    ]
    return {
        "judul": "Laporan Pertanggungjawaban Uang Muka", "subjudul": f"{um.nomor} - {k.kode} {k.nama}",
        "peringatan": "" if um.status == "selesai" else "DRAFT - belum disetujui Ketua Panitia.",
        "bagian": bagian,
        "judul_ttd": "4. Pengesahan",
        "ttd": [{"peran": "Penerima Uang Muka", "nama": um.penerima_nama, "tanggal": um.tanggal_penyelesaian},
                {"peran": "Bendahara Kegiatan", "nama": _nama(um.dibuat_oleh), "tanggal": um.dilaporkan_pada},
                {"peran": "Ketua Panitia", "nama": _nama(um.selesai_oleh) if um.selesai_oleh_id else "",
                 "tanggal": um.selesai_pada}],
    }
