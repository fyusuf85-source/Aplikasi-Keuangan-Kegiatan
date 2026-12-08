from django.urls import reverse

from .alur import AlurError, buat_rab
from .forms_kegiatan import KegiatanForm
from .models import AuditLog, Kegiatan, Notifikasi, TutupBuku
from .test_kegiatan_rab import Dasar
from .tutup_buku import buka_kembali, dokumen_rekap, periksa_penutupan, rekap_tahun, tutup_buku


class TutupBukuTest(Dasar):
    def selesai(self, **kw):
        k = self.keg(**kw)
        Kegiatan.objects.filter(pk=k.pk).update(status=Kegiatan.Status.SELESAI)
        k.refresh_from_db()
        return k

    def test_tidak_bisa_ditutup_bila_masih_berjalan(self):
        k = self.keg()
        Kegiatan.objects.filter(pk=k.pk).update(status=Kegiatan.Status.AKTIF)
        hasil = periksa_penutupan(2026)
        self.assertTrue(any("belum selesai" in m for m in hasil["masalah"]))
        with self.assertRaises(AlurError):
            tutup_buku(2026, self.pimpinan)
        self.assertFalse(TutupBuku.objects.filter(aktif=True).exists())

    def test_lpj_belum_disahkan_menghalangi(self):
        k = self.keg()
        Kegiatan.objects.filter(pk=k.pk).update(status=Kegiatan.Status.MENUNGGU_LPJ)
        self.assertTrue(any("LPJ belum disahkan" in m for m in periksa_penutupan(2026)["masalah"]))

    def test_tahun_tanpa_kegiatan_tidak_bisa_ditutup(self):
        with self.assertRaises(AlurError):
            tutup_buku(2026, self.pimpinan)

    def test_tutup_berhasil_dan_mengunci(self):
        k = self.selesai()
        tb = tutup_buku(2026, self.pimpinan, "Aman", None)
        self.assertTrue(tb.aktif)
        self.assertTrue(AuditLog.objects.filter(aksi="tutup_buku").exists())
        self.assertTrue(Notifikasi.objects.filter(pengguna=self.keuangan, pesan__contains="ditutup").exists())
        # kegiatan berstatus apa pun pada tahun itu terkunci
        k2 = self.keg(nama="Kegiatan Draft")
        self.assertTrue(Kegiatan.objects.get(pk=k2.pk).terkunci)
        with self.assertRaises(AlurError):
            buat_rab(Kegiatan.objects.get(pk=k2.pk), self.panitia)
        # tahun lain tidak terpengaruh
        k3 = self.keg(nama="Tahun Depan", tahun_anggaran=2027)
        self.assertFalse(Kegiatan.objects.get(pk=k3.pk).terkunci)

    def test_kegiatan_baru_pada_tahun_ditutup_ditolak(self):
        self.selesai()
        tutup_buku(2026, self.pimpinan)
        f = KegiatanForm(data={"tahun_anggaran": 2026})
        self.assertFalse(f.is_valid())
        self.assertIn("ditutup", " ".join(f.errors["tahun_anggaran"]))
        f2 = KegiatanForm(data={"tahun_anggaran": 2027})
        f2.is_valid()
        self.assertNotIn("tahun_anggaran", f2.errors)

    def test_izin(self):
        self.selesai()
        for u in (self.keuangan, self.panitia, self.admin):
            with self.assertRaises(AlurError):
                tutup_buku(2026, u)

    def test_buka_kembali_butuh_alasan_dan_membuka_kunci(self):
        k = self.selesai()
        tutup_buku(2026, self.pimpinan)
        with self.assertRaises(AlurError):
            buka_kembali(2026, self.pimpinan, "  ")
        with self.assertRaises(AlurError):
            buka_kembali(2026, self.keuangan, "koreksi")
        buka_kembali(2026, self.pimpinan, "Koreksi nominal nota")
        tb = TutupBuku.objects.get(tahun=2026)
        self.assertFalse(tb.aktif)
        self.assertEqual(tb.jumlah_buka, 1)
        self.assertTrue(AuditLog.objects.filter(aksi="buka_buku").exists())
        k2 = self.keg(nama="Baru Setelah Dibuka")
        self.assertFalse(Kegiatan.objects.get(pk=k2.pk).terkunci)
        with self.assertRaises(AlurError):
            buka_kembali(2026, self.pimpinan, "lagi")  # sudah terbuka

    def test_ditutup_dua_kali_ditolak(self):
        self.selesai()
        tutup_buku(2026, self.pimpinan)
        with self.assertRaises(AlurError):
            tutup_buku(2026, self.pimpinan)

    def test_rekap_dan_dokumen(self):
        self.selesai()
        baris, tot = rekap_tahun(2026)
        self.assertEqual(len(baris), 1)
        dok = dokumen_rekap(2026)
        self.assertIn("BELUM DITUTUP", dok["peringatan"])
        tutup_buku(2026, self.pimpinan)
        dok = dokumen_rekap(2026)
        self.assertEqual(dok["peringatan"], "")
        tabel = dok["bagian"][1]
        self.assertTrue(all(len(r) == len(tabel["kolom"]) for r in tabel["baris"]))
        self.assertEqual(len(tabel["total"]), len(tabel["kolom"]))

    def test_halaman(self):
        self.selesai()
        for u in (self.pimpinan, self.keuangan):
            self.masuk(u)
            self.assertEqual(self.client.get(reverse("tutup_buku_list")).status_code, 200, u.username)
            self.assertEqual(self.client.get(reverse("tutup_buku_detail", args=[2026])).status_code, 200)
            r = self.client.get(reverse("tutup_buku_pdf", args=[2026]))
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.content.startswith(b"%PDF"))
            x = self.client.get(reverse("tutup_buku_xlsx", args=[2026]))
            self.assertEqual(x.status_code, 200)
            self.assertEqual(
                x["Content-Type"],
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            self.assertTrue(x.content.startswith(b"PK"))
            self.assertIn("attachment", x["Content-Disposition"])
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("tutup_buku_list")).status_code, 403)
        self.masuk(self.pimpinan)
        self.assertEqual(self.client.get(reverse("tutup_buku_detail", args=[1999])).status_code, 404)
        # Keuangan tidak boleh menutup lewat halaman
        self.masuk(self.keuangan)
        self.assertEqual(self.client.post(reverse("tutup_buku_tutup", args=[2026])).status_code, 403)
        self.assertFalse(TutupBuku.objects.filter(aktif=True).exists())
        # Pimpinan menutup dan membuka lewat halaman
        self.masuk(self.pimpinan)
        self.assertEqual(self.client.post(reverse("tutup_buku_tutup", args=[2026]), {"catatan": "ok"}).status_code, 302)
        self.assertTrue(TutupBuku.objects.get(tahun=2026).aktif)
        r = self.client.get(reverse("kegiatan_detail", args=[Kegiatan.objects.get().pk]))
        self.assertContains(r, "sudah <b>ditutup</b>")
        self.client.post(reverse("tutup_buku_buka", args=[2026]), {"alasan": "koreksi"})
        self.assertFalse(TutupBuku.objects.get(tahun=2026).aktif)
