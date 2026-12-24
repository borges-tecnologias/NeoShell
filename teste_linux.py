"""Testes das partes do Linux que não precisam de tela:  python3 teste_linux.py"""
import tempfile
import unittest
from pathlib import Path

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

    def test_placa_amd(self):
        with tempfile.TemporaryDirectory() as tmp:
            for card, values in (('card0', (7, 1 << 30, 16 << 30)), ('card1', (0, 5, None))):
                device = Path(tmp, card, 'device')
                device.mkdir(parents=True)
                for name, v in zip(('gpu_busy_percent', 'mem_info_vram_used', 'mem_info_vram_total'), values):
                    if v is not None:
                        (device / name).write_text(f'{v}\n')
            self.assertEqual(linux.amd_gpus(tmp), [(7, 1 << 30, 16 << 30)])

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


if __name__ == '__main__':
    unittest.main()
