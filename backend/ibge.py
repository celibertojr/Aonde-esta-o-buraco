"""
Integração com o IBGE — versão 1 (apenas dados de fácil consulta por API).

Nesta primeira versão NÃO baixamos malhas/shapefiles de setor censitário (que
são arquivos pesados). Consumimos um único dado, por uma chamada HTTP simples e
estável: a POPULAÇÃO RESIDENTE POR MUNICÍPIO do Censo 2022.

  Fonte: API SIDRA do IBGE
  Tabela 4714 (População residente) · variável 93 · período 2022 · nível município (N6)
  https://apisidra.ibge.gov.br/values/t/4714/n6/all/v/93/p/2022

Esse dado serve para NORMALIZAR a contagem de buracos (buracos por 100 mil
habitantes), evitando confundir "municípios com mais relatos" com "municípios
com mais buracos".

Robustez (v1.1):
  - User-Agent próprio (boa etiqueta e evita bloqueios em produção);
  - cache em DISCO (populacao_2022.json) além do cache em memória, para não
    depender da API a cada restart e funcionar offline após a 1ª carga;
  - tentativas com pequeno backoff; falha nunca derruba o sistema (por_100k
    apenas fica nulo).
"""
import json
import os
import time
import unicodedata
from pathlib import Path

import httpx

URL_POPULACAO = "https://apisidra.ibge.gov.br/values/t/4714/n6/all/v/93/p/2022"

# Identifica a aplicação nas chamadas (recomendado pelo IBGE/serviços públicos).
USER_AGENT = "OndeEstaOBuraco/1.0 (+https://github.com/; contato: app)"

# Cache em disco: ao lado do módulo em dev; em produção aponte DADOS_DIR para
# o disco persistente (ex.: /var/data no Render), senão o cache some a cada
# deploy e a SIDRA é consultada de novo no arranque.
_ARQUIVO_CACHE = Path(os.environ.get("DADOS_DIR", Path(__file__).resolve().parent)) / "populacao_2022.json"

# cache em memória: {(municipio_normalizado, uf): populacao}
_cache: dict[tuple[str, str], int] = {}


def _normalizar(texto: str) -> str:
    """Coloca em minúsculas e remove acentos, para casar nomes com segurança."""
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return sem_acento.strip().lower()


def _gravar_cache_disco() -> None:
    """Serializa o cache em JSON (chave 'municipio|uf' -> população)."""
    try:
        dados = {f"{m}|{uf}": pop for (m, uf), pop in _cache.items()}
        _ARQUIVO_CACHE.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass   # cache em disco é só otimização; nunca pode quebrar o fluxo


def _carregar_cache_disco() -> bool:
    """Tenta preencher o cache a partir do disco. Retorna True se conseguiu."""
    if not _ARQUIVO_CACHE.exists():
        return False
    try:
        dados = json.loads(_ARQUIVO_CACHE.read_text(encoding="utf-8"))
        for chave, pop in dados.items():
            municipio, uf = chave.rsplit("|", 1)
            _cache[(municipio, uf)] = int(pop)
        return bool(_cache)
    except Exception:
        return False


def _baixar_da_api(tentativas: int = 3) -> bool:
    """
    Baixa a tabela de população da API SIDRA e preenche o cache em memória.

    A resposta é uma lista de objetos: o primeiro é o cabeçalho (rótulos), os
    demais são os municípios. Campos usados:
        D1N -> "Município - UF" (ex.: "Santo André - SP")
        V   -> valor (string com o número de habitantes)
    Retorna True em caso de sucesso.
    """
    cabecalhos = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    for tentativa in range(1, tentativas + 1):
        try:
            resp = httpx.get(URL_POPULACAO, timeout=30.0, headers=cabecalhos)
            resp.raise_for_status()
            linhas = resp.json()[1:]   # descarta o cabeçalho
            for linha in linhas:
                nome_uf = linha.get("D1N", "")
                valor = linha.get("V", "")
                if " - " in nome_uf and str(valor).isdigit():
                    municipio, uf = nome_uf.rsplit(" - ", 1)
                    _cache[(_normalizar(municipio), uf.strip())] = int(valor)
            return bool(_cache)
        except Exception:
            # backoff curto antes de tentar de novo (2ª e 3ª tentativas)
            if tentativa < tentativas:
                time.sleep(1.5 * tentativa)
    return False


def carregar_populacao(forcar: bool = False) -> int:
    """
    Garante o cache de população preenchido e retorna quantos municípios há.

    Ordem: cache em memória -> cache em disco -> API SIDRA. A indisponibilidade
    da API não derruba o sistema (seguimos sem normalização; por_100k = None).
    Use forcar=True para rebaixar da API ignorando os caches.
    """
    if _cache and not forcar:
        return len(_cache)
    if forcar:
        _cache.clear()

    origem = "disco"
    if not _cache and not _carregar_cache_disco():
        origem = "API SIDRA"
        if _baixar_da_api():
            _gravar_cache_disco()   # persiste para os próximos restarts

    if _cache:
        print(f"[IBGE] populacao carregada de {origem}: {len(_cache)} municipios.")
    else:
        print("[IBGE] nao foi possivel carregar a populacao (por_100k ficara nulo).")
    return len(_cache)


def populacao(municipio: str, uf: str) -> int | None:
    """Retorna a população do município (Censo 2022), ou None se não encontrada."""
    if not _cache:
        carregar_populacao()
    return _cache.get((_normalizar(municipio), (uf or "").strip()))


def status_cache() -> dict:
    """Diagnóstico simples da camada IBGE (útil para um health-check)."""
    return {
        "municipios_em_cache": len(_cache),
        "cache_em_disco": _ARQUIVO_CACHE.exists(),
        "fonte": "IBGE, Censo 2022 — tabela SIDRA 4714, variável 93",
    }
