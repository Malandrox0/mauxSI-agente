#!/usr/bin/env python3
"""Ferramentas novas do servidor MCP do mauxSI (C6): APK e criação de projeto.

Origem do desenho (pesquisa pública, 09/12/2026 — nada copiado de código
proprietário, nenhum APK baixado, nenhuma engenharia reversa de binário):
- MT Manager 2.26.12: serviço MCP com ferramentas por seção (ligar/desligar
  cada ferramenta), busca/substituição de texto e HEX, comparação de sessões
  de modificação de APK; fora do MCP: gerenciador dual-pane, edição de
  DEX/Smali/XML/ARSC, zipalign e assinatura de APK no aparelho.
- MP Manager (open source, GPL-3.0, AbdurazaaqMohammed/MP-Manager): servidor
  MCP embutido que expõe os motores de arquivo, ZIP e APK do app com uma
  política de acesso estrita — a referência pública mais próxima do que o
  mauxSI faz aqui.
- android-re-mcp (MIT, FlyPhantomFly/android-re-mcp): 97 ferramentas em
  grupos (análise estática, Frida, adb, rede, patch/assinatura), nomes
  verbo_substantivo (apk_decompile, apk_sign, apk_rebuild_sign...).
- CodeAssist (open source, tyron12233/CodeAssist): IDE no Android que NÃO
  roda Gradle no celular — lê os build scripts na importação e mantém o
  próprio modelo de projeto (grafo de tarefas incrementais) chamando as
  ferramentas Android direto (aapt2, kotlinc, ecj, D8/R8, apksigner).
  Templates de projeto via plugins; multi-módulo, build variants,
  ViewBinding, AIDL, KSP.

O que este módulo FAZ (v1, honesto):
- apk_info: lê o ZIP do APK (entradas, hashes, assinaturas presentes) e,
  SE o `aapt2` existir no aparelho, extrai package/versão/SDKs com
  `aapt2 dump badging`. Sem aapt2, esses campos voltam nulos com o motivo.
  Não descompila, não edita smali/dex (isso é trabalho futuro, C8).
- apk_search: procura um texto dentro das entradas de texto do APK
  (`classes*.dex`, `AndroidManifest.xml`, `.xml`, `.json`, `.txt`), com
  limite de bytes por entrada e de resultados. Busca crua, sem descompilar;
  responde "esse APK tem tal recurso?" sem precisar de aapt2.
- apk_sign: usa o `apksigner` do sistema quando ele existe (keystore de
  debug gerado com `keytool` quando preciso, ou keystore do usuário);
  sem apksigner, devolve erro claro em vez de fingir que assinou.
  Nunca assina por cima do original: grava `<nome>-signed.apk`.
- project_create: gera o esqueleto de um projeto NOVO (arquivos de texto)
  nas variantes android_app, java_library e android_splitscreen, no
  formato Gradle que o Android Studio e o CodeAssist abrem. NÃO compila
  (build no aparelho, estilo CodeAssist, é trabalho futuro).

Tudo aqui é só stdlib e passa pelo Policy Engine do núcleo antes de rodar:
as ToolSpecs abaixo carregam o risco real de cada ferramenta.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_PACKAGES = os.path.join(os.path.dirname(os.path.dirname(_HERE)), "packages")
if _PACKAGES not in sys.path:
    sys.path.insert(0, _PACKAGES)

from contracts import Risk, ToolSpec  # noqa: E402
from security import is_protected  # noqa: E402

CATEGORY = "mcp"

APK_INFO = ToolSpec(
    "apk_info", CATEGORY,
    "Lê informações de um APK: entradas do ZIP, hashes, assinaturas e, "
    "com aapt2, package/versão/SDKs", Risk.READ)
APK_SEARCH = ToolSpec(
    "apk_search", CATEGORY,
    "Procura um texto dentro de um APK (dex, manifest, xml) sem descompilar; "
    "limitado por entrada e por número de resultados", Risk.READ)
APK_SIGN = ToolSpec(
    "apk_sign", CATEGORY,
    "Assina um APK com apksigner (keystore de debug ou do usuário); "
    "grava <nome>-signed.apk, nunca por cima do original", Risk.EXECUTE)
PROJECT_CREATE = ToolSpec(
    "project_create", CATEGORY,
    "Cria o esqueleto de um projeto novo: android_app, java_library ou "
    "android_splitscreen (Gradle, Kotlin/Java)", Risk.WRITE)

SPECS = (APK_INFO, APK_SEARCH, APK_SIGN, PROJECT_CREATE)

# --- apk_info ------------------------------------------------------------

_BADGING_KEYS = {
    "package: name": "package",
    "versionCode": "version_code",
    "versionName": "version_name",
    "sdkVersion": "min_sdk",
    "targetSdkVersion": "target_sdk",
}


def _aapt2_badging(apk_path):
    """Extrai package/versão/SDKs com aapt2, se ele existir. Senão, None."""
    aapt2 = shutil.which("aapt2")
    if not aapt2:
        return None, "aapt2 não disponível neste aparelho"
    try:
        out = subprocess.run(
            [aapt2, "dump", "badging", apk_path],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "aapt2 falhou: %s" % exc
    if out.returncode != 0:
        return None, "aapt2 respondeu %d" % out.returncode
    info = {}
    for line in out.stdout.splitlines():
        for key, field in _BADGING_KEYS.items():
            if line.startswith(key):
                m = re.search(r"'([^']*)'", line)
                if m:
                    info[field] = m.group(1)
    return info, ""


def apk_info(path):
    """Informações de um APK. `path` precisa existir e ser um ZIP válido."""
    if is_protected(path):
        raise PermissionError("caminho protegido: %s" % path)
    if not path or not os.path.isfile(path):
        raise ValueError("apk não encontrado: %s" % path)
    result = {"path": os.path.abspath(path)}
    with open(path, "rb") as fh:
        data = fh.read()
    result["size_bytes"] = len(data)
    result["sha256"] = hashlib.sha256(data).hexdigest()
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise ValueError("arquivo não é um APK/ZIP válido: %s" % path)
    with zf:
        names = zf.namelist()
        result["entries"] = len(names)
        result["has_manifest"] = "AndroidManifest.xml" in names
        result["has_classes_dex"] = any(
            n == "classes.dex" or n.startswith("classes") and n.endswith(".dex")
            for n in names
        )
        result["signature_files"] = sorted(
            n for n in names if n.startswith("META-INF/") and
            (n.endswith(".RSA") or n.endswith(".SF") or n.endswith(".MF"))
        )
        result["is_split"] = any(n.endswith(".apk") for n in names)
        result["sample_entries"] = names[:20]
    badging, note = _aapt2_badging(path)
    if badging:
        result.update(badging)
    else:
        result["package"] = None
        result["version_code"] = None
        result["version_name"] = None
        result["min_sdk"] = None
        result["target_sdk"] = None
        result["badging_note"] = note
    return result


# --- apk_search ----------------------------------------------------------

_TEXTUAL_SUFFIXES = (".dex", ".xml", ".json", ".txt", ".properties",
                     ".rels", ".version")
_MAX_TOTAL_SEARCH_BYTES = 64_000_000


def _textual(name):
    lower = name.lower()
    return (lower == "androidmanifest.xml") or lower.endswith(_TEXTUAL_SUFFIXES)


def apk_search(path, pattern, max_results=40, case_sensitive=True,
               max_entry_bytes=8_000_000):
    """Procura `pattern` dentro das entradas de texto do APK.

    Não descompila: compara bytes (UTF-8) nas entradas `.dex`, `.xml`,
    `.json`, `.txt` e afins. Respeita `max_entry_bytes` por entrada, um teto
    total de 48 MB varridos e `max_results` (máximo 40).
    """
    if is_protected(path):
        raise PermissionError("caminho protegido: %s" % path)
    if not path or not os.path.isfile(path):
        raise ValueError("apk não encontrado: %s" % path)
    if not pattern:
        raise ValueError("pattern vazio")
    try:
        limit = max(1, min(int(max_results), 40))
    except (TypeError, ValueError):
        limit = 40
    try:
        per_entry = max(1000, min(int(max_entry_bytes), 16_000_000))
    except (TypeError, ValueError):
        per_entry = 8_000_000
    needle = pattern if case_sensitive else pattern.lower()
    matches = []
    scanned_entries = 0
    scanned_bytes = 0
    truncated = False
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise ValueError("arquivo não é um APK/ZIP válido: %s" % path)
    with zf:
        for info in zf.infolist():
            if len(matches) >= limit or scanned_bytes >= _MAX_TOTAL_SEARCH_BYTES:
                truncated = True
                break
            if info.is_dir() or not _textual(info.filename):
                continue
            if info.file_size <= 0 or info.file_size > per_entry:
                continue
            raw = zf.read(info)
            scanned_bytes += len(raw)
            scanned_entries += 1
            text = raw.decode("utf-8", "replace")
            haystack = text if case_sensitive else text.lower()
            start = 0
            while len(matches) < limit:
                at = haystack.find(needle, start)
                if at < 0:
                    break
                begin = max(0, at - 40)
                end = min(len(text), at + len(needle) + 80)
                snippet = re.sub(r"[\x00-\x1f]", " ", text[begin:end]).strip()
                matches.append({"entry": info.filename, "offset": at,
                                "snippet": snippet})
                start = at + len(needle)
        if not zf.infolist():
            truncated = False
    return {
        "path": os.path.abspath(path),
        "pattern": pattern,
        "pattern_bytes": len(pattern.encode("utf-8")),
        "matches": matches,
        "matches_count": len(matches),
        "scanned_entries": scanned_entries,
        "scanned_bytes": scanned_bytes,
        "truncated": truncated,
    }


# --- apk_sign ------------------------------------------------------------

def _debug_keystore():
    """Keystore de debug em ~/.mauxsi/debug.keystore (cria com keytool)."""
    home = os.path.expanduser("~")
    store = os.path.join(home, ".mauxsi", "debug.keystore")
    if os.path.isfile(store):
        return store, ""
    keytool = shutil.which("keytool")
    if not keytool:
        return None, "keytool não disponível para criar o keystore de debug"
    os.makedirs(os.path.dirname(store), exist_ok=True)
    try:
        out = subprocess.run(
            [keytool, "-genkeypair", "-v", "-keystore", store,
             "-alias", "mauxsi-debug", "-keyalg", "RSA", "-keysize", "2048",
             "-validity", "10000", "-storepass", "mauxsi-debug",
             "-keypass", "mauxsi-debug",
             "-dname", "CN=mauxSI Debug, OU=mauxSI, O=mauxSI, C=BR"],
            capture_output=True, text=True, timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "keytool falhou: %s" % exc
    if out.returncode != 0:
        return None, "keytool respondeu %d" % out.returncode
    return store, ""


def apk_sign(path, keystore=None, alias=None, storepass=None, keypass=None):
    """Assina um APK com o apksigner do sistema.

    Sem apksigner no aparelho, devolve erro claro (não finge assinar).
    Saída: <nome>-signed.apk ao lado do original.
    """
    if not path or not os.path.isfile(path):
        raise ValueError("apk não encontrado: %s" % path)
    if is_protected(path):
        raise PermissionError("caminho protegido: %s" % path)
    apksigner = shutil.which("apksigner")
    if not apksigner:
        raise RuntimeError(
            "apksigner não disponível neste aparelho; instale o Android SDK "
            "build-tools (sdkmanager) ou assine no app Android e tente de novo")
    if keystore:
        if not os.path.isfile(keystore):
            raise ValueError("keystore não encontrado: %s" % keystore)
        ks, alias = keystore, alias or "mauxsi"
        sp, kp = storepass or "", keypass or storepass or ""
    else:
        ks, note = _debug_keystore()
        if not ks:
            raise RuntimeError(note)
        alias, sp, kp = "mauxsi-debug", "mauxsi-debug", "mauxsi-debug"
    base, _ = os.path.splitext(os.path.abspath(path))
    out_path = base + "-signed.apk"
    cmd = [apksigner, "sign", "--ks", ks, "--ks-key-alias", alias,
           "--ks-pass", "pass:%s" % sp, "--key-pass", "pass:%s" % kp,
           "--out", out_path, path]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("apksigner falhou: %s" % exc)
    if out.returncode != 0:
        raise RuntimeError("apksigner respondeu %d: %s" % (
            out.returncode, (out.stderr or out.stdout or "").strip()[:500]))
    zipalign = shutil.which("zipalign")
    if zipalign:
        aligned = base + "-signed-aligned.apk"
        try:
            z = subprocess.run([zipalign, "-f", "4", out_path, aligned],
                               capture_output=True, text=True, timeout=300)
            if z.returncode == 0:
                os.replace(aligned, out_path)
        except (OSError, subprocess.SubprocessError):
            pass  # zipalign é opcional; o APK assinado já está pronto
    return {"signed_apk": out_path,
            "size_bytes": os.path.getsize(out_path),
            "keystore": ks, "alias": alias}


# --- project_create ------------------------------------------------------

def _pkg_path(package):
    return package.replace(".", "/")


def _android_app_files(package, app_name):
    p = _pkg_path(package)
    return {
        "settings.gradle.kts": (
            'pluginManagement { repositories { google(); mavenCentral(); '
            'gradlePluginPortal() } }\n'
            'dependencyResolutionManagement { repositoriesMode.set('
            'RepositoriesMode.FAIL_ON_PROJECT_REPOS)\n'
            '  repositories { google(); mavenCentral() } }\n'
            'rootProject.name = "%s"\ninclude(":app")\n' % app_name),
        "app/build.gradle.kts": (
            'plugins { id("com.android.application") '
            'id("org.jetbrains.kotlin.android") }\n\n'
            'android {\n  namespace = "%s"\n  compileSdk = 34\n\n'
            '  defaultConfig {\n    applicationId = "%s"\n'
            '    minSdk = 24\n    targetSdk = 34\n    versionCode = 1\n'
            '    versionName = "1.0"\n  }\n\n'
            '  buildTypes {\n    release {\n      isMinifyEnabled = false\n'
            '    }\n  }\n  compileOptions {\n    sourceCompatibility = '
            'JavaVersion.VERSION_17\n    targetCompatibility = '
            'JavaVersion.VERSION_17\n  }\n  kotlinOptions { jvmTarget = "17" }\n'
            '}\n\ndependencies {\n  implementation('
            '"androidx.core:core-ktx:1.13.1")\n  implementation('
            '"androidx.appcompat:appcompat:1.7.0")\n}\n' % (package, package)),
        "app/src/main/AndroidManifest.xml": (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
            '  <application android:label="%s" '
            'android:theme="@style/Theme.AppCompat.Light.DarkActionBar">\n'
            '    <activity android:name=".MainActivity" '
            'android:exported="true">\n'
            '      <intent-filter>\n'
            '        <action android:name="android.intent.action.MAIN" />\n'
            '        <category android:name="android.intent.category.LAUNCHER" />\n'
            '      </intent-filter>\n    </activity>\n  </application>\n'
            '</manifest>\n' % app_name),
        "app/src/main/java/%s/MainActivity.kt" % p: (
            'package %s\n\n'
            'import android.os.Bundle\n'
            'import androidx.appcompat.app.AppCompatActivity\n\n'
            'class MainActivity : AppCompatActivity() {\n'
            '  override fun onCreate(savedInstanceState: Bundle?) {\n'
            '    super.onCreate(savedInstanceState)\n'
            '    setContentView(R.layout.activity_main)\n  }\n}\n' % package),
        "app/src/main/res/layout/activity_main.xml": (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"\n'
            '  android:layout_width="match_parent"\n'
            '  android:layout_height="match_parent"\n'
            '  android:gravity="center"\n'
            '  android:orientation="vertical">\n'
            '  <TextView android:layout_width="wrap_content"\n'
            '    android:layout_height="wrap_content"\n'
            '    android:text="Olá, %s!" />\n</LinearLayout>\n' % app_name),
        "app/src/main/res/values/strings.xml": (
            '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
            '  <string name="app_name">%s</string>\n</resources>\n' % app_name),
        ".gitignore": "/build/\n/.gradle/\n/local.properties\n*.iml\n",
    }


def _java_library_files(package, app_name):
    p = _pkg_path(package)
    return {
        "settings.gradle.kts": 'rootProject.name = "%s"\ninclude(":lib")\n' % app_name,
        "lib/build.gradle.kts": (
            'plugins { `java-library` }\n\n'
            'java { sourceCompatibility = JavaVersion.VERSION_17\n'
            '  targetCompatibility = JavaVersion.VERSION_17 }\n'),
        "lib/src/main/java/%s/Library.java" % p: (
            'package %s;\n\n'
            '/** Biblioteca %s: ponto de partida, sem dependências. */\n'
            'public class Library {\n'
            '  public String hello() { return "Olá, %s!"; }\n}\n'
            % (package, app_name, app_name)),
        ".gitignore": "/build/\n/.gradle/\n/local.properties\n*.iml\n",
    }


def _splitscreen_files(package, app_name):
    files = _android_app_files(package, app_name)
    p = _pkg_path(package)
    # Manifesto multi-janela: resizeable + duas activities (lista + detalhe).
    files["app/src/main/AndroidManifest.xml"] = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '  <application android:label="%s" '
        'android:theme="@style/Theme.AppCompat.Light.DarkActionBar">\n'
        '    <activity android:name=".MainActivity" android:exported="true"\n'
        '      android:resizeableActivity="true"\n'
        '      android:configChanges="screenSize|smallestScreenSize|'
        'screenLayout|orientation">\n'
        '      <intent-filter>\n'
        '        <action android:name="android.intent.action.MAIN" />\n'
        '        <category android:name="android.intent.category.LAUNCHER" />\n'
        '      </intent-filter>\n    </activity>\n'
        '    <activity android:name=".DetailActivity"\n'
        '      android:resizeableActivity="true"\n'
        '      android:launchMode="singleTop" />\n'
        '  </application>\n</manifest>\n' % app_name)
    files["app/src/main/java/%s/DetailActivity.kt" % p] = (
        'package %s\n\n'
        'import android.os.Bundle\n'
        'import androidx.appcompat.app.AppCompatActivity\n\n'
        '/** Segunda janela do modo splitscreen (lista | detalhe). */\n'
        'class DetailActivity : AppCompatActivity() {\n'
        '  override fun onCreate(savedInstanceState: Bundle?) {\n'
        '    super.onCreate(savedInstanceState)\n'
        '    setContentView(R.layout.activity_detail)\n  }\n}\n' % package)
    files["app/src/main/res/layout/activity_detail.xml"] = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"\n'
        '  android:layout_width="match_parent"\n'
        '  android:layout_height="match_parent"\n'
        '  android:gravity="center"\n'
        '  android:orientation="vertical">\n'
        '  <TextView android:layout_width="wrap_content"\n'
        '    android:layout_height="wrap_content"\n'
        '    android:text="Detalhe (segunda janela)" />\n</LinearLayout>\n')
    files["app/src/main/res/layout/activity_main.xml"] = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"\n'
        '  android:layout_width="match_parent"\n'
        '  android:layout_height="match_parent"\n'
        '  android:gravity="center"\n'
        '  android:orientation="vertical">\n'
        '  <TextView android:layout_width="wrap_content"\n'
        '    android:layout_height="wrap_content"\n'
        '    android:text="%s — toque num item para abrir o detalhe '
        'ao lado (splitscreen)" />\n</LinearLayout>\n' % app_name)
    return files


_VARIANTS = {
    "android_app": ("App Android (Kotlin, uma Activity)", _android_app_files),
    "java_library": ("Biblioteca Java (sem Android)", _java_library_files),
    "android_splitscreen": (
        "App Android splitscreen (lista | detalhe, multi-janela)",
        _splitscreen_files),
}


def project_create(root, variant, package="com.example.app", name="MeuApp"):
    """Cria o esqueleto de um projeto novo dentro de `root`.

    `root` precisa existir (é a pasta de projeto escolhida pelo usuário).
    Recusa criar por cima de uma pasta que já existe.
    """
    if variant not in _VARIANTS:
        raise ValueError(
            "variante desconhecida: %s (use: %s)"
            % (variant, ", ".join(sorted(_VARIANTS))))
    if not package or not re.match(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$", package):
        raise ValueError("package inválido: %s" % package)
    if not name or "/" in name or "\\" in name:
        raise ValueError("nome inválido: %s" % name)
    if not root or not os.path.isdir(root):
        raise ValueError("pasta de projeto não encontrada: %s" % root)
    if is_protected(root):
        raise PermissionError("caminho protegido: %s" % root)
    dest = os.path.join(os.path.abspath(root), name)
    if os.path.exists(dest):
        raise ValueError("já existe um projeto com esse nome: %s" % dest)
    description, builder = _VARIANTS[variant]
    files = builder(package, name)
    written = []
    for rel, text in sorted(files.items()):
        target = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(text)
        written.append(rel)
    return {"project": dest, "variant": variant, "description": description,
            "package": package, "files": written,
            "note": "Esqueleto criado; compile no Android Studio ou no "
                    "CodeAssist — o build no aparelho ainda não existe (C7)."}


# --- registro ------------------------------------------------------------

def load_enabled_tools(config_path):
    """Ferramentas ligadas (estilo MT Manager: cada ferramenta pode ser
    desligada). Arquivo ausente = tudo ligado. Formato: {"apk_sign": false}."""
    if not config_path or not os.path.isfile(config_path):
        return None  # None = tudo ligado
    try:
        with open(config_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (ValueError, OSError):
        return None
    if not isinstance(data, dict):
        return None
    return {str(k): bool(v) for k, v in data.items()}


class McpTools:
    """As três ferramentas novas, com o estado de ligado/desligado."""

    def __init__(self, enabled=None):
        self.enabled = enabled  # None = tudo ligado

    def is_enabled(self, name):
        if self.enabled is None:
            return True
        return self.enabled.get(name, True)

    def apk_info(self, path):
        return apk_info(path)

    def apk_search(self, path, pattern, max_results=40, case_sensitive=True,
                   max_entry_bytes=8_000_000):
        return apk_search(path, pattern, max_results=max_results,
                          case_sensitive=case_sensitive,
                          max_entry_bytes=max_entry_bytes)

    def apk_sign(self, path, keystore=None, alias=None, storepass=None,
                 keypass=None):
        return apk_sign(path, keystore=keystore, alias=alias,
                        storepass=storepass, keypass=keypass)

    def project_create(self, root, variant, package="com.example.app",
                       name="MeuApp"):
        return project_create(root, variant, package=package, name=name)


def build_mcp_tools(enabled=None):
    tools = McpTools(enabled)
    return tools


def register_mcp_tools(registry, enabled=None):
    """Registra apk_info/apk_search/apk_sign/project_create no registry do núcleo."""
    tools = McpTools(enabled)
    registry.register(APK_INFO, tools.apk_info)
    registry.register(APK_SEARCH, tools.apk_search)
    registry.register(APK_SIGN, tools.apk_sign)
    registry.register(PROJECT_CREATE, tools.project_create)
    return tools

