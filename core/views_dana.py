"""Halaman pendanaan, penerimaan, dokumen bukti, kas & rekening."""
from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Sum
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .alur import AlurError, boleh_akses, kegiatan_qs
from .alur_dana import (
    ATURAN, aksi_tersedia, batalkan_transfer, buat_transfer, catat_rekonsiliasi,
    jalankan_aksi_penerimaan, jumlah_bukti, lepas_sumber, pasang_sumber, ubah_rencana,
)
from .audit import catat, snapshot
from .berkas import hapus_dokumen, simpan_dokumen
from .forms_dana import (
    AlasanForm, PasangSumberForm, PenerimaanForm, RekonsiliasiForm, RencanaForm,
    TransferForm,
)
from .keuangan import mutasi_kas, rincian_kas, ringkas_sumber
from .models import (
    RAB, Dokumen, KasRekening, KegiatanSumberDana, Penerimaan, Rekonsiliasi,
    RiwayatPersetujuan, TransferInternal,
)
from .permissions import izin_request, izin_required


def _halaman(request, qs, per_halaman=20):
    paginator = Paginator(qs, per_halaman)
    halaman = paginator.get_page(request.GET.get("page"))
    q = request.GET.copy()
    q.pop("page", None)
    return halaman, q.urlencode()


def _tanggal(teks):
    try:
        return datetime.strptime(teks, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _int(nilai):
    try:
        return int(nilai)
    except (TypeError, ValueError):
        return None


def _kegiatan(request, pk):
    return get_object_or_404(kegiatan_qs(request.user).select_related("ketua", "jenis"), pk=pk)


def _penerimaan(request, pk):
    p = get_object_or_404(
        Penerimaan.objects.select_related(
            "kegiatan", "kegiatan__ketua", "sumber", "sumber__sumber_dana", "kas",
            "dibuat_oleh", "diverifikasi_oleh", "dibatalkan_oleh"), pk=pk)
    if not boleh_akses(request.user, p.kegiatan):
        raise Http404
    return p


# ------------------------------------------------------------------ Pendanaan

@login_required
def pendanaan(request, pk):
    k = _kegiatan(request, pk)
    izin = izin_request(request)
    baris = []
    tot = {"rencana": 0, "diterima": 0, "menunggu": 0, "terpakai": 0, "saldo": 0}
    for ks in k.sumber_dana_list.select_related("sumber_dana").prefetch_related("kategori_diizinkan"):
        r = ringkas_sumber(ks)
        for kunci in tot:
            tot[kunci] += r[kunci]
        baris.append({"ks": ks, "r": r, "kategori": list(ks.kategori_diizinkan.all()),
                      "bisa_lepas": not (ks.penerimaan_list.exists() or ks.alokasi_pengeluaran.exists())})
    rab = k.rab_list.filter(status=RAB.Status.DISETUJUI).first()
    bisa_kelola = "kelola_kegiatan" in izin and not k.terkunci
    return render(request, "core/pendanaan.html", {
        "k": k, "baris": baris, "tot": tot, "rab": rab,
        "selisih_rab": (tot["rencana"] - rab.total) if rab else None,
        "bisa_kelola": bisa_kelola,
        "form_pasang": PasangSumberForm(kegiatan=k) if bisa_kelola else None,
        "bisa_catat": "catat_penerimaan" in izin and not k.terkunci,
    })


@izin_required("kelola_kegiatan")
@require_POST
def sumber_pasang(request, pk):
    k = _kegiatan(request, pk)
    form = PasangSumberForm(request.POST, kegiatan=k)
    if form.is_valid():
        try:
            pasang_sumber(k, request.user, form.cleaned_data["sumber_dana"],
                          form.cleaned_data["rencana_nominal"], request)
            messages.success(request, "Sumber dana dipasang pada kegiatan.")
        except AlurError as e:
            messages.error(request, str(e))
    else:
        messages.error(request, "Pilih sumber dana yang valid dan isi rencana nominal dengan angka.")
    return redirect("pendanaan", pk=k.pk)


def _ks(request, pk):
    return get_object_or_404(
        KegiatanSumberDana.objects.filter(kegiatan__in=kegiatan_qs(request.user)), pk=pk)


@izin_required("kelola_kegiatan")
@require_POST
def sumber_ubah(request, pk):
    ks = _ks(request, pk)
    form = RencanaForm(request.POST)
    if form.is_valid():
        try:
            ubah_rencana(ks.pk, request.user, form.cleaned_data["rencana_nominal"], request)
            messages.success(request, "Rencana nominal diperbarui.")
        except AlurError as e:
            messages.error(request, str(e))
    else:
        messages.error(request, "Rencana nominal harus berupa angka nol atau lebih.")
    return redirect("pendanaan", pk=ks.kegiatan_id)


@izin_required("kelola_kegiatan")
@require_POST
def sumber_lepas(request, pk):
    ks = _ks(request, pk)
    kegiatan_pk = ks.kegiatan_id
    try:
        lepas_sumber(ks.pk, request.user, request)
        messages.success(request, "Sumber dana dilepas dari kegiatan.")
    except AlurError as e:
        messages.error(request, str(e))
    return redirect("pendanaan", pk=kegiatan_pk)


# ------------------------------------------------------------------ Penerimaan

@login_required
def penerimaan_list(request, pk):
    k = _kegiatan(request, pk)
    izin = izin_request(request)
    qs = k.penerimaan_list.select_related("sumber", "sumber__sumber_dana", "kas")
    f_sumber = _int(request.GET.get("sumber"))
    f_status = request.GET.get("status", "")
    dari, sampai = _tanggal(request.GET.get("dari")), _tanggal(request.GET.get("sampai"))
    if f_sumber:
        qs = qs.filter(sumber_id=f_sumber)
    if f_status in dict(Penerimaan.Status.choices):
        qs = qs.filter(status=f_status)
    if dari:
        qs = qs.filter(tanggal__gte=dari)
    if sampai:
        qs = qs.filter(tanggal__lte=sampai)
    total = qs.filter(status=Penerimaan.Status.TERVERIFIKASI).aggregate(s=Sum("nominal"))["s"] or 0
    halaman, qs_str = _halaman(request, qs)
    return render(request, "core/penerimaan_list.html", {
        "k": k, "halaman": halaman, "qs": qs_str, "total": total,
        "f_sumber": f_sumber, "f_status": f_status,
        "f_dari": request.GET.get("dari", ""), "f_sampai": request.GET.get("sampai", ""),
        "daftar_sumber": k.sumber_dana_list.select_related("sumber_dana"),
        "daftar_status": Penerimaan.Status.choices,
        "bisa_catat": "catat_penerimaan" in izin and not k.terkunci,
    })


@izin_required("catat_penerimaan")
def penerimaan_form(request, pk=None, kegiatan_pk=None):
    if pk:
        p = _penerimaan(request, pk)
        k = p.kegiatan
        if not p.bisa_diedit:
            messages.error(request, "Penerimaan ini sudah diajukan/diverifikasi sehingga tidak dapat diubah.")
            return redirect("penerimaan_detail", pk=p.pk)
    else:
        p = None
        k = _kegiatan(request, kegiatan_pk)
    if k.terkunci:
        messages.error(request, "Kegiatan sudah selesai dan terkunci.")
        return redirect("kegiatan_detail", pk=k.pk)
    if not k.sumber_dana_list.exists():
        messages.error(request, "Pasang dulu minimal satu sumber dana pada kegiatan ini.")
        return redirect("pendanaan", pk=k.pk)

    sebelum = snapshot(p) if p else None
    form = PenerimaanForm(request.POST or None, request.FILES or None, instance=p, kegiatan=k)
    if request.method == "POST" and form.is_valid():
        ajukan = request.POST.get("simpan") == "ajukan"
        with transaction.atomic():
            baru = form.save(commit=False)
            baru.kegiatan = k
            if not p:
                baru.dibuat_oleh = request.user
                baru.status = Penerimaan.Status.DRAFT
            baru.save()
            for d in form.cleaned_data.get("hapus_dokumen") or []:
                hapus_dokumen(d)
            simpan_dokumen(k, Dokumen.Jenis.BUKTI_PENERIMAAN, "penerimaan", baru.pk,
                           baru.nomor_bukti, request.user, form.berkas_siap)
            catat(request, "ubah" if p else "tambah", "Penerimaan", baru.pk, sebelum,
                  snapshot(baru), keterangan=f"{baru.nomor_bukti}")
        messages.success(request, f"Penerimaan {baru.nomor_bukti} disimpan sebagai {baru.get_status_display().lower()}.")
        if ajukan:
            try:
                jalankan_aksi_penerimaan(baru.pk, "ajukan", request.user, "", request)
                messages.success(request, "Penerimaan diajukan untuk diverifikasi Bagian Keuangan.")
            except AlurError as e:
                messages.error(request, f"Belum dapat diajukan: {e}")
        return redirect("penerimaan_detail", pk=baru.pk)
    return render(request, "core/penerimaan_form.html", {
        "form": form, "k": k, "p": p,
        "dokumen_ada": Dokumen.objects.filter(objek_jenis="penerimaan", objek_id=p.pk) if p else [],
    })


@login_required
def penerimaan_detail(request, pk):
    p = _penerimaan(request, pk)
    izin = izin_request(request)
    return render(request, "core/penerimaan_detail.html", {
        "p": p, "k": p.kegiatan,
        "dokumen": Dokumen.objects.filter(objek_jenis="penerimaan", objek_id=p.pk),
        "aksi": aksi_tersedia(p, request.user),
        "bisa_edit": p.bisa_diedit and "catat_penerimaan" in izin and not p.kegiatan.terkunci,
        "riwayat": RiwayatPersetujuan.objects.filter(jenis_objek="penerimaan", objek_id=p.pk),
    })


@login_required
@require_POST
def penerimaan_aksi(request, pk):
    p = _penerimaan(request, pk)
    aksi = request.POST.get("aksi", "")
    try:
        jalankan_aksi_penerimaan(p.pk, aksi, request.user, request.POST.get("alasan", ""), request)
    except AlurError as e:
        messages.error(request, str(e))
        return redirect("penerimaan_detail", pk=p.pk)
    messages.success(request, f"Berhasil: {ATURAN[aksi]['label']}.")
    if aksi == "hapus":
        return redirect("penerimaan_list", pk=p.kegiatan_id)
    return redirect("penerimaan_detail", pk=p.pk)


@login_required
def penerimaan_cetak(request, pk):
    p = _penerimaan(request, pk)
    if p.status != Penerimaan.Status.TERVERIFIKASI:
        messages.error(request, "Tanda terima hanya dapat dicetak untuk penerimaan yang sudah terverifikasi.")
        return redirect("penerimaan_detail", pk=p.pk)
    return render(request, "core/penerimaan_cetak.html", {
        "p": p, "k": p.kegiatan, "dicetak": timezone.localtime(), "pencetak": request.user,
    })


@login_required
def dokumen_unduh(request, pk):
    d = get_object_or_404(Dokumen.objects.select_related("kegiatan"), pk=pk)
    if not boleh_akses(request.user, d.kegiatan):
        raise Http404
    try:
        berkas = d.berkas.open("rb")
    except FileNotFoundError:
        raise Http404
    return FileResponse(berkas, content_type=d.tipe, as_attachment=False, filename=d.nama_asli)


# ----------------------------------------------------------------- Kas & mutasi

@izin_required("lihat_kas", "kelola_kas")
def kas_list(request):
    izin = izin_request(request)
    baris, total = [], 0
    for kas in KasRekening.objects.filter(aktif=True):
        r = rincian_kas(kas)
        total += r["saldo"]
        baris.append({"kas": kas, "r": r})
    return render(request, "core/kas_list.html", {
        "baris": baris, "total": total,
        "transfer": TransferInternal.objects.select_related("dari_kas", "ke_kas")[:15],
        "bisa_kelola": "kelola_kas" in izin,
    })


@izin_required("lihat_kas", "kelola_kas")
def kas_detail(request, pk):
    kas = get_object_or_404(KasRekening, pk=pk)
    izin = izin_request(request)
    dari, sampai = _tanggal(request.GET.get("dari")), _tanggal(request.GET.get("sampai"))
    awal, baris = mutasi_kas(kas, dari, sampai)
    halaman, qs_str = _halaman(request, baris, 50)
    return render(request, "core/kas_detail.html", {
        "kas": kas, "r": rincian_kas(kas), "awal": awal, "halaman": halaman, "qs": qs_str,
        "f_dari": request.GET.get("dari", ""), "f_sampai": request.GET.get("sampai", ""),
        "rekonsiliasi": kas.rekonsiliasi_list.select_related("pengguna")[:10],
        "bisa_kelola": "kelola_kas" in izin,
        "form_rekon": RekonsiliasiForm() if "kelola_kas" in izin else None,
    })


@izin_required("kelola_kas")
def transfer_baru(request):
    form = TransferForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            t = buat_transfer(request.user, d["tanggal"], d["dari_kas"], d["ke_kas"],
                              d["nominal"], d["keterangan"], request)
        except AlurError as e:
            form.add_error(None, str(e))
        else:
            messages.success(request, f"Transfer {t.nomor} dicatat.")
            return redirect("kas_list")
    return render(request, "core/transfer_form.html", {"form": form})


@izin_required("kelola_kas")
@require_POST
def transfer_batal(request, pk):
    t = get_object_or_404(TransferInternal, pk=pk)
    form = AlasanForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Alasan pembatalan wajib diisi (minimal 3 karakter).")
        return redirect("kas_list")
    try:
        batalkan_transfer(t.pk, request.user, form.cleaned_data["alasan"], request)
        messages.success(request, f"Transfer {t.nomor} dibatalkan.")
    except AlurError as e:
        messages.error(request, str(e))
    return redirect("kas_list")


@izin_required("kelola_kas")
@require_POST
def rekonsiliasi_simpan(request, pk):
    kas = get_object_or_404(KasRekening, pk=pk)
    form = RekonsiliasiForm(request.POST)
    if form.is_valid():
        try:
            r = catat_rekonsiliasi(kas, request.user, form.cleaned_data["saldo_nyata"],
                                   form.cleaned_data["catatan"], request)
        except AlurError as e:
            messages.error(request, str(e))
        else:
            if r.selisih == 0:
                messages.success(request, "Rekonsiliasi dicatat: saldo sistem sama dengan saldo nyata.")
            else:
                messages.warning(request, f"Rekonsiliasi dicatat dengan selisih Rp{r.selisih:,}".replace(",", ".")
                                 + ". Telusuri penyebabnya.")
    else:
        messages.error(request, "Isi saldo nyata dengan angka nol atau lebih.")
    return redirect("kas_detail", pk=kas.pk)
