"""NeoShell: WebSocket usado pela tela (neoshell_screen.py) e pelo som (neoshell_audio.py).

Só o necessário: mensagens binárias, ping e fechamento com código.
"""
import base64
import hashlib
import socket
import struct
import threading

# Códigos de fechamento que screen.js, video.js e audio.js entendem.
CLOSE_BY_PC, CLOSE_BUSY, CLOSE_REPLACED, CLOSE_FAILED = 4001, 4002, 4003, 4004


class Closed(Exception):
    pass


class WebSocket:
    def __init__(self, sock, reader):
        self.sock, self.reader = sock, reader
        self.lock = threading.Lock()
        self.pending = b''

    @staticmethod
    def handshake(key):
        digest = hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()
        return ('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                f'Sec-WebSocket-Accept: {base64.b64encode(digest).decode()}\r\n\r\n').encode()

    def _exact(self, n):
        data = self.reader.read(n)
        if data is None or len(data) < n:
            raise Closed
        return data

    def _frame(self):
        first, second = self._exact(2)
        size = second & 0x7f
        if size == 126:
            size = struct.unpack('>H', self._exact(2))[0]
        elif size == 127:
            size = struct.unpack('>Q', self._exact(8))[0]
        # O cliente só manda mensagens pequenas; qualquer coisa enorme ou sem máscara é inválida.
        if size > 1_000_000 or not second & 0x80:
            raise Closed
        mask = self._exact(4)
        data = self._exact(size)
        if size:
            key = (mask * (size // 4 + 1))[:size]
            data = (int.from_bytes(data, 'big') ^ int.from_bytes(key, 'big')).to_bytes(size, 'big')
        return first & 0x0f, data

    def read(self, n):
        """Lê n bytes do fluxo, juntando quantos quadros forem necessários."""
        while len(self.pending) < n:
            op, data = self._frame()
            if op == 8:
                raise Closed
            if op == 9:
                self.send(data, 0xA)
            elif op in (0, 1, 2):
                self.pending += data
        out, self.pending = self.pending[:n], self.pending[n:]
        return out

    def send(self, data, op=2):
        size = len(data)
        head = bytes([0x80 | op]) + (bytes([size]) if size < 126 else b'\x7e' + struct.pack('>H', size)
                                     if size < 65536 else b'\x7f' + struct.pack('>Q', size))
        try:
            with self.lock:
                self.sock.sendall(head + data)
        except OSError:
            raise Closed from None

    def close(self, code=1000, reason=''):
        # Só avisa se ninguém estiver no meio de um envio; senão, derruba direto.
        if self.lock.acquire(timeout=.3):
            try:
                text = reason.encode('utf-8')[:120].decode('utf-8', 'ignore').encode('utf-8')     # o limite é 123
                self.sock.sendall(bytes([0x88, 2 + len(text)]) + struct.pack('>H', code) + text)
            except OSError:
                pass
            finally:
                self.lock.release()
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
