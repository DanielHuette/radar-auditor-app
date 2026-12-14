() => {
  const videos = Array.from(document.querySelectorAll('video')).map((video) => ({
    kind: 'eigenes',
    source: video.currentSrc || video.getAttribute('src') || (video.querySelector('source') || {}).src || '',
    captions: video.querySelector('track[kind="captions"], track[kind="subtitles"]') !== null,
  }));
  const players = /youtube\.com|youtube-nocookie\.com|youtu\.be|vimeo\.com|wistia|dailymotion/i;
  const embedded = Array.from(document.querySelectorAll('iframe[src], iframe[data-src]'))
    .map((frame) => frame.getAttribute('src') || frame.getAttribute('data-src') || '')
    .filter((source) => players.test(source))
    .map((source) => ({ kind: 'eingebettet', source, captions: null }));
  return videos.concat(embedded);
}
