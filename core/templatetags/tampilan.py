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
