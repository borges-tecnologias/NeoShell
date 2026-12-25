# NeoShell em português do Brasil

Controle seu PC com Windows ou Ubuntu pelo celular, na rede Wi-Fi de casa ou do trabalho usando tailscale, ou com abertura de porta (não recomendamos) ou com VPN tradicional, sem nuvem e sem conta.

Versão 2.12.1.

> **Este projeto é um fork do [NeoShell](https://github.com/rud1x/NeoShell), criado por [rud1x](https://github.com/rud1x).** Ele parte da versão 2.4 do original e segue separado, sob a mesma licença GPL-3.0. Problemas e sugestões desta edição devem vir para [este repositório](https://github.com/borges-tecnologias/NeoShell), não para o original.

## O que dá para fazer

- **Ver e controlar a tela do PC**, com mouse e teclado, pelo celular
- Bloquear, suspender, reiniciar e desligar o PC
- Controlar a música e o volume
- **Ouvir no celular o som do computador**
- Ver o uso de processador, GPU, memória RAM, VRAM e disco, com gráfico
- Abrir programas da pasta `NeoShellApps` e sites no navegador do PC
- Criar botões com seus próprios comandos
- Usar tema claro, escuro ou automático, no PC e no celular

## Começar no Windows

1. Baixe o `NeoShell-Windows-X.Y.Z.exe` na [última versão](https://github.com/borges-tecnologias/NeoShell/releases/latest) e abra. Não precisa instalar. Funciona no Windows 10 e no 11, de 64 bits.
2. O programa não tem assinatura digital, então o Windows pode mostrar um aviso do SmartScreen. Clique em **Mais informações** e em **Executar assim mesmo**.
3. Se o Firewall do Windows perguntar, permita o acesso em **redes privadas**.
4. A página **Início** mostra o QR Code para conectar o celular.

As configurações ficam em `.neoshell\config.json` e os atalhos em `NeoShellApps`, ambos ao lado do `.exe`. Coloque o `.exe` em uma pasta sua antes de usar, não em Arquivos de Programas.

Fechar a janela deixa o NeoShell na bandeja, ao lado do relógio. Para encerrar, use **Sair** no menu do ícone.

Para remover: em **Configurações**, desmarque a opção de abrir com o Windows, se estiver marcada. Feche o NeoShell com **Sair** e apague o `.exe` e as pastas `.neoshell` e `NeoShellApps`. Se você liberou o firewall, apague a regra **NeoShell (8000)** em **Firewall do Windows > Regras de Entrada**.

## Começar no Ubuntu

Funciona no Ubuntu 26.04 com a área de trabalho padrão (GNOME em Wayland).

1. Baixe o `neoshell-Ubuntu-X.Y.Z.deb` na [última versão](https://github.com/borges-tecnologias/NeoShell/releases/latest) e instale na pasta em que ele ficou. O `apt` baixa o que faltar:

   ```sh
   sudo apt install ./neoshell-Ubuntu-*.deb
   ```

2. Abra o **NeoShell** no menu de aplicativos.
3. Se o firewall do Ubuntu estiver ligado, o NeoShell pergunta se pode liberar a porta. Clique em **Liberar** e digite sua senha. Se você recusar, dá para liberar depois em **Configurações**.
4. A página **Início** mostra o QR Code para conectar o celular.

As configurações e os atalhos ficam em `~/.local/share/neoshell`. Em **Aplicativos**, escolha programas do menu (`.desktop`), `.AppImage` ou `.sh`. Os comandos personalizados rodam no `sh`, não no `cmd.exe`.

Para remover: `sudo apt remove neoshell`. Se o NeoShell abre junto com o sistema, desmarque essa opção antes.

## Conectar o celular

**Pelo navegador, sem instalar nada:** abra no celular o endereço mostrado na página Início (por exemplo, `http://192.168.0.10:8000`) e digite a chave.

Baixe o `NeoShell-Android-X.Y.Z.apk` na [última versão](https://github.com/borges-tecnologias/NeoShell/releases/latest) e instale no seu Android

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

No app, a tela chega em vídeo quando o PC e o celular dão conta, e em JPEG quando não. O **Automático** tenta H.265 e depois H.264. Para escolher o formato, abra **Configurações** no app, em **Vídeo da tela**. No navegador, é sempre JPEG.

No PC, um aviso aparece enquanto alguém vê a tela, com o botão **Encerrar**. Para desativar de vez, desmarque a opção em **Configurações**.

No Ubuntu, a barra do GNOME também mostra um indicador laranja. Clicar nele encerra o controle da tela.

Com o PC bloqueado, a tela não aparece no celular em nenhum dos dois sistemas. O Windows não permite ver nem controlar três coisas: a tela de bloqueio, os avisos de administrador (UAC) e janelas abertas como administrador. Se você bloquear o PC pelo celular, só dá para desbloquear no próprio PC.

## Ouvir o som do PC no celular

Com o PC aberto no celular, toque no botão com um celular, no player ou na barra do controle da tela. O som passa para o celular e o PC fica mudo. Toque de novo, no mesmo botão, para devolver.

- No app, o som continua com a tela apagada ou em outro app. A notificação também tem um botão para devolver o som. No navegador, o som pode parar quando a tela apaga.
- O controle de volume do painel passa a ajustar o celular, sem mexer no PC.
- Funciona com um celular por vez. Se o celular sair da rede, o som volta ao PC em cerca de 5 s.
- O microfone do PC nunca é usado.

No PC, um aviso aparece enquanto o som está no celular, com o botão **Encerrar**. Para desativar de vez, desmarque a opção em **Configurações**.

## Compilar

### Windows

Instale o [Python 3.12 de 64 bits](https://www.python.org/downloads/) e dê dois cliques em `compilar-windows.bat`. O resultado sai em `dist\NeoShell-Windows.exe`. Os testes da GPU e do som ficam em `.venv\Scripts\python teste_windows.py`.

### Ubuntu

Rode `./compilar-linux.sh`. O resultado sai em `dist/neoshell-Ubuntu.deb`. Os testes ficam em `python3 teste_linux.py`.

### Android

Instale no seu Android o APK da [última versão](https://github.com/borges-tecnologias/NeoShell/releases/latest), ele é que vai controlar teu Windows ou teu Ubuntu.

Instale o [Node.js](https://nodejs.org) 22 ou mais novo e o [Android Studio](https://developer.android.com/studio), e abra o Android Studio uma vez para ele baixar o SDK. Depois, dê dois cliques em `apk\compilar-apk.bat`. O resultado sai em `apk\NeoShell-debug.apk`, um APK de teste que não atualiza o app publicado. O APK final sai de `apk/compilar-apk.sh`, no Ubuntu, e exige a chave de assinatura do projeto.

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
| O som falha no celular | Use o Wi-Fi de 5 GHz. No Android, deixe a bateria do NeoShell como **Sem restrições**. |
| "Atualize o NeoShell no PC" | O app é mais novo que o programa. Abra o `dist\NeoShell.exe` atual ou instale o `.deb` atual. |
| No Ubuntu, a tela aparece como desativada | O controle da tela só funciona no GNOME. Em outras áreas de trabalho, o resto do programa continua funcionando. |
| No Ubuntu, fechar a janela encerra o programa | A extensão de ícones da bandeja (AppIndicators) está desligada. Ligue em **Extensões**. |
| A GPU não aparece | No Windows, atualize o driver de vídeo. No Ubuntu, a NVIDIA precisa do driver oficial, versão 510 ou mais nova; AMD também funciona, Intel não. |
| A temperatura não aparece | **Temp-CPU:** o Windows não informa essa temperatura. Abra o LibreHardwareMonitor como administrador e marque **Options > Remote Web Server > Run**; em até 1 minuto ela aparece. Não libere esse programa no firewall: o NeoShell o lê dentro do próprio PC. **Temp-GPU:** aparece com placas NVIDIA e, no Ubuntu, também com AMD. |

## Segurança

Quem tem a chave de acesso pode ver a tela e executar **qualquer comando** no PC. A conexão usa HTTP sem criptografia, inclusive a imagem da tela, o som e o que você digita: use só em redes de confiança e nunca abra a porta do NeoShell para a internet no roteador.

## Privacidade

O NeoShell não coleta dados e não tem anúncios. Ele só se conecta a:

- **Aparelhos com a sua chave de acesso**, na rede local: comandos, imagem da tela, som e dados do PC vão direto de um para o outro.
- **GitHub**, ao abrir e ao verificar atualizações, para saber qual é a última versão. O GitHub recebe o seu endereço IP, como em qualquer site ([privacidade do GitHub](https://docs.github.com/pt/site-policy/privacy-policies/github-general-privacy-statement)).

Sites e buscas abrem no seu navegador, e só quando você pede.

## Code signing policy (política de assinatura)

O `.exe` ainda não é assinado. A assinatura será pedida ao programa gratuito da SignPath para projetos de código aberto. Se for aprovada, valerá: *Free code signing provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org)*.

- Só é assinado o `.exe` compilado pelo [GitHub Actions](.github/workflows/windows.yml) a partir do código deste repositório.
- Autores, revisores e aprovadores: [borges-tecnologias](https://github.com/borges-tecnologias). Mudanças enviadas por outras pessoas são revisadas antes de entrar, e cada versão é aprovada à mão antes de ser assinada.
- Privacidade: veja a seção acima.

## Atualizações

Ao abrir, o NeoShell do PC e o app do celular consultam as [versões publicadas](https://github.com/borges-tecnologias/NeoShell/releases) neste repositório e avisam se houver uma mais nova. Clique em **Atualizar** para baixar e instalar sem abrir o site. No Ubuntu, digite sua senha; no celular, confirme na tela do Android e, na primeira vez, permita que o NeoShell instale apps. O Play Protect pode avisar que não conhece o desenvolvedor; nesse caso, escolha instalar mesmo assim. Nada é instalado sem o seu clique. Para consultar na hora, use **Verificar atualizações**, em **Sobre e ajuda** no PC ou no menu do app.

## Mais informações

- [ARQUITETURA.md](ARQUITETURA.md): como o projeto funciona por dentro
- [CHANGELOG.md](CHANGELOG.md): o que mudou
- [CLAUDE.md](CLAUDE.md): instruções para o Claude continuar o projeto

## Licença e créditos

GPL-3.0, no arquivo [LICENSE](LICENSE). Se você distribuir o programa, distribua também o código-fonte. Projeto original: [NeoShell](https://github.com/rud1x/NeoShell), de [rud1x](https://github.com/rud1x). Visualizador de tela [noVNC](https://github.com/novnc/noVNC) (MPL-2.0). Vídeo [PyAV](https://github.com/PyAV-Org/PyAV) (BSD-3) e [FFmpeg](https://ffmpeg.org) (LGPL/GPL). Ícones [Phosphor](https://phosphoricons.com) (MIT) e fonte [Manrope](https://github.com/sharanda/manrope) (OFL).
# NeoShell
