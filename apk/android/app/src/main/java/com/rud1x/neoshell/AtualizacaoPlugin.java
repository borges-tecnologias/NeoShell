package com.rud1x.neoshell;

import android.content.Intent;
import android.net.Uri;
import android.provider.Settings;
import androidx.core.content.FileProvider;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;

/**
 * Baixa o APK novo e abre a instalação do Android, que sempre pede a confirmação da pessoa.
 * Só aceita arquivos das versões publicadas deste projeto, com o SHA-256 informado pelo GitHub.
 */
@CapacitorPlugin(name = "Atualizacao")
public class AtualizacaoPlugin extends Plugin {

    private static final String SOURCE = "https://github.com/borges-tecnologias/NeoShell/releases/download/";
    private volatile boolean cancelled;

    @Override
    public void load() {
        apk().delete();         // sobra da atualização anterior
    }

    /** Devolve allowed: false depois de abrir a tela em que a pessoa permite que o NeoShell instale apps. */
    @PluginMethod
    public void permission(PluginCall call) {
        boolean allowed = getContext().getPackageManager().canRequestPackageInstalls();
        if (!allowed) {
            getActivity().startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                Uri.parse("package:" + getContext().getPackageName())));
        }
        call.resolve(new JSObject().put("allowed", allowed));
    }

    @PluginMethod
    public void download(PluginCall call) {
        String url = call.getString("url", ""), sha256 = call.getString("sha256", "");
        long size = call.getData().optLong("size");
        if (!url.startsWith(SOURCE) || sha256.length() != 64 || size <= 0) {
            call.reject("Atualização inválida");
            return;
        }
        cancelled = false;
        new Thread(() -> {
            try {
                fetch(url, sha256, size);
                call.resolve();
            } catch (Exception e) {
                apk().delete();
                call.reject(cancelled ? "cancelled" : String.valueOf(e.getMessage()));
            }
        }).start();
    }

    @PluginMethod
    public void cancel(PluginCall call) {
        cancelled = true;
        call.resolve();
    }

    @PluginMethod
    public void install(PluginCall call) {
        if (!apk().isFile()) {
            call.reject("Baixe a atualização de novo");
            return;
        }
        Uri uri = FileProvider.getUriForFile(getContext(), getContext().getPackageName() + ".fileprovider", apk());
        getActivity().startActivity(new Intent(Intent.ACTION_VIEW)
            .setDataAndType(uri, "application/vnd.android.package-archive")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
        call.resolve();
    }

    private void fetch(String url, String sha256, long size) throws Exception {
        HttpURLConnection http = (HttpURLConnection) new URL(url).openConnection();
        http.setConnectTimeout(15000);
        http.setReadTimeout(30000);
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        long done = 0;
        int shown = -1;
        // O arquivo só recebe o nome final depois de conferido, para "install" nunca abrir um incompleto.
        File part = new File(getContext().getCacheDir(), "atualizacao.parte");
        try (InputStream in = http.getInputStream(); OutputStream out = new FileOutputStream(part)) {
            byte[] buffer = new byte[1 << 16];
            for (int n; done <= size && (n = in.read(buffer)) > 0; ) {
                if (cancelled) throw new IOException("cancelled");
                out.write(buffer, 0, n);
                digest.update(buffer, 0, n);
                done += n;
                int percent = (int) Math.min(100, done * 100 / size);
                if (percent != shown) {
                    shown = percent;
                    notifyListeners("progress", new JSObject().put("percent", percent));
                }
            }
        } finally {
            http.disconnect();
        }
        StringBuilder hex = new StringBuilder();
        for (byte b : digest.digest()) hex.append(String.format("%02x", b));
        if (done != size || !hex.toString().equals(sha256)) {
            part.delete();
            throw new IOException("O arquivo baixado não confere com o publicado");
        }
        if (!part.renameTo(apk())) throw new IOException("Sem espaço para a atualização");
    }

    private File apk() {
        return new File(getContext().getCacheDir(), "atualizacao.apk");
    }
}
