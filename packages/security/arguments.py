"""Inspecao e saneamento de argumentos antes da politica e da execucao.

Regras centrais:

* apenas ``collections.abc.Mapping`` e aceito como argumento nomeado;
* ``str`` exato e aceito; subclasses de ``str`` sao rejeitadas;
* ``PathLike`` e convertido no maximo uma vez, com cache local por chamada;
* a execucao recebe uma copia canonica (``dict``/``list``/``tuple``/``set``)
  contendo somente os valores que foram inspecionados;
* tipos nao suportados, ciclos e falhas de iteracao/conversao negam a chamada.

O saneamento nao executa a ferramenta; apenas prepara os argumentos.
"""
from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any, Dict, List, Optional, Tuple

from .paths import protected_reason


class _ArgumentoInvalido(Exception):
    """Argumento que nao pode ser inspecionado ou convertido com seguranca."""


def _tipo_invalido(valor: Any) -> str:
    return f"argumento não suportado: {type(valor).__name__}"


class _CacheConversaoPathLike:
    """Converte cada PathLike no maximo uma vez por chamada."""

    def __init__(self) -> None:
        self._resultados: Dict[int, Tuple[str, Any]] = {}
        self._referencias: List[Any] = []

    def converter(self, valor: Any) -> str:
        identificador = id(valor)
        if identificador in self._resultados:
            estado, conteudo = self._resultados[identificador]
            if estado == "ok":
                return conteudo
            raise _ArgumentoInvalido(conteudo)

        # Referencia forte ate o fim da chamada: evita reutilizacao de id().
        self._referencias.append(valor)
        try:
            texto = os.fspath(valor)
        except Exception as exc:
            mensagem = (
                f"argumento de caminho inválido: "
                f"{type(valor).__name__} ({type(exc).__name__})"
            )
            self._resultados[identificador] = ("erro", mensagem)
            raise _ArgumentoInvalido(mensagem) from exc

        if isinstance(texto, bytes):
            try:
                texto = os.fsdecode(texto)
            except Exception as exc:
                mensagem = (
                    f"argumento de caminho inválido: {type(valor).__name__} "
                    f"({type(exc).__name__})"
                )
                self._resultados[identificador] = ("erro", mensagem)
                raise _ArgumentoInvalido(mensagem) from exc

        if type(texto) is not str:
            mensagem = (
                f"argumento de caminho inválido: {type(valor).__name__} "
                "não converteu para str primitiva"
            )
            self._resultados[identificador] = ("erro", mensagem)
            raise _ArgumentoInvalido(mensagem)

        self._resultados[identificador] = ("ok", texto)
        return texto


def _iterar_strings(
    valor: Any,
    vistos: Optional[set] = None,
    cache: Optional[_CacheConversaoPathLike] = None,
):
    """Percorre valores inspecionaveis, sem chamar ``str()`` generico."""
    if cache is None:
        cache = _CacheConversaoPathLike()
    if type(valor) is str:
        yield valor
        return
    if isinstance(valor, str):
        raise _ArgumentoInvalido(
            f"argumento de caminho inválido: subclasse de str "
            f"({type(valor).__name__})"
        )
    if isinstance(valor, bytes):
        try:
            yield os.fsdecode(valor)
        except Exception as exc:
            raise _ArgumentoInvalido(
                f"argumento de caminho inválido: bytes ({type(exc).__name__})"
            ) from exc
        return
    if isinstance(valor, os.PathLike):
        # Um objeto patologico que tambem seja container tem o caminho e o
        # conteudo inspecionados; um PathLike comum termina aqui.
        yield cache.converter(valor)
        if not isinstance(valor, (Mapping, list, tuple, set, frozenset)):
            return
    if isinstance(valor, Mapping):
        if vistos is None:
            vistos = set()
        identificador = id(valor)
        if identificador in vistos:
            return
        vistos.add(identificador)
        for chave, item in valor.items():
            yield from _iterar_strings(chave, vistos, cache)
            yield from _iterar_strings(item, vistos, cache)
        return
    if isinstance(valor, (list, tuple, set, frozenset)):
        if vistos is None:
            vistos = set()
        identificador = id(valor)
        if identificador in vistos:
            return
        vistos.add(identificador)
        for item in valor:
            yield from _iterar_strings(item, vistos, cache)
        return
    if valor is None or isinstance(valor, (bool, int, float)):
        return
    raise _ArgumentoInvalido(_tipo_invalido(valor))


def inspect_arguments(args: Any) -> Optional[str]:
    """Devolve o motivo de negacao ou ``None`` se os argumentos sao aceitaveis."""
    if not isinstance(args, Mapping):
        return "argumentos devem ser um mapeamento"

    cache = _CacheConversaoPathLike()
    try:
        if "path" in args:
            caminho = args.get("path")
            if caminho is not None:
                if isinstance(caminho, os.PathLike):
                    texto = cache.converter(caminho)
                    motivo = protected_reason(texto)
                    if motivo:
                        return motivo
                    # Se tambem for container, a inspecao completa continua
                    # abaixo; um PathLike comum sera reutilizado pelo cache.
                elif type(caminho) is str:
                    motivo = protected_reason(caminho)
                    if motivo:
                        return motivo
                else:
                    return (
                        f"argumento de caminho inválido: "
                        f"{type(caminho).__name__}"
                    )

        for valor in _iterar_strings(args, cache=cache):
            motivo = protected_reason(valor)
            if motivo:
                return motivo
    except _ArgumentoInvalido as exc:
        return str(exc)
    except Exception as exc:
        return f"argumentos não inspecionáveis: {type(exc).__name__}"
    return None


def _sanitizar(
    valor: Any,
    cache: _CacheConversaoPathLike,
    memo: Dict[int, Any],
    pilha: set,
) -> Any:
    if type(valor) is str:
        motivo = protected_reason(valor)
        if motivo:
            raise _ArgumentoInvalido(motivo)
        return valor
    if isinstance(valor, str):
        raise _ArgumentoInvalido(
            f"argumento de caminho inválido: subclasse de str "
            f"({type(valor).__name__})"
        )
    if valor is None or type(valor) is bool:
        return valor
    if type(valor) is int:
        return valor
    if type(valor) is float:
        return valor
    if isinstance(valor, bytes):
        try:
            texto = os.fsdecode(valor)
        except Exception as exc:
            raise _ArgumentoInvalido(
                f"argumento de caminho inválido: bytes ({type(exc).__name__})"
            ) from exc
        motivo = protected_reason(texto)
        if motivo:
            raise _ArgumentoInvalido(motivo)
        return texto

    if isinstance(valor, os.PathLike):
        if isinstance(valor, (Mapping, list, tuple, set, frozenset)):
            raise _ArgumentoInvalido(
                "objeto híbrido PathLike/contêiner não suportado"
            )
        texto = cache.converter(valor)
        motivo = protected_reason(texto)
        if motivo:
            raise _ArgumentoInvalido(motivo)
        return texto

    if isinstance(valor, Mapping):
        identificador = id(valor)
        if identificador in pilha:
            raise _ArgumentoInvalido("estrutura cíclica não suportada na execução")
        if identificador in memo:
            return memo[identificador]
        pilha.add(identificador)
        limpo: Dict[Any, Any] = {}
        for chave, item in valor.items():
            chave_limpa = _sanitizar(chave, cache, memo, pilha)
            item_limpo = _sanitizar(item, cache, memo, pilha)
            try:
                limpo[chave_limpa] = item_limpo
            except TypeError as exc:
                raise _ArgumentoInvalido(
                    "chave de argumento não suportada"
                ) from exc
        pilha.remove(identificador)
        memo[identificador] = limpo
        return limpo

    if isinstance(valor, list):
        identificador = id(valor)
        if identificador in pilha:
            raise _ArgumentoInvalido("estrutura cíclica não suportada na execução")
        if identificador in memo:
            return memo[identificador]
        pilha.add(identificador)
        limpo_lista = [_sanitizar(item, cache, memo, pilha) for item in valor]
        pilha.remove(identificador)
        memo[identificador] = limpo_lista
        return limpo_lista

    if isinstance(valor, tuple):
        identificador = id(valor)
        if identificador in pilha:
            raise _ArgumentoInvalido("estrutura cíclica não suportada na execução")
        if identificador in memo:
            return memo[identificador]
        pilha.add(identificador)
        limpo_tupla = tuple(_sanitizar(item, cache, memo, pilha) for item in valor)
        pilha.remove(identificador)
        memo[identificador] = limpo_tupla
        return limpo_tupla

    if isinstance(valor, (set, frozenset)):
        identificador = id(valor)
        if identificador in pilha:
            raise _ArgumentoInvalido("estrutura cíclica não suportada na execução")
        if identificador in memo:
            return memo[identificador]
        pilha.add(identificador)
        limpo_set = {_sanitizar(item, cache, memo, pilha) for item in valor}
        pilha.remove(identificador)
        resultado = frozenset(limpo_set) if isinstance(valor, frozenset) else limpo_set
        memo[identificador] = resultado
        return resultado

    raise _ArgumentoInvalido(_tipo_invalido(valor))


def sanitize_arguments(args: Any) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Devolve ``(argumentos_canonicos, motivo_de_negacao)``.

    A execucao deve usar exclusivamente o primeiro elemento. Em qualquer falha
    o primeiro elemento e ``None`` e a ferramenta nao deve ser chamada.
    """
    if not isinstance(args, Mapping):
        return None, "argumentos devem ser um mapeamento"

    cache = _CacheConversaoPathLike()
    try:
        limpo = _sanitizar(args, cache, {}, set())
    except _ArgumentoInvalido as exc:
        return None, str(exc)
    except Exception as exc:
        return None, f"argumentos não inspecionáveis: {type(exc).__name__}"

    if not isinstance(limpo, dict):
        return None, "argumentos normalizados não formam um mapeamento"
    for chave in limpo:
        if type(chave) is not str:
            return None, (
                f"chave de argumento inválida: {type(chave).__name__}"
            )
    return limpo, None
