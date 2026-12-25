# Histórico de mudanças

## 2.12.1 (25/12/2026)

- Correção no Windows: com a tela do PC parada, a imagem no celular ficava congelada, e o mouse parecia travado até algo se mexer na tela, como um vídeo. A captura rápida agora abre em segundo plano, e a imagem aparece logo.
- **Temp-CPU** no Windows: funciona também com o LibreHardwareMonitor 0.9.5 ou mais novo, que mudou a forma de informar os sensores, e com processadores AMD Ryzen. Os passos estão no README, em "Problemas comuns".
- O GitHub Actions testa e compila o `.exe` em um Windows real, preparação para a assinatura digital. O README explica a privacidade, a política de assinatura e como remover o programa no Windows.

## 2.12.0 (25/12/2026)

- O medidor mostra **Temp-CPU** e **Temp-GPU**, no PC e no celular. Só aparece a temperatura que o computador informa. Antes, "Temp." não dizia de quem era.
- A temperatura da GPU vem das placas NVIDIA, no Windows e no Ubuntu, e das AMD, no Ubuntu.

## 2.11.3 (25/12/2026)

- Versão de teste do botão **Atualizar** com o APK assinado pela chave própria. Não muda nenhuma função.

## 2.11.2 (25/12/2026)

- O APK passa a ser a versão final, fora do modo de teste, e assinado com uma chave própria. Com isso, a depuração USB não dá mais acesso aos dados do app.
- A troca de chave não exige desinstalar: quem tem uma versão anterior deste projeto atualiza normalmente.
- `apk/compilar-apk.sh` gera e assina o APK no Ubuntu.

## 2.11.1 (25/12/2026)

- Versão de teste do botão **Atualizar**. Não muda nenhuma função.

## 2.11.0 (25/12/2026)

- Botão **Atualizar** no Windows, no Ubuntu e no celular: baixa, confere e instala a versão nova sem passar pelo site. O PC reabre o NeoShell sozinho.
- **Verificar atualizações** diz "a mesma versão que está no GitHub" quando as duas são iguais.
- O instalador só é usado se for idêntico ao publicado (SHA-256 informado pelo GitHub). Se algo falhar, a versão atual continua e resta o link para o site.

## 2.10.2 (25/12/2026)

- **Verificar atualizações** mostra a versão instalada e a do GitHub, no PC e no app. Avisa também quando a instalada é mais nova ou quando o GitHub ainda não tem nenhuma versão publicada.

## 2.10.1 (25/12/2026)

- A verificação de atualizações consulta as versões deste repositório, `borges-tecnologias/NeoShell`, e compara com a versão instalada. Antes, consultava o projeto original.
- Ao abrir, o programa do PC e o app verificam sozinhos e avisam se houver versão nova: uma faixa na página Início e um aviso no app, uma vez por versão. O botão **Verificar atualizações** continua.
- O README informa que este projeto é um fork do NeoShell de rud1x e aponta os instaladores para a página de versões.

## 2.10.0 (25/12/2026)

- Controle da tela mais fluido, ainda em JPEG: o limite passou de 30 para 60 quadros por segundo, e a imagem é reduzida fora do Python.
- Com a tela parada, o NeoShell quase não usa o processador no Ubuntu.
- No Windows, a captura usa o Desktop Duplication, com a biblioteca PyAV (FFmpeg). Se ele falhar, vale a captura antiga (GDI), e o NeoShell tenta de novo a cada 2 s.
- `teste_windows.py` compara as duas capturas.
- **Vídeo H.265 e H.264 no controle da tela**, codificado pela placa de vídeo (NVENC, AMF, Quick Sync ou Media Foundation). Sem placa compatível, H.264 pelo processador. O JPEG aparece primeiro; o vídeo só assume depois de mostrar um quadro, e o JPEG volta sozinho se algo falhar.
- Com a tela parada, a imagem nítida (JPEG 4:4:4) vai por cima do vídeo em cerca de meio segundo. Digitação e cursor piscando atualizam só o pedaço que mudou.
- A taxa do vídeo se ajusta à rede: baixa quando os quadros demoram a chegar e sobe quando ela folga.
- Nova opção **Vídeo da tela** em Configurações do app: Automático, H.265 ou H.264. O Automático tenta H.265, depois H.264 e, por último, JPEG. O app lembra o formato que falhou em cada PC e tem o botão **Testar de novo**.
- Nova opção **Detalhes da conexão** no controle da tela: formato, codificador, quadros por segundo, Mbps e atraso.
- Pelo navegador, em `http://IP`, a tela continua em JPEG: o navegador só libera o decodificador em página segura.
- Nova rota `/api/screen/video`; `/api/screen/info` ganhou `video`, e `/api/screen/ws` aceita `id`. App ou PC antigo continua em JPEG.
- Correção: no Ubuntu, a captura da tela podia parar no primeiro quadro.

## 2.9.0 (25/12/2026)

### Novidades

- **Ouvir no celular o som do computador.** O botão fica no player e na barra do controle da tela. O PC fica mudo enquanto o celular toca, e o som volta com outro toque.
- No app, a música continua com a tela do celular apagada. A notificação tem o botão **Devolver o som ao computador**, e uma ligação pausa o som.
- Com o som no celular, o controle de volume do painel ajusta o volume no celular.
- O PC volta ao estado de antes se o celular sumir por 5 s, se a saída de som mudar ou se o NeoShell fechar. Depois de uma queda, volta na próxima abertura.
- A janela avisa quando o som está no celular, com o botão **Encerrar**. A opção pode ser desativada em **Configurações**.
- Novas rotas `/api/audio/info` e `/api/audio/ws`. O `teste_windows.py` confere se o PC permite capturar o som enquanto está mudo.

### Correções

- O visualizador da tela não consulta mais o decodificador H.264 do celular ao abrir. O NeoShell não usa esse formato.

## 2.8.0 (24/12/2026)

- Uso da GPU em porcentagem e da VRAM em GB, como `1 GB / 16 GB`, na janela do PC e no celular.
- A memória RAM também aparece em GB no celular, no mesmo formato.
- `/api/monitor` ganhou `ram_used`, `ram_total`, `gpu`, `vram_used` e `vram_total`. Os campos antigos continuam iguais.
- No Windows, funciona com placas NVIDIA, AMD e Intel; no Ubuntu, com NVIDIA e AMD. Sem placa compatível, o medidor da GPU não aparece.
- No vídeo integrado, o Windows mostra também a memória compartilhada, que é parte da RAM.
- Novo `teste_windows.py`: testa a leitura da GPU e mostra os valores do PC.

## 2.7.0 (24/12/2026)

- O app identifica se cada PC usa Windows ou Linux e mostra o sistema na lista de PCs e no painel.
- Em um PC com Linux, o painel mostra **Arquivos** e **Recursos** no lugar de Explorador e Tarefas. No controle da tela, a barra de teclas troca Win por **Super** e Tarefas por **Atividades**.
- O exemplo ao criar um comando acompanha o sistema do PC.
- No Ubuntu, com o firewall ligado, o NeoShell pergunta ao abrir se pode liberar a porta. Antes, o celular mostrava o PC como indisponível sem explicar o motivo.
- `/api/ping` informa o sistema no campo `system`. PCs com versões anteriores aparecem como Windows.

## 2.6.0 (24/12/2026)

### Novidades

- **Versão para Ubuntu 26.04**, em pacote `.deb`, com as mesmas funções da versão para Windows: tela, mouse, teclado, música, volume, energia, monitor, aplicativos, firewall e abertura junto com o sistema.
- A temperatura do processador aparece no Ubuntu sem programa extra.
- Clicar no indicador do GNOME encerra o controle da tela e avisa o celular.

### Correções

- Um programa aberto por comando personalizado podia fechar sozinho depois de 10 s, ao escrever uma mensagem.

## 2.5.1 (23/12/2026)

- Botão para recolher a barra do controle da tela em um traço discreto, que pode ser arrastado para qualquer borda.

## 2.5.0 (23/12/2026)

### Novidades

- **Controle da tela:** veja a tela do PC no celular e use mouse e teclado. O servidor VNC roda dentro do `NeoShell.exe` e o visualizador, dentro do app e do painel do navegador. Usa a mesma porta e a mesma chave.
- Dois modos de toque, zoom com pinça, rolagem, arrastar, botão direito, teclado do celular com acentos e atalhos.
- Três níveis de qualidade, escolha do monitor e modo só ver.
- No PC, aviso com botão **Encerrar** enquanto a tela está aberta em um celular, e opção para desativar.

### Correções

- O aviso de nova versão compara com a versão do projeto original em que esta edição se baseia, não com a numeração própria.

## 2.4.1 (23/12/2026)

Edição em português do Brasil, feita a partir da versão 2.4 do projeto original.

### Novidades

- Tradução completa para português do Brasil no app do celular, na janela do Windows e no painel do navegador.
- Temas claro, escuro e automático no PC e no celular.
- Janela do Windows refeita: 1200 × 800 em vez de 360 × 620, redimensionável, com menu lateral.
- QR Code, IP, porta e chave na página inicial, com a chave oculta por padrão.
- Gráficos de processador e memória no PC e no celular.
- Página **Aplicativos** no Windows para adicionar e remover atalhos.
- Aviso do último celular conectado.
- Escolha do IP quando o PC tem mais de uma rede.
- Botão para liberar a porta no Firewall do Windows.
- Abrir o NeoShell pela segunda vez mostra a janela que já estava aberta.
- O botão Voltar do Android fecha a tela atual.

### Correções

- **Segurança:** qualquer aparelho da rede conseguia baixar arquivos do PC sem a chave, inclusive o arquivo que guarda a própria chave.
- Salvar as configurações fechava o programa e ele não voltava. Agora tudo é aplicado na hora.
- O `.exe` não encontrava a logo nem o painel do navegador embutidos nele.
- Um comando demorado travava o servidor para todos os celulares.
- O programa encerrava à força qualquer outro que usasse a mesma porta. Agora mostra um aviso.
- O app do celular acumulava consultas de volume a cada PC aberto.
- O painel do navegador dependia de internet para mostrar os ícones.

### Mudanças

- O painel do navegador passou a ser a mesma interface do app Android. O antigo saiu de `static/`.
- `NeoShell.py` foi dividido: a janela continua nele e o servidor foi para `neoshell_core.py`.
- A pasta duplicada `apk/apk` virou `apk`. Era a cópia mais nova.
- `winsdk`, sem manutenção, foi trocada por `winrt`.
- Uma versão nova do projeto original gera só um aviso em **Sobre e ajuda**, sem abrir o navegador sozinha.

Os arquivos originais estão em `_original/`.
