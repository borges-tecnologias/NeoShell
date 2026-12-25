// ============================================================
// CONTROLE DA TELA (visualizador VNC)
//
// O noVNC cuida do protocolo e do desenho. Este arquivo cuida do resto: gestos, zoom,
// teclado do celular e reconexão. Usa funções de app.js (getDevices, haptic, pushPage...).
// Do lado do PC, quem atende é neoshell_screen.py.
// ============================================================

const SCREEN_PREFS_KEY = 'neoshell_screen_v1';
const KEY = {
    Backspace: 0xff08, Tab: 0xff09, Enter: 0xff0d, Esc: 0xff1b, Del: 0xffff, Home: 0xff50, End: 0xff57,
    Left: 0xff51, Up: 0xff52, Right: 0xff53, Down: 0xff54, PgUp: 0xff55, PgDn: 0xff56, F4: 0xffc1, F5: 0xffc2,
    Shift: 0xffe1, Ctrl: 0xffe3, Alt: 0xffe9, Win: 0xffeb, Super: 0xffeb
};
// Atalhos da barra de teclas: [texto, teclas apertadas juntas].
const KEY_ROW = [
    ['Esc', ['Esc']], ['Tab', ['Tab']], ['Ctrl', 'mod'], ['Alt', 'mod'], ['Shift', 'mod'], ['Win', 'mod'],
    ['←', ['Left']], ['↑', ['Up']], ['↓', ['Down']], ['→', ['Right']], ['Del', ['Del']],
    ['Copiar', ['Ctrl', 'c']], ['Colar', ['Ctrl', 'v']], ['Desfazer', ['Ctrl', 'z']],
    ['Alt+Tab', ['Alt', 'Tab']], ['Fechar janela', ['Alt', 'F4']], ['Área de trabalho', ['Win', 'd']],
    ['Tarefas', ['Ctrl', 'Shift', 'Esc']], ['F5', ['F5']], ['Home', ['Home']], ['End', ['End']],
    ['Pg↑', ['PgUp']], ['Pg↓', ['PgDn']]
];
// No Linux: texto da tecla do Windows -> tecla que entra no lugar.
const LINUX_KEYS = { 'Win': ['Super', 'mod'], 'Tarefas': ['Atividades', ['Super']] };
let keyRow = KEY_ROW;

const scr = {
    open: false, rfb: null, socket: null, device: null, monitors: [], retries: 0, retryTimer: null, attempt: 0,
    w: 0, h: 0,                             // tamanho da imagem recebida
    scale: 1, lastFit: 0, x: 0, y: 0,                   // zoom e posição da imagem no visor
    cx: 0, cy: 0,                           // ponteiro, em pixels da imagem
    mask: 0, mods: new Set(), wakeLock: null
};

function screenPrefs() {
    let p = {};
    try { p = JSON.parse(localStorage.getItem(SCREEN_PREFS_KEY) || '{}'); } catch {}
    return { touch: 'pad', mode: 'balanced', monitor: 0, viewOnly: false, helped: false,
        autoHide: false, format: 'auto', details: false, handle: { edge: 'bottom', at: .5 }, ...p };
}

function setScreenPref(name, value) {
    localStorage.setItem(SCREEN_PREFS_KEY, JSON.stringify({ ...screenPrefs(), [name]: value }));
}

const el = id => document.getElementById(id);

/* ---------- abrir, conectar, fechar ---------- */

function openScreen() {
    scr.device = currentDevice();
    if (!scr.device) return;
    scr.open = true;
    scr.retries = 0;
    renderScreenKeys();
    pushPage('screenPage');
    renderScreenDetails();
    try { window.Capacitor?.Plugins?.SystemBars?.hide?.({})?.catch?.(() => {}); } catch {}
    connectScreen();
}

function closeScreen() {
    if (!scr.open) return;
    scr.open = false;
    clearTimeout(scr.retryTimer);
    closeScreenMenu();
    hideScreenKeyboard();
    dropScreenConnection();
    renderScreenDetails();
    popPage('screenPage');
    try { window.Capacitor?.Plugins?.SystemBars?.show?.({})?.catch?.(() => {}); } catch {}
}

function dropScreenConnection() {
    scr.attempt++;                          // respostas de tentativas antigas passam a ser ignoradas
    releaseScreenMods();
    stopVideo();
    const rfb = scr.rfb;
    scr.rfb = null;
    scr.w = scr.h = 0;
    try { rfb?.disconnect(); } catch {}
    try { scr.socket?.close(); } catch {}
    scr.socket = null;
    el('screenView').replaceChildren();
    el('screenPointer').toggleAttribute('hidden', true);
    scr.wakeLock?.release?.().catch(() => {});
    scr.wakeLock = null;
}

function screenStatus(text, retry = false) {
    scr.busy = !!text;
    if (text) showScreenBar(); else if (screenPrefs().autoHide) hideScreenBar();
    el('screenStatus').hidden = !text;
    el('screenStatusText').textContent = text || '';
    el('screenRetry').hidden = !retry;
    el('screenSpinner').hidden = !text || retry;
}

async function connectScreen() {
    clearTimeout(scr.retryTimer);
    dropScreenConnection();
    const attempt = scr.attempt;
    const d = scr.device;
    const base = `${d.ip}:${d.port}/api/screen`;
    const key = encodeURIComponent(d.key);
    const stale = () => attempt !== scr.attempt || !scr.open;
    screenStatus('Conectando à tela…');

    let info;
    try {
        const res = await fetch(`http://${base}/info?key=${key}`, { signal: AbortSignal.timeout(8000) });
        if (stale()) return;
        if (res.status === 404) return screenStatus('Atualize o NeoShell no PC para controlar a tela.', true);
        if (res.status === 401) return screenStatus('A chave deste PC mudou. Leia o QR Code de novo.', true);
        info = await res.json();
    } catch {
        if (!stale()) retryScreen();
        return;
    }
    if (stale()) return;
    if (!info.enabled) return screenStatus('O controle de tela está desativado neste PC. Ative em Configurações, no NeoShell do PC.', true);
    scr.monitors = info.monitors;

    let novnc;
    try { novnc = await import('./vendor/novnc.js'); }
    catch { return screenStatus('Este celular precisa de uma versão mais nova do Android System WebView.', true); }
    if (stale()) return;
    scr.keysyms = novnc.keysyms;

    const p = screenPrefs();
    const monitor = p.monitor < scr.monitors.length ? p.monitor : 0;
    const link = Math.random().toString(36).slice(2);       // une o vídeo a esta sessão da tela
    const socket = new WebSocket(`ws://${base}/ws?key=${key}&mode=${p.mode}&monitor=${monitor}&view=${p.viewOnly ? 1 : 0}&id=${link}`);
    scr.socket = socket;
    socket.addEventListener('message', countJpeg);
    socket.addEventListener('close', e => {
        if (stale()) return;
        if (e.code === 4001) { dropScreenConnection(); screenStatus('O controle de tela foi encerrado no PC.', true); }
        else if (e.code === 4002) { dropScreenConnection(); screenStatus('Outros celulares já estão usando a tela deste PC.', true); }
        else if (e.code === 4003) { dropScreenConnection(); screenStatus('A tela foi aberta em outra janela deste aparelho.', true); }
        else retryScreen();
    });
    const rfb = new novnc.RFB(el('screenView'), socket, { shared: true });
    rfb.background = 'transparent';
    scr.rfb = rfb;
    rfb.addEventListener('connect', () => {
        if (stale()) return;
        scr.retries = 0;
        watchScreenSize(attempt);
        screenStatus('');
        startVideo(d, info.video, `ws://${base}/video?key=${key}&id=${link}`);
        if (!isTouchDevice()) rfb.focus({ preventScroll: true });
        if (!screenPrefs().helped) { setScreenPref('helped', true); openScreenMenu(); }
    });
    navigator.wakeLock?.request('screen').then(lock => {
        if (stale()) lock.release(); else scr.wakeLock = lock;
    }).catch(() => {});
}

function retryScreen() {
    dropScreenConnection();
    if (++scr.retries > 4) return screenStatus('Não foi possível conectar à tela. Confira o Wi-Fi e se o NeoShell está aberto no PC.', true);
    screenStatus('Reconectando…');
    scr.retryTimer = setTimeout(connectScreen, 700 * scr.retries);
}

function restartScreen() {
    if (!scr.open) return;
    scr.retries = 0;
    connectScreen();
}

const isTouchDevice = () => window.matchMedia('(pointer: coarse)').matches;

// O noVNC ajusta o canvas ao tamanho da imagem do PC; acompanhamos esse tamanho.
function watchScreenSize(attempt) {
    const canvas = el('screenView').querySelector('canvas');
    const update = () => {
        if (attempt !== scr.attempt || !canvas.width || (canvas.width === scr.w && canvas.height === scr.h)) return;
        const first = !scr.w;
        scr.w = canvas.width;
        scr.h = canvas.height;
        el('screenView').style.width = scr.w + 'px';
        el('screenView').style.height = scr.h + 'px';
        if (first) { scr.cx = scr.w / 2; scr.cy = scr.h / 2; }
        fitScreen();
    };
    new MutationObserver(update).observe(canvas, { attributes: true, attributeFilter: ['width', 'height'] });
    update();
}

/* ---------- barra de botões ----------
   Com a ocultação ligada, a barra vira um tracinho em uma das bordas. Ele fica visível de propósito:
   uma área invisível roubaria toques da barra de tarefas do Windows sem a pessoa entender por quê. */

let barTimer = null;

function showScreenBar() {
    clearTimeout(barTimer);
    el('screenBar').hidden = false;
    el('screenHandle').hidden = true;
    const auto = screenPrefs().autoHide;
    el('screenHideBtn').setAttribute('aria-label', auto ? 'Manter a barra visível' : 'Ocultar a barra');
    el('screenHideBtn').firstElementChild.className = `ph-light ${auto ? 'ph-push-pin' : 'ph-caret-double-down'}`;
    if (auto && !scr.busy) barTimer = setTimeout(hideScreenBar, 4000);
}

function hideScreenBar() {
    clearTimeout(barTimer);
    if (scr.busy) return;                   // sem imagem, os botões de sair e tentar de novo são necessários
    el('screenBar').hidden = true;
    el('screenHandle').hidden = false;
    placeScreenHandle();
}

function toggleScreenAutoHide() {
    const auto = !screenPrefs().autoHide;
    setScreenPref('autoHide', auto);
    haptic(10);
    if (auto) hideScreenBar(); else { showScreenBar(); showToast('A barra vai ficar sempre visível'); }
}

function placeScreenHandle(pos = screenPrefs().handle) {
    const h = el('screenHandle');
    h.dataset.edge = pos.edge;
    h.style.setProperty('--at', pos.at);
    el('screenPage').style.setProperty('--keys', (el('screenKeys').hidden ? 0 : el('screenKeys').offsetHeight) + 'px');
}

// Tocar mostra a barra; arrastar leva o tracinho para a borda mais próxima do dedo.
function setupScreenHandle() {
    const h = el('screenHandle');
    let start = null, pos = null;
    h.addEventListener('pointerdown', e => {
        e.preventDefault();
        h.setPointerCapture(e.pointerId);
        start = { x: e.clientX, y: e.clientY };
        pos = null;
    });
    h.addEventListener('pointermove', e => {
        if (!start || (!pos && Math.hypot(e.clientX - start.x, e.clientY - start.y) < 10)) return;
        const w = window.innerWidth, ht = window.innerHeight;
        const gaps = { left: e.clientX, right: w - e.clientX, top: e.clientY, bottom: ht - e.clientY };
        const edge = Object.keys(gaps).reduce((a, b) => gaps[b] < gaps[a] ? b : a);
        const at = edge === 'left' || edge === 'right' ? e.clientY / ht : e.clientX / w;
        pos = { edge, at: Math.max(.08, Math.min(.92, at)) };
        placeScreenHandle(pos);
    });
    h.addEventListener('pointerup', () => { if (start && pos) setScreenPref('handle', pos); start = null; });
    h.addEventListener('pointercancel', () => { start = null; placeScreenHandle(); });
    h.addEventListener('click', () => { if (pos) { pos = null; return; } haptic(8); showScreenBar(); });
    // Usar um botão da barra reinicia a contagem para ela sumir.
    el('screenBar').addEventListener('click', () => { if (!el('screenBar').hidden) showScreenBar(); });
}

/* ---------- zoom e posição ---------- */

// Área livre do visor: a barra e o teclado do celular cobrem a parte de baixo.
function screenArea() {
    const stage = el('screenStage').getBoundingClientRect();
    const vv = window.visualViewport;
    const covered = vv ? Math.max(0, window.innerHeight - vv.height - vv.offsetTop) : 0;
    const keys = el('screenKeys').hidden ? 0 : el('screenKeys').offsetHeight;
    return { w: stage.width, h: Math.max(80, stage.height - covered - keys), covered };
}

const fitScale = a => Math.min(a.w / scr.w, a.h / scr.h);

function fitScreen() {
    if (!scr.w) return;
    scr.scale = fitScale(screenArea());
    placeScreen();
}

function placeScreen() {
    if (!scr.w) return;
    const a = screenArea();
    scr.scale = Math.max(fitScale(a), Math.min(Math.max(3, fitScale(a) * 2), scr.scale));
    const w = scr.w * scr.scale, h = scr.h * scr.scale;
    scr.lastFit = fitScale(a);
    scr.x = w <= a.w ? (a.w - w) / 2 : Math.min(0, Math.max(a.w - w, scr.x));
    scr.y = h <= a.h ? (a.h - h) / 2 : Math.min(0, Math.max(a.h - h, scr.y));
    el('screenView').style.transform = `translate(${scr.x}px, ${scr.y}px) scale(${scr.scale})`;
    placeScreenPointer();
}

function placeScreenPointer() {
    const ptr = el('screenPointer');
    // É um SVG, e SVG não tem a propriedade .hidden: tem que ser o atributo.
    ptr.toggleAttribute('hidden', !scr.w || !isTouchDevice() || screenPrefs().touch !== 'pad' || screenPrefs().viewOnly);
    ptr.style.transform = `translate(${scr.x + scr.cx * scr.scale}px, ${scr.y + scr.cy * scr.scale}px)`;
}

function zoomScreen(factor, px, py) {
    const before = scr.scale;
    const a = screenArea();
    scr.scale = Math.max(fitScale(a), Math.min(Math.max(3, fitScale(a) * 2), before * factor));
    const f = scr.scale / before;
    scr.x = px - (px - scr.x) * f;
    scr.y = py - (py - scr.y) * f;
    placeScreen();
}

// No modo touchpad a imagem acompanha o ponteiro quando ele chega perto da borda.
function followPointer() {
    const a = screenArea(), margin = Math.min(70, a.w / 5, a.h / 5);
    const px = scr.x + scr.cx * scr.scale, py = scr.y + scr.cy * scr.scale;
    if (px < margin) scr.x += margin - px;
    if (px > a.w - margin) scr.x -= px - (a.w - margin);
    if (py < margin) scr.y += margin - py;
    if (py > a.h - margin) scr.y -= py - (a.h - margin);
    placeScreen();
}

/* ---------- mouse ---------- */

function sendPointer(mask = scr.mask) {
    scr.mask = mask;
    const rfb = scr.rfb;
    if (!rfb || !scr.w || screenPrefs().viewOnly) return;
    // API interna do noVNC (versão fixada em gerar-novnc.mjs): ele não oferece envio direto de ponteiro.
    rfb.constructor.messages.pointerEvent(rfb._sock, Math.round(scr.cx), Math.round(scr.cy), mask);
}

function setPointer(x, y) {
    scr.cx = Math.max(0, Math.min(scr.w - 1, x));
    scr.cy = Math.max(0, Math.min(scr.h - 1, y));
}

function clickScreen(button) {
    sendPointer(button);
    sendPointer(0);
}

const toImage = (px, py) => [(px - scr.x) / scr.scale, (py - scr.y) / scr.scale];

/* ---------- gestos ----------
   Um dedo: move o ponteiro (touchpad) ou a imagem (toque direto). Toque: clique.
   Segurar e soltar: botão direito. Segurar e arrastar: arrasta com o botão esquerdo.
   Dois dedos: toque = botão direito; deslizar = rolar; pinça = zoom.                    */

const touches = new Map();
let gesture = null;
let lastTap = { t: 0, x: 0, y: 0, cx: 0, cy: 0 };

function setupScreenGestures() {
    const stage = el('screenTouch');
    const at = e => { const r = stage.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };

    stage.addEventListener('contextmenu', e => e.preventDefault());

    stage.addEventListener('pointerdown', e => {
        e.preventDefault();
        if (!scr.w) return;
        if (screenPrefs().autoHide && !el('screenBar').hidden) hideScreenBar();
        try { stage.setPointerCapture(e.pointerId); } catch {}
        const p = at(e);
        if (e.pointerType === 'mouse') return mouseEvent(e, p);
        touches.set(e.pointerId, p);
        if (touches.size === 1) startOneFinger(p);
        else if (touches.size === 2) startTwoFingers();
        else { cancelHold(); if (gesture) gesture.kind = 'ignore'; }
    });

    stage.addEventListener('pointermove', e => {
        if (!scr.w) return;
        const p = at(e);
        if (e.pointerType === 'mouse') return mouseEvent(e, p);
        const prev = touches.get(e.pointerId);
        if (!prev || !gesture) return;
        touches.set(e.pointerId, p);
        if (gesture.fingers === 1) moveOneFinger(p, p.x - prev.x, p.y - prev.y, e.timeStamp);
        else if (touches.size === 2) moveTwoFingers();
    });

    const end = e => {
        if (e.pointerType === 'mouse') return scr.w && mouseEvent(e, at(e));
        if (!touches.delete(e.pointerId) || !gesture) return;
        if (touches.size === 0) { finishGesture(e.type === 'pointercancel'); gesture = null; }
    };
    stage.addEventListener('pointerup', end);
    stage.addEventListener('pointercancel', end);

    let wheel = 0;
    stage.addEventListener('wheel', e => {
        e.preventDefault();
        if (e.ctrlKey) { const p = at(e); return zoomScreen(Math.exp(-e.deltaY / 300), p.x, p.y); }
        wheel += e.deltaMode ? e.deltaY * 40 : e.deltaY;
        while (Math.abs(wheel) >= 60) { clickScreen(wheel > 0 ? 16 : 8); wheel -= Math.sign(wheel) * 60; }
    }, { passive: false });
}

// Mouse de verdade (painel aberto em outro computador, ou mouse ligado ao celular).
function mouseEvent(e, p) {
    if (e.type === 'pointerdown' && !isTouchDevice()) scr.rfb?.focus({ preventScroll: true });
    setPointer(...toImage(p.x, p.y));
    sendPointer((e.buttons & 1) | (e.buttons & 4 ? 2 : 0) | (e.buttons & 2 ? 4 : 0));
}

function cancelHold() { clearTimeout(gesture?.hold); }

function startOneFinger(p) {
    gesture = { fingers: 1, kind: 'wait', start: p, t: performance.now(), held: false, moveT: 0 };
    const g = gesture;
    g.hold = setTimeout(() => {
        if (g !== gesture || g.kind !== 'wait') return;
        g.held = true;
        haptic(18);
        if (screenPrefs().touch === 'direct') { setPointer(...toImage(p.x, p.y)); sendPointer(0); }
    }, 420);
}

function moveOneFinger(p, dx, dy, time) {
    const g = gesture;
    const pad = screenPrefs().touch === 'pad';
    if (g.kind === 'wait') {
        if (Math.hypot(p.x - g.start.x, p.y - g.start.y) < (g.held ? 5 : 9)) return;
        clearTimeout(g.hold);
        g.kind = g.held ? 'drag' : pad ? 'move' : 'pan';
        if (g.kind === 'drag') sendPointer(1);
        dx = p.x - g.start.x;
        dy = p.y - g.start.y;
    }
    if (g.kind === 'pan') {
        scr.x += dx;
        scr.y += dy;
        placeScreen();
    } else if (g.kind === 'move' || g.kind === 'drag') {
        if (pad) {
            // Movimento rápido anda mais; devagar, é preciso.
            const speed = Math.hypot(dx, dy) / Math.max(4, time - (g.moveT || time - 16));
            g.moveT = time;
            const gain = (.9 + Math.min(1.6, speed)) / Math.min(scr.scale, 1.5);
            setPointer(scr.cx + dx * gain, scr.cy + dy * gain);
            followPointer();
        } else setPointer(...toImage(p.x, p.y));
        queuePointer();
    }
}

// No máximo um movimento por quadro, para não encher a rede.
let pointerQueued = false;
function queuePointer() {
    if (pointerQueued) return;
    pointerQueued = true;
    requestAnimationFrame(() => { if (pointerQueued) { pointerQueued = false; sendPointer(); } });
}
function flushPointer() { if (pointerQueued) { pointerQueued = false; sendPointer(); } }

function twoFingers() {
    const [a, b] = [...touches.values()];
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.max(20, Math.hypot(a.x - b.x, a.y - b.y)) };
}

function startTwoFingers() {
    cancelHold();
    if (gesture?.kind === 'drag') { flushPointer(); sendPointer(0); }
    const late = gesture && gesture.kind !== 'wait';
    gesture = { fingers: 2, kind: late ? 'late' : 'wait', first: twoFingers(), last: twoFingers(), t: performance.now(), wheel: 0 };
}

function moveTwoFingers() {
    const g = gesture, now = twoFingers();
    if (g.kind === 'wait' || g.kind === 'late') {
        const pinch = Math.abs(now.d - g.first.d), slide = Math.hypot(now.x - g.first.x, now.y - g.first.y);
        if (pinch < 16 && slide < 14) return;
        g.kind = pinch > slide ? 'zoom' : 'scroll';
        g.last = now;
        // A rolagem acontece onde estão os dedos, no toque direto.
        if (g.kind === 'scroll' && screenPrefs().touch === 'direct') setPointer(...toImage(now.x, now.y));
    }
    if (g.kind === 'zoom') {
        scr.x += now.x - g.last.x;
        scr.y += now.y - g.last.y;
        zoomScreen(now.d / g.last.d, now.x, now.y);
    } else if (g.kind === 'scroll') {
        g.wheel += now.y - g.last.y;
        while (Math.abs(g.wheel) >= 22) { clickScreen(g.wheel > 0 ? 8 : 16); g.wheel -= Math.sign(g.wheel) * 22; }
    }
    g.last = now;
}

function finishGesture(cancelled) {
    const g = gesture;
    cancelHold();
    flushPointer();
    if (g.kind === 'drag') return sendPointer(0);
    if (cancelled || g.kind !== 'wait') return;
    if (g.fingers === 2) {
        if (performance.now() - g.t < 400) {
            if (screenPrefs().touch === 'direct') setPointer(...toImage(g.first.x, g.first.y));
            haptic(12);
            clickScreen(4);
        }
        return;
    }
    const direct = screenPrefs().touch === 'direct';
    if (g.held) return clickScreen(4);
    if (direct) {
        setPointer(...toImage(g.start.x, g.start.y));
        // Dois toques quase no mesmo lugar valem como clique duplo no mesmo ponto.
        const now = performance.now();
        if (now - lastTap.t < 450 && Math.hypot(g.start.x - lastTap.x, g.start.y - lastTap.y) < 28) setPointer(lastTap.cx, lastTap.cy);
        lastTap = { t: now, x: g.start.x, y: g.start.y, cx: scr.cx, cy: scr.cy };
    }
    clickScreen(1);
}

/* ---------- teclado ---------- */

function pressKeys(names) {
    const codes = names.map(n => KEY[n] || n.charCodeAt(0));
    codes.forEach(c => scr.rfb?.sendKey(c, null, true));
    codes.reverse().forEach(c => scr.rfb?.sendKey(c, null, false));
    releaseScreenMods();
}

function typeScreenText(text) {
    if (screenPrefs().viewOnly) return;
    if (scr.mods.has('Shift')) text = text.toUpperCase();
    for (const ch of text) {
        const code = ch === '\n' ? KEY.Enter : ch === '\t' ? KEY.Tab : scr.keysyms.lookup(ch.codePointAt(0));
        scr.rfb?.sendKey(code, null, true);
        scr.rfb?.sendKey(code, null, false);
    }
    releaseScreenMods();
}

function toggleScreenMod(name) {
    if (screenPrefs().viewOnly) return;
    const on = !scr.mods.has(name);
    if (on) scr.mods.add(name); else scr.mods.delete(name);
    scr.rfb?.sendKey(KEY[name], null, on);
    renderScreenMods();
}

function releaseScreenMods() {
    if (!scr.mods.size) return;
    scr.mods.forEach(m => scr.rfb?.sendKey(KEY[m], null, false));
    scr.mods.clear();
    renderScreenMods();
}

function renderScreenMods() {
    document.querySelectorAll('#screenKeys [data-mod]').forEach(b => {
        b.classList.toggle('active', scr.mods.has(b.dataset.mod));
        b.setAttribute('aria-pressed', scr.mods.has(b.dataset.mod));
    });
}

// O teclado do Android não manda teclas, e sim mudanças no texto. O campo escondido guarda um
// recheio; comparando antes e depois sabemos o que foi digitado, corrigido ou apagado.
const KEY_FILL = '_'.repeat(40);
let typedBefore = KEY_FILL;

function resetScreenInput() {
    el('screenInput').value = typedBefore = KEY_FILL;
    el('screenInput').setSelectionRange(KEY_FILL.length, KEY_FILL.length);
}

function renderScreenKeys() {
    keyRow = scr.device.system === 'linux' ? KEY_ROW.map(k => LINUX_KEYS[k[0]] || k) : KEY_ROW;
    el('screenKeys').innerHTML = keyRow.map(([text, keys], i) =>
        `<button ${keys === 'mod' ? `data-mod="${text}" aria-pressed="false"` : ''} data-key="${i}">${text}</button>`).join('');
}

function setupScreenKeyboard() {
    el('screenKeys').addEventListener('pointerdown', e => e.preventDefault());      // não fecha o teclado
    el('screenKeys').addEventListener('click', e => {
        const b = e.target.closest('button');
        if (!b) return;
        haptic(8);
        if (b.dataset.mod) toggleScreenMod(b.dataset.mod);
        else if (!screenPrefs().viewOnly) pressKeys(keyRow[b.dataset.key][1]);
    });

    const input = el('screenInput');
    input.addEventListener('input', e => {
        const now = input.value;
        let same = 0;
        while (same < typedBefore.length && same < now.length && typedBefore[same] === now[same]) same++;
        // Não corta um emoji ao meio.
        if (same && /[\ud800-\udbff]/.test(now[same - 1])) same--;
        const removed = [...typedBefore.slice(same)].length;
        const mods = scr.mods.size;
        for (let i = 0; i < removed; i++) pressKeys(['Backspace']);
        typeScreenText(now.slice(same));
        typedBefore = now;
        if (!e.isComposing && (now.length > 120 || now.length < 20 || mods)) resetScreenInput();
    });
    input.addEventListener('compositionend', () => { if (input.value.length > 120) setTimeout(resetScreenInput); });
    input.addEventListener('keydown', e => {
        e.stopPropagation();
        const name = { Escape: 'Esc', Tab: 'Tab', ArrowLeft: 'Left', ArrowRight: 'Right', ArrowUp: 'Up', ArrowDown: 'Down', Delete: 'Del', Home: 'Home', End: 'End', PageUp: 'PgUp', PageDown: 'PgDn' }[e.key];
        if (name) { e.preventDefault(); pressKeys([name]); }
    });
    input.addEventListener('blur', () => { if (isTouchDevice()) hideScreenKeyboard(); });
    window.visualViewport?.addEventListener('resize', onScreenViewport);
    window.visualViewport?.addEventListener('scroll', onScreenViewport);
    window.addEventListener('resize', onScreenViewport);
}

let lastArea = '';
function onScreenViewport() {
    if (!scr.open) return;
    const a = screenArea();
    el('screenPage').style.setProperty('--kb', a.covered + 'px');
    const id = `${Math.round(a.w)}x${Math.round(a.h)}`;
    if (id === lastArea) return;
    lastArea = id;
    if (!scr.w) return;
    // Virou o celular com a tela inteira visível: continua inteira. Com teclado ou zoom: segue o ponteiro.
    if (el('screenKeys').hidden && scr.scale <= scr.lastFit * 1.01) fitScreen(); else followPointer();
}

function toggleScreenKeyboard() {
    if (!el('screenKeys').hidden) return hideScreenKeyboard();
    if (screenPrefs().viewOnly) return showToast('O modo “só ver” está ligado', 'error');
    el('screenKeys').hidden = false;
    el('screenKbBtn').classList.add('active');
    resetScreenInput();
    el('screenInput').focus({ preventScroll: true });
    placeScreenHandle();
    onScreenViewport();
}

function hideScreenKeyboard() {
    if (el('screenKeys').hidden) return;
    el('screenKeys').hidden = true;
    el('screenKbBtn').classList.remove('active');
    placeScreenHandle();
    releaseScreenMods();
    el('screenInput').blur();
    if (scr.w) placeScreen();
}

/* ---------- menu ---------- */

function openScreenMenu() {
    hideScreenKeyboard();
    renderScreenMenu();
    el('screenMenuOverlay').classList.add('open');
}

function closeScreenMenu() { el('screenMenuOverlay').classList.remove('open'); }

function renderScreenMenu() {
    const p = screenPrefs();
    const seg = (name, options, current) => `<div class="segmented" role="group">${options.map(([v, t]) =>
        `<button class="${String(v) === String(current) ? 'active' : ''}" onclick="chooseScreen('${name}','${v}')">${t}</button>`).join('')}</div>`;
    const many = scr.monitors.length > 1;
    const help = p.touch === 'pad'
        ? [['Deslizar um dedo', 'move o ponteiro'], ['Tocar', 'clica'], ['Segurar e arrastar', 'arrasta ou seleciona']]
        : [['Tocar', 'clica nesse ponto'], ['Deslizar um dedo', 'move a imagem, com zoom'], ['Segurar e arrastar', 'arrasta ou seleciona']];
    help.push(['Tocar com dois dedos, ou segurar', 'botão direito'], ['Deslizar dois dedos', 'rola a página'], ['Pinça', 'zoom']);
    el('screenMenuBody').innerHTML = `
        <div class="pm-section">Jeito de tocar</div>
        ${seg('touch', [['pad', 'Touchpad'], ['direct', 'Toque direto']], p.touch)}
        <dl class="gesture-help">${help.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join('')}</dl>
        <div class="pm-section">Imagem</div>
        ${seg('mode', [['fast', 'Rápida'], ['balanced', 'Equilibrada'], ['sharp', 'Nítida']], p.mode)}
        ${many ? `<div class="pm-section">Monitor</div>${seg('monitor', scr.monitors.map((m, i) => [i, `${i + 1} · ${m.width}×${m.height}`]), p.monitor < scr.monitors.length ? p.monitor : 0)}` : ''}
        <div class="setting"><span>Só ver, sem controlar</span><label class="switch"><input type="checkbox" ${p.viewOnly ? 'checked' : ''} onchange="chooseScreen('viewOnly', this.checked)"><i></i></label></div>
        <div class="setting"><span>Detalhes da conexão</span><label class="switch"><input type="checkbox" ${p.details ? 'checked' : ''} onchange="chooseScreen('details', this.checked)"><i></i></label></div>`;
}

function chooseScreen(name, value) {
    haptic(8);
    setScreenPref(name, name === 'monitor' ? parseInt(value) : value);
    renderScreenMenu();
    if (name === 'touch') placeScreenPointer();
    else if (name === 'details') renderScreenDetails();
    else restartScreen();
}

/* ---------- início ---------- */

window.addEventListener('DOMContentLoaded', () => {
    setupScreenGestures();
    setupScreenKeyboard();
    setupScreenHandle();
});
// Fora da tela do celular não há por que continuar recebendo a imagem do PC.
document.addEventListener('visibilitychange', () => {
    if (!scr.open) return;
    if (document.hidden) { clearTimeout(scr.retryTimer); dropScreenConnection(); } else restartScreen();
});
