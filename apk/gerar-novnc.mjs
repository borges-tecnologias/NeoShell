// Atualiza www/vendor/novnc.js a partir do pacote oficial. Só é preciso ao trocar a versão do noVNC.
// Uso: npm install --no-save @novnc/novnc@1.7.0 esbuild && node gerar-novnc.mjs
import { build } from 'esbuild';
import { copyFileSync, readFileSync } from 'node:fs';

const pkg = 'node_modules/@novnc/novnc';
const { version } = JSON.parse(readFileSync(`${pkg}/package.json`, 'utf8'));
// Em alguns celulares (Galaxy S25), esta checagem de H.264 nunca responde e a tela não abre. O NeoShell só usa JPEG.
const H264 = 'supportsWebCodecsH264Decode = await _checkWebCodecsH264DecodeSupport();';
const semH264 = {
    name: 'sem-h264',
    setup: b => b.onLoad({ filter: /core[\\/]util[\\/]browser\.js$/ }, ({ path }) => {
        const code = readFileSync(path, 'utf8');
        if (!code.includes(H264)) throw new Error('A checagem de H.264 do noVNC mudou: confira core/util/browser.js');
        return { contents: code.replace(H264, ''), loader: 'js' };
    })
};
await build({
    plugins: [semH264],
    stdin: {
        contents: `export { default as RFB } from './${pkg}/core/rfb.js';
                   export { default as keysyms } from './${pkg}/core/input/keysymdef.js';`,
        resolveDir: '.'
    },
    bundle: true, format: 'esm', target: 'es2022', minify: true, legalComments: 'none',
    banner: { js: `/* noVNC ${version} (https://github.com/novnc/noVNC), licença MPL-2.0: veja novnc-LICENSE.txt. Gerado por apk/gerar-novnc.mjs. */` },
    outfile: 'www/vendor/novnc.js'
});
copyFileSync(`${pkg}/LICENSE.txt`, 'www/vendor/novnc-LICENSE.txt');
