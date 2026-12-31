// The full list overlays the half-height map without changing the query bounds.
export function bindSheet({ $, wide, height, setPanel, reframe }) {
  const panel = $('panel'), handle = $('handle');
  const fullHeight = () => innerHeight - $('main-nav').offsetHeight - document.querySelector('header').getBoundingClientRect().bottom;
  let drag;
  const title = handle.title;
  function describe() {
    handle.title = wide.matches ? title : document.documentElement.lang === 'it'
      ? 'Trascina per espandere o ridurre la lista' : 'Drag up to expand, down to collapse';
  }
  describe();
  wide.addEventListener('change', describe);
  function snap(position) {
    panel.classList.toggle('full', position === 'full');
    setPanel({ open: position !== 'closed', compact: false });
    reframe();
  }
  function revealMap() {
    if (panel.classList.contains('full')) snap('half');
  }
  handle.onclick = e => {
    if (e.detail && drag?.moved) return;
    if (wide.matches) {
      setPanel({ open: panel.classList.contains('closed') });
      reframe();
    } else snap(panel.classList.contains('full') ? 'half' : 'closed');
  };
  handle.onkeydown = e => {
    if (wide.matches || !['ArrowUp', 'ArrowDown'].includes(e.key)) return;
    e.preventDefault();
    snap(e.key === 'ArrowUp' ? 'full' : panel.classList.contains('full') ? 'half' : 'closed');
  };
  handle.onpointerdown = e => {
    if (wide.matches || !e.isPrimary || e.button !== 0) return;
    drag = { y: e.clientY, height: panel.offsetHeight };
    handle.setPointerCapture(e.pointerId);
  };
  handle.onpointermove = e => {
    if (!drag || !handle.hasPointerCapture(e.pointerId)) return;
    const dy = drag.y - e.clientY;
    if (!drag.moved && Math.abs(dy) < 8) return;
    drag.moved = true;
    drag.now = Math.max(40, Math.min(fullHeight(), drag.height + dy));
    panel.style.height = drag.now + 'px';
  };
  handle.onpointercancel = () => { panel.style.height = ''; drag = null; };
  handle.onpointerup = () => {
    if (!drag?.moved) return;
    panel.style.height = '';
    snap(drag.now < height() / 2 ? 'closed' : drag.now > (height() + fullHeight()) / 2 ? 'full' : 'half');
  };
  $('restore').onclick = () => { snap('half'); handle.focus({ preventScroll: true }); };
  return revealMap;
}

export function bindFollow({ map, button, marker, hint, it }) {
  let watch;
  function stop() {
    if (watch !== undefined) navigator.geolocation.clearWatch(watch);
    watch = undefined;
    button.ariaPressed = 'false';
    button.title = button.ariaLabel = it ? 'Segui la mia posizione' : 'Follow my location';
  }
  stop();
  button.onclick = () => {
    if (watch !== undefined) return stop();
    if (!navigator.geolocation) return hint(it ? 'Posizione non disponibile. Usa HTTPS.' : 'Location unavailable. Use HTTPS.');
    button.ariaPressed = 'true';
    button.title = button.ariaLabel = it ? 'Smetti di seguire la mia posizione' : 'Stop following';
    hint(it ? 'Trascina la mappa per interrompere' : 'Following · drag the map to stop');
    let first = true;
    const id = navigator.geolocation.watchPosition(({ coords }) => {
      if (watch !== id) return;
      const center = [coords.longitude, coords.latitude];
      marker.setLngLat(center).addTo(map);
      const zoom = map.getZoom();
      map.easeTo({ center, zoom: first ? Math.max(zoom, 15) : zoom, duration: 350 });
      first = false;
    }, error => {
      if (watch !== id) return;
      stop();
      hint(error.code === 1 ? (it ? 'Accesso alla posizione negato' : 'Location permission denied')
        : (it ? 'Posizione non disponibile' : 'Location unavailable'));
    }, { enableHighAccuracy: true, timeout: 20000, maximumAge: 5000 });
    watch = id;
  };
  map.on('dragstart', stop);
  window.addEventListener('pagehide', stop);
  document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); });
  return stop;
}
