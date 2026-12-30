package com.vertexerp.mobile

import android.app.Activity
import android.content.Intent
import android.os.Build
import android.view.WindowManager
import androidx.core.content.FileProvider
import io.flutter.plugin.common.BinaryMessenger
import io.flutter.plugin.common.MethodChannel
import java.io.File

/** Entrega ao instalador do Android só o arquivo da pasta "atualizacao". */
class ArquivoAtualizacao : FileProvider()

fun canalAtualizacao(tela: Activity, mensageiro: BinaryMessenger) {
    val pasta = File(tela.cacheDir, "atualizacao")
    MethodChannel(mensageiro, "vertex/atualizacao").setMethodCallHandler { c, r ->
        when (c.method) {
            "instalada" -> {
                val i = tela.packageManager.getPackageInfo(tela.packageName, 0)
                @Suppress("DEPRECATION")
                val codigo = if (Build.VERSION.SDK_INT >= 28) i.longVersionCode else i.versionCode.toLong()
                r.success(mapOf("codigo" to codigo, "versao" to (i.versionName ?: ""), "pasta" to pasta.path))
            }
            "instalar" -> try {
                val uri = FileProvider.getUriForFile(
                    tela, tela.packageName + ".atualizacao", File(c.arguments as String))
                tela.startActivity(Intent(Intent.ACTION_VIEW)
                    .setDataAndType(uri, "application/vnd.android.package-archive")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
                r.success(null)
            } catch (e: Exception) {
                r.error("instalar", e.message, null)
            }
            "telaAcesa" -> {
                val acesa = WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
                if (c.arguments == true) tela.window.addFlags(acesa) else tela.window.clearFlags(acesa)
                r.success(null)
            }
            else -> r.notImplemented()
        }
    }
}
