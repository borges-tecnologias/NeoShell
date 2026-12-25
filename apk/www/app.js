let currentDeviceIndex = null;
let editDeviceIndex = null;
let allApps = [];
let checkTimer = null;
let updateCheckTimer = null;
let confirmCallback = null;
let lastNotificationState = null;
let lastNotificationId = 1;
let notificationActionSetup = false;

// v2.3
let pinBuffer = '';
let pinMode = 'unlock';
let currentCommands = [];
let editingCommandIndex = null;
let selectedCommandIcon = 'lightning';
let devicePollTimer = null;
let volumePollTimer = null;
let autolockTimer = null;
let lastActivity = Date.now();
let volumeDragging = false;
let commandMenuIndex = null;
let addDeviceIcon = 'desktop';
let editDeviceIcon = 'desktop';
let panelLayout = [];
let panelEditMode = false;
let panelScope = 'device';
let panelSelected = null;
let panelTab = 'blocks';
let panelAppsCache = null;
let panelAppsLoading = false;
let panelAppsError = false;
let panelDragState = null;

const CURRENT_VERSION = '2.12.1';
const GITHUB_REPO = 'borges-tecnologias/NeoShell';
const GITHUB_API = `https://api.github.com/repos/${GITHUB_REPO}`;
const GITHUB_RELEASES = `https://github.com/${GITHUB_REPO}/releases/latest`;

const DEVICE_ICONS = ['desktop', 'laptop', 'game-controller', 'hard-drives', 'briefcase'];

const QUICK_ACTIONS = [
    { id: 'explorer', label: 'Explorador', icon: 'folder-open', desc: 'Abrir o Explorador de Arquivos' },
    { id: 'minimize_all', label: 'Minimizar', icon: 'corners-in', desc: 'Minimizar todas as janelas' },
    { id: 'task_manager', label: 'Tarefas', icon: 'chart-line', desc: 'Gerenciador de Tarefas' },
    { id: 'close_app', label: 'Fechar', icon: 'x-circle', desc: 'Fechar a janela ativa' },
    { id: 'browser', label: 'Navegador', icon: 'browser', desc: 'Abrir o navegador' },
    { id: 'apps', label: 'Aplicativos', icon: 'grid-four', desc: 'Aplicativos no PC' },
    { id: 'commands', label: 'Comandos', icon: 'lightning', desc: 'Meus comandos' },
    { id: 'edit', label: 'Editar PC', icon: 'pencil-simple', desc: 'Nome, endereço e chave' }
];
const QUICK_ACTIONS_ORDER = QUICK_ACTIONS.map(a => a.id);
// O que muda quando o PC usa Linux.
const LINUX_ACTIONS = {
    explorer: { label: 'Arquivos', desc: 'Abrir a pasta pessoal' },
    minimize_all: { desc: 'Mostrar a área de trabalho' },
    task_manager: { label: 'Recursos', desc: 'Abrir o monitor do sistema' }
};
const COMMAND_EXAMPLES = {
    windows: 'start steam://open\ntaskkill /F /IM chrome.exe',
    linux: 'xdg-open https://youtube.com\npkill firefox'
};

// ============================================================
// TEMA (claro / escuro / automático)
// ============================================================

const THEME_KEY = 'neoshell_theme';

function themeChoice() {
    const t = localStorage.getItem(THEME_KEY);
    return t === 'light' || t === 'dark' ? t : 'system';
}

function applyTheme() {
    const choice = themeChoice();
    const light = choice === 'light' ||
        (choice === 'system' && window.matchMedia('(prefers-color-scheme: light)').matches);
    document.documentElement.dataset.theme = light ? 'light' : 'dark';
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', light ? '#f4f2ee' : '#090b0e');
    document.querySelectorAll('#themePicker button').forEach(b =>
        b.classList.toggle('active', b.dataset.themeChoice === choice));
    const icon = document.querySelector('#themeBtn i');
    if (icon) icon.className = `ph-light ${light ? 'ph-moon' : 'ph-sun'}`;
    // Ícones da barra de status do Android: escuros no tema claro e vice-versa.
    try { window.Capacitor?.Plugins?.SystemBars?.setStyle?.({ style: light ? 'LIGHT' : 'DARK' })?.catch?.(() => {}); } catch {}
}

function setTheme(choice) {
    localStorage.setItem(THEME_KEY, choice);
    applyTheme();
    haptic(8);
}

function toggleTheme() {
    setTheme(document.documentElement.dataset.theme === 'light' ? 'dark' : 'light');
}

window.matchMedia('(prefers-color-scheme: light)').addEventListener('change', applyTheme);


// ============================================================
// MODO NAVEGADOR (esta mesma interface aberta em http://IP-DO-PC:PORTA)
// ============================================================

// No app Android existe window.Capacitor; fora dele, quem serve a página é o próprio PC.
const WEB_MODE = !window.Capacitor?.isNativePlatform?.() && location.protocol.startsWith('http');
if (WEB_MODE) document.documentElement.classList.add('web-mode');

function setupWebMode() {
    if (!WEB_MODE) return;
    const port = parseInt(location.port) || 80;
    if (getDevices().some(d => d.ip === location.hostname && d.port === port)) return;
    openAddDialog();
    document.getElementById('addIp').value = location.hostname;
    document.getElementById('addPort').value = port;
    setTimeout(() => document.getElementById('addKey').focus(), 350);
}


// ============================================================
// BOTÃO VOLTAR DO ANDROID
// ============================================================

function goBack() {
    const isOpen = id => document.getElementById(id)?.classList.contains('open');
    const layers = [
        ['confirmDialog', () => closeConfirm(false)], ['updateDialog', closeUpdateDialog],
        ['pinSetupDialog', closePinSetupDialog], ['pinResetDialog', closePinResetDialog],
        ['addCommandDialog', closeAddCommandDialog], ['commandMenu', closeCommandMenu],
        ['screenMenuOverlay', closeScreenMenu], ['screenPage', () => el('screenKeys').hidden ? closeScreen() : hideScreenKeyboard()],
        ['browserDialog', closeBrowserDialog], ['editDialog', closeEditDialog],
        ['addDeviceDialog', closeAddDialog], ['panelMenuOverlay', closePanelMenu],
        ['sheetOverlay', closeActions], ['addMenuOverlay', closeAddMenu], ['drawer', toggleDrawer],
        ['aboutPage', closeAbout], ['settingsPage', closeSettings], ['appsPage', closeAppsPage],
        ['commandsPage', closeCommandsPage]
    ];
    const top = layers.find(([id]) => isOpen(id));
    if (top) { top[1](); return true; }
    if (panelEditMode) { exitPanelEdit(); return true; }
    if (isOpen('devicePage')) { closeDevicePage(); return true; }
    return false;
}

try {
    const appPlugin = window.Capacitor?.Plugins?.App;
    appPlugin?.addListener('backButton', () => { if (!goBack()) appPlugin.exitApp(); });
} catch {}
document.addEventListener('keydown', e => { if (e.key === 'Escape') goBack(); });


function haptic(pattern = 12) {
    try { if (navigator.vibrate) navigator.vibrate(pattern); } catch {}
}

function shakePin() {
    const dots = document.getElementById('pinDots');
    if (!dots) return;
    dots.classList.remove('shake');
    void dots.offsetWidth;
    dots.classList.add('shake');
    setTimeout(() => dots.classList.remove('shake'), 520);
}

document.addEventListener('pointerdown', (e) => {
    const btn = e.target.closest('button');
    if (!btn) return;
    const r = btn.getBoundingClientRect();
    btn.style.setProperty('--rx', `${e.clientX - r.left}px`);
    btn.style.setProperty('--ry', `${e.clientY - r.top}px`);
}, { passive: true });


// ============================================================
// INÍCIO
// ============================================================

document.querySelectorAll('.app-version').forEach(el => {
    el.textContent = CURRENT_VERSION;
});

window.addEventListener('DOMContentLoaded', () => {
    applyTheme();
    document.getElementById('splash').style.display = 'flex';
    document.getElementById('splash').classList.remove('hidden');
    document.getElementById('app').style.display = 'none';
    document.getElementById('app').classList.remove('visible');
    document.getElementById('pinPage').style.display = 'none';
    document.getElementById('pinPage').classList.remove('visible');

    setTimeout(() => {
        document.getElementById('splash').classList.add('hidden');
        setTimeout(() => {
            document.getElementById('splash').style.display = 'none';
            const hasPin = localStorage.getItem('neoshell_pin');
            if (hasPin) showPinPage();
            else startApp();
        }, 350);
    }, 700);
});

function startApp() {
    document.getElementById('pinPage').style.display = 'none';
    document.getElementById('pinPage').classList.remove('visible');
    document.getElementById('app').style.display = 'flex';
    document.getElementById('app').classList.add('visible');
    initApp();
    setupAutolock();
    resetActivityTimer();
}

function showPinPage() {
    document.getElementById('pinPage').style.display = 'flex';
    document.getElementById('pinPage').classList.add('visible');
    pinBuffer = '';
    updatePinDots();
    document.getElementById('pinError').textContent = '';
    const lockUntil = parseInt(localStorage.getItem('neoshell_lock_until') || '0');
    if (lockUntil > Date.now()) {
        const seconds = Math.ceil((lockUntil - Date.now()) / 1000);
        document.getElementById('pinError').textContent = `Aguarde ${seconds} s`;
    }
}


// ============================================================
// PIN
// ============================================================

function pinInput(digit) {
    const lockUntil = parseInt(localStorage.getItem('neoshell_lock_until') || '0');
    if (lockUntil > Date.now()) return;
    if (pinBuffer.length >= 4) return;
    pinBuffer += digit;
    updatePinDots();
    if (pinBuffer.length === 4) setTimeout(checkPin, 200);
}

function pinBackspace() {
    pinBuffer = pinBuffer.slice(0, -1);
    updatePinDots();
}

function updatePinDots() {
    const dots = document.querySelectorAll('#pinDots span');
    dots.forEach((dot, i) => {
        if (i < pinBuffer.length) dot.classList.add('filled');
        else dot.classList.remove('filled');
    });
}

async function hashPin(pin) {
    const buf = new TextEncoder().encode(pin + 'neoshell_salt');
    const hash = await crypto.subtle.digest('SHA-256', buf);
    return Array.from(new Uint8Array(hash))
        .map(b => b.toString(16).padStart(2, '0')).join('');
}

async function checkPin() {
    const lockUntil = parseInt(localStorage.getItem('neoshell_lock_until') || '0');
    if (lockUntil > Date.now()) {
        const seconds = Math.ceil((lockUntil - Date.now()) / 1000);
        document.getElementById('pinError').textContent = `Aguarde ${seconds} s`;
        pinBuffer = '';
        updatePinDots();
        shakePin();
        return;
    }
    const inputHash = await hashPin(pinBuffer);
    const storedHash = localStorage.getItem('neoshell_pin');
    if (inputHash === storedHash) {
        localStorage.setItem('neoshell_failed_attempts', '0');
        startApp();
    } else {
        let attempts = parseInt(localStorage.getItem('neoshell_failed_attempts') || '0') + 1;
        localStorage.setItem('neoshell_failed_attempts', attempts.toString());
        if (attempts >= 5) {
            localStorage.setItem('neoshell_lock_until', (Date.now() + 10000).toString());
            localStorage.setItem('neoshell_failed_attempts', '0');
            document.getElementById('pinError').textContent = 'Muitas tentativas. Aguarde 10 s';
        } else {
            document.getElementById('pinError').textContent = `PIN incorreto. Tentativas restantes: ${5 - attempts}`;
        }
        pinBuffer = '';
        updatePinDots();
        shakePin();
        haptic([18, 60, 24]);
    }
}

function openPinResetDialog() {
    document.getElementById('pinResetDialog').classList.add('open');
}
function closePinResetDialog() {
    document.getElementById('pinResetDialog').classList.remove('open');
}
function confirmPinReset() {
    localStorage.clear();
    closePinResetDialog();
    location.reload();
}


// ============================================================
// CONFIGURAÇÃO DO PIN
// ============================================================

function openPinSettings() {
    const hasPin = localStorage.getItem('neoshell_pin');
    pinMode = hasPin ? 'change' : 'setup';
    document.getElementById('pinSetupTitle').textContent = hasPin ? 'Alterar PIN' : 'Definir PIN';
    document.getElementById('pinSetupDesc').textContent = hasPin ? 'Digite o novo PIN' : 'Digite um código de 4 números';
    document.getElementById('pinInput1').value = '';
    document.getElementById('pinInput2').value = '';
    document.getElementById('pinInput2Wrap').style.display = 'none';
    document.getElementById('pinSetupDialog').classList.add('open');
    setTimeout(() => document.getElementById('pinInput1').focus(), 300);
}

function closePinSetupDialog() {
    document.getElementById('pinSetupDialog').classList.remove('open');
}

async function submitPinSetup() {
    const pin1 = document.getElementById('pinInput1').value.trim();
    if (pin1.length !== 4 || !/^\d{4}$/.test(pin1)) {
        showToast('O PIN deve ter 4 números', 'error');
        return;
    }
    const pinInput2Wrap = document.getElementById('pinInput2Wrap');
    if (pinInput2Wrap.style.display === 'none') {
        pinInput2Wrap.style.display = 'block';
        document.getElementById('pinSetupDesc').textContent = 'Repita o PIN';
        setTimeout(() => document.getElementById('pinInput2').focus(), 100);
        return;
    }
    const pin2 = document.getElementById('pinInput2').value.trim();
    if (pin1 !== pin2) {
        showToast('Os PINs não conferem', 'error');
        document.getElementById('pinInput2').value = '';
        return;
    }
    const hash = await hashPin(pin1);
    localStorage.setItem('neoshell_pin', hash);
    closePinSetupDialog();
    updatePinBtn();
    showToast('PIN definido', 'success');
}

function updatePinBtn() {
    const hasPin = localStorage.getItem('neoshell_pin');
    const btn = document.getElementById('pinBtn');
    if (btn) btn.textContent = hasPin ? 'Alterar' : 'Definir';
}


// ============================================================
// BLOQUEIO AUTOMÁTICO
// ============================================================

function setupAutolock() {
    const autolock = parseInt(localStorage.getItem('neoshell_autolock') || '0');
    const select = document.getElementById('autolockSelect');
    if (select) select.value = autolock.toString();
    ['click', 'touchstart', 'keydown', 'scroll'].forEach(evt => {
        document.addEventListener(evt, resetActivityTimer, { passive: true });
    });
    document.addEventListener('visibilitychange', () => {
        if (document.hidden) {
            localStorage.setItem('neoshell_last_hidden', Date.now().toString());
        } else {
            checkAutolockOnReturn();
        }
    });
}

function resetActivityTimer() {
    lastActivity = Date.now();
    if (autolockTimer) clearTimeout(autolockTimer);
    const autolock = parseInt(localStorage.getItem('neoshell_autolock') || '0');
    if (autolock > 0 && localStorage.getItem('neoshell_pin')) {
        autolockTimer = setTimeout(lockApp, autolock * 60 * 1000);
    }
}

function checkAutolockOnReturn() {
    const autolock = parseInt(localStorage.getItem('neoshell_autolock') || '0');
    if (autolock === 0 || !localStorage.getItem('neoshell_pin')) return;
    const lastHidden = parseInt(localStorage.getItem('neoshell_last_hidden') || '0');
    if (lastHidden === 0) return;
    const elapsed = (Date.now() - lastHidden) / 1000 / 60;
    if (elapsed >= autolock) lockApp();
    else resetActivityTimer();
}

function lockApp() {
    if (!localStorage.getItem('neoshell_pin')) return;
    document.getElementById('app').style.display = 'none';
    document.getElementById('app').classList.remove('visible');
    closeAllPages();
    stopDevicePolling();
    showPinPage();
}

function onAutolockChange() {
    const val = parseInt(document.getElementById('autolockSelect').value);
    localStorage.setItem('neoshell_autolock', val.toString());
    resetActivityTimer();
    showToast('Salvo', 'success');
}


// ============================================================
// ARMAZENAMENTO
// ============================================================

function getDevices() {
    try { return JSON.parse(localStorage.getItem('neoshell_devices') || '[]'); }
    catch { return []; }
}
function saveDevices(d) {
    localStorage.setItem('neoshell_devices', JSON.stringify(d));
}
function getSettings() {
    try { return JSON.parse(localStorage.getItem('neoshell_settings') || '{}'); }
    catch { return {}; }
}
function saveSettings(s) {
    localStorage.setItem('neoshell_settings', JSON.stringify(s));
}

function showConfirmDialog(title, desc, onConfirm) {
    document.getElementById('confirmTitle').textContent = title;
    document.getElementById('confirmDesc').textContent = desc;
    document.getElementById('confirmDialog').classList.add('open');
    confirmCallback = onConfirm;
}

function closeConfirm(result) {
    document.getElementById('confirmDialog').classList.remove('open');
    if (result && confirmCallback) {
        const cb = confirmCallback;
        confirmCallback = null;
        cb();
    } else {
        confirmCallback = null;
    }
}


// ============================================================
// INICIALIZAÇÃO
// ============================================================

async function initApp() {
    const s = getSettings();
    document.getElementById('confirmShutdown').checked = s.confirmShutdown !== false;
    document.getElementById('confirmRestart').checked = s.confirmRestart !== false;
    document.getElementById('confirmSleep').checked = s.confirmSleep !== false;
    document.getElementById('confirmLock').checked = s.confirmLock !== false;
    document.getElementById('notificationsEnabled').checked = s.notificationsEnabled !== false;
    updatePinBtn();
    applyTheme();
    await setupNotificationActions();
    renderHeroActions();
    setupPanelInteractions();
    setupHeroTilt();
    panelLayout = getEffectiveWidgets();
    renderPanelLayout();
    renderDevices();
    updateHero();
    startAutoCheck();
    setupWebMode();
    setTimeout(() => checkUpdates(false), 3000);
    if (updateCheckTimer) clearInterval(updateCheckTimer);
    updateCheckTimer = setInterval(() => checkUpdates(false), 6 * 60 * 60 * 1000);
    // O Android mantém o app vivo em segundo plano: voltar para ele também conta como abrir.
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden && Date.now() - lastUpdateCheck > 60 * 60 * 1000) checkUpdates(false);
    });
    const deepLink = location.hash.match(/^#device=(\d+)/);
    if (deepLink) {
        const idx = parseInt(deepLink[1]);
        if (getDevices()[idx]) setTimeout(() => openDevicePage(idx), 350);
    }
}


// ============================================================
// ATUALIZAÇÕES
// ============================================================

let lastUpdateCheck = 0;
// step: '' (nada em andamento), 'download' ou 'ready' (baixado, falta instalar).
const update = { step: '', asset: null };

// showDialog: a pessoa pediu a verificação. Sem ele, é a automática, ao abrir o app e ao voltar para ele.
async function checkUpdates(showDialog = false) {
    lastUpdateCheck = Date.now();
    try {
        const res = await fetch(`${GITHUB_API}/releases/latest`, { signal: AbortSignal.timeout(8000) });
        if (!res.ok && res.status !== 404) throw new Error('GitHub: ' + res.status);
        const data = res.ok ? await res.json() : {};        // 404: nenhuma versão publicada ainda
        const latestVersion = (data.tag_name || '').replace(/^v/, '');
        const order = compareVersions(latestVersion, CURRENT_VERSION);
        if (order > 0 && update.step) {         // já está baixando: não mexe no aviso
            if (showDialog) showUpdateDialog();
        } else if (order > 0) {
            const apk = (data.assets || []).find(a => a.name.endsWith('.apk') && /^sha256:/.test(a.digest || ''));
            update.asset = apk && soundPlugin('Atualizacao')
                ? { url: apk.browser_download_url, size: apk.size, sha256: apk.digest.slice(7) } : null;
            setUpdateButton(update.asset ? 'Atualizar' : 'Baixar');
            document.getElementById('updateBtn').style.display = 'flex';
            document.getElementById('updateDesc').textContent =
                `Você tem a versão ${CURRENT_VERSION}. A versão ${latestVersion}, mais nova, está no GitHub.`;
            // Sozinho, o aviso abre uma vez por versão e nunca sobre a tela do PC; o botão no topo continua.
            const seen = localStorage.getItem('neoshell_update_seen') === latestVersion;
            if (showDialog || (!seen && !WEB_MODE && !scr.open)) {
                localStorage.setItem('neoshell_update_seen', latestVersion);
                showUpdateDialog();
            }
        } else {
            document.getElementById('updateBtn').style.display = 'none';
            if (showDialog) showToast(
                !latestVersion ? `Você tem a versão ${CURRENT_VERSION}. O GitHub ainda não tem nenhuma versão publicada.`
                    : order === 0 ? `A versão que você tem (${CURRENT_VERSION}) é a mesma versão que está no GitHub (${latestVersion}).`
                        : `A versão que você tem (${CURRENT_VERSION}) é mais nova que a do GitHub (${latestVersion}).`, 'success');
        }
    } catch (e) {
        console.log('Update check failed:', e);
        if (showDialog) showToast('Não foi possível verificar', 'error');
    }
}

function compareVersions(a, b) {
    const pa = (a.match(/\d+/g) || []).slice(0, 3).map(Number);
    const pb = (b.match(/\d+/g) || []).slice(0, 3).map(Number);
    for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
        const na = pa[i] || 0;
        const nb = pb[i] || 0;
        if (na > nb) return 1;
        if (na < nb) return -1;
    }
    return 0;
}

function showUpdateDialog() {
    document.getElementById('updateDialog').classList.add('open');
}
function closeUpdateDialog() {
    document.getElementById('updateDialog').classList.remove('open');
    if (update.step === 'download') soundPlugin('Atualizacao').cancel();
}
function setUpdateButton(text, busy = false) {
    const b = document.getElementById('updateNow');
    b.textContent = text;
    b.disabled = busy;
}
async function updateNow() {
    const plugin = soundPlugin('Atualizacao');
    if (!update.asset || !plugin) return openReleasePage();
    const desc = document.getElementById('updateDesc');
    let progress;
    try {
        if (!(await plugin.permission()).allowed) {
            desc.textContent = 'Permita que o NeoShell instale apps. Depois, volte aqui e toque em Atualizar de novo.';
            return;
        }
        if (update.step !== 'ready') {
            update.step = 'download';
            setUpdateButton('0%', true);
            desc.textContent = 'Baixando a atualização…';
            progress = await plugin.addListener('progress', ({ percent }) => setUpdateButton(percent + '%', true));
            await plugin.download(update.asset);
            update.step = 'ready';
        }
        setUpdateButton('Instalar');
        desc.textContent = 'Pronto. Confirme a instalação na tela do Android.';
        // O Android não abre a instalação com o app em segundo plano; nesse caso, o botão Instalar espera a pessoa.
        if (!document.hidden) await plugin.install();
    } catch (e) {
        update.step = '';
        if (e.message === 'cancelled') {
            desc.textContent = 'Atualização cancelada.';
            return setUpdateButton('Atualizar');
        }
        console.log('Update failed:', e);
        update.asset = null;                    // o botão passa a abrir o site
        setUpdateButton('Baixar pelo site');
        desc.textContent = 'Não foi possível atualizar por aqui. Sua versão continua funcionando.';
    } finally {
        progress?.remove();
    }
}
function openReleasePage() {
    window.open(GITHUB_RELEASES, '_blank');
    closeUpdateDialog();
}
function checkUpdatesManual() {
    showToast('Verificando atualizações…');
    checkUpdates(true);
}


// ============================================================
// NOTIFICAÇÕES
// ============================================================

async function setupNotificationActions() {
    if (notificationActionSetup) return;
    try {
        const plugin = window.Capacitor?.Plugins?.LocalNotifications;
        if (!plugin) return;
        await plugin.registerActionTypes({
            types: [{ id: 'OPEN_PC', actions: [{ id: 'open', title: 'Abrir' }] }]
        });
        plugin.addListener('localNotificationActionPerformed', (data) => {
            if (data.actionId === 'open' || data.actionId === 'tap') {
                const ip = data.notification?.extra?.ip;
                if (ip) {
                    const devices = getDevices();
                    const index = devices.findIndex(d => d.ip === ip);
                    if (index !== -1) setTimeout(() => openDevicePage(index), 300);
                }
            }
        });
        notificationActionSetup = true;
    } catch (e) { console.log('Setup notification actions error:', e); }
}

async function updateNotification(deviceName, deviceIp) {
    try {
        const plugin = window.Capacitor?.Plugins?.LocalNotifications;
        if (!plugin) return;
        const { display } = await plugin.checkPermissions();
        if (display !== 'granted') await plugin.requestPermissions();
        if (lastNotificationState &&
            lastNotificationState.name === deviceName &&
            lastNotificationState.ip === deviceIp) return;
        try { await plugin.cancel({ notifications: [{ id: lastNotificationId }] }); } catch {}
        lastNotificationId++;
        await plugin.schedule({
            notifications: [{
                id: lastNotificationId,
                title: `NeoShell: ${deviceName}`,
                body: `PC disponível · ${deviceIp}`,
                smallIcon: 'ic_stat_icon',
                iconColor: '#ffcc00',
                ongoing: true,
                autoCancel: false,
                actionTypeId: 'OPEN_PC',
                extra: { ip: deviceIp }
            }]
        });
        lastNotificationState = { name: deviceName, ip: deviceIp };
    } catch (e) { console.log('Notification error:', e); }
}

async function hideNotification() {
    try {
        const plugin = window.Capacitor?.Plugins?.LocalNotifications;
        if (plugin && lastNotificationState) {
            try { await plugin.cancel({ notifications: [{ id: lastNotificationId }] }); } catch {}
            lastNotificationState = null;
        }
    } catch (e) { console.log('Cancel error:', e); }
}

async function checkAndNotify() {
    const s = getSettings();
    if (s.notificationsEnabled === false) { await hideNotification(); return; }
    const devices = getDevices();
    let onlineDevice = null;
    for (const d of devices) if (d.online === true) { onlineDevice = d; break; }
    if (onlineDevice) await updateNotification(onlineDevice.name, onlineDevice.ip);
    else await hideNotification();
}


// ============================================================
// LISTA DE PCS
// ============================================================

function renderDevices() {
    const list = document.getElementById('deviceList');
    const devices = getDevices();
    const countEl = document.getElementById('deviceCount');
    if (countEl) countEl.textContent = devices.length;
    if (devices.length === 0) {
        list.innerHTML = `
            <div class="empty-state">
                <i class="ph-light ph-devices"></i>
                <h3>Nenhum PC cadastrado</h3>
                <p>Toque em <strong>Adicionar PC</strong><br>para começar</p>
            </div>`;
        return;
    }
    const existingCards = list.querySelectorAll('.device-card');
    if (existingCards.length === devices.length) {
        devices.forEach((d, i) => updateDeviceCard(existingCards[i], d, i));
        return;
    }
    list.innerHTML = devices.map((d, i) => deviceCardHTML(d, i)).join('');
}

function deviceAddress(d) {
    const system = { windows: 'Windows', linux: 'Linux' }[d.system];
    return `${d.ip}:${d.port}${system ? ` · ${system}` : ''}`;
}

function deviceIconName(d) {
    const icon = d && d.icon;
    return DEVICE_ICONS.includes(icon) ? icon : 'desktop';
}

function deviceCardHTML(d, i) {
    const cls = d.online === true ? 'online' : d.online === false ? 'offline' : 'unknown';
    const icon = d.online === true ? 'ph-check-circle' : d.online === false ? 'ph-x-circle' : 'ph-circle';
    const pingText = d.ping ? `${d.ping} ms` : (d.online === false ? 'indisponível' : '...');
    return `
        <div class="device-card" data-index="${i}" onclick="openDevicePage(${i})" oncontextmenu="openActions(${i}); return false;">
            <div class="device-icon"><i class="ph-light ph-${deviceIconName(d)}"></i></div>
            <div class="device-info">
                <div class="device-name">${escapeHtml(d.name || 'PC')}</div>
                <div class="device-meta">
                    <span class="device-addr">${deviceAddress(d)}</span>
                    <span class="ping-value ${cls}">${pingText}</span>
                </div>
            </div>
            <div class="device-status ${cls}">
                <i class="ph-light ${icon}"></i>
            </div>
        </div>`;
}

function updateDeviceCard(card, d, i) {
    const cls = d.online === true ? 'online' : d.online === false ? 'offline' : 'unknown';
    const icon = d.online === true ? 'ph-check-circle' : d.online === false ? 'ph-x-circle' : 'ph-circle';
    const pingText = d.ping ? `${d.ping} ms` : (d.online === false ? 'indisponível' : '...');
    const nameEl = card.querySelector('.device-name');
    if (nameEl) nameEl.textContent = d.name || 'PC';
    const addrEl = card.querySelector('.device-addr');
    if (addrEl) addrEl.textContent = deviceAddress(d);
    const pingEl = card.querySelector('.ping-value');
    if (pingEl) {
        pingEl.className = `ping-value ${cls}`;
        pingEl.textContent = pingText;
    }
    const deviceIcon = card.querySelector('.device-icon i');
    if (deviceIcon) deviceIcon.className = `ph-light ph-${deviceIconName(d)}`;
    const statusEl = card.querySelector('.device-status');
    if (statusEl) {
        statusEl.className = `device-status ${cls}`;
        const statusIcon = statusEl.querySelector('i');
        if (statusIcon) statusIcon.className = `ph-light ${icon}`;
    }
    card.setAttribute('data-index', i);
    card.setAttribute('onclick', `openDevicePage(${i})`);
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}


// ============================================================
// VERIFICAÇÃO DE STATUS
// ============================================================

async function checkAllDevices() {
    const devices = getDevices();
    let changed = false, systemChanged = false;
    for (let i = 0; i < devices.length; i++) {
        const d = devices[i];
        const start = performance.now();
        try {
            const res = await fetch(`http://${d.ip}:${d.port}/api/ping?key=${encodeURIComponent(d.key)}`, {
                signal: AbortSignal.timeout(8000)
            });
            const ping = Math.round(performance.now() - start);
            if (res.ok) {
                const data = await res.json();
                if (d.online !== true) { d.online = true; changed = true; }
                if (d.ping !== ping) { d.ping = ping; changed = true; }
                // Versões do NeoShell anteriores à 2.7.0 não informam o sistema.
                const system = data.system === 'linux' ? 'linux' : 'windows';
                if (d.system !== system) { d.system = system; changed = systemChanged = true; }
                if (data.name && !d.customName && (!d.name || ['Novo PC', 'PC', 'Новый ПК', 'ПК'].includes(d.name))) {
                    d.name = data.name;
                    changed = true;
                }
            } else {
                if (d.online !== false) { d.online = false; changed = true; }
                if (d.ping !== null) { d.ping = null; changed = true; }
            }
        } catch (e) {
            if (d.online !== false) { d.online = false; changed = true; }
            if (d.ping !== null) { d.ping = null; changed = true; }
        }
    }
    if (changed) { saveDevices(devices); renderDevices(); }
    if (systemChanged && currentDevice()) { renderPinnedGrid(); renderMiniWidgets(); }
    updateHero();
    checkAndNotify();
}

function updateHero() {
  const nameEl = document.getElementById('heroName');
  const subEl = document.getElementById('heroSub');
  const pingEl = document.getElementById('heroPing');
  const labelEl = document.querySelector('.hero-label');
  if (!nameEl || !subEl) return;
  const devices = getDevices();
  const online = devices.find(d => d.online === true);
  if (online) {
    nameEl.textContent = online.name || 'PC';
    subEl.textContent = `${online.ip}:${online.port}`;
    if (pingEl) pingEl.textContent = online.ping ? `${online.ping} ms` : '';
    if (labelEl) { labelEl.textContent = 'Online'; labelEl.style.color = 'var(--green)'; }
    window.__heroDeviceIndex = devices.indexOf(online);
  } else {
    nameEl.textContent = 'Nenhum PC online';
    subEl.textContent = 'Confira o Wi-Fi ou abra o NeoShell no PC';
    if (pingEl) pingEl.textContent = '';
    if (labelEl) { labelEl.textContent = 'Offline'; labelEl.style.color = 'var(--text-mute)'; }
    window.__heroDeviceIndex = -1;
  }
}

function renderHeroActions() {
  const wrap = document.getElementById('heroActions');
  if (!wrap) return;
  wrap.innerHTML = `
    <button class="hero-action" onclick="heroAction('lock')"><i class="ph-light ph-lock-simple"></i><span>Bloquear</span></button>
    <button class="hero-action" onclick="heroAction('sleep')"><i class="ph-light ph-moon"></i><span>Suspender</span></button>
    <button class="hero-action danger" onclick="heroAction('shutdown')"><i class="ph-light ph-power"></i><span>Desligar</span></button>`;
}

function heroAction(action) {
  const idx = typeof window.__heroDeviceIndex === 'number' ? window.__heroDeviceIndex : -1;
  if (idx < 0) { showToast('Nenhum PC online', 'error'); return; }
  currentDeviceIndex = idx;
  sendCmdWithConfirm(action, action === 'shutdown' ? 'Desligar o PC?' : action === 'sleep' ? 'Suspender o PC?' : 'Bloquear o PC?');
}


// ============================================================
// PAINEL DO PC · GRADE, LAYOUT E ATALHOS
// ============================================================

const PANEL_COLS = 4;
const PANEL_ROW_H = 68;
const PANEL_GAP = 10;
const PANEL_LAYOUT_KEY = 'neoshell_panel_layout_v1';
const PANEL_PINS_KEY = 'neoshell_panel_pins_v1';
const PANEL_MAX_PINS = 12;

const WIDGET_DEFS = {
    media: { label: 'Mídia', icon: 'music-notes', desc: 'Player e capa', defW: 4, defH: 2, minW: 2, minH: 2 },
    status: { label: 'Desempenho', icon: 'chart-line', desc: 'CPU, GPU, memória, disco e temperatura', defW: 4, defH: 4, minW: 2, minH: 2 },
    volume: { label: 'Volume', icon: 'speaker-high', desc: 'Controle deslizante do som', defW: 4, defH: 1, minW: 2, minH: 1 },
    control: { label: 'Controles', icon: 'sliders-horizontal', desc: 'Atalhos fixados', defW: 4, defH: 3, minW: 2, minH: 2 },
    power: { label: 'Energia', icon: 'power', desc: 'Bloquear, suspender e desligar', defW: 4, defH: 1, minW: 2, minH: 1 },
    commands: { label: 'Comandos', icon: 'lightning', desc: 'Comandos fixados', defW: 4, defH: 3, minW: 2, minH: 2 },
    apps: { label: 'Aplicativos', icon: 'grid-four', desc: 'Aplicativos fixados', defW: 4, defH: 3, minW: 2, minH: 2 }
};

function defaultPanelWidgets() {
    return [
        { type: 'media', x: 0, y: 0, w: 4, h: 2 },
        { type: 'status', x: 0, y: 2, w: 4, h: 4 },
        { type: 'volume', x: 0, y: 6, w: 4, h: 1 },
        { type: 'control', x: 0, y: 7, w: 4, h: 3 },
        { type: 'power', x: 0, y: 10, w: 4, h: 1 }
    ];
}

function cloneLayout(widgets) {
    return (widgets || []).map(w => ({ ...w }));
}

function currentDevice() {
    if (currentDeviceIndex === null) return null;
    return getDevices()[currentDeviceIndex] || null;
}

function panelDeviceKey() {
    const d = currentDevice();
    return d ? `${d.ip}:${d.port}` : null;
}

function loadPanelStore() {
    let store = null;
    try { store = JSON.parse(localStorage.getItem(PANEL_LAYOUT_KEY) || 'null'); } catch {}
    if (!store || !store.global || !Array.isArray(store.global.widgets)) {
        store = { version: 1, global: { widgets: defaultPanelWidgets() }, devices: {} };
    }
    if (!store.devices || typeof store.devices !== 'object') store.devices = {};
    return store;
}

function savePanelStore(store) {
    localStorage.setItem(PANEL_LAYOUT_KEY, JSON.stringify(store));
}

function normalizeWidgets(widgets) {
    const out = [];
    (Array.isArray(widgets) ? widgets : []).forEach(raw => {
        const def = WIDGET_DEFS[raw?.type];
        if (!def || out.some(w => w.type === raw.type)) return;
        const w = Math.max(def.minW, Math.min(4, parseInt(raw.w) || def.defW));
        const h = Math.max(def.minH, Math.min(20, parseInt(raw.h) || def.defH));
        const x = Math.max(0, Math.min(PANEL_COLS - w, parseInt(raw.x) || 0));
        const y = Math.max(0, parseInt(raw.y) || 0);
        out.push({ type: raw.type, x, y, w, h });
    });
    return out;
}

function getEffectiveWidgets() {
    const store = loadPanelStore();
    const key = panelDeviceKey();
    if (key && store.devices[key] && Array.isArray(store.devices[key].widgets)) {
        return normalizeWidgets(store.devices[key].widgets);
    }
    return normalizeWidgets(store.global.widgets);
}

function persistWidgets(scope, widgets) {
    const store = loadPanelStore();
    const key = panelDeviceKey();
    if (scope === 'device' && key) {
        store.devices[key] = { widgets: cloneLayout(widgets), updated: Date.now() };
    } else {
        store.global = { widgets: cloneLayout(widgets) };
        store.devices = {};
    }
    savePanelStore(store);
}

function overlaps(a, b) {
    return a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
}

function findFreeSpot(widgets, w, h) {
    for (let y = 0; y < 200; y++) {
        for (let x = 0; x <= PANEL_COLS - w; x++) {
            const cand = { x, y, w, h };
            if (!widgets.some(other => overlaps(cand, other))) return { x, y };
        }
    }
    return { x: 0, y: 0 };
}

function resolveCollisions(widgets, fixedType) {
    const fixed = widgets.find(w => w.type === fixedType);
    const others = widgets
        .filter(w => w.type !== fixedType)
        .sort((a, b) => a.y - b.y || a.x - b.x);
    const placed = fixed ? [fixed] : [];
    others.forEach(w => {
        let guard = 0;
        while (placed.some(p => overlaps(w, p)) && guard++ < 300) w.y++;
        placed.push(w);
    });
    widgets.sort((a, b) => a.y - b.y || a.x - b.x);
    return widgets;
}

function compactWidgets(widgets) {
    const placed = [];
    [...widgets].sort((a, b) => a.y - b.y || a.x - b.x).forEach(w => {
        let y = Math.max(0, w.y);
        while (y > 0 && !placed.some(p => overlaps({ ...w, y: y - 1 }, p))) y--;
        w.y = y;
        placed.push(w);
    });
    widgets.sort((a, b) => a.y - b.y || a.x - b.x);
    return widgets;
}

function capturePanelRects() {
    const rects = new Map();
    document.querySelectorAll('#panelGrid .widget').forEach(el => {
        if (el.style.display !== 'none') rects.set(el.dataset.widget, el.getBoundingClientRect());
    });
    return rects;
}

function animatePanelReflow(before) {
    if (!before || !before.size) return;
    requestAnimationFrame(() => {
        document.querySelectorAll('#panelGrid .widget').forEach(el => {
            const prev = before.get(el.dataset.widget);
            if (!prev || el.style.display === 'none') return;
            const now = el.getBoundingClientRect();
            const dx = prev.left - now.left;
            const dy = prev.top - now.top;
            if (Math.abs(dx) < 1 && Math.abs(dy) < 1) return;
            el.animate(
                [{ transform: `translate(${dx}px, ${dy}px)` }, { transform: 'translate(0, 0)' }],
                { duration: 320, easing: 'cubic-bezier(.16,1,.3,1)' }
            );
        });
    });
}

function ensureWidgetChrome() {
    document.querySelectorAll('#panelGrid .widget').forEach(widget => {
        if (!widget.querySelector('.widget-grip')) {
            const grip = document.createElement('button');
            grip.className = 'widget-grip';
            grip.setAttribute('aria-label', 'Arrastar bloco');
            grip.innerHTML = '<i class="ph-light ph-dots-six-vertical"></i>';
            const resize = document.createElement('span');
            resize.className = 'widget-resize';
            resize.setAttribute('aria-hidden', 'true');
            widget.appendChild(grip);
            widget.appendChild(resize);
        }
    });
}

function renderPanelLayout() {
    const grid = document.getElementById('panelGrid');
    if (!grid) return;
    ensureWidgetChrome();
    document.querySelectorAll('#panelGrid .widget').forEach(widget => {
        const type = widget.dataset.widget;
        const cfg = panelLayout.find(w => w.type === type);
        if (!cfg) {
            widget.style.display = 'none';
            return;
        }
        widget.style.display = '';
        widget.style.gridColumn = `${cfg.x + 1} / span ${cfg.w}`;
        widget.style.gridRow = `${cfg.y + 1} / span ${cfg.h}`;
        widget.classList.toggle('selected', panelSelected === type);
    });
    renderPinnedGrid();
    renderMiniWidgets();
    updateEditorUI();
}

function enterPanelEdit(globalOnly = false) {
    const page = document.getElementById('devicePage');
    if (!page.classList.contains('open')) {
        const devices = getDevices();
        if (!devices.length) { showToast('Adicione um PC primeiro', 'error'); return; }
        let idx = currentDeviceIndex !== null ? currentDeviceIndex : devices.findIndex(x => x.online);
        if (idx < 0 || !devices[idx]) idx = devices.findIndex(x => x.online);
        if (idx < 0) idx = 0;
        closePanelMenu();
        openDevicePage(idx);
        if (!currentDevice()) return;
        globalOnly = true;
    }
    panelEditMode = true;
    panelScope = globalOnly ? 'global' : 'device';
    panelLayout = panelScope === 'global'
        ? normalizeWidgets(loadPanelStore().global.widgets)
        : getEffectiveWidgets();
    renderPanelLayout();
    page.classList.add('editing');
    haptic(18);
}

function exitPanelEdit() {
    if (!panelEditMode) return;
    compactWidgets(panelLayout);
    persistWidgets(panelScope, panelLayout);
    panelEditMode = false;
    panelSelected = null;
    document.getElementById('devicePage').classList.remove('editing');
    panelLayout = getEffectiveWidgets();
    renderPanelLayout();
    showToast('Layout salvo', 'success');
}

function setPanelScope(scope) {
    panelScope = scope;
    if (scope === 'global') {
        panelLayout = normalizeWidgets(loadPanelStore().global.widgets);
    } else {
        panelLayout = getEffectiveWidgets();
    }
    panelSelected = null;
    renderPanelLayout();
    haptic(8);
}

function updateEditorUI() {
    const deviceBtn = document.getElementById('scopeDeviceBtn');
    const allBtn = document.getElementById('scopeAllBtn');
    if (deviceBtn) deviceBtn.classList.toggle('active', panelScope === 'device');
    if (allBtn) allBtn.classList.toggle('active', panelScope === 'global');
    const page = document.getElementById('devicePage');
    if (page) page.classList.toggle('editing', panelEditMode);
}

function resetPanelLayout() {
    showConfirmDialog('Restaurar o layout?', panelScope === 'global'
        ? 'Voltar ao painel padrão em todos os PCs?'
        : 'Voltar ao painel padrão neste PC?', () => {
        const store = loadPanelStore();
        if (panelScope === 'device' && panelDeviceKey()) delete store.devices[panelDeviceKey()];
        else { store.global = { widgets: defaultPanelWidgets() }; store.devices = {}; }
        savePanelStore(store);
        panelLayout = panelScope === 'global' ? normalizeWidgets(store.global.widgets) : getEffectiveWidgets();
        panelSelected = null;
        renderPanelLayout();
        renderPanelMenu();
        showToast('Layout restaurado', 'success');
    });
}

function addWidget(type) {
    const def = WIDGET_DEFS[type];
    if (!def || panelLayout.some(w => w.type === type)) return;
    const before = capturePanelRects();
    const spot = findFreeSpot(panelLayout, def.defW, def.defH);
    panelLayout.push({ type, x: spot.x, y: spot.y, w: def.defW, h: def.defH });
    compactWidgets(panelLayout);
    persistWidgets(panelEditMode ? panelScope : (panelDeviceKey() ? 'device' : 'global'), panelLayout);
    renderPanelLayout();
    animatePanelReflow(before);
}

function removeWidget(type) {
    if (panelLayout.length <= 1) { showToast('Mantenha pelo menos um bloco', 'error'); return; }
    const before = capturePanelRects();
    panelLayout = panelLayout.filter(w => w.type !== type);
    compactWidgets(panelLayout);
    persistWidgets(panelEditMode ? panelScope : (panelDeviceKey() ? 'device' : 'global'), panelLayout);
    renderPanelLayout();
    animatePanelReflow(before);
}

function toggleWidget(type, enabled) {
    if (enabled) addWidget(type);
    else removeWidget(type);
    if (panelTab === 'blocks') renderPanelMenu();
    haptic(8);
}

/* ---------- drag & resize ---------- */

function startWidgetDrag(type, ev) {
    const widget = document.querySelector(`#panelGrid .widget[data-widget="${type}"]`);
    const grid = document.getElementById('panelGrid');
    if (!widget || !grid) return;
    const cfg = panelLayout.find(w => w.type === type);
    if (!cfg) return;
    const rect = widget.getBoundingClientRect();
    const gridRect = grid.getBoundingClientRect();
    const cellW = (gridRect.width - PANEL_GAP * (PANEL_COLS - 1)) / PANEL_COLS;
    const pitchX = cellW + PANEL_GAP;
    const pitchY = PANEL_ROW_H + PANEL_GAP;
    const ghost = document.createElement('div');
    ghost.className = 'drag-ghost';
    ghost.style.width = rect.width + 'px';
    ghost.style.height = rect.height + 'px';
    ghost.style.left = rect.left + 'px';
    ghost.style.top = rect.top + 'px';
    document.body.appendChild(ghost);
    widget.classList.add('dragging');
    panelDragState = { type, offsetX: ev.clientX - rect.left, offsetY: ev.clientY - rect.top, ghost, grid, gridRect, pitchX, pitchY, targetX: cfg.x, targetY: cfg.y, cfg };

    const move = e => dragMove(e);
    const up = () => {
        document.removeEventListener('pointermove', move);
        document.removeEventListener('pointerup', up);
        finishDrag();
    };
    document.addEventListener('pointermove', move);
    document.addEventListener('pointerup', up, { once: true });
}

function dragMove(e) {
    const s = panelDragState;
    if (!s) return;
    const left = e.clientX - s.offsetX;
    const top = e.clientY - s.offsetY;
    s.ghost.style.left = left + 'px';
    s.ghost.style.top = top + 'px';
    const x = Math.round((left - s.gridRect.left) / s.pitchX);
    const y = Math.round((top - s.gridRect.top) / s.pitchY);
    s.targetX = Math.max(0, Math.min(PANEL_COLS - s.cfg.w, x));
    s.targetY = Math.max(0, y);
}

function finishDrag() {
    const s = panelDragState;
    if (!s) return;
    const before = capturePanelRects();
    s.ghost.classList.add('drop');
    setTimeout(() => s.ghost.remove(), 170);
    const widget = document.querySelector(`#panelGrid .widget[data-widget="${s.type}"]`);
    if (widget) widget.classList.remove('dragging');
    s.cfg.x = s.targetX;
    s.cfg.y = s.targetY;
    resolveCollisions(panelLayout, s.type);
    compactWidgets(panelLayout);
    panelDragState = null;
    persistWidgets(panelScope, panelLayout);
    renderPanelLayout();
    animatePanelReflow(before);
    haptic(10);
}

function startWidgetResize(type, ev) {
    const widget = document.querySelector(`#panelGrid .widget[data-widget="${type}"]`);
    const grid = document.getElementById('panelGrid');
    if (!widget || !grid) return;
    const cfg = panelLayout.find(w => w.type === type);
    if (!cfg) return;
    const def = WIDGET_DEFS[type];
    const gridRect = grid.getBoundingClientRect();
    const cellW = (gridRect.width - PANEL_GAP * (PANEL_COLS - 1)) / PANEL_COLS;
    const pitchX = cellW + PANEL_GAP;
    const pitchY = PANEL_ROW_H + PANEL_GAP;
    const rect = widget.getBoundingClientRect();
    panelDragState = { type, resize: true, startX: ev.clientX, startY: ev.clientY, startW: rect.width, startH: rect.height, def, cfg, pitchX, pitchY };

    const move = e => {
        const s = panelDragState;
        if (!s) return;
        const wRaw = s.startW + (e.clientX - s.startX);
        const hRaw = s.startH + (e.clientY - s.startY);
        const w = Math.max(s.def.minW, Math.min(PANEL_COLS - s.cfg.x, Math.round((wRaw + PANEL_GAP) / s.pitchX)));
        const h = Math.max(s.def.minH, Math.min(20, Math.round((hRaw + PANEL_GAP) / s.pitchY)));
        s.cfg.w = w;
        s.cfg.h = h;
        widget.style.gridColumn = `${s.cfg.x + 1} / span ${w}`;
        widget.style.gridRow = `${s.cfg.y + 1} / span ${h}`;
    };
    const up = () => {
        document.removeEventListener('pointermove', move);
        document.removeEventListener('pointerup', up);
        const s = panelDragState;
        panelDragState = null;
        if (s) {
            const before = capturePanelRects();
            resolveCollisions(panelLayout, s.type);
            compactWidgets(panelLayout);
            persistWidgets(panelScope, panelLayout);
            renderPanelLayout();
            animatePanelReflow(before);
            haptic(10);
        }
    };
    document.addEventListener('pointermove', move);
    document.addEventListener('pointerup', up, { once: true });
}

function setupPanelInteractions() {
    const grid = document.getElementById('panelGrid');
    if (!grid || grid.dataset.ready) return;
    grid.dataset.ready = '1';
    grid.addEventListener('pointerdown', ev => {
        const widget = ev.target.closest('.widget');
        if (!widget) return;
        const type = widget.dataset.widget;
        if (ev.target.closest('.widget-resize')) {
            ev.preventDefault();
            panelSelected = type;
            renderPanelLayout();
            startWidgetResize(type, ev);
            return;
        }
        if (panelEditMode) {
            if (ev.target.closest('.widget-grip')) {
                ev.preventDefault();
                panelSelected = type;
                renderPanelLayout();
                startWidgetDrag(type, ev);
            } else {
                panelSelected = type;
                renderPanelLayout();
            }
            return;
        }
        if (ev.target.closest('button, input, select, textarea, a')) return;
        const startX = ev.clientX;
        const startY = ev.clientY;
        let timer = setTimeout(() => {
            if (panelEditMode) return;
            panelSelected = type;
            enterPanelEdit();
            startWidgetDrag(type, ev);
            haptic(20);
        }, 430);
        const move = e => {
            if (Math.hypot(e.clientX - startX, e.clientY - startY) > 8) cancel();
        };
        const cancel = () => {
            clearTimeout(timer);
            document.removeEventListener('pointermove', move);
            document.removeEventListener('pointerup', cancel);
        };
        document.addEventListener('pointermove', move);
        document.addEventListener('pointerup', cancel, { once: true });
    });
}

/* ---------- pins ---------- */

function getPins() {
    const key = panelDeviceKey();
    if (!key) return [];
    let store = {};
    try { store = JSON.parse(localStorage.getItem(PANEL_PINS_KEY) || '{}'); } catch {}
    if (!Array.isArray(store[key])) {
        let migrated = null;
        try {
            const old = JSON.parse(localStorage.getItem('neoshell_quick_actions') || 'null');
            if (old && Array.isArray(old.order)) {
                migrated = old.order
                    .filter(id => !(old.hidden || []).includes(id) && QUICK_ACTIONS.some(a => a.id === id))
                    .map(id => ({ type: 'action', id }));
            }
        } catch {}
        store[key] = migrated && migrated.length
            ? migrated
            : QUICK_ACTIONS.map(a => ({ type: 'action', id: a.id }));
        localStorage.setItem(PANEL_PINS_KEY, JSON.stringify(store));
    }
    return store[key].filter(p => p && p.type && p.id).slice(0, PANEL_MAX_PINS);
}

function savePins(pins) {
    const key = panelDeviceKey();
    if (!key) return;
    let store = {};
    try { store = JSON.parse(localStorage.getItem(PANEL_PINS_KEY) || '{}'); } catch {}
    store[key] = pins.slice(0, PANEL_MAX_PINS);
    localStorage.setItem(PANEL_PINS_KEY, JSON.stringify(store));
}

function commandIconHtml(icon) {
    const val = icon || 'lightning';
    return /^[a-z0-9-]+$/.test(val) ? `<i class="ph-light ph-${val}"></i>` : val;
}

function resolvePin(pin, index) {
    if (pin.type === 'action') {
        const a = quickActions().find(x => x.id === pin.id);
        if (!a) return null;
        return { index, type: 'action', id: a.id, label: a.label, icon: `<i class="ph-light ph-${a.icon}"></i>` };
    }
    if (pin.type === 'command') {
        const d = currentDevice();
        if (!d) return null;
        const cmd = getCommands(d.ip).find(c => c.id === pin.id);
        if (!cmd) return null;
        return { index, type: 'command', id: cmd.id, label: cmd.name, icon: commandIconHtml(cmd.icon) };
    }
    if (pin.type === 'app') {
        const d = currentDevice();
        const apps = (panelAppsCache && d && panelAppsCache.ip === d.ip && panelAppsCache.apps) || allApps || [];
        const app = apps.find(a => (a.file || a.path || a.name) === pin.id);
        return { index, type: 'app', id: pin.id, label: app ? (app.name || app.title || app.file) : (pin.name || pin.id), icon: '<i class="ph-light ph-app-window"></i>' };
    }
    return null;
}

function renderPinnedGrid() {
    const grid = document.getElementById('actionGrid');
    if (!grid) return;
    if (!currentDevice()) { grid.innerHTML = ''; return; }
    const pins = getPins();
    const items = pins.map((p, i) => resolvePin(p, i)).filter(Boolean);
    if (!items.length) {
        grid.innerHTML = `<button class="pm-empty" style="grid-column:1/-1" onclick="openPanelMenu('pins')"><i class="ph-light ph-plus"></i>Adicione atalhos</button>`;
        return;
    }
    grid.innerHTML = items.map(item => `
        <button class="action" onclick="runPinAt(${item.index})">
            ${item.icon}<span>${escapeHtml(item.label)}</span>
        </button>`).join('');
}

function quickActions() {
    return currentDevice()?.system === 'linux'
        ? QUICK_ACTIONS.map(a => ({ ...a, ...LINUX_ACTIONS[a.id] }))
        : QUICK_ACTIONS;
}

function renderQuickActionGrid() { renderPinnedGrid(); }

function runQuickAction(id) {
    if (currentDeviceIndex === null) return;
    haptic(10);
    if (id === 'browser') { openBrowserDialog(); return; }
    if (id === 'apps') { openAppsPage(); return; }
    if (id === 'commands') { openCommandsPage(); return; }
    if (id === 'edit') { openEditDialog(); return; }
    sendCmd(id);
}

function runPinAt(index) {
    const pins = getPins();
    const pin = pins[index];
    if (!pin) return;
    haptic(10);
    if (pin.type === 'action') { runQuickAction(pin.id); return; }
    if (pin.type === 'command') {
        const d = currentDevice();
        if (!d) return;
        const cmd = getCommands(d.ip).find(c => c.id === pin.id);
        if (!cmd) { showToast('Comando não encontrado', 'error'); return; }
        if (cmd.confirm) showConfirmDialog('Executar o comando?', cmd.name, () => executeCustomCommand(cmd));
        else executeCustomCommand(cmd);
        return;
    }
    if (pin.type === 'app') runApp(pin.id);
}

function togglePin(type, id, enabled, name) {
    const pins = getPins();
    const exists = pins.findIndex(p => p.type === type && p.id === id);
    if (enabled) {
        if (exists !== -1) return;
        if (pins.length >= PANEL_MAX_PINS) {
            showToast(`Limite de ${PANEL_MAX_PINS} atalhos`, 'error');
            renderPanelMenu();
            return;
        }
        const item = { type, id };
        if (type === 'app') {
            const app = (panelAppsCache?.apps || allApps || []).find(a => (a.file || a.path || a.name) === id);
            if (app) item.name = app.name || app.title || id;
        }
        if (name) item.name = name;
        pins.push(item);
    } else {
        if (exists === -1) return;
        pins.splice(exists, 1);
    }
    savePins(pins);
    renderPinnedGrid();
    renderMiniWidgets();
    renderPanelMenu();
    haptic(8);
}

function togglePinApp(index, enabled) {
    const app = (window.__pmApps || [])[index];
    if (!app) return;
    const file = app.file || app.path || app.name;
    togglePin('app', file, enabled, app.name || app.title || file);
}

function movePin(index, delta) {
    const pins = getPins();
    const j = index + delta;
    if (index < 0 || j < 0 || j >= pins.length) return;
    [pins[index], pins[j]] = [pins[j], pins[index]];
    savePins(pins);
    renderPinnedGrid();
    renderMiniWidgets();
    renderPanelMenu();
    haptic(8);
}

function unpinAt(index) {
    const pins = getPins();
    if (!pins[index]) return;
    pins.splice(index, 1);
    savePins(pins);
    renderPinnedGrid();
    renderMiniWidgets();
    renderPanelMenu();
}

function renderMiniWidgets() {
    const d = currentDevice();
    const pins = d ? getPins() : [];
    const miniCommands = document.getElementById('miniCommands');
    const miniApps = document.getElementById('miniApps');
    if (miniCommands) {
        const items = pins.map((p, i) => ({ p, i })).filter(x => x.p.type === 'command').slice(0, 4);
        miniCommands.innerHTML = items.length
            ? items.map(({ p, i }) => {
                const r = resolvePin(p, i);
                return r ? `<button class="mini-tile" onclick="runPinAt(${i})">${r.icon}<span>${escapeHtml(r.label)}</span></button>` : '';
            }).join('')
            : `<div class="mini-empty">Fixe comandos em “Controles”</div>`;
    }
    if (miniApps) {
        const items = pins.map((p, i) => ({ p, i })).filter(x => x.p.type === 'app').slice(0, 4);
        miniApps.innerHTML = items.length
            ? items.map(({ p, i }) => {
                const r = resolvePin(p, i);
                return r ? `<button class="mini-tile" onclick="runPinAt(${i})">${r.icon}<span>${escapeHtml(r.label)}</span></button>` : '';
            }).join('')
            : `<div class="mini-empty">Fixe aplicativos em “Controles”</div>`;
    }
}

/* ---------- panel menu ---------- */

function openPanelMenu(tab = 'blocks') {
    if (!panelEditMode) {
        panelLayout = currentDevice()
            ? getEffectiveWidgets()
            : normalizeWidgets(loadPanelStore().global.widgets);
    }
    panelTab = tab;
    renderPanelMenu();
    document.getElementById('panelMenuOverlay').classList.add('open');
    if (tab === 'pins' && currentDevice()) loadPanelApps();
}

function openQuickActionsSheet() { openPanelMenu('pins'); }

function closePanelMenu() {
    document.getElementById('panelMenuOverlay').classList.remove('open');
}

function closeQuickActionsSheet() { closePanelMenu(); }

function setPanelTab(tab) {
    panelTab = tab;
    renderPanelMenu();
    if (tab === 'pins' && currentDevice()) loadPanelApps();
    haptic(8);
}

function renderPanelMenu() {
    const body = document.getElementById('panelMenuBody');
    const sub = document.getElementById('panelMenuSub');
    if (!body) return;
    const d = currentDevice();
    if (sub) sub.textContent = d ? d.name || 'PC' : 'Todos os PCs';
    const blocksTab = document.getElementById('panelTabBlocks');
    const pinsTab = document.getElementById('panelTabPins');
    if (blocksTab) blocksTab.classList.toggle('active', panelTab === 'blocks');
    if (pinsTab) pinsTab.classList.toggle('active', panelTab === 'pins');
    body.innerHTML = panelTab === 'blocks' ? renderBlocksTab(d) : renderPinsTab(d);
}

function renderBlocksTab(d) {
    const items = Object.entries(WIDGET_DEFS).map(([type, def]) => {
        const on = panelLayout.some(w => w.type === type);
        return `
        <div class="pm-row">
            <span class="pm-ico"><i class="ph-light ph-${def.icon}"></i></span>
            <span class="pm-name">${def.label}<small>${def.desc}</small></span>
            <label class="switch"><input type="checkbox" ${on ? 'checked' : ''} onchange="toggleWidget('${type}', this.checked)"><i></i></label>
        </div>`;
    }).join('');
    return `
        <div class="pm-head-actions">
            <button class="btn-mini" onclick="closePanelMenu(); enterPanelEdit()"><i class="ph-light ph-pencil-simple"></i> Editar layout</button>
        </div>
        <div class="pm-hint">Tocar e segurar um bloco também abre o editor. Arraste o canto para mudar o tamanho.</div>
        <div class="pm-list">${items}</div>`;
}

function renderPinsTab(d) {
    if (!d) return `<div class="pm-empty"><i class="ph-light ph-desktop"></i>Abra um PC para configurar os atalhos</div>`;
    const pins = getPins();
    const pinnedRows = pins.length ? pins.map((p, i) => {
        const r = resolvePin(p, i);
        if (!r) return '';
        return `
        <div class="pm-row" data-search="${escapeHtml(r.label.toLowerCase())}">
            <span class="pm-ico">${r.icon}</span>
            <span class="pm-name">${escapeHtml(r.label)}<small>${p.type === 'action' ? 'Ação' : p.type === 'command' ? 'Comando' : 'Aplicativo'}</small></span>
            <span class="pm-move">
                <button onclick="movePin(${i},-1)" ${i === 0 ? 'disabled' : ''} aria-label="Subir"><i class="ph-light ph-caret-up"></i></button>
                <button onclick="movePin(${i},1)" ${i === pins.length - 1 ? 'disabled' : ''} aria-label="Descer"><i class="ph-light ph-caret-down"></i></button>
                <button onclick="unpinAt(${i})" aria-label="Remover"><i class="ph-light ph-x"></i></button>
            </span>
        </div>`;
    }).join('') : `<div class="pm-empty">Ainda está vazio. Ative os atalhos abaixo.</div>`;

    const actionRows = quickActions().map(a => {
        const on = pins.some(p => p.type === 'action' && p.id === a.id);
        return `
        <div class="pm-row" data-search="${escapeHtml(a.label.toLowerCase())}">
            <span class="pm-ico"><i class="ph-light ph-${a.icon}"></i></span>
            <span class="pm-name">${a.label}<small>${a.desc}</small></span>
            <label class="switch"><input type="checkbox" ${on ? 'checked' : ''} onchange="togglePin('action','${a.id}',this.checked)"><i></i></label>
        </div>`;
    }).join('');

    const commands = getCommands(d.ip);
    const commandRows = commands.length ? commands.map(cmd => {
        const on = pins.some(p => p.type === 'command' && p.id === cmd.id);
        return `
        <div class="pm-row" data-search="${escapeHtml(String(cmd.name).toLowerCase())}">
            <span class="pm-ico">${commandIconHtml(cmd.icon)}</span>
            <span class="pm-name">${escapeHtml(cmd.name)}<small>${escapeHtml(cmd.commands[0] || '')}</small></span>
            <label class="switch"><input type="checkbox" ${on ? 'checked' : ''} onchange="togglePin('command','${cmd.id}',this.checked)"><i></i></label>
        </div>`;
    }).join('') : `<div class="pm-empty">Você ainda não tem comandos. Crie na página “Comandos”.</div>`;

    let appsHtml = '';
    if (panelAppsLoading) {
        appsHtml = `<div class="pm-empty">Carregando aplicativos…</div>`;
    } else if (panelAppsError) {
        appsHtml = `<div class="pm-empty">Não foi possível carregar os aplicativos<br><button class="pm-add" onclick="loadPanelApps(true)">Tentar de novo</button></div>`;
    } else if (panelAppsCache && panelAppsCache.apps.length) {
        window.__pmApps = panelAppsCache.apps;
        appsHtml = panelAppsCache.apps.map((app, idx) => {
            const file = app.file || app.path || app.name;
            const name = app.name || app.title || file;
            const on = pins.some(p => p.type === 'app' && p.id === file);
            return `
            <div class="pm-row" data-search="${escapeHtml(String(name).toLowerCase())}">
                <span class="pm-ico"><i class="ph-light ph-app-window"></i></span>
                <span class="pm-name">${escapeHtml(name)}<small>${escapeHtml(file)}</small></span>
                <label class="switch"><input type="checkbox" ${on ? 'checked' : ''} onchange="togglePinApp(${idx},this.checked)"><i></i></label>
            </div>`;
        }).join('');
    } else {
        appsHtml = `<div class="pm-empty">Nenhum aplicativo encontrado ou PC offline</div>`;
    }

    return `
        <div class="search-field"><i class="ph-light ph-magnifying-glass"></i><input type="text" id="pinSearch" placeholder="Buscar atalhos" oninput="filterPanelItems(this.value)" /></div>
        <div class="pm-section">No painel · ${pins.length}/${PANEL_MAX_PINS}</div>
        <div class="pm-list">${pinnedRows}</div>
        <div class="pm-section">Ações</div>
        <div class="pm-list">${actionRows}</div>
        <div class="pm-section">Meus comandos</div>
        <div class="pm-list">${commandRows}</div>
        <div class="pm-section">Aplicativos</div>
        <div class="pm-list">${appsHtml}</div>`;
}

function filterPanelItems(query) {
    const q = (query || '').trim().toLowerCase();
    document.querySelectorAll('#panelMenuBody .pm-row').forEach(row => {
        row.style.display = !q || (row.dataset.search || '').includes(q) ? '' : 'none';
    });
}

async function loadPanelApps(force = false) {
    const d = currentDevice();
    if (!d) return;
    if (panelAppsLoading) return;
    if (!force && panelAppsCache && panelAppsCache.ip === d.ip) return;
    panelAppsLoading = true;
    panelAppsError = false;
    if (panelTab === 'pins') renderPanelMenu();
    try {
        const res = await fetch(`http://${d.ip}:${d.port}/api/apps?key=${encodeURIComponent(d.key)}`, { signal: AbortSignal.timeout(8000) });
        const data = await res.json();
        let apps = [];
        if (Array.isArray(data)) apps = data;
        else if (data.apps) apps = data.apps;
        else if (data.data) apps = data.data;
        else if (data.list) apps = data.list;
        panelAppsCache = { ip: d.ip, apps };
        allApps = apps;
    } catch {
        panelAppsError = true;
    } finally {
        panelAppsLoading = false;
        if (document.getElementById('panelMenuOverlay')?.classList.contains('open') && panelTab === 'pins') renderPanelMenu();
        renderMiniWidgets();
    }
}

function resetPanelConfig() {
    showConfirmDialog('Restaurar o painel?', 'Voltar ao layout e aos atalhos padrão?', () => {
        const store = loadPanelStore();
        const key = panelDeviceKey();
        if (key) {
            delete store.devices[key];
            let pins = {};
            try { pins = JSON.parse(localStorage.getItem(PANEL_PINS_KEY) || '{}'); } catch {}
            delete pins[key];
            localStorage.setItem(PANEL_PINS_KEY, JSON.stringify(pins));
        } else {
            store.global = { widgets: defaultPanelWidgets() };
            store.devices = {};
            localStorage.removeItem(PANEL_PINS_KEY);
        }
        savePanelStore(store);
        panelLayout = getEffectiveWidgets();
        renderPanelLayout();
        renderPanelMenu();
        showToast('Painel restaurado', 'success');
    });
}

function resetQuickActions() { resetPanelConfig(); }

/* ---------- hero tilt ---------- */

function setupHeroTilt() {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const hero = document.querySelector('.hero');
    if (!hero || hero.dataset.tiltReady) return;
    hero.dataset.tiltReady = '1';
    const glow = hero.querySelector('.hero-glow');
    let raf = null;
    const apply = (e, active) => {
        if (raf) cancelAnimationFrame(raf);
        raf = requestAnimationFrame(() => {
            const r = hero.getBoundingClientRect();
            const px = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
            const py = Math.max(0, Math.min(1, (e.clientY - r.top) / r.height));
            if (glow) {
                glow.style.setProperty('--gx', `${px * 100}%`);
                glow.style.setProperty('--gy', `${py * 100}%`);
            }
            if (active) {
                hero.style.setProperty('--ry', `${(px - .5) * 8}deg`);
                hero.style.setProperty('--rx', `${(0.5 - py) * 6}deg`);
            } else {
                hero.style.setProperty('--ry', '0deg');
                hero.style.setProperty('--rx', '0deg');
            }
        });
    };
    hero.addEventListener('pointerdown', e => apply(e, true));
    hero.addEventListener('pointermove', e => { if (e.pressure > 0 || e.buttons) apply(e, true); else apply(e, false); });
    hero.addEventListener('pointerup', e => apply(e, false));
    hero.addEventListener('pointercancel', e => apply(e, false));
    hero.addEventListener('pointerleave', e => apply(e, false));
}

function startAutoCheck() {
    if (checkTimer) clearInterval(checkTimer);
    checkAllDevices();
    checkTimer = setInterval(checkAllDevices, 8000);
}

function refreshAll() {
    showToast('Atualizando…');
    checkAllDevices();
}


// ============================================================
// ADICIONAR PC
// ============================================================

function openAddMenu() { document.getElementById('addMenuOverlay').classList.add('open'); }
function closeAddMenu() { document.getElementById('addMenuOverlay').classList.remove('open'); }

async function scanQR() {
    try {
        if (window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.CapacitorBarcodeScanner) {
            const result = await window.Capacitor.Plugins.CapacitorBarcodeScanner.scanBarcode({
                hint: 0, scanInstructions: 'Aponte para o QR Code', cameraDirection: 0
            });
            if (result && result.ScanResult) handleQRData(result.ScanResult);
        } else {
            const data = prompt('Digite os dados:\nNEOSHELL://IP:PORTA?key=CHAVE', 'NEOSHELL://192.168.0.10:8000?key=123');
            if (data) handleQRData(data);
        }
    } catch (e) { showToast('Leitura cancelada', 'error'); }
}

function handleQRData(data) {
    try {
        const match = data.match(/NEOSHELL:\/\/([^:]+):(\d+)\?key=(.+)/);
        if (!match) { showToast('QR Code inválido', 'error'); return; }
        addDeviceFromQR(match[1], parseInt(match[2]), match[3]);
    } catch (e) { showToast('Erro ao ler o QR Code', 'error'); }
}

async function addDeviceFromQR(ip, port, key) {
    const devices = getDevices();
    const existingIndex = devices.findIndex(d => d.ip === ip);
    if (existingIndex !== -1) {
        const existing = devices[existingIndex];
        showConfirmDialog('PC já cadastrado', `"${existing.name}" já está na lista. Atualizar os dados?`, () => {
            existing.port = port; existing.key = key; existing.online = null; existing.ping = null;
            saveDevices(devices); renderDevices();
            showToast('Atualizado', 'success'); checkAllDevices();
        });
        return;
    }
    devices.push({ name: 'Novo PC', ip, port, key, icon: 'desktop', online: null, ping: null, customName: false });
    saveDevices(devices); renderDevices(); showToast('PC adicionado', 'success'); checkAllDevices();
}

function openAddDialog() {
    addDeviceIcon = 'desktop';
    setDeviceIconPicker('add', addDeviceIcon);
    document.getElementById('addDeviceDialog').classList.add('open');
    document.getElementById('addName').value = '';
    document.getElementById('addIp').value = '';
    document.getElementById('addPort').value = '8000';
    document.getElementById('addKey').value = '';
    setTimeout(() => document.getElementById('addIp').focus(), 300);
}

function selectDeviceIcon(el, scope) {
    const icon = el.dataset.icon || 'desktop';
    if (scope === 'add') addDeviceIcon = icon;
    else if (scope === 'edit') editDeviceIcon = icon;
    setDeviceIconPicker(scope, icon);
    haptic(8);
}

function setDeviceIconPicker(scope, icon) {
    const picker = document.getElementById(`${scope}DeviceIconPicker`);
    if (!picker) return;
    picker.querySelectorAll('.icon-option').forEach(o => {
        o.classList.toggle('selected', o.dataset.icon === icon);
    });
}
function closeAddDialog() { document.getElementById('addDeviceDialog').classList.remove('open'); }

async function submitAddDevice() {
    const userTypedName = document.getElementById('addName').value.trim();
    const name = userTypedName || 'Novo PC';
    const ip = document.getElementById('addIp').value.trim();
    const port = parseInt(document.getElementById('addPort').value) || 8000;
    const key = document.getElementById('addKey').value.trim();
    if (!ip) { showToast('Digite o endereço IP', 'error'); return; }
    if (!key) { showToast('Digite a chave', 'error'); return; }
    const devices = getDevices();
    const existingIndex = devices.findIndex(d => d.ip === ip);
    if (existingIndex !== -1) {
        const existing = devices[existingIndex];
        showConfirmDialog('PC já cadastrado', `"${existing.name}" já está na lista. Atualizar os dados?`, () => {
            existing.name = name; existing.port = port; existing.key = key;
            existing.icon = addDeviceIcon;
            existing.online = null; existing.ping = null;
            if (userTypedName) existing.customName = true;
            saveDevices(devices); closeAddDialog(); renderDevices();
            showToast('Atualizado', 'success'); checkAllDevices();
        });
        return;
    }
    devices.push({ name, ip, port, key, icon: addDeviceIcon, online: null, ping: null, customName: !!userTypedName });
    saveDevices(devices); closeAddDialog(); renderDevices();
    showToast('PC adicionado', 'success'); checkAllDevices();
}


// ============================================================
// PÁGINA DO PC
// ============================================================

// --- Pilha de navegação: as páginas abrem sobre a principal, sem acumular ---
const PAGE_STACK = [];
const PAGE_IDS = ['devicePage', 'commandsPage', 'appsPage', 'settingsPage', 'aboutPage'];

function pushPage(id) {
  const el = document.getElementById(id);
  if (!el) return;
  if (PAGE_STACK[PAGE_STACK.length - 1] === id) return;
  PAGE_STACK.push(id);
  el.classList.add('open');
}

function popPage(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove('open');
  const i = PAGE_STACK.lastIndexOf(id);
  if (i !== -1) PAGE_STACK.splice(i, 1);
}

function closeAllPages() {
  closeScreen();
  PAGE_IDS.forEach(id => {
    const el = document.getElementById(id);
    if (el) el.classList.remove('open');
  });
  PAGE_STACK.length = 0;
}

function openDevicePage(index) {
    const d = getDevices()[index];
    if (!d) return;
    closeAllPages();
    currentDeviceIndex = index;
    panelEditMode = false;
    panelSelected = null;
    panelScope = 'device';
    document.getElementById('devicePage').classList.remove('editing');
    panelLayout = getEffectiveWidgets();
    const mediaWidget = document.querySelector('.widget[data-widget="media"]');
    if (mediaWidget) mediaWidget.classList.add('is-empty');
    renderPanelLayout();
    document.getElementById('dpName').textContent = d.name || 'PC';
    updateDevicePageStatus(d);
    resetMonitorChart();
    renderSound();
    pushPage('devicePage');
    startDevicePolling();
}

function updateDevicePageStatus(d) {
    const ping = d.ping ? `${d.ping} ms` : (d.online === false ? 'indisponível' : '...');
    const sub = document.getElementById('dpStatus');
    if (sub) sub.textContent = `${deviceAddress(d)} · ${ping}`;
    const pill = document.getElementById('dpStatusPill');
    const text = document.getElementById('dpStatusText');
    if (pill && text) {
        const state = d.online === true ? 'online' : d.online === false ? 'offline' : '';
        pill.className = 'dp-status-pill ' + state;
        text.textContent = d.online === true ? 'PC disponível' : d.online === false ? 'PC indisponível' : 'Verificando…';
    }
    const nameEl = document.getElementById('dpName');
    if (nameEl) nameEl.textContent = d.name || 'PC';
}

function closeDevicePage() {
    closeScreen();
    if (panelEditMode) exitPanelEdit();
    popPage('devicePage');
    // ao fechar a página do PC, fecha também as páginas filhas
    popPage('commandsPage');
    popPage('appsPage');
    stopDevicePolling();
    currentDeviceIndex = null;
}

function refreshDevicePage() {
    showToast('Atualizando…');
    checkMedia(); checkMonitor(); checkVolume();
}

function startDevicePolling() {
    stopDevicePolling();
    checkMedia(); checkMonitor(); checkVolume();
    devicePollTimer = setInterval(() => { checkMedia(); checkMonitor(); }, 3000);
    volumePollTimer = setInterval(checkVolume, 5000);
}

function stopDevicePolling() {
    if (devicePollTimer) { clearInterval(devicePollTimer); devicePollTimer = null; }
    if (volumePollTimer) { clearInterval(volumePollTimer); volumePollTimer = null; }
}


// ============================================================
// MÍDIA
// ============================================================

async function checkMedia() {
    if (currentDeviceIndex === null) return;
    const d = getDevices()[currentDeviceIndex];
    if (!d) return;
    try {
        const res = await fetch(`http://${d.ip}:${d.port}/api/media/now?key=${encodeURIComponent(d.key)}`, {
            signal: AbortSignal.timeout(3000)
        });
        const data = await res.json();
        const card = document.getElementById('mediaCard');
        const widget = document.querySelector('.widget[data-widget="media"]');
        if (!data.success || !data.title) { if (widget) widget.classList.add('is-empty'); return; }
        if (widget) widget.classList.remove('is-empty');
        document.getElementById('mediaTitle').textContent = data.title;
        document.getElementById('mediaArtist').textContent = data.artist || '—';
        document.getElementById('mediaAlbum').textContent = data.album || '';
        const playBtn = document.querySelector('#mediaPlayBtn i');
        if (playBtn) playBtn.className = data.is_playing ? 'ph-light ph-pause' : 'ph-light ph-play';
        if (data.artwork) {
            card.style.setProperty('--artwork-url', `url(${data.artwork})`);
            card.classList.add('has-artwork');
        } else {
            card.classList.remove('has-artwork');
        }
    } catch {
        const widget = document.querySelector('.widget[data-widget="media"]');
        if (widget) widget.classList.add('is-empty');
    }
}

async function mediaCmd(action) {
    if (currentDeviceIndex === null) return;
    const d = getDevices()[currentDeviceIndex];
    try {
        await fetch(`http://${d.ip}:${d.port}/api/media/${action}?key=${encodeURIComponent(d.key)}`, { method: 'POST' });
        setTimeout(checkMedia, 500);
    } catch {}
}


// ============================================================
// VOLUME
// ============================================================

async function checkVolume() {
    if (currentDeviceIndex === null) return;
    if (volumeDragging) return;
    if (soundOn()) return showVolume({ level: soundVolume(), muted: false });     // com o som no celular, o controle é daqui
    const d = getDevices()[currentDeviceIndex];
    if (!d) return;
    try {
        const res = await fetch(`http://${d.ip}:${d.port}/api/volume/get?key=${encodeURIComponent(d.key)}`, {
            signal: AbortSignal.timeout(3000)
        });
        const data = await res.json();
        if (data.success && !soundOn() && !volumeDragging) showVolume(data);
    } catch {}
}

function showVolume({ level, muted }) {
    document.getElementById('volumeSlider').value = level;
    document.getElementById('volumePercent').textContent = level + '%';
    updateVolumeSliderBackground(level);
    const icon = document.getElementById('volumeIcon');
    if (muted) { icon.className = 'ph-light ph-speaker-slash'; icon.style.color = 'var(--red)'; }
    else if (level === 0) { icon.className = 'ph-light ph-speaker-x'; icon.style.color = 'var(--text-mute)'; }
    else if (level < 50) { icon.className = 'ph-light ph-speaker-low'; icon.style.color = 'var(--amber)'; }
    else { icon.className = 'ph-light ph-speaker-high'; icon.style.color = 'var(--amber)'; }
}

function updateVolumeSliderBackground(value) {
    const slider = document.getElementById('volumeSlider');
    if (!slider) return;
    slider.style.background = `linear-gradient(to right, var(--amber-fill) 0%, var(--amber-fill) ${value}%, rgba(var(--hl),.14) ${value}%, rgba(var(--hl),.14) 100%)`;
}

function onVolumeInput(value) {
    volumeDragging = true;
    document.getElementById('volumePercent').textContent = value + '%';
    updateVolumeSliderBackground(value);
    if (soundOn()) setSoundVolume(value);
}

async function onVolumeChange(value) {
    if (currentDeviceIndex === null) return;
    if (soundOn()) { volumeDragging = false; setSoundVolume(value); return; }
    const d = getDevices()[currentDeviceIndex];
    try {
        await fetch(`http://${d.ip}:${d.port}/api/volume/set?level=${value}&key=${encodeURIComponent(d.key)}`, { method: 'POST' });
    } catch {}
    setTimeout(() => { volumeDragging = false; }, 1500);
}


// ============================================================
// MONITORAMENTO
// ============================================================

async function checkMonitor() {
    if (currentDeviceIndex === null) return;
    const d = getDevices()[currentDeviceIndex];
    if (!d) return;
    try {
        const res = await fetch(`http://${d.ip}:${d.port}/api/monitor?key=${encodeURIComponent(d.key)}`, {
            signal: AbortSignal.timeout(3000)
        });
        const data = await res.json();
        if (data.success) {
            updateMonitorBar('cpu', data.cpu);
            updateMonitorBar('ram', data.ram);
            updateMonitorBar('disk', data.disk);
            const hasGpu = typeof data.gpu === 'number';
            document.getElementById('gpuStat').hidden = !hasGpu;
            document.querySelector('.stat-grid').classList.toggle('has-gpu', hasGpu);
            if (hasGpu) updateMonitorBar('gpu', data.gpu);
            showUsage('ramUsage', 'RAM', data.ram_used, data.ram_total);
            showUsage('vramUsage', 'VRAM', data.vram_used, data.vram_total);
            pushMonitorSample(data.cpu, data.ram);
            showTemp('cpuTemp', data.temp);
            showTemp('gpuTemp', data.gpu_temp);
            document.getElementById('tempRow').hidden = !data.temp && !data.gpu_temp;
        }
    } catch {}
}

// Só aparece a temperatura que o PC informa. Versões anteriores à 2.12.0 não mandam a da GPU.
function showTemp(id, value) {
    const item = document.getElementById(id);
    item.hidden = !value;
    if (!value) return;
    item.querySelector('.stat-value').textContent = `${value} °C`;
    item.querySelector('.stat-fill').style.width = Math.min(value, 100) + '%';
}

// Versões do NeoShell anteriores à 2.8.0 não informam esses valores: a linha some.
function showUsage(id, name, used, total) {
    const line = document.getElementById(id);
    line.hidden = !total;
    if (total) line.innerHTML = `${name} <b>${usageText(used, total)}</b>`;
}

// "1 GB / 16 GB". A janela do PC mostra igual: usage, em NeoShell.py.
function usageText(used, total) {
    const text = (value, digits) => String(Number((value / 1024 ** 3).toFixed(digits))).replace('.', ',');
    return `${text(used, 1)} GB / ${text(total, total >= 2 * 1024 ** 3 ? 0 : 1)} GB`;
}

// Gráfico das últimas 40 leituras (cerca de 2 minutos) do PC aberto.
const CHART_POINTS = 40;
let chartSamples = [];

function resetMonitorChart() {
    chartSamples = [];
    drawMonitorChart();
}

function pushMonitorSample(cpu, ram) {
    chartSamples.push({ cpu, ram });
    if (chartSamples.length > CHART_POINTS) chartSamples.shift();
    drawMonitorChart();
}

function drawMonitorChart() {
    const start = CHART_POINTS - chartSamples.length;
    const line = key => chartSamples
        .map((s, i) => `${i ? 'L' : 'M'}${start + i} ${(98 - s[key] * .96).toFixed(1)}`).join('');
    const cpu = line('cpu');
    document.getElementById('cpuLine').setAttribute('d', cpu);
    document.getElementById('ramLine').setAttribute('d', line('ram'));
    document.getElementById('cpuArea').setAttribute('d', cpu ? `${cpu}L${CHART_POINTS - 1} 100L${start} 100Z` : '');
}

function updateMonitorBar(type, value) {
    const bar = document.getElementById(type + 'Bar');
    const val = document.getElementById(type + 'Value');
    if (!bar || !val) return;
    bar.style.width = value + '%';
    val.textContent = Math.round(value) + '%';
    bar.style.background = getColorForValue(value);
}

function getColorForValue(value) {
    if (value < 75) return 'var(--amber-fill)';
    if (value < 90) return 'var(--orange)';
    return 'var(--red)';
}


// ============================================================
// COMANDOS PADRÃO
// ============================================================

async function sendCmd(action) {
    if (currentDeviceIndex === null) return;
    const d = getDevices()[currentDeviceIndex];
    if (!d) return;
    showToast('Executando…');
    try {
        const res = await fetch(`http://${d.ip}:${d.port}/api/${action}?key=${encodeURIComponent(d.key)}`, {
            method: 'POST', signal: AbortSignal.timeout(5000)
        });
        const data = await res.json();
        if (data.success) showToast('Pronto!', 'success');
        else showToast('Erro', 'error');
    } catch { showToast('Erro de conexão', 'error'); }
}

function sendCmdWithConfirm(action, message) {
    haptic(action === 'shutdown' || action === 'reboot' ? [16, 44, 22] : 14);
    const s = getSettings();
    let need = false;
    if (action === 'shutdown' && s.confirmShutdown !== false) need = true;
    if (action === 'reboot' && s.confirmRestart !== false) need = true;
    if (action === 'sleep' && s.confirmSleep !== false) need = true;
    if (action === 'lock' && s.confirmLock !== false) need = true;
    if (need) showConfirmDialog('Confirmação', message, () => sendCmd(action));
    else sendCmd(action);
}


// ============================================================
// MEUS COMANDOS
// ============================================================

function newCommandId() {
    return `cmd_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`;
}

function getCommands(deviceIp) {
    try {
        const all = JSON.parse(localStorage.getItem('neoshell_commands') || '{}');
        const list = all[deviceIp] || [];
        let changed = false;
        list.forEach(cmd => {
            if (!cmd.id) { cmd.id = newCommandId(); changed = true; }
        });
        if (changed) {
            all[deviceIp] = list;
            localStorage.setItem('neoshell_commands', JSON.stringify(all));
        }
        return list;
    } catch { return []; }
}

function saveCommands(deviceIp, commands) {
    const all = JSON.parse(localStorage.getItem('neoshell_commands') || '{}');
    all[deviceIp] = commands;
    localStorage.setItem('neoshell_commands', JSON.stringify(all));
}

function openCommandsPage() {
    if (currentDeviceIndex === null) return;
    pushPage('commandsPage');
    renderCommands();
}

function closeCommandsPage() {
    popPage('commandsPage');
}

function renderCommands() {
    const list = document.getElementById('commandsList');
    if (currentDeviceIndex === null) return;
    const d = getDevices()[currentDeviceIndex];
    if (!d) return;
    currentCommands = getCommands(d.ip);
    if (currentCommands.length === 0) {
        list.innerHTML = `
            <div class="command-empty">
                <i class="ph-light ph-lightning"></i>
                <p>Nenhum comando<br><br>Toque em <strong>+</strong> para criar</p>
            </div>`;
        return;
    }
    list.innerHTML = currentCommands.map((cmd, i) => {
        const icon = cmd.icon || 'lightning';
        const iconHtml = /^[a-z0-9-]+$/.test(icon)
            ? `<i class="ph-light ph-${icon}"></i>`
            : icon;
        return `
        <div class="command-item" onclick="runCustomCommand(${i})" oncontextmenu="showCommandMenu(event, ${i}); return false;">
            <div class="command-icon">${iconHtml}</div>
            <div class="command-info">
                <div class="command-name">${escapeHtml(cmd.name)}</div>
                <div class="command-preview">${escapeHtml(cmd.commands[0] || '')}</div>
            </div>
            <button class="command-menu-btn" onclick="event.stopPropagation(); showCommandMenu(event, ${i})">
                <i class="ph-light ph-dots-three-vertical"></i>
            </button>
        </div>`;
    }).join('');
}

function filterCommands() {
    const q = document.getElementById('commandsSearch').value.toLowerCase();
    document.querySelectorAll('.command-item').forEach(item => {
        const name = item.querySelector('.command-name')?.textContent?.toLowerCase() || '';
        item.style.display = name.includes(q) ? '' : 'none';
    });
}

function showCommandMenu(event, index) {
    event.preventDefault();
    event.stopPropagation();
    commandMenuIndex = index;
    const cmd = currentCommands[index];
    if (!cmd) return;
    document.getElementById('commandMenuTitle').textContent = cmd.name;
    document.getElementById('commandMenu').classList.add('open');
}

function closeCommandMenu() {
    document.getElementById('commandMenu').classList.remove('open');
    commandMenuIndex = null;
}

function menuEditCommand() {
    const idx = commandMenuIndex;
    closeCommandMenu();
    if (idx === null) return;
    setTimeout(() => editCustomCommand(idx), 200);
}

function menuDeleteCommand() {
    const idx = commandMenuIndex;
    closeCommandMenu();
    if (idx === null) return;
    const cmd = currentCommands[idx];
    if (!cmd) return;
    setTimeout(() => {
        showConfirmDialog(
            'Excluir o comando?',
            `Excluir "${cmd.name}"?`,
            () => {
                if (currentDeviceIndex === null) return;
                const d = getDevices()[currentDeviceIndex];
                if (!d) return;
                const allCommands = getCommands(d.ip);
                allCommands.splice(idx, 1);
                saveCommands(d.ip, allCommands);
                const pins = getPins().filter(p => p.type !== 'command' || allCommands.some(c => c.id === p.id));
                savePins(pins);
                renderCommands();
                renderPinnedGrid();
                renderMiniWidgets();
                showToast('Excluído', 'success');
            }
        );
    }, 200);
}

function menuRunCommand() {
    const idx = commandMenuIndex;
    closeCommandMenu();
    if (idx === null) return;
    setTimeout(() => runCustomCommand(idx), 200);
}

function openAddCommandDialog() {
    editingCommandIndex = null;
    selectedCommandIcon = 'lightning';
    document.getElementById('commandDialogTitle').textContent = 'Novo comando';
    document.getElementById('cmdName').value = '';
    document.getElementById('cmdCommands').value = '';
    document.getElementById('cmdConfirm').checked = false;
    showCommandDialog();
}

function editCustomCommand(index) {
    editingCommandIndex = index;
    const cmd = currentCommands[index];
    if (!cmd) return;
    selectedCommandIcon = cmd.icon || 'lightning';
    document.getElementById('commandDialogTitle').textContent = 'Editar comando';
    document.getElementById('cmdName').value = cmd.name;
    document.getElementById('cmdCommands').value = cmd.commands.join('\n');
    document.getElementById('cmdConfirm').checked = cmd.confirm || false;
    showCommandDialog();
}

function showCommandDialog() {
    setCommandIconPicker(selectedCommandIcon);
    document.getElementById('cmdCommands').placeholder = COMMAND_EXAMPLES[currentDevice()?.system || 'windows'];
    document.getElementById('addCommandDialog').classList.add('open');
}

function closeAddCommandDialog() {
    document.getElementById('addCommandDialog').classList.remove('open');
    editingCommandIndex = null;
}

function selectIcon(el) {
    const icon = el.dataset.icon || 'lightning';
    const picker = document.getElementById('iconPicker');
    if (picker) picker.querySelectorAll('.icon-option').forEach(o => o.classList.remove('selected'));
    el.classList.add('selected');
    selectedCommandIcon = icon;
    haptic(8);
}

function setCommandIconPicker(icon) {
    const picker = document.getElementById('iconPicker');
    if (!picker) return;
    picker.querySelectorAll('.icon-option').forEach(o => {
        o.classList.toggle('selected', o.dataset.icon === icon);
    });
}

async function saveCommand() {
    const name = document.getElementById('cmdName').value.trim();
    const commandsText = document.getElementById('cmdCommands').value.trim();
    const confirm = document.getElementById('cmdConfirm').checked;
    if (!name) { showToast('Digite um nome', 'error'); return; }
    if (!commandsText) { showToast('Digite os comandos', 'error'); return; }
    const commands = commandsText.split('\n').map(c => c.trim()).filter(c => c);
    if (currentDeviceIndex === null) return;
    const d = getDevices()[currentDeviceIndex];
    if (!d) return;
    const allCommands = getCommands(d.ip);
    if (editingCommandIndex !== null) {
        const prev = allCommands[editingCommandIndex] || {};
        allCommands[editingCommandIndex] = { ...prev, id: prev.id || newCommandId(), name, icon: selectedCommandIcon, commands, confirm };
    } else {
        allCommands.push({ id: newCommandId(), name, icon: selectedCommandIcon, commands, confirm });
    }
    saveCommands(d.ip, allCommands);
    closeAddCommandDialog();
    renderCommands();
    renderPinnedGrid();
    renderMiniWidgets();
    showToast('Salvo', 'success');
}

async function runCustomCommand(index) {
    if (currentDeviceIndex === null) return;
    const d = getDevices()[currentDeviceIndex];
    if (!d) return;
    const cmd = currentCommands[index];
    if (!cmd) return;
    if (cmd.confirm) showConfirmDialog('Executar o comando?', cmd.name, () => executeCustomCommand(cmd));
    else executeCustomCommand(cmd);
}

async function executeCustomCommand(cmd) {
    if (currentDeviceIndex === null) return;
    const d = getDevices()[currentDeviceIndex];
    if (!d) return;

    showToast('Executando…');

    try {
        const url = `http://${d.ip}:${d.port}/api/command/batch?key=${encodeURIComponent(d.key)}`;

        const res = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ commands: cmd.commands })
        });

        if (!res.ok) {
            showToast(`HTTP ${res.status}`, 'error');
            return;
        }

        const text = await res.text();

        try {
            const data = JSON.parse(text);
            if (data.success) {
                const failed = (data.results || []).filter(r => !r.success);
                if (failed.length > 0) showToast(`${failed.length} comando(s) com erro`, 'error');
                else showToast(`${cmd.name}`, 'success');
            } else {
                showToast(`${data.error || 'Erro'}`, 'error');
            }
        } catch (parseErr) {
            console.error('Parse error:', parseErr, text);
            showToast('Resposta inválida do PC', 'error');
        }
    } catch (e) {
        console.error('Command error:', e);
        showToast(`${e.name}: ${e.message}`, 'error');
    }
}


// ============================================================
// BOTTOM SHEET (toque longo)
// ============================================================

function openActions(index) {
    const d = getDevices()[index];
    if (!d) return;
    currentDeviceIndex = index;
    document.getElementById('sheetName').textContent = d.name || 'PC';
    document.getElementById('sheetIp').textContent = `${d.ip}:${d.port}`;
    document.getElementById('sheetOverlay').classList.add('open');
}

function closeActions() {
    document.getElementById('sheetOverlay').classList.remove('open');
}

function openDevicePageFromSheet() {
    const idx = currentDeviceIndex;
    closeActions();
    if (idx !== null) setTimeout(() => openDevicePage(idx), 200);
}


// ============================================================
// EDITAR / REMOVER PC
// ============================================================

function openEditDialog() {
    if (currentDeviceIndex === null) return;
    const d = getDevices()[currentDeviceIndex];
    if (!d) return;
    editDeviceIndex = currentDeviceIndex;
    document.getElementById('editName').value = d.name || '';
    document.getElementById('editIp').value = d.ip || '';
    document.getElementById('editPort').value = d.port || 8000;
    document.getElementById('editKey').value = d.key || '';
    editDeviceIcon = deviceIconName(d);
    setDeviceIconPicker('edit', editDeviceIcon);
    closeDevicePage();
    document.getElementById('editDialog').classList.add('open');
}
function closeEditDialog() {
    document.getElementById('editDialog').classList.remove('open');
    editDeviceIndex = null;
}
function saveEdit() {
    if (editDeviceIndex === null) return;
    const devices = getDevices();
    const d = devices[editDeviceIndex];
    if (!d) return;
    const userTypedName = document.getElementById('editName').value.trim();
    const name = userTypedName || 'PC';
    const ip = document.getElementById('editIp').value.trim();
    const port = parseInt(document.getElementById('editPort').value) || 8000;
    const key = document.getElementById('editKey').value.trim();
    if (!ip || !key) { showToast('IP e chave são obrigatórios', 'error'); return; }
    d.name = name; d.ip = ip; d.port = port; d.key = key; d.icon = editDeviceIcon;
    d.online = null; d.ping = null;
    if (userTypedName) d.customName = true;
    saveDevices(devices); closeEditDialog(); renderDevices();
    showToast('Salvo', 'success'); checkAllDevices();
}

function unpairDevice() {
    if (currentDeviceIndex === null) return;
    const devices = getDevices();
    const d = devices[currentDeviceIndex];
    showConfirmDialog('Remover o PC?', `Desvincular "${d.name}"?`, () => {
        if (soundOn()) stopSound();
        devices.splice(currentDeviceIndex, 1);
        saveDevices(devices); closeDevicePage(); closeActions();
        renderDevices(); showToast('Excluído', 'success');
    });
}


// ============================================================
// NAVEGADOR
// ============================================================

function openBrowserDialog() {
    document.getElementById('browserDialog').classList.add('open');
    document.getElementById('browserInput').value = '';
    setTimeout(() => document.getElementById('browserInput').focus(), 300);
}
function closeBrowserDialog() { document.getElementById('browserDialog').classList.remove('open'); }
async function submitBrowserDialog() {
    if (currentDeviceIndex === null) return;
    const query = document.getElementById('browserInput').value.trim();
    if (!query) { showToast('Digite a busca', 'error'); return; }
    const d = getDevices()[currentDeviceIndex];
    closeBrowserDialog();
    showToast('Abrindo…');
    try {
        const res = await fetch(`http://${d.ip}:${d.port}/api/open_browser?query=${encodeURIComponent(query)}&key=${encodeURIComponent(d.key)}`, {
            method: 'POST', signal: AbortSignal.timeout(5000)
        });
        const data = await res.json();
        if (data.success) showToast('Aberto', 'success');
        else showToast('Erro', 'error');
    } catch { showToast('Erro de conexão', 'error'); }
}


// ============================================================
// APLICATIVOS
// ============================================================

function openAppsPage() {
    if (currentDeviceIndex === null) return;
    pushPage('appsPage');
    loadAppsPage();
}
function closeAppsPage() { popPage('appsPage'); }

async function loadAppsPage() {
    if (currentDeviceIndex === null) return;
    const d = getDevices()[currentDeviceIndex];
    if (!d) return;
    const grid = document.getElementById('appsGrid');
    grid.innerHTML = '<div class="apps-loading">Carregando…</div>';
    try {
        const res = await fetch(`http://${d.ip}:${d.port}/api/apps?key=${encodeURIComponent(d.key)}`, {
            signal: AbortSignal.timeout(8000)
        });
        const data = await res.json();
        let apps = [];
        if (Array.isArray(data)) apps = data;
        else if (data.apps) apps = data.apps;
        else if (data.data) apps = data.data;
        else if (data.list) apps = data.list;
        allApps = apps;
        renderApps();
    } catch (e) {
        grid.innerHTML = '<div class="apps-loading">Erro ao carregar</div>';
    }
}

function appKind(file) {
    const ext = String(file || '').split('.').pop().toLowerCase();
    if (ext === 'lnk') return { cls: 'lnk', label: 'LNK', icon: 'link-simple' };
    if (ext === 'url') return { cls: 'url', label: 'URL', icon: 'globe-simple' };
    if (ext === 'bat') return { cls: 'bat', label: 'BAT', icon: 'terminal-window' };
    return { cls: 'exe', label: 'EXE', icon: 'app-window' };
}

function renderApps() {
    const grid = document.getElementById('appsGrid');
    if (!allApps || allApps.length === 0) {
        grid.innerHTML = '<div class="apps-loading">Nenhum aplicativo<br><br><small>Adicione atalhos na página Aplicativos do NeoShell, no PC</small></div>';
        return;
    }
    grid.innerHTML = allApps.map(app => {
        const name = app.name || app.title || 'Aplicativo';
        const file = app.file || app.path || name;
        const kind = appKind(file);
        return `
            <div class="app-tile ${kind.cls}" title="${escapeHtml(name)}" onclick="runApp('${escapeHtml(file).replace(/'/g, "\\'")}')">
                <span class="app-ico"><i class="ph-light ph-${kind.icon}"></i></span>
                <div class="name">${escapeHtml(name)}</div>
                <span class="app-kind">${kind.label}</span>
            </div>`;
    }).join('');
}

async function openAppsFolder() {
    if (currentDeviceIndex === null) return;
    const d = getDevices()[currentDeviceIndex];
    if (!d) return;
    try {
        const res = await fetch(`http://${d.ip}:${d.port}/api/open_apps_folder?key=${encodeURIComponent(d.key)}`, {
            method: 'POST', signal: AbortSignal.timeout(5000)
        });
        if (!res.ok) throw new Error('open failed');
        showToast('Pasta aberta no PC', 'success');
    } catch {
        showToast('Não foi possível abrir a pasta', 'error');
    }
}

function filterAppsPage() {
    const q = document.getElementById('appsSearch').value.toLowerCase();
    document.querySelectorAll('.app-tile').forEach(t => {
        const name = t.querySelector('.name')?.textContent?.toLowerCase() || '';
        t.style.display = name.includes(q) ? '' : 'none';
    });
}

async function runApp(file) {
    if (currentDeviceIndex === null) return;
    const d = getDevices()[currentDeviceIndex];
    try {
        await fetch(`http://${d.ip}:${d.port}/api/run/${encodeURIComponent(file)}?key=${encodeURIComponent(d.key)}`, {
            method: 'POST', signal: AbortSignal.timeout(5000)
        });
        showToast('Aplicativo aberto', 'success');
    } catch { showToast('Erro ao abrir o aplicativo', 'error'); }
}


// ============================================================
// DRAWER / SETTINGS / ABOUT / TOAST
// ============================================================

function toggleDrawer() {
    document.getElementById('drawer').classList.toggle('open');
    document.getElementById('drawerOverlay').classList.toggle('open');
}

function openSettings() {
    pushPage('settingsPage');
    updatePinBtn();
    const autolock = parseInt(localStorage.getItem('neoshell_autolock') || '0');
    document.getElementById('autolockSelect').value = autolock.toString();
    renderVideoSettings();
}

function closeSettings() {
    const s = {
        confirmShutdown: document.getElementById('confirmShutdown').checked,
        confirmRestart: document.getElementById('confirmRestart').checked,
        confirmSleep: document.getElementById('confirmSleep').checked,
        confirmLock: document.getElementById('confirmLock').checked,
        notificationsEnabled: document.getElementById('notificationsEnabled').checked
    };
    saveSettings(s);
    popPage('settingsPage');
    showToast('Salvo', 'success');
    if (s.notificationsEnabled) checkAndNotify();
    else hideNotification();
}

async function openAbout() {
    pushPage('aboutPage');
    loadGitHubStats();
}
function closeAbout() { popPage('aboutPage'); }

async function loadGitHubStats() {
    try {
        const res = await fetch(GITHUB_API, { signal: AbortSignal.timeout(6000) });
        if (!res.ok) throw new Error();
        const data = await res.json();
        document.getElementById('ghStars').textContent = data.stargazers_count || 0;
        document.getElementById('ghForks').textContent = data.forks_count || 0;
        document.getElementById('ghWatchers').textContent = data.subscribers_count || 0;
    } catch (e) {
        document.getElementById('ghStars').textContent = '—';
        document.getElementById('ghForks').textContent = '—';
        document.getElementById('ghWatchers').textContent = '—';
    }
}

function openGitHub() {
    window.open(`https://github.com/${GITHUB_REPO}`, '_blank');
}

function logout() {
    showConfirmDialog('Remover tudo?', 'Todos os PCs serão removidos do aplicativo', () => {
        localStorage.removeItem('neoshell_devices');
        hideNotification();
        renderDevices();
        closeSettings();
        showToast('Lista limpa', 'success');
    });
}

let toastTimer = null;
function showToast(text, type) {
    const t = document.getElementById('toast');
    t.textContent = text;
    t.className = type || '';
    t.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove('show'), Math.max(2500, text.length * 70));
}