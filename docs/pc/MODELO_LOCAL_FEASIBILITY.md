# Viabilidade de modelo local no PC (P5) — sem download

**Data:** 2026-12-07
**Objetivo:** apoiar a decisão COM-PC-06 (modelo local, externo ou híbrido) sem
baixar nem executar modelo nesta missão.

## 1. Hardware real

| Item | Valor |
|---|---|
| CPU | Intel Core i5-7300HQ @ 2.50 GHz |
| Núcleos / threads | 4 / 4 |
| RAM | 7,9 GB |
| Disco livre em `C:` | ~285 GB |
| GPU | não medida nesta fase (provável integrada; sem VRAM dedicada) |
| SO | Windows 11 10.0.26200 |

## 2. Expectativa para modelos GGUF

Estimativas conservadoras para CPU-only, 4 threads, sem GPU:

| Modelo | Quantização | RAM aprox. | Velocidade esperada | Uso |
|---|---|---|---|---|
| 1B–1.5B | Q4_K_M | 1,5–2,5 GB | ~5–12 tok/s | respostas curtas, testes |
| 3B | Q4_K_M | 2,5–3,5 GB | ~2–6 tok/s | uso leve, latência alta |
| 7B–8B | Q4_K_M | 5–6 GB | ~1–3 tok/s | inviável junto do app/Windows |
| 7B+ | Q5/Q8 | 7–9 GB | <1 tok/s | não recomendado |

Esses números são estimativas; precisam de medição real antes de prometer
qualidade ou velocidade.

## 3. Impacto no produto

- Chat local viável apenas com modelos pequenos e respostas curtas.
- Contexto longo e código tendem a sofrer com 1B–3B.
- O app + Windows + auditoria já consomem RAM; 7B compete por memória.
- Sem GPU, streaming ajuda a percepção, mas não aumenta throughput.

## 4. Comparação com provedor externo

| Critério | Local pequeno | Externo |
|---|---|---|
| Privacidade | alta (nada sai) | depende do provedor |
| Qualidade | limitada | alta |
| Latência | varia com CPU | rede + fila |
| Custo | energia | por token |
| Offline | sim | não |
| Complexidade | download/gerenciamento | chave/credencial |

## 5. Recomendação

1. **Curto prazo:** definir a interface de provedor (P6) e usar um provedor
   externo para o Chat funcional; manter o modo local como opção experimental
   com modelo 1B–3B Q4.
2. **Médio prazo:** medir tokens/s real com um GGUF pequeno e decidir se vale
   manter o modo local.
3. **Não prometer** “modelo local bom” neste hardware sem benchmark.

## 6. Próximo passo (depende de você)

- COM-PC-06: escolher o caminho inicial.
- Se externo: COM-PC-07 (credenciais).
- Se local: autorizar download de 1 modelo pequeno e um benchmark controlado.

Nenhum modelo foi baixado nesta missão.
