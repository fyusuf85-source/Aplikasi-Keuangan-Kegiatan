(function () {
  if (typeof Chart === 'undefined') return;
  const arus = JSON.parse(document.getElementById('data-arus').textContent);
  const kategori = JSON.parse(document.getElementById('data-kategori').textContent);
  const masuk = arus.penerimaan.map(Number), keluar = arus.pengeluaran.map(Number);
  const rp = n => 'Rp' + Number(n).toLocaleString('id-ID');
  const grafik = document.getElementById('grafikArus');
  if (grafik) {
    new Chart(grafik, {
      type:'line',
      data:{ labels:arus.label, datasets:[
        {label:'Penerimaan', data:masuk, borderColor:'#087b58', backgroundColor:'#087b5826', fill:true, tension:.32, pointRadius:2, borderWidth:2.5},
        {label:'Pengeluaran', data:keluar, borderColor:'#c18a31', backgroundColor:'#c18a3112', fill:true, tension:.32, pointRadius:2, borderWidth:2.5}
      ]},
      options:{responsive:true, maintainAspectRatio:false, animation:false,
        interaction:{mode:'index', intersect:false},
        plugins:{legend:{position:'bottom', labels:{usePointStyle:true, boxWidth:8}},
          tooltip:{callbacks:{label:c => c.dataset.label + ': ' + rp(c.parsed.y)}}},
        scales:{x:{grid:{display:false}, ticks:{maxTicksLimit:6}},
          y:{beginAtZero:true, grid:{color:'#e6eee8'}, ticks:{maxTicksLimit:5, callback:v => Number(v).toLocaleString('id-ID', {notation:'compact'})}}}}
    });
  }
  function spark(id, data, warna) {
    const el = document.getElementById(id);
    if (!el || !data.some(Boolean)) return;
    new Chart(el, {type:'line', data:{labels:arus.label, datasets:[{
      data, borderColor:warna, backgroundColor:warna + '20', borderWidth:2, tension:.35, pointRadius:0, fill:true
    }]}, options:{responsive:true, maintainAspectRatio:false, animation:false,
      plugins:{legend:{display:false}, tooltip:{enabled:false}}, scales:{x:{display:false}, y:{display:false}}}});
  }
  spark('sparkMasuk', masuk, '#2469ad');
  spark('sparkKeluar', keluar, '#bf8428');
  const kategoriCanvas = document.getElementById('grafikKategori');
  if (kategoriCanvas) {
    let dibuat = false;
    const details = kategoriCanvas.closest('details');
    details.addEventListener('toggle', function () {
      if (!details.open || dibuat) return;
      dibuat = true;
      new Chart(kategoriCanvas, {type:'doughnut', data:{labels:kategori.label, datasets:[{
        data:kategori.nilai.map(Number), backgroundColor:['#065f46','#16825c','#44a478','#80bc97','#c5a35a','#4c8290','#a5b9a7']
      }]}, options:{maintainAspectRatio:false, animation:false, plugins:{legend:{position:'bottom'}}}});
    });
  }
})();
