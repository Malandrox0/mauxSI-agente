"""PC-004.3.1 F09: validacao integral da cadeia na inicializacao."""
import json
import os
import sys
import tempfile
import time
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from contracts import Event
from security import AuditIntegrityError, PersistentAuditSink


def _append(sink, quantidade):
    for indice in range(quantidade):
        sink.append(Event("tool.test", {"n": indice}))


def _linhas(caminho):
    with open(caminho, "r", encoding="utf-8") as arquivo:
        return [linha for linha in arquivo if linha.strip()]


def _escrever(caminho, linhas):
    with open(caminho, "w", encoding="utf-8", newline="\n") as arquivo:
        arquivo.writelines(linhas)


class TestCadeiaNaInicializacao(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._dir.name, "audit.jsonl")

    def tearDown(self):
        self._dir.cleanup()

    def _sink_rotativo(self, *, retention_days=30):
        return PersistentAuditSink(
            self.path,
            max_bytes=10_000_000,
            max_records=2,
            max_files=3,
            retention_days=retention_days,
        )

    def test_reinicializacao_apos_log_valido(self):
        sink = PersistentAuditSink(self.path)
        _append(sink, 3)
        sink.close()

        novo = PersistentAuditSink(self.path)
        verificacao = novo.verify()
        self.assertTrue(verificacao.ok, verificacao.error)
        self.assertTrue(verificacao.anchored)
        self.assertEqual(verificacao.records, 3)

        novo.append(Event("tool.test", {"n": 99}))
        self.assertTrue(novo.verify().ok)

    def test_registro_antigo_adulterado_impede_inicializacao(self):
        sink = self._sink_rotativo()
        _append(sink, 6)
        sink.close()

        alvo = f"{self.path}.2"
        self.assertTrue(os.path.exists(alvo))
        linhas = _linhas(alvo)
        linhas[0] = linhas[0].replace('"tool.test"', '"adulterado"')
        _escrever(alvo, linhas)

        with self.assertRaises(AuditIntegrityError):
            PersistentAuditSink(self.path)

    def test_registro_final_adulterado_impede_inicializacao(self):
        sink = PersistentAuditSink(self.path)
        _append(sink, 3)
        sink.close()

        linhas = _linhas(self.path)
        linhas[-1] = linhas[-1].replace('"tool.test"', '"adulterado"')
        _escrever(self.path, linhas)

        with self.assertRaises(AuditIntegrityError):
            PersistentAuditSink(self.path)

    def test_truncamento_impede_inicializacao(self):
        sink = PersistentAuditSink(self.path)
        _append(sink, 2)
        sink.close()

        with open(self.path, "r", encoding="utf-8") as arquivo:
            conteudo = arquivo.read()
        with open(self.path, "w", encoding="utf-8", newline="\n") as arquivo:
            arquivo.write(conteudo[:-7])

        with self.assertRaises(AuditIntegrityError):
            PersistentAuditSink(self.path)

    def test_sequencia_quebrada_entre_arquivos_impede_inicializacao(self):
        sink = self._sink_rotativo()
        _append(sink, 6)
        sink.close()

        alvo = f"{self.path}.2"
        linhas = _linhas(alvo)
        # Remove o registro seq=3; o seguinte (seq=4) fica sem predecessor.
        _escrever(alvo, linhas[1:])

        with self.assertRaises(AuditIntegrityError):
            PersistentAuditSink(self.path)

    def test_rotacao_valida_sobrevive_ao_reinicio(self):
        sink = self._sink_rotativo()
        _append(sink, 6)
        sink.close()

        novo = self._sink_rotativo()
        verificacao = novo.verify()
        self.assertTrue(verificacao.ok, verificacao.error)
        self.assertTrue(verificacao.anchored)
        self.assertEqual(verificacao.records, 6)

        novo.append(Event("tool.test", {"n": 99}))
        self.assertTrue(novo.verify().ok)
        self.assertEqual(novo.verify().records, 7)

    def test_retencao_remove_prefixo_e_preserva_cadeia_nao_ancorada(self):
        sink = self._sink_rotativo()
        _append(sink, 6)
        sink.close()

        antigo = time.time() - 3 * 86400
        os.utime(f"{self.path}.3", (antigo, antigo))

        novo = self._sink_rotativo(retention_days=1)
        self.assertFalse(os.path.exists(f"{self.path}.3"))
        verificacao = novo.verify()
        self.assertTrue(verificacao.ok, verificacao.error)
        self.assertFalse(verificacao.anchored)
        self.assertEqual(verificacao.records, 4)

    def test_arquivo_vazio_continua_valido(self):
        sink = PersistentAuditSink(self.path)
        sink.close()
        novo = PersistentAuditSink(self.path)
        self.assertTrue(novo.verify().ok)
        novo.append(Event("tool.test", {"n": 1}))
        self.assertTrue(novo.verify().ok)


if __name__ == "__main__":
    unittest.main(verbosity=2)
