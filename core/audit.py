"""Pencatatan aktivitas (audit trail)."""
from .models import AuditLog

KOLOM_DIABAIKAN = {"password", "last_login", "dibuat", "diubah"}


def snapshot(obj):
    """Potret isi sebuah data (untuk dibandingkan sebelum/sesudah)."""
    data = {}
    for f in obj._meta.fields:
        if f.name in KOLOM_DIABAIKAN:
            continue
        nilai = getattr(obj, f.attname)
        data[f.name] = None if nilai is None else str(nilai)
    if obj.pk:
        for m in obj._meta.many_to_many:
            data[m.name] = sorted(str(x) for x in getattr(obj, m.name).all())
    return data


def _ip(request):
    if request is None:
        return None
    return request.META.get("REMOTE_ADDR") or None


def catat(request, aksi, objek, objek_id="", sebelum=None, sesudah=None,
          keterangan="", user=None):
    if user is None and request is not None:
        pengguna = getattr(request, "user", None)
        if pengguna is not None and pengguna.is_authenticated:
            user = pengguna
    AuditLog.objects.create(
        pengguna=user,
        nama_pengguna=user.username if user else "",
        aksi=aksi,
        objek=objek,
        objek_id=str(objek_id),
        data_sebelum=sebelum,
        data_sesudah=sesudah,
        keterangan=keterangan[:300],
        alamat_ip=_ip(request),
    )
