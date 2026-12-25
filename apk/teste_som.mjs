// Teste da fila do som:  node apk/teste_som.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInThisContext } from 'node:vm';

const SoundQueue = runInThisContext(readFileSync(new URL('www/audio-worklet.js', import.meta.url), 'utf8') + ';SoundQueue');

/** Toca um tom com o relógio do PC (speed) e a rede (network) simulados. Devolve o atraso e o maior salto entre amostras. */
function play(seconds, speed = 1, network = () => 0) {
    const queue = new SoundQueue(), left = new Float32Array(128), right = new Float32Array(128);
    let sent = 0, last = 0, jump = 0, level = 0, silent = 0;
    const waiting = [];
    for (let frame = 0; frame < seconds * 48000; frame += 128) {
        while (sent * 960 / speed <= frame) waiting.push([sent * 960 / speed + network(sent) * 48, sent++]);
        while (waiting.length && waiting[0][0] <= frame) {
            const start = waiting.shift()[1] * 960;
            queue.push(Int16Array.from({ length: 1920 }, (_, i) => 16000 * Math.sin((start + (i >> 1)) * 2 * Math.PI * 200 / 48000)));
        }
        queue.pull(left, right);
        for (const x of left) { jump = Math.max(jump, Math.abs(x - last)); last = x; }
        if (frame > 48000 && left.every(x => !x)) silent++;
        level = queue.level;
    }
    return { delay: level / 48, jump, silent };
}

const NATURAL = .0129;                  // maior salto de um tom de 200 Hz neste volume, com folga
let r = play(5);
assert(r.jump < NATURAL && !r.silent && r.delay > 60 && r.delay < 140, JSON.stringify(r));
for (const speed of [1.0003, .9997]) {  // 10 minutos com relógios diferentes
    r = play(600, speed);
    assert(r.jump < NATURAL * 1.02 && !r.silent && r.delay > 30 && r.delay < 180, `relógio ${speed}: ${JSON.stringify(r)}`);
}
r = play(20, 1, n => n >= 200 && n < 260 ? (260 - n) * 20 : 0);     // a rede para por 1,2 s e entrega tudo de uma vez
assert(r.jump < .02 && r.delay < 200, `rede parada: ${JSON.stringify(r)}`);
r = play(20, 1, n => n % 7 * 6);                                    // chegada irregular, até 36 ms
assert(r.jump < NATURAL * 1.02 && !r.silent, `rede irregular: ${JSON.stringify(r)}`);
console.log('Fila do som: OK');
