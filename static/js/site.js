const menuButton = document.getElementById('menuBtn');
if (menuButton) {
  menuButton.addEventListener('click', () => document.getElementById('navlinks').classList.toggle('open'));
}
document.querySelectorAll('.navlinks a').forEach(link => link.addEventListener('click', () => {
  document.getElementById('navlinks')?.classList.remove('open');
}));
const filterBox = document.getElementById('filters');
if (filterBox) {
  filterBox.addEventListener('click', event => {
    const button = event.target.closest('.filter');
    if (!button) return;
    document.querySelectorAll('.filter').forEach(item => item.classList.remove('active'));
    button.classList.add('active');
    const filter = button.dataset.filter;
    document.querySelectorAll('.product').forEach(product => {
      product.hidden = filter !== 'all' && !product.dataset.category.split(' ').includes(filter);
    });
  });
}


const translations={shop:"تسوق",attitude:"روحنا",contact:"تواصل معنا",about:"من نحن",bag:"الحقيبة",heroEyebrow:"للي عمرهم ما اختاروا الصمت",heroText:"مش معمول علشان تندمج مع الكل. معمول للجريئين وعشاق الصوت العالي واللي عايشين خارج المألوف. اكتشف أساسيات الروك والميتال.",explore:"اكتشف المجموعة",collectionTitle:"ملابس الروك والميتال",allPieces:"كل المنتجات",graphicTees:"تيشيرتات بطبعات",darkClassics:"تصميمات داكنة",viewPiece:"عرض المنتج ↗",addToBag:"أضف إلى الحقيبة +"};
const languageButton=document.getElementById("languageToggle"),themeButton=document.getElementById("themeToggle");
function applyLanguage(language){const ar=language==="ar";document.documentElement.lang=ar?"ar":"en";document.documentElement.dir=ar?"rtl":"ltr";document.querySelectorAll("[data-i18n]").forEach(node=>{const key=node.dataset.i18n;if(!node.dataset.enText)node.dataset.enText=node.textContent;node.textContent=ar?(translations[key]||node.dataset.enText):node.dataset.enText;});if(languageButton)languageButton.textContent=ar?"English":"عربي";localStorage.setItem("btr-language",language);}
function applyTheme(theme){document.documentElement.dataset.theme=theme;if(themeButton)themeButton.textContent=theme==="light"?"☾":"☀";localStorage.setItem("btr-theme",theme);}
languageButton?.addEventListener("click",()=>applyLanguage(localStorage.getItem("btr-language")==="ar"?"en":"ar"));
themeButton?.addEventListener("click",()=>applyTheme(document.documentElement.dataset.theme==="light"?"dark":"light"));
applyLanguage(localStorage.getItem("btr-language")||"en");applyTheme(localStorage.getItem("btr-theme")||"dark");
