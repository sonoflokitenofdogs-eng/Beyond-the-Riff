/* Beyond the Riff — theme, menu, filters, steppers, small form behaviour.
   The page can be swapped in place (see soft navigation at the foot of this
   file), so every binding lives in bootSite() and can be run again on the new
   markup. Listeners put on document or window are given an abort signal that
   the next run cancels, so a swap never stacks them up. */
var bootCtrl = null;

function bootSite() {
  if (bootCtrl) bootCtrl.abort();
  bootCtrl = typeof AbortController === 'function' ? new AbortController() : null;
  var signal = bootCtrl ? bootCtrl.signal : undefined;

(function () {
  'use strict';

  var root = document.documentElement;
  var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------- theme ---------- */
  function themeLabel() {
    return root.getAttribute('data-theme') === 'light'
      ? (root.lang === 'ar' ? 'الوضع الليلي' : 'Dark mode')
      : (root.lang === 'ar' ? 'الوضع النهاري' : 'Light mode');
  }
  function paintThemeLabels() {
    document.querySelectorAll('[data-theme-label]').forEach(function (node) {
      node.textContent = themeLabel();
    });
  }
  function setTheme(value) {
    root.setAttribute('data-theme', value);
    try { localStorage.setItem('btr-theme', value); } catch (e) {}
    paintThemeLabels();
  }
  document.querySelectorAll('[data-theme-toggle]').forEach(function (button) {
    button.addEventListener('click', function () {
      setTheme(root.getAttribute('data-theme') === 'light' ? 'dark' : 'light');
    });
  });
  paintThemeLabels();

  /* ---------- menu sheet ---------- */
  var sheet = document.getElementById('sheet');
  var openBtn = document.getElementById('sheetBtn');
  var closeBtn = document.getElementById('sheetClose');

  function openSheet() {
    if (!sheet) return;
    sheet.classList.add('is-open');
    sheet.setAttribute('aria-hidden', 'false');
    document.body.classList.add('is-locked');
    if (openBtn) openBtn.setAttribute('aria-expanded', 'true');
    var first = sheet.querySelector('a, button');
    if (first) first.focus({ preventScroll: true });
  }
  function closeSheet() {
    if (!sheet) return;
    sheet.classList.remove('is-open');
    sheet.setAttribute('aria-hidden', 'true');
    document.body.classList.remove('is-locked');
    if (openBtn) { openBtn.setAttribute('aria-expanded', 'false'); openBtn.focus({ preventScroll: true }); }
  }
  if (openBtn) openBtn.addEventListener('click', openSheet);
  if (closeBtn) closeBtn.addEventListener('click', closeSheet);
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && sheet && sheet.classList.contains('is-open')) closeSheet();
  }, { signal: signal });

  /* ---------- collection filter ---------- */
  var filters = document.getElementById('filters');
  if (filters) {
    filters.addEventListener('click', function (event) {
      var button = event.target.closest('.filter');
      if (!button) return;
      filters.querySelectorAll('.filter').forEach(function (item) {
        item.classList.toggle('is-active', item === button);
        item.setAttribute('aria-pressed', item === button ? 'true' : 'false');
      });
      var value = button.dataset.filter;
      document.querySelectorAll('[data-category]').forEach(function (card) {
        card.hidden = value !== 'all' && card.dataset.category.indexOf(value) === -1;
      });
    });
  }

  /* ---------- quantity steppers ---------- */
  document.querySelectorAll('.stepper').forEach(function (stepper) {
    var input = stepper.querySelector('input');
    if (!input) return;
    stepper.querySelectorAll('button').forEach(function (button) {
      button.addEventListener('click', function () {
        var step = button.dataset.step === 'down' ? -1 : 1;
        var min = parseInt(input.min || '1', 10);
        var max = parseInt(input.max || '10', 10);
        var next = Math.min(max, Math.max(min, (parseInt(input.value, 10) || min) + step));
        input.value = next;
        input.dispatchEvent(new Event('change', { bubbles: true }));
      });
    });
  });

  /* ---------- form feedback ---------- */
  document.querySelectorAll('form[data-busy]').forEach(function (form) {
    form.addEventListener('submit', function () {
      var button = form.querySelector('button[type="submit"], button:not([type])');
      if (button && !form.checkValidity()) return;
      if (button) { button.classList.add('is-loading'); button.setAttribute('aria-busy', 'true'); }
    });
  });

  /* password meter */
  document.querySelectorAll('[data-password]').forEach(function (input) {
    var meter = document.querySelector('[data-password-meter]');
    if (!meter) return;
    input.addEventListener('input', function () {
      var value = input.value;
      var score = 0;
      if (value.length >= 8) score++;
      if (/[A-Za-z]/.test(value) && /\d/.test(value)) score++;
      if (value.length >= 12) score++;
      meter.dataset.score = String(score);
    });
  });

  /* ---------- reveal on scroll (progressive) ---------- */
  if (!reduceMotion && 'IntersectionObserver' in window) {
    var targets = document.querySelectorAll('[data-reveal]');
    if (targets.length) {
      root.classList.add('js-motion');
      var observer = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          entry.target.classList.add('is-in');
          observer.unobserve(entry.target);
        });
      }, { threshold: 0.08, rootMargin: '0px 0px -40px 0px' });
      targets.forEach(function (node) { node.classList.add('reveal'); observer.observe(node); });
    }
  }
})();

/* auto-submit cart rows when the quantity changes */
document.querySelectorAll('form[data-autosubmit]').forEach(function (form) {
  var input = form.querySelector('input[type="number"]');
  if (!input) return;
  input.addEventListener('change', function () { form.requestSubmit ? form.requestSubmit() : form.submit(); });
});

/* ---------------------------------------------- product colourways + character */
(function () {
  const form = document.querySelector('[data-pdp]');
  if (!form) return;
  const viewer = document.querySelector('[data-viewer]');
  const photo = viewer && viewer.querySelector('[data-photo]');
  const figWrap = document.querySelector('[data-figure-wrap]');
  const swatches = Array.from(form.querySelectorAll('.swatch'));
  const nameOut = form.querySelector('[data-colour-name]');
  const stockLine = form.querySelector('[data-stockline]');
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
  if (!swatches.length) return;

  const svg = figWrap && figWrap.querySelector('svg');
  const soak = svg && svg.querySelector('[data-soak]');
  const base = svg && svg.querySelector('[data-shirt-base]');
  const inc = svg && svg.querySelector('[data-shirt-incoming]');
  const art = svg && svg.querySelector('[data-shirt-art]');
  const figEl = document.querySelector('[data-figure]');
  const artLight = (figEl && figEl.dataset.artLight) || '';
  const artDark = (figEl && figEl.dataset.artDark) || '';

  const lum = (hex) => {
    const h = hex.replace('#', '');
    const n = h.length === 3 ? h.split('').map((c) => c + c).join('') : h;
    const r = parseInt(n.slice(0, 2), 16), g = parseInt(n.slice(2, 4), 16), b = parseInt(n.slice(4, 6), 16);
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
  };

  /* where the swatch sits, mapped into the drawing's own coordinates */
  function originFor(el) {
    if (!svg || !soak) return { cx: 230, cy: 500 };
    const r = svg.getBoundingClientRect();
    const b = el.getBoundingClientRect();
    const vb = svg.viewBox.baseVal;
    const scale = Math.min(r.width / vb.width, r.height / vb.height);
    const ox = (r.width - vb.width * scale) / 2;
    const oy = (r.height - vb.height * scale) / 2;
    return {
      cx: (b.left + b.width / 2 - r.left - ox) / scale,
      cy: (b.top + b.height / 2 - r.top - oy) / scale,
    };
  }

  function soakTo(hex, from) {
    if (!soak || !inc || !base) return;
    inc.setAttribute('fill', hex);
    if (reduce.matches) { base.setAttribute('fill', hex); soak.setAttribute('r', '0'); return; }
    soak.setAttribute('cx', from.cx);
    soak.setAttribute('cy', from.cy);
    const far = Math.max(
      Math.hypot(from.cx - 90, from.cy - 190),
      Math.hypot(from.cx - 370, from.cy - 190),
      Math.hypot(from.cx - 90, from.cy - 500),
      Math.hypot(from.cx - 370, from.cy - 500)
    );
    const target = far * 1.06;
    const dur = 560;
    const t0 = performance.now();
    const ease = (t) => 1 - Math.pow(1 - t, 3);
    function frame(now) {
      const p = Math.min(1, (now - t0) / dur);
      soak.setAttribute('r', (target * ease(p)).toFixed(1));
      if (p < 1) { requestAnimationFrame(frame); }
      else { base.setAttribute('fill', hex); soak.setAttribute('r', '0'); }
    }
    requestAnimationFrame(frame);
  }

  const bodyImg = figWrap && figWrap.querySelector('[data-body]');
  const bodyNext = figWrap && figWrap.querySelector('[data-body-next]');
  let bodyTimer = null;

  function swapBody(src, from) {
    if (!bodyImg || !bodyNext || !src) return;
    if (bodyImg.getAttribute('src') === src) return;
    const r = figWrap.getBoundingClientRect();
    const b = from ? from.getBoundingClientRect() : r;
    const x = Math.max(0, Math.min(100, ((b.left + b.width / 2 - r.left) / r.width) * 100));
    const y = Math.max(0, Math.min(100, ((b.top + b.height / 2 - r.top) / r.height) * 100));
    bodyNext.src = src;
    bodyNext.style.transition = 'none';
    bodyNext.style.clipPath = `circle(0% at ${x}% ${y}%)`;
    void bodyNext.offsetWidth;
    bodyNext.style.transition = '';
    requestAnimationFrame(() => { bodyNext.style.clipPath = `circle(150% at ${x}% ${y}%)`; });
    clearTimeout(bodyTimer);
    bodyTimer = setTimeout(() => {
      bodyImg.src = src;
      bodyNext.style.transition = 'none';
      bodyNext.style.clipPath = `circle(0% at ${x}% ${y}%)`;
    }, 580);
  }

  const thumbsWrap = document.querySelector('[data-thumbs]');

  function renderThumbs(list) {
    if (!thumbsWrap) return;
    thumbsWrap.innerHTML = '';
    if (!list || list.length < 2) { thumbsWrap.hidden = true; return; }
    thumbsWrap.hidden = false;
    list.forEach((src, i) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'pdp__thumb' + (i === 0 ? ' is-on' : '');
      b.dataset.src = src;
      const img = document.createElement('img');
      img.src = src; img.alt = ''; img.loading = 'lazy';
      b.appendChild(img);
      thumbsWrap.appendChild(b);
    });
  }

  function markThumb(src) {
    if (!thumbsWrap) return;
    thumbsWrap.querySelectorAll('.pdp__thumb').forEach((t) => {
      t.classList.toggle('is-on', t.dataset.src === src);
    });
  }

  if (thumbsWrap) {
    thumbsWrap.addEventListener('click', (e) => {
      const btn = e.target.closest('.pdp__thumb');
      if (!btn) return;
      swapPhoto(btn.dataset.src);
      markThumb(btn.dataset.src);
    });
  }

  function swapPhoto(src) {
    if (!photo || !src || photo.getAttribute('src') === src) return;
    photo.style.opacity = '0';
    const next = new Image();
    next.onload = () => { photo.src = src; photo.style.opacity = '1'; };
    next.onerror = () => { photo.style.opacity = '1'; };
    next.src = src;
  }

  function select(el, animate) {
    swatches.forEach((s) => s.classList.toggle('is-on', s === el));
    const input = el.querySelector('input');
    if (input) input.checked = true;
    const hex = el.dataset.hex;
    const stock = parseInt(el.dataset.stock || '0', 10);
    if (nameOut) nameOut.textContent = el.dataset.colour;
    if (stockLine) {
      stockLine.classList.toggle('pdp__stock--low', stock > 0 && stock <= 3);
      stockLine.classList.toggle('pdp__stock--out', stock === 0);
      stockLine.textContent = stock === 0 ? stockLine.dataset.out
        : (stock <= 3 ? stockLine.dataset.low + ' · ' + stock : stockLine.dataset.in);
    }
    const qty = form.querySelector('input[name="quantity"]');
    if (qty) { qty.max = String(Math.min(10, stock || 1)); if (+qty.value > +qty.max) qty.value = qty.max; }
    const addBtn = form.querySelector('button[type="submit"]');
    if (addBtn) addBtn.disabled = stock === 0;
    if (art) art.setAttribute('href', lum(hex) < 0.5 ? (artLight || '') : (artDark || ''));
    const bodySrc = el.dataset.body;
    if (bodySrc) swapBody(bodySrc, el);
    if (animate) soakTo(hex, originFor(el));
    else if (base) { base.setAttribute('fill', hex); if (soak) soak.setAttribute('r', '0'); }
    let gallery = [];
    try { gallery = JSON.parse(el.dataset.gallery || '[]'); } catch (err) { gallery = []; }
    renderThumbs(gallery);
    swapPhoto(el.dataset.image);
  }

  swatches.forEach((el) => {
    el.addEventListener('click', (e) => { e.preventDefault(); select(el, true); });
    el.addEventListener('keydown', (e) => { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); select(el, true); } });
  });

  const start = swatches.find((s) => s.classList.contains('is-on')) || swatches[0];
  if (start && base) { base.setAttribute('fill', start.dataset.hex); if (art) art.setAttribute('href', lum(start.dataset.hex) < 0.5 ? (artLight || '') : (artDark || '')); }
  /* first paint must agree with the swatch that is marked as on */
  if (start) {
    if (nameOut) nameOut.textContent = start.dataset.colour;
    if (photo && start.dataset.image) photo.setAttribute('src', start.dataset.image);
    if (bodyImg && start.dataset.body) { bodyImg.setAttribute('src', start.dataset.body); bodyImg.setAttribute('data-cut', start.dataset.cut || '0'); }
    const st = parseInt(start.dataset.stock || '0', 10);
    if (stockLine) {
      stockLine.classList.toggle('pdp__stock--low', st > 0 && st <= 3);
      stockLine.classList.toggle('pdp__stock--out', st === 0);
      stockLine.textContent = st === 0 ? stockLine.dataset.out
        : (st <= 3 ? stockLine.dataset.low + ' · ' + st : stockLine.dataset.in);
    }
    const add0 = form.querySelector('button[type="submit"]');
    if (add0) add0.disabled = st === 0;
  }

  document.querySelectorAll('.viewswitch__btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const figure = btn.dataset.view === 'figure';
      document.querySelectorAll('.viewswitch__btn').forEach((b) => {
        const on = b === btn; b.classList.toggle('is-on', on); b.setAttribute('aria-selected', on ? 'true' : 'false');
      });
      if (figWrap) figWrap.hidden = !figure;
      if (figure && bodyImg && !bodyImg.getAttribute('src')) {
        const on = swatches.find((x) => x.classList.contains('is-on'));
        if (on && on.dataset.body) { bodyImg.src = on.dataset.body; bodyImg.setAttribute('data-cut', on.dataset.cut || '0'); }
      }
      if (photo) photo.style.opacity = figure ? '0' : '1';
      const fallback = viewer && viewer.querySelector('.media__fallback');
      if (fallback) fallback.style.opacity = figure ? '0' : '1';
    });
  });
})();

/* ------------------------------------- a card previews its other colourways */
(function () {
  const cards = Array.from(document.querySelectorAll('[data-shots]'));
  if (!cards.length) return;

  cards.forEach((card) => {
    let shots = [];
    try { shots = JSON.parse(card.dataset.shots || '[]'); } catch (err) { shots = []; }
    if (shots.length < 2) return;
    const img = card.querySelector('img');
    if (!img) return;
    shots.forEach((src) => { const pre = new Image(); pre.src = src; });

    const original = img.getAttribute('src');
    let index = 0;
    let timer = null;
    let holding = false;
    let swallowClick = false;

    function show(next) {
      const src = next < 0 ? original : shots[next];
      if (!src || img.getAttribute('src') === src) return;
      /* every shot is already decoded, so the swap is a paint, not a fetch:
         no blank gap, and letting go puts the first photo back at once */
      img.src = src;
    }

    function step() {
      index = (index + 1) % shots.length;
      show(index);
    }

    function start() {
      if (timer) return;
      index = 0;
      step();                                   /* the next colour lands under the finger */
      timer = window.setInterval(step, 900);
    }

    function stop() {
      if (timer) { window.clearInterval(timer); timer = null; }
      index = 0;
      if (original && img.getAttribute('src') !== original) show(-1);
    }

    card.addEventListener('mouseenter', () => { if (!holding) start(); });
    card.addEventListener('mouseleave', stop);

    card.addEventListener('touchstart', () => {
      holding = true;
      window.setTimeout(() => {
        if (!holding) return;
        swallowClick = true;   /* a press is a preview, not a tap through */
        start();
      }, 220);
    }, { passive: true });

    const release = () => { holding = false; stop(); };
    card.addEventListener('touchend', release);
    card.addEventListener('touchcancel', release);
    card.addEventListener('pointerup', release);
    card.addEventListener('pointercancel', release);
    document.addEventListener('touchend', release, { signal: signal });
    document.addEventListener('touchcancel', release, { signal: signal });
    card.addEventListener('contextmenu', (e) => { if (holding) e.preventDefault(); });
    card.addEventListener('click', (e) => {
      if (swallowClick) {
        e.preventDefault();
        e.stopPropagation();
        swallowClick = false;
      }
    }, true);
  });
})();

/* ------------------------------------- SIZE GUIDE opens the chart it points at */
(function () {
  document.querySelectorAll('a[href="#size-guide"]').forEach((link) => {
    link.addEventListener('click', () => {
      const panel = document.getElementById('size-guide');
      if (panel && panel.tagName === 'DETAILS') panel.open = true;
    });
  });
})();

/* a product with no colourways still switches between photo and on-body */
(function () {
  if (document.querySelector('.swatch')) return;   /* the full handler above owns it */
  const buttons = Array.from(document.querySelectorAll('.viewswitch__btn'));
  if (!buttons.length) return;
  const viewer = document.querySelector('[data-viewer]');
  const photo = viewer && viewer.querySelector('[data-photo]');
  const figWrap = document.querySelector('[data-figure-wrap]');
  buttons.forEach((btn) => {
    btn.addEventListener('click', () => {
      const figure = btn.dataset.view === 'figure';
      buttons.forEach((b) => {
        const on = b === btn;
        b.classList.toggle('is-on', on);
        b.setAttribute('aria-selected', on ? 'true' : 'false');
      });
      if (figWrap) figWrap.hidden = !figure;
      if (photo) photo.style.opacity = figure ? '0' : '1';
      const fallback = viewer && viewer.querySelector('.media__fallback');
      if (fallback) fallback.style.opacity = figure ? '0' : '1';
    });
  });
})();


  /* ---------- add to bag, without leaving the page ----------
     The one form that may not reload: adding a shirt must not stop the track.
     It posts with fetch and updates the bag count and the flash line in place.
     The button is locked for the whole request, so a double tap cannot add
     twice. A failure the server actually answered (a bad status, or an answer
     that is not a page) falls back to the form's own submit, once. A request
     that never got an answer is not retried at all: a slow shop must never add
     the same shirt twice. Checkout, payment, the account forms and the admin
     are left alone on purpose. */
  (function () {
    var form = document.querySelector('form[data-pdp][method="post"]');
    if (!form) return;
    if (!window.fetch || !window.FormData || !window.DOMParser) return;
    if (!document.querySelector('[data-riff-player]')) return;
    var action = (form.getAttribute('action') || '').toLowerCase();
    if (/checkout|payment|admin|account|login|logout|signin|signout/.test(action)) return;

    var busy = false;

    function button() { return form.querySelector('button[type="submit"]'); }

    function lock(on) {
      var b = button();
      busy = on;
      if (!b) return;
      b.disabled = on;
      b.classList.toggle('is-loading', on);
      if (on) b.setAttribute('aria-busy', 'true');
      else b.removeAttribute('aria-busy');
    }

    function setBag(text) {
      var badge = document.querySelector('.bag-link b');
      if (badge && text) badge.textContent = text;
    }

    function showFlash(nodes) {
      if (!nodes.length) return;
      var host = document.querySelector('.flash-stack');
      if (!host) {
        var wrap = document.createElement('div');
        wrap.className = 'wrap';
        host = document.createElement('div');
        host.className = 'flash-stack';
        wrap.appendChild(host);
        var main = document.getElementById('main');
        if (main && main.parentNode) main.parentNode.insertBefore(wrap, main);
        else document.body.insertBefore(wrap, document.body.firstChild);
      }
      host.innerHTML = '';
      nodes.forEach(function (node) { host.appendChild(document.importNode(node, true)); });
    }

    form.addEventListener('submit', function (event) {
      if (busy) { event.preventDefault(); return; }
      event.preventDefault();
      lock(true);

      /* a request that never answers must not leave the button dead: it is
         released after twelve seconds and is NOT sent again by itself, because
         the shop may well have taken the order already */
      var controller = typeof AbortController === 'function' ? new AbortController() : null;
      var timer = setTimeout(function () { if (controller) controller.abort(); }, 12000);

      fetch(form.action, {
        method: 'POST',
        body: new FormData(form),
        credentials: 'same-origin',
        redirect: 'follow',
        signal: controller ? controller.signal : undefined,
        headers: { 'X-Requested-With': 'soft-nav' }
      }).then(function (response) {
        clearTimeout(timer);
        if (!response.ok) throw new Error('status ' + response.status);
        var type = response.headers.get('content-type') || '';
        if (type.indexOf('text/html') === -1) throw new Error('not html');
        return response.text();
      }).then(function (html) {
        clearTimeout(timer);
        var doc = new DOMParser().parseFromString(html, 'text/html');
        var badge = doc.querySelector('.bag-link b');
        setBag(badge ? badge.textContent.trim() : '');
        showFlash(Array.prototype.slice.call(doc.querySelectorAll('.flash')));
        lock(false);
      }).catch(function (err) {
        clearTimeout(timer);
        lock(false);
        var message = err && err.message ? String(err.message) : '';
        /* the server answered and the add did not happen the way it should:
           let the form do it the old way, exactly once */
        if (message.indexOf('status ') === 0 || message === 'not html') {
          form.submit();
        }
      });
    });
  })();
} /* bootSite */

bootSite();

/* ------------------------------------- the riff: one small transport, no autoplay
   The choice lives in sessionStorage, together with where the track had got to,
   so moving from the shop to a product and back does not start it over. Nothing
   ever plays before a press: on a fresh visit the button waits, and after a
   navigation the browser is only asked to resume what the visitor already
   started. If the browser refuses to resume with sound, it resumes muted and
   comes back up on the first touch of the page. */
(function () {
  var wrap = document.querySelector('[data-riff-player]');
  if (!wrap) return;
  var audio = wrap.querySelector('[data-riff-audio]');
  var btn = wrap.querySelector('[data-riff-toggle]');
  if (!audio || !btn) return;

  var KEY = 'btr-riff';
  /* The track is 2.4 MB and nearly three minutes long: nothing is fetched from
     the network until the transport is actually asked to play. */
  var trackSrc = audio.getAttribute('data-src') || audio.getAttribute('src') || '';

  function ensureSource() {
    if (!trackSrc) return;
    if (!audio.getAttribute('src')) {
      audio.setAttribute('src', trackSrc);
      audio.load();
    }
  }

  var LEVEL = 0.62;
  var labelPlay = btn.getAttribute('data-label-play') || 'Play the riff';
  var labelStop = btn.getAttribute('data-label-stop') || 'Stop the riff';
  var state = { on: false, at: 0 };
  var ramp = null;

  try {
    var saved = JSON.parse(window.sessionStorage.getItem(KEY) || 'null');
    if (saved && typeof saved === 'object') state = { on: !!saved.on, at: Number(saved.at) || 0 };
  } catch (e) {}

  function remember() {
    try {
      window.sessionStorage.setItem(KEY, JSON.stringify({
        on: state.on,
        at: audio.currentTime || 0
      }));
    } catch (e) {}
  }

  function paint() {
    wrap.classList.toggle('is-playing', state.on);
    btn.setAttribute('aria-pressed', state.on ? 'true' : 'false');
    btn.setAttribute('aria-label', state.on ? labelStop : labelPlay);
    btn.setAttribute('title', state.on ? labelStop : labelPlay);
  }

  function fadeTo(target, ms, done) {
    if (ramp) window.cancelAnimationFrame(ramp);
    var from = audio.volume;
    var started = 0;
    if (!ms) { audio.volume = target; if (done) done(); return; }
    function step(now) {
      if (!started) started = now;
      var p = Math.min(1, (now - started) / ms);
      audio.volume = Math.max(0, Math.min(1, from + (target - from) * p));
      if (p < 1) ramp = window.requestAnimationFrame(step);
      else if (done) done();
    }
    ramp = window.requestAnimationFrame(step);
  }

  function seekBack() {
    if (state.at > 0.5 && Math.abs(audio.currentTime - state.at) > 1.5) {
      try { audio.currentTime = state.at; } catch (e) {}
    }
  }

  function unmuteOnGesture() {
    var events = ['pointerdown', 'touchstart', 'keydown', 'wheel'];
    function unmute() {
      audio.muted = false;
      audio.volume = LEVEL;
      events.forEach(function (name) {
        window.removeEventListener(name, unmute, true);
      });
      remember();
    }
    events.forEach(function (name) {
      window.addEventListener(name, unmute, { capture: true, passive: true });
    });
  }

  function start(allowSilent) {
    ensureSource();
    seekBack();
    audio.muted = false;
    audio.volume = 0;
    state.on = true;
    paint();
    var attempt = audio.play();
    if (!attempt || !attempt.then) {
      state.on = true; paint(); audio.volume = LEVEL; return;
    }
    attempt.then(function () {
      state.on = true;
      paint();
      if (!audio.muted) fadeTo(LEVEL, 700);
      remember();
    }).catch(function () {
      /* Coming back to the tab must never play silently: if the browser says
         no, the transport tells the truth and the next press carries on. */
      if (allowSilent === false) {
        state.on = false;
        paint();
        remember();
        return;
      }
      /* a fresh document after a real page load: start it silent, then unmute */
      audio.muted = true;
      var muted = audio.play();
      if (!muted || !muted.then) { state.on = false; paint(); remember(); return; }
      muted.then(function () {
        state.on = true;
        paint();
        audio.volume = LEVEL;
        unmuteOnGesture();
        remember();
      }).catch(function () {
        /* this browser will not resume on its own: say so, keep the place */
        state.on = false;
        paint();
        remember();
      });
    });
  }

  function stop() {
    state.on = false;
    paint();
    remember();
    fadeTo(0, 260, function () {
      audio.pause();
      audio.muted = false;
      audio.volume = LEVEL;
    });
  }

  btn.addEventListener('click', function () {
    if (state.on) stop(); else start(true);
  });

  audio.addEventListener('loadedmetadata', function () {
    if (state.on) seekBack();
  });

  var lastWrite = 0;
  audio.addEventListener('timeupdate', function () {
    var now = Date.now();
    if (now - lastWrite < 900) return;
    lastWrite = now;
    remember();
  });

  /* ---------- the tab goes away: stop; it comes back: pick it up ----------
     Hiding the page pauses the track and the button says so. Coming back only
     resumes what was playing before, and only if the browser will do it with
     sound; otherwise the button stays honestly paused and the next press
     carries on from the same second. */
  var resumeWanted = false;

  function pauseForHide() {
    resumeWanted = !audio.paused;
    state.at = audio.currentTime || state.at;
    if (!audio.paused) audio.pause();
    state.on = false;
    paint();
    remember();
  }

  function resumeAfterHide() {
    if (!resumeWanted) return;
    resumeWanted = false;
    start(false);
  }

  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'hidden') pauseForHide();
    else resumeAfterHide();
  });
  window.addEventListener('pagehide', pauseForHide);

  paint();
  if (state.on) start(true);
})();

/* ------------------------------------- soft navigation: the riff never unloads
   A full document load takes the audio element with it, so a plain internal
   link is fetched and the page is swapped in place: same document, same
   transport, same second of the track. Only plain same-origin links are
   handled. Forms (posts, uploads), downloads, external hosts and the admin are
   left to the browser exactly as they were. Anything that goes wrong on the
   way — no fetch, a non-HTML answer, an error status, a page without the
   transport — falls back to a normal navigation, so a link can never die. */
(function () {
  if (window.__BTR_SOFT_NAV__ === false) return;
  if (!window.fetch || !window.DOMParser || !window.history || !window.history.pushState) return;
  if (!document.querySelector('[data-riff-player]')) return;

  var busy = false;

  function leaveTo(url) {
    window.location.href = url;
  }

  function ownPath(pathname) {
    /* the admin runs its own inline scripts and uploads files; checkout and
       logout are money and session flows. All of them keep the old behaviour. */
    return /^\/(admin|checkout|logout|static|media)(\/|$)/.test(pathname);
  }

  function linkFrom(node) {
    while (node && node.nodeType === 1) {
      if (node.tagName === 'A') return node;
      node = node.parentNode;
    }
    return null;
  }

  function targetOf(event) {
    if (event.defaultPrevented) return null;
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return null;
    var link = linkFrom(event.target);
    if (!link) return null;
    if (link.target && link.target !== '_self') return null;
    if (link.hasAttribute('download')) return null;
    var raw = link.getAttribute('href');
    if (!raw || raw.charAt(0) === '#') return null;
    if (/^(mailto:|tel:|javascript:)/i.test(raw)) return null;
    var url;
    try { url = new URL(link.href, window.location.href); } catch (e) { return null; }
    if (url.origin !== window.location.origin) return null;
    if (ownPath(url.pathname)) return null;
    /* same page, different hash: the browser's own scrolling is better */
    if (url.pathname === window.location.pathname && url.search === window.location.search) return null;
    return url;
  }

  function swap(doc, url, push) {
    var player = document.querySelector('[data-riff-player]');
    if (!player) { leaveTo(url); return; }

    var skip = doc.querySelector('[data-riff-player]');
    var incoming = document.createDocumentFragment();
    Array.prototype.forEach.call(doc.body.childNodes, function (node) {
      if (node === skip) return;
      if (node.nodeType === 1 && node.tagName === 'SCRIPT') return;
      incoming.appendChild(document.importNode(node, true));
    });

    /* the transport is never detached: it keeps playing through the swap */
    Array.prototype.slice.call(document.body.childNodes).forEach(function (node) {
      if (node !== player) document.body.removeChild(node);
    });
    document.body.insertBefore(incoming, player);
    document.body.classList.remove('is-locked');

    if (doc.title) document.title = doc.title;
    document.documentElement.lang = doc.documentElement.getAttribute('lang') || 'en';
    document.documentElement.dir = doc.documentElement.getAttribute('dir') || 'ltr';

    if (push) {
      try { window.history.pushState({ btrSoft: true }, '', url); } catch (e) {}
    }

    var hash = '';
    try { hash = new URL(url, window.location.href).hash; } catch (e) {}
    var spot = hash ? document.getElementById(hash.slice(1)) : null;
    if (spot && spot.scrollIntoView) spot.scrollIntoView();
    else if (!push && window.history.state && typeof window.history.state.btrScroll === 'number') {
      window.scrollTo(0, window.history.state.btrScroll);
    } else {
      window.scrollTo(0, 0);
    }

    bootSite();
  }

  function go(url, push) {
    if (busy) { leaveTo(url); return; }
    busy = true;
    if (push) {
      try {
        window.history.replaceState(
          Object.assign({}, window.history.state || {}, { btrScroll: window.scrollY }),
          '', window.location.href);
      } catch (e) {}
    }
    var asked = new URL(url, window.location.href);
    fetch(asked.href, {
      credentials: 'same-origin',
      redirect: 'follow',
      headers: { 'X-Requested-With': 'soft-nav' }
    }).then(function (response) {
      if (!response.ok) throw new Error('status ' + response.status);
      var type = response.headers.get('content-type') || '';
      if (type.indexOf('text/html') === -1) throw new Error('not html');
      return response.text().then(function (html) {
        return { html: html, url: response.url || asked.href };
      });
    }).then(function (out) {
      var doc = new DOMParser().parseFromString(out.html, 'text/html');
      if (!doc.body || !doc.querySelector('main') || !doc.querySelector('[data-riff-player]')) {
        throw new Error('unexpected page');
      }
      swap(doc, out.url, push);
      busy = false;
    }).catch(function () {
      busy = false;
      leaveTo(asked.href);
    });
  }

  document.addEventListener('click', function (event) {
    var url = targetOf(event);
    if (!url) return;
    event.preventDefault();
    go(url.href, true);
  });

  window.addEventListener('popstate', function () {
    go(window.location.href, false);
  });
})();
