from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from . import forms as F
from .audit import catat, snapshot
from .master import MASTER
from .models import (
    AuditLog, KasRekening, KategoriBelanja, Pengguna, Peran, PeranIzin, SumberDana,
)
from .permissions import IZIN, TERKUNCI_ADMIN, izin_required


def _halaman(request, qs, per_halaman=20):
    paginator = Paginator(qs, per_halaman)
    halaman = paginator.get_page(request.GET.get("page"))
    q = request.GET.copy()
    q.pop("page", None)
    return halaman, q.urlencode()


# ------------------------------------------------------------ Masuk & beranda

BATAS_GAGAL_AKUN = 5      # gagal berturut-turut untuk satu username
BATAS_GAGAL_IP = 30       # gagal dari satu alamat IP
JEDA_KUNCI_MENIT = 15


def terkunci_login(request, username):
    """True bila terlalu banyak percobaan login gagal dalam 15 menit terakhir."""
    from datetime import timedelta
    from django.utils import timezone
    sejak = timezone.now() - timedelta(minutes=JEDA_KUNCI_MENIT)
    gagal = AuditLog.objects.filter(aksi="login_gagal", waktu__gte=sejak)
    if username:
        # Login berhasil sesudah gagal menghapus hitungan.
        berhasil = AuditLog.objects.filter(
            aksi="masuk", nama_pengguna=username, waktu__gte=sejak).order_by("-waktu").first()
        g = gagal.filter(keterangan=f"Percobaan login gagal untuk username: {username}")
        if berhasil:
            g = g.filter(waktu__gt=berhasil.waktu)
        if g.count() >= BATAS_GAGAL_AKUN:
            return True
    ip = request.META.get("REMOTE_ADDR")
    return bool(ip) and gagal.filter(alamat_ip=ip).count() >= BATAS_GAGAL_IP


class MasukView(LoginView):
    template_name = "core/login.html"
    authentication_form = F.FormLogin
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        nama = (request.POST.get("username") or "").strip()
        if terkunci_login(request, nama):
            form = self.authentication_form(request=request)  # kosong, tanpa memeriksa sandi
            catat(request, "login_dikunci", "Pengguna",
                  keterangan=f"Login diblokir sementara untuk username: {nama}")
            return self.render_to_response(self.get_context_data(form=form, dikunci=True))
        return super().post(request, *args, **kwargs)


class GantiSandiView(PasswordChangeView):
    template_name = "core/ganti_sandi.html"
    form_class = F.FormGantiSandi
    success_url = reverse_lazy("dashboard")

    def form_valid(self, form):
        respons = super().form_valid(form)
        catat(self.request, "ganti_sandi", "Pengguna", self.request.user.pk,
              keterangan="Mengganti kata sandi sendiri")
        messages.success(self.request, "Kata sandi berhasil diganti.")
        return respons


# ---------------------------------------------------------------- Data master

def _cfg(jenis):
    if jenis not in MASTER:
        raise Http404
    return MASTER[jenis]


@izin_required("kelola_master")
def master_list(request, jenis):
    cfg = _cfg(jenis)
    qs = cfg["model"].objects.all()
    q = request.GET.get("q", "").strip()
    if q:
        filter_q = Q()
        for kolom in cfg["cari"]:
            filter_q |= Q(**{f"{kolom}__icontains": q})
        qs = qs.filter(filter_q)
    status = request.GET.get("status", "")
    if status == "aktif":
        qs = qs.filter(aktif=True)
    elif status == "nonaktif":
        qs = qs.filter(aktif=False)
    halaman, qs_str = _halaman(request, qs)
    return render(request, "core/master_list.html", {
        "cfg": cfg, "jenis": jenis, "halaman": halaman, "qs": qs_str,
        "q": q, "status": status,
    })


@izin_required("kelola_master")
def master_form(request, jenis, pk=None):
    cfg = _cfg(jenis)
    obj = get_object_or_404(cfg["model"], pk=pk) if pk else None
    sebelum = snapshot(obj) if obj else None
    form = cfg["form"](request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            baru = form.save()
            catat(request, "ubah" if obj else "tambah",
                  cfg["model"]._meta.verbose_name, baru.pk, sebelum, snapshot(baru),
                  keterangan=str(baru))
        messages.success(request, f"{cfg['judul']} berhasil disimpan.")
        return redirect("master_list", jenis=jenis)
    return render(request, "core/master_form.html", {
        "cfg": cfg, "jenis": jenis, "form": form, "obj": obj,
    })


@izin_required("kelola_master")
@require_POST
def master_status(request, jenis, pk):
    cfg = _cfg(jenis)
    obj = get_object_or_404(cfg["model"], pk=pk)
    sebelum = snapshot(obj)
    obj.aktif = not obj.aktif
    obj.save()
    catat(request, "aktifkan" if obj.aktif else "nonaktifkan",
          cfg["model"]._meta.verbose_name, obj.pk, sebelum, snapshot(obj),
          keterangan=str(obj))
    messages.success(
        request, f"{obj} sekarang {'aktif' if obj.aktif else 'nonaktif'}.")
    return redirect("master_list", jenis=jenis)


# ------------------------------------------------------------------ Pengguna

@izin_required("kelola_pengguna")
def pengguna_list(request):
    qs = Pengguna.objects.order_by("username")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(first_name__icontains=q)
                       | Q(last_name__icontains=q) | Q(jabatan__icontains=q))
    halaman, qs_str = _halaman(request, qs)
    return render(request, "core/pengguna_list.html",
                  {"halaman": halaman, "qs": qs_str, "q": q})


@izin_required("kelola_pengguna")
def pengguna_form(request, pk=None):
    obj = get_object_or_404(Pengguna, pk=pk) if pk else None
    sebelum = snapshot(obj) if obj else None
    form = F.PenggunaForm(request.POST or None, instance=obj,
                          pengguna_login=request.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            baru = form.save()
            ket = "Kata sandi diganti oleh administrator" if (
                form.cleaned_data.get("password1")) else baru.username
            catat(request, "ubah" if obj else "tambah", "Pengguna", baru.pk,
                  sebelum, snapshot(baru), keterangan=ket)
        messages.success(request, "Data pengguna berhasil disimpan.")
        return redirect("pengguna_list")
    return render(request, "core/pengguna_form.html", {"form": form, "obj": obj})


@izin_required("kelola_pengguna")
@require_POST
def pengguna_status(request, pk):
    obj = get_object_or_404(Pengguna, pk=pk)
    if obj.pk == request.user.pk:
        messages.error(request, "Anda tidak dapat menonaktifkan akun Anda sendiri.")
        return redirect("pengguna_list")
    if obj.is_active and obj.peran == Peran.ADMIN:
        masih_ada = (Pengguna.objects.filter(peran=Peran.ADMIN, is_active=True)
                     .exclude(pk=obj.pk).exists())
        if not masih_ada:
            messages.error(
                request, "Harus selalu ada minimal satu Administrator yang aktif.")
            return redirect("pengguna_list")
    sebelum = snapshot(obj)
    obj.is_active = not obj.is_active
    obj.save()
    catat(request, "aktifkan" if obj.is_active else "nonaktifkan", "Pengguna",
          obj.pk, sebelum, snapshot(obj), keterangan=obj.username)
    messages.success(
        request, f"Akun {obj.username} sekarang {'aktif' if obj.is_active else 'nonaktif'}.")
    return redirect("pengguna_list")


# ----------------------------------------------------------------- Hak akses

def _peta_izin():
    peta = {}
    for peran, izin in PeranIzin.objects.values_list("peran", "izin"):
        peta.setdefault(peran, []).append(izin)
    return {p: sorted(v) for p, v in peta.items()}


@izin_required("kelola_pengguna")
def hak_akses(request):
    if request.method == "POST":
        dipilih = set(request.POST.getlist("izin"))
        sebelum = _peta_izin()
        with transaction.atomic():
            PeranIzin.objects.all().delete()
            baru = []
            for peran, _label in Peran.choices:
                for kode, _ket, _kel in IZIN:
                    terkunci = peran == Peran.ADMIN and kode in TERKUNCI_ADMIN
                    if terkunci or f"{peran}|{kode}" in dipilih:
                        baru.append(PeranIzin(peran=peran, izin=kode))
            PeranIzin.objects.bulk_create(baru)
            catat(request, "ubah_hak_akses", "Hak akses",
                  sebelum={"izin": sebelum}, sesudah={"izin": _peta_izin()},
                  keterangan="Mengubah matriks hak akses")
        messages.success(request, "Hak akses berhasil disimpan.")
        return redirect("hak_akses")

    saat_ini = set(PeranIzin.objects.values_list("peran", "izin"))
    baris = []
    for kode, ket, kelompok in IZIN:
        sel = []
        for peran, _label in Peran.choices:
            terkunci = peran == Peran.ADMIN and kode in TERKUNCI_ADMIN
            sel.append({
                "nilai": f"{peran}|{kode}",
                "centang": terkunci or (peran, kode) in saat_ini,
                "terkunci": terkunci,
            })
        baris.append({"ket": ket, "kelompok": kelompok, "sel": sel})
    return render(request, "core/hak_akses.html",
                  {"baris": baris, "daftar_peran": Peran.choices})


# --------------------------------------------------------------- Log aktivitas

def _tanggal(teks):
    try:
        return datetime.strptime(teks, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


@izin_required("lihat_audit")
def audit_list(request):
    qs = AuditLog.objects.all()
    pengguna = request.GET.get("pengguna", "")
    aksi = request.GET.get("aksi", "")
    dari = _tanggal(request.GET.get("dari"))
    sampai = _tanggal(request.GET.get("sampai"))
    if pengguna:
        qs = qs.filter(nama_pengguna=pengguna)
    if aksi:
        qs = qs.filter(aksi=aksi)
    if dari:
        qs = qs.filter(waktu__date__gte=dari)
    if sampai:
        qs = qs.filter(waktu__date__lte=sampai)
    halaman, qs_str = _halaman(request, qs, 30)
    return render(request, "core/audit_list.html", {
        "halaman": halaman, "qs": qs_str,
        "pilihan_pengguna": (AuditLog.objects.exclude(nama_pengguna="")
                             .values_list("nama_pengguna", flat=True)
                             .distinct().order_by("nama_pengguna")),
        "pilihan_aksi": AuditLog.objects.values_list("aksi", flat=True)
                        .distinct().order_by("aksi"),
        "f_pengguna": pengguna, "f_aksi": aksi,
        "f_dari": request.GET.get("dari", ""),
        "f_sampai": request.GET.get("sampai", ""),
    })
