"""Halaman uang muka dan unduhan kwitansi (PDF)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .alur import AlurError, boleh_akses
from .alur_pencairan import adalah_bendahara
from .alur_uang_muka import (
    ATURAN, aksi_tersedia, buat_uang_muka, jalankan_aksi_uang_muka, masalah_pengajuan,
    ringkasan_belanja,
)
from .audit import catat, snapshot
from .ekspor import ke_pdf_dokumen, ke_pdf_kwitansi
from .forms_kegiatan import UangMukaForm
from .keuangan import dana_cair, hitung_dipakai
from .kwitansi import (
    dokumen_laporan_uang_muka, kwitansi_pencairan, kwitansi_pengeluaran, kwitansi_uang_muka,
)
from .laporan import ambil_kop
from .models import Pencairan, Pengeluaran, RiwayatPersetujuan, UangMuka
from .permissions import izin_request
from .views_dana import _kegiatan, _tanggal


def _um(request, pk):
    um = get_object_or_404(UangMuka.objects.select_related(
        "kegiatan", "kegiatan__ketua", "dibuat_oleh", "diajukan_oleh", "disetujui_oleh",
        "selesai_oleh"), pk=pk)
    if not boleh_akses(request.user, um.kegiatan):
        raise Http404
    return um


def _pdf(request, isi, nama, objek, objek_id, ket):
    catat(request, "unduh_pdf", objek, objek_id, None, None, keterangan=ket)
    resp = HttpResponse(isi, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="{nama}.pdf"'
    return resp


@login_required
def uang_muka_list(request, pk):
    k = _kegiatan(request, pk)
    izin = izin_request(request)
    dc = dana_cair(k)
    return render(request, "core/uang_muka_list.html", {
        "k": k, "daftar": k.uang_muka_list.all(), "dc": dc,
        "bisa_buat": ("kelola_uang_muka" in izin and adalah_bendahara(request.user, k)
                      and not k.terkunci),
        "terlambat": [x for x in k.uang_muka_list.all() if x.terlambat],
    })


@login_required
def uang_muka_form(request, pk=None, kegiatan_pk=None):
    if pk:
        um = _um(request, pk)
        k = um.kegiatan
    else:
        um, k = None, _kegiatan(request, kegiatan_pk)
    if "kelola_uang_muka" not in izin_request(request) or not adalah_bendahara(request.user, k):
        messages.error(request, "Hanya Bendahara Kegiatan yang dapat membuat/mengubah uang muka.")
        return redirect("uang_muka_list", pk=k.pk)
    if k.terkunci:
        messages.error(request, "Kegiatan sudah selesai dan terkunci.")
        return redirect("uang_muka_list", pk=k.pk)
    if um is not None and not um.bisa_diedit:
        messages.error(request, "Uang muka yang sudah diajukan tidak dapat diubah.")
        return redirect("uang_muka_detail", pk=um.pk)
    form = UangMukaForm(request.POST or None, instance=um)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            if um is None:
                um = buat_uang_muka(k, request.user, d["penerima_nama"], d["penerima_keterangan"],
                                    d["nominal"], d["keperluan"])
                messages.success(request, f"Uang muka {um.nomor} disimpan sebagai draft.")
            else:
                sebelum = snapshot(um)
                um = form.save()
                catat(request, "ubah", "UangMuka", um.pk, sebelum, snapshot(um), keterangan=um.nomor)
                messages.success(request, "Uang muka diperbarui.")
        except AlurError as e:
            messages.error(request, str(e))
            return redirect("uang_muka_list", pk=k.pk)
        return redirect("uang_muka_detail", pk=um.pk)
    return render(request, "core/uang_muka_form.html", {"k": k, "um": um, "form": form})


@login_required
def uang_muka_detail(request, pk):
    um = _um(request, pk)
    k = um.kegiatan
    aksi = aksi_tersedia(um, request.user)
    n_ok, total, n_belum = ringkasan_belanja(um)
    status_masalah = ("draft", "dikembalikan", "diajukan", "disetujui")
    return render(request, "core/uang_muka_detail.html", {
        "um": um, "k": k, "aksi": aksi,
        "masalah": masalah_pengajuan(um) if um.status in status_masalah else [],
        "bisa_edit": (um.bisa_diedit and "kelola_uang_muka" in izin_request(request)
                      and adalah_bendahara(request.user, k) and not k.terkunci),
        "belanja": um.pengeluaran_list.select_related("kategori"),
        "n_ok": n_ok, "total": total, "n_belum": n_belum, "selisih": um.nominal - total,
        "perlu_konfirmasi": any(a["kode"] == "laporkan" for a in aksi),
        "bisa_belanja": (um.status == UangMuka.Status.DISERAHKAN
                         and adalah_bendahara(request.user, k) and not k.terkunci),
        "hari_ini": timezone.localdate().isoformat(),
        "riwayat": RiwayatPersetujuan.objects.filter(jenis_objek="uang_muka", objek_id=um.pk),
    })


@login_required
@require_POST
def uang_muka_aksi(request, pk):
    um = _um(request, pk)
    aksi = request.POST.get("aksi", "")
    try:
        jalankan_aksi_uang_muka(
            um.pk, aksi, request.user, request.POST.get("alasan", ""), request,
            tanggal=_tanggal(request.POST.get("tanggal")),
            konfirmasi=request.POST.get("konfirmasi") == "1",
            catatan=request.POST.get("catatan", ""))
    except AlurError as e:
        messages.error(request, str(e))
        return redirect("uang_muka_detail", pk=um.pk)
    messages.success(request, f"Berhasil: {ATURAN[aksi]['label']}.")
    return redirect("uang_muka_detail", pk=um.pk)


@login_required
def uang_muka_kwitansi(request, pk):
    um = _um(request, pk)
    if um.status in ("draft", "diajukan", "dikembalikan"):
        messages.error(request, "Kwitansi tersedia setelah uang muka disetujui Ketua Panitia.")
        return redirect("uang_muka_detail", pk=um.pk)
    isi = ke_pdf_kwitansi(kwitansi_uang_muka(um), ambil_kop(), request.user.nama_tampil)
    return _pdf(request, isi, f"Kwitansi-{um.nomor}", "UangMuka", um.pk, um.nomor)


@login_required
def uang_muka_laporan(request, pk):
    um = _um(request, pk)
    if um.status not in ("dilaporkan", "selesai"):
        messages.error(request, "Laporan tersedia setelah pertanggungjawaban diajukan.")
        return redirect("uang_muka_detail", pk=um.pk)
    isi = ke_pdf_dokumen(dokumen_laporan_uang_muka(um), ambil_kop(), request.user.nama_tampil,
                         timezone.localtime().replace(tzinfo=None))
    return _pdf(request, isi, f"Laporan-{um.nomor}", "UangMuka", um.pk, f"laporan {um.nomor}")


@login_required
def pengeluaran_kwitansi(request, pk):
    p = get_object_or_404(Pengeluaran.objects.select_related(
        "kegiatan", "kegiatan__ketua", "kategori", "kas", "dibuat_oleh", "disetujui_oleh",
        "diverifikasi_oleh", "uang_muka"), pk=pk)
    if not boleh_akses(request.user, p.kegiatan):
        raise Http404
    if p.status != Pengeluaran.Status.TERVERIFIKASI:
        messages.error(request, "Kwitansi hanya untuk pengeluaran yang sudah disetujui.")
        return redirect("pengeluaran_detail", pk=p.pk)
    isi = ke_pdf_kwitansi(kwitansi_pengeluaran(p), ambil_kop(), request.user.nama_tampil)
    return _pdf(request, isi, f"Kwitansi-{p.nomor_bukti}", "Pengeluaran", p.pk, p.nomor_bukti)


@login_required
def pencairan_kwitansi(request, pk):
    c = get_object_or_404(Pencairan.objects.select_related(
        "kegiatan", "kegiatan__ketua", "dibuat_oleh", "dicairkan_oleh", "disetujui_oleh", "kas"), pk=pk)
    if not boleh_akses(request.user, c.kegiatan):
        raise Http404
    if c.status != Pencairan.Status.DICAIRKAN:
        messages.error(request, "Tanda terima tersedia setelah dana dicairkan.")
        return redirect("pencairan_detail", pk=c.pk)
    isi = ke_pdf_kwitansi(kwitansi_pencairan(c), ambil_kop(), request.user.nama_tampil)
    return _pdf(request, isi, f"TandaTerima-{c.nomor}", "Pencairan", c.pk, c.nomor)
