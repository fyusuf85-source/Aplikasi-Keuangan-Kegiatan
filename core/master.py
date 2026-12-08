"""Daftar data master yang dikelola Administrator."""
from . import forms
from .models import JenisKegiatan, KasRekening, KategoriBelanja, SeksiKegiatan, SumberDana, UnitBidang

MASTER = {
    "sumber-dana": {
        "model": SumberDana,
        "form": forms.SumberDanaForm,
        "judul": "Sumber Dana",
        "kolom": [("kode", "Kode"), ("nama", "Nama"),
                  ("get_kategori_display", "Kategori"),
                  ("get_jenis_penggunaan_display", "Penggunaan")],
        "cari": ["kode", "nama", "pemberi"],
    },
    "kategori-belanja": {
        "model": KategoriBelanja,
        "form": forms.KategoriBelanjaForm,
        "judul": "Kategori Belanja",
        "kolom": [("kode_akun", "Kode akun"), ("kode", "Kode"), ("nama", "Nama"), ("cakupan", "Cakupan")],
        "cari": ["kode", "kode_akun", "nama"],
    },
    "seksi-kegiatan": {
        "model": SeksiKegiatan,
        "form": forms.SeksiKegiatanForm,
        "judul": "Seksi Kegiatan",
        "kolom": [("nama", "Nama")],
        "cari": ["nama"],
    },
    "kas-rekening": {
        "model": KasRekening,
        "form": forms.KasRekeningForm,
        "judul": "Kas & Rekening",
        "kolom": [("kode", "Kode"), ("nama", "Nama"),
                  ("get_jenis_display", "Jenis"), ("saldo_awal_rp", "Saldo awal")],
        "cari": ["kode", "nama", "nama_bank"],
    },
    "jenis-kegiatan": {
        "model": JenisKegiatan,
        "form": forms.JenisKegiatanForm,
        "judul": "Jenis Kegiatan",
        "kolom": [("nama", "Nama")],
        "cari": ["nama"],
    },
    "unit-bidang": {
        "model": UnitBidang,
        "form": forms.UnitBidangForm,
        "judul": "Unit/Bidang",
        "kolom": [("nama", "Nama")],
        "cari": ["nama"],
    },
}
