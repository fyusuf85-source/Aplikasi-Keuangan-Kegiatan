"""Hak akses (RBAC). Matriks izin disimpan di database sehingga dapat diatur."""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from .models import Peran, PeranIzin

# (kode, keterangan, kelompok)
IZIN = [
    ("kelola_pengguna", "Kelola pengguna & hak akses", "Sistem"),
    ("kelola_master", "Kelola data master", "Sistem"),
    ("lihat_audit", "Lihat log aktivitas", "Sistem"),
    ("kelola_kegiatan", "Buat/ubah kegiatan", "Kegiatan & RAB"),
    ("susun_rab", "Susun & ajukan RAB", "Kegiatan & RAB"),
    ("periksa_rab", "Periksa RAB", "Kegiatan & RAB"),
    ("setujui_rab", "Setujui/tolak RAB", "Kegiatan & RAB"),
    ("catat_penerimaan", "Catat penerimaan", "Transaksi"),
    ("catat_pengeluaran", "Catat pengeluaran & unggah bukti", "Transaksi"),
    ("verifikasi_transaksi", "Verifikasi penerimaan & batalkan transaksi (Bagian Keuangan)", "Transaksi"),
    ("setujui_pengeluaran", "Setujui pengeluaran, uang muka & laporannya (Ketua Panitia)", "Transaksi"),
    ("kelola_uang_muka", "Kelola uang muka (Bendahara Kegiatan)", "Pencairan Dana"),
    ("usul_alokasi", "Usul perubahan alokasi dana", "Alokasi"),
    ("periksa_alokasi", "Periksa perubahan alokasi/kelebihan anggaran", "Alokasi"),
    ("setujui_alokasi", "Setujui perubahan alokasi/kelebihan anggaran", "Alokasi"),
    ("ajukan_pencairan", "Ajukan pencairan dana (Bendahara Kegiatan)", "Pencairan Dana"),
    ("setujui_pencairan", "Setujui pencairan dana (Ketua Panitia)", "Pencairan Dana"),
    ("cairkan_dana", "Mencairkan dana (Bendahara Pesantren)", "Pencairan Dana"),
    ("kelola_kas", "Kelola kas, rekening & rekonsiliasi", "Kas & Rekening"),
    ("lihat_kas", "Lihat kas & rekening", "Kas & Rekening"),
    ("susun_lpj", "Susun & ajukan LPJ", "LPJ"),
    ("periksa_lpj", "Periksa LPJ", "LPJ"),
    ("sahkan_lpj", "Sahkan LPJ", "LPJ"),
    ("lihat_laporan", "Lihat laporan & dashboard keuangan", "Laporan"),
    ("lihat_tutup_buku", "Lihat tutup buku tahun anggaran", "Tutup Buku"),
    ("tutup_buku", "Tutup & buka kembali buku tahun anggaran (Pimpinan)", "Tutup Buku"),
]

# Izin yang selalu dimiliki Administrator agar tidak terkunci dari aplikasi.
TERKUNCI_ADMIN = {"kelola_pengguna", "kelola_master"}

# Pengaturan awal (sesuai blueprint). Dapat diubah di menu Hak Akses.
IZIN_AWAL = {
    Peran.ADMIN: ["kelola_pengguna", "kelola_master", "kelola_kegiatan",
                  "lihat_laporan", "lihat_audit"],
    Peran.PANITIA: ["kelola_kegiatan", "susun_rab", "catat_penerimaan",
                    "catat_pengeluaran", "usul_alokasi", "susun_lpj",
                    "ajukan_pencairan", "setujui_pencairan", "setujui_pengeluaran",
                    "kelola_uang_muka", "lihat_laporan"],
    Peran.KEUANGAN: ["periksa_rab", "verifikasi_transaksi", "periksa_alokasi",
                     "kelola_kas", "lihat_kas", "periksa_lpj", "cairkan_dana",
                     "lihat_laporan", "lihat_audit"],
    Peran.PIMPINAN: ["setujui_rab", "setujui_alokasi", "sahkan_lpj", "lihat_kas",
                     "lihat_laporan", "lihat_audit"],
}


# Izin yang ditambahkan setelah Tahap 1; siapkan_data memasangnya pada database lama.
IZIN_TAMBAHAN = {
    Peran.PANITIA: ["ajukan_pencairan", "setujui_pencairan", "setujui_pengeluaran",
                    "kelola_uang_muka"],
    Peran.KEUANGAN: ["cairkan_dana", "lihat_tutup_buku"],
    Peran.PIMPINAN: ["tutup_buku"],
}


def izin_user(pengguna):
    """Himpunan izin seorang pengguna berdasarkan perannya."""
    if not pengguna.is_authenticated:
        return set()
    hasil = set(
        PeranIzin.objects.filter(peran=pengguna.peran).values_list("izin", flat=True)
    )
    if pengguna.peran == Peran.ADMIN:
        hasil |= TERKUNCI_ADMIN
    return hasil


def penerima_izin(kode):
    """Semua pengguna aktif yang perannya memiliki izin tertentu."""
    from .models import Pengguna
    peran = list(PeranIzin.objects.filter(izin=kode).values_list("peran", flat=True))
    if kode in TERKUNCI_ADMIN:
        peran.append(Peran.ADMIN)
    return Pengguna.objects.filter(is_active=True, peran__in=peran)


def izin_request(request):
    """Himpunan izin pengguna yang sedang login (di-cache per permintaan)."""
    if hasattr(request, "_izin_cache"):
        return request._izin_cache
    request._izin_cache = izin_user(request.user)
    return request._izin_cache


def izin_required(*kode):
    """Batasi view: pengguna harus login dan punya salah satu izin."""

    def dekorator(view):
        @wraps(view)
        def pembungkus(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not any(k in izin_request(request) for k in kode):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return pembungkus

    return dekorator
