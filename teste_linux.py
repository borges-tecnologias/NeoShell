"""Testes das partes do Linux que não precisam de tela:  python3 teste_linux.py"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import neoshell_linux as linux

BR, US = linux.layout_keysyms('br', ''), linux.layout_keysyms('us', '')


class Teclado(unittest.TestCase):
    def test_tecla_propria_vai_direto(self):
        self.assertEqual(linux.typing_sequence(ord('ç'), BR), [])
        self.assertEqual(linux.typing_sequence(0xff0d, US), [])         # Enter

    def test_acento_usa_tecla_morta(self):
        self.assertEqual(linux.typing_sequence(ord('ã'), BR), [(0xfe53,), (ord('a'),)])

    def test_sem_tecla_morta_usa_unicode(self):
        keys = linux.typing_sequence(ord('ã'), US)
        self.assertEqual(keys[1:], [(ord('e'),), (ord('3'),), (0x20,)])
        self.assertEqual(linux.typing_sequence(0x0101f600, BR)[1:6], [(ord(c),) for c in '1f600'])


class Sistema(unittest.TestCase):
    def test_volume(self):
        self.assertEqual(linux.parse_volume('Volume: 0.46\n'), (46, False))
        self.assertEqual(linux.parse_volume('Volume: 1.00 [MUTED]\n'), (100, True))

    def test_saidas_de_som(self):
        status = ('Audio\n ├─ Sinks:\n │  *   38. alsa_output.usb-C-Media.00.analog-stereo [vol: 0.37]\n'
                  ' │      46. alsa_output.pci.iec958-stereo [vol: 0.12 MUTED]\n │  \n ├─ Sources:\n'
                  ' │  *   50. alsa_input.usb.mono [vol: 0.94]\n')
        self.assertEqual(linux.parse_outputs(status), {'alsa_output.usb-C-Media.00.analog-stereo': ('38', True, False),
                                                       'alsa_output.pci.iec958-stereo': ('46', False, True)})

    def test_mudo_devolve_so_o_que_silenciou(self):
        import neoshell_audio as audio
        muted = {'caixa': False, 'fone': True, 'hdmi': False}
        gone = set()

        def set_muted(name, value):
            if name in gone:
                raise OSError('desconectada')
            muted[name] = value
        with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(
                audio, is_muted=muted.__getitem__, set_muted=set_muted):
            path = Path(tmp, 'som-mudo.json')
            mute = audio.Mute(path)
            mute.mute('fone')                               # já estava mudo: não é nosso
            self.assertFalse(path.exists())
            mute.mute('caixa')
            mute.mute('hdmi')
            gone.add('hdmi')
            audio.Mute(path).restore()                      # outra abertura, depois de uma queda
            self.assertEqual(muted, {'caixa': False, 'fone': True, 'hdmi': True})
            gone.clear()
            audio.Mute(path).restore()
            self.assertEqual(muted, {'caixa': False, 'fone': True, 'hdmi': False})
            self.assertFalse(path.exists())

    def test_placa_amd(self):
        with tempfile.TemporaryDirectory() as tmp:
            for card, values in (('card0', (7, 1 << 30, 16 << 30)), ('card1', (0, 5, None))):
                device = Path(tmp, card, 'device')
                device.mkdir(parents=True)
                for name, v in zip(('gpu_busy_percent', 'mem_info_vram_used', 'mem_info_vram_total'), values):
                    if v is not None:
                        (device / name).write_text(f'{v}\n')
            self.assertEqual(linux.amd_gpus(tmp), [(7, 1 << 30, 16 << 30, None)])
            sensor = Path(tmp, 'card0', 'device', 'hwmon', 'hwmon3')
            sensor.mkdir(parents=True)
            (sensor / 'temp1_input').write_text('52000\n')
            self.assertEqual(linux.amd_gpus(tmp), [(7, 1 << 30, 16 << 30, 52)])

    def test_atalho_abre_caminho_com_caracteres_especiais(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            program = tmp / 'meu "app" $x.sh'
            program.write_text(f'#!/bin/sh\ntouch "{tmp}/abriu"\n')
            with self.assertRaises(OSError):
                linux.add_app(program, tmp)             # sem permissão de execução
            program.chmod(0o755)
            linux.add_app(program, tmp)
            linux.open_path(tmp / 'meu "app" $x.desktop')
            for _ in range(100):
                if (tmp / 'abriu').exists():
                    return
                linux.time.sleep(.05)
            self.fail('o atalho não abriu')


class Video(unittest.TestCase):
    def test_bytes_da_captura_e_do_pillow_dao_o_mesmo(self):
        from PIL import Image
        from neoshell_video import Frame
        image = Image.frombytes('RGB', (2, 2), bytes(range(12)))
        padded = Frame((2, 2), image=image).pixels(12)      # linha com 4 bytes de sobra
        self.assertEqual(Frame((2, 2), padded, 12).image.tobytes(), image.tobytes())
        self.assertEqual(Frame((2, 2), padded, 12).pixels(8), Frame((2, 2), image=image).pixels(8))

    def test_nome_do_formato(self):
        from neoshell_video import codec_name
        self.assertEqual(codec_name('h264', bytes.fromhex('6764002aac')), 'avc1.64002a')
        # Perfil Main, nível 5.1, com os bytes de escape (00 00 03) que o Annex B acrescenta.
        self.assertEqual(codec_name('h265', bytes.fromhex('420101016000000300900000030000030099a0')), 'hev1.1.6.L153.90')

    def test_atraso_nao_acumula_e_troca_de_codificador(self):
        import neoshell_video as video

        class Socket:
            def __init__(self):
                self.sent = []

            def send(self, data, op=2):
                self.sent.append(op)

        class Encoder:
            def __init__(self, kind, label, name, options, size, bits):
                if name == 'ausente':
                    raise OSError
                self.label, self.size = label, size

            def encode(self, shot, key):
                if self.label == 'quebra':
                    raise OSError
                return b'\0\0\0\1\x67\x64\0\x2a\0\0\1\x65', key
        shot = video.Frame((2, 2), bytes(16), 8)
        with mock.patch.object(video, 'Encoder', Encoder), mock.patch.dict(video.ENCODERS, {
                'h264': [('a', 'ausente', {}), ('quebra', 'x', {}), ('bom', 'y', {})]}):
            v = video.Video(Socket(), 'h264', 'fast')
            for _ in range(10):
                v.push(shot, True)
            self.assertEqual(v.encoder.label, 'bom')
            self.assertEqual(v.ws.sent, [1, 2, 2, 2])       # um aviso e, sem resposta do celular, só 3 quadros
            v.got = 1
            v.push(shot, True)
            self.assertEqual(v.seq, 4)
            v.got = v.shown = 4
            v.changed_at -= 10
            v.push(shot, False)
            self.assertEqual(v.seq, 4)                      # tela parada não gasta rede


    def test_imagem_nitida_com_a_tela_parada(self):
        import neoshell_video as video
        ws = mock.Mock()
        v = video.Video(ws, 'h264', 'fast')
        v.active = v.can_sharp = True
        v.fresh = v.key = False
        v.seq = v.shown = 1
        v.changed_at -= 1
        still = video.Frame((1024, 256), bytes(1024 * 256 * 4), 4096)
        kinds = lambda: [c.args[0][0] for c in ws.send.call_args_list]
        v.push(still, False)
        self.assertEqual(kinds(), [2, 2])               # só dois blocos sem confirmação
        for _ in range(2):
            v._block_done()
        v.push(still, False)
        self.assertEqual(kinds(), [2] * 4)
        for _ in range(2):
            v._block_done()
        typed = bytearray(still.data)
        typed[:4] = b'\xff' * 4
        v.push(video.Frame((1024, 256), bytes(typed), 4096), True)
        self.assertEqual(kinds(), [2] * 5)              # mudança pequena: só o pedaço dela, sem vídeo
        self.assertFalse(v._patch(video.Frame((1024, 256), b'\xff' * (1024 * 256 * 4), 4096), 0))  # grande: vídeo

    def test_taxa_segue_a_rede(self):
        import neoshell_video as video
        v = video.Video(mock.Mock(), 'h264', 'fast')
        v.encoder = mock.Mock(label='NVENC', rate=1000)

        def half_second(trip):
            v.trips.extend([trip] * 10)
            v.adapted_at -= 1
            v._adapt(v.adapted_at + 1)
        half_second(.01)
        self.assertEqual(v.scale, 1)
        for trip in (.8, .56, .4, .28, .2, .14, .1):    # rede lenta: cada redução ajuda
            half_second(trip)
        self.assertEqual(v.encoder.context.bit_rate, int(1000 * video.MIN_SCALE))
        for _ in range(80):
            half_second(.01)
        self.assertEqual(v.scale, 1)
        for _ in range(4):                              # celular lento: reduzir não ajuda, então desfaz
            half_second(.3)
        self.assertEqual(v.scale, 1)


class Atualizacao(unittest.TestCase):
    def test_versao_publicada(self):
        import io
        import urllib.error
        import neoshell_core as core
        with mock.patch.object(core, 'VERSION', '2.10.1'), mock.patch('urllib.request.urlopen') as urlopen:
            for tag, expected in (('v2.10.2', ('2.10.2', 1)), ('v2.11', ('2.11', 1)), ('v3.0.0-beta', ('3.0.0-beta', 1)),
                                  ('v2.10.1', ('2.10.1', 0)), ('v2.9.0', ('2.9.0', -1)), ('', (None, -1))):
                urlopen.return_value = io.BytesIO(b'{"tag_name": "%s"}' % tag.encode())
                self.assertEqual(core.published_version(), (*expected, None))
            urlopen.side_effect = urllib.error.HTTPError('', 404, '', {}, None)
            self.assertEqual(core.published_version(), (None, -1, None))     # nenhuma versão publicada
            urlopen.side_effect = urllib.error.HTTPError('', 403, '', {}, None)
            self.assertRaises(OSError, core.published_version)

    def test_instalador(self):
        import neoshell_core as core
        base = 'https://github.com/borges-tecnologias/NeoShell/releases/download/v9/neoshell-9'
        good = {'name': 'n.deb', 'digest': 'sha256:ab', 'browser_download_url': base + '.deb', 'size': 3}
        self.assertIsNone(core._installer([good]))          # fora do pacote instalado, não se atualiza sozinho
        with mock.patch.object(core, 'SOURCE_DIR', Path('/usr/share/neoshell')), \
                mock.patch.object(core.shutil, 'which', return_value='/usr/bin/pkexec'):
            self.assertEqual(core._installer([{**good, 'name': 'n.exe'}, good])['sha256'], 'ab')
            for bad in ({'digest': None}, {'browser_download_url': 'https://github.com/outro/x.deb'}, {'name': 'n.apk'}):
                self.assertIsNone(core._installer([{**good, **bad}]))

    def test_baixar(self):
        import hashlib
        import io
        import tempfile
        import neoshell_core as core
        data = b'x' * 600000
        asset = {'url': 'https://exemplo', 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
        with tempfile.TemporaryDirectory() as folder, mock.patch('urllib.request.urlopen') as urlopen:
            target, seen = Path(folder) / 'p.deb', []
            urlopen.return_value = io.BytesIO(data)
            core.download_update(asset, target, seen.append)
            self.assertEqual((target.read_bytes(), seen[-1]), (data, 100))
            for wrong in (data[:-1], data + b'x', b'y' + data[1:]):     # incompleto, maior e trocado
                urlopen.return_value = io.BytesIO(wrong)
                self.assertRaises(ValueError, core.download_update, asset, target, seen.append)
                self.assertFalse(target.exists())


if __name__ == '__main__':
    unittest.main()
