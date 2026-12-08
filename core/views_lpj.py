"""Halaman LPJ: susun, ajukan, periksa, sahkan, unduh PDF."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .alur import AlurError, boleh_akses
from .alur_lpj import (
    ATURAN, aksi_tersedia, buat_lpj, jalankan_aksi_lpj, masalah_kesiapan, simpan_sisa,
)
from .audit import catat, snapshot
from .ekspor import ke_pdf_dokumen
from .keuangan import ringkas_sumber
from .laporan import ambil_kop
from .lpj import dokumen_lpj, siapkan_tampilan
from .models import (
    Kegiatan, KasRekening, LPJ, LPJSisaDana, RiwayatPersetujuan,
)
from .permissions import izin_request, izin_required
from .views_dana import _kegiatan

SLOT = 3  # baris tindak lanjut per sumber dana


def _lpj(k):
    return LPJ.objects.filter(kegiatan=k).select_related(
        "dibuat_oleh", "diajukan_oleh", "diperiksa_oleh", "disahkan_oleh").first()


@login_required
def lpj_detail(request, pk):
    k = _kegiatan(request, pk)
    izin = izin_request(request)
    lpj = _lpj(k)
    ctx = {"k": k, "lpj": lpj,
           "bisa_buat": lpj is None and "susun_lpj" in izin and k.status == Kegiatan.Status.AKTIF}
    if lpj:
        dok = dokumen_lpj(k, lpj)
        ctx.update({
            "dok": dok, "bagian": siapkan_tampilan(dok),
            "aksi": aksi_tersedia(lpj, request.user),
            "bisa_edit": lpj.bisa_diedit and "susun_lpj" in izin and boleh_akses(request.user, k),
            "masalah": masalah_kesiapan(lpj) if lpj.status in ("draft", "dikembalikan") else [],
            "riwayat": RiwayatPersetujuan.objects.filter(jenis_objek="lpj", objek_id=lpj.pk),
        })
    return render(request, "core/lpj_detail.html", ctx)


@login_required
@require_POST
def lpj_buat(request, pk):
    k = _kegiatan(request, pk)
    try:
        buat_lpj(k, request.user)
        messages.success(request, "LPJ dibuat. Lengkapi ringkasan dan tindak lanjut sisa dana.")
    except AlurError as e:
        messages.error(request, str(e))
        return redirect("lpj_detail", pk=k.pk)
    return redirect("lpj_ubah", pk=k.pk)


def _blok_sisa(k, lpj, post=None):
    """Susunan isian tindak lanjut per sumber dana (dari POST bila ada, kalau tidak dari data)."""
    ada = {}
    for s in lpj.sisa_list.all():
        ada.setdefault(s.sumber_id, []).append(s)
    blok = []
    for ks in k.sumber_dana_list.select_related("sumber_dana"):
        saldo = ringkas_sumber(ks)["saldo"]
        slot = []
        for i in range(SLOT):
            if post is not None:
                slot.append({"i": i, "tindak": post.get(f"s{ks.pk}_{i}_tindak", ""),
                             "nominal": post.get(f"s{ks.pk}_{i}_nominal", ""),
                             "kas": post.get(f"s{ks.pk}_{i}_kas", ""),
                             "tujuan": post.get(f"s{ks.pk}_{i}_tujuan", ""),
                             "ket": post.get(f"s{ks.pk}_{i}_ket", "")})
            else:
                s = ada.get(ks.pk, [])
                if i < len(s):
                    x = s[i]
                    slot.append({"i": i, "tindak": x.tindak_lanjut, "nominal": x.nominal,
                                 "kas": x.kas_id, "tujuan": x.kegiatan_tujuan_id or "",
                                 "ket": x.keterangan})
                else:
                    slot.append({"i": i, "tindak": "",
                                 "nominal": saldo if (i == 0 and saldo > 0 and not s) else "",
                                 "kas": "", "tujuan": "", "ket": ""})
        blok.append({"ks": ks, "saldo": saldo, "slot": slot})
    return blok


def _baca_sisa(k, post):
    """Mengubah isian POST menjadi daftar baris; mengembalikan (baris, galat)."""
    baris, galat = [], []
    kas_sah = {str(x.pk): x for x in KasRekening.objects.filter(aktif=True)}
    tujuan_sah = {str(x.pk): x for x in Kegiatan.objects.exclude(pk=k.pk)}
    for ks in k.sumber_dana_list.select_related("sumber_dana"):
        for i in range(SLOT):
            pre = f"s{ks.pk}_{i}_"
            nom = (post.get(pre + "nominal") or "").strip()
            if not nom:
                continue
            nama = ks.sumber_dana.nama
            try:
                nominal = int(nom)
                if nominal <= 0:
                    raise ValueError
            except ValueError:
                galat.append(f"{nama}: nominal baris {i + 1} harus angka bulat lebih dari nol.")
                continue
            tindak = post.get(pre + "tindak", "")
            if tindak not in dict(LPJSisaDana.Tindak.choices):
                galat.append(f"{nama}: pilih tindak lanjut untuk baris {i + 1}.")
                continue
            kas = kas_sah.get(post.get(pre + "kas", ""))
            if kas is None:
                galat.append(f"{nama}: pilih kas/rekening untuk baris {i + 1}.")
                continue
            tujuan = tujuan_sah.get(post.get(pre + "tujuan", ""))
            if tindak != LPJSisaDana.Tindak.BAWA:
                tujuan = None
            baris.append({"sumber": ks, "nominal": nominal, "tindak_lanjut": tindak, "kas": kas,
                          "kegiatan_tujuan": tujuan,
                          "keterangan": (post.get(pre + "ket") or "").strip()[:250]})
    return baris, galat


@izin_required("susun_lpj")
def lpj_form(request, pk):
    k = _kegiatan(request, pk)
    lpj = _lpj(k)
    if lpj is None:
        messages.error(request, "LPJ belum dibuat.")
        return redirect("lpj_detail", pk=k.pk)
    if not lpj.bisa_diedit:
        messages.error(request, "LPJ sudah diajukan/disahkan sehingga tidak dapat diubah.")
        return redirect("lpj_detail", pk=k.pk)
    if not boleh_akses(request.user, k):
        messages.error(request, "Anda tidak terdaftar pada kegiatan ini.")
        return redirect("lpj_detail", pk=k.pk)

    ringkasan = lpj.ringkasan_pelaksanaan
    post = None
    if request.method == "POST":
        post = request.POST
        ringkasan = post.get("ringkasan", "").strip()
        baris, galat = _baca_sisa(k, post)
        if galat:
            for g in galat:
                messages.error(request, g)
        else:
            sebelum = snapshot(lpj)
            with transaction.atomic():
                lpj.ringkasan_pelaksanaan = ringkasan
                lpj.save()
                simpan_sisa(lpj, baris)
                catat(request, "ubah", "LPJ", lpj.pk, sebelum, snapshot(lpj), keterangan=k.kode)
            messages.success(request, "LPJ disimpan.")
            if post.get("simpan") == "ajukan":
                try:
                    jalankan_aksi_lpj(lpj.pk, "ajukan", request.user, "", request)
                    messages.success(request, "LPJ diajukan untuk diperiksa Bagian Keuangan.")
                except AlurError as e:
                    messages.error(request, f"LPJ belum dapat diajukan: {e}")
            return redirect("lpj_detail", pk=k.pk)
    return render(request, "core/lpj_form.html", {
        "k": k, "lpj": lpj, "ringkasan": ringkasan,
        "blok": _blok_sisa(k, lpj, post),
        "tindak_pilihan": LPJSisaDana.Tindak.choices,
        "kas_pilihan": KasRekening.objects.filter(aktif=True),
        "tujuan_pilihan": Kegiatan.objects.filter(status=Kegiatan.Status.AKTIF).exclude(pk=k.pk),
    })


@login_required
@require_POST
def lpj_aksi(request, pk):
    k = _kegiatan(request, pk)
    lpj = _lpj(k)
    aksi = request.POST.get("aksi", "")
    if lpj is None or aksi not in ATURAN:
        messages.error(request, "Aksi tidak dikenal.")
        return redirect("lpj_detail", pk=k.pk)
    try:
        jalankan_aksi_lpj(lpj.pk, aksi, request.user, request.POST.get("alasan", ""), request)
    except AlurError as e:
        messages.error(request, str(e))
        return redirect("lpj_detail", pk=k.pk)
    messages.success(request, f"Berhasil: {ATURAN[aksi]['label']}.")
    return redirect("lpj_detail", pk=k.pk)


@login_required
def lpj_pdf(request, pk):
    k = _kegiatan(request, pk)
    lpj = _lpj(k)
    if lpj is None:
        messages.error(request, "LPJ belum dibuat.")
        return redirect("lpj_detail", pk=k.pk)
    waktu = timezone.localtime().replace(tzinfo=None)
    isi = ke_pdf_dokumen(dokumen_lpj(k, lpj), ambil_kop(), request.user.nama_tampil, waktu)
    catat(request, "unduh_lpj", "LPJ", lpj.pk, None, None, keterangan=k.kode)
    resp = HttpResponse(isi, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="LPJ-{k.kode}.pdf"'
    return resp
