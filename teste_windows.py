"""Teste da leitura da GPU:  .venv\\Scripts\\python teste_windows.py

No Windows, também mostra o que o NeoShell lê neste PC, para comparar com o Gerenciador de Tarefas.
"""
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
        self.assertEqual(self.read({AMD: (16 * GB, 8 * GB)}, [(AMD, GB, 5)]), [(35, GB, 16 * GB)])

    def test_placa_dedicada_ganha_do_video_integrado(self):
        adapters = {INTEL: (GB // 8, 16 * GB), AMD: (4 * GB, 16 * GB)}
        self.assertEqual(self.read(adapters, [(AMD, GB, 0), (INTEL, 0, GB)]), [(35, GB, 4 * GB)])

    def test_video_integrado_usa_a_memoria_compartilhada(self):
        self.assertEqual(self.read({INTEL: (0, 8 * GB)}, [(INTEL, 0, GB)]), [(4, GB, 8 * GB)])

    def test_luid_que_mudou_pede_nova_conexao(self):
        with self.assertRaises(OSError):
            self.read({AMD: (16 * GB, 0)}, [(INTEL, 0, GB)])


def show():
    def text(cards):
        return '; '.join(f'{u}%, {used / GB:.1f} GB / {total / GB:.1f} GB' for u, used, total in cards)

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


if __name__ == '__main__':
    if core.IS_WINDOWS:
        show()
    unittest.main()
