# Instruções para o Claude

NeoShell controla um PC com Windows ou Ubuntu pelo celular na rede local. Esta é a edição em português do Brasil. Leia `ARQUITETURA.md` antes de mudar a estrutura.

## Regras

- Todo texto visível é em português do Brasil, simples e direto. Não misture inglês nem russo.
- Toda tela nova precisa funcionar nos temas claro e escuro. Use as cores de `THEMES` e as variáveis CSS, nunca cores fixas.
- `neoshell_core.py` e `neoshell_linux.py` não importam PyQt. O que só existe no Linux fica em `neoshell_linux.py`. `NeoShell.py` não contém regra de servidor.
- Mudou uma rota da API? Atualize `neoshell_core.py`, `apk/www/app.js` e a tabela em `ARQUITETURA.md`. Não quebre as rotas existentes nem o formato do QR Code.
- A interface do celular e a do navegador são o mesmo código em `apk/www`. Não crie outra cópia.
- O controle da tela fica em `neoshell_screen.py` (PC) e `apk/www/screen.js` (celular). O aviso no PC enquanto alguém vê a tela é obrigatório: não crie um modo oculto.
- Texto ou tecla que muda entre Windows e Linux entra em `LINUX_ACTIONS` (`app.js`) ou `LINUX_KEYS` (`screen.js`). O app decide pelo campo `system` de `/api/ping`; sem ele, é Windows.
- Não mexa em `_original/`.
- Mantenha a licença GPL-3.0 e o crédito a rud1x.
- Registre cada mudança em `CHANGELOG.md`.

## Cuidados

- Mantenha a checagem `is_relative_to` em `Handler._static`. Sem ela, a chave de acesso vaza para a rede.
- Mantenha os imports de `pycaw`, `comtypes` e `winrt` dentro das funções, nas threads próprias.
- `screen.js` usa uma parte interna do noVNC (`RFB.messages.pointerEvent` e `_sock`). Se trocar a versão em `gerar-novnc.mjs`, teste mouse, teclado e zoom.
- `neoshell_screen.py` não usa numpy de propósito: o Pillow faz o mesmo mais rápido e o `.exe` fica menor.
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
| Processador | `4%` e a temperatura, se houver | `cpu`, `temp` |
| Memória RAM | `35%` e `16,4 GB / 46 GB` | `ram`, `ram_used`, `ram_total` |
| GPU | `4%` e `VRAM 1 GB / 16 GB` | `gpu`, `vram_used`, `vram_total` |
| Disco | `60%` | `disk` |

- Os campos `_used` e `_total` são bytes, e a interface divide por 1024³. O valor usado tem até uma casa decimal, com vírgula; o total é arredondado para inteiro.
- O formato está em dois lugares que devem dar o mesmo texto: `usage` (`NeoShell.py`) e `usageText` (`app.js`).
- Sem placa compatível, `gpu`, `vram_used` e `vram_total` são `null` (`None`) e o medidor some. Nunca mande 0 para dizer "não sei".
- Com mais de uma placa, vale a que tem mais VRAM.
- A coleta fica só em `Monitor._gpu` (`neoshell_core.py`). A janela e o app já estão prontos: não crie outra tela nem outra rota.

### Tarefa no Windows

1. **NVIDIA:** `_Nvidia` já é comum aos dois sistemas e usa a `nvml.dll` do driver. Só confira se funciona, também dentro do `.exe`, comparando com `nvidia-smi`.
2. **AMD e Intel:** falta fazer. Em `Monitor._gpu`, quando `found` estiver vazio e `IS_WINDOWS` for verdadeiro, chame uma função nova que devolva a mesma lista de `(uso em %, VRAM usada em bytes, VRAM total em bytes)`. Caminho sugerido, ainda não testado:
   - Uso: contadores `Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine`, em `root\cimv2`. Some `UtilizationPercentage` dos processos por motor e use o motor mais ocupado, como o Gerenciador de Tarefas.
   - VRAM usada: `DedicatedUsage`, em `Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory`.
   - VRAM total: `HardwareInformation.qwMemorySize`, no registro, em `HKLM\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0000`, `0001`... Não use `AdapterRAM`: ele para em 4 GB.
   - Siga o cuidado de `_temperature`: `CoInitialize` na thread do monitor, imports dentro da função e nova tentativa só depois de um tempo, se falhar.
3. Rode com `--screenshots`, confira os dois temas e compile o `.exe`.
4. Atualize `README.md`, `CHANGELOG.md` e o trecho sobre a GPU em `ARQUITETURA.md`, e apague esta tarefa quando terminar.

## Versão

A versão aparece em seis lugares: `VERSION` (`neoshell_core.py`), `CURRENT_VERSION` (`apk/www/app.js`), `apk/package.json`, `version_info.txt`, `README.md` e `apk/www/index.html`. `UPSTREAM_VERSION` é outra coisa: a versão do projeto original em que esta edição se baseia.

## Rodar e testar

```bat
.venv\Scripts\python NeoShell.py
.venv\Scripts\python NeoShell.py --screenshots C:\pasta
node --check apk\www\app.js
node --check apk\www\screen.js
```

No Ubuntu:

```sh
python3 NeoShell.py
python3 teste_linux.py
./compilar-linux.sh
```

Para testar a tela sem mexer na área de trabalho, use um GNOME isolado: `dbus-run-session` com `gnome-shell --headless --virtual-monitor 1600x900`, e `HOME`, `XDG_*_HOME` e `XDG_RUNTIME_DIR` próprios.

`--screenshots` salva as quatro páginas nos dois temas e fecha. Feche antes o NeoShell que estiver aberto: só roda um por vez.

Para testar a interface do celular, abra `http://localhost:8000` com o servidor ligado e use o modo de dispositivo do navegador.

Compilar: `compilar-windows.bat`, `compilar-linux.sh` e `apk\compilar-apk.bat`.

## Pendências

- Conferir no Windows a versão 2.8.0: o código comum mudou e só foi testado no Ubuntu.
- Testar no Ubuntu mais de um monitor, escala acima de 100% e suspender, reiniciar e desligar de verdade.
- Testar o controle da tela em um Windows real: desempenho, mais de um monitor, telas com escala acima de 100% e ponteiro do mouse na imagem.
- Testar música, volume, energia, firewall e temperatura em um Windows real. O `.exe` foi compilado e testado no Wine, que não oferece essas funções.
- `compilar-windows.bat` ainda não foi executado em um Windows real. O `apk\compilar-apk.bat` já foi e funciona.

## Ideias

- Área de transferência entre o PC e o celular no controle da tela.
- HTTPS ou chave fora da URL, mantendo compatibilidade com o app atual.
- Botão para cancelar o desligamento durante os 10 s.
- Capa do álbum em `/api/media/now` (o app já aceita o campo `artwork`).
- Assinatura digital do `.exe` e APK de release assinado.
