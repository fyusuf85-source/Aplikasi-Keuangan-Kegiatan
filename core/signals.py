from django.contrib.auth.signals import (
    user_logged_in, user_logged_out, user_login_failed,
)
from django.dispatch import receiver

from .audit import catat


@receiver(user_logged_in)
def _masuk(sender, request, user, **kwargs):
    catat(request, "masuk", "Pengguna", user.pk, keterangan="Login berhasil", user=user)


@receiver(user_logged_out)
def _keluar(sender, request, user, **kwargs):
    if user is not None:
        catat(request, "keluar", "Pengguna", user.pk, keterangan="Logout", user=user)


@receiver(user_login_failed)
def _gagal(sender, credentials, request=None, **kwargs):
    nama = (credentials or {}).get("username", "")
    catat(request, "login_gagal", "Pengguna",
          keterangan=f"Percobaan login gagal untuk username: {nama}")
