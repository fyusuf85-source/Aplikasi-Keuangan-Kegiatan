"""Halaman pengeluaran kegiatan dan rekap anggaran vs realisasi."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .alur import AlurError, boleh_akses
from .alur_pengeluaran import (
    ATURAN, aksi_tersedia, jalankan_aksi_pengeluaran, simpan_alokasi,
)
from .audit import catat, snapshot
from .berkas import hapus_dokumen, simpan_dokumen
from .forms_pengeluaran import PengeluaranForm
from .alur_pencairan import adalah_bendahara
from .keuangan import dana_cair, rab_berlaku, realisasi_kegiatan
from .models import Dokumen, KategoriBelanja, Pengeluaran, RiwayatPersetujuan
from .permissions import izin_request, izin_required
from .views_dana import _halaman, _int, _kegiatan, _tanggal


def _pengeluaran(request, pk):
    p = get_object_or_404(
        Pengeluaran.objects.select_related(
            "kegiatan", "kegiatan__ketua", "kategori", "kas", "dibuat_oleh",
            "diverifikasi_oleh", "disetujui_oleh", "dibatalkan_oleh"), pk=pk)
    if not boleh_akses(request.user, p.kegiatan):
        raise Http404
    return p


@login_required
def pengeluaran_list(request, pk):
    k = _kegiatan(request, pk)
    izin = izin_request(request)
    qs = k.pengeluaran_list.select_related("kategori", "kas")
    f_kat = _int(request.GET.get("kategori"))
    f_status = request.GET.get("status", "")
    dari, sampai = _tanggal(request.GET.get("dari")), _tanggal(request.GET.get("sampai"))
    if f_kat:
        qs = qs.filter(kategori_id=f_kat)
    if f_status in dict(Pengeluaran.Status.choices):
        qs = qs.filter(status=f_status)
    if dari:
        qs = qs.filter(tanggal__gte=dari)
    if sampai:
        qs = qs.filter(tanggal__lte=sampai)
    total = qs.filter(status=Pengeluaran.Status.TERVERIFIKASI).aggregate(s=Sum("nominal"))["s"] or 0
    halaman, qs_str = _halaman(request, qs)
    rekap, tot = realisasi_kegiatan(k)
    return render(request, "core/pengeluaran_list.html", {
        "k": k, "halaman": halaman, "qs": qs_str, "total": total,
        "f_kat": f_kat, "f_status": f_status,
        "f_dari": request.GET.get("dari", ""), "f_sampai": request.GET.get("sampai", ""),
        "daftar_kategori": KategoriBelanja.objects.all(),
        "daftar_status": Pengeluaran.Status.choices,
        "rekap": rekap, "tot": tot, "rab": rab_berlaku(k),
        "bisa_catat": ("catat_pengeluaran" in izin and not k.terkunci
                       and adalah_bendahara(request.user, k)),
        "dc": dana_cair(k),
    })


@izin_required("catat_pengeluaran")
def pengeluaran_form(request, pk=None, kegiatan_pk=None):
    if pk:
        p = _pengeluaran(request, pk)
        k = p.kegiatan
        if not p.bisa_diedit:
            messages.error(request, "Pengeluaran ini sudah diajukan/diverifikasi sehingga tidak dapat diubah.")
            return redirect("pengeluaran_detail", pk=p.pk)
    else:
        p = None
        k = _kegiatan(request, kegiatan_pk)
    if k.terkunci:
        messages.error(request, "Kegiatan sudah selesai dan terkunci.")
        return redirect("kegiatan_detail", pk=k.pk)
    if not adalah_bendahara(request.user, k):
        messages.error(request, "Pengeluaran hanya dapat dicatat oleh Bendahara Kegiatan.")
        return redirect("pengeluaran_list", pk=k.pk)
    if not rab_berlaku(k):
        messages.error(request, "RAB kegiatan belum disetujui Pimpinan. Pengeluaran dapat dicatat setelah RAB disetujui.")
        return redirect("kegiatan_detail", pk=k.pk)
    if not k.sumber_dana_list.exists():
        messages.error(request, "Pasang dulu minimal satu sumber dana pada kegiatan ini.")
        return redirect("pendanaan", pk=k.pk)

    sebelum = snapshot(p) if p else None
    form = PengeluaranForm(request.POST or None, request.FILES or None, instance=p, kegiatan=k)
    if request.method == "POST" and form.is_valid():
        ajukan = request.POST.get("simpan") == "ajukan"
        with transaction.atomic():
            baru = form.save(commit=False)
            baru.kegiatan = k
            if not p:
                baru.dibuat_oleh = request.user
                baru.status = Pengeluaran.Status.DRAFT
            baru.save()
            simpan_alokasi(baru, form.alokasi_siap)
            for d in form.cleaned_data.get("hapus_dokumen") or []:
                hapus_dokumen(d)
            simpan_dokumen(k, Dokumen.Jenis.BUKTI_PENGELUARAN, "pengeluaran", baru.pk,
                           baru.nomor_bukti, request.user, form.berkas_siap)
            catat(request, "ubah" if p else "tambah", "Pengeluaran", baru.pk, sebelum,
                  snapshot(baru), keterangan=baru.nomor_bukti)
        messages.success(request, f"Pengeluaran {baru.nomor_bukti} disimpan sebagai {baru.get_status_display().lower()}.")
        if ajukan:
            try:
                jalankan_aksi_pengeluaran(baru.pk, "ajukan", request.user, "", request)
                messages.success(request, "Pengeluaran diajukan untuk diverifikasi Bagian Keuangan.")
            except AlurError as e:
                messages.error(request, f"Belum dapat diajukan: {e}")
        return redirect("pengeluaran_detail", pk=baru.pk)
    return render(request, "core/pengeluaran_form.html", {
        "form": form, "k": k, "p": p,
        "dokumen_ada": Dokumen.objects.filter(objek_jenis="pengeluaran", objek_id=p.pk) if p else [],
    })


@login_required
def pengeluaran_detail(request, pk):
    p = _pengeluaran(request, pk)
    izin = izin_request(request)
    return render(request, "core/pengeluaran_detail.html", {
        "p": p, "k": p.kegiatan,
        "alokasi": p.alokasi.select_related("sumber", "sumber__sumber_dana"),
        "dokumen": Dokumen.objects.filter(objek_jenis="pengeluaran", objek_id=p.pk),
        "aksi": aksi_tersedia(p, request.user),
        "bisa_edit": (p.bisa_diedit and "catat_pengeluaran" in izin and not p.kegiatan.terkunci
                      and adalah_bendahara(request.user, p.kegiatan))
                     and boleh_akses(request.user, p.kegiatan),
        "riwayat": RiwayatPersetujuan.objects.filter(jenis_objek="pengeluaran", objek_id=p.pk),
    })


@login_required
@require_POST
def pengeluaran_aksi(request, pk):
    p = _pengeluaran(request, pk)
    aksi = request.POST.get("aksi", "")
    try:
        jalankan_aksi_pengeluaran(p.pk, aksi, request.user, request.POST.get("alasan", ""), request)
    except AlurError as e:
        messages.error(request, str(e))
        return redirect("pengeluaran_detail", pk=p.pk)
    messages.success(request, f"Berhasil: {ATURAN[aksi]['label']}.")
    if aksi == "hapus":
        return redirect("pengeluaran_list", pk=p.kegiatan_id)
    return redirect("pengeluaran_detail", pk=p.pk)


@login_required
def pengeluaran_cetak(request, pk):
    p = _pengeluaran(request, pk)
    if p.status != Pengeluaran.Status.TERVERIFIKASI:
        messages.error(request, "Bukti pengeluaran hanya dapat dicetak untuk transaksi yang sudah terverifikasi.")
        return redirect("pengeluaran_detail", pk=p.pk)
    return render(request, "core/pengeluaran_cetak.html", {
        "p": p, "k": p.kegiatan, "dicetak": timezone.localtime(), "pencetak": request.user,
        "alokasi": p.alokasi.select_related("sumber", "sumber__sumber_dana"),
    })
