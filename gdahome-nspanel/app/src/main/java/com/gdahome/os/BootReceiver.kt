package com.gdahome.os

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import com.gdahome.os.ui.AvvioActivity

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        GdaService.start(context)
        // All'accensione apre l'avvio (e da lì GdAHome) anche se un altro launcher fosse ancora predefinito.
        // Dopo un aggiornamento di GdAHome OS invece non si porta niente davanti a GdAHome.
        // Ma se l'avvio ha gia' aperto GdAHome (e' la home: Android lo apre
        // da solo, e lui apre subito GdAHome), non lo si riporta davanti: sul
        // Salone arrivava a GdAHome gia' aperta e la copriva — schermo nero,
        // «Riapro GdAHome tra 3…», e GdAHome di nuovo, sei secondi persi.
        if (intent.action == Intent.ACTION_BOOT_COMPLETED && !AvvioActivity.gdahomeGiaAperta()) {
            context.startActivity(Intent(context, AvvioActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
    }
}
