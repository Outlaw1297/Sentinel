'use strict';

// Rendering uses textContent and DOM nodes only: task details and account
// names come from game text and logs and must never be parsed as markup.

const CATEGORIES = [
    { key: 'CLEAN', field: 'clean', label: 'Clean', glyph: '✓' },
    { key: 'WARNED', field: 'warned', label: 'Warnings', glyph: '!' },
    { key: 'PREEMPTED', field: 'preempted', label: 'Preempted', glyph: '‖' },
    { key: 'COOLDOWN', field: 'cooldown', label: 'Cooldown', glyph: '❄' },
    { key: 'FAILED', field: 'failed', label: 'Failed', glyph: '✕' },
];
const CATEGORY_BY_KEY = Object.fromEntries(CATEGORIES.map(c => [c.key, c]));
const WINDOWS = ['run', '24h', '3d', '7d'];
const REFRESH_MS = 60_000;
const SVG_NS = 'http://www.w3.org/2000/svg';
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

const state = {
    workspaceId: null,
    window: '24h',
    accountId: '',
    stats: null,
    status: null,
    recent: null,
    timer: null,
    sorts: {},
    loadId: 0,
};

function el(tag, options = {}, children = []) {
    const node = document.createElement(tag);
    if (options.className) node.className = options.className;
    if (options.text !== undefined) node.textContent = options.text;
    if (options.title) node.title = options.title;
    for (const [name, value] of Object.entries(options.attrs || {})) {
        node.setAttribute(name, value);
    }
    for (const child of children) {
        if (child) node.append(child);
    }
    return node;
}

function svg(tag, attrs = {}) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [name, value] of Object.entries(attrs)) {
        node.setAttribute(name, value);
    }
    return node;
}

function badge(categoryKey) {
    const category = CATEGORY_BY_KEY[categoryKey];
    return el('span', {
        className: `badge badge-${category.key}`,
        text: category.glyph,
        attrs: { 'aria-hidden': 'true' },
    });
}

function resultLabel(categoryKey) {
    return el('span', { className: 'result' }, [badge(categoryKey), document.createTextNode(CATEGORY_BY_KEY[categoryKey].label)]);
}

function parseLocal(value) {
    // Times are the bot PC's LocalDateTime without an offset, which browsers parse as local time.
    return value ? new Date(value) : null;
}

function pad(value) {
    return String(value).padStart(2, '0');
}

function formatClock(date) {
    return `${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function sameDay(a, b) {
    return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

function formatWhen(value) {
    const date = parseLocal(value);
    if (!date) return '–';
    return sameDay(date, new Date()) ? formatClock(date) : `${WEEKDAYS[date.getDay()]} ${formatClock(date)}`;
}

function formatDuration(totalSeconds) {
    const seconds = Math.max(0, Math.round(totalSeconds || 0));
    if (seconds < 60) return `${seconds}s`;
    const minutes = Math.floor(seconds / 60);
    if (minutes < 60) return `${minutes}m ${pad(seconds % 60)}s`;
    return `${Math.floor(minutes / 60)}h ${pad(minutes % 60)}m`;
}

function formatCount(value) {
    return Number(value || 0).toLocaleString();
}

function cleanRate(tally) {
    return tally.runs ? tally.clean / tally.runs : null;
}

function formatRate(rate) {
    return rate === null ? '–' : `${Math.round(rate * 100)}%`;
}

async function api(path) {
    const response = await fetch(path, { cache: 'no-store' });
    if (!response.ok) {
        let detail = '';
        try {
            const body = await response.json();
            detail = body.detail || body.error || '';
        } catch (ignored) {
            detail = '';
        }
        throw new Error(detail || `${path} answered HTTP ${response.status}`);
    }
    return response.json();
}

function readLocation() {
    const params = new URLSearchParams(window.location.search);
    if (WINDOWS.includes(params.get('window'))) state.window = params.get('window');
    if (/^\d+$/.test(params.get('account') || '')) state.accountId = params.get('account');
}

function writeLocation() {
    const params = new URLSearchParams();
    if (state.window !== '24h') params.set('window', state.window);
    if (state.accountId) params.set('account', state.accountId);
    const query = params.toString();
    window.history.replaceState(null, '', query ? `?${query}` : window.location.pathname);
}

async function load() {
    const loadId = ++state.loadId;
    const currentRun = state.window === 'run';
    try {
        const account = state.accountId ? `&accountId=${encodeURIComponent(state.accountId)}` : '';
        const [stats, status, recent] = await Promise.all([
            api(`/api/frostguard/run-stats?window=${state.window}${account}`),
            api('/api/frostguard/fleet-status'),
            api(`/api/frostguard/run-history?limit=50${currentRun ? '&window=run' : ''}${account}`),
        ]);
        if (loadId !== state.loadId) return;
        Object.assign(state, { stats, status, recent });
        hideError();
        render();
        document.getElementById('updated').textContent = `Updated ${formatClock(new Date())}`;
    } catch (failure) {
        if (loadId !== state.loadId) return;
        document.getElementById('run-range').hidden = true;
        showError(`Could not load statistics from Frostguard (${failure.message}). Is the app still running?`);
    }
}

function showError(message) {
    const banner = document.getElementById('error-banner');
    banner.textContent = message;
    banner.hidden = false;
}

function hideError() {
    document.getElementById('error-banner').hidden = true;
}

function render() {
    renderStatus();
    renderAccountOptions();
    renderFigures();
    renderLegend();
    renderTimeline();
    renderTimelineTable();
    renderNow();
    renderTasks();
    renderAccounts();
    renderIssues();
    renderRecent();
}

function renderStatus() {
    const pill = document.getElementById('bot-status');
    const running = Boolean(state.status && state.status.botRunning);
    const executing = state.status ? state.status.executingTasks : 0;
    pill.replaceChildren(
        el('span', { className: `status-dot${running ? ' running' : ''}`, attrs: { 'aria-hidden': 'true' } }),
        document.createTextNode(running
            ? `Running · ${executing} ${executing === 1 ? 'task' : 'tasks'} executing`
            : 'Automation stopped'));
    document.getElementById('subtitle').textContent =
        `Frostguard · bot PC local time · history kept ${state.stats.retentionDays} days`;
    renderRunRange();
}

function renderRunRange() {
    const label = document.getElementById('run-range');
    const run = state.stats.run;
    label.hidden = !run;
    if (!run) {
        label.textContent = '';
        return;
    }
    const start = parseLocal(run.startedAt);
    const end = parseLocal(run.endedAt || state.stats.to);
    const length = formatDuration((end - start) / 1000);
    if (run.source === 'uptime') {
        label.textContent = `Since Frostguard opened at ${formatWhen(run.startedAt)} · ${length}`;
    } else if (run.active) {
        label.textContent = `Started ${formatWhen(run.startedAt)} · running for ${length}`;
    } else {
        const ended = sameDay(start, end) ? formatClock(end) : `${WEEKDAYS[end.getDay()]} ${formatClock(end)}`;
        label.textContent = `Latest run ${formatWhen(run.startedAt)} – ${ended} · ${length}`;
    }
    label.title = run.appStartedAt ? `Frostguard opened ${formatWhen(run.appStartedAt)}` : '';
}

function renderAccountOptions() {
    const select = document.getElementById('account-filter');
    const accounts = (state.status && state.status.accounts) || [];
    const wanted = ['', ...accounts.map(account => String(account.id))];
    const current = Array.from(select.options).map(option => option.value);
    if (wanted.join(',') !== current.join(',')) {
        select.replaceChildren(el('option', { text: 'All accounts', attrs: { value: '' } }),
            ...accounts.map(account => el('option', { text: account.name, attrs: { value: String(account.id) } })));
    }
    select.value = state.accountId;
}

function renderFigures() {
    const totals = state.stats.totals;
    const rate = cleanRate(totals);
    document.getElementById('hero-value').textContent = formatRate(rate);
    document.getElementById('hero-note').textContent = totals.runs
        ? `${formatCount(totals.clean)} of ${formatCount(totals.runs)} runs finished with no warnings`
        : 'No runs recorded in this range yet';

    const tiles = [
        { label: 'Runs', value: formatCount(totals.runs) },
        { label: 'With warnings', value: formatCount(totals.warned), category: 'WARNED' },
        { label: 'Failed', value: formatCount(totals.failed), category: 'FAILED' },
        { label: 'Cooldowns', value: formatCount(totals.cooldown), category: 'COOLDOWN' },
        { label: 'Preempted', value: formatCount(totals.preempted), category: 'PREEMPTED' },
        { label: 'Average run', value: formatDuration(totals.averageSeconds) },
        { label: 'Busy time', value: formatDuration(totals.busySeconds) },
    ];
    document.getElementById('tiles').replaceChildren(...tiles.map(tile => el('div', { className: 'tile card' }, [
        el('span', { className: 'tile-label' }, [tile.category ? badge(tile.category) : null, document.createTextNode(tile.label)]),
        el('span', { className: 'tile-value', text: tile.value }),
    ])));
}

function renderLegend() {
    document.getElementById('legend').replaceChildren(...CATEGORIES.map(category =>
        el('li', {}, [badge(category.key), document.createTextNode(category.label)])));
}

function bucketLabel(start, short) {
    const date = parseLocal(start);
    if (state.stats.bucketMinutes >= 1440) return `${WEEKDAYS[date.getDay()]} ${date.getDate()}`;
    if (state.stats.bucketMinutes >= 360 || (state.stats.run && state.stats.bucketMinutes >= 120)) {
        return short && date.getHours() !== 0 ? formatClock(date) : `${WEEKDAYS[date.getDay()]} ${formatClock(date)}`;
    }
    return formatClock(date);
}

function bucketRange(bucket) {
    const start = parseLocal(bucket.start);
    const end = new Date(start.getTime() + state.stats.bucketMinutes * 60_000);
    const day = `${WEEKDAYS[start.getDay()]} ${start.getDate()}`;
    return state.stats.bucketMinutes >= 1440 ? day : `${day}, ${formatClock(start)}–${formatClock(end)}`;
}

function niceStep(max) {
    if (max <= 4) return 1;
    const rough = max / 4;
    const magnitude = 10 ** Math.floor(Math.log10(rough));
    const normalized = rough / magnitude;
    const step = normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10;
    return step * magnitude;
}

function renderTimeline() {
    const container = document.getElementById('timeline-chart');
    const timeline = state.stats.timeline;
    if (!state.stats.totals.runs) {
        container.replaceChildren(el('p', { className: 'empty', text: 'No runs recorded in this range yet.' }));
        return;
    }
    const width = Math.max(320, container.clientWidth);
    const height = 240;
    const margin = { top: 8, right: 8, bottom: 28, left: 40 };
    const plotWidth = width - margin.left - margin.right;
    const plotHeight = height - margin.top - margin.bottom;
    const maxRuns = Math.max(1, ...timeline.map(bucket => bucket.runs));
    const step = niceStep(maxRuns);
    const top = Math.ceil(maxRuns / step) * step;
    const y = value => margin.top + plotHeight - (value / top) * plotHeight;
    const band = plotWidth / timeline.length;
    const barWidth = Math.min(24, band * 0.6);
    const labelEvery = Math.ceil(timeline.length / Math.max(1, Math.floor(plotWidth / 64)));

    const root = svg('svg', {
        viewBox: `0 0 ${width} ${height}`,
        height: String(height),
        role: 'img',
        'aria-label': `Runs per ${state.stats.bucketMinutes >= 1440 ? 'day' : 'period'} by result; the table view lists every value`,
    });
    for (let value = 0; value <= top; value += step) {
        root.append(svg('line', {
            class: value === 0 ? 'baseline' : 'gridline',
            x1: margin.left, x2: width - margin.right, y1: y(value), y2: y(value),
        }));
        const tick = svg('text', { class: 'tick', x: margin.left - 8, y: y(value) + 4, 'text-anchor': 'end' });
        tick.textContent = formatCount(value);
        root.append(tick);
    }

    timeline.forEach((bucket, index) => {
        const center = margin.left + band * index + band / 2;
        const group = svg('g');
        let base = 0;
        const segments = CATEGORIES.filter(category => bucket[category.field] > 0);
        segments.forEach((category, segmentIndex) => {
            const count = bucket[category.field];
            const yTop = y(base + count);
            const yBottom = y(base);
            // A 2px surface gap separates stacked segments.
            const gap = segmentIndex === 0 ? 0 : 2;
            const segmentHeight = Math.max(1, yBottom - yTop - gap);
            const isTop = segmentIndex === segments.length - 1;
            group.append(svg('path', {
                class: `seg-${category.key}`,
                d: columnPath(center - barWidth / 2, yTop, barWidth, segmentHeight, isTop ? Math.min(4, segmentHeight) : 0),
            }));
            base += count;
        });
        const hit = svg('rect', {
            class: 'hit',
            x: margin.left + band * index, y: margin.top, width: band, height: plotHeight,
            tabindex: '0',
            'aria-label': `${bucketRange(bucket)}: ${bucket.runs} runs`,
        });
        hit.addEventListener('mouseenter', event => showBucketTooltip(bucket, event, hit));
        hit.addEventListener('mousemove', event => positionTooltip(event.clientX, event.clientY));
        hit.addEventListener('mouseleave', () => hideTooltip(hit));
        hit.addEventListener('focus', () => {
            const box = hit.getBoundingClientRect();
            showBucketTooltip(bucket, { clientX: box.left + box.width / 2, clientY: box.top + 24 }, hit);
        });
        hit.addEventListener('blur', () => hideTooltip(hit));
        root.append(group, hit);

        if (index % labelEvery === 0) {
            const label = svg('text', { class: 'tick', x: center, y: height - 8, 'text-anchor': 'middle' });
            label.textContent = bucketLabel(bucket.start, index !== 0);
            root.append(label);
        }
    });
    container.replaceChildren(root);
}

function columnPath(x, yTop, width, height, radius) {
    const bottom = yTop + height;
    if (radius <= 0) {
        return `M${x},${bottom}V${yTop}H${x + width}V${bottom}Z`;
    }
    return `M${x},${bottom}V${yTop + radius}Q${x},${yTop} ${x + radius},${yTop}`
        + `H${x + width - radius}Q${x + width},${yTop} ${x + width},${yTop + radius}V${bottom}Z`;
}

function showBucketTooltip(bucket, event, hit) {
    hit.classList.add('active');
    const tooltip = document.getElementById('tooltip');
    const rows = CATEGORIES.filter(category => bucket[category.field] > 0).reverse().map(category =>
        el('div', { className: 'tooltip-row' }, [
            badge(category.key),
            document.createTextNode(category.label),
            el('span', { className: 'count', text: formatCount(bucket[category.field]) }),
        ]));
    tooltip.replaceChildren(
        el('div', { className: 'tooltip-title', text: bucketRange(bucket) }),
        el('div', { className: 'tooltip-row' }, [
            document.createTextNode('Runs'),
            el('span', { className: 'count', text: formatCount(bucket.runs) }),
        ]),
        ...rows,
        bucket.runs ? el('div', { className: 'tooltip-row' }, [
            document.createTextNode('Average run'),
            el('span', { className: 'count', text: formatDuration(bucket.averageSeconds) }),
        ]) : null,
    );
    tooltip.hidden = false;
    positionTooltip(event.clientX, event.clientY);
}

function positionTooltip(clientX, clientY) {
    const tooltip = document.getElementById('tooltip');
    const box = tooltip.getBoundingClientRect();
    const left = Math.min(clientX + 14, window.innerWidth - box.width - 8);
    const top = clientY - box.height - 12 < 8 ? clientY + 16 : clientY - box.height - 12;
    tooltip.style.left = `${Math.max(8, left)}px`;
    tooltip.style.top = `${top}px`;
}

function hideTooltip(hit) {
    hit.classList.remove('active');
    document.getElementById('tooltip').hidden = true;
}

function mixBar(tally) {
    const bar = el('div', { className: 'mix', attrs: { 'aria-hidden': 'true' } });
    for (const category of CATEGORIES) {
        const count = tally[category.field];
        if (count > 0) {
            const part = el('span', { className: `seg-${category.key}` });
            part.style.flexGrow = String(count);
            bar.append(part);
        }
    }
    return bar;
}

function mixSummary(tally) {
    return CATEGORIES.filter(category => tally[category.field] > 0)
        .map(category => `${category.label} ${tally[category.field]}`).join(', ');
}

/**
 * Renders a sortable table. Each column: { key, label, numeric, value(row) for sorting, cell(row) -> Node|string }.
 */
function renderTable(containerId, columns, rows, defaultSort, emptyText) {
    const container = document.getElementById(containerId);
    if (!rows.length) {
        container.replaceChildren(el('p', { className: 'empty', text: emptyText }));
        return;
    }
    const sort = state.sorts[containerId] || defaultSort;
    const column = columns.find(candidate => candidate.key === sort.key) || columns[0];
    const sorted = column.value ? [...rows].sort((a, b) => {
        const left = column.value(a);
        const right = column.value(b);
        const order = typeof left === 'string' ? left.localeCompare(right) : (left ?? -Infinity) - (right ?? -Infinity);
        return sort.direction === 'ascending' ? order : -order;
    }) : rows;

    const header = el('tr', {}, columns.map(candidate => {
        const th = el('th', { className: candidate.numeric ? 'num' : '', attrs: { scope: 'col' } });
        if (candidate.value) {
            if (candidate.key === sort.key) th.setAttribute('aria-sort', sort.direction);
            const button = el('button', { text: candidate.label, attrs: { type: 'button' } });
            button.addEventListener('click', () => {
                const direction = candidate.key === sort.key && sort.direction === 'descending' ? 'ascending' : 'descending';
                state.sorts[containerId] = { key: candidate.key, direction };
                renderTable(containerId, columns, rows, defaultSort, emptyText);
            });
            th.append(button);
        } else {
            th.textContent = candidate.label;
        }
        return th;
    }));
    const body = el('tbody', {}, sorted.map(row => el('tr', {}, columns.map(candidate => {
        const content = candidate.cell(row);
        const td = el('td', { className: candidate.className || (candidate.numeric ? 'num' : '') });
        td.append(content instanceof Node ? content : document.createTextNode(content ?? ''));
        return td;
    }))));
    container.replaceChildren(el('table', {}, [el('thead', {}, [header]), body]));
}

function renderTimelineTable() {
    const columns = [
        { key: 'period', label: state.stats.bucketMinutes >= 1440 ? 'Day' : 'Period', cell: bucketRange },
        { key: 'runs', label: 'Runs', numeric: true, cell: row => formatCount(row.runs) },
        ...CATEGORIES.map(category => ({
            key: category.key, label: category.label, numeric: true, cell: row => formatCount(row[category.field]),
        })),
        { key: 'avg', label: 'Average run', numeric: true, cell: row => row.runs ? formatDuration(row.averageSeconds) : '–' },
    ];
    renderTable('timeline-table', columns, [...state.stats.timeline].reverse(), { key: 'period' }, 'No runs recorded in this range yet.');
}

function nameCell(name, tally) {
    return el('div', {}, [
        el('div', { text: name }),
        Object.assign(mixBar(tally), { title: mixSummary(tally) }),
    ]);
}

function renderTasks() {
    const columns = [
        { key: 'task', label: 'Task', value: row => row.taskName, cell: row => nameCell(row.taskName, row) },
        { key: 'runs', label: 'Runs', numeric: true, value: row => row.runs, cell: row => formatCount(row.runs) },
        { key: 'clean', label: 'Clean', numeric: true, value: cleanRate, cell: row => formatRate(cleanRate(row)) },
        { key: 'warned', label: 'Warnings', numeric: true, value: row => row.warned, cell: row => formatCount(row.warned) },
        { key: 'failed', label: 'Failed', numeric: true, value: row => row.failed, cell: row => formatCount(row.failed) },
        { key: 'avg', label: 'Average', numeric: true, value: row => row.averageSeconds, cell: row => formatDuration(row.averageSeconds) },
        { key: 'max', label: 'Longest', numeric: true, value: row => row.maxSeconds, cell: row => formatDuration(row.maxSeconds) },
        { key: 'last', label: 'Last run', value: row => row.lastFinishedAt || '', className: 'time', cell: row => formatWhen(row.lastFinishedAt) },
    ];
    renderTable('tasks-table', columns, state.stats.tasks, { key: 'runs', direction: 'descending' }, 'No task runs in this range.');
}

function renderAccounts() {
    const columns = [
        { key: 'account', label: 'Account', value: row => row.accountName, cell: row => nameCell(row.accountName, row) },
        { key: 'runs', label: 'Runs', numeric: true, value: row => row.runs, cell: row => formatCount(row.runs) },
        { key: 'clean', label: 'Clean', numeric: true, value: cleanRate, cell: row => formatRate(cleanRate(row)) },
        { key: 'failed', label: 'Failed', numeric: true, value: row => row.failed, cell: row => formatCount(row.failed) },
        { key: 'busy', label: 'Busy time', numeric: true, value: row => row.busySeconds, cell: row => formatDuration(row.busySeconds) },
        { key: 'last', label: 'Last run', value: row => row.lastFinishedAt || '', className: 'time', cell: row => formatWhen(row.lastFinishedAt) },
    ];
    renderTable('accounts-table', columns, state.stats.accounts, { key: 'account', direction: 'ascending' }, 'No account runs in this range.');
}

function renderIssues() {
    const columns = [
        { key: 'count', label: 'Times', numeric: true, value: row => row.count, cell: row => formatCount(row.count) },
        { key: 'result', label: 'Result', value: row => CATEGORY_BY_KEY[row.category].label, cell: row => resultLabel(row.category) },
        { key: 'task', label: 'Task', value: row => row.taskName, cell: row => row.taskName },
        { key: 'detail', label: 'Message', className: 'detail', cell: row => row.detail || 'No message recorded' },
        { key: 'last', label: 'Last seen', value: row => row.lastSeenAt, className: 'time', cell: row => formatWhen(row.lastSeenAt) },
    ];
    renderTable('issues-table', columns, state.stats.issues, { key: 'count', direction: 'descending' }, 'No warnings or failures in this range.');
}

function runCategory(run) {
    if (run.outcome === 'COMPLETED') return run.warningCount > 0 ? 'WARNED' : 'CLEAN';
    return run.outcome;
}

function renderRecent() {
    const columns = [
        { key: 'finished', label: 'Finished', className: 'time', cell: row => formatWhen(row.finishedAt) },
        { key: 'account', label: 'Account', cell: row => row.accountName },
        { key: 'task', label: 'Task', cell: row => row.taskName },
        { key: 'result', label: 'Result', cell: row => resultLabel(runCategory(row)) },
        {
            key: 'duration', label: 'Duration', numeric: true,
            cell: row => formatDuration((parseLocal(row.finishedAt) - parseLocal(row.startedAt)) / 1000),
        },
        { key: 'detail', label: 'Message', className: 'detail', cell: row => row.detail || '' },
        { key: 'next', label: 'Next run', className: 'time', cell: row => row.nextRunAt ? formatWhen(row.nextRunAt) : 'Removed' },
    ];
    renderTable('recent-table', columns, state.recent.runs, { key: 'finished' }, 'No runs recorded yet.');
}

function renderNow() {
    const accounts = ((state.status && state.status.accounts) || [])
        .filter(account => account.enabled)
        .filter(account => !state.accountId || String(account.id) === state.accountId);
    const columns = [
        { key: 'account', label: 'Account', cell: row => row.name },
        {
            key: 'doing', label: 'Executing', cell: row => row.executing && row.executing.length
                ? row.executing.map(task => task.taskName).join(', ')
                : (row.queueActive ? 'Waiting' : 'Queue stopped'),
        },
        { key: 'next', label: 'Next task', cell: row => row.nextTask ? row.nextTask.taskName : '–' },
        { key: 'at', label: 'Due', className: 'time', cell: row => row.nextTask && row.nextTask.nextExecutionTime ? formatWhen(row.nextTask.nextExecutionTime) : '–' },
        { key: 'queued', label: 'Queued', numeric: true, cell: row => formatCount(row.queuedCount) },
    ];
    renderTable('now-table', columns, accounts, { key: 'account' }, 'No enabled accounts.');
}

function bindControls() {
    const windowButtons = document.querySelectorAll('#window-filter button');
    const syncWindowButtons = () => windowButtons.forEach(button =>
        button.setAttribute('aria-checked', String(button.dataset.window === state.window)));
    windowButtons.forEach(button => button.addEventListener('click', () => {
        state.window = button.dataset.window;
        syncWindowButtons();
        writeLocation();
        load();
    }));
    syncWindowButtons();

    document.getElementById('account-filter').addEventListener('change', event => {
        state.accountId = event.target.value;
        writeLocation();
        load();
    });
    document.getElementById('refresh').addEventListener('click', load);
    document.getElementById('export').addEventListener('click', () => window.FrostguardExport?.open({
        window: state.window,
        accountId: state.accountId,
        accounts: state.status && state.status.accounts,
    }));

    const toggle = document.getElementById('timeline-table-toggle');
    toggle.addEventListener('click', () => {
        const table = document.getElementById('timeline-table');
        table.hidden = !table.hidden;
        toggle.setAttribute('aria-pressed', String(!table.hidden));
        toggle.textContent = table.hidden ? 'Show table' : 'Hide table';
    });

    let resizeFrame = 0;
    window.addEventListener('resize', () => {
        cancelAnimationFrame(resizeFrame);
        resizeFrame = requestAnimationFrame(() => state.stats && renderTimeline());
    });
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) load();
    });
    state.timer = setInterval(() => {
        if (!document.hidden) load();
    }, REFRESH_MS);
}

readLocation();
bindControls();
load();
