# Histórico de mudanças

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
