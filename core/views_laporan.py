"""Halaman laporan: pilih jenis, atur filter, pratinjau, unduh PDF/Excel."""
from datetime import datetime

from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from .alur import kegiatan_qs
from .audit import catat
from .ekspor import RATA_KANAN, format_nilai, ke_excel, ke_pdf
from .laporan import (
    FilterLaporan, JENIS, ambil_kop, buat_laporan, jenis_tersedia, status_pilihan_untuk,
)
from .models import KategoriBelanja, SumberDana
from .permissions import izin_required

BATAS_PRATINJAU = 500


def _jenis(request, kode):
    if kode not in JENIS:
        raise Http404
    if kode not in jenis_tersedia(request.user):
        raise PermissionDenied
    return JENIS[kode]


@izin_required("lihat_laporan")
def laporan_index(request):
    from .views_fitur import filter_tersimpan
    return render(request, "core/laporan_index.html", {
        "jenis": jenis_tersedia(request.user), "filter_tersimpan": filter_tersimpan(request.user)})


@izin_required("lihat_laporan")
def laporan_tampil(request, kode):
    info = _jenis(request, kode)
    f = FilterLaporan(request.GET)
    lap = buat_laporan(kode, request.user, f)
    semua = kegiatan_qs(request.user)
    kolom = lap["kolom"]

    def rapikan(r):
        return [{"teks": format_nilai(v, t), "kanan": t in RATA_KANAN}
                for v, (_, t) in zip(r, kolom)]
    return render(request, "core/laporan_tampil.html", {
        "kode": kode, "info": info, "lap": lap, "f": f, "ringkas": f.ringkas(),
        "baris": [rapikan(r) for r in lap["baris"][:BATAS_PRATINJAU]],
        "total": rapikan(lap["total"]) if lap.get("total") else None,
        "catatan": lap.get("catatan", []), "terpotong": len(lap["baris"]) > BATAS_PRATINJAU,
        "jumlah": len(lap["baris"]),
        "daftar_kegiatan": semua.order_by("kode"),
        "daftar_tahun": semua.order_by("-tahun_anggaran").values_list(
            "tahun_anggaran", flat=True).distinct(),
        "daftar_sumber": SumberDana.objects.all(),
        "daftar_kategori": KategoriBelanja.objects.all(),
        "daftar_status": status_pilihan_untuk(kode),
        "qs": request.GET.urlencode(),
    })


@izin_required("lihat_laporan")
def laporan_unduh(request, kode):
    _jenis(request, kode)
    fmt = request.GET.get("format", "pdf")
    if fmt not in ("pdf", "xlsx"):
        raise Http404
    f = FilterLaporan(request.GET)
    lap = buat_laporan(kode, request.user, f)
    waktu = timezone.localtime().replace(tzinfo=None)
    pembuat = request.user.nama_tampil
    if fmt == "pdf":
        isi = ke_pdf(lap, f.ringkas(), pembuat, waktu, ambil_kop())
        tipe = "application/pdf"
    else:
        isi = ke_excel(lap, f.ringkas(), pembuat, waktu, ambil_kop())
        tipe = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    catat(request, "unduh_laporan", "Laporan", kode, None, f.kunci(),
          keterangan=f"{lap['judul']} ({fmt.upper()}, {len(lap['baris'])} baris)")
    resp = HttpResponse(isi, content_type=tipe)
    resp["Content-Disposition"] = f'attachment; filename="laporan-{kode}-{waktu:%Y%m%d-%H%M}.{fmt}"'
    return resp
