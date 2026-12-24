from django import template

register = template.Library()


@register.filter
def rupiah(nilai):
    try:
        return "Rp" + f"{int(nilai):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "-"


@register.filter
def ambil(obj, nama):
    """Ambil nilai atribut (atau hasil method) dari sebuah objek, untuk tabel."""
    nilai = getattr(obj, nama, "")
    if callable(nilai):
        nilai = nilai()
    if nilai is None or nilai == "":
        return "—"
    return nilai


WARNA_STATUS = {
    "draft": "secondary", "diajukan": "info", "dalam_pemeriksaan": "primary",
    "menunggu_persetujuan": "warning", "disetujui": "success", "ditolak": "danger",
    "direvisi": "warning", "digantikan": "secondary",
    "aktif": "success", "menunggu_lpj": "warning", "lpj_diperiksa": "primary",
    "selesai": "dark", "diserahkan": "info", "dilaporkan": "primary",
    "menunggu_verifikasi": "warning", "terverifikasi": "success",
    "dikembalikan": "warning", "dibatalkan": "danger", "diperiksa": "primary", "disahkan": "success", "dicairkan": "success",
}


@register.filter
def warna(status):
    return WARNA_STATUS.get(str(status), "secondary")


@register.filter
def nama_halaman(nama):
    kelompok = {
        "dashboard": "Beranda", "pusat_tugas": "Pusat Tugas", "pencarian": "Pencarian",
        "kegiatan": "Kegiatan", "rab": "RAB", "pendanaan": "Sumber Dana",
        "penerimaan": "Penerimaan", "pengeluaran": "Pengeluaran",
        "pencairan": "Pencairan Dana", "uang_muka": "Uang Muka",
        "kontrol_kegiatan": "Kontrol Anggaran", "lpj": "LPJ",
        "laporan": "Laporan", "kas": "Kas & Mutasi", "arsip": "Arsip Dokumen",
        "notifikasi": "Notifikasi", "tutup_buku": "Tutup Buku", "master": "Data Master",
        "template": "Template RAB", "pengguna": "Pengguna", "hak_akses": "Hak Akses",
        "audit_list": "Log Aktivitas", "panduan": "Panduan", "ganti_sandi": "Ganti Kata Sandi",
    }
    nama = str(nama or "")
    for awalan in sorted(kelompok, key=len, reverse=True):
        if nama == awalan or nama.startswith(awalan + "_"):
            return kelompok[awalan]
    return nama.replace("_", " ").title() or "Halaman kerja"
