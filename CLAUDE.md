# Instruções para o Claude

NeoShell controla um PC com Windows ou Ubuntu pelo celular na rede local. Esta é a edição em português do Brasil. Leia `ARQUITETURA.md` antes de mudar a estrutura.

## Regras

- Todo texto visível é em português do Brasil, simples e direto. Não misture inglês nem russo.
- Toda tela nova precisa funcionar nos temas claro e escuro. Use as cores de `THEMES` e as variáveis CSS, nunca cores fixas.
- `neoshell_core.py` e `neoshell_linux.py` não importam PyQt. O que só existe no Linux fica em `neoshell_linux.py`. `NeoShell.py` não contém regra de servidor.
- Mudou uma rota da API? Atualize `neoshell_core.py`, `apk/www/app.js` e a tabela em `ARQUITETURA.md`. Não quebre as rotas existentes nem o formato do QR Code.
- A interface do celular e a do navegador são o mesmo código em `apk/www`. Não crie outra cópia.
- O controle da tela fica em `neoshell_screen.py` (PC) e `apk/www/screen.js` (celular). O aviso no PC enquanto alguém vê a tela é obrigatório: não crie um modo oculto.
- O som do PC fica em `neoshell_audio.py` (PC) e `apk/www/audio.js` (celular). Vale a mesma regra: o aviso no PC é obrigatório, e a captura nunca usa o microfone.
- O vídeo da tela fica em `neoshell_video.py` (PC) e `apk/www/video.js` (celular). O JPEG é a reserva obrigatória e aparece sempre primeiro.
- Os botões de som (`data-sound`) mostram um estado só, o de `sound` em `audio.js`. Não crie outro estado.
- Texto ou tecla que muda entre Windows e Linux entra em `LINUX_ACTIONS` (`app.js`) ou `LINUX_KEYS` (`screen.js`). O app decide pelo campo `system` de `/api/ping`; sem ele, é Windows.
- Não mexa em `_original/`.
- Mantenha a licença GPL-3.0 e o crédito a rud1x.
- Registre cada mudança em `CHANGELOG.md`.

## Cuidados

- Mantenha a checagem `is_relative_to` em `Handler._static`. Sem ela, a chave de acesso vaza para a rede.
- Mantenha os imports de `pycaw`, `comtypes` e `winrt` dentro das funções, nas threads próprias.
- O PC nunca pode ficar mudo por engano: grave `som-mudo.json` antes de silenciar e só apague depois de devolver (`Mute`).
- O celular toca o som pelo WebView. O sinal de vida responde aos dados que chegam; não troque por `setInterval`, que o Android atrasa com a tela apagada.
- `Loopback`, `default_output`, `is_muted` e `set_muted` têm a mesma forma nos dois sistemas. Mudou em um, mude no outro.
- `screen.js` usa uma parte interna do noVNC (`RFB.messages.pointerEvent` e `_sock`). Se trocar a versão em `gerar-novnc.mjs`, teste mouse, teclado e zoom.
- `neoshell_screen.py` não usa numpy de propósito: o Pillow faz o mesmo mais rápido e o `.exe` fica menor.
- `Capture(rect, size)` devolve a imagem já reduzida, e o mesmo objeto enquanto nada muda: `write_loop` usa isso para não gastar processador com a tela parada. No Windows, `GdiCapture` é a reserva obrigatória.
- No Windows, o `ddagrab` só termina de abrir quando algo muda na tela, e o ponteiro não conta. Mantenha a abertura em outra thread (`Capture._open_later`), com a GDI mostrando a tela: na mesma thread, a imagem congela com o PC parado.
- **Nunca espere o decodificador do celular sem limite de tempo.** No Galaxy S25, `isConfigSupported` dizia que sim e `flush()` nunca respondia, e a tela não abria. Só vale o primeiro quadro desenhado, em até 2 s. `gerar-novnc.mjs` tira essa consulta do noVNC: `novnc.js` não pode conter `isConfigSupported`.
- Formato novo entra em `ENCODERS` e `FORMATS` (`neoshell_video.py`) e em `VIDEO_NAMES` (`video.js`), na mesma ordem de tentativa. O Chrome do PC não decodifica H.265: teste em um celular real.
- O vídeo antigo ainda está fechando quando o próximo formato abre: em `drop_video`, encerre sempre o vídeo recebido, nunca "o atual".
- Com a imagem nítida na tela, mudança pequena sai em blocos (`Video._patch`), nunca em vídeo: um quadro de vídeo borraria a tela a cada piscada do cursor.
- O PC só manda blocos nítidos a um app que confirma os quadros (mensagem 4). Mensagem nova entre PC e app precisa desse cuidado, para não quebrar a versão antiga do outro lado.
- O decodificador do Android segura quadros por dentro sem contar em `decodeQueueSize`. Por isso `video.js` limita os aceitos e não mostrados (`depth`), e o PC limita os enviados (`MAX_FLIGHT`). Mexeu nisso, teste de novo o decodificador que trava calado no meio do uso.
- No Linux, mantenha `method=bilinear2` no GStreamer: o `bilinear` comum apaga traços das letras.
- No Linux, mantenha `typing_sequence` e `KEY_GAP`: sem eles, os acentos somem ou trocam de lugar.
- Se a pessoa parar a tela pela barra do GNOME, não reabra a captura (`Capture.ended`).
- O `.deb` usa o PyQt6 do Ubuntu (6.10), não o 6.8 do `requirements.txt`. Dependência nova entra em `Depends`, no `compilar-linux.sh`.
- Não volte para `winsdk`: um erro na API de mídia fecha o programa inteiro.
- O Gradle do APK precisa do Java 21. O Java que vem no Android Studio é mais novo e não serve; `compilar-apk.bat` baixa o certo em `apk/.jdk21`.
- O `minSdkVersion` do APK é 26, exigido pelo leitor de QR Code. `preparar-android.mjs` aplica isso; não edite `apk/android/` à mão.
- PyQt6 está fixado na 6.8. Se atualizar, teste o `.exe` no Windows 10.
- Um módulo importado só dentro de função precisa entrar em `hiddenimports`, no `NeoShell.spec`.
- `NeoShell.py` só carrega os ícones listados em `load_glyphs()`. Ícone novo entra nessa lista.

## Medidores: iguais no Windows, no Ubuntu e no celular

A pessoa quer a mesma informação em todos. Não mude nome, formato ou campo em um só lugar.

| Medidor | Mostra | Campo em `/api/monitor` |
|---|---|---|
| Processador | `4%` e `Temp-CPU: 41 °C`, se houver | `cpu`, `temp` |
| Memória RAM | `35%` e `16,4 GB / 46 GB` | `ram`, `ram_used`, `ram_total` |
| GPU | `4%`, `VRAM 1 GB / 16 GB` e `Temp-GPU: 41 °C`, se houver | `gpu`, `vram_used`, `vram_total`, `gpu_temp` |
| Disco | `60%` | `disk` |

- Os campos `_used` e `_total` são bytes, e a interface divide por 1024³. O valor usado tem até uma casa decimal, com vírgula; o total é arredondado para inteiro.
- O formato está em dois lugares que devem dar o mesmo texto: `usage` (`NeoShell.py`) e `usageText` (`app.js`).
- Sem placa compatível, `gpu`, `vram_used` e `vram_total` são `null` (`None`) e o medidor some. Nunca mande 0 para dizer "não sei".
- Com mais de uma placa, vale a que tem mais VRAM.
- A coleta fica só em `Monitor._gpu` (`neoshell_core.py`). A janela e o app só mostram o valor: não crie outra tela nem outra rota.

De onde vem cada leitura. Toda fonte devolve a mesma lista de `(uso em %, VRAM usada em bytes, VRAM total em bytes, temperatura em °C ou None)`. A temperatura vem da NVML e, em AMD no Ubuntu, do `hwmon`; os contadores do Windows não a informam. A do processador, no Windows, vem do LibreHardwareMonitor: pelo servidor web local (porta 8085) a partir da 0.9.5, que removeu o WMI, ou pelo WMI nas antigas:

| Placa | Windows | Ubuntu |
|---|---|---|
| NVIDIA | `_Nvidia` (NVML) | `_Nvidia` (NVML) |
| AMD | `_WindowsGpu` | `amd_gpus` (`neoshell_linux.py`) |
| Intel | `_WindowsGpu` | não informa: o medidor some |

Cuidados com `_WindowsGpu`:

- Use `PdhAddEnglishCounterW`. Com `PdhAddCounterW`, os nomes em inglês falham no Windows em português.
- A VRAM total vem do DXGI, não do WMI: `AdapterRAM` para em 4 GB. O LUID liga a placa do DXGI ao contador.
- O uso soma os processos de cada motor e vale o motor mais ocupado, como no Gerenciador de Tarefas.
- Vídeo integrado (menos de 1 GB próprio) conta também a memória compartilhada, que é parte da RAM. Ele só aparece se não houver placa dedicada.

### Tarefa no Windows: conferir em um PC real

O código está pronto e o `.exe` foi compilado, mas os contadores da GPU só foram testados com uma `pdh.dll` simulada, no Wine. Falta:

1. Rodar `.venv\Scripts\python teste_windows.py`. Ele mostra a leitura da NVML e a dos contadores do Windows.
2. Comparar com o Gerenciador de Tarefas (aba Desempenho, GPU) e, se for NVIDIA, com `nvidia-smi`. Diferença pequena é normal: as medições não acontecem no mesmo instante.
3. Abrir `dist\NeoShell.exe` e conferir se a janela e o celular mostram os mesmos valores.
4. Se algo estiver errado, corrigir em `_WindowsGpu`, rodar o teste e compilar de novo. Depois, apagar esta tarefa.

## Versão

A versão aparece em seis lugares: `VERSION` (`neoshell_core.py`), `CURRENT_VERSION` (`apk/www/app.js`), `apk/package.json`, `version_info.txt`, `README.md` e `apk/www/index.html`.

A verificação de atualizações lê a última versão em Releases de `borges-tecnologias/NeoShell` (`published_version` no PC, `checkUpdates` no app) e compara com a instalada. A resposta ao botão mostra sempre as duas versões, com o mesmo texto no PC e no app. Ao lançar, publique uma Release com a tag `vX.Y.Z` e os três instaladores; sem isso, ninguém é avisado. 

O botão **Atualizar** usa `install_update` (`neoshell_core.py`) no PC e `AtualizacaoPlugin.java` no celular:

- Só instala com o clique da pessoa e se o SHA-256 bater com o `digest` da Release. Não remova essa conferência nem a checagem do endereço.
- A Release precisa ter um só `.exe`, um só `.deb` e um só `.apk`.
- No Windows, o `.exe` aberto muda de nome para `.antigo`, e a versão nova o apaga. `PYINSTALLER_RESET_ENVIRONMENT` é obrigatória ao abrir a versão nova.
- `--updated PID` faz a versão nova esperar a anterior fechar. Não mude esse argumento: quem o passa é a versão antiga.
- O APK publicado sai só de `apk/compilar-apk.sh`, assinado com a pasta `~/.neoshell-assinatura` do PC de quem mantém o projeto. Nunca envie essa pasta ao GitHub nem mostre a senha. Com outra chave, o Android recusa a atualização.
- Até a 2.11.1, o app usava a chave de teste. Mantenha `--lineage` e `--rotation-min-sdk-version 28`: sem eles, essas versões não atualizam. O Android 8 continua na chave antiga.
- `.github/workflows/windows.yml` testa e compila o `.exe` em um Windows real, a cada tag `v*` ou à mão. A assinatura da SignPath, ainda não pedida, só vale para o arquivo gerado ali. Assine antes de publicar a Release: a assinatura muda o SHA-256.
- `apk/compilar-apk.bat` gera um APK de teste, que não atualiza o app publicado. Não o coloque em uma Release.

O projeto é um fork: mantenha o crédito a rud1x no README e na tela Sobre.

## Rodar e testar

```bat
.venv\Scripts\python NeoShell.py
.venv\Scripts\python NeoShell.py --screenshots C:\pasta
.venv\Scripts\python teste_windows.py
node --check apk\www\app.js
node --check apk\www\screen.js
node --check apk\www\audio.js
node apk\teste_som.mjs
```

No Ubuntu:

```sh
python3 NeoShell.py
python3 teste_linux.py
./compilar-linux.sh
```

Para testar a tela sem mexer na área de trabalho, use um GNOME isolado: `dbus-run-session` com `gnome-shell --headless --virtual-monitor 1600x900`, e `HOME`, `XDG_*_HOME` e `XDG_RUNTIME_DIR` próprios. Defina essas variáveis **antes** do `dbus-run-session` (com `env -i`): depois dele, os serviços do D-Bus usam a sessão real e derrubam a acessibilidade e o portal de documentos da pessoa. Para o som, use saídas falsas do PipeWire, nunca as placas reais.

`--screenshots` salva as quatro páginas nos dois temas e fecha. Feche antes o NeoShell que estiver aberto: só roda um por vez.

Para testar a interface do celular, abra `http://localhost:8000` com o servidor ligado e use o modo de dispositivo do navegador.

Compilar: `compilar-windows.bat`, `compilar-linux.sh`, `apk/compilar-apk.sh` (APK final) e `apk\compilar-apk.bat` (APK de teste).

## Pendências

- **Som no Windows, antes de tudo:** rodar `teste_windows.py` em um PC real. A captura com o PC mudo só foi confirmada no Ubuntu. Se a linha `SOM:` disser PARE, não contorne: explique as opções à pessoa.
- Testar o som em um Windows real: troca de saída (fone, HDMI, Bluetooth), saída em 44,1 kHz ou 5.1 e encerrar pelo Gerenciador de Tarefas.
- Testar o som no Galaxy S25 e no Motorola Edge 50 Ultra: tela apagada por 10 min, ligação e Wi-Fi que oscila.
- Conferir a versão 2.10.0 em um Windows real, começando pela GPU (veja a tarefa em "Medidores").
- Testar no Ubuntu mais de um monitor, escala acima de 100% e suspender, reiniciar e desligar de verdade.
- Testar o vídeo da tela: Galaxy S25 (qual formato aparece em **Detalhes da conexão**), a imagem nítida no Edge 50 Ultra e placas AMD e Intel. No Ubuntu, AMD e Intel ainda codificam pelo processador (falta VAAPI).
- Testar o controle da tela em um Windows real: Desktop Duplication (`teste_windows.py`, linhas `TELA` e `VIDEO`), desempenho, mais de um monitor, telas com escala acima de 100% e ponteiro do mouse na imagem.
- Testar música, volume, energia, firewall e temperatura em um Windows real. O `.exe` foi compilado e testado no Wine, que não oferece essas funções.
- `compilar-windows.bat` ainda não foi executado em um Windows real. O `apk\compilar-apk.bat` já foi e funciona.

## Ideias

- Área de transferência entre o PC e o celular no controle da tela.
- HTTPS ou chave fora da URL, mantendo compatibilidade com o app atual.
- Botão para cancelar o desligamento durante os 10 s.
- Capa do álbum em `/api/media/now` (o app já aceita o campo `artwork`).
- Assinatura digital do `.exe`.
