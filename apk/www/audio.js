// ============================================================
// SOM DO PC NO CELULAR
//
// Um estado só (sound). Os botões com data-sound, no player e na barra da tela, apenas o mostram.
// Usa funções de app.js (currentDevice, showToast, checkVolume...). No PC, quem atende é neoshell_audio.py.
// Não depende da imagem da tela: sair dela ou apagar o celular não interrompe o som.
// ============================================================

const SOUND_VOLUME_KEY = 'neoshell_sound_volume';
const SOUND_END = 0, SOUND_ALIVE = 1, SOUND_PLAYING = 2;        // mensagens de um byte para o PC

const sound = {
    state: 'off',                       // off | connecting | on | error
    error: '', device: null, run: 0,    // run: respostas de tentativas antigas são ignoradas
    ctx: null, gain: null, push: null, pump: null, socket: null, timer: null, retry: null,
    startedAt: 0, heardAt: 0, beatAt: 0, lostAt: 0, worked: false, paused: false
};

const soundPlugin = name => window.Capacitor?.isNativePlatform?.() ? window.Capacitor.Plugins?.[name] : null;

function soundActive() { return sound.state === 'on' || sound.state === 'connecting'; }

/** O som deste PC está (ou está vindo) para o celular? */
function soundOn(d = currentDevice()) {
    return soundActive() && !!d && sound.device.ip === d.ip && sound.device.port === d.port;
}

function soundVolume() {
    const v = parseInt(localStorage.getItem(SOUND_VOLUME_KEY) ?? '100');
    return v >= 0 && v <= 100 ? v : 100;
}

function setSoundVolume(value) {
    localStorage.setItem(SOUND_VOLUME_KEY, value);
    sound.gain?.gain.setTargetAtTime((value / 100) ** 2, sound.ctx.currentTime, .02);
}

function setSound(state, error = '') {
    sound.state = state;
    sound.error = error;
    renderSound();
    checkVolume();
}

function renderSound() {
    const on = soundOn(), busy = on && sound.state === 'connecting';
    const failed = sound.state === 'error';
    document.querySelectorAll('[data-sound]').forEach(b => {
        b.classList.toggle('active', on);
        b.classList.toggle('busy', busy);
        b.classList.toggle('failed', failed);
        b.setAttribute('aria-pressed', on);
        b.setAttribute('aria-busy', busy);
        b.setAttribute('aria-label', on ? 'Devolver o som ao computador' : 'Ouvir no celular');
        b.title = failed ? sound.error : '';
        b.querySelector('i').className = `ph-light ${on ? 'ph-desktop' : 'ph-device-mobile-speaker'}`;
    });
}

function toggleSound() {
    haptic(12);
    if (soundOn()) stopSound();
    else if (currentDevice()) startSound(currentDevice());
}

/* ---------- ligar e desligar ---------- */

function limit(promise, ms, text) {
    return Promise.race([promise, new Promise((_, no) => setTimeout(() => no(new Error(text)), ms))]);
}

async function startSound(d) {
    stopSound();
    const run = sound.run;
    const stale = () => run !== sound.run;
    Object.assign(sound, { device: d, startedAt: performance.now(), lostAt: performance.now(), worked: false, paused: false });
    setSound('connecting');
    try {
        // Precisa nascer dentro do toque: sem isso, o navegador não deixa sair som.
        const ctx = sound.ctx = new AudioContext({ sampleRate: 48000, latencyHint: 'balanced' });
        ctx.resume().catch(() => {});
        ctx.onstatechange = () => { if (!stale() && !sound.paused && ctx.state === 'suspended') ctx.resume().catch(() => {}); };
        sound.gain = new GainNode(ctx, { gain: (soundVolume() / 100) ** 2 });
        sound.gain.connect(ctx.destination);
        startSoundService(stale);

        let res;
        try { res = await fetch(`http://${d.ip}:${d.port}/api/audio/info?key=${encodeURIComponent(d.key)}`, { signal: AbortSignal.timeout(5000) }); }
        catch { throw new Error('O PC não respondeu. Confira o Wi-Fi e se o NeoShell está aberto.'); }
        if (stale()) return;
        if (res.status === 404) throw new Error('Atualize o NeoShell no PC para ouvir o som aqui.');
        if (res.status === 401) throw new Error('A chave deste PC mudou. Leia o QR Code de novo.');
        if (!(await res.json()).enabled) throw new Error('O envio do som está desativado neste PC. Ative em Configurações.');
        if (stale()) return;
        await openSoundOutput(ctx);
        if (stale()) return;
        connectSound();
        sound.timer = setInterval(watchSound, 1000);
    } catch (e) {
        if (!stale()) stopSound(e.message, true);
    }
}

async function openSoundOutput(ctx) {
    if (ctx.audioWorklet) {
        await limit(ctx.audioWorklet.addModule('audio-worklet.js'), 5000, 'Este celular não conseguiu abrir o som.');
        const node = new AudioWorkletNode(ctx, 'neoshell-sound', { numberOfInputs: 0, outputChannelCount: [2] });
        node.connect(sound.gain);
        sound.push = data => node.port.postMessage(data, [data]);
        return;
    }
    // Navegador em http://IP: a mesma fila, tocada em pedaços de 20 ms agendados um atrás do outro.
    const queue = new SoundQueue();
    let next = 0;
    sound.push = data => queue.push(new Int16Array(data));
    sound.pump = setInterval(() => {
        if (ctx.state !== 'running') return;
        if (next < ctx.currentTime) next = ctx.currentTime + .02;
        while (next < ctx.currentTime + .1) {
            const buffer = ctx.createBuffer(2, 960, 48000);
            queue.pull(buffer.getChannelData(0), buffer.getChannelData(1));
            const source = new AudioBufferSourceNode(ctx, { buffer });
            source.connect(sound.gain);
            source.start(next);
            next += .02;
        }
    }, 20);
}

/** Devolve o som ao PC. Com texto, avisa o motivo. */
function stopSound(text = '', failed = false) {
    const { socket, ctx } = sound;
    const was = sound.state;
    sound.run++;
    clearInterval(sound.timer);
    clearInterval(sound.pump);
    clearTimeout(sound.retry);
    sound.socket = sound.ctx = sound.gain = sound.push = null;
    if (socket) {
        socket.onclose = socket.onmessage = null;
        try { if (socket.readyState === WebSocket.OPEN) socket.send(new Uint8Array([SOUND_END])); socket.close(); } catch {}
    }
    ctx?.close().catch(() => {});
    if (was === 'on' || was === 'connecting') {
        soundPlugin('ForegroundService')?.stopForegroundService().catch(() => {});
        soundPlugin('Som')?.stop().catch(() => {});
    }
    if (was !== 'off' || failed) setSound(failed ? 'error' : 'off', failed ? text : '');
    if (text) showToast(text, failed ? 'error' : '');
}

/* ---------- conexão ---------- */

function connectSound() {
    const d = sound.device, run = sound.run;
    sound.heardAt = performance.now();
    sound.beatAt = 0;
    const socket = sound.socket = new WebSocket(`ws://${d.ip}:${d.port}/api/audio/ws?key=${encodeURIComponent(d.key)}`);
    socket.binaryType = 'arraybuffer';
    socket.onmessage = e => {
        const now = performance.now(), running = sound.ctx.state === 'running' && !sound.paused;
        sound.heardAt = now;
        sound.lostAt = 0;
        if (running) sound.push(e.data);
        // O sinal de vida vai na chegada dos dados, não em um timer: com a tela apagada, o Android atrasa timers.
        if (now - sound.beatAt > 1000 || (running && sound.state === 'connecting')) {
            sound.beatAt = now;
            socket.send(new Uint8Array([running ? SOUND_PLAYING : SOUND_ALIVE]));
        }
        if (running && sound.state === 'connecting') { sound.worked = true; setSound('on'); }
    };
    socket.onclose = e => {
        if (run !== sound.run || socket !== sound.socket) return;
        if (e.code === 4001) stopSound('O som voltou ao computador, encerrado no PC.');
        else if (e.code === 4003) stopSound('Outro celular assumiu o som deste PC.');
        else if (e.code === 4004) stopSound(e.reason || 'O PC não conseguiu enviar o som.', true);
        else retrySound();
    };
}

function retrySound() {
    const old = sound.socket;
    sound.socket = null;
    if (old) { old.onclose = old.onmessage = null; try { old.close(); } catch {} }
    sound.lostAt ||= performance.now();
    if (performance.now() - sound.lostAt > (sound.worked ? 60000 : 8000)) {
        return stopSound('Sem conexão com o PC. O som voltou para o computador.', true);
    }
    if (sound.state === 'on') setSound('connecting');
    clearTimeout(sound.retry);
    sound.retry = setTimeout(connectSound, 700);
}

function watchSound() {
    const now = performance.now();
    if (sound.socket && now - sound.heardAt > 4000) return retrySound();
    if (!sound.paused && !sound.worked && sound.ctx.state !== 'running' && now - sound.startedAt > 8000) {
        stopSound('O celular não liberou o som. Toque no botão de novo.', true);
    }
}

/* ---------- Android: segundo plano, notificação e ligações ---------- */

async function startSoundService(stale) {
    const service = soundPlugin('ForegroundService');
    if (!service) return;
    try {
        soundPlugin('Som')?.start().catch(() => {});
        await service.requestPermissions();
        await service.createNotificationChannel({ id: 'som', name: 'Som do computador', importance: 2 });
        if (stale()) return;
        await service.startForegroundService({
            id: 9001, title: `Som de ${sound.device.name || 'PC'} neste celular`, body: 'O computador está mudo.',
            smallIcon: 'ic_stat_icon', notificationChannelId: 'som', silent: true, serviceType: 2,      // mediaPlayback
            buttons: [{ id: 1, title: 'Devolver o som ao computador' }]
        });
        if (stale() && !soundActive()) service.stopForegroundService().catch(() => {});
    } catch (e) { console.log('Serviço do som:', e); }
}

function pauseSound(paused) {
    if (!soundActive()) return;
    sound.paused = paused;
    (paused ? sound.ctx.suspend() : sound.ctx.resume()).catch(() => {});
}

window.addEventListener('DOMContentLoaded', () => {
    renderSound();
    soundPlugin('ForegroundService')?.addListener('buttonClicked', () => stopSound());
    soundPlugin('Som')?.addListener('focus', ({ state }) => {
        if (state === 'lost') stopSound('Outro app assumiu o som. O do PC voltou para o computador.');
        else pauseSound(state === 'paused');
    });
});
