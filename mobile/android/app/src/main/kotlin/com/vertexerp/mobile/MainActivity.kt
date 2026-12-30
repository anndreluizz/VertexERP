package com.vertexerp.mobile

import io.flutter.embedding.android.FlutterFragmentActivity
import io.flutter.embedding.engine.FlutterEngine

// FlutterFragmentActivity (nao FlutterActivity) porque o local_auth
// precisa de uma FragmentActivity pra mostrar o prompt de biometria.
class MainActivity : FlutterFragmentActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        canalAtualizacao(this, flutterEngine.dartExecutor.binaryMessenger)
    }
}
