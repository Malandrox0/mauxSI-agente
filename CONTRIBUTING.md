# Regras de trabalho

Autor/mantenedor: Maurício da Silva

- Nunca commitar chaves, tokens, senhas, seed phrases ou modelos (.gguf). O .gitignore já bloqueia, mas confira antes do commit.
- Pastas por equipe: Cell = runtimes/android, apps/android, docs/cell, tests/cell. PC = runtimes/desktop, apps/desktop, docs/pc, tests/pc.
- packages/contracts só muda com acordo das duas equipes (pedido em docs/contract-changes/).
- Branches: cell/<missao> e pc/<missao>. Pull Request para a branch de integração, com testes passando. Nada vai para main sem build e teste.
- Não fundir código sem build e teste. Não publicar release sem verificar APK e SHA.
- Antes de cada missão: git pull. Ao terminar: testes, commit, push, relatório.
- O app não deve depender de Termux ou de outro aplicativo para funcionar. Nada de expor servidor em 0.0.0.0. Nada de subir APKs no GitHub.
- Rodar testes: python tests/test_core.py -v
