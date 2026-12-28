const get = id => document.getElementById(id);
const help = document.querySelector('header details');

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
// Display only. Keep precision and the original proposal text, including its unit.
function decimalText(value) {
    const text = String(value);
    if (!/^-?\d+(?:[.,]\d+)?$/.test(text)) return text;
    const [whole, fraction] = text.split(/[.,]/);
    const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0');
    return fraction == null ? grouped : grouped + ',' + fraction;
}

function presentPrice(draft) {
    const offer = draft.querySelector('.suggest p');
    const price = draft.querySelector('.price');
    // Other suggestions are free text. Never infer a price from those.
    const parts = offer?.textContent.match(/^Указать цену (\d+(?:[.,]\d+)?) ([A-Z]{3}) (за .+)$/);
    if (!price || !parts) return;
    const comparison = offer.parentElement;
    comparison.classList.add('comparison');
    const original = document.createElement('div');
    original.className = 'original';
    original.append('В черновике', price.querySelector('strong'));
    price.remove();
    const proposed = document.createElement('strong');
    proposed.textContent = decimalText(parts[1]) + ' ' + parts[2];
    offer.replaceChildren('На согласование', proposed);
    comparison.querySelector('b').replaceWith(original);
    const unit = document.createElement('small');
    unit.textContent = 'Цена ' + parts[3];
    offer.after(unit);
}

function decorate() {
    const draft = get('draft');
    draft.querySelector('.warn')?.prepend(icon('help'));
    presentPrice(draft);
    draft.querySelector('.excel')?.prepend(icon('sheet'));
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
    notice('Для проверки карточек запустите «Запустить.cmd» из папки NewDeisgn.');
} else {
    import('./app.js').catch(() => notice('Не удалось показать карточки. Проверьте app.js и cards.json.'));
}


const result = get('result');
const manual = get('manual');
let revision = 0;
function cancelPreview() {
    revision++;
    result.replaceChildren();
    result.hidden = true;
}
manual.addEventListener('input', cancelPreview);
get('document').onchange = () => {
    const file = get('document').files[0];
    get('attachmentName').textContent = file ? file.name : 'Выбрать PDF, PNG или JPEG';
    get('detach').hidden = !file;
};
get('detach').onclick = () => {
    get('document').value = '';
    get('document').onchange();
    cancelPreview();
};

function display(message) {
    result.hidden = false;
    result.textContent = message;
    result.scrollIntoView({block:'nearest'});
}

async function request(action, kind, body) {
    const response = await fetch('./api/'+action, {
        method:'POST',
        headers:{'X-Card-Import':'1','X-Format':kind,'Content-Type':'application/octet-stream'},
        body
    });
    if (!response.headers.get('Content-Type')?.includes('application/json')) {
        throw new Error('Для записи запустите «Запустить.cmd» в NewDeisgn.');
    }
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Ошибка импорта.');
    return data;
}

async function preview(kind, body, token) {
    if (token!==revision) return;
    display('Проверяем карточки и документы…');
    try {
        const data = await request('preview',kind,body);
        if (token!==revision) return;
        const heading = document.createElement('h2');
        heading.textContent = 'Предпросмотр (' + data.count + ')';
        const viewport = document.createElement('div');
        viewport.className = 'table-scroll';
        viewport.tabIndex = 0;
        const table = document.createElement('table');
        table.setAttribute('aria-label', 'Позиции для добавления');
        viewport.append(table);
        const header = table.createTHead().insertRow();
        for (const title of ['Код','Наименование','Поставщик','Цена','Количество']) {
            const cell = document.createElement('th');
            cell.scope = 'col';
            cell.textContent = title;
            header.append(cell);
        }
        const rows = table.createTBody();
        for (const row of data.preview) {
            const tr = rows.insertRow();
            const values = [row.num, row.name, row.vendor,
                row.price == null ? '' : [decimalText(row.price), row.currency].join(' '),
                row.quantity == null ? '' : [decimalText(row.quantity), row.unit].join(' ')];
            values.forEach(value => tr.insertCell().textContent = value || '—');
        }
        const hint = document.createElement('p');
        if (data.count > data.preview.length) {
            hint.className = 'partial';
            hint.textContent = 'Показаны первые ' + data.preview.length + ' из ' + data.count + '. ';
        }
        hint.textContent += 'В cards.json будут добавлены все позиции. Исходная книга Excel не изменится.';
        const save = document.createElement('button');
        save.type = 'button';
        save.className = 'main';
        save.textContent = 'Сохранить все (' + data.count + ')';
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.textContent = 'Отмена';
        cancel.onclick = cancelPreview;
        save.onclick = async () => {
            if (token!==revision) return;
            get('add').inert = true;
            save.textContent = 'Сохранение…';
            try {
                const saved = await request('save',kind,body);
                sessionStorage.setItem('savedCard', saved.first);
                history.replaceState(null,'','#review');
                location.reload();
            } catch (error) {
                get('add').inert = false;
                display(error.message);
            }
        };
        result.replaceChildren(heading, hint, viewport, save, cancel);
        result.hidden = false;
        result.scrollIntoView({block:'nearest'});
    } catch (error) {
        if (token===revision) display(error.message);
    }
}

function toBase64(file) {
    return new Promise((resolve,reject) => {
        const reader = new FileReader();
        reader.onerror = () => reject(new Error('Не удалось прочитать вложение.'));
        reader.onload = () => resolve(reader.result.split(',')[1]);
        reader.readAsDataURL(file);
    });
}
manual.onsubmit = async event => {
    event.preventDefault();
    cancelPreview();
    const token = revision;
    const row = Object.fromEntries(new FormData(manual));
    if (row.link) row.web = [{title:'Открыть предложение', url:row.link}];
    delete row.link;
    const payload = {row};
    const file = get('document').files[0];
    if (file) {
        if (!file.size || file.size>20000000) return display('Выберите непустой файл до 20 МБ.');
        payload.ext = file.name.split('.').pop();
        try { payload.blob = await toBase64(file); }
        catch (error) { return display(error.message); }
    }
    preview('manual', JSON.stringify(payload),token);
};
get('import').onchange = event => {
    const file = event.target.files[0];
    if (!file) return;
    cancelPreview();
    event.target.value = '';
    const zip = file.name.toLowerCase().endsWith('.zip');
    if (file.size > (zip ? 100000000 : 12000000)) return display('Файл слишком большой.');
    preview(zip ? 'zip' : 'json',file,revision);
};

// Keep the public query separate from local review data. Never prefill from a card.
const query = get('query');
function searchURL() {
    const {term,type,format,engine} = Object.fromEntries(new FormData(query));
    const yandex = engine==='Яндекс';
    const url = new URL(yandex ? 'https://yandex.ru/search/' : 'https://www.google.com/search');
    const suffix = format ? (yandex ? ' mime:' : ' filetype:') + format : '';
    const words = term.trim() + ' "' + type + '"' + suffix;
    get('outgoing').textContent = term.trim() ? engine + ' · ' + words : 'Введите поисковый запрос.';
    url.searchParams.set(yandex ? 'text' : 'q', words);
    return url.href;
}
query.oninput = searchURL;
query.onchange = searchURL;
query.onsubmit = event => {
    event.preventDefault();
    if (query.elements.term.value.trim()) window.open(searchURL(),'_blank','noopener,noreferrer');
};
searchURL();
get('found').onsubmit = event => {
    event.preventDefault();
    const field = manual.elements.link;
    if (field.value && !confirm('Заменить ссылку в черновике?')) return;
    cancelPreview();
    field.value = get('found').elements.url.value;
    if (!manual.elements.namedItem('name').value) manual.elements.namedItem('name').value = query.elements.term.value.trim();
    manual.querySelector('.more').open = true;
    location.hash = 'add';
};
