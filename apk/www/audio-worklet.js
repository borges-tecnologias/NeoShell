// Fila do som do PC. O mesmo arquivo roda no AudioWorklet (app) e na página (painel do navegador, por
// http://IP, onde o AudioWorklet não existe). Quem usa é audio.js.

const SOUND_TARGET = 4800;              // quadros na fila: 100 ms a 48 kHz
const SOUND_SLACK = 2400;               // 50 ms de folga antes de corrigir a velocidade
const SOUND_MAX = 19200;                // 400 ms: daqui em diante, pula direto para o presente
const SOUND_SIZE = 96000;
const SOUND_FADE = 1 / 240;             // 5 ms para entrar ou sair, sem estalo

class SoundQueue {
    constructor() {
        this.left = new Float32Array(SOUND_SIZE);
        this.right = new Float32Array(SOUND_SIZE);
        this.write = this.read = 0;     // posições absolutas; no vetor, resto da divisão por SOUND_SIZE
        this.average = SOUND_TARGET;
        this.rate = 1;
        this.settle = false;            // voltar à velocidade normal na próxima amostra inteira
        this.gain = 0;
        this.playing = false;
    }

    get level() { return this.write - this.read; }

    push(samples) {                     // Int16Array: esquerdo, direito, esquerdo...
        for (let i = 0; i < samples.length; i += 2, this.write++) {
            this.left[this.write % SOUND_SIZE] = samples[i] / 32768;
            this.right[this.write % SOUND_SIZE] = samples[i + 1] / 32768;
        }
        // Ninguém está lendo (som pausado): não deixa a escrita dar a volta e alcançar a leitura.
        if (this.level > SOUND_SIZE - 4800) this.read = this.write - SOUND_TARGET;
    }

    pull(left, right) {
        const n = left.length;
        if (!this.playing && this.level >= SOUND_TARGET) { this.playing = true; this.average = this.level; }
        if (!this.playing) { left.fill(0); right.fill(0); return; }

        // O relógio do PC e o do celular nunca são iguais: 0,5% de velocidade corrige sem ninguém notar.
        this.average += (this.level - this.average) * n / 48000;
        if (this.average > SOUND_TARGET + SOUND_SLACK) { this.rate = 1.005; this.settle = false; }
        else if (this.average < SOUND_TARGET - SOUND_SLACK) { this.rate = .995; this.settle = false; }
        else if ((this.rate - 1) * (this.average - SOUND_TARGET) < 0) this.settle = true;

        for (let i = 0; i < n; i++) {
            const late = this.level > SOUND_MAX;
            const leaving = late || this.level < 480;               // acabando ou atrasado demais: some aos poucos
            this.gain = Math.max(0, Math.min(1, this.gain + (leaving ? -SOUND_FADE : SOUND_FADE)));
            if (!this.gain && late) { this.read = this.write - SOUND_TARGET; this.average = SOUND_TARGET; }
            else if (!this.gain && leaving) { this.playing = false; left.fill(0, i); right.fill(0, i); return; }
            const at = Math.floor(this.read), part = this.read - at, a = at % SOUND_SIZE, b = (at + 1) % SOUND_SIZE;
            left[i] = (this.left[a] + (this.left[b] - this.left[a]) * part) * this.gain;
            right[i] = (this.right[a] + (this.right[b] - this.right[a]) * part) * this.gain;
            this.read += this.rate;
            // Arredondar em qualquer ponto daria um salto; junto de uma amostra inteira, não.
            if (this.settle && Math.abs(this.read - Math.round(this.read)) < .006) {
                this.read = Math.round(this.read);
                this.rate = 1;
                this.settle = false;
            }
        }
    }
}

if (globalThis.registerProcessor) {
    registerProcessor('neoshell-sound', class extends AudioWorkletProcessor {
        constructor() {
            super();
            this.queue = new SoundQueue();
            this.port.onmessage = e => this.queue.push(new Int16Array(e.data));
        }

        process(_, [[left, right]]) {
            this.queue.pull(left, right);
            return true;
        }
    });
}
