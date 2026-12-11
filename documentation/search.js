// The complete edition topic list remains usable when JavaScript is disabled.
const search = document.querySelector('#guide-search');
if (search) {
  const results = [...document.querySelectorAll('[data-search]')];
  const count = document.querySelector('#search-count');
  search.addEventListener('input', () => {
    const query = search.value.toLocaleLowerCase().trim();
    let visible = 0;
    for (const result of results) {
      result.hidden = !result.dataset.search.includes(query);
      if (!result.hidden) visible++;
    }
    count.textContent = `${visible} matching topics in this edition`;
  });
}
