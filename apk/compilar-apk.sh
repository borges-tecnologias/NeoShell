#!/bin/sh
# Gera dist/NeoShell-Android-VERSAO.apk, o APK final, assinado com a chave do projeto.
# Precisa do Node.js 22, do SDK do Android (ANDROID_HOME), do Java 21 (JAVA_HOME) e da pasta da assinatura.
set -eu
cd "$(dirname "$0")"
CHAVE=${NEOSHELL_ASSINATURA:-$HOME/.neoshell-assinatura}
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Android/Sdk}"
[ -f "$CHAVE/neoshell.jks" ] || { echo "Falta a chave de assinatura em $CHAVE. Sem ela, o Android recusa a atualização."; exit 1; }
VERSAO=$(sed -n 's/^  "version": "\(.*\)",/\1/p' package.json)
FERRAMENTAS=$(ls -d "$ANDROID_HOME"/build-tools/* | sort -V | tail -1)
PASTA=$(mktemp -d)
trap 'rm -rf "$PASTA"' EXIT

npm run preparar
(cd android && sh gradlew assembleRelease --console=plain)
"$FERRAMENTAS/zipalign" -P 16 -f 4 android/app/build/outputs/apk/release/app-release-unsigned.apk "$PASTA/neoshell.apk"
# Até a 2.11.1, o app usava a chave de teste. A troca de chave deixa essas versões atualizarem sem desinstalar:
# o Android 9 ou mais novo passa para a chave nova, e o Android 8 continua com a antiga.
"$FERRAMENTAS/apksigner" sign --out "$PASTA/final.apk" --v4-signing-enabled false \
    --lineage "$CHAVE/troca-de-chave.bin" --rotation-min-sdk-version 28 \
    --ks "$CHAVE/chave-antiga.jks" --ks-pass "file:$CHAVE/senha-antiga.txt" \
    --next-signer --ks "$CHAVE/neoshell.jks" --ks-pass "file:$CHAVE/senha.txt" "$PASTA/neoshell.apk"
"$FERRAMENTAS/apksigner" verify "$PASTA/final.apk"
mkdir -p ../dist
cp "$PASTA/final.apk" "../dist/NeoShell-Android-$VERSAO.apk"
echo "Pronto: dist/NeoShell-Android-$VERSAO.apk"
