package com.rud1x.neoshell;

import android.content.Context;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.net.wifi.WifiManager;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/**
 * Foco de áudio do Android: avisa quando chega uma ligação ou outro app começa a tocar, o que o WebView não faz.
 * Também impede o Wi-Fi de economizar energia enquanto o som toca. O som em si sai pelo WebView (www/audio.js).
 */
@CapacitorPlugin(name = "Som")
public class SomPlugin extends Plugin {

    private AudioFocusRequest focus;
    private WifiManager.WifiLock wifi;

    @PluginMethod
    public void start(PluginCall call) {
        release();
        focus = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
            .setAudioAttributes(new AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
            .setOnAudioFocusChangeListener(this::onFocus)
            .build();
        audio().requestAudioFocus(focus);
        wifi = ((WifiManager) getContext().getApplicationContext().getSystemService(Context.WIFI_SERVICE))
            .createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "NeoShell:som");
        wifi.acquire();
        call.resolve();
    }

    @PluginMethod
    public void stop(PluginCall call) {
        release();
        call.resolve();
    }

    @Override
    protected void handleOnDestroy() {
        release();
    }

    private void onFocus(int change) {
        String state = change == AudioManager.AUDIOFOCUS_GAIN ? "playing"
            : change == AudioManager.AUDIOFOCUS_LOSS_TRANSIENT ? "paused"
            : change == AudioManager.AUDIOFOCUS_LOSS ? "lost" : null;       // aviso curto: o Android só abaixa o som
        if (state != null) notifyListeners("focus", new JSObject().put("state", state));
    }

    private void release() {
        if (focus != null) audio().abandonAudioFocusRequest(focus);
        if (wifi != null) wifi.release();
        focus = null;
        wifi = null;
    }

    private AudioManager audio() {
        return (AudioManager) getContext().getSystemService(Context.AUDIO_SERVICE);
    }
}
