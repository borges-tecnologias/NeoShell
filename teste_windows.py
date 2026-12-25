"""Teste da leitura da GPU:  .venv\\Scripts\\python teste_windows.py

No Windows, também mostra o que o NeoShell lê neste PC, para comparar com o Gerenciador de Tarefas.
"""
import os
import threading
import time
import unittest

import neoshell_core as core

GB = 1 << 30
AMD, INTEL = 'luid_0x00000000_0x0000c2a1', 'luid_0x00000000_0x0000d3b2'


class Gpu(unittest.TestCase):
    def read(self, adapters, memory):
        engines = [(f'pid_4_{AMD}_phys_0_eng_0_engtype_3d', 20.0), (f'pid_9_{AMD}_phys_0_eng_0_engtype_3d', 15.4),
                   (f'pid_9_{AMD}_phys_0_eng_1_engtype_copy', 30.0), (f'pid_9_{INTEL}_phys_0_eng_0_engtype_3d', 4.0)]
        dedicated = [(f'{luid}_phys_0', used) for luid, used, _ in memory]
        shared = [(f'{luid}_phys_0', used) for luid, _, used in memory]
        return core._WindowsGpu.combine(adapters, engines, dedicated, shared)

    def test_soma_processos_e_usa_o_motor_mais_ocupado(self):
        self.assertEqual(self.read({AMD: (16 * GB, 8 * GB)}, [(AMD, GB, 5)]), [(35, GB, 16 * GB, None)])

    def test_placa_dedicada_ganha_do_video_integrado(self):
        adapters = {INTEL: (GB // 8, 16 * GB), AMD: (4 * GB, 16 * GB)}
        self.assertEqual(self.read(adapters, [(AMD, GB, 0), (INTEL, 0, GB)]), [(35, GB, 4 * GB, None)])

    def test_video_integrado_usa_a_memoria_compartilhada(self):
        self.assertEqual(self.read({INTEL: (0, 8 * GB)}, [(INTEL, 0, GB)]), [(4, GB, 8 * GB, None)])

    def test_luid_que_mudou_pede_nova_conexao(self):
        with self.assertRaises(OSError):
            self.read({AMD: (16 * GB, 0)}, [(INTEL, 0, GB)])


class Temperatura(unittest.TestCase):
    def test_le_o_processador_e_ignora_o_resto(self):
        def sensor(path, name, value, kind='Temperature'):
            return {'Text': name, 'SensorId': path, 'Type': kind, 'RawValue': value, 'Children': []}
        tree = {'Text': 'Sensor', 'Children': [{'Text': 'PC', 'Children': [
            sensor('/intelcpu/0/temperature/0', 'CPU Core #1', '41,5 °C'),
            sensor('/intelcpu/0/temperature/1', 'CPU Core #1 Distance to TjMax', '58,5 °C'),
            sensor('/intelcpu/0/load/0', 'CPU Total', '90,0 %', 'Load'),
            sensor('/gpu-nvidia/0/temperature/0', 'GPU Core', '70,0 °C')]}]}
        self.assertEqual(core.cpu_temperature(core.monitor_sensors(tree)), 41)

    def test_ryzen_nao_tem_cpu_no_nome(self):
        self.assertEqual(core.cpu_temperature([('/amdcpu/0/temperature/0', 'Core (Tctl)', 75.0),
                                               ('/amdcpu/0/temperature/1', 'Core (Tdie)', 55.0)]), 55)

    def test_sem_leitura(self):
        self.assertIsNone(core.cpu_temperature(core.monitor_sensors({'Children': [
            {'Text': 'CPU Package', 'SensorId': '/intelcpu/0/temperature/0', 'Type': 'Temperature', 'RawValue': '-'}]})))


@unittest.skipUnless(core.IS_WINDOWS, 'só no Windows')
class Captura(unittest.TestCase):
    def test_tela_parada_nao_segura_a_imagem(self):
        """O ddagrab só abre quando a tela muda. Até lá, vale a GDI."""
        import neoshell_screen as sc
        moved = threading.Event()

        class Stuck(sc.Capture):
            def _open(self):
                moved.wait(5)
                raise OSError('fim do teste')
        capture = Stuck(sc.monitors()[0], (640, 360))
        try:
            start = time.monotonic()
            self.assertTrue(all(capture.grab() for _ in range(4)))
            self.assertLess(time.monotonic() - start, 3)
            self.assertTrue(capture.opening)
            moved.set()
            time.sleep(.3)
            self.assertTrue(capture.grab())
            self.assertFalse(capture.opening)
            self.assertEqual(capture.error, 'fim do teste')
        finally:
            moved.set()
            capture.close()


def show():
    def text(cards):
        return '; '.join(f'{u}%, {used / GB:.1f} GB / {total / GB:.1f} GB'
                         + (f', {temp} °C' if temp else '') for u, used, total, temp in cards)

    def windows():
        gpu = core._WindowsGpu()
        try:
            time.sleep(1.5)
            return gpu.read()
        finally:
            gpu.close()

    for name, read in (('NVML (NVIDIA)', lambda: core._Nvidia().read()), ('Contadores do Windows', windows)):
        try:
            print(f'{name}: {text(read())}')
        except (OSError, AttributeError) as e:
            print(f'{name}: indisponível ({e})')


def screen():
    """Compara a captura nova (Desktop Duplication) com a antiga (GDI), por 3 s cada, em todos os monitores."""
    import neoshell_screen as sc
    for i, rect in enumerate(sc.monitors(), 1):
        scale = min(1, 1920 / max(rect[2:]))
        size = tuple(round(v * scale) for v in rect[2:])
        for name, capture in (('GDI', sc.GdiCapture(rect)), ('Desktop Duplication', sc.Capture(rect, size))):
            try:
                capture.grab()
                limit = time.monotonic() + 5        # a captura nova abre em segundo plano
                while getattr(capture, 'opening', False) and time.monotonic() < limit:
                    time.sleep(.05)
                    capture.grab()
                if getattr(capture, 'opening', False):
                    capture.error = 'não abriu em 5 s'
                frames, cpu, start = 0, time.process_time(), time.perf_counter()
                while time.perf_counter() - start < 3:
                    frame = capture.grab()
                    if frame and frame.size != size:
                        frame.image.resize(size, sc.Image.Resampling.BILINEAR, reducing_gap=2)
                    frames += bool(frame)
                spent = time.perf_counter() - start
                error = getattr(capture, 'error', '')
                print(f'TELA {i} {rect[2]}x{rect[3]}, {name}: {frames / spent:.0f} imagens/s, '
                      f'{(time.process_time() - cpu) / spent * 100:.0f}% de um núcleo'
                      + (f'. NÃO FUNCIONOU, usou a GDI: {error}' if error else ''))
            finally:
                capture.close()


def video():
    """Mostra quais codificadores de vídeo este PC tem e quanto cada um demora."""
    import neoshell_video as nv
    size = (1920, 1080)
    shots = [nv.Frame(size, os.urandom(4096) * (size[0] * size[1] * 4 // 4096 + 1), size[0] * 4) for _ in range(2)]
    for shot in shots:
        shot.data = shot.data[:size[0] * size[1] * 4]
    for kind, options in nv.ENCODERS.items():
        for option in options:
            try:
                encoder, start = nv.Encoder(kind, *option, size, .12), time.perf_counter()
                sizes = [len(encoder.encode(shots[i % 2], i == 0)[0]) for i in range(60)]
                print(f'VIDEO {kind}, {option[0]}: OK, {(time.perf_counter() - start) / 60 * 1000:.1f} ms por quadro'
                      + ('' if all(sizes) else f', {sizes.count(0)} quadros atrasados'))
            except Exception as e:
                print(f'VIDEO {kind}, {option[0]}: não disponível ({str(e)[:60]})')


def sound():
    """O som ainda pode ser capturado com o PC mudo? Toca um tom de 4 s; na segunda metade, com a saída muda."""
    import array
    import math
    import tempfile
    import wave
    import winsound
    from pathlib import Path

    import neoshell_audio as audio
    audio.prepare_thread()

    def peak(capture):
        capture.read()                      # descarta o que é de antes
        end, top = time.time() + 1, 0
        while time.time() < end:
            top = max(top, max(map(abs, array.array('h', capture.read())), default=0))
            time.sleep(.02)
        return top

    with tempfile.TemporaryDirectory() as tmp:
        tone = Path(tmp, 'tom.wav')
        with wave.open(str(tone), 'wb') as f:
            f.setparams((1, 2, 48000, 0, 'NONE', ''))
            f.writeframes(array.array('h', (int(6000 * math.sin(i * .0576)) for i in range(4 * 48000))).tobytes())
        output = audio.default_output()
        was = audio.is_muted(output)
        capture = audio.Loopback(output)
        try:
            winsound.PlaySound(str(tone), winsound.SND_FILENAME | winsound.SND_ASYNC)
            time.sleep(.7)
            before = peak(capture)
            audio.set_muted(output, True)
            time.sleep(.3)
            after = peak(capture)
        finally:
            audio.set_muted(output, was)
            winsound.PlaySound(None, 0)
            capture.close()
    print(f'Som capturado: {before} com o PC normal, {after} com o PC mudo.')
    if before < 100:
        print('SOM: não foi possível capturar. Confira se a saída de som padrão funciona e tente de novo.')
    elif after < before / 2:
        print('SOM: PARE. Este driver não deixa capturar com o PC mudo. Conte isso ao Claude antes de usar o som no celular.')
    else:
        print('SOM: OK. O PC pode ficar mudo enquanto o celular toca.')


if __name__ == '__main__':
    if core.IS_WINDOWS:
        show()
        for name, test in (('TELA', screen), ('VIDEO', video), ('SOM', sound)):
            try:
                test()
            except Exception as e:
                print(f'{name}: o teste falhou ({type(e).__name__}: {e}). Conte isso ao Claude.')
    unittest.main()
