from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from .alur import AlurError
from .alur_pengeluaran import periksa_alokasi
from .berkas import BerkasError, MAKS_FILE_PER_TRANSAKSI, periksa_berkas
from .forms import GayaModelForm
from .forms_dana import MultipleFileField
from .models import Dokumen, KasRekening, KategoriBelanja, Pengeluaran


class PengeluaranForm(GayaModelForm):
    bukti = MultipleFileField(
        required=False, label="Tambah bukti pengeluaran (nota/kuitansi)",
        help_text="JPG, PNG, atau PDF. Maksimal 5 MB per file (foto besar diperkecil otomatis). "
                  "Boleh memilih beberapa file sekaligus.")
    hapus_dokumen = forms.ModelMultipleChoiceField(
        queryset=Dokumen.objects.none(), required=False,
        widget=forms.CheckboxSelectMultiple, label="Hapus lampiran yang sudah ada")

    class Meta:
        model = Pengeluaran
        fields = ["kategori", "penerima", "tanggal", "uraian", "nominal", "metode", "kas", "uang_muka"]
        widgets = {
            "tanggal": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "nominal": forms.NumberInput(attrs={"step": "1", "min": "1"}),
        }
        help_texts = {"nominal": "Isi angka saja tanpa titik/koma, contoh: 1500000."}

    def __init__(self, *args, kegiatan, **kwargs):
        super().__init__(*args, **kwargs)
        self.kegiatan = kegiatan
        ada = self.instance.pk
        self.fields["kategori"].queryset = KategoriBelanja.objects.filter(
            Q(aktif=True) | Q(pk=self.instance.kategori_id if ada else None))
        self.fields["kas"].queryset = KasRekening.objects.filter(
            Q(aktif=True) | Q(pk=self.instance.kas_id if ada else None))
        from .models import UangMuka
        self.fields["uang_muka"].required = False
        self.fields["uang_muka"].empty_label = "— tidak dari uang muka —"
        self.fields["uang_muka"].queryset = UangMuka.objects.filter(
            Q(kegiatan=kegiatan, status=UangMuka.Status.DISERAHKAN)
            | Q(pk=self.instance.uang_muka_id if ada else None))
        self.fields["uang_muka"].label_from_instance = lambda u: f"{u.nomor} · {u.penerima_nama}"
        self.fields["uang_muka"].help_text = "Pilih bila belanja ini dibayar dari uang muka yang sudah diserahkan."
        self.fields["hapus_dokumen"].queryset = Dokumen.objects.filter(
            objek_jenis="pengeluaran", objek_id=self.instance.pk) if ada else Dokumen.objects.none()
        self.fields["hapus_dokumen"].label_from_instance = lambda d: d.nama_asli
        if not ada:
            self.fields["tanggal"].initial = timezone.localdate()
        self.berkas_siap = []
        self.alokasi_siap = {}

        # Satu kolom pembagian per sumber dana kegiatan
        self.sumber_list = list(kegiatan.sumber_dana_list.select_related("sumber_dana"))
        sudah = {a.sumber_id: a.nominal for a in self.instance.alokasi.all()} if ada else {}
        nama_kolom = []
        for ks in self.sumber_list:
            nama = f"alokasi_{ks.pk}"
            teks = f"Dibebankan ke {ks.sumber_dana.nama}"
            if ks.terbatas:
                teks += " (dana terbatas)"
            self.fields[nama] = forms.IntegerField(
                required=False, min_value=0, label=teks, initial=sudah.get(ks.pk),
                widget=forms.NumberInput(attrs={"class": "form-control", "step": "1", "min": "0"}),
                help_text=("Jika hanya satu sumber dana, boleh dikosongkan (otomatis seluruhnya)."
                           if len(self.sumber_list) == 1 else
                           "Isi 0 atau kosongkan bila sumber ini tidak dipakai. Total harus sama dengan nominal."))
            nama_kolom.append(nama)
        urutan = ["kategori", "penerima", "tanggal", "uraian", "nominal", "metode", "kas", "uang_muka"] \
            + nama_kolom + ["bukti", "hapus_dokumen"]
        self.order_fields(urutan)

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
            self.add_error("tanggal", "Tanggal pengeluaran tidak boleh di masa depan.")
        metode, kas = data.get("metode"), data.get("kas")
        if metode and kas:
            if metode == Pengeluaran.Metode.TUNAI and kas.jenis != KasRekening.Jenis.TUNAI:
                self.add_error("kas", "Pembayaran tunai harus dari kas tunai.")
            if metode == Pengeluaran.Metode.TRANSFER and kas.jenis != KasRekening.Jenis.BANK:
                self.add_error("kas", "Pembayaran transfer harus dari rekening bank.")
        hapus = data.get("hapus_dokumen")
        ada = Dokumen.objects.filter(objek_jenis="pengeluaran",
                                     objek_id=self.instance.pk).count() if self.instance.pk else 0
        if ada - (len(hapus) if hapus else 0) + len(self.berkas_siap) > MAKS_FILE_PER_TRANSAKSI:
            self.add_error("bukti", f"Maksimal {MAKS_FILE_PER_TRANSAKSI} lampiran per pengeluaran.")

        nominal, kategori = data.get("nominal"), data.get("kategori")
        if nominal and kategori:
            if not self.sumber_list:
                raise ValidationError("Pasang dulu minimal satu sumber dana pada kegiatan ini.")
            alokasi = {ks: data.get(f"alokasi_{ks.pk}") or 0 for ks in self.sumber_list}
            if len(self.sumber_list) == 1 and not any(alokasi.values()):
                alokasi = {self.sumber_list[0]: nominal}
            try:
                self.alokasi_siap = periksa_alokasi(self.kegiatan, kategori, nominal, alokasi)
            except AlurError as e:
                self.add_error(None, str(e))
        return data
