const get = id => document.getElementById(id);
const help = document.querySelector('details');

function icon(name, extra = '') {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    const use = document.createElementNS(svg.namespaceURI, 'use');
    use.setAttribute('href', '#' + name);
    svg.setAttribute('class', 'ico ' + extra);
    svg.setAttribute('aria-hidden', 'true');
    svg.append(use);
    return svg;
}

function changePage() {
    const page = ['#add', '#online'].includes(location.hash) ? location.hash : '#review';
    document.querySelectorAll('.page').forEach(el => el.hidden = '#' + el.id !== page);
    document.querySelectorAll('nav a').forEach(el => {
        if (el.hash === page) el.setAttribute('aria-current', 'page');
        else el.removeAttribute('aria-current');
    });
    help.open = false;
    window.scrollTo(0, 0);
}
window.addEventListener('hashchange', changePage);
document.addEventListener('click', event => {
    if (!help.contains(event.target)) help.open = false;
});
window.addEventListener('keydown', event => {
    if (event.key === 'Escape') help.open = false;
    if (get('review').hidden && ['ArrowRight', 'ArrowLeft'].includes(event.key)) event.stopPropagation();
}, true);
changePage();

// The original module owns filtering, navigation, rendering and zoom.
// Decorate its newly rendered elements without replacing event handlers.
function decorate() {
    const draft = get('draft');
    draft.querySelector('.warn')?.prepend(icon('help'));
    draft.querySelector('.suggest')?.prepend(icon('bulb'));
    const excel = draft.querySelector(':scope > b');
    if (excel) {
        const box = document.createElement('div');
        const text = document.createElement('div');
        excel.before(box);
        box.className = 'excel';
        box.append(icon('sheet'), text);
        text.append(excel, excel.nextElementSibling, excel.nextElementSibling.nextElementSibling);
    }
    const src = document.querySelector('.src');
    if (!src) return;
    src.prepend(icon('file', 'filemark'));
    src.querySelectorAll('a').forEach(link => {
        link.classList.add('btn');
        link.title = link.textContent;
        if (link.textContent.startsWith('Открыть ')) link.textContent = 'Открыть';
        link.prepend(icon('open'));
    });
    const zoom = get('zoom');
    if (zoom) {
        zoom.prepend(icon('expand'));
        get('doc').addEventListener('click', refreshZoom);
    }
    // Only the supplied demo SVGs have this known table geometry.
    const image = document.querySelector('#picture img:only-child');
    const row = src.querySelector('h2').textContent.match(/строка (\d+)$/);
    if (image && row && /^docs\/demo\/KP-\d\d\.svg$/.test(image.getAttribute('src'))) {
        const paper = document.createElement('div');
        paper.className = 'paper';
        paper.style.setProperty('--line-top', (182 + (Number(row[1]) - 1) * 34) / 720 * 100 + '%');
        image.before(paper);
        paper.append(image);
    }
}
function refreshZoom() {
    const zoom = get('zoom');
    if (zoom && !zoom.firstElementChild) zoom.prepend(icon('expand'));
}
new MutationObserver(decorate).observe(get('doc'), {childList:true});
function notice(message) {
    get('cards').hidden = true;
    get('empty').hidden = false;
    get('empty').textContent = message;
}
if (location.protocol === 'file:') {
    notice('Для проверки карточек запустите «Макет.cmd» из папки NewDeisgn.');
} else {
    import('./app.js').catch(() => notice('Не удалось показать карточки. Проверьте app.js и cards.json.'));
}

// Preview only. Do not insert imported markup or load any source URLs from it.
const result = get('result');
function preview(rows) {
    if (!Array.isArray(rows) || !rows.length || rows.some(row => typeof row?.name !== 'string' || !row.name.trim())) {
        throw new Error('Invalid cards');
    }
    const heading = document.createElement('h2');
    heading.textContent = 'Предпросмотр · ' + rows.length;
    const table = document.createElement('table');
    const addRow = values => {
        const tr = table.insertRow();
        values.forEach(value => tr.insertCell().textContent = value || '—');
    };
    addRow(['Наименование', 'Поставщик', 'Цена', 'Количество']);
    rows.slice(0, 10).forEach(row => addRow([row.name, row.vendor,
        row.price == null || row.price === '' ? '' : [row.price, row.currency].join(' '),
        row.quantity == null || row.quantity === '' ? '' : [row.quantity, row.unit].join(' ')]));
    const hint = document.createElement('p');
    hint.textContent = (rows.length > 10 ? 'Показаны первые 10 позиций. ' : '') + 'В макете данные не сохраняются.';
    result.replaceChildren(heading, table, hint);
    result.hidden = false;
    result.scrollIntoView({block:'nearest'});
}
get('manual').onsubmit = event => {
    event.preventDefault();
    const row = Object.fromEntries(new FormData(event.target));
    if (row.name.trim()) preview([row]);
    else event.target.elements.namedItem('name').focus();
};
get('import').onchange = async event => {
    const file = event.target.files[0];
    if (!file) return;
    try {
        preview(JSON.parse(await file.text()));
    } catch {
        result.hidden = false;
        result.textContent = 'Нужен JSON с массивом карточек. Для каждой позиции укажите название в поле name.';
    }
    event.target.value = '';
};

const offers = [
    ['КП', 'Кран шаровой DN 15', 'Волга Снаб', '11.01.2026', '01'],
    ['Прайс-лист', 'Кран шаровой DN 15, фильтр сетчатый DN 15', 'Волга Снаб', '11.01.2026', 'price'],
    ['КП', 'Кран шаровой DN 20', 'Трубный склад', '12.02.2026', '02'],
    ['КП', 'Клапан обратный DN 25', 'Урал Комплект', '13.03.2026', '03']
];
function searchExamples() {
    const {term, type} = Object.fromEntries(new FormData(get('query')));
    const words = term.toLowerCase().trim().split(/\s+/);
    const matches = get('matches');
    matches.replaceChildren();
    for (const [kind, title, vendor, date, id] of offers) {
        if (type && type !== kind) continue;
        if (!words.every(w => (title + ' ' + vendor).toLowerCase().includes(w))) continue;
        const item = document.createElement('div');
        item.className = 'match';
        const desc = document.createElement('div');
        const name = document.createElement('b');
        name.textContent = title;
        const meta = document.createElement('p');
        meta.textContent = [kind, 'Демо · ' + vendor, date].join(' · ');
        const link = document.createElement('a');
        link.href = id === 'price' ? 'price.html' : 'docs/demo/KP-' + id + '.svg';
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.className = 'btn';
        link.append('Открыть пример', icon('open'));
        desc.append(name, meta);
        item.append(desc, link);
        matches.append(item);
    }
    if (!matches.childElementCount) matches.textContent = 'В примерах совпадений нет. Попробуйте «кран» или «клапан».';
}
get('query').onsubmit = event => { event.preventDefault(); searchExamples(); };
get('query').elements.namedItem('type').onchange = searchExamples;
searchExamples();
