import * as pdfjs from './vendor/pdf.module.js';

pdfjs.GlobalWorkerOptions.workerSrc = new URL('./vendor/pdf.worker.js', import.meta.url).href;
const modal = document.getElementById('pratinjauDokumen');
const gambar = document.getElementById('gambarDokumen');
const canvas = document.getElementById('halamanDokumen');
const status = document.getElementById('statusDokumen');
const kontrol = document.getElementById('kontrolPdf');
const sebelum = document.getElementById('pdfSebelum');
const sesudah = document.getElementById('pdfSesudah');
let dokumen = null, muatan = null, render = null, halaman = 1, sesi = 0;

function bersihkan() {
  sesi++;
  if (render) render.cancel();
  if (muatan) muatan.destroy().catch(() => {});
  render = muatan = dokumen = null;
  gambar.removeAttribute('src');
  gambar.classList.add('d-none');
  canvas.classList.add('d-none');
  kontrol.classList.add('d-none');
  kontrol.classList.remove('d-flex');
  status.textContent = '';
}

async function tampilkan(n) {
  if (!dokumen || n < 1 || n > dokumen.numPages) return;
  const saatIni = sesi;
  halaman = n;
  sebelum.disabled = sesudah.disabled = true;
  document.getElementById('nomorPdf').textContent = n + ' / ' + dokumen.numPages;
  try {
    if (render) {
      render.cancel();
      await render.promise.catch(() => {});
    }
    const p = await dokumen.getPage(n);
    if (saatIni !== sesi) return;
    const dasar = p.getViewport({ scale: 1 });
    const lebar = Math.max(200, canvas.parentElement.clientWidth - 32);
    const skala = Math.min(2, lebar / dasar.width) * Math.min(2, window.devicePixelRatio || 1);
    const view = p.getViewport({ scale: skala });
    canvas.width = view.width;
    canvas.height = view.height;
    canvas.style.width = (view.width / Math.min(2, window.devicePixelRatio || 1)) + 'px';
    canvas.style.maxWidth = '100%';
    render = p.render({ canvasContext: canvas.getContext('2d'), viewport: view });
    await render.promise;
    if (saatIni === sesi) canvas.classList.remove('d-none');
  } catch (e) {
    if (saatIni === sesi && e.name !== 'RenderingCancelledException') status.textContent = 'Halaman PDF tidak dapat ditampilkan.';
  } finally {
    if (saatIni === sesi && dokumen) {
      sebelum.disabled = halaman === 1;
      sesudah.disabled = halaman === dokumen.numPages;
    }
  }
}

modal.addEventListener('show.bs.modal', async (e) => {
  bersihkan();
  const tautan = e.relatedTarget;
  if (!tautan) return;
  const saatIni = sesi;
  document.getElementById('judulPratinjau').textContent = tautan.textContent.trim();
  document.getElementById('bukaDokumen').href = tautan.href;
  if (tautan.dataset.tipe === 'application/pdf') {
    status.textContent = 'Memuat PDF…';
    try {
      muatan = pdfjs.getDocument(tautan.href);
      const hasil = await muatan.promise;
      if (saatIni !== sesi) return;
      dokumen = hasil;
      status.textContent = '';
      kontrol.classList.remove('d-none');
      kontrol.classList.add('d-flex');
      await tampilkan(1);
    } catch (err) {
      if (saatIni === sesi) status.textContent = 'PDF tidak dapat dimuat. Gunakan Buka di tab baru.';
    }
  } else {
    gambar.onload = () => { if (saatIni === sesi) gambar.classList.remove('d-none'); };
    gambar.onerror = () => { if (saatIni === sesi) status.textContent = 'Gambar tidak dapat dimuat.'; };
    gambar.src = tautan.href;
  }
});
modal.addEventListener('hidden.bs.modal', bersihkan);
sebelum.addEventListener('click', () => tampilkan(halaman - 1));
sesudah.addEventListener('click', () => tampilkan(halaman + 1));
