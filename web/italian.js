const labels = {
  'Only Treemaps receives the selected location.': 'Solo Treemaps riceve la posizione selezionata.',
  'Genus': 'Genere',
  'Remove': 'Rimuovi',
  'Remove photo': 'Rimuovi foto',
  'You can add up to five photos.': 'Puoi aggiungere fino a cinque foto.',
  'A photo could not be opened. Remove it and try a JPEG or PNG.': 'Impossibile aprire una foto. Rimuovila e prova un file JPEG o PNG.',
  'Choose the tree’s location on the map first.': 'Scegli prima sulla mappa la posizione dell’albero.',
  'Radius of nearby records': 'Raggio delle segnalazioni locali',
  'No records in this area.': 'Nessuna segnalazione in questa zona.',
  'the centre of the map': 'il centro della mappa',
  'Tree photo': 'Foto dell’albero',
  'Photo results': 'Risultati della foto',
  'Identification results': 'Risultati dell’identificazione',
  'Back to results': 'Torna ai risultati',
  'One genus': 'Un genere',
  'Trees here': 'Alberi in zona',
  'Observations': 'Osservazioni',
  'Forest surveys': 'Rilievi forestali',
  'Count only this view': 'Conta solo nell’area visibile',
  'Within': 'Entro',
  'auto': 'automatico',
  'Native only': 'Solo specie autoctone',
  'As a list': 'Vista elenco',
  'Show cloud': 'Mostra la nuvola di nomi',
  'Name cloud': 'Nuvola di nomi',
  'Common names': 'Nomi comuni',
  'My location': 'La mia posizione',
  'Search this map area': 'Cerca in questa zona',
  'Simple view': 'Vista semplice',
  'Trees around here': 'Alberi nei dintorni',
  'Genera': 'Generi',
  'Species': 'Specie',
  'No trees found': 'Nessun albero trovato',
  'No trees found.': 'Nessun albero trovato.',
  'Map': 'Mappa',
  'Close': 'Chiudi',
  'Cancel': 'Annulla',
  'Take a picture': 'Scatta una foto',
  'Upload a picture': 'Carica una foto',
  'Upload pictures': 'Carica foto',
  'Add photos': 'Aggiungi foto',
  'Capture photo': 'Scatta',
  'Start over': 'Ricomincia',
  'Send to Pl@ntNet': 'Invia a Pl@ntNet',
  'Choose on map': 'Scegli sulla mappa',
  'Move the map to choose the photo location.': 'Sposta la mappa per scegliere dove hai scattato la foto.',
  'Use map centre': 'Usa il centro della mappa',
  'Without location': 'Senza posizione',
  'Current location': 'Posizione attuale',
  'Compare with trees near': 'Posizione per il confronto',
  'My current location': 'La mia posizione attuale',
  'A point on the map': 'Un punto sulla mappa',
  'Add up to five photos of the same tree. Try a close-up of a leaf, flower, fruit or bark.':
    'Aggiungi fino a cinque foto dello stesso albero. Prova con un primo piano di una foglia, un fiore, un frutto o della corteccia.',
  'Only “Send to Pl@ntNet” shares the photos for identification. Treemaps removes embedded metadata first.':
    'Treemaps rimuove i metadati incorporati e condivide le foto solo quando premi «Invia a Pl@ntNet».',
  'Photograph a leaf, flower or fruit up close. Bark can help when the tree has no leaves.':
    'Fotografa da vicino una foglia, un fiore o un frutto. La corteccia può aiutare quando l’albero è senza foglie.',
  'Only “Send to Pl@ntNet” shares the photo for identification. Treemaps removes embedded metadata first.':
    'Treemaps rimuove i metadati incorporati e condivide la foto solo quando premi «Invia a Pl@ntNet».',
  'Only Treemaps receives your location. Turn this off for photos taken elsewhere.':
    'Solo Treemaps riceve la tua posizione. Disattiva l’opzione per le foto scattate altrove.',
  'About the data, and what the map cannot tell you': 'Informazioni sui dati e sui limiti della mappa',
  'Too far out for leaves. Tap to zoom in': 'Ingrandisci la mappa per vedere le foglie',
  'Loading…': 'Caricamento…',
  'Looking for trees…': 'Ricerca degli alberi…',
  'Finding you…': 'Ricerca della tua posizione…',
  'Identifying…': 'Identificazione in corso…',
  'Select a suggestion to see its map.': 'Scegli un risultato per vederlo sulla mappa.',
  'No match. Try a closer photo.': 'Nessun risultato. Prova con una foto più ravvicinata.',
  'Nearby records unavailable.': 'Dati locali non disponibili.',
  'Recorded nearby': 'Segnalata nei dintorni',
  'Could not open the camera. Check camera permissions or upload a picture.':
    'Impossibile aprire la fotocamera. Controlla le autorizzazioni o carica una foto.',
  'This photo could not be opened. Try a JPEG or PNG.':
    'Impossibile aprire questa foto. Prova con un file JPEG o PNG.',
};
const attributes = {
  'aria-label': {
    'Tree genus': 'Genere dell’albero',
    'Search trees': 'Cerca alberi',
    'Clear': 'Cancella',
    'Area': 'Area',
    'Species': 'Specie',
    'Trees around here': 'Alberi nei dintorni',
    'What to show': 'Cosa mostrare',
    'Names of': 'Nomi di',
    'Live camera preview': 'Anteprima della fotocamera',
  },
  placeholder: {
    'Genus, e.g. Quercus': 'Genere, ad es. Quercus',
    'Search trees': 'Cerca alberi',
    'Species, genus or common name': 'Specie, genere o nome comune',
  },
  title: {
    'Tap to hide, drag to resize': 'Tocca per nascondere, trascina per ridimensionare',
    'Show the panel': 'Mostra il pannello',
    'Show the credits and terms of use': 'Mostra le fonti e le condizioni d’uso',
  },
  alt: { 'Selected tree photo': 'Foto selezionata dell’albero' },
};

export function italian(text) {
  return Object.hasOwn(labels, text) ? labels[text] : text;
}

export function localizeItalian() {
  // Translate direct text nodes so controls retain their inputs, icons and event listeners.
  const scope = document.querySelectorAll(
    'body > header *, #panel *, #simple *, #photo *, #photo-point-controls *, #too-far, #restore',
  );
  for (const element of scope) {
    for (const node of element.childNodes) {
      if (node.nodeType !== Node.TEXT_NODE) continue;
      const text = node.textContent.trim();
      const translated = italian(text);
      if (translated !== text) node.textContent = node.textContent.replace(text, translated);
    }
    for (const [attribute, translations] of Object.entries(attributes)) {
      const current = element.getAttribute(attribute);
      if (Object.hasOwn(translations, current)) element.setAttribute(attribute, translations[current]);
    }
  }
  document.querySelector('#panel')?.setAttribute('aria-label', 'Specie');
  document.querySelector('#simple')?.setAttribute('aria-label', 'Alberi nei dintorni');
  document.documentElement.lang = 'it';
  document.querySelector('#about')?.setAttribute('lang', 'en');
}
