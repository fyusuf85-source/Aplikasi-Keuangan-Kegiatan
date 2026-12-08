from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from .berkas import BerkasError, MAKS_FILE_PER_TRANSAKSI, periksa_berkas
from .forms import GayaMixin, GayaModelForm
from .models import Dokumen, KasRekening, KegiatanSumberDana, Penerimaan, SumberDana


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": "image/jpeg,image/png,application/pdf"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        satu = super().clean
        if isinstance(data, (list, tuple)):
            return [satu(d, initial) for d in data if d]
        return [satu(data, initial)] if data else []


def _tanggal():
    return forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


# ------------------------------------------------ Sumber dana per kegiatan

class PasangSumberForm(GayaMixin, forms.Form):
    sumber_dana = forms.ModelChoiceField(queryset=SumberDana.objects.none(),
                                         label="Sumber dana")
    rencana_nominal = forms.IntegerField(
        label="Rencana nominal (Rp)", min_value=0, initial=0, required=False,
        help_text="Perkiraan dana yang akan diterima dari sumber ini. Boleh 0 jika belum pasti.")

    def __init__(self, *args, kegiatan, **kwargs):
        super().__init__(*args, **kwargs)
        sudah = KegiatanSumberDana.objects.filter(kegiatan=kegiatan).values_list(
            "sumber_dana_id", flat=True)
        self.fields["sumber_dana"].queryset = (
            SumberDana.objects.filter(aktif=True).exclude(pk__in=list(sudah)))
        self.fields["sumber_dana"].label_from_instance = (
            lambda s: f"{s.kode} - {s.nama}" + (" (dana terbatas)" if s.jenis_penggunaan == "terbatas" else ""))

    def clean_rencana_nominal(self):
        return self.cleaned_data.get("rencana_nominal") or 0


class RencanaForm(GayaMixin, forms.Form):
    rencana_nominal = forms.IntegerField(label="Rencana nominal (Rp)", min_value=0)


# ------------------------------------------------------------------ Penerimaan

class PenerimaanForm(GayaModelForm):
    bukti = MultipleFileField(
        required=False,
        label="Tambah bukti penerimaan",
        help_text="JPG, PNG, atau PDF. Maksimal 5 MB per file (foto yang lebih besar diperkecil "
                  "otomatis). Boleh memilih beberapa file sekaligus.")
    hapus_dokumen = forms.ModelMultipleChoiceField(
        queryset=Dokumen.objects.none(), required=False,
        widget=forms.CheckboxSelectMultiple, label="Hapus lampiran yang sudah ada")

    class Meta:
        model = Penerimaan
        fields = ["sumber", "pemberi", "tanggal", "uraian", "nominal", "metode", "kas"]
        widgets = {
            "tanggal": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "nominal": forms.NumberInput(attrs={"step": "1", "min": "1"}),
        }
        help_texts = {
            "pemberi": "Kosongkan untuk memakai nama pemberi pada sumber dana.",
            "nominal": "Isi angka saja tanpa titik/koma, contoh: 2500000.",
        }

    def __init__(self, *args, kegiatan, **kwargs):
        super().__init__(*args, **kwargs)
        self.kegiatan = kegiatan
        ada = self.instance.pk
        self.fields["sumber"].queryset = KegiatanSumberDana.objects.filter(
            kegiatan=kegiatan).select_related("sumber_dana")
        self.fields["sumber"].label_from_instance = lambda ks: f"{ks.sumber_dana.kode} - {ks.sumber_dana.nama}"
        self.fields["kas"].queryset = KasRekening.objects.filter(
            Q(aktif=True) | Q(pk=self.instance.kas_id if ada else None))
        self.fields["pemberi"].required = False
        self.fields["hapus_dokumen"].queryset = Dokumen.objects.filter(
            objek_jenis="penerimaan", objek_id=self.instance.pk) if ada else Dokumen.objects.none()
        self.fields["hapus_dokumen"].label_from_instance = lambda d: d.nama_asli
        if not ada:
            self.fields["tanggal"].initial = timezone.localdate()
        self.berkas_siap = []

    def clean_bukti(self):
        berkas = self.cleaned_data.get("bukti") or []
        galat, siap = [], []
        for f in berkas:
            try:
                siap.append(periksa_berkas(f))
            except BerkasError as e:
                galat.append(str(e))
        if galat:
            raise ValidationError(galat)
        self.berkas_siap = siap
        return berkas

    def clean(self):
        data = super().clean()
        tanggal = data.get("tanggal")
        if tanggal and tanggal > timezone.localdate():
            self.add_error("tanggal", "Tanggal penerimaan tidak boleh di masa depan.")
        metode, kas = data.get("metode"), data.get("kas")
        if metode and kas:
            if metode == Penerimaan.Metode.TUNAI and kas.jenis != KasRekening.Jenis.TUNAI:
                self.add_error("kas", "Penerimaan tunai harus masuk ke kas tunai.")
            if metode == Penerimaan.Metode.TRANSFER and kas.jenis != KasRekening.Jenis.BANK:
                self.add_error("kas", "Penerimaan transfer harus masuk ke rekening bank.")
        if not (data.get("pemberi") or "").strip():
            sumber = data.get("sumber")
            if sumber:
                data["pemberi"] = sumber.sumber_dana.pemberi or sumber.sumber_dana.nama
        hapus = data.get("hapus_dokumen")
        ada = Dokumen.objects.filter(objek_jenis="penerimaan",
                                     objek_id=self.instance.pk).count() if self.instance.pk else 0
        total = ada - (len(hapus) if hapus else 0) + len(self.berkas_siap)
        if total > MAKS_FILE_PER_TRANSAKSI:
            self.add_error("bukti", f"Maksimal {MAKS_FILE_PER_TRANSAKSI} lampiran per penerimaan.")
        return data


# ---------------------------------------------------------- Kas & rekonsiliasi

class TransferForm(GayaMixin, forms.Form):
    tanggal = forms.DateField(label="Tanggal", widget=_tanggal())
    dari_kas = forms.ModelChoiceField(queryset=KasRekening.objects.none(), label="Dari kas/rekening")
    ke_kas = forms.ModelChoiceField(queryset=KasRekening.objects.none(), label="Ke kas/rekening")
    nominal = forms.IntegerField(label="Nominal (Rp)", min_value=1)
    keterangan = forms.CharField(label="Keterangan", max_length=250)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aktif = KasRekening.objects.filter(aktif=True)
        self.fields["dari_kas"].queryset = aktif
        self.fields["ke_kas"].queryset = aktif
        self.fields["tanggal"].initial = timezone.localdate()

    def clean(self):
        data = super().clean()
        if data.get("dari_kas") and data.get("ke_kas") and data["dari_kas"] == data["ke_kas"]:
            self.add_error("ke_kas", "Kas tujuan harus berbeda dari kas asal.")
        if data.get("tanggal") and data["tanggal"] > timezone.localdate():
            self.add_error("tanggal", "Tanggal tidak boleh di masa depan.")
        return data


class RekonsiliasiForm(GayaMixin, forms.Form):
    saldo_nyata = forms.IntegerField(
        label="Saldo nyata (Rp)", min_value=0,
        help_text="Hitung uang tunai di tangan, atau lihat saldo di buku/aplikasi bank.")
    catatan = forms.CharField(label="Catatan", required=False,
                              widget=forms.Textarea(attrs={"rows": 2}))


class AlasanForm(GayaMixin, forms.Form):
    alasan = forms.CharField(label="Alasan pembatalan", max_length=300, min_length=3)
