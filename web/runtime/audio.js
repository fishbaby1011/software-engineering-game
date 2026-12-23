(() => {
  const Context = window.AudioContext || window.webkitAudioContext;
  if (!Context) return;

  const { version } = document.currentScript.dataset;
  const directory = new URL('audio/', document.currentScript.src);
  const levels = { master: 1, music: 1, effects: 1, ambient: 1 };
  const buses = {};
  const buffers = new Map();
  const voices = new Set();
  const groups = new Map();
  let context;

  function enable() {
    if (!context) {
      context = new Context({ latencyHint: 'interactive' });
      for (const [name, value] of Object.entries(levels)) {
        const bus = context.createGain();
        bus.gain.value = value;
        bus.connect(name === 'master' ? context.destination : buses.master);
        buses[name] = bus;
      }
    }
    if (context.state !== 'running') {
      // A direct user gesture can resume the device if the browser suspended it.
      context.resume().catch(() => {});
    }
  }

  function setLevels(master, music, effects, ambient) {
    for (const [name, value] of Object.entries({ master, music, effects, ambient })) {
      if (levels[name] === value) continue;
      levels[name] = value;
      if (context) buses[name].gain.setTargetAtTime(value, context.currentTime, 0.025);
    }
  }

  function load(filename) {
    if (!buffers.has(filename)) {
      const url = new URL(filename, directory);
      url.searchParams.set('v', version);
      buffers.set(filename, fetch(url).then(response => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.arrayBuffer();
      }).then(bytes => context.decodeAudioData(bytes)).catch(error => {
        console.warn(`Game sound could not load (${filename}): ${error.message}`);
        return null;
      }));
    }
    return buffers.get(filename);
  }

  function release(voice) {
    voices.delete(voice);
    if (groups.get(voice.group) === voice) groups.delete(voice.group);
  }

  function fadeOut(voice) {
    release(voice);
    if (!voice.source) return;
    const now = context.currentTime;
    voice.volume.gain.setTargetAtTime(0, now, 0.01);
    voice.source.stop(now + 0.06);
  }

  function play(name, filename, bus, level, group, loop = false) {
    if (!context || groups.has(group)) return;
    const voice = { name, group };
    const requestedAt = performance.now();
    voices.add(voice);
    if (group) groups.set(group, voice);
    load(filename).then(buffer => {
      if (!voices.has(voice)) return;
      if (!buffer || (group === 'footstep' && performance.now() - requestedAt > 50)) {
        release(voice);
        return;
      }

      const source = context.createBufferSource();
      const volume = context.createGain();
      voice.source = source;
      voice.volume = volume;
      source.buffer = buffer;
      source.loop = loop;
      source.connect(volume);
      volume.connect(buses[bus]);
      source.onended = () => {
        release(voice);
        source.disconnect();
        volume.disconnect();
      };
      const now = context.currentTime;
      volume.gain.setValueAtTime(0, now);
      volume.gain.linearRampToValueAtTime(level, now + (loop ? 0.08 : 0.005));
      source.start(now);
    });
  }

  function setMusic(track) {
    const previous = groups.get('music');
    if (previous) fadeOut(previous);
    if (track) play(track, `${track}.ogg`, 'music', 1, 'music', true);
  }

  window.krAudio = {
    enable,
    setLevels,
    preload: files => JSON.parse(files).forEach(load),
    play,
    setMusic,
    stop: name => {
      for (const voice of voices) {
        if (voice.name === name) fadeOut(voice);
      }
    },
  };
  window.addEventListener('pointerdown', enable, { capture: true, passive: true });
  window.addEventListener('keydown', enable, { capture: true });
})();
