(element) => {
  const name = (element.getAttribute('aria-label') || element.innerText || element.value || element.getAttribute('alt')
    || element.getAttribute('title') || element.getAttribute('placeholder') || '').replace(/\s+/g, ' ').trim().slice(0, 60);
  const kinds = {
    a: 'Link', button: 'Schaltfläche', link: 'Link', input: 'Eingabefeld', textarea: 'Eingabefeld', select: 'Auswahlliste',
    combobox: 'Auswahlliste', textbox: 'Eingabefeld', checkbox: 'Kästchen', radio: 'Auswahlpunkt', img: 'Bild', image: 'Bild',
    svg: 'Symbol', video: 'Video', iframe: 'eingebetteter Bereich', summary: 'Aufklapper', tab: 'Reiter', menuitem: 'Menüpunkt',
    dialog: 'Fenster', h1: 'Überschrift', h2: 'Überschrift', h3: 'Überschrift', h4: 'Überschrift', h5: 'Überschrift',
    h6: 'Überschrift', heading: 'Überschrift', nav: 'Menü', navigation: 'Menü', form: 'Formular', p: 'Absatz', li: 'Listenpunkt',
  };
  const role = element.getAttribute('role');
  const kind = kinds[role] || kinds[element.tagName.toLowerCase()] || 'Element';
  return `${kind}${name ? ` „${name}“` : ''}`;
}
