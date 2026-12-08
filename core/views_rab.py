from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .alur import AlurError, boleh_akses
from .audit import catat
from .berkas import hapus_dokumen, simpan_dokumen
from .ekspor import ke_pdf_dokumen
from .laporan import ambil_kop
from .models import Dokumen, JenisKegiatan, RAB, TemplateRAB
from .permissions import izin_required
from .views_arsip import UnggahForm
from .rab_tools import (
    bandingkan, boleh_hapus_template, dokumen_rab, salin_dari, simpan_sebagai_template,
    terapkan_template,
)
from .views_kegiatan import _rab_atau_404


@login_required
def rab_pdf(request, pk):
    rab = _rab_atau_404(request, pk)
    waktu = timezone.localtime().replace(tzinfo=None)
    isi = ke_pdf_dokumen(dokumen_rab(rab), ambil_kop(), request.user.nama_tampil, waktu)
    catat(request, "unduh_rab", "RAB", rab.pk, None, None, keterangan=rab.nomor)
    resp = HttpResponse(isi, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="{rab.nomor}.pdf"'
    return resp


@login_required
def rab_banding(request, pk):
    baru = _rab_atau_404(request, pk)
    lain = request.GET.get("dengan")
    lama = None
    if lain and lain.isdigit():
        lama = baru.kegiatan.rab_list.filter(pk=int(lain)).exclude(pk=baru.pk).first()
    if lama is None:
        lama = baru.kegiatan.rab_list.filter(versi__lt=baru.versi).order_by("-versi").first()
    if lama is None:
        messages.info(request, "Ini versi pertama, belum ada yang dibandingkan.")
        return redirect("rab_detail", pk=baru.pk)
    return render(request, "core/rab_banding.html", {
        "baru": baru, "lama": lama, "k": baru.kegiatan, "hasil": bandingkan(lama, baru),
        "pilihan": baru.kegiatan.rab_list.exclude(pk=baru.pk).order_by("-versi"),
    })


@izin_required("susun_rab")
@require_POST
def rab_salin(request, pk):
    tujuan = _rab_atau_404(request, pk)
    sumber = get_object_or_404(RAB.objects.select_related("kegiatan"), pk=request.POST.get("sumber") or 0)
    try:
        n = salin_dari(tujuan, sumber, request.user, request)
    except AlurError as e:
        messages.error(request, str(e))
        return redirect("rab_detail", pk=tujuan.pk)
    messages.success(request, f"{n} item disalin dari {sumber.nomor}. Periksa dan sesuaikan volume/harga.")
    return redirect("rab_ubah", pk=tujuan.pk)


def _boleh_ubah_lampiran(rab):
    return rab.bisa_diedit and not rab.kegiatan.terkunci


@izin_required("susun_rab")
@require_POST
def rab_lampiran_unggah(request, pk):
    rab = _rab_atau_404(request, pk)
    if not _boleh_ubah_lampiran(rab):
        messages.error(request, "Lampiran hanya dapat ditambah selama RAB masih draft/direvisi.")
        return redirect("rab_detail", pk=rab.pk)
    form = UnggahForm(request.POST, request.FILES)
    if not form.is_valid():
        for galat in form.errors.get("berkas", []) + form.errors.get("keterangan", []):
            messages.error(request, galat)
        return redirect("rab_detail", pk=rab.pk)
    simpan_dokumen(rab.kegiatan, Dokumen.Jenis.LAMPIRAN_RAB, "rab", rab.pk,
                   form.cleaned_data["keterangan"], request.user, form.siap)
    catat(request, "unggah_lampiran_rab", "RAB", rab.pk, None, None,
          keterangan=f"{rab.nomor}: {len(form.siap)} lampiran")
    messages.success(request, f"{len(form.siap)} lampiran diunggah.")
    return redirect("rab_detail", pk=rab.pk)


@izin_required("susun_rab")
@require_POST
def rab_lampiran_hapus(request, pk):
    d = get_object_or_404(Dokumen.objects.select_related("kegiatan"), pk=pk,
                          jenis=Dokumen.Jenis.LAMPIRAN_RAB)
    if not boleh_akses(request.user, d.kegiatan):
        raise Http404
    rab = get_object_or_404(RAB.objects.select_related("kegiatan"), pk=d.objek_id)
    if not _boleh_ubah_lampiran(rab):
        messages.error(request, "Lampiran tidak dapat dihapus karena RAB sudah diproses.")
        return redirect("rab_detail", pk=rab.pk)
    nama = d.nama_asli
    hapus_dokumen(d)
    catat(request, "hapus_lampiran_rab", "RAB", rab.pk, None, None, keterangan=f"{rab.nomor}: {nama}")
    messages.success(request, "Lampiran dihapus.")
    return redirect("rab_detail", pk=rab.pk)


# ------------------------------------------------------------- Template RAB

@izin_required("susun_rab")
@require_POST
def rab_template_simpan(request, pk):
    rab = _rab_atau_404(request, pk)
    jenis = JenisKegiatan.objects.filter(pk=request.POST.get("jenis") or 0).first()
    try:
        t = simpan_sebagai_template(rab, request.POST.get("nama"), request.POST.get("deskripsi"),
                                    jenis, request.user, request)
    except AlurError as e:
        messages.error(request, str(e))
        return redirect("rab_detail", pk=rab.pk)
    messages.success(request, f"Template \"{t.nama}\" disimpan. Bisa dipakai saat menyusun RAB kegiatan lain.")
    return redirect("template_detail", pk=t.pk)


@izin_required("susun_rab")
@require_POST
def rab_pakai_template(request, pk):
    tujuan = _rab_atau_404(request, pk)
    t = get_object_or_404(TemplateRAB, pk=request.POST.get("template") or 0)
    try:
        n = terapkan_template(tujuan, t, request.user, request)
    except AlurError as e:
        messages.error(request, str(e))
        return redirect("rab_detail", pk=tujuan.pk)
    messages.success(request, f"{n} item dari template \"{t.nama}\" ditambahkan. Sesuaikan volume dan harga.")
    return redirect("rab_ubah", pk=tujuan.pk)


@izin_required("susun_rab")
def template_list(request):
    return render(request, "core/template_list.html", {
        "daftar": TemplateRAB.objects.select_related("jenis", "dibuat_oleh").prefetch_related("items"),
    })


@izin_required("susun_rab")
def template_detail(request, pk):
    t = get_object_or_404(TemplateRAB.objects.select_related("jenis", "dibuat_oleh"), pk=pk)
    return render(request, "core/template_detail.html", {
        "t": t, "items": t.items.select_related("kategori"), "bisa_hapus": boleh_hapus_template(request.user, t),
    })


@izin_required("susun_rab")
@require_POST
def template_hapus(request, pk):
    t = get_object_or_404(TemplateRAB, pk=pk)
    if not boleh_hapus_template(request.user, t):
        messages.error(request, "Hanya pembuat template atau Administrator yang boleh menghapus.")
        return redirect("template_detail", pk=t.pk)
    nama = t.nama
    catat(request, "hapus_template_rab", "TemplateRAB", t.pk, None, None, keterangan=nama)
    t.delete()
    messages.success(request, f"Template \"{nama}\" dihapus. RAB yang sudah dibuat dari template ini tidak terpengaruh.")
    return redirect("template_list")
