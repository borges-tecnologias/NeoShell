package com.rud1x.neoshell;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(SomPlugin.class);
        registerPlugin(AtualizacaoPlugin.class);
        super.onCreate(savedInstanceState);
    }
}
