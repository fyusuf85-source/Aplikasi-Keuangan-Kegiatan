import shutil
import tempfile
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from .alur import AlurError
from .alur_dana import (
    batalkan_transfer, buat_transfer, catat_rekonsiliasi, jalankan_aksi_penerimaan,
    lepas_sumber, pasang_sumber, ubah_rencana,
)
from .keuangan import ringkas_sumber, saldo_kas
from .models import (
    Dokumen, KasRekening, Penerimaan, SumberDana, TransferInternal,
)
from .test_kegiatan_rab import Dasar

def _buat_png():
    import struct
    import zlib

    def blok(tipe, isi):
        return (struct.pack(">I", len(isi)) + tipe + isi
                + struct.pack(">I", zlib.crc32(tipe + isi) & 0xFFFFFFFF))
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\xff\x00\x00")
    return b"\x89PNG\r\n\x1a\n" + blok(b"IHDR", ihdr) + blok(b"IDAT", idat) + blok(b"IEND", b"")


PNG = _buat_png()
MEDIA = tempfile.mkdtemp()


def pdf(n=100):
    return SimpleUploadedFile("bukti.pdf", b"%PDF-1.4\n" + b"x" * n, "application/pdf")


@override_settings(MEDIA_ROOT=MEDIA)
class DanaDasar(Dasar):
    def setUp(self):
        super().setUp()
        self.k = self.keg()
        self.sd = SumberDana.objects.get(kode="SD01")
        self.tunai = KasRekening.objects.get(kode="KAS01")
        self.bank = KasRekening.objects.get(kode="KAS02")
        self.ks = pasang_sumber(self.k, self.panitia, self.sd, 1_000_000)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def buat_penerimaan(self, nominal=500_000, bukti=True):
        p = Penerimaan.objects.create(
            kegiatan=self.k, sumber=self.ks, pemberi="Donatur", tanggal=date.today(),
            uraian="Infak", nominal=nominal, metode="tunai", kas=self.tunai,
            dibuat_oleh=self.panitia)
        if bukti:
            from .berkas import simpan_dokumen
            simpan_dokumen(self.k, Dokumen.Jenis.BUKTI_PENERIMAAN, "penerimaan", p.pk,
                           p.nomor_bukti, self.panitia, [("a.pdf", b"%PDF-1.4 x", "application/pdf", ".pdf")])
        return p

    def terverifikasi(self, **kw):
        p = self.buat_penerimaan(**kw)
        jalankan_aksi_penerimaan(p.pk, "ajukan", self.panitia)
        jalankan_aksi_penerimaan(p.pk, "verifikasi", self.keuangan)
        p.refresh_from_db()
        return p


class SumberDanaTest(DanaDasar):
    def test_pasang_ganda_ditolak(self):
        with self.assertRaises(AlurError):
            pasang_sumber(self.k, self.panitia, self.sd, 0)

    def test_panitia_lain_tidak_boleh(self):
        with self.assertRaises(AlurError):
            pasang_sumber(self.k, self.panitia2, SumberDana.objects.get(kode="SD02"), 0)

    def test_ubah_dan_lepas(self):
        ubah_rencana(self.ks.pk, self.panitia, 2_000_000)
        self.ks.refresh_from_db()
        self.assertEqual(self.ks.rencana_nominal, 2_000_000)
        lepas_sumber(self.ks.pk, self.panitia)
        self.assertEqual(self.k.sumber_dana_list.count(), 0)

    def test_lepas_ditolak_jika_ada_penerimaan(self):
        self.buat_penerimaan(bukti=False)
        with self.assertRaises(AlurError):
            lepas_sumber(self.ks.pk, self.panitia)


class PenerimaanAlurTest(DanaDasar):
    def test_nomor_bukti(self):
        p = self.buat_penerimaan(bukti=False)
        self.assertRegex(p.nomor_bukti, r"^TRM-\d{4}-KGT\d{3}-0001$")
        p2 = self.buat_penerimaan(bukti=False)
        self.assertTrue(p2.nomor_bukti.endswith("-0002"))

    def test_ajukan_wajib_bukti(self):
        p = self.buat_penerimaan(bukti=False)
        with self.assertRaises(AlurError):
            jalankan_aksi_penerimaan(p.pk, "ajukan", self.panitia)

    def test_verifikasi_mengubah_saldo(self):
        self.terverifikasi(nominal=500_000)
        r = ringkas_sumber(self.ks)
        self.assertEqual(r["diterima"], 500_000)
        self.assertEqual(r["saldo"], 500_000)
        self.assertEqual(r["kurang"], 500_000)
        self.assertEqual(saldo_kas(self.tunai), self.tunai.saldo_awal + 500_000)

    def test_belum_verifikasi_tidak_dihitung(self):
        p = self.buat_penerimaan()
        jalankan_aksi_penerimaan(p.pk, "ajukan", self.panitia)
        r = ringkas_sumber(self.ks)
        self.assertEqual(r["diterima"], 0)
        self.assertEqual(r["menunggu"], 500_000)

    def test_pemisahan_tugas(self):
        p = self.buat_penerimaan()
        jalankan_aksi_penerimaan(p.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi_penerimaan(p.pk, "verifikasi", self.panitia)

    def test_panitia_tidak_boleh_verifikasi(self):
        p = self.buat_penerimaan()
        jalankan_aksi_penerimaan(p.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi_penerimaan(p.pk, "verifikasi", self.panitia2)

    def test_kembalikan_wajib_alasan_lalu_edit_ulang(self):
        p = self.buat_penerimaan()
        jalankan_aksi_penerimaan(p.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi_penerimaan(p.pk, "kembalikan", self.keuangan, "")
        jalankan_aksi_penerimaan(p.pk, "kembalikan", self.keuangan, "Bukti buram")
        p.refresh_from_db()
        self.assertEqual(p.status, "dikembalikan")
        self.assertTrue(p.bisa_diedit)
        jalankan_aksi_penerimaan(p.pk, "ajukan", self.panitia)

    def test_terverifikasi_terkunci_dan_batal_butuh_alasan(self):
        p = self.terverifikasi()
        self.assertFalse(p.bisa_diedit)
        with self.assertRaises(AlurError):
            jalankan_aksi_penerimaan(p.pk, "batalkan", self.keuangan, "")
        jalankan_aksi_penerimaan(p.pk, "batalkan", self.keuangan, "Salah input")
        self.assertEqual(ringkas_sumber(self.ks)["diterima"], 0)

    def test_batal_ditolak_jika_saldo_kas_negatif(self):
        p = self.terverifikasi(nominal=500_000)
        saldo = saldo_kas(self.tunai)
        buat_transfer(self.keuangan, date.today(), self.tunai, self.bank, saldo, "tarik")
        with self.assertRaises(AlurError):
            jalankan_aksi_penerimaan(p.pk, "batalkan", self.keuangan, "Salah")

    def test_hapus_draft(self):
        p = self.buat_penerimaan()
        jalankan_aksi_penerimaan(p.pk, "hapus", self.panitia)
        self.assertFalse(Penerimaan.objects.filter(pk=p.pk).exists())
        self.assertFalse(Dokumen.objects.exists())

    def test_riwayat_dan_notifikasi(self):
        p = self.buat_penerimaan()
        jalankan_aksi_penerimaan(p.pk, "ajukan", self.panitia)
        from .models import Notifikasi, RiwayatPersetujuan
        self.assertTrue(RiwayatPersetujuan.objects.filter(jenis_objek="penerimaan", objek_id=p.pk).exists())
        self.assertTrue(Notifikasi.objects.filter(pengguna=self.keuangan).exists())


class TransferRekonTest(DanaDasar):
    def test_transfer_tidak_mengubah_penerimaan_dan_total_kas(self):
        self.terverifikasi(nominal=500_000)
        total_sebelum = saldo_kas(self.tunai) + saldo_kas(self.bank)
        buat_transfer(self.keuangan, date.today(), self.tunai, self.bank, 200_000, "setor")
        self.assertEqual(saldo_kas(self.tunai) + saldo_kas(self.bank), total_sebelum)
        self.assertEqual(ringkas_sumber(self.ks)["diterima"], 500_000)

    def test_aturan_transfer(self):
        with self.assertRaises(AlurError):
            buat_transfer(self.keuangan, date.today(), self.tunai, self.tunai, 1, "x")
        with self.assertRaises(AlurError):
            buat_transfer(self.keuangan, date.today(), self.tunai, self.bank, 10**12, "x")
        with self.assertRaises(AlurError):
            buat_transfer(self.keuangan, date.today() + timedelta(days=2), self.tunai, self.bank, 1, "x")
        with self.assertRaises(AlurError):
            buat_transfer(self.panitia, date.today(), self.tunai, self.bank, 1, "x")

    def test_batal_transfer(self):
        self.terverifikasi(nominal=500_000)
        t = buat_transfer(self.keuangan, date.today(), self.tunai, self.bank, 100_000, "setor")
        self.assertRegex(t.nomor, r"^TRF-\d{4}-\d{4}$")
        with self.assertRaises(AlurError):
            batalkan_transfer(t.pk, self.keuangan, "")
        batalkan_transfer(t.pk, self.keuangan, "salah")
        t.refresh_from_db()
        self.assertEqual(t.status, TransferInternal.Status.DIBATALKAN)

    def test_rekonsiliasi_selisih(self):
        self.terverifikasi(nominal=500_000)
        sistem = saldo_kas(self.tunai)
        r = catat_rekonsiliasi(self.tunai, self.keuangan, sistem - 5_000, "kurang")
        self.assertEqual(r.selisih, -5_000)
        with self.assertRaises(AlurError):
            catat_rekonsiliasi(self.tunai, self.panitia, 0)

    def test_saldo_awal_terkunci_setelah_transaksi(self):
        from .forms import KasRekeningForm
        f = KasRekeningForm(instance=self.tunai)
        self.assertFalse(f.fields["saldo_awal"].disabled)
        self.terverifikasi()
        f = KasRekeningForm(instance=KasRekening.objects.get(pk=self.tunai.pk))
        self.assertTrue(f.fields["saldo_awal"].disabled)


class BerkasTest(DanaDasar):
    def test_png_dan_pdf_valid(self):
        from .berkas import periksa_berkas
        self.assertEqual(periksa_berkas(pdf())[2], "application/pdf")
        self.assertEqual(periksa_berkas(SimpleUploadedFile("a.png", PNG))[2], "image/png")

    def test_tipe_palsu_ditolak(self):
        from .berkas import BerkasError, periksa_berkas
        with self.assertRaises(BerkasError):
            periksa_berkas(SimpleUploadedFile("virus.pdf", b"MZ\x90\x00 bukan pdf"))
        with self.assertRaises(BerkasError):
            periksa_berkas(SimpleUploadedFile("kosong.pdf", b""))

    def test_pdf_lebih_5mb_ditolak(self):
        from .berkas import BerkasError, periksa_berkas
        with self.assertRaises(BerkasError):
            periksa_berkas(pdf(5 * 1024 * 1024 + 10))


class HalamanTest(DanaDasar):
    def test_unggah_lewat_form_dan_ajukan(self):
        self.masuk(self.panitia)
        r = self.client.post(reverse("penerimaan_baru", args=[self.k.pk]), {
            "sumber": self.ks.pk, "pemberi": "", "tanggal": date.today().isoformat(),
            "uraian": "Infak jamaah", "nominal": "750000", "metode": "tunai",
            "kas": self.tunai.pk, "bukti": [pdf()], "simpan": "ajukan"})
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        p = Penerimaan.objects.get()
        self.assertEqual(p.status, "menunggu_verifikasi")
        self.assertEqual(p.pemberi, self.sd.pemberi or self.sd.nama)
        self.assertEqual(Dokumen.objects.count(), 1)

    def test_metode_dan_kas_harus_cocok(self):
        self.masuk(self.panitia)
        r = self.client.post(reverse("penerimaan_baru", args=[self.k.pk]), {
            "sumber": self.ks.pk, "pemberi": "A", "tanggal": date.today().isoformat(),
            "uraian": "x", "nominal": "1000", "metode": "transfer", "kas": self.tunai.pk,
            "simpan": "draft"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Penerimaan.objects.exists())

    def test_tanggal_masa_depan_ditolak(self):
        self.masuk(self.panitia)
        r = self.client.post(reverse("penerimaan_baru", args=[self.k.pk]), {
            "sumber": self.ks.pk, "pemberi": "A", "tanggal": (date.today() + timedelta(days=3)).isoformat(),
            "uraian": "x", "nominal": "1000", "metode": "tunai", "kas": self.tunai.pk,
            "simpan": "draft"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Penerimaan.objects.exists())

    def test_semua_halaman_tampil(self):
        p = self.terverifikasi()
        d = Dokumen.objects.first()
        urls = [reverse("pendanaan", args=[self.k.pk]), reverse("penerimaan_list", args=[self.k.pk]),
                reverse("penerimaan_detail", args=[p.pk]), reverse("penerimaan_cetak", args=[p.pk]),
                reverse("dokumen_unduh", args=[d.pk]), reverse("dashboard"),
                reverse("kegiatan_detail", args=[self.k.pk])]
        for u in (self.panitia, self.keuangan, self.pimpinan, self.admin):
            self.masuk(u)
            for url in urls:
                self.assertEqual(self.client.get(url).status_code, 200, (u.peran, url))
        for u in (self.keuangan, self.pimpinan):
            self.masuk(u)
            self.assertEqual(self.client.get(reverse("kas_list")).status_code, 200)
            self.assertEqual(self.client.get(reverse("kas_detail", args=[self.tunai.pk])).status_code, 200)
        self.masuk(self.keuangan)
        self.assertEqual(self.client.get(reverse("transfer_baru")).status_code, 200)
        self.assertEqual(self.client.get(reverse("penerimaan_baru", args=[self.k.pk])).status_code, 403)

    def test_panitia_lain_tidak_bisa_melihat(self):
        p = self.terverifikasi()
        d = Dokumen.objects.first()
        self.masuk(self.panitia2)
        for url in (reverse("pendanaan", args=[self.k.pk]), reverse("penerimaan_detail", args=[p.pk]),
                    reverse("dokumen_unduh", args=[d.pk]), reverse("penerimaan_cetak", args=[p.pk])):
            self.assertEqual(self.client.get(url).status_code, 404, url)

    def test_panitia_dilarang_ke_kas(self):
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("kas_list")).status_code, 403)

    def test_pimpinan_hanya_baca_di_kas(self):
        self.masuk(self.pimpinan)
        self.assertEqual(self.client.get(reverse("transfer_baru")).status_code, 403)
        r = self.client.post(reverse("rekonsiliasi_simpan", args=[self.tunai.pk]),
                             {"saldo_nyata": "0", "catatan": ""})
        self.assertEqual(r.status_code, 403)

    def test_cetak_hanya_terverifikasi(self):
        p = self.buat_penerimaan()
        self.masuk(self.panitia)
        r = self.client.get(reverse("penerimaan_cetak", args=[p.pk]))
        self.assertEqual(r.status_code, 302)

    def test_aksi_lewat_halaman(self):
        p = self.buat_penerimaan()
        jalankan_aksi_penerimaan(p.pk, "ajukan", self.panitia)
        self.masuk(self.keuangan)
        r = self.client.post(reverse("penerimaan_aksi", args=[p.pk]), {"aksi": "verifikasi"})
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.status, "terverifikasi")
