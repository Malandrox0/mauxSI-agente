package ravi.maueve.mauxsi

import android.content.ContentProvider
import android.content.ContentValues
import android.database.Cursor
import android.net.Uri
import android.os.ParcelFileDescriptor
import java.io.File
import java.io.FileNotFoundException

/**
 * Entrega o APK baixado (cache/apk) ao instalador do sistema por content://.
 * Sem permissão de armazenamento e sem bibliotecas externas: é o mínimo que um
 * FileProvider faria aqui.
 */
class ApkProvider : ContentProvider() {

    companion object {
        const val AUTHORITY = "ravi.maueve.mauxsi.apk"
    }

    override fun onCreate(): Boolean = true

    override fun getType(uri: Uri): String = "application/vnd.android.package-archive"

    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor {
        val name = uri.lastPathSegment ?: throw FileNotFoundException("sem arquivo")
        if (name.contains("/") || name.contains("..")) throw FileNotFoundException("nome inválido")
        val ctx = context ?: throw FileNotFoundException("sem contexto")
        val file = File(File(ctx.cacheDir, "apk"), name)
        if (!file.exists()) throw FileNotFoundException(name)
        return ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)
    }

    override fun query(
        uri: Uri,
        projection: Array<String>?,
        selection: String?,
        selectionArgs: Array<String>?,
        sortOrder: String?
    ): Cursor? = null

    override fun insert(uri: Uri, values: ContentValues?): Uri? = null

    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<String>?): Int = 0

    override fun update(
        uri: Uri,
        values: ContentValues?,
        selection: String?,
        selectionArgs: Array<String>?
    ): Int = 0
}
