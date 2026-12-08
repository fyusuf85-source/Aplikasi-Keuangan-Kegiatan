"""Arsip digital (pencarian dokumen), unggah dokumen pendukung, dan pengaturan kop."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .alur import boleh_akses, kegiatan_qs
from .audit import catat, snapshot
from .berkas import BerkasError, hapus_dokumen, periksa_berkas, simpan_dokumen
from .forms import GayaModelForm
from .forms_dana import MultipleFileField
from .models import Dokumen, PengaturanKop
from .permissions import izin_required, izin_user
from .views_dana import _halaman, _int, _kegiatan, _tanggal
from django import forms


def _tautan_objek(d):
    if d.objek_id and d.objek_jenis == "penerimaan":
        return reverse("penerimaan_detail", args=[d.objek_id])
    if d.objek_id and d.objek_jenis == "pengeluaran":
        return reverse("pengeluaran_detail", args=[d.objek_id])
    if d.objek_jenis == "rab" and d.objek_id:
        return reverse("rab_detail", args=[d.objek_id])
    if d.objek_jenis == "lpj":
        return reverse("lpj_detail", args=[d.kegiatan_id])
    return ""


@login_required
def arsip_list(request):
    qs = Dokumen.objects.filter(kegiatan__in=kegiatan_qs(request.user)).select_related(
        "kegiatan", "pengunggah")
    q = request.GET.get("q", "").strip()
    f_keg = _int(request.GET.get("kegiatan"))
    f_jenis = request.GET.get("jenis", "")
    dari, sampai = _tanggal(request.GET.get("dari")), _tanggal(request.GET.get("sampai"))
    if q:
        qs = qs.filter(Q(nomor_terkait__icontains=q) | Q(nama_asli__icontains=q)
                       | Q(kegiatan__nama__icontains=q) | Q(kegiatan__kode__icontains=q))
    if f_keg:
        qs = qs.filter(kegiatan_id=f_keg)
    if f_jenis in dict(Dokumen.Jenis.choices):
        qs = qs.filter(jenis=f_jenis)
    if dari:
        qs = qs.filter(dibuat__date__gte=dari)
    if sampai:
        qs = qs.filter(dibuat__date__lte=sampai)
    halaman, qs_str = _halaman(request, qs.order_by("-dibuat", "-id"))
    for d in halaman:
        d.tautan = _tautan_objek(d)
    izin = izin_user(request.user)
    return render(request, "core/arsip_list.html", {
        "halaman": halaman, "qs": qs_str, "q": q, "f_keg": f_keg, "f_jenis": f_jenis,
        "f_dari": request.GET.get("dari", ""), "f_sampai": request.GET.get("sampai", ""),
        "daftar_kegiatan": kegiatan_qs(request.user).order_by("kode"),
        "daftar_jenis": Dokumen.Jenis.choices,
        "bisa_unggah": bool(izin & {"susun_lpj", "catat_pengeluaran"}),
    })


class UnggahForm(forms.Form):
    keterangan = forms.CharField(
        label="Keterangan / nomor terkait", max_length=40, required=False,
        help_text="Contoh: Surat tugas, SK panitia, perubahan anggaran, bukti transfer.")
    berkas = MultipleFileField(label="Berkas (JPG, PNG, atau PDF; maks. 5 MB per file)")

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.siap = []
        for f in self.fields.values():
            f.widget.attrs.setdefault("class", "form-control")

    def clean_berkas(self):
        fs = self.cleaned_data.get("berkas") or []
        if not fs:
            raise forms.ValidationError("Pilih minimal satu berkas.")
        galat, siap = [], []
        for f in fs:
            try:
                siap.append(periksa_berkas(f))
            except BerkasError as e:
                galat.append(str(e))
        if galat:
            raise forms.ValidationError(galat)
        self.siap = siap
        return fs


@login_required
def dokumen_unggah(request, pk):
    k = _kegiatan(request, pk)
    izin = izin_user(request.user)
    if not izin & {"susun_lpj", "catat_pengeluaran"}:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    if k.terkunci:
        messages.error(request, "Kegiatan sedang diproses LPJ atau sudah selesai; dokumen tidak dapat ditambah.")
        return redirect("kegiatan_detail", pk=k.pk)
    form = UnggahForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        simpan_dokumen(k, Dokumen.Jenis.PENDUKUNG, "pendukung", None,
                       form.cleaned_data["keterangan"], request.user, form.siap)
        catat(request, "unggah_dokumen", "Dokumen", k.pk, None, None,
              keterangan=f"{k.kode}: {len(form.siap)} berkas pendukung")
        messages.success(request, f"{len(form.siap)} dokumen pendukung diunggah.")
        return redirect(f"{reverse('arsip_list')}?kegiatan={k.pk}")
    return render(request, "core/dokumen_unggah.html", {"k": k, "form": form})


@login_required
@require_POST
def dokumen_hapus(request, pk):
    d = get_object_or_404(Dokumen.objects.select_related("kegiatan"), pk=pk)
    if not boleh_akses(request.user, d.kegiatan):
        raise Http404
    izin = izin_user(request.user)
    if (d.jenis != Dokumen.Jenis.PENDUKUNG or not izin & {"susun_lpj", "catat_pengeluaran"}
            or d.kegiatan.terkunci):
        messages.error(request, "Dokumen ini tidak dapat dihapus.")
        return redirect("arsip_list")
    nama, kode = d.nama_asli, d.kegiatan.kode
    hapus_dokumen(d)
    catat(request, "hapus_dokumen", "Dokumen", pk, None, None, keterangan=f"{kode}: {nama}")
    messages.success(request, "Dokumen pendukung dihapus.")
    return redirect("arsip_list")


# ------------------------------------------------------------------ Kop surat

class KopForm(GayaModelForm):
    logo_baru = forms.FileField(required=False, label="Logo baru (JPG/PNG, maks. 2 MB)")
    hapus_logo = forms.BooleanField(required=False, label="Hapus logo yang ada")

    class Meta:
        model = PengaturanKop
        fields = ["baris_1", "baris_2", "baris_3", "baris_4"]

    def clean_logo_baru(self):
        f = self.cleaned_data.get("logo_baru")
        if not f:
            return None
        if f.size > 2 * 1024 * 1024:
            raise forms.ValidationError("Ukuran logo maksimal 2 MB.")
        try:
            hasil = periksa_berkas(f)
        except BerkasError as e:
            raise forms.ValidationError(str(e))
        if not hasil[2].startswith("image/"):
            raise forms.ValidationError("Logo harus berupa gambar JPG atau PNG.")
        self.logo_siap = hasil
        return f


@izin_required("kelola_master")
def kop_pengaturan(request):
    kop = PengaturanKop.objects.first() or PengaturanKop()
    sebelum = snapshot(kop) if kop.pk else None
    form = KopForm(request.POST or None, request.FILES or None, instance=kop)
    if request.method == "POST" and form.is_valid():
        kop = form.save(commit=False)
        if form.cleaned_data.get("hapus_logo") and kop.logo:
            kop.logo.delete(save=False)
        if form.cleaned_data.get("logo_baru"):
            from django.core.files.base import ContentFile
            if kop.logo:
                kop.logo.delete(save=False)
            nama, data, tipe, ekstensi = form.logo_siap
            kop.logo.save(f"logo{ekstensi}", ContentFile(data), save=False)
        kop.save()
        catat(request, "ubah", "PengaturanKop", kop.pk, sebelum, snapshot(kop), keterangan="Kop surat")
        messages.success(request, "Pengaturan kop disimpan. Berlaku untuk PDF/Excel berikutnya.")
        return redirect("kop_pengaturan")
    return render(request, "core/kop_pengaturan.html", {"form": form, "kop": kop})


@login_required
def kop_logo(request):
    kop = PengaturanKop.objects.first()
    if not kop or not kop.logo:
        raise Http404
    try:
        return FileResponse(kop.logo.open("rb"))
    except FileNotFoundError:
        raise Http404
