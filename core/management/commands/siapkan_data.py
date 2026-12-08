"""Mengisi pengaturan awal sesuai keputusan blueprint. Aman dijalankan berulang."""
from django.core.management.base import BaseCommand

from core.models import (
    JenisKegiatan, KasRekening, KategoriBelanja, PeranIzin, SeksiKegiatan, SumberDana,
)
from core.permissions import IZIN_AWAL, IZIN_TAMBAHAN

# (kode, nama, kode akun baku, cakupan)
KATEGORI = [
    ("K01", "Konsumsi", "5.01",
     "Makan, minum, snack, air mineral untuk peserta, panitia, tamu, dan rapat."),
    ("K02", "Perlengkapan dan peralatan", "5.02",
     "Alat tulis, dekorasi, perlengkapan acara, bahan praktik, dan barang habis pakai."),
    ("K03", "Honorarium dan transportasi", "5.03",
     "Honor pembicara/narasumber/MC/panitia, uang saku, ongkos dan bahan bakar."),
    ("K04", "Publikasi dan dokumentasi", "5.04",
     "Spanduk, poster, undangan, cetak, foto, video, dan dokumentasi."),
    ("K05", "Akomodasi", "5.05",
     "Penginapan dan tempat bermalam peserta atau tamu."),
    ("K06", "Hadiah dan penghargaan", "5.06",
     "Hadiah lomba, piala, piagam, sertifikat, bingkisan, dan kenang-kenangan."),
    ("K07", "Sewa tempat/sound system", "5.07",
     "Sewa gedung/lokasi, tenda, kursi, panggung, sound system, dan perlengkapan sewaan."),
    ("K08", "Lain-lain", "5.08",
     "Belanja yang tidak masuk kategori lain. Wajib diberi keterangan yang jelas."),
    ("K99", "Dana tak terduga", "5.99",
     "Cadangan otomatis dari persen RAB. Dipakai hanya untuk kebutuhan di luar rencana."),
]

SEKSI = ["Acara", "Konsumsi", "Perlengkapan", "Humas dan Publikasi", "Dokumentasi", "Keamanan",
         "Kesehatan", "Transportasi", "Akomodasi", "Sekretariat", "Umum"]

SUMBER = [
    ("SD01", "Dana Pesantren", SumberDana.Kategori.INTERNAL),
    ("SD02", "Dana Yayasan", SumberDana.Kategori.INTERNAL),
    ("SD03", "Bantuan Pemerintah", SumberDana.Kategori.PEMERINTAH),
    ("SD04", "Sponsor", SumberDana.Kategori.PIHAK_KETIGA),
    ("SD05", "Donatur", SumberDana.Kategori.PIHAK_KETIGA),
    ("SD06", "Iuran Peserta/Santri", SumberDana.Kategori.PESERTA),
    ("SD07", "Kontribusi Wali Santri", SumberDana.Kategori.PESERTA),
    ("SD08", "Hasil Usaha/Penjualan", SumberDana.Kategori.USAHA),
    ("SD09", "Sumber Dana Lainnya", SumberDana.Kategori.LAINNYA),
]

JENIS_KEGIATAN = [
    "Penerimaan Santri Baru (PSB)", "Wisuda Santri", "Dauroh", "Perlombaan",
    "Kegiatan Tahunan Pesantren", "Kegiatan Operasional Lainnya",
]


class Command(BaseCommand):
    help = "Mengisi hak akses awal, kategori belanja, sumber dana, jenis kegiatan, dan kas contoh."

    def handle(self, *args, **options):
        if not PeranIzin.objects.exists():
            PeranIzin.objects.bulk_create(
                PeranIzin(peran=peran, izin=izin)
                for peran, daftar in IZIN_AWAL.items() for izin in daftar
            )
            self.stdout.write("Hak akses awal dibuat.")

        # Izin baru (mis. pencairan dana) dipasang sekali pada database lama.
        for peran, daftar in IZIN_TAMBAHAN.items():
            for izin in daftar:
                if not PeranIzin.objects.filter(izin=izin).exists():
                    PeranIzin.objects.create(peran=peran, izin=izin)
                    self.stdout.write(f"Izin baru dipasang: {izin} untuk {peran}.")

        for kode, nama, kode_akun, cakupan in KATEGORI:
            kat, _ = KategoriBelanja.objects.get_or_create(
                kode=kode, defaults={"nama": nama, "kode_akun": kode_akun, "cakupan": cakupan})
            # database lama: lengkapi kode akun/cakupan bila masih kosong (tidak menimpa isian Administrator)
            ubah = []
            if not kat.kode_akun:
                kat.kode_akun = kode_akun
                ubah.append("kode_akun")
            if not kat.cakupan:
                kat.cakupan = cakupan
                ubah.append("cakupan")
            if ubah:
                kat.save(update_fields=ubah)
        for nama in SEKSI:
            SeksiKegiatan.objects.get_or_create(nama=nama)
        for kode, nama, kategori in SUMBER:
            SumberDana.objects.get_or_create(
                kode=kode, defaults={"nama": nama, "kategori": kategori})
        for nama in JENIS_KEGIATAN:
            JenisKegiatan.objects.get_or_create(nama=nama)
        KasRekening.objects.get_or_create(
            kode="KAS01", defaults={"nama": "Kas Tunai", "jenis": KasRekening.Jenis.TUNAI})
        KasRekening.objects.get_or_create(
            kode="KAS02", defaults={"nama": "Rekening Bank",
                                    "jenis": KasRekening.Jenis.BANK})
        self.stdout.write(self.style.SUCCESS("Data awal siap."))
