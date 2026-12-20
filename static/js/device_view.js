(() => {
  const root = document.getElementById('device-view');
  if (!root) return;
  const endpoint = root.dataset.api;
  const esc = value => String(value).replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  fetch(endpoint, {credentials:'same-origin', headers:{Accept:'application/json'}})
    .then(response => response.json())
    .then(data => {
      if (data.status !== 'AVAILABLE' || !Array.isArray(data.placements) || !data.placements.length) {
        root.innerHTML = `<p class="placeholder-area">${esc(data.message || 'Verified placement data is unavailable for this run.')}</p>`;
        return;
      }
      const cards = Object.entries(data.resource_utilization || {}).map(([name, value]) => `<div class="device-resource"><strong>${esc(name)}</strong><span>${esc(value.used)} occupied · ${esc(value.remaining)} available of ${esc(value.available)}</span><div class="resource-meter"><i style="width:${Math.max(0,Math.min(100,Number(value.utilization_percent)||0))}%"></i></div></div>`).join('');
      const counts = Object.entries(data.resource_counts || {}).map(([name, value]) => `<span>${esc(name)}: ${esc(value)} placed</span>`).join('');
      root.innerHTML = `<div class="device-view-meta"><strong>${esc(data.family)} · ${esc(data.device)}</strong><span>Placed components from nextpnr</span></div><div class="device-resource-grid">${cards || '<p>Resource capacity data unavailable in this report.</p>'}</div><div class="device-placement-counts">${counts}</div><p class="device-route-note">${esc(data.routing_paths)}</p><div class="device-tools"><button type="button" data-action="in">Zoom in</button><button type="button" data-action="out">Zoom out</button><button type="button" data-action="reset">Reset view</button><button type="button" data-action="full">Fullscreen</button><a class="small-action" href="${esc(endpoint)}?download=1">Download placement JSON</a></div><div class="device-map-shell"><svg class="device-map" role="img" aria-label="Verified nextpnr placed components"><g class="device-map-content"></g></svg></div><p class="device-map-caption">Each marker is an occupied BEL reported by nextpnr. Empty device sites and physical routing are not inferred.</p>`;
      const svg = root.querySelector('.device-map');
      const group = svg.querySelector('g');
      const coords = data.placements.map(p => ({...p, x:Number(p.x), y:Number(p.y)})).filter(p => Number.isFinite(p.x) && Number.isFinite(p.y));
      const minX=Math.min(...coords.map(p=>p.x)), maxX=Math.max(...coords.map(p=>p.x)), minY=Math.min(...coords.map(p=>p.y)), maxY=Math.max(...coords.map(p=>p.y));
      const cell=34, pad=40, width=Math.max(240,(maxX-minX+1)*cell+pad*2), height=Math.max(160,(maxY-minY+1)*cell+pad*2);
      svg.setAttribute('viewBox',`0 0 ${width} ${height}`); svg.setAttribute('preserveAspectRatio','xMidYMid meet');
      const ns='http://www.w3.org/2000/svg';
      coords.forEach(item => { const x=pad+(item.x-minX)*cell, y=height-pad-(item.y-minY)*cell; const rect=document.createElementNS(ns,'rect'); rect.setAttribute('x',x-9); rect.setAttribute('y',y-9); rect.setAttribute('width','18'); rect.setAttribute('height','18'); rect.setAttribute('rx','4'); rect.setAttribute('class',`placed-${item.category.toLowerCase().replace(/[^a-z]/g,'')}`); const title=document.createElementNS(ns,'title'); title.textContent=`${item.cell} · ${item.type} · ${item.bel} · X${item.x}/Y${item.y}`; rect.appendChild(title); group.appendChild(rect); });
      let box={x:0,y:0,w:width,h:height}; const setBox=()=>svg.setAttribute('viewBox',`${box.x} ${box.y} ${box.w} ${box.h}`);
      root.querySelectorAll('[data-action]').forEach(button => button.addEventListener('click', async () => { const action=button.dataset.action; if(action==='in'||action==='out'){const factor=action==='in'?.8:1.25; const cx=box.x+box.w/2,cy=box.y+box.h/2;box.w*=factor;box.h*=factor;box.x=cx-box.w/2;box.y=cy-box.h/2;setBox();} else if(action==='reset'){box={x:0,y:0,w:width,h:height};setBox();} else if(action==='full'){if(document.fullscreenElement) await document.exitFullscreen();else await root.querySelector('.device-map-shell').requestFullscreen?.();} }));
      let drag=null; svg.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY,box:{...box}};svg.setPointerCapture(e.pointerId);}); svg.addEventListener('pointermove',e=>{if(!drag)return;const r=svg.getBoundingClientRect();box.x=drag.box.x-(e.clientX-drag.x)*drag.box.w/r.width;box.y=drag.box.y-(e.clientY-drag.y)*drag.box.h/r.height;setBox();}); svg.addEventListener('pointerup',()=>drag=null); svg.addEventListener('wheel',e=>{e.preventDefault();const f=e.deltaY<0?.9:1.1;box.w*=f;box.h*=f;setBox();},{passive:false});
    }).catch(() => { root.innerHTML = '<p class="placeholder-area">Verified placement data could not be loaded.</p>'; });
})();
