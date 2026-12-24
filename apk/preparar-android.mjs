// Cria a pasta android/ (se faltar), libera HTTP na rede local e aplica os ícones do NeoShell.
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
    writeFileSync(manifest, xml);
}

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
run('npx cap sync android');
console.log('\nProjeto Android pronto.');
