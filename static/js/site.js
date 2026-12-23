/* Beyond the Riff: navigation, filters, language and theme */
const menuButton = document.getElementById('menuBtn');
if (menuButton) menuButton.addEventListener('click', () => document.getElementById('navlinks')?.classList.toggle('open'));
document.querySelectorAll('.navlinks a').forEach(link => link.addEventListener('click', () => document.getElementById('navlinks')?.classList.remove('open')));

const filterBox = document.getElementById('filters');
if (filterBox) filterBox.addEventListener('click', event => {
  const button = event.target.closest('.filter');
  if (!button) return;
  document.querySelectorAll('.filter').forEach(item => item.classList.toggle('active', item === button));
  const filter = button.dataset.filter;
  document.querySelectorAll('.product').forEach(product => {
    product.hidden = filter !== 'all' && !product.dataset.category.split(' ').includes(filter);
  });
});

const translations = {
  shop:"تسوق", attitude:"روحنا", contact:"تواصل معنا", about:"من نحن", bag:"الحقيبة",
  heroEyebrow:"للي عمرهم ما اختاروا الصمت",
  heroText:"مش معمول علشان تندمج مع الكل. معمول للجريئين وعشاق الصوت العالي واللي عايشين خارج المألوف. اكتشف أساسيات الروك والميتال.",
  explore:"اكتشف المجموعة", collectionTitle:"ملابس الروك والميتال",
  allPieces:"كل المنتجات", graphicTees:"تيشيرتات بطبعات", darkClassics:"تصميمات داكنة",
  viewPiece:"عرض المنتج ↗", addToBag:"أضف إلى الحقيبة +"
};
const languageButton = document.getElementById('languageToggle');
const themeButton = document.getElementById('themeToggle');
function readPreference(key, fallback) {
  try { return localStorage.getItem(key) || fallback; } catch (_) { return fallback; }
}
function savePreference(key, value) {
  try { localStorage.setItem(key, value); } catch (_) {}
}
function applyLanguage(language) {
  const isArabic = language === 'ar';
  document.documentElement.lang = isArabic ? 'ar' : 'en';
  document.documentElement.dir = isArabic ? 'rtl' : 'ltr';
  document.querySelectorAll('[data-i18n]').forEach(node => {
    const key = node.dataset.i18n;
    if (!node.dataset.originalText) node.dataset.originalText = node.textContent;
    node.textContent = isArabic ? (translations[key] || node.dataset.originalText) : node.dataset.originalText;
  });
  if (languageButton) languageButton.textContent = isArabic ? 'English' : 'عربي';
  savePreference('btr-language', language);
}
function applyTheme(theme) {
  const selected = theme === 'light' ? 'light' : 'dark';
  document.documentElement.dataset.theme = selected;
  if (themeButton) {
    themeButton.textContent = selected === 'light' ? '☾' : '☀';
    themeButton.setAttribute('aria-label', selected === 'light' ? 'Switch to dark mode' : 'Switch to light mode');
    themeButton.setAttribute('title', selected === 'light' ? 'Dark mode' : 'Light mode');
  }
  savePreference('btr-theme', selected);
}
languageButton?.addEventListener('click', () => applyLanguage(readPreference('btr-language', 'en') === 'ar' ? 'en' : 'ar'));
themeButton?.addEventListener('click', () => applyTheme(document.documentElement.dataset.theme === 'light' ? 'dark' : 'light'));
applyLanguage(readPreference('btr-language', 'en'));
applyTheme(readPreference('btr-theme', 'dark'));


// Scroll reveal: progressively reveals content without blocking non-JS users.
if ('IntersectionObserver' in window && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
  document.documentElement.classList.add('js-motion');
  const revealTargets = document.querySelectorAll(
    'main section:not(.hero), .section-head, .manifesto-box, .product, .detail-art, .detail-copy, .contact-card, .order-summary'
  );
  const revealObserver = new IntersectionObserver((entries, observer) => {
    entries.forEach(entry => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add('is-visible');
      observer.unobserve(entry.target);
    });
  }, { threshold: 0.12, rootMargin: '0px 0px -35px 0px' });
  revealTargets.forEach((element, index) => {
    element.classList.add('motion-reveal');
    if (element.classList.contains('product')) {
      element.style.transitionDelay = (index % 4) * 75 + 'ms';
    }
    revealObserver.observe(element);
  });
}


// Active glass-tab state follows the current page and section.
(() => {
  const nav = document.getElementById('navlinks');
  if (!nav) return;
  const links = [...nav.querySelectorAll('a')];
  const markActive = () => {
    const path = location.pathname;
    const hash = location.hash;
    let active = links.find(a => hash && a.getAttribute('href').endsWith(hash));
    if (!active) active = links.find(a => {
      const href = a.getAttribute('href') || '';
      return href.split('#')[0] === path && href.split('#')[0] !== '';
    });
    links.forEach(a => {
      if (a === active) a.setAttribute('aria-current','page');
      else a.removeAttribute('aria-current');
    });
  };
  markActive();
  window.addEventListener('hashchange', markActive);
})();

// Small press feedback for touch devices; no dependency on external libraries.
document.querySelectorAll('.btn,.tool-btn,.filter,.cart-btn').forEach(control => {
  control.addEventListener('pointerdown', () => control.classList.add('is-pressed'));
  ['pointerup','pointercancel','pointerleave'].forEach(type =>
    control.addEventListener(type, () => control.classList.remove('is-pressed'))
  );
});
