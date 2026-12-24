"""Favorit, kalender tenggat, harga acuan, dan filter laporan tersimpan."""
import calendar
from urllib.parse import urlencode

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .alur import kegiatan_qs
from .laporan import FilterLaporan, jenis_tersedia
from .models import FavoritKegiatan, FilterLaporanTersimpan, HargaAcuan, Kegiatan, UangMuka
from .permissions import izin_required
from .views_laporan import _jenis


@login_required
@require_POST
def favorit_ubah(request, pk):
    k = get_object_or_404(kegiatan_qs(request.user), pk=pk)
    favorit, baru = FavoritKegiatan.objects.get_or_create(pengguna=request.user, kegiatan=k)
    if baru:
        messages.success(request, "Kegiatan ditambahkan ke favorit.")
    else:
        favorit.delete()
        messages.success(request, "Kegiatan dihapus dari favorit.")
    if request.POST.get("asal") == "daftar":
        return redirect(reverse("kegiatan_list") + "?favorit=1")
    return redirect("kegiatan_detail", pk=k.pk)


@login_required
def kalender_tenggat(request):
    hari_ini = timezone.localdate()
    try:
        tahun = int(request.GET.get("tahun", hari_ini.year))
        bulan = int(request.GET.get("bulan", hari_ini.month))
        if not (1900 <= tahun <= 9998 and 1 <= bulan <= 12):
            raise ValueError
    except (ValueError, TypeError):
        tahun, bulan = hari_ini.year, hari_ini.month
    minggu = calendar.Calendar(firstweekday=0).monthdatescalendar(tahun, bulan)
    awal, akhir = minggu[0][0], minggu[-1][-1]
    kegiatan = kegiatan_qs(request.user)
    acara = {}

    def tambah(tanggal, judul, jenis, url, terlambat=False):
        acara.setdefault(tanggal, []).append({
            "judul": judul, "jenis": jenis, "url": url, "terlambat": terlambat,
        })

    for k in kegiatan.filter(tanggal_selesai__range=(awal, akhir)).exclude(
            status__in=[Kegiatan.Status.DRAFT, Kegiatan.Status.SELESAI]):
        tambah(k.tanggal_selesai, k.nama, "Akhir kegiatan", reverse("kegiatan_detail", args=[k.pk]))
    for u in UangMuka.objects.filter(kegiatan__in=kegiatan, batas_lapor__range=(awal, akhir),
            status__in=[UangMuka.Status.DISERAHKAN, UangMuka.Status.DIKEMBALIKAN]
    ).select_related("kegiatan"):
        tambah(u.batas_lapor, f"{u.nomor} · {u.kegiatan.nama}", "Laporan uang muka",
               reverse("uang_muka_detail", args=[u.pk]), u.batas_lapor < hari_ini)
    nama_bulan = ["Januari", "Februari", "Maret", "April", "Mei", "Juni",
                  "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
    indeks = tahun * 12 + bulan - 1
    def tautan(i):
        y, m = divmod(i, 12)
        return reverse("kalender_tenggat") + "?" + urlencode({"tahun": y, "bulan": m + 1})
    return render(request, "core/kalender_tenggat.html", {
        "minggu": [[{"tanggal": d, "aktif": d.month == bulan, "hari_ini": d == hari_ini,
                     "acara": acara.get(d, [])} for d in pekan] for pekan in minggu],
        "ada_acara": any(d.month == bulan and d.year == tahun for d in acara),
        "judul": f"{nama_bulan[bulan - 1]} {tahun}",
        "sebelum": tautan(indeks - 1) if (tahun, bulan) != (1900, 1) else "",
        "sesudah": tautan(indeks + 1) if (tahun, bulan) != (9998, 12) else "",
        "hari_ini": reverse("kalender_tenggat"),
    })


class HargaAcuanForm(forms.ModelForm):
    class Meta:
        model = HargaAcuan
        fields = ["kategori", "nama", "satuan", "harga", "tahun", "sumber", "aktif"]
        widgets = {"harga": forms.NumberInput(attrs={"min": 0, "step": 1}),
                   "tahun": forms.NumberInput(attrs={"min": 1900, "max": 9998})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            css = "form-check-input" if isinstance(field.widget, forms.CheckboxInput) else (
                "form-select" if isinstance(field.widget, forms.Select) else "form-control")
            field.widget.attrs["class"] = css


@izin_required("susun_rab", "kelola_master")
def harga_acuan_list(request):
    from .permissions import izin_request
    q = request.GET.get("q", "").strip()[:100]
    qs = HargaAcuan.objects.select_related("kategori")
    kelola = "kelola_master" in izin_request(request)
    if not kelola:
        qs = qs.filter(aktif=True)
    if q:
        qs = qs.filter(nama__icontains=q)
    return render(request, "core/harga_acuan_list.html", {"daftar": qs, "q": q, "kelola": kelola})


@izin_required("kelola_master")
def harga_acuan_form(request, pk=None):
    obj = get_object_or_404(HargaAcuan, pk=pk) if pk else None
    form = HargaAcuanForm(request.POST or None, instance=obj,
                          initial={"tahun": timezone.localdate().year, "aktif": True})
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Harga acuan berhasil disimpan.")
        return redirect("harga_acuan_list")
    return render(request, "core/harga_acuan_form.html", {"form": form, "obj": obj})


@izin_required("lihat_laporan")
@require_POST
def filter_laporan_simpan(request, kode):
    _jenis(request, kode)
    nama = request.POST.get("nama", "").strip()[:100]
    parameter = FilterLaporan(QueryDict(request.POST.get("query", "")[:2000])).kunci()
    if not nama:
        messages.error(request, "Nama filter wajib diisi.")
    else:
        FilterLaporanTersimpan.objects.update_or_create(
            pengguna=request.user, jenis=kode, nama=nama, defaults={"parameter": parameter})
        messages.success(request, "Filter laporan tersimpan.")
    return redirect(reverse("laporan_tampil", args=[kode]) + "?" + urlencode(parameter))


@izin_required("lihat_laporan")
@require_POST
def filter_laporan_hapus(request, pk):
    obj = get_object_or_404(FilterLaporanTersimpan, pk=pk, pengguna=request.user)
    obj.delete()
    messages.success(request, "Filter tersimpan dihapus.")
    return redirect("laporan_index")


def filter_tersimpan(user):
    tersedia = jenis_tersedia(user)
    return [{"obj": f, "url": reverse("laporan_tampil", args=[f.jenis]) + "?" + urlencode(f.parameter)}
            for f in FilterLaporanTersimpan.objects.filter(pengguna=user, jenis__in=tersedia)]
