# Arquitetura

```
Celular (app Android ou navegador)              PC com Windows ou Ubuntu
┌──────────────────────────┐   HTTP, porta 8000  ┌──────────────────────────────┐
│ apk/www                  │ ──────────────────► │ neoshell_core.py             │
│ index.html, app.js,      │   /api/...?key=     │ servidor, comandos, monitor  │
│ style.css                │ ◄────────────────── │              ▲               │
└──────────────────────────┘        JSON         │ NeoShell.py  │ janela PyQt6  │
                                                 └──────────────────────────────┘
```

Não há servidor externo. A única chamada à internet é a consulta de versão no GitHub.

## Arquivos

| Caminho | Função |
|---|---|
| `NeoShell.py` | Janela, bandeja, temas e instância única. Não contém regra de servidor. |
| `neoshell_linux.py` | Partes próprias do Ubuntu: captura, mouse, teclado, som, mídia, firewall e atalhos. Não importa PyQt. |
| `neoshell_core.py` | Configuração, servidor HTTP, comandos do sistema, som, mídia e monitor. Não importa PyQt. |
| `neoshell_screen.py` | Controle da tela: servidor VNC (RFB 3.8 sobre WebSocket), captura, compressão, mouse e teclado. |
| `static/` | Logo, ícones e fontes da janela. |
| `apk/www/` | Interface do celular. **O PC serve esta mesma pasta** no navegador. |
| `apk/www/screen.js` | Visualizador da tela: gestos, zoom, teclado e reconexão, sobre o noVNC. |
| `apk/www/vendor/novnc.js` | noVNC em um arquivo só. Gerado por `apk/gerar-novnc.mjs`; não editar. |
| `apk/preparar-android.mjs` | Cria o projeto Android, libera HTTP e aplica os ícones de `apk/recursos/`. |
| `NeoShell.spec`, `version_info.txt` | Receita do PyInstaller e dados de versão do `.exe`. |
| `compilar-linux.sh` | Gera o pacote `.deb`. |
| `teste_linux.py` | Testes do teclado, do volume e dos atalhos no Linux. |
| `teste_windows.py` | Testes da leitura da GPU no Windows. Mostra também os valores do PC. |
| `compilar-windows.bat`, `apk/compilar-apk.bat` | Compilação com dois cliques. |
| `_original/` | Arquivos da versão 2.4 antes das mudanças. Só para consulta. |

## API

Toda rota `/api/` exige `?key=CHAVE`. Sem a chave certa, responde 401.

| Método | Rota | Resposta ou efeito |
|---|---|---|
| GET | `/api/ping` | `online`, `ip`, `name`, `system` (`windows` ou `linux`) |
| GET | `/api/status` | `status`, `time` |
| GET | `/api/monitor` | `cpu`, `ram`, `disk`, `gpu` (0 a 100), `temp` (°C) e `ram_used`, `ram_total`, `vram_used`, `vram_total` (bytes). `temp`, `gpu` e os dois `vram_` podem ser `null`. |
| GET | `/api/media/now` | `title`, `artist`, `album`, `is_playing` |
| GET | `/api/volume/get` | `level`, `muted` |
| GET | `/api/screen/info` | `enabled`, `monitors: [{width, height}]` |
| GET | `/api/screen/ws` | WebSocket da tela. Parâmetros: `monitor` (0, 1...), `mode` (`fast`, `balanced`, `sharp`), `view=1` (só ver). |
| GET | `/api/apps` | `apps: [{name, file}]`, `path` |
| POST | `/api/lock`, `sleep`, `shutdown`, `reboot` | Energia. Desligar e reiniciar esperam 10 s. |
| POST | `/api/explorer`, `minimize_all`, `task_manager`, `close_app` | Ações do sistema |
| POST | `/api/media/playpause`, `next`, `prev`, `stop` | Mídia |
| POST | `/api/volume/set?level=N`, `/api/volume/mute` | Volume |
| POST | `/api/open_browser?query=` | Abre o endereço ou busca no Google |
| POST | `/api/run/ARQUIVO` | Abre um item da pasta de aplicativos |
| POST | `/api/open_apps_folder` | Abre a pasta no PC |
| POST | `/api/command` | Corpo `{"cmd": "..."}` |
| POST | `/api/command/batch` | Corpo `{"commands": ["...", "..."]}` |

O QR Code contém `NEOSHELL://IP:PORTA?key=CHAVE`. Esse formato e as rotas são iguais aos da versão original, então o APK original também conecta.

O app guarda o `system` de cada PC e, no Linux, aplica `LINUX_ACTIONS` (`app.js`) e `LINUX_KEYS` (`screen.js`). Só mudam textos e teclas: as rotas são as mesmas. Sem o campo, o app considera Windows.

## Controle da tela

```
noVNC + screen.js  ──pede quadro──►  Session.read_loop   (mouse e teclado via SendInput)
                   ◄──JPEG (Tight)── Session.write_loop  (captura GDI, diferença, compressão)
```

- **Protocolo:** RFB 3.8, o do VNC. A segurança é "nenhuma" no RFB porque a chave já foi conferida no HTTP, antes de abrir o WebSocket. Não existe porta 5900 aberta.
- **Ritmo:** o servidor só envia depois que o cliente pede, então a rede lenta reduz os quadros em vez de acumular atraso. São até 30 por segundo com toques ou mudanças grandes, e 8 com a tela parada.
- **Imagem:** a tela é dividida em blocos de 32 px e só os que mudaram são enviados. Movimento sai em qualidade menor; 0,4 s depois de parar, esses blocos são reenviados nítidos.
- **Teclado:** caracteres vão como Unicode, sem depender do layout do Windows. Com Ctrl, Alt ou Win apertado, vão como tecla de verdade, para os atalhos funcionarem.
- **Limites:** duas sessões ao mesmo tempo, uma por aparelho. Quem some da rede é derrubado em 30 s e as teclas presas são soltas.
- **Códigos de fechamento do WebSocket:** 4001 encerrado no PC, 4002 ocupado, 4003 aberto em outra janela.
- **Ponteiro:** o servidor desenha o do Windows na imagem. No modo Touchpad o app desenha outro, maior, que responde sem esperar a rede.

## Linux

O núcleo e o servidor de tela são os mesmos. Fora do Windows, `neoshell_core.py` chama `neoshell_linux.py`, e `neoshell_screen.py` troca `Capture`, `Input` e `monitors` pelos dele.

| Função | Windows | Ubuntu |
|---|---|---|
| Captura | GDI | `org.gnome.Mutter.ScreenCast` e PipeWire (GStreamer) |
| Mouse e teclado | `SendInput` | `org.gnome.Mutter.RemoteDesktop` |
| Volume | `pycaw` | `wpctl` |
| Música | `winrt` | MPRIS, no D-Bus |
| Desligar e reiniciar | `shutdown /t 10` | `systemd-run --on-active=10 systemctl ...` |
| Minimizar e fechar janela | PowerShell | `Super+D` e `Alt+F4`, pelo RemoteDesktop |
| Firewall | `netsh` | `pkexec ufw`, com uma pergunta por porta (`firewall_port`) |
| Aplicativos | `.lnk`, `.url`, `.exe`, `.bat` | `.desktop`, `.sh`, `.AppImage` |

- **Por que o Mutter direto:** o portal do Wayland pede confirmação no PC, o que impede o uso à distância. As interfaces do Mutter não pedem, mas só existem no GNOME e podem mudar entre versões.
- **Sessão única:** no Linux, `Input` manda os eventos pela sessão aberta em `Capture` (`Session.capture`), porque a posição do mouse é relativa a ela.
- **Acentos:** o Mutter descarta caracteres sem tecla no layout atual. `typing_sequence` usa tecla morta e letra ("´" e "a") e, sem tecla morta, `Ctrl+Shift+U` com o código Unicode. A pausa `KEY_GAP` evita que o IBus troque a ordem das letras.
- **Bloqueio:** o GNOME congela a imagem sem avisar. `Capture.grab` consulta o `org.gnome.ScreenSaver` a cada segundo.
- **Encerrar no GNOME:** o indicador laranja fecha a sessão, e o celular recebe o código 4001.
- **Pacote:** o `.deb` leva o código em Python e usa o PyQt6 e as bibliotecas do Ubuntu. Fica em `/usr/share/neoshell`.

## Threads

- **Interface:** a thread principal do Qt. Um timer de 1 s lê o estado do núcleo e só redesenha o que mudou.
- **Servidor:** uma thread por requisição (`ThreadingHTTPServer`).
- **Som e mídia:** uma thread permanente para cada. As APIs COM e WinRT exigem inicialização por thread, por isso os imports ficam dentro das funções.
- **Tela:** duas threads por sessão (entrada e saída) e três para comprimir JPEG.
- **Monitor:** mede a cada 1,5 s e guarda 60 leituras. A API devolve a última, sem medir de novo. A GPU vem da NVML (NVIDIA, nos dois sistemas), dos contadores de desempenho com o DXGI (AMD e Intel, no Windows) ou de `/sys/class/drm` (AMD, no Linux). Com mais de uma placa, vale a que tem mais memória.

## Temas

As cores existem em dois lugares e devem andar juntas: `THEMES` em `NeoShell.py` e as variáveis no topo de `apk/www/style.css` (`:root` é o escuro; `:root[data-theme="light"]`, o claro). Há duas versões da cor de destaque: `accent`/`--amber` para texto e `fill`/`--amber-fill` para preenchimento. O âmbar claro não tem contraste para texto em fundo branco.

A escolha fica em `config.json` no PC e em `localStorage` (`neoshell_theme`) no celular.

## Dados

- PC: `.neoshell/config.json`, ao lado do `.exe` ou, no Ubuntu, em `~/.local/share/neoshell`, com `secret_key`, `port`, `apps_path`, `auto_start`, `auto_start_server`, `screen_enabled`, `firewall_port` e `theme`.
- Celular: `localStorage`, com o prefixo `neoshell_` (PCs, comandos, painel, PIN e tema).

No `.exe`, `RESOURCE_DIR` é a pasta temporária do PyInstaller, só com arquivos embutidos. `BASE_DIR` é a pasta do `.exe`, onde ficam os dados do usuário.

## Modo navegador

Sem `window.Capacitor`, o `app.js` entra em `WEB_MODE`: esconde a câmera, as notificações e o PIN (que dependem do app) e abre o cadastro já com o IP e a porta preenchidos.

## Limites conhecidos

- A conexão é HTTP sem criptografia e a chave vai na URL.
- Quem tem a chave executa qualquer comando. É o propósito do programa, então a chave é a única barreira.
- O `.exe` não tem assinatura digital.
- O controle da tela não alcança a tela de bloqueio, o UAC nem janelas de administrador. Para isso seria preciso instalar um serviço do Windows.
- Em notebooks com placa NVIDIA separada, a leitura a cada 1,5 s pode impedir a placa de desligar para economizar bateria.
- No Linux, o controle da tela exige o GNOME em Wayland.
- Som do PC e área de transferência não são transmitidos.
