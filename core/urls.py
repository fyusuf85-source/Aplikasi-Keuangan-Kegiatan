from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views_pencairan as vpc
from . import views_rab as vr, views_uang_muka as vu, views_tutup as vt
from . import views, views_dana as vd, views_kegiatan as vk, views_pengeluaran as vp, views_kontrol as vc, views_laporan as vl, views_lpj as vj, views_arsip as va

urlpatterns = [
    path("", vk.dashboard, name="dashboard"),
    path("masuk/", views.MasukView.as_view(), name="login"),
    path("keluar/", LogoutView.as_view(), name="logout"),
    path("ganti-sandi/", views.GantiSandiView.as_view(), name="ganti_sandi"),

    path("master/<slug:jenis>/", views.master_list, name="master_list"),
    path("master/<slug:jenis>/baru/", views.master_form, name="master_baru"),
    path("master/<slug:jenis>/<int:pk>/ubah/", views.master_form, name="master_ubah"),
    path("master/<slug:jenis>/<int:pk>/status/", views.master_status, name="master_status"),

    path("pengguna/", views.pengguna_list, name="pengguna_list"),
    path("pengguna/baru/", views.pengguna_form, name="pengguna_baru"),
    path("pengguna/<int:pk>/ubah/", views.pengguna_form, name="pengguna_ubah"),
    path("pengguna/<int:pk>/status/", views.pengguna_status, name="pengguna_status"),

    path("hak-akses/", views.hak_akses, name="hak_akses"),
    path("log-aktivitas/", views.audit_list, name="audit_list"),

    path("kegiatan/", vk.kegiatan_list, name="kegiatan_list"),
    path("kegiatan/baru/", vk.kegiatan_form, name="kegiatan_baru"),
    path("kegiatan/<int:pk>/", vk.kegiatan_detail, name="kegiatan_detail"),
    path("kegiatan/<int:pk>/ubah/", vk.kegiatan_form, name="kegiatan_ubah"),
    path("kegiatan/<int:pk>/panitia/tambah/", vk.panitia_tambah, name="panitia_tambah"),
    path("kegiatan/<int:pk>/panitia/<int:anggota_pk>/hapus/", vk.panitia_hapus, name="panitia_hapus"),
    path("kegiatan/<int:pk>/panitia/<int:anggota_pk>/bendahara/", vk.panitia_bendahara, name="panitia_bendahara"),
    path("kegiatan/<int:pk>/rab/buat/", vk.rab_buat, name="rab_buat"),

    path("rab/<int:pk>/", vk.rab_detail, name="rab_detail"),
    path("rab/<int:pk>/ubah/", vk.rab_ubah, name="rab_ubah"),
    path("rab/<int:pk>/aksi/", vk.rab_aksi, name="rab_aksi"),
    path("rab/<int:pk>/cetak/", vk.rab_cetak, name="rab_cetak"),

    path("kegiatan/<int:pk>/pendanaan/", vd.pendanaan, name="pendanaan"),
    path("kegiatan/<int:pk>/pendanaan/pasang/", vd.sumber_pasang, name="sumber_pasang"),
    path("pendanaan/<int:pk>/ubah/", vd.sumber_ubah, name="sumber_ubah"),
    path("pendanaan/<int:pk>/lepas/", vd.sumber_lepas, name="sumber_lepas"),

    path("kegiatan/<int:pk>/penerimaan/", vd.penerimaan_list, name="penerimaan_list"),
    path("kegiatan/<int:kegiatan_pk>/penerimaan/baru/", vd.penerimaan_form, name="penerimaan_baru"),
    path("penerimaan/<int:pk>/", vd.penerimaan_detail, name="penerimaan_detail"),
    path("penerimaan/<int:pk>/ubah/", vd.penerimaan_form, name="penerimaan_ubah"),
    path("penerimaan/<int:pk>/aksi/", vd.penerimaan_aksi, name="penerimaan_aksi"),
    path("penerimaan/<int:pk>/cetak/", vd.penerimaan_cetak, name="penerimaan_cetak"),
    path("dokumen/<int:pk>/", vd.dokumen_unduh, name="dokumen_unduh"),

    path("kegiatan/<int:pk>/lpj/", vj.lpj_detail, name="lpj_detail"),
    path("kegiatan/<int:pk>/lpj/buat/", vj.lpj_buat, name="lpj_buat"),
    path("kegiatan/<int:pk>/lpj/ubah/", vj.lpj_form, name="lpj_ubah"),
    path("kegiatan/<int:pk>/lpj/aksi/", vj.lpj_aksi, name="lpj_aksi"),
    path("kegiatan/<int:pk>/lpj/pdf/", vj.lpj_pdf, name="lpj_pdf"),
    path("arsip/", va.arsip_list, name="arsip_list"),
    path("kegiatan/<int:pk>/dokumen/unggah/", va.dokumen_unggah, name="dokumen_unggah"),
    path("dokumen/<int:pk>/hapus/", va.dokumen_hapus, name="dokumen_hapus"),
    path("pengaturan/kop/", va.kop_pengaturan, name="kop_pengaturan"),
    path("pengaturan/kop/logo/", va.kop_logo, name="kop_logo"),

    path("laporan/", vl.laporan_index, name="laporan_index"),
    path("laporan/<str:kode>/", vl.laporan_tampil, name="laporan_tampil"),
    path("laporan/<str:kode>/unduh/", vl.laporan_unduh, name="laporan_unduh"),

    path("kegiatan/<int:pk>/kontrol/", vc.kontrol_kegiatan, name="kontrol_kegiatan"),
    path("kegiatan/<int:pk>/pengeluaran/", vp.pengeluaran_list, name="pengeluaran_list"),
    path("kegiatan/<int:kegiatan_pk>/pengeluaran/baru/", vp.pengeluaran_form, name="pengeluaran_baru"),
    path("pengeluaran/<int:pk>/", vp.pengeluaran_detail, name="pengeluaran_detail"),
    path("pengeluaran/<int:pk>/ubah/", vp.pengeluaran_form, name="pengeluaran_ubah"),
    path("pengeluaran/<int:pk>/aksi/", vp.pengeluaran_aksi, name="pengeluaran_aksi"),
    path("pengeluaran/<int:pk>/cetak/", vp.pengeluaran_cetak, name="pengeluaran_cetak"),

    path("rab/<int:pk>/pdf/", vr.rab_pdf, name="rab_pdf"),
    path("rab/<int:pk>/banding/", vr.rab_banding, name="rab_banding"),
    path("rab/<int:pk>/salin/", vr.rab_salin, name="rab_salin"),
    path("rab/<int:pk>/simpan-template/", vr.rab_template_simpan, name="rab_template_simpan"),
    path("rab/<int:pk>/pakai-template/", vr.rab_pakai_template, name="rab_pakai_template"),
    path("template-rab/", vr.template_list, name="template_list"),
    path("template-rab/<int:pk>/", vr.template_detail, name="template_detail"),
    path("template-rab/<int:pk>/hapus/", vr.template_hapus, name="template_hapus"),
    path("rab/<int:pk>/lampiran/", vr.rab_lampiran_unggah, name="rab_lampiran_unggah"),
    path("rab/lampiran/<int:pk>/hapus/", vr.rab_lampiran_hapus, name="rab_lampiran_hapus"),
    path("kegiatan/<int:pk>/pencairan/", vpc.pencairan_list, name="pencairan_list"),
    path("kegiatan/<int:kegiatan_pk>/pencairan/baru/", vpc.pencairan_form, name="pencairan_baru"),
    path("pencairan/<int:pk>/", vpc.pencairan_detail, name="pencairan_detail"),
    path("pencairan/<int:pk>/ubah/", vpc.pencairan_form, name="pencairan_ubah"),
    path("pencairan/<int:pk>/aksi/", vpc.pencairan_aksi, name="pencairan_aksi"),

    path("kegiatan/<int:pk>/uang-muka/", vu.uang_muka_list, name="uang_muka_list"),
    path("kegiatan/<int:kegiatan_pk>/uang-muka/baru/", vu.uang_muka_form, name="uang_muka_baru"),
    path("uang-muka/<int:pk>/", vu.uang_muka_detail, name="uang_muka_detail"),
    path("uang-muka/<int:pk>/ubah/", vu.uang_muka_form, name="uang_muka_ubah"),
    path("uang-muka/<int:pk>/aksi/", vu.uang_muka_aksi, name="uang_muka_aksi"),
    path("uang-muka/<int:pk>/kwitansi/", vu.uang_muka_kwitansi, name="uang_muka_kwitansi"),
    path("uang-muka/<int:pk>/laporan/", vu.uang_muka_laporan, name="uang_muka_laporan"),
    path("pengeluaran/<int:pk>/kwitansi/", vu.pengeluaran_kwitansi, name="pengeluaran_kwitansi"),
    path("pencairan/<int:pk>/kwitansi/", vu.pencairan_kwitansi, name="pencairan_kwitansi"),

    path("kas/", vd.kas_list, name="kas_list"),
    path("kas/transfer/baru/", vd.transfer_baru, name="transfer_baru"),
    path("kas/transfer/<int:pk>/batal/", vd.transfer_batal, name="transfer_batal"),
    path("kas/<int:pk>/", vd.kas_detail, name="kas_detail"),
    path("kas/<int:pk>/rekonsiliasi/", vd.rekonsiliasi_simpan, name="rekonsiliasi_simpan"),

    path("tutup-buku/", vt.tutup_buku_list, name="tutup_buku_list"),
    path("tutup-buku/<int:tahun>/", vt.tutup_buku_detail, name="tutup_buku_detail"),
    path("tutup-buku/<int:tahun>/tutup/", vt.tutup_buku_tutup, name="tutup_buku_tutup"),
    path("tutup-buku/<int:tahun>/buka/", vt.tutup_buku_buka, name="tutup_buku_buka"),
    path("tutup-buku/<int:tahun>/pdf/", vt.tutup_buku_pdf, name="tutup_buku_pdf"),
    path("tutup-buku/<int:tahun>/xlsx/", vt.tutup_buku_xlsx, name="tutup_buku_xlsx"),
    path("panduan/", vk.panduan, name="panduan"),
    path("notifikasi/", vk.notifikasi_list, name="notifikasi_list"),
    path("notifikasi/baca-semua/", vk.notifikasi_baca_semua, name="notifikasi_baca_semua"),
    path("notifikasi/<int:pk>/buka/", vk.notifikasi_buka, name="notifikasi_buka"),
]
