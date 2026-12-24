"""Halaman Beranda, Kegiatan, RAB, persetujuan, dan notifikasi."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .alur import (
    ATURAN, AlurError, aksi_tersedia, boleh_akses, buat_rab, jalankan_aksi,
    kegiatan_qs, tugas_pengguna,
)
from .audit import catat, snapshot
from .forms_kegiatan import (
    AnggotaPanitiaForm, CatatanRABForm, KegiatanForm, RABItemFormSet,
)
from .keuangan import arus_bulanan, kontrol_semua, pengeluaran_per_kategori
from .rab_tools import lampiran_rab, rab_sumber_salinan
from .views_arsip import UnggahForm
from .models import (
    RAB, JenisKegiatan, KasRekening, Kegiatan, KegiatanPanitia, KategoriBelanja,
    Notifikasi, Penerimaan, Pengeluaran, Pengguna, RABItem, RiwayatPersetujuan, SumberDana,
    TemplateRAB,
)
from .permissions import izin_request, izin_required

SATUAN_UMUM = ["paket", "buah", "unit", "set", "lembar", "lusin", "dus", "pak", "botol", "roll",
               "kotak", "meter", "orang", "porsi", "hari", "malam", "jam", "kali", "bulan",
               "kegiatan", "lembar", "kg", "liter"]


def _halaman(request, qs, per_halaman=20):
    paginator = Paginator(qs, per_halaman)
    halaman = paginator.get_page(request.GET.get("page"))
    q = request.GET.copy()
    q.pop("page", None)
    return halaman, q.urlencode()


def _int_atau_none(nilai):
    try:
        return int(nilai)
    except (TypeError, ValueError):
        return None


# -------------------------------------------------------------------- Beranda

@login_required
def dashboard(request):
    user = request.user
    izin = izin_request(request)
    semua = kegiatan_qs(user)
    tahun = _int_atau_none(request.GET.get("tahun"))
    keg = semua.filter(tahun_anggaran=tahun) if tahun else semua
    rab_qs = RAB.objects.filter(kegiatan__in=keg)
    konteks = {
        "daftar_tahun": semua.order_by("-tahun_anggaran")
                             .values_list("tahun_anggaran", flat=True).distinct(),
        "f_tahun": tahun,
        "jml_kegiatan": keg.count(),
        "jml_aktif": keg.filter(status=Kegiatan.Status.AKTIF).count(),
        "jml_selesai": keg.filter(status=Kegiatan.Status.SELESAI).count(),
        "jml_rab_proses": rab_qs.filter(status__in=[
            RAB.Status.DIAJUKAN, RAB.Status.DIPERIKSA, RAB.Status.MENUNGGU]).count(),
        "anggaran_disetujui": rab_qs.filter(status=RAB.Status.DISETUJUI)
                                    .aggregate(s=Sum("total"))["s"] or 0,
        "total_penerimaan": Penerimaan.objects.filter(
            kegiatan__in=keg, status=Penerimaan.Status.TERVERIFIKASI
        ).aggregate(s=Sum("nominal"))["s"] or 0,
        "penerimaan_menunggu": Penerimaan.objects.filter(
            kegiatan__in=keg, status=Penerimaan.Status.MENUNGGU).count(),
        "jml_lpj_proses": Kegiatan.objects.filter(pk__in=keg.values('pk'), status__in=[
            Kegiatan.Status.MENUNGGU_LPJ, Kegiatan.Status.LPJ_DIPERIKSA]).count(),
        "total_pengeluaran": Pengeluaran.objects.filter(
            kegiatan__in=keg, status=Pengeluaran.Status.TERVERIFIKASI
        ).aggregate(s=Sum("nominal"))["s"] or 0,
        "pengeluaran_menunggu": Pengeluaran.objects.filter(
            kegiatan__in=keg, status__in=Pengeluaran.STATUS_BERJALAN).count(),
        "kegiatan_terbaru": keg.select_related("jenis", "ketua")[:5],
        "tugas": tugas_pengguna(user),
        "kontrol": kontrol_semua(keg.filter(status=Kegiatan.Status.AKTIF).select_related("ketua"))[:8],
        "arus": arus_bulanan(keg, tahun=tahun if tahun and 1900 <= tahun <= 9998 else None),
        "kategori": pengeluaran_per_kategori(keg),
        "tampil_master": "kelola_master" in izin,
    }
    from .dashboard_data import saldo_dana_kegiatan, tenggat_terdekat
    konteks.update({
        "hari_ini": timezone.localdate(),
        "saldo_dana": saldo_dana_kegiatan(keg, konteks["total_penerimaan"]),
        "tenggat": tenggat_terdekat(keg),
        "favorit": keg.filter(favorit__pengguna=user).order_by("-tanggal_mulai")[:5],
        "ada_arus": any(konteks["arus"]["penerimaan"]) or any(konteks["arus"]["pengeluaran"]),
        "arus_baris": list(zip(konteks["arus"]["label"], konteks["arus"]["penerimaan"],
                               konteks["arus"]["pengeluaran"])),
    })
    if "kelola_master" in izin:
        konteks.update({
            "jml_sumber": SumberDana.objects.filter(aktif=True).count(),
            "jml_kategori": KategoriBelanja.objects.filter(aktif=True).count(),
            "jml_kas": KasRekening.objects.filter(aktif=True).count(),
            "jml_pengguna": Pengguna.objects.filter(is_active=True).count(),
        })
    return render(request, "core/dashboard.html", konteks)


# ------------------------------------------------------------------- Kegiatan

@login_required
def kegiatan_list(request):
    qs = kegiatan_qs(request.user).select_related("jenis", "ketua").prefetch_related("rab_list")
    q = request.GET.get("q", "").strip()
    tahun = _int_atau_none(request.GET.get("tahun"))
    status = request.GET.get("status", "")
    jenis = _int_atau_none(request.GET.get("jenis"))
    favorit = request.GET.get("favorit") == "1"
    if favorit:
        qs = qs.filter(favorit__pengguna=request.user)
    if q:
        qs = qs.filter(Q(nama__icontains=q) | Q(kode__icontains=q) | Q(lokasi__icontains=q))
    if tahun:
        qs = qs.filter(tahun_anggaran=tahun)
    if status in dict(Kegiatan.Status.choices):
        qs = qs.filter(status=status)
    if jenis:
        qs = qs.filter(jenis_id=jenis)
    halaman, qs_str = _halaman(request, qs)
    favorit_ids = set(request.user.favorit_kegiatan.values_list("kegiatan_id", flat=True))
    for k in halaman:
        k.rab_terakhir = next(iter(k.rab_list.all()), None)
        k.is_favorit = k.pk in favorit_ids
    return render(request, "core/kegiatan_list.html", {
        "halaman": halaman, "qs": qs_str, "q": q, "f_tahun": tahun,
        "f_status": status, "f_jenis": jenis, "f_favorit": favorit,
        "daftar_tahun": kegiatan_qs(request.user).order_by("-tahun_anggaran")
                        .values_list("tahun_anggaran", flat=True).distinct(),
        "daftar_status": Kegiatan.Status.choices,
        "daftar_jenis": JenisKegiatan.objects.order_by("nama"),
    })


@izin_required("kelola_kegiatan")
def kegiatan_form(request, pk=None):
    obj = get_object_or_404(kegiatan_qs(request.user), pk=pk) if pk else None
    if obj and obj.terkunci:
        messages.error(request, "Kegiatan sudah selesai dan terkunci.")
        return redirect("kegiatan_detail", pk=obj.pk)
    sebelum = snapshot(obj) if obj else None
    form = KegiatanForm(request.POST or None, instance=obj, pengguna_login=request.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            k = form.save(commit=False)
            if not obj:
                k.dibuat_oleh = request.user
            k.save()
            catat(request, "ubah" if obj else "tambah", "Kegiatan", k.pk,
                  sebelum, snapshot(k), keterangan=str(k))
        messages.success(request, f"Kegiatan {k.kode} berhasil disimpan.")
        return redirect("kegiatan_detail", pk=k.pk)
    return render(request, "core/kegiatan_form.html", {"form": form, "obj": obj})


@login_required
def kegiatan_detail(request, pk):
    k = get_object_or_404(
        kegiatan_qs(request.user).select_related("jenis", "unit", "ketua", "dibuat_oleh"), pk=pk)
    izin = izin_request(request)
    daftar_rab = list(k.rab_list.select_related("dibuat_oleh"))
    ada_berjalan = any(r.status in RAB.STATUS_BERJALAN for r in daftar_rab)
    return render(request, "core/kegiatan_detail.html", {
        "k": k,
        "is_favorit": request.user.favorit_kegiatan.filter(kegiatan=k).exists(),
        "daftar_rab": daftar_rab,
        "panitia": k.panitia.select_related("pengguna"),
        "riwayat": k.riwayat_persetujuan.all()[:30],
        "bisa_kelola": "kelola_kegiatan" in izin and not k.terkunci,
        "bisa_buat_rab": "susun_rab" in izin and not k.terkunci and not ada_berjalan,
        "pertama_kali": not daftar_rab,
        "form_anggota": (AnggotaPanitiaForm(kegiatan=k)
                         if "kelola_kegiatan" in izin and not k.terkunci else None),
    })


@izin_required("kelola_kegiatan")
@require_POST
def panitia_tambah(request, pk):
    k = get_object_or_404(kegiatan_qs(request.user), pk=pk)
    if k.terkunci:
        messages.error(request, "Kegiatan sudah selesai dan terkunci.")
        return redirect("kegiatan_detail", pk=k.pk)
    form = AnggotaPanitiaForm(request.POST, kegiatan=k)
    if form.is_valid():
        with transaction.atomic():
            a = KegiatanPanitia.objects.create(
                kegiatan=k, pengguna=form.cleaned_data["pengguna"],
                jabatan_panitia=form.cleaned_data["jabatan_panitia"],
                bendahara=form.cleaned_data["bendahara"])
            catat(request, "tambah_panitia", "Kegiatan", k.pk,
                  keterangan=f"{k.kode}: {a.pengguna.username}")
        messages.success(request, "Anggota panitia ditambahkan.")
    else:
        messages.error(request, "Anggota tidak dapat ditambahkan: pilih pengguna yang valid.")
    return redirect("kegiatan_detail", pk=k.pk)


@izin_required("kelola_kegiatan")
@require_POST
def panitia_hapus(request, pk, anggota_pk):
    k = get_object_or_404(kegiatan_qs(request.user), pk=pk)
    if k.terkunci:
        messages.error(request, "Kegiatan sudah selesai dan terkunci.")
        return redirect("kegiatan_detail", pk=k.pk)
    a = get_object_or_404(KegiatanPanitia, pk=anggota_pk, kegiatan=k)
    with transaction.atomic():
        nama = a.pengguna.username
        a.delete()
        catat(request, "hapus_panitia", "Kegiatan", k.pk, keterangan=f"{k.kode}: {nama}")
    messages.success(request, "Anggota panitia dikeluarkan dari kegiatan.")
    return redirect("kegiatan_detail", pk=k.pk)


# ------------------------------------------------------------------------ RAB

def _rab_atau_404(request, pk):
    rab = get_object_or_404(
        RAB.objects.select_related(
            "kegiatan", "kegiatan__jenis", "kegiatan__ketua", "dibuat_oleh",
            "diajukan_oleh", "diperiksa_oleh", "disetujui_oleh"), pk=pk)
    if not boleh_akses(request.user, rab.kegiatan):
        raise Http404
    return rab


def _kelompok(rab):
    hasil, saat = [], None
    for i in rab.items.select_related("kategori").order_by("kategori__kode", "id"):
        if saat is None or saat["kategori"].pk != i.kategori_id:
            saat = {"kategori": i.kategori, "items": [], "subtotal": 0}
            hasil.append(saat)
        saat["items"].append(i)
        saat["subtotal"] += i.jumlah
    return hasil


SEKSI_UMUM = ["Acara", "Konsumsi", "Perlengkapan", "Humas dan Publikasi", "Dokumentasi",
              "Keamanan", "Kesehatan", "Transportasi", "Sekretariat"]


def _daftar_seksi(kegiatan):
    ada = list(RABItem.objects.filter(rab__kegiatan=kegiatan).exclude(seksi="")
               .order_by("seksi").values_list("seksi", flat=True).distinct())
    return ada + [s for s in SEKSI_UMUM if s not in ada]


def _potret_rab(rab):
    return {
        "total": str(rab.total), "catatan": rab.catatan, "tak_terduga": str(rab.persen_tak_terduga),
        "item": [f"{i.kategori.kode} | {i.uraian} | {i.volume} {i.satuan} x {i.harga_satuan} = {i.jumlah} | {i.keterangan}"
                 for i in rab.items.select_related("kategori").order_by("kategori__kode", "id")],
    }


@izin_required("susun_rab")
@require_POST
def rab_buat(request, pk):
    k = get_object_or_404(kegiatan_qs(request.user), pk=pk)
    try:
        rab = buat_rab(k, request.user, request)
    except AlurError as e:
        messages.error(request, str(e))
        return redirect("kegiatan_detail", pk=k.pk)
    messages.success(request, f"RAB versi {rab.versi} dibuat. Silakan isi rinciannya.")
    return redirect("rab_ubah", pk=rab.pk)


@login_required
def rab_detail(request, pk):
    rab = _rab_atau_404(request, pk)
    izin = izin_request(request)
    return render(request, "core/rab_detail.html", {
        "rab": rab, "k": rab.kegiatan, "kelompok": _kelompok(rab),
        "aksi": aksi_tersedia(rab, request.user),
        "bisa_edit": rab.bisa_diedit and "susun_rab" in izin and not rab.kegiatan.terkunci,
        "lampiran": lampiran_rab(rab.kegiatan),
        "form_lampiran": UnggahForm(),
        "jenis_list": JenisKegiatan.objects.filter(aktif=True),
        "bisa_template": "susun_rab" in izin and rab.items.filter(otomatis=False).exists(),
        "riwayat": RiwayatPersetujuan.objects.filter(jenis_objek="rab", objek_id=rab.pk),
    })


@izin_required("susun_rab")
def rab_ubah(request, pk):
    rab = _rab_atau_404(request, pk)
    if not rab.bisa_diedit or rab.kegiatan.terkunci:
        messages.error(request, "RAB ini sedang diproses atau sudah final, sehingga tidak dapat diubah. "
                                "Untuk mengubahnya, buat versi revisi baru.")
        return redirect("rab_detail", pk=rab.pk)
    form_catatan = CatatanRABForm(request.POST or None, instance=rab, prefix="rab")
    formset = RABItemFormSet(request.POST or None, instance=rab, prefix="items",
                             queryset=rab.items.filter(otomatis=False).select_related("kategori"))
    if request.method == "POST" and formset.is_valid() and form_catatan.is_valid():
        try:
            with transaction.atomic():
                kini = RAB.objects.select_for_update().get(pk=rab.pk)
                if not kini.bisa_diedit:
                    raise AlurError("Status RAB berubah saat Anda mengedit; perubahan tidak disimpan.")
                sebelum = _potret_rab(kini)
                formset.save()
                form_catatan.save()
                rab.hitung_ulang()
                catat(request, "ubah_rab", "RAB", rab.pk, sebelum, _potret_rab(rab),
                      keterangan=str(rab))
        except AlurError as e:
            messages.error(request, str(e))
            return redirect("rab_detail", pk=rab.pk)
        messages.success(request, "Rincian RAB disimpan.")
        return redirect("rab_detail", pk=rab.pk)
    satuan = list(RABItem.objects.order_by("satuan").values_list("satuan", flat=True).distinct()[:100])
    for s in SATUAN_UMUM:
        if s not in satuan:
            satuan.append(s)
    from .models import HargaAcuan
    harga_acuan = list(HargaAcuan.objects.filter(aktif=True, kategori__aktif=True)
                       .exclude(kategori__kode="K99")
                       .values("kategori_id", "nama", "satuan", "harga", "tahun"))
    return render(request, "core/rab_form.html", {
        "rab": rab, "k": rab.kegiatan, "formset": formset,
        "form_catatan": form_catatan, "daftar_satuan": satuan,
        "sumber_salin": rab_sumber_salinan(request.user, rab.kegiatan),
        "template_rab": TemplateRAB.objects.prefetch_related("items"),
        "daftar_seksi": _daftar_seksi(rab.kegiatan),
        "harga_acuan": harga_acuan,
    })


@login_required
@require_POST
def rab_aksi(request, pk):
    rab = _rab_atau_404(request, pk)
    aksi = request.POST.get("aksi", "")
    try:
        jalankan_aksi(rab.pk, aksi, request.user, request.POST.get("alasan", ""), request)
    except AlurError as e:
        messages.error(request, str(e))
    else:
        messages.success(request, f"Berhasil: {ATURAN[aksi]['label']}.")
    return redirect("rab_detail", pk=rab.pk)


@login_required
def rab_cetak(request, pk):
    rab = _rab_atau_404(request, pk)
    return render(request, "core/rab_cetak.html", {
        "rab": rab, "k": rab.kegiatan, "kelompok": _kelompok(rab),
        "dicetak": timezone.localtime(), "pencetak": request.user,
    })


# ------------------------------------------------------------------ Notifikasi

@login_required
def notifikasi_list(request):
    qs = Notifikasi.objects.filter(pengguna=request.user)
    halaman, qs_str = _halaman(request, qs, 30)
    return render(request, "core/notifikasi_list.html", {"halaman": halaman, "qs": qs_str})


@login_required
def notifikasi_buka(request, pk):
    n = get_object_or_404(Notifikasi, pk=pk, pengguna=request.user)
    if not n.dibaca:
        n.dibaca = True
        n.save(update_fields=["dibaca"])
    return redirect(n.tautan or "notifikasi_list")


@login_required
@require_POST
def notifikasi_baca_semua(request):
    Notifikasi.objects.filter(pengguna=request.user, dibaca=False).update(dibaca=True)
    messages.success(request, "Semua notifikasi ditandai sudah dibaca.")
    return redirect("notifikasi_list")


@izin_required("kelola_kegiatan")
@require_POST
def panitia_bendahara(request, pk, anggota_pk):
    """Menunjuk / mencabut Bendahara Kegiatan."""
    k = get_object_or_404(kegiatan_qs(request.user), pk=pk)
    if k.terkunci:
        messages.error(request, "Kegiatan sudah selesai dan terkunci.")
        return redirect("kegiatan_detail", pk=k.pk)
    a = get_object_or_404(KegiatanPanitia, pk=anggota_pk, kegiatan=k)
    a.bendahara = not a.bendahara
    a.save(update_fields=["bendahara"])
    catat(request, "bendahara_ditunjuk" if a.bendahara else "bendahara_dicabut", "Kegiatan", k.pk,
          keterangan=f"{k.kode}: {a.pengguna.username}")
    messages.success(request, ("Ditunjuk sebagai Bendahara Kegiatan." if a.bendahara
                               else "Penunjukan Bendahara Kegiatan dicabut."))
    return redirect("kegiatan_detail", pk=k.pk)


# ------------------------------------------------------------------ Panduan

@login_required
def panduan(request):
    """Panduan singkat per peran. Peran milik pengguna dibuka lebih dulu."""
    urutan = ["panitia", "bendahara", "keuangan", "pimpinan", "administrator"]
    peran = request.user.peran
    if peran in urutan:
        urutan.remove(peran)
        urutan.insert(0, peran)
    return render(request, "core/panduan.html", {"urutan": urutan, "peran_saya": peran})
