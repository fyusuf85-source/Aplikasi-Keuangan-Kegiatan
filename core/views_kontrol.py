"""Halaman pengendalian anggaran per kegiatan."""
from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .keuangan import AMBANG_BATAS, AMBANG_WASPADA, ringkasan_kegiatan
from .views_dana import _kegiatan


@login_required
def kontrol_kegiatan(request, pk):
    k = _kegiatan(request, pk)
    r = ringkasan_kegiatan(k)
    grafik_kategori = {
        "label": [b["kategori"].nama for b in r["rekap"]],
        "anggaran": [b["anggaran"] for b in r["rekap"]],
        "realisasi": [b["realisasi"] for b in r["rekap"]],
        "proses": [b["proses"] for b in r["rekap"]],
    }
    grafik_sumber = {
        "label": [s["nama"] for s in r["sumber"]],
        "diterima": [s["diterima"] for s in r["sumber"]],
        "terpakai": [s["terpakai"] for s in r["sumber"]],
    }
    return render(request, "core/kontrol_kegiatan.html", {
        "k": k, "r": r, "grafik_kategori": grafik_kategori, "grafik_sumber": grafik_sumber,
        "ambang_waspada": AMBANG_WASPADA, "ambang_batas": AMBANG_BATAS,
    })
