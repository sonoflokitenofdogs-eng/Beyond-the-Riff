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
