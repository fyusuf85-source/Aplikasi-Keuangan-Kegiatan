"""Pencarian kegiatan dan daftar pekerjaan yang sudah tersedia di alur aplikasi."""
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render

from .alur import kegiatan_qs, tugas_pengguna
from .models import RAB, Pengeluaran


@login_required
def pusat_tugas(request):
    q = request.GET.get("q", "").strip()[:100]
    tugas = tugas_pengguna(request.user)
    if q:
        kata = q.casefold()
        tugas = [t for t in tugas if kata in " ".join(
            str(t.get(k, "")) for k in ("judul", "sub", "ket")).casefold()]
    halaman = Paginator(tugas, 20).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "core/pusat_tugas.html", {
        "halaman": halaman, "q": q, "jumlah": len(tugas), "qs": params.urlencode(),
    })


@login_required
def pencarian(request):
    q = request.GET.get("q", "").strip()[:100]
    kegiatan = kegiatan_qs(request.user)
    hasil = {"q": q, "kegiatan": [], "rab": [], "pengeluaran": []}
    if q:
        hasil["kegiatan"] = list(kegiatan.filter(
            Q(nama__icontains=q) | Q(kode__icontains=q)).order_by("-tanggal_mulai")[:20])
        hasil["rab"] = list(RAB.objects.filter(kegiatan__in=kegiatan).filter(
            Q(kegiatan__nama__icontains=q) | Q(kegiatan__kode__icontains=q)
        ).select_related("kegiatan").order_by("-versi")[:20])
        hasil["pengeluaran"] = list(Pengeluaran.objects.filter(kegiatan__in=kegiatan).filter(
            Q(nomor_bukti__icontains=q) | Q(kegiatan__nama__icontains=q)
        ).select_related("kegiatan").order_by("-tanggal")[:20])
    return render(request, "core/pencarian.html", hasil)
