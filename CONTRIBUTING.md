# Regras de trabalho
- Nunca commitar chaves, tokens ou modelos (.gguf). O .gitignore já bloqueia, mas confira antes do commit.
- Pastas por equipe: Cell = runtimes/android, apps/android, docs/cell, tests/cell. PC = runtimes/desktop, apps/desktop, docs/pc, tests/pc.
- packages/contracts só muda com acordo das duas equipes (pedido em docs/contract-changes/).
- Branches: cell/<missao> e pc/<missao>. Pull Request para main, com testes passando.
- Antes de cada missão: git pull. Ao terminar: testes, commit, push, relatório.
- Rodar testes: python tests/test_core.py -v
