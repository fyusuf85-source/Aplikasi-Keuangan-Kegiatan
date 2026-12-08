from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .alur import AlurError
from .audit import catat
from .ekspor import ke_pdf_dokumen, ke_excel_dokumen
from .laporan import ambil_kop
from .models import Kegiatan, TutupBuku
from .permissions import izin_request, izin_required
from .tutup_buku import (
    buka_kembali, daftar_tahun, dokumen_rekap, periksa_penutupan, rekap_tahun, status_tahun, tutup_buku,
)

IZIN_LIHAT = ("lihat_tutup_buku", "tutup_buku")


def _tahun_valid(tahun):
    if tahun not in daftar_tahun():
        raise Http404
    return tahun


@izin_required(*IZIN_LIHAT)
def tutup_buku_list(request):
    ditutup = {t.tahun: t for t in TutupBuku.objects.all()}
    baris = []
    for th in daftar_tahun():
        tb = ditutup.get(th)
        baris.append({
            "tahun": th, "tb": tb, "tutup": bool(tb and tb.aktif),
            "jumlah": Kegiatan.objects.filter(tahun_anggaran=th).count(),
        })
    return render(request, "core/tutup_buku_list.html", {"baris": baris})


@izin_required(*IZIN_LIHAT)
def tutup_buku_detail(request, tahun):
    _tahun_valid(tahun)
    tb = status_tahun(tahun)
    ditutup = bool(tb and tb.aktif)
    baris, tot = rekap_tahun(tahun)
    return render(request, "core/tutup_buku_detail.html", {
        "tahun": tahun, "tb": tb, "ditutup": ditutup, "baris": baris, "tot": tot,
        "cek": None if ditutup else periksa_penutupan(tahun),
        "bisa_tutup": "tutup_buku" in izin_request(request),
    })


@izin_required("tutup_buku")
@require_POST
def tutup_buku_tutup(request, tahun):
    _tahun_valid(tahun)
    try:
        tutup_buku(tahun, request.user, request.POST.get("catatan", ""), request)
    except AlurError as e:
        messages.error(request, str(e))
    else:
        messages.success(request, f"Buku tahun anggaran {tahun} ditutup. Seluruh kegiatan pada tahun itu kini terkunci.")
    return redirect("tutup_buku_detail", tahun=tahun)


@izin_required("tutup_buku")
@require_POST
def tutup_buku_buka(request, tahun):
    _tahun_valid(tahun)
    try:
        buka_kembali(tahun, request.user, request.POST.get("alasan", ""), request)
    except AlurError as e:
        messages.error(request, str(e))
    else:
        messages.warning(request, f"Buku tahun anggaran {tahun} dibuka kembali. Jangan lupa menutup lagi setelah koreksi selesai.")
    return redirect("tutup_buku_detail", tahun=tahun)


@izin_required(*IZIN_LIHAT)
def tutup_buku_pdf(request, tahun):
    _tahun_valid(tahun)
    waktu = timezone.localtime().replace(tzinfo=None)
    isi = ke_pdf_dokumen(dokumen_rekap(tahun), ambil_kop(), request.user.nama_tampil, waktu)
    catat(request, "unduh_rekap_tahunan", "TutupBuku", tahun, None, None, keterangan=f"Rekap {tahun}")
    resp = HttpResponse(isi, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="Rekap-Keuangan-{tahun}.pdf"'
    return resp


@izin_required(*IZIN_LIHAT)
def tutup_buku_xlsx(request, tahun):
    _tahun_valid(tahun)
    waktu = timezone.localtime().replace(tzinfo=None)
    dok = dokumen_rekap(tahun)
    isi = ke_excel_dokumen(dok, ambil_kop(), request.user.nama_tampil, waktu)
    catat(request, "unduh_rekap_tahunan_xlsx", "TutupBuku", tahun, None, None,
          keterangan=f"Rekap {tahun} (XLSX)")
    resp = HttpResponse(
        isi,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = f'attachment; filename="Rekap-Keuangan-{tahun}.xlsx"'
    return resp
