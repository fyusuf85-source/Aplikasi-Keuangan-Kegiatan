/* DAFTAR APLIKASI PADA PORTAL
   Untuk menambah aplikasi: salin satu blok { ... }, tempel di bawahnya (jangan lupa koma), lalu ubah isinya.
   - nama       : nama yang tampil di kartu
   - deskripsi  : penjelasan singkat satu kalimat
   - alamat     : alamat aplikasi (mis. "https://keuangan.pis.sch.id"); kosongkan jika belum ada
   - ikon       : satu emoji / simbol untuk kartu
   - status     : "aktif" (bisa diklik) atau "segera" (tampil abu-abu, "Segera hadir")
   Judul portal, nama lembaga, dan teks lain diubah di bagian PENGATURAN di bawah. */

const PENGATURAN = {
  judul: "Portal Aplikasi",
  lembaga: "Pesantren Imam Syafi'i",
  keterangan: "Pilih aplikasi yang ingin dibuka.",
  catatanBawah: "Masuk memakai akun masing-masing. Hubungi Administrator jika belum punya akun atau lupa kata sandi."
};

const APLIKASI = [
  {
    nama: "Keuangan Kegiatan",
    deskripsi: "RAB, pencairan dana, pengeluaran, uang muka, dan laporan pertanggungjawaban kegiatan.",
    alamat: "https://keuangan.pis.sch.id",
    ikon: "💰",
    status: "aktif"
  },
  {
    nama: "Aplikasi berikutnya",
    deskripsi: "Tempat untuk aplikasi lain yang akan ditambahkan.",
    alamat: "",
    ikon: "🧩",
    status: "segera"
  }
];
