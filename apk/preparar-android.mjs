// Cria a pasta android/ (se faltar), libera HTTP na rede local, o som em segundo plano e aplica os ícones do NeoShell.
// Uso: npm install && npm run preparar
import { cpSync, existsSync, readFileSync, writeFileSync } from 'node:fs';
import { execSync } from 'node:child_process';

const run = cmd => execSync(cmd, { stdio: 'inherit' });
if (!existsSync('android')) run('npx cap add android');

// O PC responde por http://, e o Android bloqueia HTTP sem esta permissão.
const manifest = 'android/app/src/main/AndroidManifest.xml';
let xml = readFileSync(manifest, 'utf8');
if (!xml.includes('usesCleartextTraffic')) {
    xml = xml.replace('<application', '<application\n        android:usesCleartextTraffic="true"');
}
// Som do PC com a tela apagada: serviço de reprodução, com botão na notificação.
if (!xml.includes('FOREGROUND_SERVICE_MEDIA_PLAYBACK')) {
    const service = 'io.capawesome.capacitorjs.plugins.foregroundservice';
    xml = xml.replace('</application>', `    <receiver android:name="${service}.NotificationActionBroadcastReceiver" android:exported="false" />
        <service android:name="${service}.AndroidForegroundService"
            android:foregroundServiceType="mediaPlayback" android:stopWithTask="true" android:exported="false" />
    </application>`).replace('</manifest>', ['FOREGROUND_SERVICE', 'FOREGROUND_SERVICE_MEDIA_PLAYBACK', 'WAKE_LOCK', 'ACCESS_WIFI_STATE']
        .map(p => `    <uses-permission android:name="android.permission.${p}" />\n`).join('') + '</manifest>');
}
// O botão Atualizar abre a instalação do APK novo.
if (!xml.includes('REQUEST_INSTALL_PACKAGES')) {
    xml = xml.replace('</manifest>', '    <uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES" />\n</manifest>');
}
writeFileSync(manifest, xml);

// O leitor de QR Code exige Android 8 (API 26); o padrão do Capacitor é 24.
const variables = 'android/variables.gradle';
writeFileSync(variables, readFileSync(variables, 'utf8')
    .replace(/minSdkVersion = \d+/, 'minSdkVersion = 26'));

const gradle = 'android/app/build.gradle';
const { version } = JSON.parse(readFileSync('package.json', 'utf8'));
const code = version.split('.').reduce((n, x) => n * 100 + Number(x), 0);
writeFileSync(gradle, readFileSync(gradle, 'utf8')
    .replace(/versionCode \d+/, `versionCode ${code}`)
    .replace(/versionName "[^"]*"/, `versionName "${version}"`));

cpSync('recursos/res', 'android/app/src/main/res', { recursive: true });
cpSync('recursos/java', 'android/app/src/main/java', { recursive: true });
run('npx cap sync android');
console.log('\nProjeto Android pronto.');
