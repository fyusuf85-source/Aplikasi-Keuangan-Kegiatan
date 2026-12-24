"""Ringkasan tambahan untuk beranda kegiatan."""
from datetime import timedelta

from django.db.models import Sum
from django.urls import reverse
from django.utils import timezone

from .models import Kegiatan, LPJ, LPJSisaDana, Pengeluaran, PengeluaranAlokasi, UangMuka


def saldo_dana_kegiatan(kegiatan, penerimaan):
    """Mengikuti saldo sumber dana pada ringkas_sumber."""
    terpakai = PengeluaranAlokasi.objects.filter(
        sumber__kegiatan__in=kegiatan, pengeluaran__status=Pengeluaran.Status.TERVERIFIKASI
    ).aggregate(s=Sum("nominal"))["s"] or 0
    disalurkan = LPJSisaDana.objects.filter(
        sumber__kegiatan__in=kegiatan, lpj__status=LPJ.Status.DISAHKAN
    ).aggregate(s=Sum("nominal"))["s"] or 0
    return penerimaan - terpakai - disalurkan


def tenggat_terdekat(kegiatan, hari_ini=None):
    hari_ini = hari_ini or timezone.localdate()
    sampai = hari_ini + timedelta(days=30)
    hasil = []
    for k in kegiatan.filter(tanggal_selesai__range=(hari_ini, sampai)).exclude(
            status__in=[Kegiatan.Status.DRAFT, Kegiatan.Status.SELESAI]):
        hasil.append({"tanggal": k.tanggal_selesai, "judul": k.nama, "jenis": "Akhir kegiatan",
                      "url": reverse("kegiatan_detail", args=[k.pk]), "terlambat": False})
    for u in UangMuka.objects.filter(
            kegiatan__in=kegiatan, batas_lapor__lte=sampai,
            status__in=[UangMuka.Status.DISERAHKAN, UangMuka.Status.DIKEMBALIKAN]
    ).select_related("kegiatan").order_by("batas_lapor")[:10]:
        hasil.append({"tanggal": u.batas_lapor, "judul": u.kegiatan.nama,
                      "jenis": "Laporan uang muka", "url": reverse("uang_muka_detail", args=[u.pk]),
                      "terlambat": u.batas_lapor < hari_ini})
    return sorted(hasil, key=lambda x: x["tanggal"])[:5]
