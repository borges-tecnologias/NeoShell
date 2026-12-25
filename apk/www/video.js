// ============================================================
// VÍDEO DA TELA (H.265 ou H.264, pelo decodificador do celular)
//
// O JPEG do noVNC aparece primeiro. O vídeo é testado por trás dele e só assume depois de mostrar
// um quadro de verdade. Nunca espere o decodificador sem limite de tempo: há celulares em que ele
// diz que funciona e não responde. O que vale é o primeiro quadro, não a resposta de uma consulta.
// Do lado do PC, quem atende é neoshell_video.py.
// ============================================================

const VIDEO_MEMORY_KEY = 'neoshell_video_v1';
const VIDEO_NAMES = { h265: 'H.265', h264: 'H.264' };     // em ordem de tentativa
const VIDEO_WAIT = 2000;                        // ms até desistir de um decodificador calado

const video = { ws: null, decoder: null, canvas: null, on: false, timers: [], stats: null };

// O decodificador só existe em página segura: no app sim, em http://IP não.
const videoSupported = () => window.isSecureContext && typeof window.VideoDecoder === 'function';

/* ---------- memória do que falhou em cada PC ---------- */

function videoFailures() {
    try { return JSON.parse(localStorage.getItem(VIDEO_MEMORY_KEY) || '{}'); } catch { return {}; }
}

const videoDeviceKey = d => `${d.ip}:${d.port}`;

function rememberVideoFailure(device, format) {
    const all = videoFailures(), key = videoDeviceKey(device);
    all[key] = [...new Set([...(all[key] || []), format])];
    localStorage.setItem(VIDEO_MEMORY_KEY, JSON.stringify(all));
}

function retestVideo() {
    localStorage.removeItem(VIDEO_MEMORY_KEY);
    renderVideoSettings();
    showToast('O vídeo será testado de novo ao abrir a tela', 'success');
}

/* ---------- opção em Configurações ---------- */

function renderVideoSettings() {
    const select = el('videoFormat'), can = videoSupported();
    select.innerHTML = [['auto', 'Automático'], ...Object.entries(VIDEO_NAMES)].map(([v, t]) => `<option value="${v}">${t}</option>`).join('');
    select.value = can ? screenPrefs().format : 'auto';
    select.disabled = !can;
    el('videoNote').textContent = can
        ? 'O Automático escolhe o melhor formato que funcionar neste celular. Se nenhum funcionar, a tela continua em JPEG.'
        : 'Aberta pelo navegador, a tela usa sempre JPEG. Para usar vídeo, abra pelo app.';
    el('videoRetest').hidden = !can || !Object.keys(videoFailures()).length;
}

function onVideoFormatChange() {
    setScreenPref('format', el('videoFormat').value);
    localStorage.removeItem(VIDEO_MEMORY_KEY);      // escolher de novo é pedir um novo teste
    renderVideoSettings();
}

/* ---------- abrir e fechar ---------- */

// offered: formatos que o PC oferece. url: endereço do WebSocket, sem o formato.
function startVideo(device, offered, url) {
    stopVideo();
    if (!videoSupported() || !offered?.length) return;
    const failed = videoFailures()[videoDeviceKey(device)] || [];
    const auto = Object.keys(VIDEO_NAMES).filter(f => offered.includes(f) && !failed.includes(f));
    const chosen = screenPrefs().format;
    if (chosen === 'auto') return tryVideo(device, auto, url);
    tryVideo(device, [chosen], url, () => {
        setScreenPref('format', 'auto');
        showToast(`${VIDEO_NAMES[chosen] || 'O formato'} não funcionou. Voltei para Automático.`, 'error');
        tryVideo(device, auto.filter(f => f !== chosen), url);
    });
}

function stopVideo() {
    const { ws, decoder, canvas, timers } = video;
    Object.assign(video, { ws: null, decoder: null, canvas: null, on: false, timers: [], stats: null });
    timers.forEach(clearInterval);
    try { ws?.close(); } catch {}
    try { decoder?.close(); } catch {}
    return canvas;
}

function tryVideo(device, formats, url, onFail) {
    const [format, ...rest] = formats;
    if (!format) return onFail?.();
    const ws = new WebSocket(`${url}&format=${format}`);
    const canvas = document.createElement('canvas'), draw = canvas.getContext('2d', { alpha: false });
    canvas.className = 'screen-video';
    ws.binaryType = 'arraybuffer';
    let decoder = null, received = 0, got = 0, shown = 0, pending = 0, firstAt = 0, lastOut = 0;
    let sharp = false, patches = Promise.resolve();     // o PC manda blocos nítidos com a tela parada
    let depth = 3;                              // quadros que podem ficar dentro do decodificador
    const alive = () => video.ws === ws;

    // remember: o celular ou o PC não dá conta deste formato, e não vale tentar a cada abertura.
    const fail = remember => {
        if (!alive()) return;
        const worked = video.on;
        const old = stopVideo();
        setTimeout(() => old.remove(), 400);        // o último quadro cobre a troca até o JPEG chegar
        if (remember && !worked) rememberVideoFailure(device, format);
        tryVideo(device, rest, url, onFail);
    };

    const report = () => {
        if (!alive() || ws.readyState !== 1) return;
        const msg = new DataView(new ArrayBuffer(9));
        msg.setUint8(0, 1);
        msg.setUint32(1, got);
        msg.setUint32(5, shown);
        ws.send(msg);
    };

    const onFrame = frame => {
        try {
            if (!alive()) return;
            shown = frame.timestamp / 1000;
            pending = 0;
            lastOut = performance.now();
            if (canvas.width !== frame.displayWidth || canvas.height !== frame.displayHeight) {
                canvas.width = frame.displayWidth;
                canvas.height = frame.displayHeight;
            }
            draw.drawImage(frame, 0, 0);
            if (got !== received && decoder.decodeQueueSize <= 2 && received - shown <= depth) got = received;
            video.stats.frames++;
            if (!video.on) {
                video.on = true;
                el('screenView').append(canvas);
                ws.send(new Uint8Array([2]));       // daqui em diante o PC não manda mais JPEG
            }
        } catch { return fail(true); } finally { frame.close(); }
        report();
    };

    const configure = codec => {
        try { decoder?.close(); } catch {}
        const mine = decoder = video.decoder = new VideoDecoder({ output: onFrame, error: () => { if (decoder === mine) fail(true); } });
        decoder.ondequeue = accept;
        decoder.configure({ codec, optimizeForLatency: true });
        firstAt = pending = 0;
    };

    // Só libera o próximo quadro quando o decodificador está em dia: o atraso não acumula.
    // Há decodificador que segura quadros por dentro sem contar na fila, por isso o limite de "depth".
    function accept() {
        if (got === received || decoder.decodeQueueSize > 2 || received - shown > depth) return;
        got = received;
        report();
    }

    // Em fila, para um bloco antigo não cobrir um novo. Se já chegou outro quadro de vídeo, o bloco não vale mais.
    // O PC espera a confirmação com limite de tempo: se o desenho travar, ele volta ao vídeo.
    const onPatch = (x, y, jpeg) => {
        const at = received;
        patches = patches.then(async () => {
            if (!alive()) return;
            if (received === at) {
                const image = await createImageBitmap(new Blob([jpeg], { type: 'image/jpeg' }));
                if (alive() && received === at) draw.drawImage(image, x, y);
                image.close();
            }
            if (alive() && ws.readyState === 1) ws.send(new Uint8Array([3]));
        }).catch(() => {});
    };

    ws.onmessage = e => {
        if (!alive()) return;
        try {
            if (typeof e.data === 'string') {
                const info = JSON.parse(e.data);
                if (info.codec) { sharp = !!info.sharp; video.stats.encoder = info.encoder; configure(info.codec); }
                if (info.delay !== undefined) video.stats.delay = info.delay;
                return;
            }
            const head = new DataView(e.data);
            video.stats.bytes += e.data.byteLength;
            if (head.getUint8(0) === 2) return onPatch(head.getUint16(1), head.getUint16(3), new Uint8Array(e.data, 5));
            received = head.getUint32(1);
            if (sharp) {
                const msg = new DataView(new ArrayBuffer(5));
                msg.setUint8(0, 4);
                msg.setUint32(1, received);
                ws.send(msg);
            }
            firstAt ||= performance.now();
            pending++;
            decoder.decode(new EncodedVideoChunk({
                type: head.getUint8(0) ? 'key' : 'delta', timestamp: received * 1000, data: new Uint8Array(e.data, 5)
            }));
            accept();
        } catch { fail(true); }
    };
    ws.onclose = e => fail(e.code === 4004);        // 4004: o PC não conseguiu codificar

    const opened = performance.now();
    const watch = setInterval(() => {
        const now = performance.now();
        // Parado esperando mais quadros: este decodificador precisa de mais folga para soltar o primeiro.
        if (decoder && got !== received && now - (lastOut || firstAt) > 150 && depth < 16) { depth += 2; accept(); }
        if (!video.on) {
            if (firstAt && now - firstAt > VIDEO_WAIT) fail(true);
            else if (!firstAt && now - opened > 20000) fail(false);     // o PC procura um codificador, e isso pode demorar
        } else if (pending && now - lastOut > VIDEO_WAIT && (got !== received || decoder.decodeQueueSize > 0 || pending >= 16)) fail(false);
    }, 200);
    Object.assign(video, { ws, canvas, timers: [watch], stats: { format, encoder: '', frames: 0, bytes: 0, delay: null } });
}

/* ---------- detalhes da conexão ---------- */

let detailsTimer = null, jpegStats = { frames: 0, bytes: 0 };

// Cada atualização do JPEG chega em uma mensagem que começa com zero.
function countJpeg(e) {
    if (!(e.data instanceof ArrayBuffer)) return;
    jpegStats.bytes += e.data.byteLength;
    if (e.data.byteLength > 4 && new Uint8Array(e.data, 0, 1)[0] === 0) jpegStats.frames++;
}

function renderScreenDetails() {
    clearInterval(detailsTimer);
    const box = el('screenDetails'), on = scr.open && screenPrefs().details;
    box.hidden = !on;
    if (!on) return;
    box.textContent = 'Medindo…';
    let last = performance.now();
    jpegStats = { frames: 0, bytes: 0 };
    if (video.stats) video.stats.frames = video.stats.bytes = 0;
    detailsTimer = setInterval(() => {
        const now = performance.now(), secs = (now - last) / 1000;
        last = now;
        const s = video.on ? video.stats : jpegStats;
        const parts = video.on ? [VIDEO_NAMES[s.format], s.encoder] : ['JPEG'];
        parts.push(`${Math.round(s.frames / secs)} quadros/s`, `${(s.bytes * 8 / secs / 1e6).toFixed(1).replace('.', ',')} Mbps`);
        if (video.on && s.delay !== null) parts.push(`${s.delay} ms`);
        box.textContent = parts.join(' · ');
        for (const c of [jpegStats, video.stats]) if (c) c.frames = c.bytes = 0;
    }, 1000);
}
