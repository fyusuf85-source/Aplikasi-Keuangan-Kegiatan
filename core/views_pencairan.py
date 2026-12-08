"""Halaman pencairan dana bertahap."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .alur import AlurError, boleh_akses
from .alur_pencairan import (
    ATURAN, adalah_bendahara, aksi_tersedia, buat_pencairan, jalankan_aksi_pencairan,
    masalah_pengajuan, total_aktif,
)
from .audit import catat, snapshot
from .forms_kegiatan import PencairanForm
from .keuangan import dana_cair, rab_berlaku, saldo_kas
from .models import KasRekening, Pencairan, RiwayatPersetujuan
from .permissions import izin_request
from .views_dana import _kegiatan, _tanggal


def _pencairan(request, pk):
    c = get_object_or_404(Pencairan.objects.select_related(
        "kegiatan", "kegiatan__ketua", "dibuat_oleh", "diajukan_oleh", "disetujui_oleh",
        "dicairkan_oleh", "kas"), pk=pk)
    if not boleh_akses(request.user, c.kegiatan):
        raise Http404
    return c


@login_required
def pencairan_list(request, pk):
    k = _kegiatan(request, pk)
    izin = izin_request(request)
    rab = rab_berlaku(k)
    return render(request, "core/pencairan_list.html", {
        "k": k, "daftar": k.pencairan_list.select_related("dibuat_oleh"),
        "dc": dana_cair(k), "rab": rab,
        "sisa_boleh": max((rab.total if rab else 0) - total_aktif(k), 0),
        "bisa_buat": ("ajukan_pencairan" in izin and adalah_bendahara(request.user, k)
                      and not k.terkunci),
        "ada_bendahara": k.panitia.filter(bendahara=True).exists(),
    })


@login_required
def pencairan_form(request, pk=None, kegiatan_pk=None):
    if pk:
        c = _pencairan(request, pk)
        k = c.kegiatan
    else:
        c, k = None, _kegiatan(request, kegiatan_pk)
    izin = izin_request(request)
    if "ajukan_pencairan" not in izin or not adalah_bendahara(request.user, k):
        messages.error(request, "Hanya Bendahara Kegiatan yang dapat membuat/mengubah permintaan pencairan.")
        return redirect("pencairan_list", pk=k.pk)
    if k.terkunci:
        messages.error(request, "Kegiatan sudah selesai dan terkunci.")
        return redirect("pencairan_list", pk=k.pk)
    if c is not None and not c.bisa_diedit:
        messages.error(request, "Permintaan yang sudah diajukan tidak dapat diubah.")
        return redirect("pencairan_detail", pk=c.pk)
    form = PencairanForm(request.POST or None, instance=c)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            if c is None:
                c = buat_pencairan(k, request.user, d["nominal"], d["keperluan"], d["tanggal_dibutuhkan"])
                messages.success(request, f"Permintaan {c.nomor} disimpan sebagai draft.")
            else:
                sebelum = snapshot(c)
                c = form.save()
                catat(request, "ubah", "Pencairan", c.pk, sebelum, snapshot(c), keterangan=c.nomor)
                messages.success(request, "Permintaan diperbarui.")
        except AlurError as e:
            messages.error(request, str(e))
            return redirect("pencairan_list", pk=k.pk)
        return redirect("pencairan_detail", pk=c.pk)
    return render(request, "core/pencairan_form.html", {"k": k, "c": c, "form": form})


@login_required
def pencairan_detail(request, pk):
    c = _pencairan(request, pk)
    k = c.kegiatan
    aksi = aksi_tersedia(c, request.user)
    return render(request, "core/pencairan_detail.html", {
        "c": c, "k": k, "aksi": aksi,
        "masalah": masalah_pengajuan(c) if c.status in ("draft", "dikembalikan", "diajukan", "disetujui") else [],
        "bisa_edit": (c.bisa_diedit and "ajukan_pencairan" in izin_request(request)
                      and adalah_bendahara(request.user, k) and not k.terkunci),
        "perlu_kas": any(a["kode"] == "cairkan" for a in aksi),
        "daftar_kas": [(x, saldo_kas(x)) for x in KasRekening.objects.filter(aktif=True)]
        if any(a["kode"] == "cairkan" for a in aksi) else [],
        "hari_ini": timezone.localdate().isoformat(),
        "riwayat": RiwayatPersetujuan.objects.filter(jenis_objek="pencairan", objek_id=c.pk),
    })


@login_required
@require_POST
def pencairan_aksi(request, pk):
    c = _pencairan(request, pk)
    aksi = request.POST.get("aksi", "")
    kas = KasRekening.objects.filter(pk=request.POST.get("kas") or 0).first()
    try:
        jalankan_aksi_pencairan(
            c.pk, aksi, request.user, request.POST.get("alasan", ""), request, kas=kas,
            tanggal_cair=_tanggal(request.POST.get("tanggal_cair")),
            catatan=request.POST.get("catatan_cair", ""))
    except AlurError as e:
        messages.error(request, str(e))
        return redirect("pencairan_detail", pk=c.pk)
    messages.success(request, f"Berhasil: {ATURAN[aksi]['label']}.")
    return redirect("pencairan_detail", pk=c.pk)
