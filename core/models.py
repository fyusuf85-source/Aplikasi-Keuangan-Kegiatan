import os
import uuid
from decimal import ROUND_HALF_UP, Decimal

from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import IntegrityError, models, transaction
from django.db.models import Sum
from django.utils import timezone


class Peran(models.TextChoices):
    ADMIN = "administrator", "Administrator"
    PANITIA = "panitia", "Panitia Kegiatan"
    KEUANGAN = "keuangan", "Bagian Keuangan"
    PIMPINAN = "pimpinan", "Pimpinan"


class Pengguna(AbstractUser):
    """Akun pengguna. Setiap orang punya akun sendiri-sendiri."""

    peran = models.CharField("Peran", max_length=20, choices=Peran.choices,
                             default=Peran.PANITIA)
    jabatan = models.CharField("Jabatan", max_length=100, blank=True)

    class Meta:
        verbose_name = "Pengguna"
        verbose_name_plural = "Pengguna"

    def save(self, *args, **kwargs):
        # Akun yang dibuat lewat perintah createsuperuser otomatis Administrator.
        if self.is_superuser:
            self.peran = Peran.ADMIN
        super().save(*args, **kwargs)

    @property
    def nama_tampil(self):
        return self.get_full_name().strip() or self.username


class PeranIzin(models.Model):
    """Matriks hak akses: peran X boleh melakukan tindakan Y (dapat diatur)."""

    peran = models.CharField(max_length=20, choices=Peran.choices)
    izin = models.CharField(max_length=50)

    class Meta:
        unique_together = [("peran", "izin")]
        verbose_name = "Izin peran"
        verbose_name_plural = "Izin peran"


class AuditLog(models.Model):
    """Catatan aktivitas penting. Tidak ada fitur untuk mengubah/menghapusnya."""

    pengguna = models.ForeignKey(Pengguna, null=True, blank=True,
                                 on_delete=models.SET_NULL, related_name="+")
    nama_pengguna = models.CharField(max_length=150, blank=True)
    waktu = models.DateTimeField(auto_now_add=True, db_index=True)
    aksi = models.CharField(max_length=40)
    objek = models.CharField(max_length=80, blank=True)
    objek_id = models.CharField(max_length=40, blank=True)
    data_sebelum = models.JSONField(null=True, blank=True)
    data_sesudah = models.JSONField(null=True, blank=True)
    keterangan = models.CharField(max_length=300, blank=True)
    alamat_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-waktu", "-id"]
        verbose_name = "Log aktivitas"
        verbose_name_plural = "Log aktivitas"

    def perubahan(self):
        """Daftar (kolom, nilai lama, nilai baru) yang berbeda."""
        s = self.data_sebelum or {}
        t = self.data_sesudah or {}
        kunci = list(t.keys()) + [k for k in s if k not in t]
        return [(k, s.get(k), t.get(k)) for k in kunci if s.get(k) != t.get(k)]


# ---------------------------------------------------------------- Data master

class MasterBase(models.Model):
    aktif = models.BooleanField("Aktif", default=True)
    dibuat = models.DateTimeField(auto_now_add=True)
    diubah = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class UnitBidang(MasterBase):
    nama = models.CharField("Nama unit/bidang", max_length=120, unique=True)

    class Meta:
        ordering = ["nama"]
        verbose_name = "Unit/Bidang"
        verbose_name_plural = "Unit/Bidang"

    def __str__(self):
        return self.nama


class JenisKegiatan(MasterBase):
    nama = models.CharField("Nama jenis kegiatan", max_length=120, unique=True)

    class Meta:
        ordering = ["nama"]
        verbose_name = "Jenis Kegiatan"
        verbose_name_plural = "Jenis Kegiatan"

    def __str__(self):
        return self.nama


KODE_TAK_TERDUGA = "K99"


class KategoriBelanja(MasterBase):
    kode = models.CharField("Kode", max_length=20, unique=True)
    nama = models.CharField("Nama kategori", max_length=120)
    kode_akun = models.CharField(
        "Kode akun", max_length=20, blank=True,
        help_text="Nomor akun beban baku, mis. 5.01. Tampil di RAB dan laporan.")
    cakupan = models.CharField(
        "Cakupan", max_length=250, blank=True,
        help_text="Jenis belanja yang masuk kategori ini (pedoman bagi penyusun RAB).")

    class Meta:
        ordering = ["kode"]
        verbose_name = "Kategori Belanja"
        verbose_name_plural = "Kategori Belanja"

    def __str__(self):
        return f"{self.kode_akun or self.kode} - {self.nama}"

    @property
    def nama_akun(self):
        return f"{self.kode_akun} {self.nama}" if self.kode_akun else self.nama


class SeksiKegiatan(MasterBase):
    """Daftar seksi/bidang panitia yang baku, dipakai pada rincian RAB."""
    nama = models.CharField("Nama seksi/bidang", max_length=100, unique=True)

    class Meta:
        ordering = ["nama"]
        verbose_name = "Seksi Kegiatan"
        verbose_name_plural = "Seksi Kegiatan"

    def __str__(self):
        return self.nama


class SumberDana(MasterBase):
    class Kategori(models.TextChoices):
        INTERNAL = "internal", "Internal (pesantren/yayasan)"
        PEMERINTAH = "pemerintah", "Pemerintah"
        PIHAK_KETIGA = "pihak_ketiga", "Sponsor/Donatur"
        PESERTA = "peserta", "Iuran peserta/wali santri"
        USAHA = "usaha", "Hasil usaha/penjualan"
        LAINNYA = "lainnya", "Lainnya"

    class Jenis(models.TextChoices):
        BEBAS = "bebas", "Bebas digunakan"
        TERBATAS = "terbatas", "Peruntukan khusus (terbatas)"

    kode = models.CharField("Kode", max_length=20, unique=True)
    nama = models.CharField("Nama sumber dana", max_length=120)
    kategori = models.CharField("Kategori sumber", max_length=20,
                                choices=Kategori.choices, default=Kategori.LAINNYA)
    pemberi = models.CharField("Nama pemberi dana", max_length=150, blank=True)
    keterangan = models.TextField("Keterangan", blank=True)
    jenis_penggunaan = models.CharField("Karakteristik penggunaan", max_length=10,
                                        choices=Jenis.choices, default=Jenis.BEBAS)
    kategori_diizinkan = models.ManyToManyField(
        KategoriBelanja, blank=True, related_name="sumber_dana_terbatas",
        verbose_name="Kategori belanja yang diizinkan (untuk dana terbatas)")

    class Meta:
        ordering = ["kode"]
        verbose_name = "Sumber Dana"
        verbose_name_plural = "Sumber Dana"

    def __str__(self):
        return f"{self.kode} - {self.nama}"


class KasRekening(MasterBase):
    class Jenis(models.TextChoices):
        TUNAI = "tunai", "Kas tunai"
        BANK = "bank", "Rekening bank"

    kode = models.CharField("Kode", max_length=20, unique=True)
    nama = models.CharField("Nama kas/rekening", max_length=120)
    jenis = models.CharField("Jenis", max_length=10, choices=Jenis.choices,
                             default=Jenis.TUNAI)
    nama_bank = models.CharField("Nama bank", max_length=80, blank=True)
    nomor_rekening = models.CharField("Nomor rekening", max_length=40, blank=True)
    saldo_awal = models.BigIntegerField(
        "Saldo awal (Rp)", default=0, validators=[MinValueValidator(0)])

    class Meta:
        ordering = ["kode"]
        verbose_name = "Kas/Rekening"
        verbose_name_plural = "Kas/Rekening"

    def __str__(self):
        return f"{self.kode} - {self.nama}"

    @property
    def saldo_awal_rp(self):
        return "Rp" + f"{self.saldo_awal:,}".replace(",", ".")


# ------------------------------------------------------------------ Kegiatan

class Kegiatan(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        AKTIF = "aktif", "Aktif"
        MENUNGGU_LPJ = "menunggu_lpj", "Menunggu LPJ"
        LPJ_DIPERIKSA = "lpj_diperiksa", "LPJ diperiksa"
        SELESAI = "selesai", "Selesai"

    kode = models.CharField("Kode kegiatan", max_length=30, unique=True, editable=False)
    nama = models.CharField("Nama kegiatan", max_length=200)
    jenis = models.ForeignKey(JenisKegiatan, on_delete=models.PROTECT,
                              verbose_name="Jenis kegiatan")
    unit = models.ForeignKey(UnitBidang, on_delete=models.PROTECT, null=True,
                             blank=True, verbose_name="Unit/bidang penyelenggara")
    ketua = models.ForeignKey(Pengguna, on_delete=models.PROTECT,
                              related_name="kegiatan_diketuai", verbose_name="Ketua panitia")
    penanggung_jawab = models.CharField("Penanggung jawab", max_length=150, blank=True)
    tanggal_mulai = models.DateField("Tanggal mulai")
    tanggal_selesai = models.DateField("Tanggal selesai")
    lokasi = models.CharField("Lokasi", max_length=200, blank=True)
    deskripsi = models.TextField("Deskripsi", blank=True)
    tahun_anggaran = models.PositiveSmallIntegerField(
        "Tahun anggaran", validators=[MinValueValidator(2000), MaxValueValidator(2100)])
    status = models.CharField("Status", max_length=20, choices=Status.choices,
                              default=Status.DRAFT)
    dibuat_oleh = models.ForeignKey(Pengguna, on_delete=models.PROTECT, related_name="+")
    dibuat = models.DateTimeField(auto_now_add=True)
    diubah = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-tahun_anggaran", "-kode"]
        verbose_name = "Kegiatan"
        verbose_name_plural = "Kegiatan"

    def __str__(self):
        return f"{self.kode} - {self.nama}"

    def _kode_baru(self):
        awalan = f"KGT-{self.tahun_anggaran}-"
        urutan = [0]
        for k in Kegiatan.objects.filter(kode__startswith=awalan).values_list("kode", flat=True):
            try:
                urutan.append(int(k.rsplit("-", 1)[1]))
            except ValueError:
                pass
        return f"{awalan}{max(urutan) + 1:03d}"

    def save(self, *args, **kwargs):
        if self.kode:
            return super().save(*args, **kwargs)
        for _ in range(5):
            self.kode = self._kode_baru()
            try:
                with transaction.atomic():
                    super().save(*args, **kwargs)
                return
            except IntegrityError:
                self.kode = ""
        raise IntegrityError("Gagal membuat kode kegiatan yang unik. Coba simpan lagi.")

    @property
    def tahun_ditutup(self):
        """True bila buku tahun anggaran kegiatan ini sudah ditutup."""
        if not hasattr(self, "_tahun_ditutup"):
            self._tahun_ditutup = TutupBuku.objects.filter(
                tahun=self.tahun_anggaran, aktif=True).exists()
        return self._tahun_ditutup

    @property
    def terkunci(self):
        """Terkunci untuk transaksi/perubahan: selama LPJ berjalan, setelah selesai,
        atau setelah buku tahun anggarannya ditutup."""
        return self.status in (self.Status.SELESAI, self.Status.MENUNGGU_LPJ,
                               self.Status.LPJ_DIPERIKSA) or self.tahun_ditutup


class KegiatanPanitia(models.Model):
    kegiatan = models.ForeignKey(Kegiatan, on_delete=models.CASCADE, related_name="panitia")
    pengguna = models.ForeignKey(Pengguna, on_delete=models.PROTECT, related_name="+")
    jabatan_panitia = models.CharField("Jabatan dalam panitia", max_length=100, blank=True)
    bendahara = models.BooleanField("Bendahara kegiatan", default=False)

    class Meta:
        unique_together = [("kegiatan", "pengguna")]
        ordering = ["pengguna__first_name", "pengguna__username"]
        verbose_name = "Anggota panitia"
        verbose_name_plural = "Anggota panitia"


# ----------------------------------------------------------------------- RAB

class RAB(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        DIAJUKAN = "diajukan", "Diajukan"
        DIPERIKSA = "dalam_pemeriksaan", "Dalam pemeriksaan"
        MENUNGGU = "menunggu_persetujuan", "Menunggu persetujuan"
        DISETUJUI = "disetujui", "Disetujui"
        DITOLAK = "ditolak", "Ditolak"
        DIREVISI = "direvisi", "Direvisi (dikembalikan)"
        DIGANTIKAN = "digantikan", "Digantikan versi baru"

    kegiatan = models.ForeignKey(Kegiatan, on_delete=models.CASCADE, related_name="rab_list")
    versi = models.PositiveIntegerField("Versi")
    status = models.CharField("Status", max_length=25, choices=Status.choices,
                              default=Status.DRAFT)
    total = models.BigIntegerField("Total RAB (Rp)", default=0, editable=False)
    catatan = models.TextField("Catatan", blank=True)
    persen_tak_terduga = models.DecimalField(
        "Dana tak terduga (%)", max_digits=4, decimal_places=1, default=0,
        validators=[MinValueValidator(0), MaxValueValidator(20)],
        help_text="Cadangan otomatis dari subtotal rincian (0-20%). Penggunaannya tercatat "
                  "pada kategori 'Dana tak terduga'.")
    dibuat_oleh = models.ForeignKey(Pengguna, on_delete=models.PROTECT, related_name="+")
    dibuat = models.DateTimeField(auto_now_add=True)
    diajukan_oleh = models.ForeignKey(Pengguna, null=True, blank=True,
                                      on_delete=models.PROTECT, related_name="+")
    diajukan_pada = models.DateTimeField(null=True, blank=True)
    diperiksa_oleh = models.ForeignKey(Pengguna, null=True, blank=True,
                                       on_delete=models.PROTECT, related_name="+")
    disetujui_oleh = models.ForeignKey(Pengguna, null=True, blank=True,
                                       on_delete=models.PROTECT, related_name="+")
    disetujui_pada = models.DateTimeField(null=True, blank=True)
    diubah = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("kegiatan", "versi")]
        ordering = ["kegiatan_id", "-versi"]
        verbose_name = "RAB"
        verbose_name_plural = "RAB"

    # Status di mana RAB masih berjalan (belum final)
    STATUS_BERJALAN = ("draft", "diajukan", "dalam_pemeriksaan",
                       "menunggu_persetujuan", "direvisi")
    STATUS_BISA_DIEDIT = ("draft", "direvisi")

    def __str__(self):
        return f"RAB {self.kegiatan.kode} v{self.versi}"

    @property
    def nomor(self):
        return f"RAB-{self.kegiatan.kode}-v{self.versi}"

    @property
    def bisa_diedit(self):
        return self.status in self.STATUS_BISA_DIEDIT

    def hitung_ulang(self):
        """Total selalu dihitung ulang dari rincian oleh server.

        Dana tak terduga dipelihara otomatis sebagai satu baris rincian (kategori K99),
        sehingga seluruh pengendalian anggaran, pencairan, dan LPJ memakai angka yang sama."""
        subtotal = self.items.filter(otomatis=False).aggregate(s=Sum("jumlah"))["s"] or 0
        persen = Decimal(str(self.persen_tak_terduga or 0))
        nominal = int((Decimal(subtotal) * persen / Decimal(100)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP))
        otomatis = self.items.filter(otomatis=True)
        if nominal > 0:
            kat, _ = KategoriBelanja.objects.get_or_create(
                kode=KODE_TAK_TERDUGA, defaults={"nama": "Dana tak terduga"})
            baris = otomatis.first()
            if baris is None:
                RABItem.objects.create(
                    rab=self, kategori=kat, uraian="Dana tak terduga", volume=1, satuan="paket",
                    harga_satuan=nominal, keterangan=f"{persen.normalize():f}% dari subtotal rincian",
                    otomatis=True)
            else:
                otomatis.exclude(pk=baris.pk).delete()
                baris.kategori, baris.harga_satuan, baris.volume = kat, nominal, 1
                baris.keterangan = f"{persen.normalize():f}% dari subtotal rincian"
                baris.save()
        else:
            otomatis.delete()
        self.total = self.items.aggregate(s=Sum("jumlah"))["s"] or 0
        self.save(update_fields=["total", "diubah"])
        return self.total


class RABItem(models.Model):
    rab = models.ForeignKey(RAB, on_delete=models.CASCADE, related_name="items")
    kategori = models.ForeignKey(KategoriBelanja, on_delete=models.PROTECT,
                                 verbose_name="Kategori")
    uraian = models.CharField("Uraian kebutuhan", max_length=250)
    volume = models.DecimalField("Volume", max_digits=12, decimal_places=2,
                                 validators=[MinValueValidator(Decimal("0.01"))])
    satuan = models.CharField("Satuan", max_length=40)
    harga_satuan = models.BigIntegerField("Harga satuan (Rp)",
                                          validators=[MinValueValidator(0)])
    keterangan = models.CharField("Keterangan", max_length=250, blank=True)
    seksi = models.CharField("Seksi/bidang", max_length=100, blank=True)
    otomatis = models.BooleanField(default=False, editable=False)
    jumlah = models.BigIntegerField("Jumlah (Rp)", default=0, editable=False)

    class Meta:
        ordering = ["kategori__kode", "id"]
        verbose_name = "Item RAB"
        verbose_name_plural = "Item RAB"

    def hitung_jumlah(self):
        hasil = Decimal(str(self.volume)) * Decimal(int(self.harga_satuan))
        return int(hasil.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    def save(self, *args, **kwargs):
        self.jumlah = self.hitung_jumlah()
        super().save(*args, **kwargs)


# ------------------------------------------------- Persetujuan & notifikasi

class RiwayatPersetujuan(models.Model):
    """Jejak setiap langkah alur persetujuan (tidak dapat diubah dari aplikasi)."""

    jenis_objek = models.CharField(max_length=20, default="rab")
    objek_id = models.BigIntegerField()
    kegiatan = models.ForeignKey(Kegiatan, on_delete=models.CASCADE,
                                 related_name="riwayat_persetujuan")
    keterangan_objek = models.CharField(max_length=80, blank=True)
    aksi = models.CharField(max_length=30)
    status_sebelum = models.CharField(max_length=30, blank=True)
    status_sesudah = models.CharField(max_length=30, blank=True)
    alasan = models.TextField(blank=True)
    pengguna = models.ForeignKey(Pengguna, null=True, on_delete=models.SET_NULL,
                                 related_name="+")
    nama_pengguna = models.CharField(max_length=150, blank=True)
    waktu = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-waktu", "-id"]
        verbose_name = "Riwayat persetujuan"
        verbose_name_plural = "Riwayat persetujuan"


class Notifikasi(models.Model):
    pengguna = models.ForeignKey(Pengguna, on_delete=models.CASCADE,
                                 related_name="notifikasi")
    pesan = models.CharField(max_length=300)
    tautan = models.CharField(max_length=200, blank=True)
    dibaca = models.BooleanField(default=False, db_index=True)
    waktu = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-waktu", "-id"]
        verbose_name = "Notifikasi"
        verbose_name_plural = "Notifikasi"


# ------------------------------------------------ Pendanaan & penerimaan dana

class KegiatanSumberDana(models.Model):
    """Sumber dana yang dipasang pada sebuah kegiatan (saldo terpisah per kegiatan)."""

    kegiatan = models.ForeignKey(Kegiatan, on_delete=models.CASCADE,
                                 related_name="sumber_dana_list")
    sumber_dana = models.ForeignKey(SumberDana, on_delete=models.PROTECT,
                                    related_name="+", verbose_name="Sumber dana")
    rencana_nominal = models.BigIntegerField(
        "Rencana nominal (Rp)", default=0, validators=[MinValueValidator(0)])
    # Disalin dari master saat dipasang, supaya aturan kegiatan ini tidak berubah
    # diam-diam bila master diubah kemudian.
    jenis_penggunaan = models.CharField(max_length=10, choices=SumberDana.Jenis.choices,
                                        default=SumberDana.Jenis.BEBAS)
    kategori_diizinkan = models.ManyToManyField(KategoriBelanja, blank=True,
                                                related_name="+")
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("kegiatan", "sumber_dana")]
        ordering = ["sumber_dana__kode"]
        verbose_name = "Sumber dana kegiatan"
        verbose_name_plural = "Sumber dana kegiatan"

    def __str__(self):
        return f"{self.kegiatan.kode} / {self.sumber_dana.nama}"

    @property
    def terbatas(self):
        return self.jenis_penggunaan == SumberDana.Jenis.TERBATAS


class Penerimaan(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        MENUNGGU = "menunggu_verifikasi", "Menunggu verifikasi"
        TERVERIFIKASI = "terverifikasi", "Terverifikasi"
        DIKEMBALIKAN = "dikembalikan", "Dikembalikan"
        DIBATALKAN = "dibatalkan", "Dibatalkan"

    class Metode(models.TextChoices):
        TUNAI = "tunai", "Tunai"
        TRANSFER = "transfer", "Transfer"

    nomor_bukti = models.CharField("Nomor bukti", max_length=40, unique=True, editable=False)
    kegiatan = models.ForeignKey(Kegiatan, on_delete=models.PROTECT,
                                 related_name="penerimaan_list")
    sumber = models.ForeignKey(KegiatanSumberDana, on_delete=models.PROTECT,
                               related_name="penerimaan_list", verbose_name="Sumber dana")
    pemberi = models.CharField("Nama pemberi dana", max_length=150)
    tanggal = models.DateField("Tanggal penerimaan")
    uraian = models.CharField("Uraian penerimaan", max_length=250)
    nominal = models.BigIntegerField("Nominal (Rp)", validators=[MinValueValidator(1)])
    metode = models.CharField("Metode penerimaan", max_length=10, choices=Metode.choices)
    kas = models.ForeignKey(KasRekening, on_delete=models.PROTECT,
                            related_name="penerimaan_list", verbose_name="Kas/rekening tujuan")
    status = models.CharField(max_length=25, choices=Status.choices, default=Status.DRAFT)
    alasan = models.TextField("Alasan pengembalian", blank=True)
    dibuat_oleh = models.ForeignKey(Pengguna, on_delete=models.PROTECT, related_name="+")
    dibuat = models.DateTimeField(auto_now_add=True)
    diajukan_pada = models.DateTimeField(null=True, blank=True)
    diverifikasi_oleh = models.ForeignKey(Pengguna, null=True, blank=True,
                                          on_delete=models.PROTECT, related_name="+")
    diverifikasi_pada = models.DateTimeField(null=True, blank=True)
    dibatalkan_oleh = models.ForeignKey(Pengguna, null=True, blank=True,
                                        on_delete=models.PROTECT, related_name="+")
    dibatalkan_pada = models.DateTimeField(null=True, blank=True)
    alasan_batal = models.TextField(blank=True)
    diubah = models.DateTimeField(auto_now=True)

    STATUS_BISA_DIEDIT = ("draft", "dikembalikan")

    class Meta:
        ordering = ["-tanggal", "-id"]
        verbose_name = "Penerimaan"
        verbose_name_plural = "Penerimaan"

    def __str__(self):
        return self.nomor_bukti or f"Penerimaan #{self.pk}"

    @property
    def bisa_diedit(self):
        return self.status in self.STATUS_BISA_DIEDIT

    def _nomor_baru(self):
        _, tahun, urut = self.kegiatan.kode.split("-")
        awalan = f"TRM-{tahun}-KGT{urut}-"
        seq = [0]
        for n in Penerimaan.objects.filter(nomor_bukti__startswith=awalan).values_list(
                "nomor_bukti", flat=True):
            try:
                seq.append(int(n.rsplit("-", 1)[1]))
            except ValueError:
                pass
        return f"{awalan}{max(seq) + 1:04d}"

    def save(self, *args, **kwargs):
        if self.nomor_bukti:
            return super().save(*args, **kwargs)
        for _ in range(5):
            self.nomor_bukti = self._nomor_baru()
            try:
                with transaction.atomic():
                    super().save(*args, **kwargs)
                return
            except IntegrityError:
                self.nomor_bukti = ""
        raise IntegrityError("Gagal membuat nomor bukti yang unik. Coba simpan lagi.")


def lokasi_bukti(instance, nama_file):
    ekstensi = os.path.splitext(nama_file)[1].lower()
    t = timezone.now()
    return f"bukti/{t:%Y}/{t:%m}/{uuid.uuid4().hex}{ekstensi}"


class Dokumen(models.Model):
    """Arsip digital: bukti transaksi dan dokumen pendukung."""

    class Jenis(models.TextChoices):
        BUKTI_PENERIMAAN = "bukti_penerimaan", "Bukti penerimaan"
        BUKTI_PENGELUARAN = "bukti_pengeluaran", "Bukti pengeluaran"
        PENDUKUNG = "pendukung", "Dokumen pendukung"
        LPJ = "lpj", "LPJ (arsip)"
        LAMPIRAN_RAB = "lampiran_rab", "Lampiran RAB"

    kegiatan = models.ForeignKey(Kegiatan, on_delete=models.PROTECT, related_name="dokumen_list")
    jenis = models.CharField(max_length=30, choices=Jenis.choices)
    objek_jenis = models.CharField(max_length=20, blank=True)
    objek_id = models.BigIntegerField(null=True, blank=True)
    nomor_terkait = models.CharField(max_length=40, blank=True)
    berkas = models.FileField(upload_to=lokasi_bukti)
    nama_asli = models.CharField(max_length=200)
    tipe = models.CharField(max_length=60)
    ukuran = models.PositiveIntegerField()
    pengunggah = models.ForeignKey(Pengguna, on_delete=models.PROTECT, related_name="+")
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        verbose_name = "Dokumen"
        verbose_name_plural = "Dokumen"


# ------------------------------------------------ Kas, transfer, rekonsiliasi

class TransferInternal(models.Model):
    """Pemindahan dana antar kas/rekening. Bukan penerimaan dan bukan pengeluaran."""

    class Status(models.TextChoices):
        AKTIF = "aktif", "Aktif"
        DIBATALKAN = "dibatalkan", "Dibatalkan"

    nomor = models.CharField(max_length=30, unique=True, editable=False)
    tanggal = models.DateField("Tanggal")
    dari_kas = models.ForeignKey(KasRekening, on_delete=models.PROTECT, related_name="transfer_keluar",
                                 verbose_name="Dari kas/rekening")
    ke_kas = models.ForeignKey(KasRekening, on_delete=models.PROTECT, related_name="transfer_masuk",
                               verbose_name="Ke kas/rekening")
    nominal = models.BigIntegerField("Nominal (Rp)", validators=[MinValueValidator(1)])
    keterangan = models.CharField("Keterangan", max_length=250)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.AKTIF)
    dibuat_oleh = models.ForeignKey(Pengguna, on_delete=models.PROTECT, related_name="+")
    dibuat = models.DateTimeField(auto_now_add=True)
    dibatalkan_oleh = models.ForeignKey(Pengguna, null=True, blank=True,
                                        on_delete=models.PROTECT, related_name="+")
    dibatalkan_pada = models.DateTimeField(null=True, blank=True)
    alasan_batal = models.TextField(blank=True)

    class Meta:
        ordering = ["-tanggal", "-id"]
        verbose_name = "Transfer internal"
        verbose_name_plural = "Transfer internal"

    def __str__(self):
        return self.nomor

    def _nomor_baru(self):
        awalan = f"TRF-{self.tanggal.year}-"
        seq = [0]
        for n in TransferInternal.objects.filter(nomor__startswith=awalan).values_list(
                "nomor", flat=True):
            try:
                seq.append(int(n.rsplit("-", 1)[1]))
            except ValueError:
                pass
        return f"{awalan}{max(seq) + 1:04d}"

    def save(self, *args, **kwargs):
        if self.nomor:
            return super().save(*args, **kwargs)
        for _ in range(5):
            self.nomor = self._nomor_baru()
            try:
                with transaction.atomic():
                    super().save(*args, **kwargs)
                return
            except IntegrityError:
                self.nomor = ""
        raise IntegrityError("Gagal membuat nomor transfer yang unik. Coba simpan lagi.")


class Rekonsiliasi(models.Model):
    kas = models.ForeignKey(KasRekening, on_delete=models.PROTECT, related_name="rekonsiliasi_list")
    tanggal = models.DateField()
    saldo_sistem = models.BigIntegerField()
    saldo_nyata = models.BigIntegerField()
    selisih = models.BigIntegerField()
    catatan = models.TextField(blank=True)
    pengguna = models.ForeignKey(Pengguna, on_delete=models.PROTECT, related_name="+")
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-tanggal", "-id"]
        verbose_name = "Rekonsiliasi"
        verbose_name_plural = "Rekonsiliasi"


# ------------------------------------------------------------- Pengeluaran

class Pengeluaran(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        MENUNGGU = "menunggu_verifikasi", "Menunggu persetujuan Ketua"
        MENUNGGU_SETUJU = "menunggu_persetujuan", "Menunggu persetujuan Pimpinan"
        TERVERIFIKASI = "terverifikasi", "Terverifikasi"
        DIKEMBALIKAN = "dikembalikan", "Dikembalikan"
        DIBATALKAN = "dibatalkan", "Dibatalkan"

    class Metode(models.TextChoices):
        TUNAI = "tunai", "Tunai"
        TRANSFER = "transfer", "Transfer"

    nomor_bukti = models.CharField("Nomor bukti", max_length=40, unique=True, editable=False)
    kegiatan = models.ForeignKey(Kegiatan, on_delete=models.PROTECT,
                                 related_name="pengeluaran_list")
    kategori = models.ForeignKey(KategoriBelanja, on_delete=models.PROTECT,
                                 related_name="+", verbose_name="Kategori belanja")
    penerima = models.CharField("Dibayarkan kepada", max_length=150)
    tanggal = models.DateField("Tanggal pengeluaran")
    uraian = models.CharField("Uraian pengeluaran", max_length=250)
    nominal = models.BigIntegerField("Nominal (Rp)", validators=[MinValueValidator(1)])
    metode = models.CharField("Metode pembayaran", max_length=10, choices=Metode.choices)
    kas = models.ForeignKey(KasRekening, on_delete=models.PROTECT,
                            related_name="pengeluaran_list", verbose_name="Dibayar dari kas/rekening")
    status = models.CharField(max_length=25, choices=Status.choices, default=Status.DRAFT)
    # Penanda hasil pemeriksaan saat diverifikasi (memerlukan persetujuan Pimpinan)
    lebih_anggaran = models.BooleanField(default=False)
    lebih_dana = models.BooleanField(default=False)
    catatan_kontrol = models.CharField(max_length=300, blank=True)
    alasan = models.TextField("Alasan pengembalian", blank=True)
    dibuat_oleh = models.ForeignKey(Pengguna, on_delete=models.PROTECT, related_name="+")
    dibuat = models.DateTimeField(auto_now_add=True)
    diajukan_pada = models.DateTimeField(null=True, blank=True)
    diverifikasi_oleh = models.ForeignKey(Pengguna, null=True, blank=True,
                                          on_delete=models.PROTECT, related_name="+")
    diverifikasi_pada = models.DateTimeField(null=True, blank=True)
    disetujui_oleh = models.ForeignKey(Pengguna, null=True, blank=True,
                                       on_delete=models.PROTECT, related_name="+")
    disetujui_pada = models.DateTimeField(null=True, blank=True)
    dibatalkan_oleh = models.ForeignKey(Pengguna, null=True, blank=True,
                                        on_delete=models.PROTECT, related_name="+")
    dibatalkan_pada = models.DateTimeField(null=True, blank=True)
    alasan_batal = models.TextField(blank=True)
    uang_muka = models.ForeignKey("UangMuka", null=True, blank=True, on_delete=models.PROTECT,
                                  related_name="pengeluaran_list", verbose_name="Dibayar dari uang muka")
    diubah = models.DateTimeField(auto_now=True)

    STATUS_BISA_DIEDIT = ("draft", "dikembalikan")
    STATUS_BERJALAN = ("menunggu_verifikasi", "menunggu_persetujuan")

    class Meta:
        ordering = ["-tanggal", "-id"]
        verbose_name = "Pengeluaran"
        verbose_name_plural = "Pengeluaran"

    def __str__(self):
        return self.nomor_bukti or f"Pengeluaran #{self.pk}"

    @property
    def bisa_diedit(self):
        return self.status in self.STATUS_BISA_DIEDIT

    @property
    def perlu_persetujuan(self):
        return self.lebih_anggaran or self.lebih_dana

    def _nomor_baru(self):
        _, tahun, urut = self.kegiatan.kode.split("-")
        awalan = f"KLR-{tahun}-KGT{urut}-"
        seq = [0]
        for n in Pengeluaran.objects.filter(nomor_bukti__startswith=awalan).values_list(
                "nomor_bukti", flat=True):
            try:
                seq.append(int(n.rsplit("-", 1)[1]))
            except ValueError:
                pass
        return f"{awalan}{max(seq) + 1:04d}"

    def save(self, *args, **kwargs):
        if self.nomor_bukti:
            return super().save(*args, **kwargs)
        for _ in range(5):
            self.nomor_bukti = self._nomor_baru()
            try:
                with transaction.atomic():
                    super().save(*args, **kwargs)
                return
            except IntegrityError:
                self.nomor_bukti = ""
        raise IntegrityError("Gagal membuat nomor bukti yang unik. Coba simpan lagi.")


class PengeluaranAlokasi(models.Model):
    """Pembagian sebuah pengeluaran ke satu atau beberapa sumber dana."""

    pengeluaran = models.ForeignKey(Pengeluaran, on_delete=models.CASCADE,
                                    related_name="alokasi")
    sumber = models.ForeignKey(KegiatanSumberDana, on_delete=models.PROTECT,
                               related_name="alokasi_pengeluaran")
    nominal = models.BigIntegerField(validators=[MinValueValidator(1)])

    class Meta:
        unique_together = [("pengeluaran", "sumber")]
        ordering = ["sumber__sumber_dana__kode"]
        verbose_name = "Alokasi pengeluaran"
        verbose_name_plural = "Alokasi pengeluaran"


# --------------------------------------------------------------------- LPJ

class LPJ(models.Model):
    """Laporan pertanggungjawaban sebuah kegiatan (satu per kegiatan)."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        DIAJUKAN = "diajukan", "Diajukan (menunggu pemeriksaan Keuangan)"
        DIPERIKSA = "diperiksa", "Diperiksa (menunggu pengesahan Pimpinan)"
        DIKEMBALIKAN = "dikembalikan", "Dikembalikan"
        DISAHKAN = "disahkan", "Disahkan"

    kegiatan = models.OneToOneField(Kegiatan, on_delete=models.PROTECT, related_name="lpj")
    ringkasan_pelaksanaan = models.TextField("Ringkasan pelaksanaan kegiatan", blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.DRAFT)
    alasan = models.TextField("Alasan pengembalian", blank=True)
    dibuat_oleh = models.ForeignKey(Pengguna, on_delete=models.PROTECT, related_name="+")
    dibuat = models.DateTimeField(auto_now_add=True)
    diajukan_oleh = models.ForeignKey(Pengguna, null=True, blank=True,
                                      on_delete=models.PROTECT, related_name="+")
    diajukan_pada = models.DateTimeField(null=True, blank=True)
    diperiksa_oleh = models.ForeignKey(Pengguna, null=True, blank=True,
                                       on_delete=models.PROTECT, related_name="+")
    diperiksa_pada = models.DateTimeField(null=True, blank=True)
    disahkan_oleh = models.ForeignKey(Pengguna, null=True, blank=True,
                                      on_delete=models.PROTECT, related_name="+")
    disahkan_pada = models.DateTimeField(null=True, blank=True)
    diubah = models.DateTimeField(auto_now=True)

    STATUS_BISA_DIEDIT = ("draft", "dikembalikan")
    STATUS_BERJALAN = ("diajukan", "diperiksa")

    class Meta:
        verbose_name = "LPJ"
        verbose_name_plural = "LPJ"

    def __str__(self):
        return f"LPJ {self.kegiatan.kode}"

    @property
    def bisa_diedit(self):
        return self.status in self.STATUS_BISA_DIEDIT


class LPJSisaDana(models.Model):
    """Tindak lanjut sisa dana sebuah sumber dana pada LPJ."""

    class Tindak(models.TextChoices):
        KEMBALI = "kembali_pemberi", "Dikembalikan kepada pemberi dana"
        SETOR = "setor_kas", "Disetorkan kembali ke kas pesantren"
        BAWA = "bawa_kegiatan", "Dibawa ke kegiatan berikutnya"
        LAINNYA = "lainnya", "Tindakan lain sesuai ketentuan sumber dana"

    lpj = models.ForeignKey(LPJ, on_delete=models.CASCADE, related_name="sisa_list")
    sumber = models.ForeignKey(KegiatanSumberDana, on_delete=models.PROTECT,
                               related_name="sisa_list")
    nominal = models.BigIntegerField(validators=[MinValueValidator(1)])
    tindak_lanjut = models.CharField(max_length=20, choices=Tindak.choices)
    kas = models.ForeignKey(KasRekening, on_delete=models.PROTECT, related_name="+",
                            verbose_name="Kas/rekening tempat dana berada")
    kegiatan_tujuan = models.ForeignKey(Kegiatan, null=True, blank=True,
                                        on_delete=models.PROTECT, related_name="+")
    keterangan = models.CharField(max_length=250, blank=True)
    penerimaan_tujuan = models.OneToOneField(Penerimaan, null=True, blank=True,
                                             on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["sumber__sumber_dana__kode", "id"]
        verbose_name = "Tindak lanjut sisa dana"
        verbose_name_plural = "Tindak lanjut sisa dana"


# ----------------------------------------------------------- Pengaturan kop

def lokasi_kop(instance, nama_file):
    return f"kop/logo-{uuid.uuid4().hex[:8]}{os.path.splitext(nama_file)[1].lower()}"


class PengaturanKop(models.Model):
    """Kop surat untuk PDF/Excel (satu baris data)."""

    baris_1 = models.CharField("Baris 1 (nama lembaga)", max_length=120,
                               default="PESANTREN IMAM SYAFI'I")
    baris_2 = models.CharField("Baris 2", max_length=160, blank=True,
                               default="Laporan Keuangan Kegiatan")
    baris_3 = models.CharField("Baris 3 (alamat)", max_length=200, blank=True)
    baris_4 = models.CharField("Baris 4 (telepon/email/situs)", max_length=200, blank=True)
    logo = models.FileField(upload_to=lokasi_kop, blank=True)
    diubah = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Pengaturan kop"
        verbose_name_plural = "Pengaturan kop"


class Pencairan(models.Model):
    """Permintaan pencairan dana bertahap: Bendahara Kegiatan -> Ketua Panitia -> Bagian Keuangan."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        DIAJUKAN = "diajukan", "Menunggu persetujuan Ketua"
        DISETUJUI = "disetujui", "Disetujui Ketua, menunggu pencairan"
        DICAIRKAN = "dicairkan", "Dicairkan"
        DIKEMBALIKAN = "dikembalikan", "Dikembalikan"

    STATUS_BISA_DIEDIT = ("draft", "dikembalikan")

    kegiatan = models.ForeignKey(Kegiatan, on_delete=models.PROTECT, related_name="pencairan_list")
    nomor = models.CharField("Nomor", max_length=40, unique=True, editable=False)
    tahap = models.PositiveSmallIntegerField("Tahap ke", default=1)
    nominal = models.BigIntegerField("Nominal diminta (Rp)")
    keperluan = models.TextField("Keperluan / rencana penggunaan")
    tanggal_dibutuhkan = models.DateField("Dibutuhkan tanggal")
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.DRAFT)
    alasan = models.TextField(blank=True)
    dibuat_oleh = models.ForeignKey(Pengguna, on_delete=models.PROTECT, related_name="+")
    dibuat = models.DateTimeField(auto_now_add=True)
    diajukan_oleh = models.ForeignKey(Pengguna, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    diajukan_pada = models.DateTimeField(null=True, blank=True)
    disetujui_oleh = models.ForeignKey(Pengguna, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    disetujui_pada = models.DateTimeField(null=True, blank=True)
    dicairkan_oleh = models.ForeignKey(Pengguna, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    dicairkan_pada = models.DateTimeField(null=True, blank=True)
    kas = models.ForeignKey(KasRekening, null=True, blank=True, on_delete=models.PROTECT,
                            related_name="+", verbose_name="Dicairkan dari kas/rekening")
    tanggal_cair = models.DateField(null=True, blank=True)
    catatan_cair = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ["kegiatan_id", "tahap", "id"]
        verbose_name = "Pencairan dana"
        verbose_name_plural = "Pencairan dana"

    def __str__(self):
        return self.nomor or f"Pencairan #{self.pk}"

    @property
    def bisa_diedit(self):
        return self.status in self.STATUS_BISA_DIEDIT

    def _nomor_baru(self):
        _, tahun, urut = self.kegiatan.kode.split("-")
        awalan = f"CAIR-{tahun}-KGT{urut}-"
        seq = [0]
        for n in Pencairan.objects.filter(nomor__startswith=awalan).values_list("nomor", flat=True):
            try:
                seq.append(int(n.rsplit("-", 1)[1]))
            except ValueError:
                pass
        return f"{awalan}{max(seq) + 1:04d}"

    def save(self, *args, **kwargs):
        if self.nomor:
            return super().save(*args, **kwargs)
        for _ in range(5):
            self.nomor = self._nomor_baru()
            self.tahap = int(self.nomor.rsplit("-", 1)[1])
            try:
                with transaction.atomic():
                    super().save(*args, **kwargs)
                return
            except IntegrityError:
                self.nomor = ""
        raise IntegrityError("Gagal membuat nomor pencairan yang unik. Coba simpan lagi.")


class UangMuka(models.Model):
    """Uang muka (panjar) kepada penerima untuk belanja kegiatan; wajib dipertanggungjawabkan."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        DIAJUKAN = "diajukan", "Menunggu persetujuan Ketua"
        DISETUJUI = "disetujui", "Disetujui, siap diserahkan"
        DISERAHKAN = "diserahkan", "Sudah diserahkan, menunggu laporan"
        DILAPORKAN = "dilaporkan", "Laporan menunggu persetujuan Ketua"
        SELESAI = "selesai", "Selesai (sudah dipertanggungjawabkan)"
        DIKEMBALIKAN = "dikembalikan", "Dikembalikan"

    STATUS_BISA_DIEDIT = ("draft", "dikembalikan")
    HARI_BATAS_LAPOR = 7

    kegiatan = models.ForeignKey(Kegiatan, on_delete=models.PROTECT, related_name="uang_muka_list")
    nomor = models.CharField("Nomor", max_length=40, unique=True, editable=False)
    penerima_nama = models.CharField("Nama penerima uang muka", max_length=150)
    penerima_keterangan = models.CharField("Seksi/jabatan penerima", max_length=100, blank=True)
    nominal = models.BigIntegerField("Nominal uang muka (Rp)")
    keperluan = models.TextField("Keperluan")
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.DRAFT)
    alasan = models.TextField(blank=True)
    dibuat_oleh = models.ForeignKey(Pengguna, on_delete=models.PROTECT, related_name="+")
    dibuat = models.DateTimeField(auto_now_add=True)
    diajukan_oleh = models.ForeignKey(Pengguna, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    diajukan_pada = models.DateTimeField(null=True, blank=True)
    disetujui_oleh = models.ForeignKey(Pengguna, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    disetujui_pada = models.DateTimeField(null=True, blank=True)
    tanggal_serah = models.DateField(null=True, blank=True)
    batas_lapor = models.DateField(null=True, blank=True)
    diserahkan_pada = models.DateTimeField(null=True, blank=True)
    dilaporkan_pada = models.DateTimeField(null=True, blank=True)
    selesai_oleh = models.ForeignKey(Pengguna, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    selesai_pada = models.DateTimeField(null=True, blank=True)
    realisasi = models.BigIntegerField(default=0)
    sisa_dikembalikan = models.BigIntegerField(default=0)
    kekurangan_dibayar = models.BigIntegerField(default=0)
    tanggal_penyelesaian = models.DateField(null=True, blank=True)
    catatan_laporan = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ["kegiatan_id", "id"]
        verbose_name = "Uang muka"
        verbose_name_plural = "Uang muka"

    def __str__(self):
        return self.nomor or f"Uang muka #{self.pk}"

    @property
    def bisa_diedit(self):
        return self.status in self.STATUS_BISA_DIEDIT

    @property
    def terlambat(self):
        return (self.status == self.Status.DISERAHKAN and self.batas_lapor is not None
                and self.batas_lapor < timezone.localdate())

    def _nomor_baru(self):
        _, tahun, urut = self.kegiatan.kode.split("-")
        awalan = f"UM-{tahun}-KGT{urut}-"
        seq = [0]
        for n in UangMuka.objects.filter(nomor__startswith=awalan).values_list("nomor", flat=True):
            try:
                seq.append(int(n.rsplit("-", 1)[1]))
            except ValueError:
                pass
        return f"{awalan}{max(seq) + 1:04d}"

    def save(self, *args, **kwargs):
        if self.nomor:
            return super().save(*args, **kwargs)
        for _ in range(5):
            self.nomor = self._nomor_baru()
            try:
                with transaction.atomic():
                    super().save(*args, **kwargs)
                return
            except IntegrityError:
                self.nomor = ""
        raise IntegrityError("Gagal membuat nomor uang muka yang unik. Coba simpan lagi.")


# ------------------------------------------------------------- Template RAB

class TemplateRAB(models.Model):
    """Rincian RAB baku untuk jenis kegiatan tertentu (mis. wisuda, pengajian akbar).
    Dibuat dari RAB yang sudah ada; dipakai untuk mengisi RAB kegiatan baru."""

    nama = models.CharField("Nama template", max_length=120, unique=True)
    jenis = models.ForeignKey(JenisKegiatan, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="+", verbose_name="Jenis kegiatan")
    deskripsi = models.CharField("Keterangan", max_length=250, blank=True)
    persen_tak_terduga = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    dibuat_oleh = models.ForeignKey(Pengguna, null=True, on_delete=models.SET_NULL, related_name="+")
    dibuat = models.DateTimeField(auto_now_add=True)
    sumber = models.CharField("Dibuat dari", max_length=80, blank=True)

    class Meta:
        ordering = ["nama"]
        verbose_name = "Template RAB"
        verbose_name_plural = "Template RAB"

    def __str__(self):
        return self.nama

    @property
    def total(self):
        return sum(i.jumlah for i in self.items.all())


class TemplateRABItem(models.Model):
    template = models.ForeignKey(TemplateRAB, on_delete=models.CASCADE, related_name="items")
    kategori = models.ForeignKey(KategoriBelanja, on_delete=models.PROTECT, related_name="+")
    seksi = models.CharField(max_length=100, blank=True)
    uraian = models.CharField(max_length=250)
    volume = models.DecimalField(max_digits=12, decimal_places=2)
    satuan = models.CharField(max_length=40)
    harga_satuan = models.BigIntegerField()
    keterangan = models.CharField(max_length=250, blank=True)
    jumlah = models.BigIntegerField(default=0)

    class Meta:
        ordering = ["kategori__kode", "id"]
        verbose_name = "Item template RAB"
        verbose_name_plural = "Item template RAB"


# ------------------------------------------------------------- Tutup buku

class TutupBuku(models.Model):
    """Penutupan buku satu tahun anggaran. Selama aktif, seluruh kegiatan pada tahun itu terkunci."""

    tahun = models.PositiveSmallIntegerField("Tahun anggaran", unique=True)
    aktif = models.BooleanField("Sedang ditutup", default=True)
    catatan = models.CharField("Catatan penutupan", max_length=250, blank=True)
    ditutup_oleh = models.ForeignKey(Pengguna, null=True, on_delete=models.SET_NULL, related_name="+")
    ditutup_pada = models.DateTimeField(null=True, blank=True)
    dibuka_oleh = models.ForeignKey(Pengguna, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    dibuka_pada = models.DateTimeField(null=True, blank=True)
    alasan_buka = models.CharField("Alasan dibuka kembali", max_length=250, blank=True)
    jumlah_buka = models.PositiveSmallIntegerField("Berapa kali dibuka kembali", default=0)

    class Meta:
        ordering = ["-tahun"]
        verbose_name = "Tutup buku"
        verbose_name_plural = "Tutup buku"

    def __str__(self):
        return f"Tutup buku {self.tahun}"


class FavoritKegiatan(models.Model):
    pengguna = models.ForeignKey(Pengguna, on_delete=models.CASCADE, related_name="favorit_kegiatan")
    kegiatan = models.ForeignKey(Kegiatan, on_delete=models.CASCADE, related_name="favorit")
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["pengguna", "kegiatan"], name="favorit_pengguna_kegiatan")]
        ordering = ["-dibuat"]


class HargaAcuan(models.Model):
    kategori = models.ForeignKey(KategoriBelanja, on_delete=models.PROTECT, related_name="harga_acuan")
    nama = models.CharField("Nama barang/jasa", max_length=200)
    satuan = models.CharField("Satuan", max_length=40)
    harga = models.BigIntegerField("Harga per satuan (Rp)", validators=[MinValueValidator(0)])
    tahun = models.PositiveSmallIntegerField("Tahun acuan", validators=[MinValueValidator(1900), MaxValueValidator(9998)])
    sumber = models.CharField("Sumber harga/catatan", max_length=250, blank=True)
    aktif = models.BooleanField("Aktif", default=True)
    diubah = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-tahun", "nama"]

    def __str__(self):
        return f"{self.nama} · {self.tahun}"


class FilterLaporanTersimpan(models.Model):
    pengguna = models.ForeignKey(Pengguna, on_delete=models.CASCADE, related_name="filter_laporan")
    jenis = models.CharField(max_length=50)
    nama = models.CharField("Nama filter", max_length=100)
    parameter = models.JSONField(default=dict)
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-dibuat"]
        constraints = [models.UniqueConstraint(fields=["pengguna", "jenis", "nama"],
                                               name="filter_pengguna_jenis_nama")]
