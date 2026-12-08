from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from .alur import AlurError
from .alur_dana import lepas_sumber, pasang_sumber
from .alur_pengeluaran import jalankan_aksi_pengeluaran, periksa_alokasi, simpan_alokasi
from .berkas import simpan_dokumen
from .keuangan import mutasi_kas, realisasi_kegiatan, ringkas_sumber, saldo_kas
from .models import (
    Dokumen, KasRekening, KegiatanPanitia, Pengeluaran, Pengguna, Peran, SumberDana,
)
from .test_dana import DanaDasar, pdf
from .test_kegiatan_rab import SANDI


class PengeluaranDasar(DanaDasar):
    def setUp(self):
        super().setUp()
        # Ketua Panitia = self.ketua (penyetuju); self.panitia = Bendahara Kegiatan (pencatat).
        self.ketua = Pengguna.objects.create_user("ketua1", password=SANDI, peran=Peran.PANITIA)
        self.k.ketua = self.ketua
        self.k.save()
        KegiatanPanitia.objects.create(kegiatan=self.k, pengguna=self.panitia, bendahara=True)
        self.tunai.saldo_awal = 1_000_000
        self.tunai.save()
        self.rab = self.proses_sampai_disetujui(self.rab_siap(self.k))  # K01 25.000, K02 100.000
        self.k.refresh_from_db()

    def buat(self, nominal=10_000, kategori=None, alok=None, bukti=True, kas=None, metode="tunai"):
        p = Pengeluaran.objects.create(
            kegiatan=self.k, kategori=kategori or self.kat1, penerima="Toko Berkah",
            tanggal=date.today(), uraian="Belanja", nominal=nominal, metode=metode,
            kas=kas or self.tunai, dibuat_oleh=self.panitia)
        simpan_alokasi(p, alok or {self.ks: nominal})
        if bukti:
            simpan_dokumen(self.k, Dokumen.Jenis.BUKTI_PENGELUARAN, "pengeluaran", p.pk,
                           p.nomor_bukti, self.panitia,
                           [("nota.pdf", b"%PDF-1.4 x", "application/pdf", ".pdf")])
        return p

    def terima(self, nominal=500_000):
        self.terverifikasi(nominal=nominal)

    def selesai(self, **kw):
        p = self.buat(**kw)
        jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)
        jalankan_aksi_pengeluaran(p.pk, "verifikasi", self.ketua)
        p.refresh_from_db()
        return p


class AlurPengeluaranTest(PengeluaranDasar):
    def test_nomor_bukti(self):
        p = self.buat()
        self.assertRegex(p.nomor_bukti, r"^KLR-\d{4}-KGT\d{3}-0001$")
        self.assertTrue(self.buat().nomor_bukti.endswith("-0002"))

    def test_ajukan_wajib_rab_disetujui(self):
        k2 = self.keg()
        KegiatanPanitia.objects.create(kegiatan=k2, pengguna=self.panitia2, bendahara=True)
        ks2 = pasang_sumber(k2, self.panitia, self.sd, 0)
        p = Pengeluaran.objects.create(
            kegiatan=k2, kategori=self.kat1, penerima="X", tanggal=date.today(), uraian="x",
            nominal=1000, metode="tunai", kas=self.tunai, dibuat_oleh=self.panitia)
        simpan_alokasi(p, {ks2: 1000})
        simpan_dokumen(k2, Dokumen.Jenis.BUKTI_PENGELUARAN, "pengeluaran", p.pk, p.nomor_bukti,
                       self.panitia, [("n.pdf", b"%PDF-1.4 x", "application/pdf", ".pdf")])
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia2)

    def test_ajukan_wajib_bukti(self):
        p = self.buat(bukti=False)
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)

    def test_dalam_anggaran_langsung_terverifikasi(self):
        self.terima()
        p = self.selesai(nominal=10_000)
        self.assertEqual(p.status, "terverifikasi")
        self.assertFalse(p.perlu_persetujuan)
        self.assertEqual(ringkas_sumber(self.ks)["terpakai"], 10_000)
        self.assertEqual(ringkas_sumber(self.ks)["saldo"], 490_000)
        self.assertEqual(saldo_kas(self.tunai), 1_000_000 + 500_000 - 10_000)

    def test_lebih_anggaran_perlu_pimpinan(self):
        self.terima()
        p = self.buat(nominal=30_000)  # anggaran K01 hanya 25.000
        jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)
        jalankan_aksi_pengeluaran(p.pk, "verifikasi", self.ketua)
        p.refresh_from_db()
        self.assertEqual(p.status, "menunggu_persetujuan")
        self.assertTrue(p.lebih_anggaran)
        self.assertEqual(ringkas_sumber(self.ks)["terpakai"], 0)  # belum dihitung
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "setujui", self.keuangan)
        jalankan_aksi_pengeluaran(p.pk, "setujui", self.pimpinan)
        p.refresh_from_db()
        self.assertEqual(p.status, "terverifikasi")
        self.assertEqual(p.disetujui_oleh, self.pimpinan)
        self.assertEqual(ringkas_sumber(self.ks)["terpakai"], 30_000)

    def test_lebih_saldo_sumber_perlu_pimpinan(self):
        p = self.buat(nominal=20_000)  # belum ada penerimaan: saldo sumber 0
        jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)
        jalankan_aksi_pengeluaran(p.pk, "verifikasi", self.ketua)
        p.refresh_from_db()
        self.assertEqual(p.status, "menunggu_persetujuan")
        self.assertTrue(p.lebih_dana)
        self.assertFalse(p.lebih_anggaran)

    def test_akumulasi_anggaran_kategori(self):
        self.terima()
        self.selesai(nominal=20_000)
        p2 = self.buat(nominal=10_000)  # total 30.000 > 25.000
        jalankan_aksi_pengeluaran(p2.pk, "ajukan", self.panitia)
        jalankan_aksi_pengeluaran(p2.pk, "verifikasi", self.ketua)
        p2.refresh_from_db()
        self.assertEqual(p2.status, "menunggu_persetujuan")

    def test_saldo_kas_tidak_cukup(self):
        self.terima()
        self.tunai.saldo_awal = 0
        self.tunai.save()
        p = self.buat(nominal=900_000, kategori=self.kat2)
        # saldo kas tunai = 500.000 (penerimaan) < 900.000
        jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "verifikasi", self.ketua)

    def test_pengeluaran_gabungan_dua_sumber(self):
        sd2 = SumberDana.objects.get(kode="SD02")
        ks2 = pasang_sumber(self.k, self.panitia, sd2, 0)
        self.terima(nominal=100_000)
        from .models import Penerimaan
        from .alur_dana import jalankan_aksi_penerimaan
        p2 = Penerimaan.objects.create(
            kegiatan=self.k, sumber=ks2, pemberi="Donatur 2", tanggal=date.today(),
            uraian="Infak 2", nominal=100_000, metode="tunai", kas=self.tunai,
            dibuat_oleh=self.panitia)
        simpan_dokumen(self.k, Dokumen.Jenis.BUKTI_PENERIMAAN, "penerimaan", p2.pk,
                       p2.nomor_bukti, self.panitia,
                       [("a.pdf", b"%PDF-1.4 x", "application/pdf", ".pdf")])
        jalankan_aksi_penerimaan(p2.pk, "ajukan", self.panitia)
        jalankan_aksi_penerimaan(p2.pk, "verifikasi", self.keuangan)
        p = self.selesai(nominal=20_000, alok={self.ks: 12_000, ks2: 8_000})
        self.assertEqual(p.status, "terverifikasi")
        self.assertEqual(ringkas_sumber(self.ks)["terpakai"], 12_000)
        self.assertEqual(ringkas_sumber(ks2)["terpakai"], 8_000)

    def test_dana_terbatas_hanya_kategori_diizinkan(self):
        sd2 = SumberDana.objects.get(kode="SD02")
        sd2.jenis_penggunaan = SumberDana.Jenis.TERBATAS
        sd2.save()
        sd2.kategori_diizinkan.set([self.kat2])
        ks2 = pasang_sumber(self.k, self.panitia, sd2, 0)
        with self.assertRaises(AlurError):
            periksa_alokasi(self.k, self.kat1, 1000, {ks2: 1000})
        periksa_alokasi(self.k, self.kat2, 1000, {ks2: 1000})

    def test_total_alokasi_harus_sama_nominal(self):
        with self.assertRaises(AlurError):
            periksa_alokasi(self.k, self.kat1, 1000, {self.ks: 900})
        with self.assertRaises(AlurError):
            periksa_alokasi(self.k, self.kat1, 1000, {})

    def test_alokasi_sumber_kegiatan_lain_ditolak(self):
        k2 = self.keg()
        ks2 = pasang_sumber(k2, self.panitia, self.sd, 0)
        with self.assertRaises(AlurError):
            periksa_alokasi(self.k, self.kat1, 1000, {ks2: 1000})

    def test_pemisahan_tugas(self):
        p = self.buat()
        jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "verifikasi", self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "verifikasi", self.panitia2)

    def test_kembalikan_lalu_ajukan_ulang(self):
        p = self.buat()
        jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "kembalikan", self.ketua, "")
        jalankan_aksi_pengeluaran(p.pk, "kembalikan", self.ketua, "Nota buram")
        p.refresh_from_db()
        self.assertTrue(p.bisa_diedit)
        jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)

    def test_pimpinan_tolak(self):
        p = self.buat(nominal=30_000)
        jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)
        jalankan_aksi_pengeluaran(p.pk, "verifikasi", self.ketua)
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "tolak", self.pimpinan, "")
        jalankan_aksi_pengeluaran(p.pk, "tolak", self.pimpinan, "Terlalu mahal")
        p.refresh_from_db()
        self.assertEqual(p.status, "dikembalikan")
        self.assertFalse(p.lebih_anggaran)

    def test_batalkan_mengembalikan_saldo(self):
        self.terima()
        p = self.selesai(nominal=10_000)
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "batalkan", self.keuangan, "")
        jalankan_aksi_pengeluaran(p.pk, "batalkan", self.keuangan, "Salah input")
        self.assertEqual(ringkas_sumber(self.ks)["terpakai"], 0)
        self.assertEqual(saldo_kas(self.tunai), 1_500_000)

    def test_hapus_draft(self):
        p = self.buat()
        jalankan_aksi_pengeluaran(p.pk, "hapus", self.panitia)
        self.assertFalse(Pengeluaran.objects.filter(pk=p.pk).exists())

    def test_sumber_tidak_bisa_dilepas_setelah_dipakai(self):
        self.buat()
        with self.assertRaises(AlurError):
            lepas_sumber(self.ks.pk, self.panitia)

    def test_realisasi_per_kategori(self):
        self.terima()
        self.selesai(nominal=10_000)
        baris, tot = realisasi_kegiatan(self.k)
        k01 = [b for b in baris if b["kategori"].pk == self.kat1.pk][0]
        self.assertEqual((k01["anggaran"], k01["realisasi"], k01["sisa"], k01["persen"]),
                         (25_000, 10_000, 15_000, 40))
        self.assertEqual(tot["anggaran"], 125_000)

    def test_mutasi_kas_memuat_pengeluaran(self):
        self.terima()
        self.selesai(nominal=10_000)
        awal, baris = mutasi_kas(self.tunai)
        keluar = [b for b in baris if b["keluar"]]
        self.assertEqual(len(keluar), 1)
        self.assertEqual(baris[-1]["saldo"], saldo_kas(self.tunai))


class HalamanPengeluaranTest(PengeluaranDasar):
    def test_simpan_lewat_form_dan_ajukan(self):
        self.terima()
        self.masuk(self.panitia)
        r = self.client.post(reverse("pengeluaran_baru", args=[self.k.pk]), {
            "kategori": self.kat1.pk, "penerima": "Toko Berkah",
            "tanggal": date.today().isoformat(), "uraian": "Nasi kotak", "nominal": "20000",
            "metode": "tunai", "kas": self.tunai.pk, f"alokasi_{self.ks.pk}": "",
            "bukti": [pdf()], "simpan": "ajukan"})
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        p = Pengeluaran.objects.get()
        self.assertEqual(p.status, "menunggu_verifikasi")
        self.assertEqual(p.alokasi.get().nominal, 20_000)

    def test_form_menolak_total_tidak_sama(self):
        sd2 = SumberDana.objects.get(kode="SD02")
        ks2 = pasang_sumber(self.k, self.panitia, sd2, 0)
        self.masuk(self.panitia)
        r = self.client.post(reverse("pengeluaran_baru", args=[self.k.pk]), {
            "kategori": self.kat1.pk, "penerima": "A", "tanggal": date.today().isoformat(),
            "uraian": "x", "nominal": "20000", "metode": "tunai", "kas": self.tunai.pk,
            f"alokasi_{self.ks.pk}": "5000", f"alokasi_{ks2.pk}": "5000", "simpan": "draft"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Pengeluaran.objects.exists())

    def test_form_ditolak_bila_rab_belum_disetujui(self):
        k2 = self.keg()
        KegiatanPanitia.objects.create(kegiatan=k2, pengguna=self.panitia, bendahara=True)
        pasang_sumber(k2, self.panitia, self.sd, 0)
        self.masuk(self.panitia)
        r = self.client.get(reverse("pengeluaran_baru", args=[k2.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("kegiatan_detail", args=[k2.pk]), r["Location"])

    def test_semua_halaman_tampil(self):
        self.terima()
        p = self.selesai(nominal=10_000)
        urls = [reverse("pengeluaran_list", args=[self.k.pk]),
                reverse("pengeluaran_detail", args=[p.pk]),
                reverse("pengeluaran_cetak", args=[p.pk]),
                reverse("pendanaan", args=[self.k.pk]), reverse("dashboard"),
                reverse("kegiatan_detail", args=[self.k.pk])]
        for u in (self.panitia, self.keuangan, self.pimpinan, self.admin):
            self.masuk(u)
            for url in urls:
                self.assertEqual(self.client.get(url).status_code, 200, (u.peran, url))
        for u in (self.keuangan, self.pimpinan):
            self.masuk(u)
            self.assertEqual(self.client.get(reverse("kas_list")).status_code, 200)
            self.assertEqual(self.client.get(reverse("kas_detail", args=[self.tunai.pk])).status_code, 200)
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("pengeluaran_baru", args=[self.k.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("pengeluaran_ubah", args=[p.pk])).status_code, 302)

    def test_panitia_lain_tidak_bisa_melihat(self):
        p = self.buat()
        self.masuk(self.panitia2)
        for url in (reverse("pengeluaran_list", args=[self.k.pk]),
                    reverse("pengeluaran_detail", args=[p.pk]),
                    reverse("pengeluaran_cetak", args=[p.pk])):
            self.assertEqual(self.client.get(url).status_code, 404, url)

    def test_pimpinan_dan_keuangan_tidak_boleh_mencatat(self):
        for u in (self.pimpinan, self.keuangan):
            self.masuk(u)
            self.assertEqual(
                self.client.get(reverse("pengeluaran_baru", args=[self.k.pk])).status_code, 403)

    def test_cetak_hanya_terverifikasi(self):
        p = self.buat()
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("pengeluaran_cetak", args=[p.pk])).status_code, 302)

    def test_aksi_lewat_halaman_dan_tugas_beranda(self):
        p = self.buat()
        jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)
        self.masuk(self.ketua)
        self.assertContains(self.client.get(reverse("dashboard")), p.nomor_bukti)
        r = self.client.post(reverse("pengeluaran_aksi", args=[p.pk]), {"aksi": "verifikasi"})
        self.assertEqual(r.status_code, 302)
