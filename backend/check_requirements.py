#!/usr/bin/env python3
"""
Verifica se o ambiente atende a TODOS os requisitos do projeto.

Checa, em ordem:
  1) versao minima do Python;
  2) cada dependencia de requirements.txt / requirements-dev.txt instalada e
     satisfazendo o specifier (usa 'packaging' quando disponivel);
  3) compatibilidade critica bcrypt x passlib (o bug dos "72 bytes");
  4) smoke funcional: importa os modulos principais e roda hash/verify do bcrypt.

Saida: codigo 0 se tudo OK, 1 se houver qualquer pendencia.
Uso:  python check_requirements.py
"""
import sys
from pathlib import Path

MIN_PY = (3, 10)


def ler_requisitos(caminho: Path) -> list[str]:
    itens: list[str] = []
    if not caminho.exists():
        return itens
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or linha.startswith("-r"):
            continue
        linha = linha.split("#", 1)[0].strip()   # remove comentario inline
        if linha:
            itens.append(linha)
    return itens


def nome_base(req: str) -> str:
    nome = req
    for op in ("==", ">=", "<=", "~=", "!=", ">", "<"):
        if op in nome:
            nome = nome.split(op, 1)[0]
            break
    return nome.split("[", 1)[0].strip()   # tira extras tipo [standard]


def main() -> int:
    ok = True
    print("== Verificacao de requisitos: Onde esta o buraco ==\n")

    v = sys.version_info
    if v[:2] >= MIN_PY:
        print(f"[OK] Python {v.major}.{v.minor}.{v.micro} (>= {MIN_PY[0]}.{MIN_PY[1]})")
    else:
        ok = False
        print(f"[!!] Python {v.major}.{v.minor} — requer >= {MIN_PY[0]}.{MIN_PY[1]}")

    from importlib import metadata

    try:
        from packaging.requirements import Requirement
        from packaging.version import Version
        tem_packaging = True
    except Exception:
        tem_packaging = False
        print("[..] pacote 'packaging' ausente — checagem de versao sera so de presenca")

    base = Path(__file__).resolve().parent
    reqs = ler_requisitos(base / "requirements.txt") + ler_requisitos(base / "requirements-dev.txt")
    vistos, lista = set(), []
    for r in reqs:
        if r not in vistos:
            vistos.add(r)
            lista.append(r)

    print("\n-- Pacotes --")
    for req in lista:
        nb = nome_base(req)
        try:
            inst = metadata.version(nb)
        except Exception:
            ok = False
            print(f"[!!] {nb}: NAO instalado (requer {req})")
            continue
        if tem_packaging:
            try:
                spec = Requirement(req).specifier
                if Version(inst) in spec or not str(spec):
                    print(f"[OK] {nb} {inst} satisfaz '{req}'")
                else:
                    ok = False
                    print(f"[!!] {nb} {inst} NAO satisfaz '{req}'")
            except Exception:
                print(f"[OK] {nb} {inst} (specifier nao validado)")
        else:
            print(f"[OK] {nb} {inst} instalado")

    print("\n-- Compatibilidade critica (bcrypt x passlib) --")
    try:
        bver = metadata.version("bcrypt")
        if tem_packaging:
            incompat = Version(bver) >= Version("4.1")
        else:
            incompat = not (bver.startswith("4.0") or bver.startswith("3."))
        if incompat:
            ok = False
            print(f"[!!] bcrypt {bver} incompativel com passlib 1.7.4 (erro dos 72 bytes). Use bcrypt==4.0.1.")
        else:
            print(f"[OK] bcrypt {bver} compativel com passlib")
    except Exception:
        ok = False
        print("[!!] bcrypt NAO instalado")

    print("\n-- Smoke funcional --")
    try:
        import fastapi, uvicorn, sqlmodel, jose, httpx, multipart  # noqa: F401
        from passlib.context import CryptContext
        ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")
        assert ctx.verify("senha-de-teste", ctx.hash("senha-de-teste"))
        print("[OK] imports principais + bcrypt hash/verify funcionando")
    except Exception as e:
        ok = False
        print(f"[!!] falha no smoke funcional: {type(e).__name__}: {e}")

    print("\n-- Smoke do projeto --")
    try:
        import main as _main  # importa a app: rotas, modelos, validacao (sem subir servidor/rede)
        print("[OK] a aplicacao importa sem erros (main, models, rotas)")
    except Exception as e:
        ok = False
        print(f"[!!] falha ao importar a aplicacao: {type(e).__name__}: {e}")

    print()
    if ok:
        print("RESULTADO: todos os requisitos satisfeitos.")
        return 0
    print("RESULTADO: ha pendencias acima. Rode 'setup' para instalar/corrigir.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
