const response = await fetch('./cards.json');
if (!response.ok) {
    throw new Error(`Ошибка загрузки карточек: ${response.status}`);
}

const data = await response.json();
let list = data;
let k = 0;

const $ = id => document.getElementById(id);

const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
}[c]));

function num(v) {
    if (v == null || v === '') return '—';
    const n = Number(v);
    return Number.isFinite(n)
        ? n.toLocaleString('ru-RU', { maximumFractionDigits: 20 })
        : String(v);
}

const btn = (path, label) =>
    '<a href="' + esc(path) +
    '" target="_blank" rel="noopener noreferrer">' +
    esc(label) + '</a>';

const field = (label, v, wide = false) => '<div class="' + (wide ? 'full' : '')
        + '"><div class="small">' + label
        + '</div><strong>' + esc(v || '—')
        + '</strong></div>';

function renderDraft(x) {
    let draft = '<div class="row"><span id="code">' + x.num
        + '</span><span class="label">' + esc(x.topic)
        + '</span></div><h1>' + esc(x.name)
        + '</h1><div class="warn"><strong>' + esc(x.question)
        + '</strong><p>' + esc(x.note)
        + '</p></div><b>Решения.xlsx · ' + x.num
        + '</b><br><span class="small">E — решение, F — ответ и основание, G–J — исправления.</span>';
    if (x.proposed) draft += '<div class="suggest"><b>На согласование</b><p>' + esc(x.proposed)
        + '</p>'
        + x.web.map(a => '<a target="_blank" rel="noopener noreferrer" href="' + esc(a.url)
        + '">' + esc(a.title) + ' ↗</a>').join('<br>')
        + '</div>';
    if (x.source) draft += '<hr><div class="label">Данные черновика</div><div class="grid">'
        + field('Цена за единицу', x.price == null ? '' : num(x.price) + ' ' + (x.currency || '· валюта не указана'))
        + field('Количество и единица', num(x.quantity) + ' ' + x.unit)
        + field('Сумма строки', num(x.total))
        + field('НДС', x.vat)
        + field('Дата', x.date.split('-').reverse().join('.'))
        + field('Доставка', x.delivery)
        + field('Поставщик', x.vendor, true) + '</div>' + (x.specs ? '<div class="small">Описание</div><p>' + esc(x.specs) + '</p>' : '');
    $('draft').innerHTML = draft;
    $('draft').scrollTop = 0;
}

function renderFragment(fragment) {
    const lines = fragment.trim().split('\n');
    if (!fragment) return '';

    let content;
    if (lines.length === 2 && lines[0].includes('|')) {
        const [headers, values] = lines.map(row => row.split('|').map(v => v.trim()));
        const rows = values.map((value, i) => {
            if (!value) return '';
            const label = headers[i] || 'Графа ' + (i + 1);
            return '<tr><th>' + esc(label) + '</th><td>' + esc(value) + '</td></tr>';
        });
        content = '<table>' + rows.join('') + '</table>';
    } else {
        content = '<pre>' + esc(fragment) + '</pre>';
    }
    return '<div class="pad"><div class="label">Распознанный фрагмент</div>'
        + content
        + '<div class="small">При расхождении проверьте оригинал.</div></div>';
}

function renderDocument(x) {
    const peers = data.filter(y => y.j === x.j),
        link = (x.source || '').slice(5);
    const same = peers.length > 1 ? '<div class="pad"><b>Позиции из этого документа</b><div class="links">'
        + peers.map(p => '<button data-p="' + p.num + '" title="' + esc(p.name) + '" class="' + (p.num === x.num ? 'on' : '')
        + '">' + p.num
        + '</button>').join('')
        + '</div></div>' : '';
    if (!x.source) {
        $('doc').innerHTML = '<div class="pad"><h2>Ограничение на передачу</h2><p>Документ и коммерческие данные не включены. Впишите в F только реквизиты письменного разрешения либо укажите, что оно отсутствует.</p></div>';
        return;
    }
    const evidence = renderFragment(x.fragment);
    $('doc').innerHTML = '<div class="src"><h2>' + esc(link)
        + ' · ' + esc(x.loc)
        + '</h2><div class="small">' + esc(x.filename)
        + '</div><div class="links">'
        + btn(x.source, 'Открыть ' + link)
        + (x.extra ? btn(x.extra, 'Сравнить с ' + x.extra.slice(5)) : '')
        + (x.images.length ? '<button id="zoom">Увеличить</button>' : '')
        + '</div><div class="small" style="margin-top:7px">Если браузер скачивает копию, откройте файл из папки docs.</div></div>'
        + (x.images.length ? '<div id="picture">'
        + x.images.map(src => '<img alt="Страница источника" src="' + esc(src)
        + '">').join('')
        + '</div>' : '')
        + evidence + same;
    $('doc').scrollTop = 0;
    if ($('zoom')) {
        $('zoom').onclick = $('picture').onclick = () => {
            $('zoom').textContent = $('picture').classList.toggle('big') ? 'По ширине' : 'Увеличить';
        };
    }
    document.querySelectorAll('[data-p]').forEach(button => {
        button.onclick = () => selectPosition(button.dataset.p);
    });
}

function render() {
    const x = list[k];
    $('cards').style.display = x ? '' : 'none';
    $('empty').hidden = !!x;
    $('count').textContent = (x ? k + 1 : 0) + ' из ' + list.length;
    $('prev').disabled = k === 0;
    $('next').disabled = k >= list.length - 1;
    if (!x) return;

    renderDraft(x);
    renderDocument(x);
}

function filter() {
    const group = $('group').value;
    const terms = $('search').value.toLowerCase().trim().replace(/^р(\d)/, 'p$1').split(/\s+/);
    list = data.filter(x => (!group || x.topic === group) && terms.every(term =>
        [x.num, x.name, x.vendor, x.specs, x.source, x.filename, x.loc, x.proposed]
            .join(' ').toLowerCase().includes(term)
    ));
    k = 0;
    render();
}

function reset() {
    $('search').value = $('group').value = '';
    filter();
}

function selectPosition(code) {
    if (!list.some(v => v.num === code)) reset();
    k = list.findIndex(v => v.num === code);
    render();
}

for (const group of new Set(data.map(x => x.topic))) {
    const count = data.filter(x => x.topic === group).length;
    $('group').add(new Option(group + ' · ' + count, group));
}

$('group').onchange = $('search').oninput = filter;
$('clear').onclick = reset;
$('prev').onclick = () => {
    if (k > 0) {
        k--;
        render();
    }
};
$('next').onclick = () => {
    if (k + 1 < list.length) {
        k++;
        render();
    }
};

document.onkeydown = e => {
    if (['INPUT', 'SELECT'].includes(e.target.tagName) || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key === 'ArrowRight') $('next').click();
    if (e.key === 'ArrowLeft') $('prev').click();
};

render();
