from django.urls import reverse

from .alur import AlurError
from .alur_dana import pasang_sumber
from .alur_lpj import buat_lpj, jalankan_aksi_lpj, masalah_kesiapan, simpan_sisa
from .berkas import simpan_dokumen
from .keuangan import mutasi_kas, ringkas_sumber, saldo_kas
from .laporan import ambil_kop
from .models import Dokumen, Kegiatan, LPJ, LPJSisaDana, Penerimaan, PengaturanKop
from .test_pengeluaran import PengeluaranDasar

T = LPJSisaDana.Tindak


class LPJDasar(PengeluaranDasar):
    def setUp(self):
        super().setUp()
        self.terima(500_000)
        self.selesai(nominal=100_000, kategori=self.kat2)  # anggaran K02 = 100.000; sisa 400.000
        self.k.refresh_from_db()

    def sisa(self, lpj, nominal=400_000, tindak=T.KEMBALI, tujuan=None, ket=""):
        simpan_sisa(lpj, [{"sumber": self.ks, "nominal": nominal, "tindak_lanjut": tindak,
                           "kas": self.tunai, "kegiatan_tujuan": tujuan, "keterangan": ket}])

    def lpj_siap(self):
        lpj = buat_lpj(self.k, self.panitia)
        lpj.ringkasan_pelaksanaan = "Kegiatan berjalan lancar dan diikuti seluruh peserta."
        lpj.save()
        self.sisa(lpj)
        return lpj

    def sahkan_penuh(self, lpj):
        jalankan_aksi_lpj(lpj.pk, "ajukan", self.panitia)
        jalankan_aksi_lpj(lpj.pk, "periksa", self.keuangan)
        jalankan_aksi_lpj(lpj.pk, "sahkan", self.pimpinan)
        lpj.refresh_from_db()
        return lpj


class AturanLPJTest(LPJDasar):
    def test_buat_hanya_panitia_berizin_dan_sekali(self):
        with self.assertRaises(AlurError):
            buat_lpj(self.k, self.keuangan)
        with self.assertRaises(AlurError):
            buat_lpj(self.k, self.panitia2)
        a = buat_lpj(self.k, self.panitia)
        self.assertEqual(buat_lpj(self.k, self.panitia).pk, a.pk)

    def test_kegiatan_belum_aktif_ditolak(self):
        k2 = self.keg()
        with self.assertRaises(AlurError):
            buat_lpj(k2, self.panitia)

    def test_kesiapan(self):
        lpj = buat_lpj(self.k, self.panitia)
        m = " ".join(masalah_kesiapan(lpj))
        self.assertIn("ingkasan", m)
        self.assertTrue(len(masalah_kesiapan(lpj)) >= 2)  # ringkasan + sisa belum diisi
        lpj.ringkasan_pelaksanaan = "Ringkasan pelaksanaan kegiatan yang cukup."
        lpj.save()
        self.sisa(lpj, nominal=300_000)
        self.assertTrue(masalah_kesiapan(lpj))
        self.sisa(lpj)
        self.assertEqual(masalah_kesiapan(lpj), [])

    def test_lainnya_wajib_keterangan(self):
        lpj = self.lpj_siap()
        self.sisa(lpj, tindak=T.LAINNYA)
        self.assertTrue(masalah_kesiapan(lpj))
        self.sisa(lpj, tindak=T.LAINNYA, ket="Disumbangkan")
        self.assertEqual(masalah_kesiapan(lpj), [])

    def test_transaksi_belum_final_menghalangi(self):
        lpj = self.lpj_siap()
        self.buat()  # draft
        self.assertTrue(masalah_kesiapan(lpj))


class AlurLPJTest(LPJDasar):
    def test_alur_penuh_dan_sod(self):
        lpj = self.lpj_siap()
        with self.assertRaises(AlurError):
            jalankan_aksi_lpj(lpj.pk, "ajukan", self.keuangan)
        jalankan_aksi_lpj(lpj.pk, "ajukan", self.panitia)
        self.k.refresh_from_db()
        self.assertEqual(self.k.status, Kegiatan.Status.MENUNGGU_LPJ)
        self.assertTrue(self.k.terkunci)
        with self.assertRaises(AlurError):
            jalankan_aksi_lpj(lpj.pk, "sahkan", self.pimpinan)  # belum diperiksa
        jalankan_aksi_lpj(lpj.pk, "periksa", self.keuangan)
        self.k.refresh_from_db()
        self.assertEqual(self.k.status, Kegiatan.Status.LPJ_DIPERIKSA)
        with self.assertRaises(AlurError):
            jalankan_aksi_lpj(lpj.pk, "sahkan", self.keuangan)
        jalankan_aksi_lpj(lpj.pk, "sahkan", self.pimpinan)
        lpj.refresh_from_db()
        self.k.refresh_from_db()
        self.assertEqual(lpj.status, "disahkan")
        self.assertEqual(self.k.status, Kegiatan.Status.SELESAI)

    def test_kembalikan_dan_tolak_wajib_alasan_dan_membuka_kegiatan(self):
        lpj = self.lpj_siap()
        jalankan_aksi_lpj(lpj.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi_lpj(lpj.pk, "kembalikan", self.keuangan, "")
        jalankan_aksi_lpj(lpj.pk, "kembalikan", self.keuangan, "Lengkapi ringkasan")
        lpj.refresh_from_db()
        self.k.refresh_from_db()
        self.assertEqual(lpj.status, "dikembalikan")
        self.assertEqual(self.k.status, Kegiatan.Status.AKTIF)
        self.assertTrue(lpj.bisa_diedit)

    def test_lpj_diajukan_tidak_siap_ditolak(self):
        lpj = buat_lpj(self.k, self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi_lpj(lpj.pk, "ajukan", self.panitia)

    def test_pengesahan_memengaruhi_saldo(self):
        self.assertEqual(ringkas_sumber(self.ks)["saldo"], 400_000)
        kas_sebelum = saldo_kas(self.tunai)
        self.sahkan_penuh(self.lpj_siap())
        self.assertEqual(ringkas_sumber(self.ks)["saldo"], 0)
        self.assertEqual(saldo_kas(self.tunai), kas_sebelum - 400_000)
        _, baris = mutasi_kas(self.tunai)
        self.assertTrue(any(str(b["nomor"]).startswith("LPJ-") for b in baris))

    def test_bawa_ke_kegiatan_lain_membuat_penerimaan(self):
        k2 = self.keg(nama="Tujuan")
        self.proses_sampai_disetujui(self.rab_siap(k2))
        ks2 = pasang_sumber(k2, self.panitia, self.sd, 0)
        lpj = buat_lpj(self.k, self.panitia)
        lpj.ringkasan_pelaksanaan = "Kegiatan berjalan lancar dan diikuti seluruh peserta."
        lpj.save()
        self.sisa(lpj, tindak=T.BAWA, tujuan=k2)
        self.sahkan_penuh(lpj)
        p = Penerimaan.objects.get(kegiatan=k2)
        self.assertEqual(p.nominal, 400_000)
        self.assertEqual(p.status, "terverifikasi")
        self.assertEqual(ringkas_sumber(ks2)["saldo"], 400_000)

    def test_pdf_diarsipkan(self):
        lpj = self.sahkan_penuh(self.lpj_siap())
        d = Dokumen.objects.get(kegiatan=self.k, jenis=Dokumen.Jenis.LPJ)
        self.assertEqual(d.nomor_terkait, f"LPJ-{self.k.kode}")
        self.assertTrue(lpj.status == "disahkan")


class HalamanLPJTest(LPJDasar):
    def test_halaman_tampil(self):
        lpj = self.lpj_siap()
        for u in (self.panitia, self.keuangan, self.pimpinan, self.admin):
            self.masuk(u)
            for nama in ("lpj_detail", "lpj_pdf"):
                r = self.client.get(reverse(nama, args=[self.k.pk]))
                self.assertEqual(r.status_code, 200, (u.username, nama))
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("lpj_ubah", args=[self.k.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("arsip_list")).status_code, 200)

    def test_panitia_lain_404(self):
        self.lpj_siap()
        self.masuk(self.panitia2)
        self.assertEqual(self.client.get(reverse("lpj_detail", args=[self.k.pk])).status_code, 404)

    def test_form_menyimpan_dan_mengajukan(self):
        buat_lpj(self.k, self.panitia)
        self.masuk(self.panitia)
        pre = f"s{self.ks.pk}_0_"
        r = self.client.post(reverse("lpj_ubah", args=[self.k.pk]), {
            "ringkasan": "Kegiatan berjalan lancar dan diikuti seluruh peserta.",
            pre + "tindak": T.KEMBALI, pre + "nominal": "400000", pre + "kas": self.tunai.pk,
            "simpan": "ajukan"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(LPJ.objects.get(kegiatan=self.k).status, "diajukan")

    def test_aksi_lewat_halaman(self):
        lpj = self.lpj_siap()
        jalankan_aksi_lpj(lpj.pk, "ajukan", self.panitia)
        self.masuk(self.keuangan)
        r = self.client.post(reverse("lpj_aksi", args=[self.k.pk]), {"aksi": "periksa"})
        self.assertEqual(r.status_code, 302)
        lpj.refresh_from_db()
        self.assertEqual(lpj.status, "diperiksa")


class ArsipDanKopTest(LPJDasar):
    def test_unggah_dan_hapus_pendukung(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.masuk(self.panitia)
        f = SimpleUploadedFile("sk.pdf", b"%PDF-1.4 x", content_type="application/pdf")
        r = self.client.post(reverse("dokumen_unggah", args=[self.k.pk]),
                             {"berkas": f, "keterangan": "SK Panitia"})
        self.assertIn(r.status_code, (200, 302))
        d = Dokumen.objects.filter(kegiatan=self.k, jenis=Dokumen.Jenis.PENDUKUNG).first()
        self.assertIsNotNone(d, "dokumen pendukung tidak tersimpan")
        r = self.client.post(reverse("dokumen_hapus", args=[d.pk]))
        self.assertFalse(Dokumen.objects.filter(pk=d.pk).exists())

    def test_bukti_tidak_boleh_dihapus(self):
        d = Dokumen.objects.filter(kegiatan=self.k).exclude(jenis=Dokumen.Jenis.PENDUKUNG).first()
        self.masuk(self.panitia)
        self.client.post(reverse("dokumen_hapus", args=[d.pk]))
        self.assertTrue(Dokumen.objects.filter(pk=d.pk).exists())

    def test_arsip_pencarian(self):
        self.masuk(self.panitia)
        r = self.client.get(reverse("arsip_list"), {"q": self.k.kode})
        self.assertContains(r, "nota.pdf")
        self.masuk(self.panitia2)
        r = self.client.get(reverse("arsip_list"), {"q": self.k.kode})
        self.assertNotContains(r, "nota.pdf")

    def test_kop_izin_dan_pemakaian(self):
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("kop_pengaturan")).status_code, 403)
        self.masuk(self.admin)
        self.assertEqual(self.client.get(reverse("kop_pengaturan")).status_code, 200)
        PengaturanKop.objects.all().delete()
        kop = PengaturanKop.objects.create(baris_1="PESANTREN UJI", baris_2="Alamat uji")
        self.assertEqual(ambil_kop()["baris"], ["PESANTREN UJI", "Alamat uji"])
