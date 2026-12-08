from .permissions import izin_request


def umum(request):
    konteks = {"izin_saya": izin_request(request), "notif_belum": 0}
    pengguna = getattr(request, "user", None)
    if pengguna is not None and pengguna.is_authenticated:
        from .models import Notifikasi
        konteks["notif_belum"] = Notifikasi.objects.filter(
            pengguna=pengguna, dibaca=False).count()
    return konteks
