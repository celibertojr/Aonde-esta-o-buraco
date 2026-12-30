"""
Camada de RENDA (IBGE) — renda média mensal domiciliar PER CAPITA por município.

Segue a mesma filosofia do `ibge.py` e o princípio nº 3 do projeto: só dado
municipal por API leve (nada de shapefile). Uma consulta à SIDRA, com cache em
memória e em disco. O join com a malha de municípios (no frontend) é feito pelo
CÓDIGO IBGE do município (7 dígitos), não pelo nome.

===========================================================================
 AJUSTE A TABELA se o IBGE renumerar (ou defina as variáveis de ambiente
 SIDRA_RENDA_TABELA / SIDRA_RENDA_PERIODO — sem editar código):

   - Precisa ser uma tabela com RENDA MÉDIA PER CAPITA por MUNICÍPIO (nível N6).
   - O parsing usa, de cada linha: D1C (código IBGE, 7 dígitos), D1N
     ("Município - UF") e V (valor em R$); dentre as variáveis, escolhe a que
     tem "médio" no nome (ignora "mediano").
   - Confirme abrindo no navegador a URL impressa no log de arranque.

 PADRÃO: usa o Censo 2010 (renda per capita municipal já consolidada e estável)
 para a camada FUNCIONAR de imediato. Troque para a tabela do Censo 2022 quando
 confirmar o número no SIDRA — ex.:  SIDRA_RENDA_TABELA=XXXX SIDRA_RENDA_PERIODO=2022
===========================================================================
"""
import json
import os
import time
import unicodedata
from pathlib import Path

import httpx

TABELA = os.environ.get("SIDRA_RENDA_TABELA", "3974")
PERIODO = os.environ.get("SIDRA_RENDA_PERIODO", "2010")
# v/all: pega todas as variáveis da tabela; filtramos a "média per capita".
URL_RENDA = f"https://apisidra.ibge.gov.br/values/t/{TABELA}/n6/all/v/all/p/{PERIODO}"

USER_AGENT = "OndeEstaOBuraco/1.0 (+https://github.com/; contato: app)"
# Em produção, DADOS_DIR = disco persistente (mesma lógica do ibge.py).
_ARQ_CACHE = Path(os.environ.get("DADOS_DIR", Path(__file__).resolve().parent)) / "renda_municipios.json"

# cache: {codigo_ibge(str): {"nome": str, "uf": str, "renda": float}}
_cache: dict[str, dict] = {}


def _num(v):
    """Converte o valor da SIDRA em float; '...', '-', '' viram None."""
    if v is None:
        return None
    s = str(v).strip().replace(" ", "")
    if s in ("", "-", "..", "...", "X", "x"):
        return None
    if "," in s:
        # vírgula decimal (e ponto como milhar, se houver): "1.234,56" -> "1234.56"
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _baixar(tentativas: int = 3) -> bool:
    """Baixa a tabela da SIDRA e preenche o cache. True se conseguiu."""
    cabecalhos = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    for tentativa in range(1, tentativas + 1):
        try:
            resp = httpx.get(URL_RENDA, timeout=45.0, headers=cabecalhos)
            resp.raise_for_status()
            linhas = resp.json()
            if not isinstance(linhas, list) or len(linhas) < 2:
                return False
            for lin in linhas[1:]:                     # linhas[0] é o cabeçalho
                cod = str(lin.get("D1C", "")).strip()
                nome_uf = lin.get("D1N", "") or ""
                varnome = (lin.get("D2N", "") or "").lower()
                valor = _num(lin.get("V"))
                if not cod or valor is None:
                    continue
                if "median" in varnome:                # queremos a média, não a mediana
                    continue
                if varnome and ("médio" not in varnome and "medio" not in varnome):
                    continue                           # ignora outras variáveis
                if " - " in nome_uf:
                    municipio, uf = nome_uf.rsplit(" - ", 1)
                else:
                    municipio, uf = nome_uf, ""
                _cache[cod] = {"nome": municipio.strip(), "uf": uf.strip(), "renda": valor}
            return bool(_cache)
        except Exception:
            if tentativa < tentativas:
                time.sleep(1.5 * tentativa)
    return False


def _ler_disco() -> bool:
    if not _ARQ_CACHE.exists():
        return False
    try:
        _cache.update(json.loads(_ARQ_CACHE.read_text(encoding="utf-8")))
        return bool(_cache)
    except Exception:
        return False


def _grava_disco() -> None:
    try:
        _ARQ_CACHE.write_text(json.dumps(_cache, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass   # cache em disco é só otimização


def carregar(forcar: bool = False) -> int:
    """Garante o cache preenchido (memória -> disco -> SIDRA). Retorna a contagem."""
    if _cache and not forcar:
        return len(_cache)
    if forcar:
        _cache.clear()
        _indice_nome.clear()   # senão renda_por_nome ficaria com valores antigos

    origem = "disco"
    if not _cache and not _ler_disco():
        origem = "API SIDRA"
        if _baixar():
            _grava_disco()

    if _cache:
        print(f"[RENDA] {len(_cache)} municipios (origem: {origem}). URL: {URL_RENDA}")
    else:
        print(f"[RENDA] indisponivel — confira/ajuste a tabela SIDRA. URL: {URL_RENDA}")
    return len(_cache)


def dados() -> dict:
    """Cache completo {codigo: {nome, uf, renda}} (carrega sob demanda)."""
    if not _cache:
        carregar()
    return _cache


# índice auxiliar por (nome_normalizado, uf) -> renda, para cruzar com os relatos
# (que guardam nome do município, não o código IBGE).
_indice_nome: dict[tuple[str, str], float] = {}


def _norm(texto: str) -> str:
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).strip().lower()


def renda_por_nome(municipio: str, uf: str):
    """Renda per capita do município buscando por nome+UF (ou None)."""
    if not _cache:
        carregar()
    if not _indice_nome and _cache:
        for v in _cache.values():
            if v.get("nome"):
                _indice_nome[(_norm(v["nome"]), (v.get("uf") or "").strip())] = v["renda"]
    return _indice_nome.get((_norm(municipio), (uf or "").strip()))


def status() -> dict:
    return {
        "municipios": len(_cache),
        "fonte": f"IBGE/SIDRA — tabela {TABELA}, período {PERIODO} (renda média per capita)",
        "url": URL_RENDA,
    }
