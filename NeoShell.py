"""NeoShell: janela, bandeja e temas. O servidor e as ações ficam em neoshell_core.py."""
import os
import re
import sys
import threading
import time
import urllib.error
from io import BytesIO
from pathlib import Path

import qrcode
from PyQt6.QtCore import (QFile, QLibraryInfo, QLocale, QPointF, QRectF, QSize, Qt, QTimer, QTranslator, QUrl,
                          pyqtSignal)
from PyQt6.QtGui import (QAction, QColor, QDesktopServices, QFont, QFontDatabase, QIcon, QImage, QIntValidator,
                         QLinearGradient, QPainter, QPainterPath, QPen, QPixmap)
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout,
                             QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
                             QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QSystemTrayIcon, QVBoxLayout,
                             QWidget)

import neoshell_core as core

SYSTEM = 'Windows' if core.IS_WINDOWS else 'sistema'
# No Linux, um nome simples iria para /tmp, que é dividida entre os usuários.
INSTANCE_NAME = 'NeoShell_SingleInstance' if core.IS_WINDOWS else \
    os.path.join(os.environ.get('XDG_RUNTIME_DIR') or str(core.BASE_DIR), 'neoshell.sock')
SANS, BOLD, BLACK, ICONS = 'NeoShell Sans', 'NeoShell Sans Bold', 'NeoShell Sans Black', 'Phosphor-Light'

# Mesmas cores do app Android (apk/www/style.css). "accent" é para texto; "fill", para preenchimento.
THEMES = {
    'dark': dict(bg='#0d0f12', side='#111418', card='#171a1f', field='#0f1114', hover='#22262d', line='#282d35',
                 text='#f1f2f4', dim='#b2b7bf', mute='#868d97', accent='#e8a33d', fill='#e8a33d', fill_hover='#f0b95e',
                 ink='#1b1307', soft='#33291a', green='#59c08c', red='#ee7a7d', red_soft='#351f22', chart2='#6f9bd1'),
    'light': dict(bg='#f4f2ee', side='#fbfaf7', card='#ffffff', field='#f7f5f1', hover='#ebe7df', line='#ded9cf',
                  text='#1d1b17', dim='#4d4942', mute='#6d685f', accent='#8f5600', fill='#e8a33d', fill_hover='#df9730',
                  ink='#1b1307', soft='#f8e8cc', green='#1b7a4b', red='#c0353a', red_soft='#fae7e6', chart2='#3f74b3'),
}

# Códigos da fonte Phosphor Light (lista completa em apk/www/assets/phosphor/phosphor.css).
GLYPHS = {}


def load_glyphs():
    names = ('house app-window gear info sun moon circle-half power qr-code copy eye eye-slash folder-open plus trash '
             'x arrows-clockwise shield-check check arrow-square-out wifi-high play')
    css = (core.WEB_DIR / 'assets' / 'phosphor' / 'phosphor.css').read_text(encoding='utf-8')
    codes = dict(re.findall(r'\.ph-light\.ph-([a-z0-9-]+):before\s*{\s*content:\s*"\\([0-9a-f]+)"', css))
    GLYPHS.update({n: chr(int(codes[n], 16)) for n in names.split()})


def font(size, family=SANS):
    f = QFont(family)
    f.setPixelSize(size)
    return f


def icon(name, color, size=20):
    scale = 3
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    p.setFont(font(size * scale, ICONS))
    p.setPen(QColor(color))
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, GLYPHS[name])
    p.end()
    pm.setDevicePixelRatio(scale)
    return QIcon(pm)


def logo_pixmap(size, color):
    """Logo branca sobre um quadrado arredondado na cor indicada."""
    scale = 3
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    s = size * scale
    p.drawRoundedRect(QRectF(0, 0, s, s), s * .24, s * .24)
    img = QPixmap(str(core.STATIC_DIR / 'logo.png'))
    m = s * .2
    p.drawPixmap(QRectF(m, m, s - 2 * m, s - 2 * m), img, QRectF(img.rect()))
    p.end()
    pm.setDevicePixelRatio(scale)
    return pm


def stylesheet(c):
    return f'''
    * {{ font-family: "{SANS}"; font-size: 14px; color: {c['text']}; outline: none; }}
    QWidget#root, QStackedWidget, QScrollArea, QWidget#page {{ background: {c['bg']}; border: none; }}
    QWidget#side {{ background: {c['side']}; border-right: 1px solid {c['line']}; }}
    QLabel {{ background: transparent; }}
    QLabel#brand {{ font-family: "{BLACK}"; font-size: 20px; }}
    QLabel#h1 {{ font-family: "{BLACK}"; font-size: 28px; }}
    QLabel#h2 {{ font-family: "{BOLD}"; font-size: 16px; }}
    QLabel#state {{ font-family: "{BLACK}"; font-size: 26px; }}
    QLabel#number {{ font-family: "{BLACK}"; font-size: 28px; }}
    QLabel#dim {{ color: {c['dim']}; }}
    QLabel#mute {{ color: {c['mute']}; font-size: 13px; }}
    QLabel#value {{ font-family: "{BOLD}"; font-size: 15px; }}
    QLabel#error {{ color: {c['red']}; font-size: 13px; }}
    QLabel#notice {{ background: {c['soft']}; color: {c['accent']}; border-radius: 10px; padding: 10px 14px; font-size: 13px; }}
    QFrame#card {{ background: {c['card']}; border: 1px solid {c['line']}; border-radius: 16px; }}
    QFrame#live {{ background: {c['soft']}; border: 1px solid {c['accent']}; border-radius: 14px; }}
    QLabel#livetext {{ color: {c['accent']}; font-family: "{BOLD}"; font-size: 15px; }}
    QFrame#rule {{ background: {c['line']}; border: none; max-height: 1px; min-height: 1px; }}
    QFrame#qr {{ background: #ffffff; border: 1px solid {c['line']}; border-radius: 14px; }}

    QPushButton {{ background: {c['card']}; border: 1px solid {c['line']}; border-radius: 10px; padding: 0 16px;
                   min-height: 40px; font-family: "{BOLD}"; }}
    QPushButton:hover {{ background: {c['hover']}; }}
    QPushButton:focus {{ border-color: {c['accent']}; }}
    QPushButton:disabled {{ color: {c['mute']}; }}
    QPushButton#primary {{ background: {c['fill']}; color: {c['ink']}; border-color: {c['fill']}; }}
    QPushButton#primary:hover {{ background: {c['fill_hover']}; }}
    QPushButton#primary:focus {{ border-color: {c['text']}; }}
    QPushButton#danger {{ background: {c['red_soft']}; color: {c['red']}; border-color: {c['red_soft']}; }}
    QPushButton#danger:hover, QPushButton#danger:focus {{ border-color: {c['red']}; }}
    QPushButton#small {{ padding: 0 10px; min-height: 34px; font-size: 13px; }}
    QPushButton#small:hover {{ border-color: {c['mute']}; }}
    QPushButton#danger:disabled {{ background: {c['card']}; color: {c['mute']}; border-color: {c['line']}; }}
    QPushButton#nav {{ background: transparent; border: 1px solid transparent; text-align: left; padding: 0 14px;
                       min-height: 44px; font-family: "{SANS}"; font-size: 15px; color: {c['dim']}; }}
    QPushButton#nav:hover {{ background: {c['hover']}; }}
    QPushButton#nav:checked {{ background: {c['soft']}; color: {c['accent']}; font-family: "{BOLD}"; }}
    QPushButton#nav:focus {{ border-color: {c['accent']}; }}
    QPushButton#seg {{ background: transparent; border: 1px solid transparent; color: {c['dim']}; border-radius: 8px;
                       min-height: 36px; padding: 0 16px; }}
    QPushButton#seg:hover {{ background: {c['hover']}; }}
    QPushButton#seg:checked {{ background: {c['soft']}; color: {c['accent']}; }}
    QPushButton#seg:focus {{ border-color: {c['accent']}; }}
    QFrame#segbox {{ background: {c['field']}; border: 1px solid {c['line']}; border-radius: 11px; }}

    QLineEdit, QComboBox {{ background: {c['field']}; border: 1px solid {c['line']}; border-radius: 10px; padding: 0 12px;
                            min-height: 40px; selection-background-color: {c['fill']}; selection-color: {c['ink']}; }}
    QLineEdit:focus, QComboBox:focus {{ border-color: {c['accent']}; }}
    QComboBox::drop-down {{ border: none; width: 26px; }}
    QComboBox QAbstractItemView {{ background: {c['card']}; border: 1px solid {c['line']}; selection-background-color: {c['soft']};
                                   selection-color: {c['accent']}; }}
    QCheckBox {{ spacing: 12px; min-height: 32px; background: transparent; }}
    QCheckBox::indicator {{ width: 20px; height: 20px; border-radius: 6px; border: 1px solid {c['mute']}; background: {c['field']}; }}
    QCheckBox::indicator:checked {{ background: {c['fill']}; border-color: {c['fill']}; image: url("{c['check']}"); }}
    QCheckBox:focus {{ color: {c['accent']}; }}

    QListWidget {{ background: transparent; border: none; }}
    QListWidget::item {{ height: 52px; padding: 0 12px; border-bottom: 1px solid {c['line']}; }}
    QListWidget::item:hover {{ background: {c['hover']}; }}
    QListWidget::item:selected {{ background: {c['soft']}; color: {c['accent']}; }}
    QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {c['line']}; border-radius: 4px; min-height: 40px; }}
    QScrollBar::handle:vertical:hover {{ background: {c['mute']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QMenu {{ background: {c['card']}; border: 1px solid {c['line']}; padding: 6px; }}
    QMenu::item {{ padding: 8px 22px; border-radius: 6px; }}
    QMenu::item:selected {{ background: {c['soft']}; color: {c['accent']}; }}
    QMenu::separator {{ height: 1px; background: {c['line']}; margin: 5px 8px; }}
    QMessageBox, QDialog {{ background: {c['card']}; }}
    QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['line']}; padding: 5px; }}
    '''


# ============================================================
# PEÇAS DE INTERFACE
# ============================================================

def label(text='', name='', wrap=False):
    w = QLabel(text)
    w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def card(margins=22, spacing=12):
    frame = QFrame()
    frame.setObjectName('card')
    box = QVBoxLayout(frame)
    box.setContentsMargins(margins, margins - 2, margins, margins)
    box.setSpacing(spacing)
    return frame, box


def row(*items, spacing=10):
    box = QHBoxLayout()
    box.setSpacing(spacing)
    for item in items:
        if item is None:
            box.addStretch(1)
        elif isinstance(item, QWidget):
            box.addWidget(item)
        else:
            box.addLayout(item)
    return box


def gigabytes(value):
    return QLocale().toString(value / 1024 ** 3, 'f', 1 if value < 100 * 1024 ** 3 else 0) + ' GB'


def usage(used, total):
    """'1 GB / 16 GB'. O app mostra igual: usageText, em apk/www/app.js."""
    def text(value, digits):
        return f'{round(value / 1024 ** 3, digits):g}'.replace('.', ',')
    return f'{text(used, 1)} GB / {text(total, 0 if total >= 2 * 1024 ** 3 else 1)} GB'


class Chart(QWidget):
    """Gráfico de linha das últimas leituras (0 a 100%), com grade em 0, 50 e 100."""

    def __init__(self, samples, color_key):
        super().__init__()
        self.samples, self.color_key, self.colors = samples, color_key, THEMES['dark']
        self.setMinimumHeight(84)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c, color = self.colors, QColor(self.colors[self.color_key])
        area = QRectF(0, 6, self.width() - 36, self.height() - 12)
        p.setFont(font(11))
        for value in (0, 50, 100):
            y = area.bottom() - area.height() * value / 100
            p.setPen(QPen(QColor(c['line']), 1))
            p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            p.setPen(QColor(c['mute']))
            p.drawText(QRectF(area.right() + 6, y - 8, 30, 16), Qt.AlignmentFlag.AlignVCenter, f'{value}%')
        data = list(self.samples)
        if len(data) < 2:
            return
        step = area.width() / (self.samples.maxlen - 1)
        x0 = area.right() - step * (len(data) - 1)
        pts = [QPointF(x0 + i * step, area.bottom() - area.height() * v / 100) for i, v in enumerate(data)]
        line = QPainterPath(pts[0])
        for pt in pts[1:]:
            line.lineTo(pt)
        fill = QPainterPath(line)
        fill.lineTo(pts[-1].x(), area.bottom())
        fill.lineTo(pts[0].x(), area.bottom())
        grad = QLinearGradient(0, area.top(), 0, area.bottom())
        top, bottom = QColor(color), QColor(color)
        top.setAlpha(80)
        bottom.setAlpha(8)
        grad.setColorAt(0, top)
        grad.setColorAt(1, bottom)
        p.fillPath(fill, grad)
        p.setPen(QPen(color, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(line)


class Bar(QWidget):
    """Barra horizontal de ocupação (disco)."""

    def __init__(self):
        super().__init__()
        self.value, self.colors = 0, THEMES['dark']
        self.setFixedHeight(10)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        r = QRectF(self.rect())
        p.setBrush(QColor(self.colors['line']))
        p.drawRoundedRect(r, 5, 5)
        r.setWidth(max(10, r.width() * self.value / 100))
        p.setBrush(QColor(self.colors['red' if self.value >= 90 else 'fill']))
        p.drawRoundedRect(r, 5, 5)


class Segmented(QFrame):
    """Escolha entre poucas opções. Emite o valor quando o usuário clica."""
    chosen = pyqtSignal(str)

    def __init__(self, options):
        super().__init__()
        self.setObjectName('segbox')
        box = QHBoxLayout(self)
        box.setContentsMargins(3, 3, 3, 3)
        box.setSpacing(3)
        self.group, self.buttons = QButtonGroup(self), {}
        for value, text, glyph in options:
            b = QPushButton('  ' + text)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setObjectName('seg')
            b.setCheckable(True)
            b.setProperty('glyph', glyph)
            b.clicked.connect(lambda _, v=value: self.chosen.emit(v))
            self.group.addButton(b)
            box.addWidget(b)
            self.buttons[value] = b


# ============================================================
# JANELA
# ============================================================

class Window(QWidget):
    background_done = pyqtSignal(object)    # leva uma função de outra thread para a da interface

    def __init__(self):
        super().__init__()
        self.setObjectName('root')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowTitle('NeoShell')
        self.setWindowIcon(QIcon(str(core.RESOURCE_DIR / 'neoshell.ico')))
        self.setMinimumSize(1040, 680)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1200, screen.width() - 40), min(800, screen.height() - 60))
        self.background_done.connect(lambda fn: fn())

        self.colors = THEMES['dark']
        self.themed = []            # (botão, ícone, chave da cor)
        self.updating = False
        self.installer = None       # instalador da versão nova, se este PC puder se atualizar sozinho
        self.key_visible = False
        self.shown_state = None     # evita redesenhar o QR e a bandeja sem necessidade
        self.told_about_tray = False
        self.watching = set()       # IPs vendo a tela na última checagem
        self.listening = None               # celular que está com o som

        self.pages = QStackedWidget()
        for build in (self._home_page, self._apps_page, self._settings_page, self._about_page):
            self.pages.addWidget(build())
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._sidebar())
        layout.addWidget(self.pages, 1)

        self._setup_tray()
        QApplication.styleHints().colorSchemeChanged.connect(
            lambda _: self.apply_theme() if core.config['theme'] == 'system' else None)
        self.apply_theme()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        if core.config['auto_start_server']:
            core.server.start()
        self.refresh()
        self.check_updates(silent=True)

    # ---------- estrutura ----------

    def button(self, text, glyph, action, name='', color='text', tip=''):
        b = QPushButton('  ' + text if text else '')
        b.setObjectName(name)
        b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        b.setIconSize(QSize(20, 20))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda: action())
        if tip:
            b.setToolTip(tip)
            b.setAccessibleName(tip)
        self.themed.append((b, glyph, color))
        return b

    def _sidebar(self):
        side = QWidget()
        side.setObjectName('side')
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        side.setFixedWidth(232)
        box = QVBoxLayout(side)
        box.setContentsMargins(16, 22, 16, 18)
        box.setSpacing(6)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(36, '#d98a22'))
        box.addLayout(row(logo, label('NeoShell', 'brand'), None, spacing=12))
        box.addSpacing(20)
        self.nav = QButtonGroup(self)
        for i, (text, glyph) in enumerate((('Início', 'house'), ('Aplicativos', 'app-window'),
                                           ('Configurações', 'gear'), ('Sobre e ajuda', 'info'))):
            b = QPushButton('  ' + text)
            b.setObjectName('nav')
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setCheckable(True)
            b.setIconSize(QSize(20, 20))
            b.setProperty('glyph', glyph)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, n=i: self.go(n))
            self.nav.addButton(b, i)
            box.addWidget(b)
        self.nav.button(0).setChecked(True)
        box.addStretch(1)
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName('nav')
        self.theme_btn.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.theme_btn.setIconSize(QSize(20, 20))
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_btn.clicked.connect(lambda: self.set_theme('dark' if self.is_light else 'light'))
        box.addWidget(self.theme_btn)
        return side

    def go(self, index):
        self.nav.button(index).setChecked(True)
        self.pages.setCurrentIndex(index)
        if index == 1:
            self.load_apps()
        elif index == 2:
            self.load_settings()

    def _page(self, title):
        page = QWidget()
        page.setObjectName('page')
        box = QVBoxLayout(page)
        box.setContentsMargins(32, 26, 32, 28)
        box.setSpacing(16)
        box.addWidget(label(title, 'h1'))
        return page, box

    @staticmethod
    def _scroll(page):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(page)
        return area

    # ---------- Início ----------

    def _live_bar(self, action, *button):
        bar, text = QFrame(), label('', 'livetext')
        bar.setObjectName('live')
        box = QHBoxLayout(bar)
        box.setContentsMargins(18, 10, 10, 10)
        box.addWidget(text, 1)
        title, glyph, name, color = button or ('Encerrar', 'x', 'danger', 'red')
        box.addWidget(self.button(title, glyph, action, name, color))
        bar.hide()
        return bar, text

    def _home_page(self):
        page, box = self._page('Início')

        self.live, self.live_text = self._live_bar(core.close_screen_sessions)
        self.live_audio, self.live_audio_text = self._live_bar(lambda: core.close_audio_session())
        self.update_bar, self.update_text = self._live_bar(
            self.update_now, 'Atualizar', 'arrows-clockwise', '', 'text')
        box.addWidget(self.live)
        box.addWidget(self.live_audio)
        box.addWidget(self.update_bar)

        status, s = card()
        self.state = label('', 'state')
        self.state_info = label('', 'dim', wrap=True)
        self.client_info = label('', 'mute', wrap=True)
        self.toggle_btn = self.button('', 'power', self.toggle_server, 'primary', 'ink')
        self.open_btn = self.button('Abrir no navegador', 'arrow-square-out', self.open_browser)
        s.addWidget(label('Servidor', 'mute'))
        s.addWidget(self.state)
        s.addWidget(self.state_info)
        s.addWidget(self.client_info)
        s.addStretch(1)
        s.addWidget(self.toggle_btn)
        s.addWidget(self.open_btn)

        pair, q = card()
        pair.setMinimumWidth(490)
        self.qr = QLabel()
        self.qr.setFixedSize(188, 188)
        self.qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_frame = QFrame()
        qr_frame.setObjectName('qr')
        qr_frame.setFixedSize(206, 206)
        qr_box = QVBoxLayout(qr_frame)
        qr_box.setContentsMargins(8, 8, 8, 8)
        qr_box.addWidget(self.qr)

        info = QVBoxLayout()
        info.setSpacing(3)
        info.addWidget(label('Conectar celular', 'h2'))
        info.addWidget(label('No app, toque em Adicionar PC e leia o QR Code.', 'dim', wrap=True))
        info.addSpacing(8)
        self.ip_combo = QComboBox()
        self.ip_combo.setToolTip('Este PC tem mais de uma rede. Escolha a mesma do celular.')
        self.ip_combo.currentIndexChanged.connect(lambda _: self.update_qr())
        self.ip_value, self.port_value, self.key_value = label('', 'value'), label('', 'value'), label('', 'value')
        self.eye_btn = self.button('Mostrar', 'eye', self.toggle_key, 'small', tip='Mostrar ou ocultar a chave')
        self.copy_btn = self.button('Copiar', 'copy', self.copy_key, 'small', tip='Copiar a chave')
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)
        ip_box = QVBoxLayout()
        ip_box.addWidget(self.ip_value)
        ip_box.addWidget(self.ip_combo)
        for r, (name, value) in enumerate((('IP', ip_box), ('Porta', self.port_value),
                                           ('Chave', self.key_value))):
            grid.addWidget(label(name, 'mute'), r, 0)
            grid.addWidget(value, r, 1) if isinstance(value, QWidget) else grid.addLayout(value, r, 1)
        info.addLayout(grid)
        info.addStretch(1)
        info.addLayout(row(self.eye_btn, self.copy_btn, None, spacing=8))
        q.addLayout(row(qr_frame, info, spacing=20))
        q.setAlignment(qr_frame, Qt.AlignmentFlag.AlignTop)

        top = QHBoxLayout()
        top.setSpacing(16)
        top.addWidget(status, 4)
        top.addWidget(pair, 5)
        box.addLayout(top)

        self.charts, self.numbers, self.captions = {}, {}, {}
        stats = QHBoxLayout()
        stats.setSpacing(16)
        for key, title, color in (('cpu', 'Processador', 'fill'), ('ram', 'Memória RAM', 'chart2'),
                                  ('gpu', 'GPU', 'green')):
            frame, b = card(20, 4)
            self.numbers[key], self.captions[key] = label('0%', 'number'), label('', 'mute')
            self.charts[key] = Chart(core.monitor.history[key], color)
            b.addWidget(label(title, 'h2'))
            b.addWidget(self.numbers[key])
            b.addWidget(self.captions[key])
            b.addWidget(self.charts[key], 1)
            stats.addWidget(frame, 3)
        self.gpu_card = frame
        frame, b = card(20, 4)
        self.numbers['disk'], self.captions['disk'] = label('0%', 'number'), label('', 'mute', wrap=True)
        self.disk_title, self.disk_bar = label('Disco', 'h2'), Bar()
        b.addWidget(self.disk_title)
        b.addWidget(self.numbers['disk'])
        b.addSpacing(10)
        b.addWidget(self.disk_bar)
        b.addSpacing(8)
        b.addWidget(self.captions['disk'])
        b.addStretch(1)
        stats.addWidget(frame, 2)
        box.addLayout(stats, 1)
        return page

    def toggle_server(self):
        core.server.stop() if core.server.running else core.server.start()
        self.refresh()

    def open_browser(self):
        QDesktopServices.openUrl(QUrl(f'http://{self.current_ip()}:{core.config["port"]}'))

    def current_ip(self):
        return self.ip_combo.currentText() or core.local_ips()[0]

    def toggle_key(self):
        self.key_visible = not self.key_visible
        self.shown_state = None
        self.refresh()

    def copy_key(self):
        QApplication.clipboard().setText(core.config['secret_key'])
        self.copy_btn.setIcon(icon('check', self.colors['green']))
        self.copy_btn.setText('  Copiada')
        QTimer.singleShot(1500, lambda: (self.copy_btn.setIcon(icon('copy', self.colors['text'])),
                                         self.copy_btn.setText('  Copiar')))

    def update_qr(self):
        if core.server.running:
            img = qrcode.make(core.pairing_uri(self.current_ip()), border=1)
            buffer = BytesIO()
            img.save(buffer)
            pm = QPixmap.fromImage(QImage.fromData(buffer.getvalue()))
            ratio = self.devicePixelRatioF()
            pm = pm.scaled(self.qr.size() * ratio, Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.FastTransformation)
            pm.setDevicePixelRatio(ratio)
            self.qr.setPixmap(pm)
            self.qr.setStyleSheet('')
        else:
            self.qr.setText('Ligue o servidor\npara ver o QR Code')
            self.qr.setStyleSheet('color: #6d685f;')

    def refresh(self):
        """Roda a cada segundo: medidores sempre, o resto só quando algo muda."""
        if self.isVisible() and '--screenshots' not in sys.argv and core.should_ask_firewall():
            QTimer.singleShot(0, self.ask_firewall)
        running, error = core.server.running, core.server.error
        self.refresh_screen_sessions()
        self.refresh_audio_session()
        if self.isVisible():
            m, d = core.monitor.last, core.monitor.details
            self.gpu_card.setVisible(m['gpu'] is not None)
            for key in ('cpu', 'ram', 'gpu', 'disk'):
                self.numbers[key].setText(f'{m[key] or 0:.0f}%')
            for chart in self.charts.values():
                chart.update()
            self.disk_bar.value = m['disk']
            self.disk_bar.update()
            temps = {'cpu': m['temp'], 'gpu': m['gpu_temp']}

            def caption(key, text):         # com alguma temperatura, os três ganham a linha, e os gráficos ficam alinhados
                line = f'Temp-{key.upper()}: {temps[key]} °C' if temps.get(key) else ''
                self.captions[key].setText(f'{text}\n{line}' if any(temps.values()) else text)
            caption('cpu', 'último minuto e meio')
            if m['gpu'] is not None:
                caption('gpu', 'VRAM ' + usage(m['vram_used'], m['vram_total']))
            if d:
                caption('ram', usage(m['ram_used'], m['ram_total']))
                self.disk_title.setText(f'Disco {d["drive"]}')
                self.captions['disk'].setText(f'{gigabytes(d["disk_free"])} livres de {gigabytes(d["disk_total"])}')
            client = core.last_client
            if not running:
                self.client_info.setText('')
            elif not client:
                self.client_info.setText('Nenhum celular se conectou ainda.')
            else:
                ago = int(time.time() - client[1])
                when = 'agora' if ago < 15 else f'há {ago} s' if ago < 60 else f'há {ago // 60} min'
                self.client_info.setText(f'Último acesso: {client[0]}, {when}.')

        ips = core.local_ips() if self.isVisible() or self.shown_state is None else None
        if ips and ips != [self.ip_combo.itemText(i) for i in range(self.ip_combo.count())]:
            chosen = self.ip_combo.currentText()
            self.ip_combo.blockSignals(True)
            self.ip_combo.clear()
            self.ip_combo.addItems(ips)
            if chosen in ips:
                self.ip_combo.setCurrentText(chosen)
            self.ip_combo.blockSignals(False)
            self.ip_combo.setVisible(len(ips) > 1)
            self.ip_value.setVisible(len(ips) == 1)
            self.ip_value.setText(ips[0])
            self.shown_state = None

        state = (running, error, core.config['port'], core.config['secret_key'], self.current_ip(), self.is_light)
        if state == self.shown_state:
            return
        self.shown_state = state
        self.state.setText('Ligado' if running else 'Erro ao ligar' if error else 'Desligado')
        self.state.setStyleSheet(f'color: {self.colors["green" if running else "red" if error else "text"]};')
        self.state_info.setText(
            f'Seu celular encontra este PC em {self.current_ip()}:{core.config["port"]}, na mesma rede Wi-Fi.' if running
            else error or 'Ligue o servidor para controlar este PC pelo celular.')
        self.toggle_btn.setText('  Desligar servidor' if running else '  Ligar servidor')
        self.toggle_btn.setObjectName('danger' if running else 'primary')
        self.toggle_btn.setIcon(icon('power', self.colors['red' if running else 'ink']))
        self.toggle_btn.style().unpolish(self.toggle_btn)
        self.toggle_btn.style().polish(self.toggle_btn)
        self.open_btn.setVisible(running)
        self.port_value.setText(str(core.config['port']))
        key = core.config['secret_key']
        self.key_value.setText(key if self.key_visible else '•' * min(len(key), 10))
        self.eye_btn.setText('  Ocultar' if self.key_visible else '  Mostrar')
        self.eye_btn.setIcon(icon('eye-slash' if self.key_visible else 'eye', self.colors['text']))
        self.update_qr()
        self.tray.setIcon(QIcon(logo_pixmap(32, '#2f9e68' if running else '#8a8f98')))
        self.tray.setToolTip('NeoShell: servidor ' + ('ligado' if running else 'desligado'))
        self.tray_toggle.setText('Desligar servidor' if running else 'Ligar servidor')

    def refresh_screen_sessions(self):
        """Quem está na frente do PC precisa sempre saber que a tela está sendo vista."""
        now = core.screen_sessions()
        ips = {ip for ip, _ in now}
        new = ips - self.watching
        self.watching = ips
        self.live.setVisible(bool(now))
        self.tray_stop_screen.setVisible(bool(now))
        if now:
            minutes = int(max(s for _, s in now) // 60)
            self.live_text.setText(f'Tela aberta no celular ({", ".join(sorted(ips))})'
                                   + (f' há {minutes} min' if minutes else ''))
        if new:
            self.tray.showMessage('Tela aberta no celular', f'{", ".join(sorted(new))} está vendo este PC. '
                                  'Para encerrar, abra o NeoShell.')

    def refresh_audio_session(self):
        """Quem está na frente do PC precisa saber por que ele está mudo e para onde o som vai."""
        now = core.audio_session()
        ip = now and now[0]
        self.live_audio.setVisible(bool(now))
        self.tray_stop_audio.setVisible(bool(now))
        if now:
            self.live_audio_text.setText(f'Som deste PC no celular ({ip})')
        if ip and ip != self.listening:
            self.tray.showMessage('Som deste PC no celular', f'{ip} está ouvindo este PC, que ficou mudo. '
                                  'Para encerrar, abra o NeoShell.')
        self.listening = ip

    # ---------- Aplicativos ----------

    def _apps_page(self):
        page, box = self._page('Aplicativos')
        box.addWidget(label('Estes atalhos aparecem no celular, em Aplicativos.', 'dim'))
        frame, b = card(12, 8)
        self.apps = QListWidget()
        self.apps.setIconSize(QSize(28, 28))
        self.apps.itemSelectionChanged.connect(lambda: self.remove_btn.setEnabled(bool(self.apps.selectedItems())))
        self.apps_empty = label('Nenhum atalho ainda.\nClique em Adicionar atalho e escolha um programa.', 'dim')
        self.apps_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        b.addWidget(self.apps, 1)
        b.addWidget(self.apps_empty, 1)
        self.remove_btn = self.button('Remover', 'trash', self.remove_app, 'danger', 'red')
        self.remove_btn.setEnabled(False)
        box.addLayout(row(self.button('Adicionar atalho', 'plus', self.add_app, 'primary', 'ink'),
                          self.button('Abrir pasta', 'folder-open', self.open_apps_folder),
                          self.button('Atualizar lista', 'arrows-clockwise', self.load_apps), None, self.remove_btn))
        box.addWidget(frame, 1)
        return page

    def load_apps(self):
        from PyQt6.QtCore import QFileInfo
        from PyQt6.QtWidgets import QFileIconProvider
        provider = QFileIconProvider()
        self.apps.clear()
        try:
            apps = core.list_apps()
        except OSError as e:
            apps = []
            QMessageBox.warning(self, 'NeoShell', f'Não foi possível abrir a pasta de aplicativos.\n{e}')
        for a in apps:
            path = core.apps_dir() / a['file']
            glyph = provider.icon(QFileInfo(str(path)))
            if path.suffix == '.desktop':
                name = core.linux.app_icon(path)
                glyph = QIcon(name) if name.startswith('/') else QIcon.fromTheme(name, glyph)
            item = QListWidgetItem(glyph, a['name'])
            item.setData(Qt.ItemDataRole.UserRole, a['file'])
            self.apps.addItem(item)
        self.apps.setVisible(bool(apps))
        self.apps_empty.setVisible(not apps)

    def add_app(self):
        if core.IS_WINDOWS:
            start = os.path.join(os.environ.get('ProgramData', 'C:\\'), r'Microsoft\Windows\Start Menu\Programs')
        else:
            start = '/usr/share/applications'
        dialog = QFileDialog(self, 'Escolha um programa ou atalho', start,
                             'Programas e atalhos (' + ' '.join('*' + e for e in core.APP_EXTENSIONS)
                             + ('' if core.IS_WINDOWS else ' *.AppImage') + ')')
        if not core.IS_WINDOWS:         # a janela do Qt aceita atalhos laterais; os do Snap ficam em outra pasta
            dialog.setOption(QFileDialog.Option.DontUseNativeDialog)
            dialog.setSidebarUrls([QUrl.fromLocalFile(p) for p in (
                start, '/var/lib/snapd/desktop/applications', str(Path.home() / '.local/share/applications'),
                str(Path.home())) if os.path.isdir(p)])
        dialog.setFileMode(QFileDialog.FileMode.ExistingFiles)
        dialog.setOption(QFileDialog.Option.DontResolveSymlinks)     # mantém o .lnk em vez do destino
        if not dialog.exec():
            return
        for name in dialog.selectedFiles():
            source = Path(name)
            try:
                if not core.IS_WINDOWS:
                    core.linux.add_app(source, core.apps_dir())
                elif source.suffix.lower() in ('.lnk', '.url'):
                    (core.apps_dir() / source.name).write_bytes(source.read_bytes())
                else:
                    create_shortcut(source, core.apps_dir() / (source.stem + '.lnk'))
            except Exception as e:
                QMessageBox.warning(self, 'NeoShell', f'Não foi possível adicionar “{source.stem}”.\n{e}')
        self.load_apps()

    def remove_app(self):
        item = self.apps.currentItem()
        if not item:
            return
        if self.confirm('Remover este atalho?', f'“{item.text()}” vai para a Lixeira.', 'Remover'):
            if not QFile.moveToTrash(str(core.apps_dir() / item.data(Qt.ItemDataRole.UserRole)))[0]:
                QMessageBox.warning(self, 'NeoShell', 'Não foi possível mover o arquivo para a Lixeira.')
            self.load_apps()

    def open_apps_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(core.apps_dir())))

    # ---------- Configurações ----------

    def _settings_page(self):
        page, box = self._page('Configurações')

        frame, b = card()
        self.theme_picker = Segmented((('light', 'Claro', 'sun'), ('dark', 'Escuro', 'moon'),
                                       ('system', 'Igual ao ' + SYSTEM, 'circle-half')))
        self.theme_picker.chosen.connect(self.set_theme)
        b.addLayout(row(label('Tema', 'h2'), None, self.theme_picker))
        box.addWidget(frame)

        frame, b = card()
        b.addWidget(label('Conexão', 'h2'))
        self.port_input, self.key_input = QLineEdit(), QLineEdit()
        self.port_input.setValidator(QIntValidator(1, 65535, self))
        self.port_input.setMaximumWidth(140)
        port = QVBoxLayout()
        port.setSpacing(6)
        port.addWidget(label('Porta', 'mute'))
        port.addWidget(self.port_input)
        key = QVBoxLayout()
        key.setSpacing(6)
        key.addWidget(label('Chave de acesso', 'mute'))
        key.addLayout(row(self.key_input, self.button('Gerar nova', 'arrows-clockwise',
                                                      lambda: self.key_input.setText(core.generate_key(12)))))
        b.addLayout(row(port, key, spacing=16))
        b.addWidget(label('Se mudar a porta ou a chave, leia o QR Code de novo no celular.', 'mute'))
        rule = QFrame()
        rule.setObjectName('rule')
        b.addWidget(rule)
        b.addLayout(row(label('O celular não conecta? O firewall pode estar bloqueando.', 'dim'), None,
                        self.button('Liberar no firewall', 'shield-check', self.open_firewall)))
        box.addWidget(frame)

        frame, b = card(spacing=6)
        b.addWidget(label('Controle da tela', 'h2'))
        self.screen_check = QCheckBox('Permitir ver e controlar a tela deste PC pelo celular')
        b.addWidget(self.screen_check)
        b.addWidget(label('Um aviso aparece aqui sempre que alguém abrir a tela. A imagem passa pela rede sem '
                          'criptografia: use só em redes de confiança.', 'mute', wrap=True))
        box.addWidget(frame)

        frame, b = card(spacing=6)
        b.addWidget(label('Som no celular', 'h2'))
        self.audio_check = QCheckBox('Permitir ouvir o som deste PC no celular')
        b.addWidget(self.audio_check)
        b.addWidget(label('Enquanto o celular toca, este PC fica mudo e um aviso aparece aqui. O microfone nunca é '
                          'usado. O som passa pela rede sem criptografia.', 'mute', wrap=True))
        box.addWidget(frame)

        frame, b = card()
        b.addWidget(label('Pasta de aplicativos', 'h2'))
        self.apps_input = QLineEdit()
        b.addLayout(row(self.apps_input, self.button('Escolher', 'folder-open', self.browse_folder)))
        box.addWidget(frame)

        frame, b = card(spacing=6)
        b.addWidget(label('Inicialização', 'h2'))
        self.startup_check = QCheckBox('Abrir o NeoShell junto com o ' + SYSTEM + ', na bandeja')
        self.autoserver_check = QCheckBox('Ligar o servidor ao abrir o NeoShell')
        b.addWidget(self.startup_check)
        b.addWidget(self.autoserver_check)
        box.addWidget(frame)

        self.settings_msg = label('', 'mute', wrap=True)
        save = self.button('Salvar', 'check', self.save_settings, 'primary', 'ink')
        save.setMinimumWidth(140)
        box.addLayout(row(self.settings_msg, None, save))
        box.addStretch(1)
        return self._scroll(page)

    def load_settings(self):
        c = core.config
        self.port_input.setText(str(c['port']))
        self.key_input.setText(c['secret_key'])
        self.apps_input.setText(c['apps_path'])
        self.screen_check.setChecked(c['screen_enabled'])
        self.audio_check.setChecked(c['audio_enabled'])
        self.startup_check.setChecked(c['auto_start'])
        self.autoserver_check.setChecked(c['auto_start_server'])
        self.settings_msg.setText('')

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, 'Pasta de aplicativos', self.apps_input.text())
        if folder:
            self.apps_input.setText(str(Path(folder)))

    def settings_error(self, text):
        self.say(self.settings_msg, text, 'error')

    @staticmethod
    def say(widget, text, name='mute'):
        widget.setObjectName(name)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.setText(text)

    def save_settings(self):
        port, key = self.port_input.text().strip(), self.key_input.text().strip()
        if not port.isdigit() or not 1 <= int(port) <= 65535:
            return self.settings_error('A porta precisa ser um número de 1 a 65535.')
        if len(key) < 6 or not re.fullmatch(r'[A-Za-z0-9_-]+', key):
            return self.settings_error('A chave precisa de 6 ou mais caracteres: letras sem acento, números, - ou _.')
        folder = Path(self.apps_input.text().strip() or core.BASE_DIR / 'NeoShellApps')
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            return self.settings_error('Não foi possível usar essa pasta de aplicativos.')
        try:
            core.set_startup(self.startup_check.isChecked())
        except OSError as e:
            return self.settings_error(f'Não foi possível mudar a inicialização: {e}')
        restart = core.server.running and int(port) != core.config['port']
        if restart:
            core.server.stop()
        core.config.update(port=int(port), secret_key=key, apps_path=str(folder),
                           screen_enabled=self.screen_check.isChecked(),
                           audio_enabled=self.audio_check.isChecked(),
                           auto_start=self.startup_check.isChecked(),
                           auto_start_server=self.autoserver_check.isChecked())
        core.save_config()
        if not self.screen_check.isChecked():
            core.close_screen_sessions()
        if not self.audio_check.isChecked():
            core.close_audio_session()
        if restart and not core.server.start():
            self.refresh()
            return self.settings_error(core.server.error)
        self.refresh()
        self.say(self.settings_msg, 'Configurações salvas.')

    def ask_firewall(self):
        if not core.should_ask_firewall():
            return
        core.config['firewall_port'] = core.config['port']
        core.save_config()
        box = QMessageBox(QMessageBox.Icon.NoIcon, 'NeoShell', 'Liberar o NeoShell no firewall?', parent=self)
        box.setInformativeText(f'O firewall do Ubuntu está ligado e pode impedir o celular de conectar. '
                               f'Para liberar a porta {core.config["port"]}, o Ubuntu vai pedir sua senha.')
        yes = box.addButton('Liberar', QMessageBox.ButtonRole.AcceptRole)
        box.addButton('Agora não', QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            self.go(2)      # a página Configurações mostra o resultado
            self.open_firewall()

    def open_firewall(self):
        if core.request_firewall_as_admin():
            self.say(self.settings_msg, f'Porta {core.config["port"]} liberada. Tente conectar o celular de novo.')
        else:
            self.settings_error('A liberação foi cancelada.')

    # ---------- Sobre ----------

    def _about_page(self):
        page, box = self._page('Sobre e ajuda')
        frame, b = card()
        logo = QLabel()
        logo.setPixmap(logo_pixmap(56, '#d98a22'))
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(label(f'NeoShell {core.VERSION}', 'h2'))
        text.addWidget(label('Controle seu PC pelo celular, na rede local.', 'dim'))
        b.addLayout(row(logo, text, None, self.button('Verificar atualizações', 'arrows-clockwise', self.check_updates),
                        spacing=16))
        self.update_msg = label('', 'notice', wrap=True)
        self.update_msg.setOpenExternalLinks(True)
        self.update_msg.hide()
        b.addWidget(self.update_msg)
        self.update_btn = self.button('Atualizar', 'arrows-clockwise', self.update_now, 'primary', 'ink')
        self.update_btn.hide()
        b.addWidget(self.update_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        box.addWidget(frame)

        frame, b = card(spacing=10)
        b.addWidget(label('Como conectar o celular', 'h2'))
        for n, step in enumerate((
                'Conecte o PC e o celular na mesma rede Wi-Fi.',
                'Na página Início, confira se o servidor está ligado.',
                'No app NeoShell do Android, toque em Adicionar PC e depois em Ler QR Code.',
                'Sem o app? Abra no navegador do celular o endereço mostrado na página Início e digite a chave.',
                'Para usar o mouse e o teclado do PC, abra o PC no app e toque em Controlar a tela.',
                'Para ouvir o som do PC no celular, toque no botão do celular ao lado dos controles de música.'), 1):
            b.addWidget(label(f'{n}.  {step}', 'dim', wrap=True))
        box.addWidget(frame)

        frame, b = card(spacing=10)
        b.addWidget(label('Segurança', 'h2'))
        b.addWidget(label('Quem tem a chave de acesso pode ver a tela e executar qualquer comando neste PC. Não a compartilhe e não '
                          'libere a porta do NeoShell para a internet no roteador.', 'dim', wrap=True))
        box.addWidget(frame)

        frame, b = card(spacing=10)
        b.addWidget(label('Créditos', 'h2'))
        b.addWidget(label('Este é um fork do NeoShell 2.4, projeto original de rud1x (github.com/rud1x/NeoShell), sem vínculo com '
                          'esta edição. Português do Brasil, sob a licença GPL-3.0.', 'dim', wrap=True))
        box.addWidget(frame)
        box.addStretch(1)
        return self._scroll(page)

    def open_release(self):
        QDesktopServices.openUrl(QUrl(core.GITHUB_RELEASES))

    def _show_update_buttons(self, visible):
        self.update_bar.setVisible(visible)
        self.update_btn.setVisible(visible)
        for b in (self.update_btn, self.update_bar.findChild(QPushButton)):
            b.setEnabled(not self.updating)
            b.setText('  Atualizar' if self.installer else '  Baixar')

    def update_now(self):
        if not self.installer:
            return self.open_release()
        if (core.screen_sessions() or core.audio_session()) and not self.confirm(
                'Atualizar agora?', 'Um celular está usando a tela ou o som deste PC. A atualização encerra essa conexão.',
                'Atualizar'):
            return
        installer, self.updating = self.installer, True
        self._show_update_buttons(True)
        self._say_update('Baixando a atualização…')

        def progress(percent):
            text = ('Instalando…' if core.IS_WINDOWS else 'Digite sua senha para instalar.') if percent is None \
                else f'Baixando a atualização: {percent}%'
            self.background_done.emit(lambda: self._say_update(text))

        def work():
            try:
                core.install_update(installer, progress)
            except Exception as e:
                error = 'Sem permissão para gravar na pasta do NeoShell.' if core.IS_WINDOWS and isinstance(e, PermissionError) \
                    else 'Não foi possível baixar. Confira a internet.' if isinstance(
                        e, (urllib.error.URLError, TimeoutError, ConnectionError)) else str(e)
                self.background_done.emit(lambda: self._update_failed(error))
            else:
                self.background_done.emit(self.quit)
        threading.Thread(target=work, daemon=True).start()

    def _say_update(self, text):
        self.update_text.setText(text)
        self.update_msg.setText(text)
        self.update_msg.show()

    def _update_failed(self, error):
        self.updating = False
        self._show_update_buttons(True)
        self._say_update(f'{error} Seu NeoShell {core.VERSION} continua funcionando. '
                         f'<a style="color:{self.colors["accent"]}" href="{core.GITHUB_RELEASES}">Baixar pelo site</a>')

    def check_updates(self, silent=False):
        def work():
            try:
                result = core.published_version()
            except Exception:
                result = None
            self.background_done.emit(lambda: self._update_result(result, silent))
        threading.Thread(target=work, daemon=True).start()

    def _update_result(self, result, silent):
        if self.updating:
            return
        version, order, self.installer = result or (None, None, None)
        self._show_update_buttons(order == 1)
        if order == 1:
            self.update_text.setText(f'NeoShell {version} disponível. Você usa a {core.VERSION}.')
            if silent and not self.isVisible():
                self.tray.showMessage('Atualização do NeoShell', f'A versão {version} está disponível. Abra o NeoShell para atualizar.')
            self.update_msg.setText(f'Você tem a versão {core.VERSION}. A versão {version}, mais nova, está no GitHub. '
                                    f'<a style="color:{self.colors["accent"]}" href="{core.GITHUB_RELEASES}">Baixar pelo site</a>')
        elif silent:
            return
        elif not result:
            self.update_msg.setText('Não foi possível verificar. Confira a internet e tente de novo.')
        elif not version:
            self.update_msg.setText(f'Você tem a versão {core.VERSION}. O GitHub ainda não tem nenhuma versão publicada.')
        elif order == 0:
            self.update_msg.setText(f'A versão que você tem ({core.VERSION}) é a mesma versão que está no GitHub ({version}).')
        else:
            self.update_msg.setText(f'A versão que você tem ({core.VERSION}) é mais nova que a do GitHub ({version}).')
        self.update_msg.show()

    # ---------- tema ----------

    @property
    def is_light(self):
        return self.colors is THEMES['light']

    def set_theme(self, choice):
        core.config['theme'] = choice
        core.save_config()
        self.apply_theme()

    def apply_theme(self):
        choice = core.config['theme']
        hints = QApplication.styleHints()
        # Também muda a barra de título. "Unknown" segue o sistema.
        hints.setColorScheme({'light': Qt.ColorScheme.Light, 'dark': Qt.ColorScheme.Dark}
                             .get(choice, Qt.ColorScheme.Unknown))
        light = choice == 'light' or (choice != 'dark' and hints.colorScheme() == Qt.ColorScheme.Light)
        self.colors = c = THEMES['light' if light else 'dark']
        check = core.STATIC_DIR / 'check.png'
        QApplication.instance().setStyleSheet(stylesheet({**c, 'check': check.as_posix()}))
        for b, glyph, key in self.themed:
            b.setIcon(icon(glyph, c[key]))
        for b in self.nav.buttons() + list(self.theme_picker.buttons.values()):
            ic = icon(b.property('glyph'), c['dim'])
            ic.addPixmap(icon(b.property('glyph'), c['accent']).pixmap(20, 20), QIcon.Mode.Normal, QIcon.State.On)
            b.setIcon(ic)
        self.theme_btn.setText('  Usar tema escuro' if light else '  Usar tema claro')
        self.theme_btn.setIcon(icon('moon' if light else 'sun', c['dim']))
        self.theme_picker.buttons[choice if choice in ('light', 'dark') else 'system'].setChecked(True)
        for w in (*self.charts.values(), self.disk_bar):
            w.colors = c
            w.update()
        self.shown_state = None
        self.refresh()

    # ---------- bandeja e janela ----------

    def _setup_tray(self):
        self.tray = QSystemTrayIcon(self)
        menu = QMenu()
        self.tray_toggle = QAction('Ligar servidor', self)
        self.tray_toggle.triggered.connect(self.toggle_server)
        self.tray_stop_screen = QAction('Encerrar controle da tela', self)
        self.tray_stop_screen.triggered.connect(core.close_screen_sessions)
        self.tray_stop_screen.setVisible(False)
        self.tray_stop_audio = QAction('Devolver o som a este PC', self)
        self.tray_stop_audio.triggered.connect(lambda: core.close_audio_session())
        self.tray_stop_audio.setVisible(False)
        for text, slot in (('Abrir NeoShell', self.show_window), (self.tray_toggle, None), (self.tray_stop_screen, None),
                           (self.tray_stop_audio, None),
                           (None, None), ('Sair', self.quit)):
            if text is None:
                menu.addSeparator()
            elif slot is None:
                menu.addAction(text)
            else:
                menu.addAction(text).triggered.connect(slot)
        self.tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda r: self.show_window() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.setIcon(QIcon(logo_pixmap(32, '#8a8f98')))
        self.tray.show()

    def show_window(self):
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()
        self.refresh()

    def quit(self):
        self.tray.hide()
        core.server.stop()
        QApplication.quit()

    def confirm(self, title, text, action):
        box = QMessageBox(QMessageBox.Icon.NoIcon, 'NeoShell', title, parent=self)
        box.setInformativeText(text)
        yes = box.addButton(action, QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(box.addButton('Cancelar', QMessageBox.ButtonRole.RejectRole))
        box.exec()
        return box.clickedButton() is yes

    def closeEvent(self, event):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.quit()
            return
        event.ignore()
        self.hide()
        if not self.told_about_tray:
            self.told_about_tray = True
            self.tray.showMessage('NeoShell continua aberto', 'Clique no ícone ao lado do relógio para voltar. '
                                  'Para fechar de vez, use Sair no menu do ícone.')


def create_shortcut(target, link):
    import pythoncom
    from win32com.client import Dispatch
    pythoncom.CoInitialize()
    s = Dispatch('WScript.Shell').CreateShortcut(str(link))
    s.TargetPath = str(target)
    s.WorkingDirectory = str(target.parent)
    s.Save()


def another_instance_is_open():
    """Se o NeoShell já estiver aberto, pede para ele mostrar a janela."""
    sock = QLocalSocket()
    sock.connectToServer(INSTANCE_NAME)
    if not sock.waitForConnected(400):
        return False
    sock.write(b'show')
    sock.waitForBytesWritten(400)
    return True


def main():
    if core.IS_WINDOWS:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('neoshell.remote.desktop')
    app = QApplication(sys.argv)
    app.setApplicationName('NeoShell')
    app.setDesktopFileName('neoshell')      # liga a janela ao ícone do menu no Linux
    app.setStyle('Fusion')
    app.setQuitOnLastWindowClosed(False)
    QLocale.setDefault(QLocale(QLocale.Language.Portuguese, QLocale.Country.Brazil))
    translator = QTranslator(app)
    if translator.load('qtbase_pt_BR', QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translator)
    core.wait_previous_version()
    if another_instance_is_open():
        return 0

    for f in (core.STATIC_DIR / 'fonts').glob('*.ttf'):
        QFontDatabase.addApplicationFont(str(f))
    load_glyphs()
    core.monitor.start()
    core.recover_audio()
    app.commitDataRequest.connect(lambda _: core.close_audio_session(wait=True))      # o sistema vai desligar

    window = Window()
    QLocalServer.removeServer(INSTANCE_NAME)
    instance = QLocalServer()
    instance.listen(INSTANCE_NAME)
    instance.newConnection.connect(lambda: (instance.nextPendingConnection(), window.show_window()))
    if '--hidden' not in sys.argv:
        window.show()
        window.pages.setFocus()
    threading.Thread(target=core.remove_previous_version, daemon=True).start()
    if '--screenshots' in sys.argv:         # usado nos testes: salva cada página nos dois temas e sai
        QTimer.singleShot(6000, lambda: take_screenshots(window))
    return app.exec()


def take_screenshots(window):
    out = Path(sys.argv[sys.argv.index('--screenshots') + 1])
    saved = core.config['theme']
    for theme in ('light', 'dark'):
        window.set_theme(theme)
        for i in range(window.pages.count()):
            window.go(i)
            QApplication.processEvents()
            window.grab().save(str(out / f'{theme}-{i}.png'))
    window.set_theme(saved)
    window.quit()


if __name__ == '__main__':
    code = main()
    # Encerra mesmo que uma chamada COM/WinRT tenha ficado presa em segundo plano.
    os._exit(code)
