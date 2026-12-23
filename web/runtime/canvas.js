// One layout coordinate system; a display buffer matched to visible pixels.
window.addEventListener('DOMContentLoaded', () => {
  const canvas = document.getElementById('canvas');
  let resolutionTimer;
  let layoutFrame;
  let fittedWidth;
  let fittedHeight;
  let fittedDensity;
  let playerNameInput;
  let playerNameRect;
  let playerNameAction = '';

  function positionPlayerNameInput() {
    if (!playerNameInput) return;
    const { left, top, width, height } = canvas.getBoundingClientRect();
    const [x, y, w, h] = playerNameRect;
    const sx = width / 1920;
    const sy = height / 1080;
    Object.assign(playerNameInput.style, {
      left: (left + x * sx) + 'px',
      top: (top + y * sy) + 'px',
      width: (w * sx) + 'px',
      height: (h * sy) + 'px',
      fontSize: Math.max(11, 30 * sy) + 'px',
      paddingInline: (14 * sx) + 'px',
    });
  }

  window.krFocusPlayerNameEdit = () => playerNameInput?.focus({ preventScroll: true });
  window.krOpenPlayerNameEdit = (value, x, y, width, height) => {
    playerNameInput = document.createElement('input');
    playerNameInput.id = 'player-name';
    playerNameInput.type = 'text';
    playerNameInput.setAttribute('aria-label', '玩家名稱');
    playerNameInput.autocomplete = 'off';
    playerNameInput.spellcheck = false;
    playerNameInput.value = JSON.parse(value);
    playerNameRect = [x, y, width, height];
    playerNameAction = '';
    playerNameInput.addEventListener('keydown', event => {
      event.stopPropagation();
      // Let the input method accept or dismiss a candidate first.
      if (event.isComposing || event.keyCode === 229) return;
      if (event.key === 'Enter' || event.key === 'Escape') {
        event.preventDefault();
        if (!event.repeat) playerNameAction = event.key === 'Enter' ? 'apply' : 'cancel';
      }
    });
    // SDL cancels keypress events that reach its document-level handler.
    playerNameInput.addEventListener('keypress', event => event.stopPropagation());
    playerNameInput.addEventListener('keyup', event => event.stopPropagation());
    document.body.append(playerNameInput);
    positionPlayerNameInput();
    window.krFocusPlayerNameEdit();
    playerNameInput.select();
  };

  // ASCII JSON preserves all Unicode characters across the Python/JS bridge.
  window.krReadPlayerNameEdit = () => JSON.stringify(playerNameInput.value).replace(
    /[^\x00-\x7f]/g, character => '\\u' + character.charCodeAt(0).toString(16).padStart(4, '0'));
  window.krTakePlayerNameAction = () => {
    const action = playerNameAction;
    playerNameAction = '';
    return action;
  };
  window.krClosePlayerNameEdit = () => {
    playerNameInput.remove();
    playerNameInput = null;
    playerNameAction = '';
    canvas.focus({ preventScroll: true });
  };

  function fitCanvas(immediate = false) {
    fittedWidth = window.innerWidth;
    fittedHeight = window.innerHeight;
    fittedDensity = window.devicePixelRatio || 1;
    const scale = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
    const width = Math.max(1, Math.floor(1920 * scale));
    const height = Math.max(1, Math.floor(1080 * scale));
    const request = JSON.stringify([
      Math.max(1, Math.round(width * fittedDensity)),
      Math.max(1, Math.round(height * fittedDensity)),
    ]);

    canvas.style.width = width + 'px';
    canvas.style.height = height + 'px';
    canvas.style.position = 'absolute';
    canvas.style.inset = '0';
    canvas.style.margin = 'auto';
    canvas.style.imageRendering = 'pixelated';
    positionPlayerNameInput();
    const context = canvas.getContext('2d');
    if (context) context.imageSmoothingEnabled = false;

    // CSS responds while dragging; SDL reallocates once the size settles.
    clearTimeout(resolutionTimer);
    if (immediate || !window.krCanvasRequest) {
      window.krCanvasRequest = request;
    } else {
      resolutionTimer = setTimeout(() => { window.krCanvasRequest = request; }, 80);
    }
  }

  function queueLayout() {
    cancelAnimationFrame(layoutFrame);
    layoutFrame = requestAnimationFrame(() => fitCanvas());
  }

  function watchPixelDensity() {
    const query = matchMedia(`(resolution: ${window.devicePixelRatio || 1}dppx)`);
    query.addEventListener('change', () => {
      fitCanvas(true);
      watchPixelDensity();
    }, { once: true });
  }

  window.krFitGameCanvas = () => fitCanvas(true);
  // Also sample from the game loop: moving between displays can change DPR
  // without dispatching a resize or media-query event in some browser setups.
  window.krGetCanvasRequest = () => {
    if ((window.devicePixelRatio || 1) !== fittedDensity) fitCanvas(true);
    else if (window.innerWidth !== fittedWidth || window.innerHeight !== fittedHeight) fitCanvas();
    return window.krCanvasRequest;
  };
  window.krFitGameCanvas();
  window.addEventListener('resize', queueLayout);
  window.visualViewport?.addEventListener('resize', queueLayout);
  new ResizeObserver(queueLayout).observe(document.documentElement);
  watchPixelDensity();

  canvas.setAttribute('aria-label', '制衡老王遊戲畫面');
  canvas.addEventListener('pointerdown', () => canvas.focus());
  window.addEventListener('keydown', event => {
    if (document.activeElement === canvas && ['Tab', ' ', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(event.key)) {
      event.preventDefault();
    }
  }, true);
});
