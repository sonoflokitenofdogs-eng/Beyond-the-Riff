/* Beyond the Riff — theme, menu, filters, steppers, small form behaviour */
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
  });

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
