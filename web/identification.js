import { api } from './api.js';
import { shrink, toText } from './photos.js';
import { visualKey, matchTraits } from './visual-key.js';

const UNSURE = 0.3;   // a photo score below this is more of a guess
const FIRST = 12;     // trees shown at first by sight
const USED = 'photo-identifications';   // in localStorage: how many today

// `place`: the trees that Nearby shows now, if any. `record`: opens a new observation of a tree, with photos and its place.
export function bindIdentification({ $, el, leafIcon, lang, tr, fmt, percent, whereAmI, mapCentre, openCandidate, openDetails, place, record }) {
  const photoDialog = $('photo'), photoVideo = $('photo-video');
  const photoFiles = [];
  let cameraRequest = 0, photoRevision = 0, photoPoint = null, bySight = false;
  let canSend = false, daily = null, asked = false, choice = false;   // `daily`: identifications a day, null if unlimited; `choice`: by sight, as last chosen

  function stopCamera() {
    cameraRequest++;
    photoVideo.srcObject?.getTracks().forEach(track => track.stop());
    photoVideo.srcObject = null;
    photoVideo.hidden = $('photo-shutter').hidden = true;
    $('photo-take').disabled = false;
  }

  const today = () => new Date().toISOString().slice(0, 10);   // in UTC, as the server and Pl@ntNet count
  function usedToday() {
    try { const { day, n } = JSON.parse(localStorage.getItem(USED)); return day === today() ? n : 0; } catch { return 0; }
  }
  function countOne() {
    try { localStorage.setItem(USED, JSON.stringify({ day: today(), n: usedToday() + 1 })); } catch { /* the server counts too */ }
  }
  const left = () => daily === null ? Infinity : Math.max(0, daily - usedToday());

  function showLeft() {
    $('photo-left').hidden = daily === null || !left();
    $('photo-left').textContent = `${tr('Photo identifications left today')}: ${left()}`;
  }

  // No more photos today: offers the other ways.
  function showLimit(why) {
    $('photo-status').textContent = why;
    $('photo-send').hidden = $('photo-left').hidden = true;
    $('photo-limit').hidden = false;
  }

  function resetPhotoResults() {
    photoRevision++;
    $('photo-send').hidden = !photoFiles.length || !canSend;
    $('photo-limit').hidden = true;
    showLeft();
    $('photo-send').disabled = false;
    $('photo-record').hidden = !photoFiles.length;
    $('photo-clear').disabled = !photoFiles.length;
    $('photo-results').replaceChildren();
    $('photo-status').textContent = '';
    $('photo-open').textContent = tr('Identify');
    if (canSend && !left()) showLimit(tr('You have used today’s photo identifications. Try again tomorrow.'));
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
    photoFiles.push(...files.slice(0, slots).map(file => ({ file, url: URL.createObjectURL(file) })));
    renderPhotos();
    resetPhotoResults();
    if (files.length > slots && left()) $('photo-status').textContent = tr('You can add up to five photos.');
  }

  function syncPhotoPoint() {
    $('photo-map-point').hidden = $('photo-position').value !== 'map';
    $('photo-coordinates').textContent = !$('photo-map-point').hidden && photoPoint
      ? photoPoint.slice().reverse().map(n => n.toFixed(4)).join(', ') : '';
    resetPhotoResults();
    if (bySight) loadSight();
  }

  // [lon, lat] of the tree as far as the person said, or null. "Nearby" is a place they looked at, not where a tree stands.
  async function treePoint() {
    const position = $('photo-position').value;
    return position === 'map' ? photoPoint : position === 'current' ? whereAmI() : null;
  }

  // The trees on record around the chosen place, or null without one.
  async function treesAround() {
    if ($('photo-position').value === 'nearby') return place();
    const at = await treePoint();
    if (!at) return null;
    const [lon, lat] = at;
    return Object.assign(await api('trees?' + new URLSearchParams({ lat: lat.toFixed(3), lon: lon.toFixed(3), lang })), { at });
  }

  function setWay(sight) {
    bySight = sight;
    if (sight) stopCamera();
    $('identify-photo').ariaPressed = String(!sight);
    $('identify-sight').ariaPressed = String(sight);
    $('photo-part').hidden = $('photo-answer').hidden = $('photo-clear').hidden = sight;
    $('sight-part').hidden = !sight;
    const none = $('photo-position').querySelector('[value=none]');
    none.hidden = none.disabled = sight;   // what grows around is what this way starts from
    if (sight && $('photo-position').value === 'none') {
      $('photo-position').value = 'current';
      syncPhotoPoint();
    } else if (sight) loadSight();
  }
  $('identify-photo').onclick = () => setWay(choice = false);
  $('identify-sight').onclick = $('photo-to-sight').onclick = () => setWay(choice = true);

  // Whether the server can have photos identified: if not, only the way by sight is shown.
  async function askServer() {
    const answer = await api('health').catch(() => null);
    if (!answer) return;   // keeps what was known
    asked = true;
    const could = canSend, before = daily;
    canSend = answer.identify === true;
    daily = answer.identify_daily ?? null;
    $('identify-ways').hidden = !canSend;
    $('photo-elsewhere').hidden = canSend;
    if (canSend === could && daily === before) return;
    if (!$('photo-results').hasChildNodes()) resetPhotoResults();
    if (!canSend && photoDialog.open) setWay(true);
  }
  const firstAnswer = askServer();

  // `fresh`: start from the place that Nearby shows, whatever was chosen before.
  async function open({ sight, fresh } = {}) {
    if (asked) askServer();   // the key may have come or gone since
    else await Promise.race([firstAnswer, new Promise(done => setTimeout(done, 1000))]);
    if (!asked) askServer();
    if (photoDialog.open) return;   // tapped twice
    if (sight !== undefined) choice = sight;
    const nearby = $('photo-position').querySelector('[value=nearby]'), known = Boolean(place()?.species.length);
    nearby.hidden = nearby.disabled = !known;
    if (fresh && known) $('photo-position').value = 'nearby';
    else if ($('photo-position').value === 'nearby' && !known) $('photo-position').value = 'current';
    $('photo-map-point').hidden = $('photo-position').value !== 'map';
    photoDialog.showModal();
    if (canSend && !$('photo-results').hasChildNodes()) resetPhotoResults();   // a new day may have begun
    setWay(choice || !canSend);
  }

  // ---- by sight ----

  let sightRequest = 0, sightTrees = null, sightShown = '', sightCount = FIRST;
  const rankBySight = visualKey($('visual-key'), lang, () => { sightCount = FIRST; renderSight(); }, matchTraits);
  $('visual-key').querySelector('details').open = true;

  async function loadSight() {
    const mine = ++sightRequest, position = $('photo-position').value, wanted = `${position} ${position === 'map' ? photoPoint : ''}`;
    if (sightTrees && wanted === sightShown && position !== 'nearby') return;
    sightTrees = null;
    sightShown = wanted;
    renderSight();
    $('sight-status').textContent = position === 'map' && !photoPoint ? tr('Choose the tree’s location on the map first.') : tr('Looking for trees…');
    if (position === 'map' && !photoPoint) return;
    try {
      const found = await treesAround();
      if (mine !== sightRequest) return;
      sightTrees = found;
      $('sight-status').textContent = !found?.species.length ? tr('No trees are on record here. Try a larger distance or another area.')
        : `${fmt.format(found.species.length)} ${tr('tree species')} · ${fmt.format(found.radius_km)} km`;
    } catch (error) {
      if (mine !== sightRequest) return;
      sightShown = '';
      $('sight-status').replaceChildren(`${error.message} `, tr('Or choose a point on the map.'), ...(error.link ? [' ', error.link] : []));
    }
    renderSight();
  }

  function renderSight() {
    const all = sightTrees?.species ?? [], { rows, active, explanations } = rankBySight(all), shown = active ? rows.slice(0, sightCount) : [];
    $('visual-key').hidden = !all.length;
    $('sight-more').hidden = !active || rows.length <= shown.length;
    $('sight-results').replaceChildren(...shown.map(s => {
      const name = s.accepted_name ?? s.name, nearby = sightTrees;
      return el('li', {}, leafIcon(s.name), el('div', {}, el('strong', { textContent: s.common_name || s.name }), s.common_name ? el('em', { textContent: s.name }) : null,
        el('small', { className: 'visual-reason', textContent: explanations.get(s) }),
        el('div', { className: 'photo-choices' },
          el('button', { type: 'button', textContent: tr('Photos and details'), ariaLabel: `${tr('Photos and details')}: ${s.name}`, onclick: () => {
            photoDialog.close();
            openDetails(name, nearby, () => open({ sight: true }));
          } }),
          el('button', { type: 'button', textContent: tr('Record observation'), ariaLabel: `${tr('Record observation')}: ${s.name}`,
            onclick: () => recordTree({ name, common_name: s.common_name }, nearby.at) }))));
    }));
  }
  $('sight-more').onclick = () => { sightCount += 3 * FIRST; renderSight(); };

  // ---- recording ----

  async function recordTree(tree, at, files = []) {
    const photos = [];
    for (const file of files) try { photos.push(await shrink(file)); } catch { /* a picture that this browser cannot open */ }
    photoDialog.close();
    record({ ...tree, photos, location: at ? { lon: Number(at[0].toFixed(5)), lat: Number(at[1].toFixed(5)) } : null });
  }
  $('photo-record').onclick = async () => {
    $('photo-record').disabled = true;
    const at = await treePoint().catch(() => null);
    await recordTree({ name: tr('Unknown tree') }, at, photoFiles.map(p => p.file));
    $('photo-record').disabled = false;
  };

  // ---- photos ----

  $('photo-open').onclick = () => open();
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
    photoPoint = [lng, lat];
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

  async function encodePhoto(file) {
    return toText(await shrink(file).catch(() => { throw Error(tr('A photo could not be opened. Remove it and try a JPEG or PNG.')); }));
  }

  function showMatches(matches, nearby, at) {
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
        el('div', { className: 'photo-choices' }, el('button', { type: 'button', className: 'photo-species-details', textContent: tr('Photos and details'),
          ariaLabel: tr('Photos and details') + ' · ' + name, onclick: () => {
            photoDialog.close();
            openDetails(local?.accepted_name ?? name, nearby, () => open({ sight: false }));
          } }),
        el('button', { type: 'button', className: 'photo-species-details', textContent: tr('Record observation'),
          ariaLabel: tr('Record observation') + ' · ' + name,
          onclick: () => recordTree({ name: local?.accepted_name ?? name, common_name: local?.common_name ?? common_names[0] }, at, photoFiles.map(p => p.file)) })));
      }));
    }
    sort.onchange = render;
    render();
    const unsure = matches.length && matches[0].score < UNSURE
      ? el('p', { className: 'unsure', textContent: tr('No clear match. Compare the photos and details, or add a close-up of another part of the tree.') }) : '';
    results.replaceChildren(unsure, nearby?.species.length ? el('label', {}, tr('Sort suggestions'), ' ', sort) : '', rows);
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
      for (const { file } of [...photoFiles]) {
        photos.push(await encodePhoto(file));
        if (revision !== photoRevision) return;
      }
      const [matches, nearby] = await Promise.all([
        api('identify?lang=' + lang, {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(photos),
        }).then(answer => { countOne(); showLeft(); return answer; }),
        treesAround().catch(() => null),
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
      showMatches(matches, nearby, nearby?.at ?? (position === 'map' ? photoPoint : null));
    } catch (error) {
      if (revision !== photoRevision) return;
      $('photo-send').disabled = false;
      if ([429, 503].includes(error.status)) showLimit(error.message);
      else status.textContent = error.message;
    }
  };
  return { open };
}
