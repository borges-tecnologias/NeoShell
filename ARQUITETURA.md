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
| `neoshell_video.py` | Vídeo H.265 e H.264 da tela: escolha do codificador, ritmo e envio, pela PyAV (FFmpeg). |
| `neoshell_audio.py` | Som do PC no celular: captura, fila, mudo e devolução do som. |
| `neoshell_ws.py` | WebSocket usado pela tela, pelo vídeo e pelo som. |
| `static/` | Logo, ícones e fontes da janela. |
| `apk/www/` | Interface do celular. **O PC serve esta mesma pasta** no navegador. |
| `apk/www/screen.js` | Visualizador da tela: gestos, zoom, teclado e reconexão, sobre o noVNC. |
| `apk/www/video.js` | Vídeo da tela no celular: teste, decodificador, volta ao JPEG, opção de formato e detalhes da conexão. |
| `apk/www/audio.js` | Som do PC no celular: estado único dos botões, conexão, volume e segundo plano. |
| `apk/www/audio-worklet.js` | Fila que toca o som sem estalos e corrige o atraso. |
| `apk/www/vendor/novnc.js` | noVNC em um arquivo só. Gerado por `apk/gerar-novnc.mjs`; não editar. |
| `apk/preparar-android.mjs` | Cria o projeto Android, libera HTTP e o som em segundo plano, e aplica os ícones e o código de `apk/recursos/`. |
| `apk/recursos/java/` | Plugin `Som`: foco de áudio do Android (ligações) e Wi-Fi ativo com a tela apagada. |
| `apk/teste_som.mjs` | Teste da fila do som, com rede e relógio simulados. |
| `NeoShell.spec`, `version_info.txt` | Receita do PyInstaller e dados de versão do `.exe`. |
| `compilar-linux.sh` | Gera o pacote `.deb`. |
| `teste_linux.py` | Testes do teclado, do som e dos atalhos no Linux. |
| `teste_windows.py` | Testes da GPU no Windows. Mostra os valores do PC e confere se dá para capturar o som com ele mudo. |
| `compilar-windows.bat`, `apk/compilar-apk.bat` | Compilação com dois cliques. O APK sai em modo de teste. |
| `apk/compilar-apk.sh` | Gera o APK final, assinado com a chave do projeto. |
| `_original/` | Arquivos da versão 2.4 antes das mudanças. Só para consulta. |

## API

Toda rota `/api/` exige `?key=CHAVE`. Sem a chave certa, responde 401.

| Método | Rota | Resposta ou efeito |
|---|---|---|
| GET | `/api/ping` | `online`, `ip`, `name`, `system` (`windows` ou `linux`) |
| GET | `/api/status` | `status`, `time` |
| GET | `/api/monitor` | `cpu`, `ram`, `disk`, `gpu` (0 a 100), `temp` e `gpu_temp` (°C, do processador e da GPU) e `ram_used`, `ram_total`, `vram_used`, `vram_total` (bytes). `temp`, `gpu_temp`, `gpu` e os dois `vram_` podem ser `null`. |
| GET | `/api/media/now` | `title`, `artist`, `album`, `is_playing` |
| GET | `/api/volume/get` | `level`, `muted` |
| GET | `/api/screen/info` | `enabled`, `monitors: [{width, height}]`, `video` (formatos que o PC oferece) |
| GET | `/api/screen/ws` | WebSocket da tela. Parâmetros: `monitor` (0, 1...), `mode` (`fast`, `balanced`, `sharp`), `view=1` (só ver), `id` (qualquer texto, para ligar o vídeo a esta sessão). |
| GET | `/api/screen/video` | WebSocket do vídeo da tela. Parâmetros: `id` (o mesmo de `ws`) e `format` (`h265` ou `h264`). As mensagens estão descritas no início de `neoshell_video.py`. |
| GET | `/api/audio/info` | `enabled` |
| GET | `/api/audio/ws` | WebSocket do som. O PC manda PCM de 16 bits, 48 kHz, estéreo, em blocos de 20 ms. O celular manda um byte: 0 devolve o som, 1 está vivo, 2 está tocando. |
| GET | `/api/apps` | `apps: [{name, file}]`, `path` |
| POST | `/api/lock`, `sleep`, `shutdown`, `reboot` | Energia. Desligar e reiniciar esperam 10 s. |
| POST | `/api/explorer`, `minimize_all`, `task_manager`, `close_app` | Ações do sistema |
| POST | `/api/media/playpause`, `next`, `prev`, `stop` | Mídia |
| POST | `/api/volume/set?level=N`, `/api/volume/mute` | Volume. Com o som no celular, `set` não tira o mudo do PC e `mute` é recusado. |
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
                   ◄──JPEG (Tight)── Session.write_loop  (captura, diferença, compressão)
```

- **Protocolo:** RFB 3.8, o do VNC. A segurança é "nenhuma" no RFB porque a chave já foi conferida no HTTP, antes de abrir o WebSocket. Não existe porta 5900 aberta.
- **Ritmo:** o servidor só envia depois que o cliente pede, então a rede lenta reduz os quadros em vez de acumular atraso. São até 60 por segundo com toques ou mudanças grandes, e 8 com a tela parada.
- **Imagem:** a tela é dividida em blocos de 32 px e só os que mudaram são enviados. Movimento sai em qualidade menor; 0,4 s depois de parar, esses blocos são reenviados nítidos.
- **Vídeo:** usa a mesma captura e a mesma sessão, em outro WebSocket. O JPEG aparece primeiro; o PC só para de mandá-lo quando o celular avisa que desenhou um quadro de vídeo. Se o vídeo fechar, por qualquer motivo, o JPEG recomeça com a imagem inteira. No máximo 3 quadros ficam a caminho: com rede ou celular lento caem os quadros por segundo, não a resposta.
- **Nitidez e rede:** 0,4 s depois de parar, o PC manda a tela em blocos JPEG 4:4:4, que o celular desenha sobre o vídeo; o primeiro movimento grande interrompe a fila. A cada meio segundo, `Video._adapt` compara o tempo de chegada dos quadros com o melhor já visto e ajusta a taxa. Se três reduções não ajudam, a demora é do celular, e a taxa volta ao normal.
- **Teclado:** caracteres vão como Unicode, sem depender do layout do Windows. Com Ctrl, Alt ou Win apertado, vão como tecla de verdade, para os atalhos funcionarem.
- **Limites:** duas sessões ao mesmo tempo, uma por aparelho. Quem some da rede é derrubado em 30 s e as teclas presas são soltas.
- **Códigos de fechamento do WebSocket:** 4001 encerrado no PC, 4002 ocupado, 4003 aberto em outra janela.
- **Ponteiro:** o servidor desenha o do Windows na imagem. No modo Touchpad o app desenha outro, maior, que responde sem esperar a rede.

## Som no celular

```
saída padrão ──WASAPI loopback ou PipeWire──► Stream (20 ms) ──WebSocket──► fila de 100 ms ──► alto-falante
```

- **Captura:** é o que a saída padrão está tocando, nunca o microfone. O sistema converte qualquer formato. Sem som tocando, o servidor manda silêncio para a conexão não cair.
- **Mudo:** só acontece depois que o celular avisa que está tocando. O estado anterior é respeitado: quem já estava mudo continua mudo.
- **Devolução:** no botão, no **Encerrar**, ao parar o servidor, ao sair, ao trocar a saída padrão e após 5 s sem notícia do celular. `som-mudo.json` guarda as saídas silenciadas, e `recover` as devolve na próxima abertura se o programa cair.
- **Atraso:** no PC, a fila guarda 200 ms e descarta o mais antigo. No celular, a velocidade muda 0,5% para compensar os relógios, e um atraso maior que 400 ms é pulado com uma transição de 5 ms.
- **Um celular por vez:** o novo assume e o anterior recebe o código 4003. O código 4004 traz o motivo de uma falha no PC. Os demais são os da tela.
- **Segundo plano:** o som sai pelo WebView, mantido por um serviço `mediaPlayback`. O sinal de vida responde aos dados que chegam, porque o Android atrasa timers com a tela apagada.
- **Navegador:** em `http://IP` não existe AudioWorklet. A mesma fila toca em pedaços de `AudioBufferSourceNode`, e o som pode parar com a tela apagada.

## Linux

O núcleo e o servidor de tela são os mesmos. Fora do Windows, `neoshell_core.py` chama `neoshell_linux.py`, e `neoshell_screen.py` troca `Capture`, `Input` e `monitors` pelos dele.

| Função | Windows | Ubuntu |
|---|---|---|
| Captura | Desktop Duplication (`ddagrab`, do FFmpeg, pela PyAV); GDI de reserva | `org.gnome.Mutter.ScreenCast` e PipeWire (GStreamer) |
| Mouse e teclado | `SendInput` | `org.gnome.Mutter.RemoteDesktop` |
| Volume | `pycaw` | `wpctl` |
| Som no celular | WASAPI loopback (`comtypes`) | Monitor da saída, no PipeWire (GStreamer) |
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

## Atualização

`published_version` lê a última Release no GitHub e escolhe o instalador do sistema, com o SHA-256 (`digest`) que o GitHub calculou. O botão **Atualizar** só aparece com esse instalador; sem ele, o botão é **Baixar** e abre o site.

- **Windows:** o `.exe` novo é baixado ao lado do atual, que passa a se chamar `.antigo`. A versão nova abre, espera a anterior fechar (`--updated PID`) e apaga o `.antigo`. O nome do `.exe` não muda, para não quebrar atalhos.
- **Ubuntu:** o `.deb` vai para uma pasta temporária e é instalado com `pkexec apt-get`, que pede a senha.
- **Android:** `AtualizacaoPlugin.java` baixa o APK, confere e abre a instalação do sistema, que pede a confirmação.

## Threads

- **Interface:** a thread principal do Qt. Um timer de 1 s lê o estado do núcleo e só redesenha o que mudou.
- **Servidor:** uma thread por requisição (`ThreadingHTTPServer`).
- **Som e mídia:** uma thread permanente para cada. As APIs COM e WinRT exigem inicialização por thread, por isso os imports ficam dentro das funções.
- **Tela:** duas threads por sessão (entrada e saída) e três para comprimir JPEG.
- **Som no celular:** uma thread para captura e mudo, com COM próprio, e uma de envio por conexão. A leitura usa a thread da requisição.
- **Monitor:** mede a cada 1,5 s e guarda 60 leituras. A API devolve a última, sem medir de novo. A GPU vem da NVML (NVIDIA, nos dois sistemas), dos contadores de desempenho com o DXGI (AMD e Intel, no Windows) ou de `/sys/class/drm` (AMD, no Linux). Com mais de uma placa, vale a que tem mais memória.

## Temas

As cores existem em dois lugares e devem andar juntas: `THEMES` em `NeoShell.py` e as variáveis no topo de `apk/www/style.css` (`:root` é o escuro; `:root[data-theme="light"]`, o claro). Há duas versões da cor de destaque: `accent`/`--amber` para texto e `fill`/`--amber-fill` para preenchimento. O âmbar claro não tem contraste para texto em fundo branco.

A escolha fica em `config.json` no PC e em `localStorage` (`neoshell_theme`) no celular.

## Dados

- PC: `.neoshell/config.json`, ao lado do `.exe` ou, no Ubuntu, em `~/.local/share/neoshell`, com `secret_key`, `port`, `apps_path`, `auto_start`, `auto_start_server`, `screen_enabled`, `audio_enabled`, `firewall_port` e `theme`. `som-mudo.json` só existe enquanto o PC está mudo por causa do celular.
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
- A área de transferência não é transmitida.
- O som chega com cerca de 0,2 s de atraso: serve para música, não para vídeo sincronizado.
