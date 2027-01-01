import { api } from './api.js';

export function bindIdentification({ $, el, leafIcon, lang, tr, fmt, percent, whereAmI, mapCentre, openCandidate, openDetails }) {
  const photoDialog = $('photo'), photoVideo = $('photo-video');
  const photoFiles = [];
  let cameraRequest = 0, photoRevision = 0, photoPoint = null;

  function stopCamera() {
    cameraRequest++;
    photoVideo.srcObject?.getTracks().forEach(track => track.stop());
    photoVideo.srcObject = null;
    photoVideo.hidden = $('photo-shutter').hidden = true;
    $('photo-take').disabled = false;
  }

  function resetPhotoResults() {
    photoRevision++;
    $('photo-send').hidden = !photoFiles.length;
    $('photo-send').disabled = false;
    $('photo-clear').disabled = !photoFiles.length;
    $('photo-results').replaceChildren();
    $('photo-status').textContent = '';
    $('photo-open').textContent = tr('Identify');
  }

  function renderPhotos() {
    $('photo-previews').replaceChildren(...photoFiles.map(({ url }, i) => el('figure', {},
      el('img', { src: url, alt: `${tr('Tree photo')} ${i + 1}` }),
      el('button', { type: 'button', textContent: tr('Remove'), ariaLabel: `${tr('Remove photo')} ${i + 1}`, onclick: () => {
        URL.revokeObjectURL(photoFiles.splice(i, 1)[0].url);
        renderPhotos();
        resetPhotoResults();
      } }))));
    $('photo-take').hidden = $('photo-upload').hidden = photoFiles.length >= 5;
  }

  function addPhotos(files) {
    const slots = 5 - photoFiles.length;
    photoFiles.push(...files.slice(0, slots).map(file => ({ url: URL.createObjectURL(file) })));
    renderPhotos();
    resetPhotoResults();
    if (files.length > slots) $('photo-status').textContent = tr('You can add up to five photos.');
  }

  function syncPhotoPoint() {
    $('photo-map-point').hidden = $('photo-position').value !== 'map';
    $('photo-coordinates').textContent = !$('photo-map-point').hidden && photoPoint
      ? photoPoint.slice().reverse().join(', ') : '';
    resetPhotoResults();
  }

  $('photo-open').onclick = () => photoDialog.showModal();
  photoDialog.onclose = stopCamera;
  $('photo-clear').onclick = () => {
    stopCamera();
    for (const { url } of photoFiles) URL.revokeObjectURL(url);
    photoFiles.length = 0;
    photoPoint = null;
    $('photo-position').value = 'current';
    renderPhotos();
    syncPhotoPoint();
  };
  $('photo-position').onchange = syncPhotoPoint;
  $('photo-map-point').onclick = () => {
    photoDialog.close();
    $('photo-point-controls').hidden = false;
    $('photo-use-center').focus();
  };
  $('photo-point-cancel').onclick = () => {
    $('photo-point-controls').hidden = true;
    photoDialog.showModal();
    $('photo-map-point').focus();
  };
  $('photo-use-center').onclick = () => {
    const { lng, lat } = mapCentre();
    photoPoint = [lng.toFixed(3), lat.toFixed(3)];
    syncPhotoPoint();
    $('photo-point-cancel').click();
  };

  $('photo-take').onclick = async () => {
    if (navigator.maxTouchPoints || navigator.userAgentData?.mobile || !navigator.mediaDevices?.getUserMedia) {
      $('photo-camera').click();
      return;
    }
    stopCamera();
    const mine = cameraRequest;
    $('photo-take').disabled = true;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
      if (mine !== cameraRequest || !photoDialog.open) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      photoVideo.srcObject = stream;
      photoVideo.hidden = $('photo-shutter').hidden = false;
    } catch {
      if (mine !== cameraRequest || !photoDialog.open) return;
      $('photo-take').disabled = false;
      $('photo-status').textContent = tr('Could not open the camera. Check camera permissions or upload a picture.');
    }
  };
  $('photo-shutter').onclick = () => {
    if (!photoVideo.videoWidth) return;
    const canvas = el('canvas', { width: photoVideo.videoWidth, height: photoVideo.videoHeight });
    canvas.getContext('2d').drawImage(photoVideo, 0, 0);
    stopCamera();
    const mine = cameraRequest;
    canvas.toBlob(file => {
      if (file && mine === cameraRequest && photoDialog.open) addPhotos([file]);
    }, 'image/jpeg', 0.9);
  };
  $('photo-upload').onclick = () => $('photo-file').click();
  for (const id of ['photo-camera', 'photo-file']) {
    $(id).onchange = e => {
      const files = [...e.target.files];
      e.target.value = '';
      if (!files.length) return;
      stopCamera();
      addPhotos(files);
    };
  }

  async function encodePhoto(url) {
    const img = el('img', { src: url });
    await img.decode().catch(() => { throw Error(tr('A photo could not be opened. Remove it and try a JPEG or PNG.')); });
    const scale = Math.min(1, 1500 / Math.max(img.naturalWidth, img.naturalHeight));
    const canvas = el('canvas', {
      width: Math.max(1, Math.round(img.naturalWidth * scale)),
      height: Math.max(1, Math.round(img.naturalHeight * scale)),
    });
    const context = canvas.getContext('2d');
    context.fillStyle = '#fff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(img, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg', 0.85).split(',')[1];
  }

  async function nearbyPhotoTrees(position, revision) {
    if (position === 'none') return null;
    try {
      const [lon, lat] = position === 'map' ? photoPoint : await whereAmI();
      if (revision !== photoRevision) return null;
      const query = new URLSearchParams({ lat: Number(lat).toFixed(3), lon: Number(lon).toFixed(3), lang });
      return await api('trees?' + query).catch(() => ({ lon: Number(lon), lat: Number(lat), species: [] }));
    } catch {
      return null;
    }
  }

  function showMatches(matches, nearby) {
    const results = $('photo-results');
    const choices = matches.map(match => {
      const local = nearby?.species.find(tree => tree.name === match.name || tree.accepted_name === match.name);
      const inStand = [match.name, local?.name].some(name => name && nearby?.wood?.species.includes(name));
      return { match, local, inStand };
    });
    const sort = el('select', { ariaLabel: tr('Sort suggestions') },
      el('option', { value: 'photo', textContent: tr('Photo score') }),
      el('option', { value: 'nearby', textContent: tr('Nearby evidence') }));
    const rows = el('ul');
    function render() {
      const ordered = sort.value === 'nearby' ? [...choices].sort((a, b) =>
        Number(b.inStand) - Number(a.inStand) || (b.local?.likely ?? 0) - (a.local?.likely ?? 0)) : choices;
      rows.replaceChildren(...ordered.map(({ match: { name, common_names, score }, local, inStand }) => {
        const evidence = [
          inStand && tr('Main species in the mapped stand at the selected point'),
          local?.squares > 0 && `${tr('Recorded squares')} ${fmt.format(local.squares)} / ${fmt.format(nearby.squares)}`,
          local?.woods_share > 0 && `${tr('Area in woods naming this species')} ${percent.format(local.woods_share)}`,
          local?.status === 'native' && tr('Native in this region'),
          local?.status === 'introduced' && tr('Introduced in this region'),
          nearby?.species.length && !local && !inStand && tr('No matching species in the nearby data'),
        ].filter(Boolean);
        return el('li', {}, el('button', { type: 'button', onclick: () => {
          photoDialog.close();
          openCandidate(local?.name ?? name, local ? nearby.area.code : null);
        } }, leafIcon(name), el('em', { textContent: name }), common_names[0],
        el('span', { textContent: `${tr('Photo score')} ${percent.format(score)}` })),
        evidence.length ? el('ul', { className: 'photo-evidence' }, ...evidence.map(text => el('li', { textContent: text }))) : null,
        el('button', { type: 'button', className: 'photo-species-details', textContent: tr('Species details'),
          ariaLabel: tr('Species details') + ' · ' + name, onclick: () => {
            photoDialog.close();
            openDetails(local?.accepted_name ?? name, nearby, () => photoDialog.showModal());
          } }));
      }));
    }
    sort.onchange = render;
    render();
    results.replaceChildren(nearby?.species.length ? el('label', {}, tr('Sort suggestions'), ' ', sort) : null, rows);
  }

  $('photo-send').onclick = async () => {
    const position = $('photo-position').value, status = $('photo-status');
    if (position === 'map' && !photoPoint) {
      status.textContent = tr('Choose the tree’s location on the map first.');
      $('photo-map-point').focus();
      return;
    }
    const revision = ++photoRevision;
    $('photo-send').disabled = true;
    status.textContent = tr('Identifying…');
    try {
      const photos = [];
      for (const { url } of [...photoFiles]) {
        photos.push(await encodePhoto(url));
        if (revision !== photoRevision) return;
      }
      const [matches, nearby] = await Promise.all([
        api('identify?lang=' + lang, {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(photos),
        }),
        nearbyPhotoTrees(position, revision),
      ]);
      if (revision !== photoRevision) return;
      status.textContent = matches.length ? tr('Select a suggestion to see its map.') : tr('No match. Try a closer photo.');
      if (matches.length && position !== 'none') {
        status.textContent += nearby?.species.length
          ? ` ${tr('Radius of nearby records')}: ${nearby.radius_km} km.`
          : ` ${tr('Nearby records unavailable.')}`;
      }
      $('photo-send').disabled = false;
      $('photo-send').hidden = !!matches.length;
      if (matches.length) $('photo-open').textContent = tr('Photo results');
      showMatches(matches, nearby);
    } catch (error) {
      if (revision !== photoRevision) return;
      status.textContent = error.message;
      $('photo-send').disabled = false;
    }
  };
}
