from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.core.exceptions import ValidationError

from .models import (
    JenisKegiatan, KasRekening, KategoriBelanja, Pengguna, Peran, SeksiKegiatan, SumberDana,
    UnitBidang,
)


class GayaMixin:
    """Memberi tampilan Bootstrap pada semua kolom formulir."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in self.fields.values():
            w = f.widget
            if isinstance(w, forms.CheckboxSelectMultiple):
                continue
            if isinstance(w, forms.CheckboxInput):
                w.attrs["class"] = "form-check-input"
            elif isinstance(w, (forms.Select, forms.SelectMultiple)):
                w.attrs["class"] = "form-select"
            else:
                w.attrs["class"] = "form-control"
            if isinstance(w, forms.Textarea):
                w.attrs.setdefault("rows", 3)


class GayaModelForm(GayaMixin, forms.ModelForm):
    pass


class FormLogin(GayaMixin, AuthenticationForm):
    pass


class FormGantiSandi(GayaMixin, PasswordChangeForm):
    pass


# ------------------------------------------------------------------ Pengguna

class PenggunaForm(GayaModelForm):
    password1 = forms.CharField(
        label="Kata sandi", required=False, strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Minimal 8 karakter, tidak terlalu umum, tidak hanya angka.")
    password2 = forms.CharField(
        label="Ulangi kata sandi", required=False, strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    class Meta:
        model = Pengguna
        fields = ["username", "first_name", "last_name", "email", "jabatan",
                  "peran", "is_active"]
        labels = {
            "username": "Nama pengguna (untuk login)",
            "first_name": "Nama depan",
            "last_name": "Nama belakang",
            "email": "Email",
            "is_active": "Akun aktif",
        }

    def __init__(self, *args, pengguna_login=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.milik_sendiri = bool(
            pengguna_login and self.instance.pk and self.instance.pk == pengguna_login.pk
        )
        if self.instance.pk:
            self.fields["password1"].label = "Kata sandi baru (kosongkan jika tidak diganti)"
        if self.milik_sendiri:
            # Agar tidak mengunci diri sendiri; kata sandi sendiri diganti lewat menu khusus.
            self.fields["peran"].disabled = True
            self.fields["is_active"].disabled = True
            del self.fields["password1"]
            del self.fields["password2"]

    def clean(self):
        data = super().clean()
        if not self.milik_sendiri:
            p1, p2 = data.get("password1"), data.get("password2")
            if not self.instance.pk and not p1:
                self.add_error("password1", "Kata sandi wajib diisi untuk akun baru.")
            if p1 or p2:
                if p1 != p2:
                    self.add_error("password2", "Kedua kata sandi tidak sama.")
                else:
                    try:
                        password_validation.validate_password(p1, self.instance)
                    except ValidationError as e:
                        self.add_error("password1", e)
        if self.instance.pk:
            lama = Pengguna.objects.get(pk=self.instance.pk)
            if (lama.peran == Peran.ADMIN and lama.is_active
                    and (data.get("peran") != Peran.ADMIN or not data.get("is_active"))):
                masih_ada = (Pengguna.objects
                             .filter(peran=Peran.ADMIN, is_active=True)
                             .exclude(pk=lama.pk).exists())
                if not masih_ada:
                    raise ValidationError(
                        "Harus selalu ada minimal satu Administrator yang aktif.")
        return data

    def save(self, commit=True):
        pengguna = super().save(commit=False)
        sandi = self.cleaned_data.get("password1")
        if sandi:
            pengguna.set_password(sandi)
        elif not pengguna.pk:
            pengguna.set_unusable_password()
        if commit:
            pengguna.save()
        return pengguna


# --------------------------------------------------------------- Data master

class UnitBidangForm(GayaModelForm):
    class Meta:
        model = UnitBidang
        fields = ["nama", "aktif"]


class JenisKegiatanForm(GayaModelForm):
    class Meta:
        model = JenisKegiatan
        fields = ["nama", "aktif"]


class KategoriBelanjaForm(GayaModelForm):
    class Meta:
        model = KategoriBelanja
        fields = ["kode", "kode_akun", "nama", "cakupan", "aktif"]


class SeksiKegiatanForm(GayaModelForm):
    class Meta:
        model = SeksiKegiatan
        fields = ["nama", "aktif"]


class KasRekeningForm(GayaModelForm):
    class Meta:
        model = KasRekening
        fields = ["kode", "nama", "jenis", "nama_bank", "nomor_rekening",
                  "saldo_awal", "aktif"]
        help_texts = {
            "saldo_awal": "Isi angka saja tanpa titik/koma, contoh: 1500000.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from .keuangan import kas_punya_transaksi
        if self.instance.pk and kas_punya_transaksi(self.instance):
            self.fields["saldo_awal"].disabled = True
            self.fields["jenis"].disabled = True
            self.fields["saldo_awal"].help_text = (
                "Tidak dapat diubah karena kas/rekening ini sudah dipakai transaksi. "
                "Selisih saldo ditangani lewat Rekonsiliasi.")


class SumberDanaForm(GayaModelForm):
    class Meta:
        model = SumberDana
        fields = ["kode", "nama", "kategori", "pemberi", "keterangan",
                  "jenis_penggunaan", "kategori_diizinkan", "aktif"]
        widgets = {"kategori_diizinkan": forms.CheckboxSelectMultiple}
        help_texts = {
            "kategori_diizinkan": "Hanya dipakai jika karakteristik penggunaan = "
                                  "peruntukan khusus. Sistem akan menolak pengeluaran "
                                  "di luar kategori yang dipilih.",
        }

    def clean(self):
        data = super().clean()
        if data.get("jenis_penggunaan") == SumberDana.Jenis.TERBATAS:
            if not data.get("kategori_diizinkan"):
                self.add_error(
                    "kategori_diizinkan",
                    "Pilih minimal satu kategori belanja yang diizinkan untuk dana terbatas.")
        elif "jenis_penggunaan" in data:
            data["kategori_diizinkan"] = KategoriBelanja.objects.none()
        return data
