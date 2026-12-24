# NeoShell em português do Brasil

Controle seu PC com Windows ou Ubuntu pelo celular, na rede Wi-Fi de casa ou do trabalho usando tailscale, ou com abertura de porta (não recomendamos) ou com VPN tradicional, sem nuvem e sem conta.

Versão 2.8.0, modificada a partir do [NeoShell 2.4 de rud1x](https://github.com/rud1x/NeoShell), sob a licença GPL-3.0.

## O que dá para fazer

- **Ver e controlar a tela do PC**, com mouse e teclado, pelo celular
- Bloquear, suspender, reiniciar e desligar o PC
- Controlar a música e o volume
- Ver o uso de processador, GPU, memória RAM, VRAM e disco, com gráfico
- Abrir programas da pasta `NeoShellApps` e sites no navegador do PC
- Criar botões com seus próprios comandos
- Usar tema claro, escuro ou automático, no PC e no celular

## Começar no Windows

1. Abra `dist\NeoShell-Windows.exe`. Não precisa instalar. Funciona no Windows 10 e no 11, de 64 bits.
2. O programa não tem assinatura digital, então o Windows pode mostrar um aviso do SmartScreen. Clique em **Mais informações** e em **Executar assim mesmo**.
3. Se o Firewall do Windows perguntar, permita o acesso em **redes privadas**.
4. A página **Início** mostra o QR Code para conectar o celular.

As configurações ficam em `.neoshell\config.json` e os atalhos em `NeoShellApps`, ambos ao lado do `.exe`. Coloque o `.exe` em uma pasta sua antes de usar, não em Arquivos de Programas.

Fechar a janela deixa o NeoShell na bandeja, ao lado do relógio. Para encerrar, use **Sair** no menu do ícone.

## Começar no Ubuntu

Funciona no Ubuntu 26.04 com a área de trabalho padrão (GNOME em Wayland).

1. Na pasta do projeto, instale o pacote. O `apt` baixa o que faltar:

   ```sh
   sudo apt install ./dist/neoshell-Ubuntu.deb
   ```

2. Abra o **NeoShell** no menu de aplicativos.
3. Se o firewall do Ubuntu estiver ligado, o NeoShell pergunta se pode liberar a porta. Clique em **Liberar** e digite sua senha. Se você recusar, dá para liberar depois em **Configurações**.
4. A página **Início** mostra o QR Code para conectar o celular.

As configurações e os atalhos ficam em `~/.local/share/neoshell`. Em **Aplicativos**, escolha programas do menu (`.desktop`), `.AppImage` ou `.sh`. Os comandos personalizados rodam no `sh`, não no `cmd.exe`.

Para remover: `sudo apt remove neoshell`. Se o NeoShell abre junto com o sistema, desmarque essa opção antes.

## Conectar o celular

**Pelo navegador, sem instalar nada:** abra no celular o endereço mostrado na página Início (por exemplo, `http://192.168.0.10:8000`) e digite a chave.

Instale dist/NeoShell-Android.apk no seu Android

**Pelo app Android:** toque em **Adicionar PC** e em **Ler QR Code**.

## Controlar a tela

No celular, abra o PC e toque em **Controlar a tela**. Os gestos:

| Gesto | Efeito |
|---|---|
| Deslizar um dedo | Move o ponteiro (modo Touchpad) ou a imagem com zoom (modo Toque direto) |
| Tocar | Clica |
| Tocar com dois dedos, ou segurar | Botão direito |
| Segurar e arrastar | Arrasta ou seleciona |
| Deslizar dois dedos | Rola a página |
| Pinça | Zoom |

O botão de teclado abre o teclado do celular e uma barra com Esc, Ctrl, Alt, Win (ou Super, no Linux), setas e atalhos. Nas opções dá para trocar o modo de toque, a qualidade da imagem e o monitor, ou deixar em **Só ver**.

A seta dupla recolhe a barra de botões em um traço discreto. Toque nele para ver a barra de novo; ela some sozinha quando você volta a usar a tela. Arraste o traço para outra borda se ele atrapalhar, ou toque no alfinete para deixar a barra fixa.

No PC, um aviso aparece enquanto alguém vê a tela, com o botão **Encerrar**. Para desativar de vez, desmarque a opção em **Configurações**.

No Ubuntu, a barra do GNOME também mostra um indicador laranja. Clicar nele encerra o controle da tela.

Com o PC bloqueado, a tela não aparece no celular em nenhum dos dois sistemas. O Windows não permite ver nem controlar três coisas: a tela de bloqueio, os avisos de administrador (UAC) e janelas abertas como administrador. Se você bloquear o PC pelo celular, só dá para desbloquear no próprio PC.

## Compilar

### Windows

Instale o [Python 3.12 de 64 bits](https://www.python.org/downloads/) e dê dois cliques em `compilar-windows.bat`. O resultado sai em `dist\NeoShell-Windows.exe`. O teste da GPU fica em `.venv\Scripts\python teste_windows.py`.

### Ubuntu

Rode `./compilar-linux.sh`. O resultado sai em `dist/neoshell-Ubuntu.deb`. Os testes ficam em `python3 teste_linux.py`.

### Android

Instale no seu Android o arquivo dist/NeoShell-Android.apk, ele é que vai controlar teu Windows ou teu Ubuntu.

Instale o [Node.js](https://nodejs.org) 22 ou mais novo e o [Android Studio](https://developer.android.com/studio), e abra o Android Studio uma vez para ele baixar o SDK. Depois, dê dois cliques em `apk\compilar-apk.bat`. O resultado sai em `apk\NeoShell-debug.apk`.

No Ubuntu, com o SDK e um Java 21 instalados, ajuste os dois caminhos e rode (se a pasta veio do Windows, apague antes `apk/node_modules`):

```sh
export ANDROID_HOME=~/Android/Sdk JAVA_HOME=/caminho/do/jdk-21
cd apk && npm install && npm run preparar
cd android && sh gradlew assembleDebug
```

O resultado sai em `apk/android/app/build/outputs/apk/debug/app-debug.apk`.

O app funciona no Android 8 ou mais novo. Se o NeoShell original, ou um APK compilado em outro computador, estiver instalado no celular, desinstale antes: a assinatura é diferente e o Android recusa a atualização. Desinstalar apaga os PCs e comandos salvos no app.

## Problemas comuns

| Problema | O que fazer |
|---|---|
| O celular não encontra o PC | Confira se os dois estão na mesma rede. Em **Configurações**, clique em **Liberar no firewall**. |
| "A porta 8000 já está em uso" | Escolha outra porta em **Configurações** e leia o QR Code de novo. |
| O QR Code mostra o IP errado | Com VPN ou mais de uma rede, escolha o IP certo na lista ao lado do QR Code. |
| A imagem da tela está lenta | Nas opções da tela, escolha **Rápida**. Use o Wi-Fi de 5 GHz e, se puder, o PC no cabo. |
| "Atualize o NeoShell no PC" | O app é mais novo que o programa. Abra o `dist\NeoShell.exe` atual ou instale o `.deb` atual. |
| No Ubuntu, a tela aparece como desativada | O controle da tela só funciona no GNOME. Em outras áreas de trabalho, o resto do programa continua funcionando. |
| No Ubuntu, fechar a janela encerra o programa | A extensão de ícones da bandeja (AppIndicators) está desligada. Ligue em **Extensões**. |
| A GPU não aparece | No Windows, atualize o driver de vídeo. No Ubuntu, a NVIDIA precisa do driver oficial, versão 510 ou mais nova; AMD também funciona, Intel não. |
| A temperatura não aparece | No Windows, ela depende do LibreHardwareMonitor ou do OpenHardwareMonitor aberto no PC. |

## Segurança

Quem tem a chave de acesso pode ver a tela e executar **qualquer comando** no PC. A conexão usa HTTP sem criptografia, inclusive a imagem da tela e o que você digita nela: use só em redes de confiança e nunca abra a porta do NeoShell para a internet no roteador.

## Mais informações

- [ARQUITETURA.md](ARQUITETURA.md): como o projeto funciona por dentro
- [CHANGELOG.md](CHANGELOG.md): o que mudou
- [CLAUDE.md](CLAUDE.md): instruções para o Claude continuar o projeto

## Licença e créditos

GPL-3.0, no arquivo [LICENSE](LICENSE). Se você distribuir o programa, distribua também o código-fonte. Criado por [rud1x](https://github.com/rud1x). Visualizador de tela [noVNC](https://github.com/novnc/noVNC) (MPL-2.0). Ícones [Phosphor](https://phosphoricons.com) (MIT) e fonte [Manrope](https://github.com/sharanda/manrope) (OFL).
# NeoShell
