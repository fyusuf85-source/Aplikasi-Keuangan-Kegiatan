from datetime import date

from django import forms
from django.db.models import Q
from django.forms import inlineformset_factory

from .forms import GayaMixin, GayaModelForm
from .models import (
    RAB, JenisKegiatan, Kegiatan, KegiatanPanitia, KategoriBelanja, Pencairan, Pengguna, Peran, UangMuka,
    RABItem, SeksiKegiatan, TutupBuku, UnitBidang,
)


class KegiatanForm(GayaModelForm):
    class Meta:
        model = Kegiatan
        fields = ["nama", "jenis", "unit", "ketua", "penanggung_jawab",
                  "tanggal_mulai", "tanggal_selesai", "lokasi", "deskripsi",
                  "tahun_anggaran"]
        widgets = {
            "tanggal_mulai": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "tanggal_selesai": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }
        help_texts = {
            "tahun_anggaran": "Dipakai pada kode kegiatan, sehingga tidak dapat diubah setelah disimpan.",
            "penanggung_jawab": "Nama pejabat/pihak yang bertanggung jawab (boleh belum punya akun).",
        }

    def __init__(self, *args, pengguna_login=None, **kwargs):
        super().__init__(*args, **kwargs)
        ada = self.instance.pk
        self.fields["jenis"].queryset = JenisKegiatan.objects.filter(
            Q(aktif=True) | Q(pk=self.instance.jenis_id if ada else None))
        self.fields["unit"].queryset = UnitBidang.objects.filter(
            Q(aktif=True) | Q(pk=self.instance.unit_id if ada else None))
        self.fields["ketua"].queryset = Pengguna.objects.filter(
            Q(is_active=True, peran=Peran.PANITIA)
            | Q(pk=self.instance.ketua_id if ada else None)).order_by("first_name", "username")
        self.fields["ketua"].label_from_instance = lambda u: f"{u.nama_tampil} ({u.username})"
        if ada:
            self.fields["tahun_anggaran"].disabled = True
        else:
            self.fields["tahun_anggaran"].initial = date.today().year
            if pengguna_login is not None and pengguna_login.peran == Peran.PANITIA:
                self.fields["ketua"].initial = pengguna_login.pk

    def clean_tahun_anggaran(self):
        tahun = self.cleaned_data["tahun_anggaran"]
        if not self.instance.pk and TutupBuku.objects.filter(tahun=tahun, aktif=True).exists():
            raise forms.ValidationError(
                f"Buku tahun anggaran {tahun} sudah ditutup. Kegiatan baru tidak dapat dibuat pada tahun itu.")
        return tahun

    def clean(self):
        data = super().clean()
        mulai, selesai = data.get("tanggal_mulai"), data.get("tanggal_selesai")
        if mulai and selesai and selesai < mulai:
            self.add_error("tanggal_selesai",
                           "Tanggal selesai tidak boleh sebelum tanggal mulai.")
        return data


class AnggotaPanitiaForm(GayaMixin, forms.Form):
    pengguna = forms.ModelChoiceField(queryset=Pengguna.objects.none(), label="Anggota")
    jabatan_panitia = forms.CharField(label="Jabatan dalam panitia", max_length=100,
                                      required=False)
    bendahara = forms.BooleanField(label="Bendahara kegiatan", required=False)

    def __init__(self, *args, kegiatan, **kwargs):
        super().__init__(*args, **kwargs)
        sudah = KegiatanPanitia.objects.filter(kegiatan=kegiatan).values_list("pengguna_id", flat=True)
        self.fields["pengguna"].queryset = (
            Pengguna.objects.filter(is_active=True, peran=Peran.PANITIA)
            .exclude(pk__in=list(sudah)).exclude(pk=kegiatan.ketua_id)
            .order_by("first_name", "username"))
        self.fields["pengguna"].label_from_instance = lambda u: f"{u.nama_tampil} ({u.username})"


class RABItemForm(GayaModelForm):
    seksi = forms.ChoiceField(required=False, label="Seksi/bidang", choices=[("", "— pilih seksi —")])

    class Meta:
        model = RABItem
        fields = ["kategori", "seksi", "uraian", "volume", "satuan", "harga_satuan", "keterangan"]
        widgets = {
            "volume": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
            "harga_satuan": forms.NumberInput(attrs={"step": "1", "min": "0"}),
            "satuan": forms.TextInput(attrs={"list": "daftar-satuan"}),
            "keterangan": forms.TextInput(attrs={"placeholder": "mis. 2 hari x 50 orang"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        pk_lama = self.instance.kategori_id if self.instance.pk else None
        self.fields["kategori"].queryset = KategoriBelanja.objects.filter(
            (Q(aktif=True) & ~Q(kode="K99")) | Q(pk=pk_lama))
        self.fields["kategori"].empty_label = "— pilih —"
        self.fields["kategori"].label_from_instance = lambda k: k.nama_akun
        # Seksi baku dari Data Master; nilai lama yang tidak ada di daftar tetap dipertahankan.
        pilihan = list(SeksiKegiatan.objects.filter(aktif=True).values_list("nama", flat=True))
        lama = self.instance.seksi if self.instance.pk else ""
        if lama and lama not in pilihan:
            pilihan.append(lama)
        self.fields["seksi"].choices = [("", "— pilih seksi —")] + [(n, n) for n in pilihan]


RABItemFormSet = inlineformset_factory(
    RAB, RABItem, form=RABItemForm, extra=0, can_delete=True)


class CatatanRABForm(GayaModelForm):
    class Meta:
        model = RAB
        fields = ["persen_tak_terduga", "catatan"]
        labels = {"catatan": "Catatan RAB (opsional)"}


class PencairanForm(GayaModelForm):
    class Meta:
        model = Pencairan
        fields = ["nominal", "tanggal_dibutuhkan", "keperluan"]
        widgets = {
            "tanggal_dibutuhkan": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "keperluan": forms.Textarea(attrs={"rows": 4}),
        }
        help_texts = {"nominal": "Jumlah dana yang diminta pada tahap ini (Rupiah, tanpa titik).",
                      "keperluan": "Rencana penggunaan dana pada tahap ini."}

    def clean_nominal(self):
        n = self.cleaned_data["nominal"]
        if n <= 0:
            raise forms.ValidationError("Nominal harus lebih dari nol.")
        return n


class UangMukaForm(GayaModelForm):
    class Meta:
        model = UangMuka
        fields = ["penerima_nama", "penerima_keterangan", "nominal", "keperluan"]
        widgets = {"keperluan": forms.Textarea(attrs={"rows": 3})}
        help_texts = {
            "penerima_nama": "Nama orang yang menerima uang muka (boleh pihak tanpa akun aplikasi).",
            "nominal": "Rupiah, tanpa titik/koma.",
            "keperluan": "Untuk belanja/kebutuhan apa uang muka ini diberikan.",
        }

    def clean_nominal(self):
        n = self.cleaned_data["nominal"]
        if n <= 0:
            raise forms.ValidationError("Nominal harus lebih dari nol.")
        return n
