#!/usr/bin/env python3
"""
==============================================================
MARKET SHARE — CONSTRUTORAS SP CAPITAL  v2.0 (corrigido)
Baixo/Médio Padrão | Teto R$800.000 | 2024–2025
MRV · Direcional · Cury · Tenda · Plano&Plano · Outros
==============================================================
INSTALAÇÃO:
    pip install requests beautifulsoup4 selenium pandas matplotlib
                fake-useragent tenacity webdriver-manager tqdm lxml

EXECUÇÃO:
    python market_share_sp_v2.py
    python market_share_sp_v2.py --sem-selenium
    python market_share_sp_v2.py --google-api-key SUA_KEY
==============================================================
"""

import argparse, json, logging, re, sys, time, warnings
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, quote

import matplotlib.pyplot as plt
import pandas as pd
import requests
from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from tqdm import tqdm

warnings.filterwarnings("ignore")
requests.packages.urllib3.disable_warnings()   # suprime aviso SSL verify=False

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-8s │ %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# CONSTANTES
# ─────────────────────────────────────────────
PRECO_MAX   = 800_000
PRECO_MIN   = 50_000
SP_LAT_MIN, SP_LAT_MAX = -23.82, -23.40
SP_LON_MIN, SP_LON_MAX = -46.83, -46.36

EMPRESAS_ALVO = {
    "MRV":          ["mrv", "mrv&co", "mrv engenharia", "mrv construtora"],
    "Direcional":   ["direcional", "direcional engenharia", "riva",
                     "riva incorporadora", "riva direcional"],
    "Cury":         ["cury", "cury construtora", "cury incorporadora",
                     "cury engenharia"],
    "Tenda":        ["tenda", "construtora tenda", "tenda construtora",
                     "tenda incorporadora"],
    "Plano&Plano":  ["plano&plano", "plano e plano", "planoplano",
                     "plano & plano"],
}

# Municípios da Grande SP que NÃO são SP Capital
_NAO_SP_CAPITAL = {
    "guarulhos", "osasco", "santo andré", "são bernardo do campo", "mauá",
    "diadema", "carapicuíba", "barueri", "cotia", "taboão da serra",
    "embu das artes", "itapevi", "jandira", "santana de parnaíba",
    "francisco morato", "franco da rocha", "mairiporã", "caieiras",
    "suzano", "mogi das cruzes", "itaquaquecetuba", "ferraz de vasconcelos",
    "poá", "ribeirão pires", "rio grande da serra", "arujá", "santa isabel",
    "salesópolis", "biritiba mirim", "guararema", "jacareí",
    "são josé dos campos", "campinas", "sorocaba", "santos",
}

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0.0.0 Safari/537.36")

# ─────────────────────────────────────────────
# DATACLASS
# ─────────────────────────────────────────────
@dataclass
class Empreendimento:
    nome: str
    construtora_raw: str
    construtora_norm: str
    preco_min: Optional[float]
    preco_max: Optional[float]
    unidades: Optional[int]
    bairro: str
    cidade: str
    lat: Optional[float]
    lon: Optional[float]
    fonte: str
    tipo: str
    mcmv: bool
    url: str = ""

    def preco_medio(self) -> Optional[float]:
        if self.preco_min and self.preco_max:
            return (self.preco_min + self.preco_max) / 2
        return self.preco_min or self.preco_max

    def em_sp_capital(self) -> bool:
        if self.lat and self.lon:
            return (SP_LAT_MIN <= float(self.lat) <= SP_LAT_MAX and
                    SP_LON_MIN <= float(self.lon) <= SP_LON_MAX)
        cidade_l = self.cidade.lower().strip()
        bairro_l = self.bairro.lower().strip()
        if any(c in cidade_l or c in bairro_l for c in _NAO_SP_CAPITAL):
            return False
        return "são paulo" in cidade_l or "sao paulo" in cidade_l or cidade_l == "sp"

    def preco_ok(self) -> bool:
        p = self.preco_medio()
        if p is None:
            return True   # inclui quando desconhecido
        return PRECO_MIN <= p <= PRECO_MAX

    def valido(self) -> bool:
        return self.em_sp_capital() and self.preco_ok()

# ─────────────────────────────────────────────
# UTILITÁRIOS
# ─────────────────────────────────────────────
def norm_empresa(nome: str) -> str:
    n = nome.lower().strip()
    for empresa, aliases in EMPRESAS_ALVO.items():
        if any(a in n for a in aliases):
            return empresa
    return "Outros"

def extrai_preco(txt: str) -> Optional[float]:
    if not txt:
        return None
    txt = re.sub(r"[R$\s]", "", txt).replace(".", "").replace(",", ".")
    m = re.search(r"\d[\d\.]*", txt)
    if m:
        try:
            v = float(m.group())
            return v if v > 10_000 else None
        except ValueError:
            pass
    return None

def nova_session(verify: bool = True) -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept": "application/json, text/html, */*",
        "Accept-Language": "pt-BR,pt;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
    })
    s.verify = verify
    return s

# ─────────────────────────────────────────────
# BASE SCRAPER
# ─────────────────────────────────────────────
class BaseScraper:
    nome: str = "Base"
    delay: float = 1.5
    verify_ssl: bool = True

    def __init__(self):
        self.session = nova_session(verify=self.verify_ssl)
        self.resultados: List[Empreendimento] = []

    def _get(self, url: str, params: dict = None, **kwargs) -> requests.Response:
        time.sleep(self.delay)
        resp = self.session.get(url, params=params, timeout=25,
                                 verify=self.verify_ssl, **kwargs)
        resp.raise_for_status()
        return resp

    def _get_retry(self, url: str, params: dict = None, tentativas: int = 3, **kwargs):
        for i in range(tentativas):
            try:
                return self._get(url, params=params, **kwargs)
            except requests.RequestException as e:
                if i == tentativas - 1:
                    raise
                time.sleep(3 * (i + 1))

    def coletar(self) -> List[Empreendimento]:
        raise NotImplementedError

# ─────────────────────────────────────────────
# 1. VIVA REAL — CORRIGIDO
#    Problema: includeFields causava 400.
#    Solução: remover includeFields, adicionar headers obrigatórios,
#             tentar v2 e v3, fallback para HTML.
# ─────────────────────────────────────────────
class VivaRealScraper(BaseScraper):
    nome = "Viva Real"
    delay = 2.0

    # Endpoints a tentar em ordem
    ENDPOINTS = [
        "https://glue-api.vivareal.com/v2/listings",
        "https://glue-api.vivareal.com/v3/listings",
    ]
    # Fallback HTML
    URL_HTML = "https://www.vivareal.com.br/venda/sp/sao-paulo/apartamento/"

    def __init__(self):
        super().__init__()
        self.session.headers.update({
            "Origin":   "https://www.vivareal.com.br",
            "Referer":  "https://www.vivareal.com.br/",
            "X-Domain": "vivareal.com.br",
            "X-Platform": "WEB",
        })

    def _params_api(self, offset: int) -> dict:
        # SEM includeFields — era isso que causava 400
        return {
            "addressCity":    "Sao Paulo",   # sem acento evita encoding 400
            "addressState":   "SP",
            "addressCountry": "BR",
            "business":       "SALE",
            "unitType":       "APARTMENT",
            "priceMax":       PRECO_MAX,
            "size":           100,
            "from":           offset,
        }

    def _parse(self, listing: dict) -> Optional[Empreendimento]:
        try:
            l   = listing.get("listing", {})
            acc = listing.get("account", {})
            construtora_raw = (acc.get("name") or
                               l.get("advertiserContact", {}).get("name", ""))
            if not construtora_raw:
                return None

            addr = l.get("address", {})
            geo  = addr.get("point", {})
            lat  = geo.get("lat")
            lon  = geo.get("lon")

            pricing  = l.get("pricingInfos", [])
            pmin = pmax = None
            for p in pricing:
                if p.get("businessType") == "SALE":
                    pmin = p.get("price") or p.get("minPrice")
                    pmax = p.get("maxPrice") or pmin
                    break
            if isinstance(pmin, str): pmin = extrai_preco(pmin)
            if isinstance(pmax, str): pmax = extrai_preco(pmax)

            status = l.get("constructionStatus", "").upper()
            tipo = {"OFF_PLAN": "lançamento",
                    "UNDER_CONSTRUCTION": "em_obras",
                    "READY": "pronto"}.get(status, "oferta")

            return Empreendimento(
                nome=l.get("title", ""),
                construtora_raw=construtora_raw,
                construtora_norm=norm_empresa(construtora_raw),
                preco_min=float(pmin) if pmin else None,
                preco_max=float(pmax) if pmax else None,
                unidades=None,
                bairro=addr.get("neighborhood", ""),
                cidade=addr.get("city", "São Paulo"),
                lat=float(lat) if lat else None,
                lon=float(lon) if lon else None,
                fonte="vivareal",
                tipo=tipo,
                mcmv=bool(pmin and float(pmin) <= 500_000),
                url=f"https://www.vivareal.com.br/imovel/{l.get('id','')}",
            )
        except Exception as ex:
            log.debug(f"[VivaReal] parse error: {ex}")
            return None

    def _coletar_api(self) -> List[Empreendimento]:
        """Tenta a API JSON (v2 depois v3)."""
        for endpoint in self.ENDPOINTS:
            todos = []
            offset = 0
            total_api = None
            log.info(f"  [VivaReal] Tentando {endpoint}")
            for page in range(30):
                try:
                    resp = self._get(endpoint, params=self._params_api(offset))
                    data = resp.json()
                    result = (data.get("search", {})
                                  .get("result", {})
                                  .get("listings", []))
                    if total_api is None:
                        total_api = (data.get("search", {})
                                        .get("result", {})
                                        .get("totalCount", 0))
                        log.info(f"  [VivaReal] Total na API: {total_api}")
                    if not result:
                        break
                    for item in result:
                        e = self._parse(item)
                        if e and e.valido():
                            todos.append(e)
                    offset += 100
                    if offset >= (total_api or 0):
                        break
                except requests.HTTPError as he:
                    log.warning(f"  [VivaReal] {endpoint} → {he}")
                    break
                except Exception as ex:
                    log.warning(f"  [VivaReal] Página {page} → {ex}")
                    break
            if todos:
                return todos
        return []

    def _coletar_html(self) -> List[Empreendimento]:
        """Fallback: scraping HTML do site."""
        todos = []
        url = self.URL_HTML
        pagina = 1
        try:
            while pagina <= 20:
                resp = self._get(f"{url}?ordem=mais-recentes&pagina={pagina}")
                soup = BeautifulSoup(resp.text, "lxml")

                # Viva Real carrega via __NEXT_DATA__ ou data-js
                nd = soup.find("script", id="__NEXT_DATA__")
                if nd:
                    try:
                        props = json.loads(nd.string)
                        listings = (
                            props.get("props", {})
                                 .get("pageProps", {})
                                 .get("data", {})
                                 .get("search", {})
                                 .get("result", {})
                                 .get("listings", [])
                        )
                        for item in listings:
                            e = self._parse(item)
                            if e and e.valido():
                                todos.append(e)
                        if not listings:
                            break
                        pagina += 1
                        continue
                    except Exception:
                        pass

                # Se não achou __NEXT_DATA__, tenta cards HTML diretos
                cards = soup.find_all(class_=re.compile(
                    r"property-card|listingCard|listing-card", re.I))
                if not cards:
                    break
                for card in cards:
                    nome_el = card.find(class_=re.compile(r"title|name|heading", re.I))
                    preco_el = card.find(class_=re.compile(r"price|preco|valor", re.I))
                    pub_el = card.find(class_=re.compile(r"publisher|advertiser|construtora", re.I))
                    nome = nome_el.get_text(strip=True) if nome_el else ""
                    preco = extrai_preco(preco_el.get_text() if preco_el else "")
                    construtora_raw = pub_el.get_text(strip=True) if pub_el else "Outros"
                    e = Empreendimento(
                        nome=nome,
                        construtora_raw=construtora_raw,
                        construtora_norm=norm_empresa(construtora_raw),
                        preco_min=preco, preco_max=preco,
                        unidades=None, bairro="", cidade="São Paulo",
                        lat=None, lon=None,
                        fonte="vivareal_html", tipo="oferta",
                        mcmv=bool(preco and preco <= 500_000),
                    )
                    if e.valido():
                        todos.append(e)
                pagina += 1
        except Exception as ex:
            log.warning(f"  [VivaReal HTML] {ex}")
        return todos

    def coletar(self) -> List[Empreendimento]:
        log.info(f"[{self.nome}] Iniciando coleta...")
        todos = self._coletar_api()
        if not todos:
            log.info(f"  [VivaReal] API falhou, tentando HTML...")
            todos = self._coletar_html()
        log.info(f"[{self.nome}] {len(todos)} válidos")
        self.resultados = todos
        return todos

# ─────────────────────────────────────────────
# 2. ZAP IMÓVEIS — CORRIGIDO (mesmo fix do VivaReal)
# ─────────────────────────────────────────────
class ZapScraper(BaseScraper):
    nome = "ZAP Imóveis"
    delay = 2.0
    ENDPOINTS = [
        "https://glue-api.zapimoveis.com.br/v2/listings",
        "https://glue-api.zapimoveis.com.br/v3/listings",
    ]
    URL_HTML = "https://www.zapimoveis.com.br/venda/apartamentos/sp+sao-paulo/"

    def __init__(self):
        super().__init__()
        self.session.headers.update({
            "Origin":   "https://www.zapimoveis.com.br",
            "Referer":  "https://www.zapimoveis.com.br/",
            "X-Domain": "zapimoveis.com.br",
            "X-Platform": "WEB",
        })

    def _params(self, offset: int) -> dict:
        return {
            "addressCity":    "Sao Paulo",
            "addressState":   "SP",
            "addressCountry": "BR",
            "business":       "SALE",
            "unitType":       "APARTMENT",
            "priceMax":       PRECO_MAX,
            "size":           100,
            "from":           offset,
        }

    def _parse(self, item: dict) -> Optional[Empreendimento]:
        """Schema idêntico ao Viva Real (mesmo grupo OLX)."""
        try:
            l   = item.get("listing", {})
            acc = item.get("account", {})
            craw = acc.get("name") or l.get("advertiserContact", {}).get("name", "")
            if not craw:
                return None
            addr = l.get("address", {})
            geo  = addr.get("point", {})
            pricing = l.get("pricingInfos", [])
            pmin = pmax = None
            for p in pricing:
                if p.get("businessType") == "SALE":
                    pmin = p.get("price") or p.get("minPrice")
                    pmax = p.get("maxPrice") or pmin
                    break
            if isinstance(pmin, str): pmin = extrai_preco(pmin)
            if isinstance(pmax, str): pmax = extrai_preco(pmax)
            return Empreendimento(
                nome=l.get("title", ""),
                construtora_raw=craw,
                construtora_norm=norm_empresa(craw),
                preco_min=float(pmin) if pmin else None,
                preco_max=float(pmax) if pmax else None,
                unidades=None,
                bairro=addr.get("neighborhood", ""),
                cidade=addr.get("city", "São Paulo"),
                lat=geo.get("lat"), lon=geo.get("lon"),
                fonte="zapimoveis", tipo="oferta",
                mcmv=bool(pmin and float(pmin) <= 500_000),
            )
        except Exception:
            return None

    def coletar(self) -> List[Empreendimento]:
        log.info(f"[{self.nome}] Iniciando coleta...")
        todos = []
        for endpoint in self.ENDPOINTS:
            offset = 0
            for _ in range(30):
                try:
                    resp = self._get(endpoint, params=self._params(offset))
                    data = resp.json()
                    listings = (data.get("search", {})
                                    .get("result", {})
                                    .get("listings", []))
                    if not listings:
                        break
                    for item in listings:
                        e = self._parse(item)
                        if e and e.valido():
                            todos.append(e)
                    offset += 100
                except Exception as ex:
                    log.warning(f"  [ZAP] {endpoint} → {ex}")
                    break
            if todos:
                break

        # Fallback HTML
        if not todos:
            log.info("  [ZAP] Tentando HTML fallback...")
            try:
                resp = self._get(self.URL_HTML)
                soup = BeautifulSoup(resp.text, "lxml")
                nd = soup.find("script", id="__NEXT_DATA__")
                if nd:
                    props = json.loads(nd.string)
                    listings = (props.get("props", {})
                                     .get("pageProps", {})
                                     .get("data", {})
                                     .get("search", {})
                                     .get("result", {})
                                     .get("listings", []))
                    for item in listings:
                        e = self._parse(item)
                        if e and e.valido():
                            todos.append(e)
            except Exception as ex:
                log.warning(f"  [ZAP HTML] {ex}")

        log.info(f"[{self.nome}] {len(todos)} válidos")
        self.resultados = todos
        return todos

# ─────────────────────────────────────────────
# 3. IMOVELWEB (NOVO — muito mais estável)
# ─────────────────────────────────────────────
class ImovelWebScraper(BaseScraper):
    """
    ImovelWeb tem API JSON interna acessível.
    Endpoint: /napi/search/real-estate
    Muito mais estável que Viva Real/ZAP.
    """
    nome = "ImovelWeb"
    delay = 2.0
    BASE_API = "https://www.imovelweb.com.br/napi/search/real-estate"
    URL_HTML = "https://www.imovelweb.com.br/apartamentos-venda-sao-paulo-sp.html"
    PAGE_SIZE = 20

    def _params_api(self, offset: int) -> dict:
        return {
            "operationType":    1,        # venda
            "propertyType":     2,        # apartamento
            "cityId":           9051,     # São Paulo capital ID interno
            "priceMax":         PRECO_MAX,
            "resultsPerPage":   self.PAGE_SIZE,
            "offset":           offset,
            "sortBy":           "NEWER_FIRST",
        }

    def _parse_api(self, item: dict, fonte: str = "imovelweb") -> Optional[Empreendimento]:
        try:
            craw = (item.get("publisher", {}).get("name") or
                    item.get("advertiser", {}).get("name") or
                    item.get("publisherName", "") or "")
            pmin = item.get("price") or item.get("minPrice")
            pmax = item.get("maxPrice") or pmin
            if isinstance(pmin, str): pmin = extrai_preco(pmin)
            if isinstance(pmax, str): pmax = extrai_preco(pmax)
            addr = item.get("address", {}) or {}
            geo  = item.get("geo", {}) or item.get("location", {}) or {}
            return Empreendimento(
                nome=item.get("title") or item.get("name") or "",
                construtora_raw=craw,
                construtora_norm=norm_empresa(craw),
                preco_min=float(pmin) if pmin else None,
                preco_max=float(pmax) if pmax else None,
                unidades=item.get("totalUnits"),
                bairro=addr.get("neighborhood") or addr.get("district") or "",
                cidade=addr.get("city") or "São Paulo",
                lat=geo.get("lat") or geo.get("latitude"),
                lon=geo.get("lng") or geo.get("longitude"),
                fonte=fonte, tipo="oferta",
                mcmv=bool(pmin and float(pmin) <= 500_000),
                url=item.get("url") or "",
            )
        except Exception:
            return None

    def _coletar_api(self) -> List[Empreendimento]:
        todos = []
        offset = 0
        for _ in range(100):   # máx 2.000 resultados
            try:
                resp = self._get(self.BASE_API, params=self._params_api(offset))
                data = resp.json()
                items = (data.get("realEstates") or
                         data.get("results") or
                         data.get("data") or [])
                if not items:
                    break
                for item in items:
                    e = self._parse_api(item)
                    if e and e.valido():
                        todos.append(e)
                offset += self.PAGE_SIZE
                total = data.get("totalCount") or data.get("total") or 0
                if offset >= total:
                    break
            except Exception as ex:
                log.warning(f"  [ImovelWeb API] {ex}")
                break
        return todos

    def _coletar_html(self) -> List[Empreendimento]:
        """Scraping HTML paginado do ImovelWeb."""
        todos = []
        for pagina in range(1, 51):   # máx 50 páginas
            try:
                url = (self.URL_HTML if pagina == 1
                       else self.URL_HTML.replace(".html", f"-pagina-{pagina}.html"))
                resp = self._get(url)
                soup = BeautifulSoup(resp.text, "lxml")

                # ImovelWeb insere dados em data-qa ou atributos JSON
                cards = (soup.find_all(attrs={"data-qa": re.compile(r"posting|listing", re.I)})
                         or soup.find_all(class_=re.compile(r"postingCard|listing-card|property", re.I)))

                if not cards:
                    break

                for card in cards:
                    # Tenta pegar construtora/publisher
                    pub = (card.find(class_=re.compile(r"publisher|advertiser|construtora", re.I))
                           or card.find(attrs={"data-qa": re.compile(r"publisher|advertiser", re.I)}))
                    nome_el = (card.find(class_=re.compile(r"title|heading|name", re.I))
                               or card.find(["h2", "h3", "h4"]))
                    preco_el = card.find(class_=re.compile(r"price|preco|valor", re.I))
                    bairro_el = card.find(class_=re.compile(r"location|bairro|neighborhood", re.I))

                    craw = pub.get_text(strip=True) if pub else "Outros"
                    nome = nome_el.get_text(strip=True) if nome_el else ""
                    preco = extrai_preco(preco_el.get_text() if preco_el else "")
                    bairro = bairro_el.get_text(strip=True) if bairro_el else ""

                    # Filtro de preço rígido para HTML (sem coordenadas)
                    if preco and preco > PRECO_MAX:
                        continue

                    e = Empreendimento(
                        nome=nome,
                        construtora_raw=craw,
                        construtora_norm=norm_empresa(craw),
                        preco_min=preco, preco_max=preco,
                        unidades=None, bairro=bairro,
                        cidade="São Paulo",
                        lat=None, lon=None,
                        fonte="imovelweb_html", tipo="oferta",
                        mcmv=bool(preco and preco <= 500_000),
                    )
                    if e.valido():
                        todos.append(e)
            except Exception as ex:
                log.warning(f"  [ImovelWeb HTML] página {pagina}: {ex}")
                break
        return todos

    def coletar(self) -> List[Empreendimento]:
        log.info(f"[{self.nome}] Iniciando coleta...")
        todos = self._coletar_api()
        if not todos:
            log.info(f"  [ImovelWeb] API falhou, tentando HTML...")
            todos = self._coletar_html()
        log.info(f"[{self.nome}] {len(todos)} válidos")
        self.resultados = todos
        return todos

# ─────────────────────────────────────────────
# 4. DIRECIONAL — mantido (funcionou bem)
# ─────────────────────────────────────────────
class DirecionalScraper(BaseScraper):
    nome = "Direcional"
    delay = 2.0
    URLS = [
        "https://www.direcional.com.br/encontre-seu-apartamento/?estado=sp&cidade=sao-paulo",
        "https://www.direcional.com.br/encontre-seu-apartamento/",
        "https://www.direcional.com.br/empreendimentos/",
    ]
    URL_RIVA_CORRETA = "https://www.riva.com.br/"   # homepage da Riva

    def _scrape_url(self, url: str, construtora: str = "Direcional") -> List[Empreendimento]:
        resultados = []
        try:
            resp = self._get(url)
            soup = BeautifulSoup(resp.text, "lxml")

            # Tenta __NEXT_DATA__ primeiro
            nd = soup.find("script", id="__NEXT_DATA__")
            if nd:
                try:
                    data = json.loads(nd.string)
                    emps = self._busca_empreendimentos_json(data, construtora)
                    if emps:
                        return emps
                except Exception:
                    pass

            # Cards HTML
            cards = soup.find_all(class_=re.compile(
                r"card|empreendimento|produto|listing|imovel", re.I))
            for card in cards:
                nome_el = card.find(["h2", "h3", "h4"])
                if not nome_el:
                    continue
                nome = nome_el.get_text(strip=True)
                if len(nome) < 3:
                    continue

                preco_el = card.find(class_=re.compile(r"prec|valor|price", re.I))
                preco = extrai_preco(preco_el.get_text() if preco_el else "")
                bairro_el = card.find(class_=re.compile(r"bairro|local|end|location", re.I))
                bairro = bairro_el.get_text(strip=True) if bairro_el else ""
                link = card.find("a")
                url_emp = link.get("href", "") if link else ""
                if url_emp and not url_emp.startswith("http"):
                    url_emp = urljoin(url, url_emp)

                # Filtra por SP
                texto_card = card.get_text().lower()
                tem_sp = ("são paulo" in texto_card or "sao paulo" in texto_card
                          or "sp" in bairro.lower())
                nao_capital = any(c in texto_card for c in _NAO_SP_CAPITAL)

                e = Empreendimento(
                    nome=nome,
                    construtora_raw=construtora,
                    construtora_norm=norm_empresa(construtora),
                    preco_min=preco, preco_max=preco,
                    unidades=None, bairro=bairro,
                    cidade="São Paulo",
                    lat=None, lon=None,
                    fonte=f"{construtora.lower()}_html",
                    tipo="oferta",
                    mcmv=bool(preco and preco <= 500_000),
                    url=url_emp,
                )
                if e.preco_ok() and (tem_sp or not bairro) and not nao_capital:
                    resultados.append(e)
        except Exception as ex:
            log.warning(f"  [{construtora}] {url} → {ex}")
        return resultados

    def _busca_empreendimentos_json(self, obj, construtora: str,
                                     depth: int = 0) -> List[Empreendimento]:
        results = []
        if depth > 10:
            return results
        if isinstance(obj, list):
            for item in obj:
                results.extend(self._busca_empreendimentos_json(item, construtora, depth + 1))
        elif isinstance(obj, dict):
            keys = {k.lower() for k in obj.keys()}
            if ("nome" in keys or "title" in keys) and ("preco" in keys or "valor" in keys or "price" in keys):
                nome = obj.get("nome") or obj.get("title") or str(obj.get("title", {}).get("rendered", ""))
                preco_raw = obj.get("preco") or obj.get("valor") or obj.get("price")
                preco = extrai_preco(str(preco_raw)) if preco_raw else None
                cidade = str(obj.get("cidade", "") or obj.get("city", "") or "São Paulo")
                bairro = str(obj.get("bairro", "") or obj.get("neighborhood", ""))
                e = Empreendimento(
                    nome=str(nome),
                    construtora_raw=construtora,
                    construtora_norm=norm_empresa(construtora),
                    preco_min=preco, preco_max=preco,
                    unidades=obj.get("unidades") or obj.get("totalUnits"),
                    bairro=bairro, cidade=cidade or "São Paulo",
                    lat=obj.get("lat"), lon=obj.get("lon"),
                    fonte=f"{construtora.lower()}_json",
                    tipo=str(obj.get("status", "oferta")),
                    mcmv=bool(preco and preco <= 500_000),
                    url=str(obj.get("link") or obj.get("url") or ""),
                )
                if e.valido():
                    results.append(e)
            for v in obj.values():
                results.extend(self._busca_empreendimentos_json(v, construtora, depth + 1))
        return results

    def coletar(self) -> List[Empreendimento]:
        log.info(f"[{self.nome}] Iniciando coleta...")
        todos = []
        for url in self.URLS:
            emps = self._scrape_url(url, "Direcional")
            todos.extend(emps)
            if emps:
                log.info(f"  [Direcional] {len(emps)} empreendimentos em {url}")
                break   # achou, não precisa tentar as outras

        # Riva (subsidiária) — homepage
        try:
            resp = self._get(self.URL_RIVA_CORRETA)
            soup = BeautifulSoup(resp.text, "lxml")
            # Pega links de empreendimentos na homepage
            links_emp = []
            for a in soup.find_all("a", href=True):
                href = a["href"]
                if "empreendimento" in href.lower() or "imovel" in href.lower():
                    full = urljoin(self.URL_RIVA_CORRETA, href)
                    if "riva.com.br" in full:
                        links_emp.append(full)
            links_emp = list(set(links_emp))[:20]
            for link in links_emp:
                emps = self._scrape_url(link, "Riva")
                todos.extend(emps)
        except Exception as ex:
            log.warning(f"  [Riva] {ex}")

        log.info(f"[{self.nome}] {len(todos)} válidos")
        self.resultados = todos
        return todos

# ─────────────────────────────────────────────
# 5. MRV — URL CORRIGIDA + melhor seletor
# ─────────────────────────────────────────────
class MRVScraper(BaseScraper):
    nome = "MRV"
    delay = 2.5
    URLS = [
        "https://www.mrv.com.br/imoveis/sp/sao-paulo",
        "https://www.mrv.com.br/imoveis/sp/sao-paulo-capital",
        "https://www.mrv.com.br/imoveis/sp/",
    ]

    def _extrair_json(self, soup: BeautifulSoup) -> List[Empreendimento]:
        todos = []
        # Tenta __NEXT_DATA__
        nd = soup.find("script", id="__NEXT_DATA__")
        if nd:
            try:
                data = json.loads(nd.string)
                todos.extend(self._varrer_json(data))
            except Exception:
                pass
        # Tenta scripts com window.__STATE__ ou __REDUX_STATE__
        for script in soup.find_all("script"):
            txt = script.string or ""
            if "empreendimento" in txt.lower() and "preco" in txt.lower():
                # Tenta extrair JSON inline
                match = re.search(r'window\.__\w+\s*=\s*(\{.*?\});', txt, re.DOTALL)
                if match:
                    try:
                        data = json.loads(match.group(1))
                        todos.extend(self._varrer_json(data))
                    except Exception:
                        pass
        return todos

    def _varrer_json(self, obj, depth: int = 0) -> List[Empreendimento]:
        results = []
        if depth > 10 or not obj:
            return results
        if isinstance(obj, list):
            for item in obj:
                results.extend(self._varrer_json(item, depth + 1))
        elif isinstance(obj, dict):
            keys_l = {k.lower() for k in obj.keys()}
            if (("nome" in keys_l or "title" in keys_l or "name" in keys_l)
                    and ("preco" in keys_l or "valor" in keys_l or "price" in keys_l)):
                nome = obj.get("nome") or obj.get("title") or obj.get("name") or ""
                praw = obj.get("preco") or obj.get("valor") or obj.get("price")
                preco = extrai_preco(str(praw)) if praw else None
                e = Empreendimento(
                    nome=str(nome),
                    construtora_raw="MRV",
                    construtora_norm="MRV",
                    preco_min=preco, preco_max=preco,
                    unidades=obj.get("unidades") or obj.get("totalUnits"),
                    bairro=str(obj.get("bairro") or obj.get("neighborhood") or ""),
                    cidade=str(obj.get("cidade") or obj.get("city") or "São Paulo"),
                    lat=obj.get("lat") or obj.get("latitude"),
                    lon=obj.get("lng") or obj.get("longitude"),
                    fonte="mrv_json", tipo="oferta",
                    mcmv=bool(preco and preco <= 500_000),
                )
                if e.valido():
                    results.append(e)
            for v in obj.values():
                results.extend(self._varrer_json(v, depth + 1))
        return results

    def coletar(self) -> List[Empreendimento]:
        log.info(f"[{self.nome}] Iniciando coleta...")
        todos = []
        for url in self.URLS:
            try:
                resp = self._get(url)
                soup = BeautifulSoup(resp.text, "lxml")
                todos.extend(self._extrair_json(soup))
                if todos:
                    log.info(f"  [MRV] {len(todos)} empreendimentos de {url}")
                    break
                # Cards HTML
                cards = soup.find_all(class_=re.compile(
                    r"product|card|empreend|imovel|listing", re.I))
                for card in cards:
                    nome_el = card.find(["h2", "h3", "h4", "strong"])
                    preco_el = card.find(class_=re.compile(r"prec|valor|price", re.I))
                    if not nome_el:
                        continue
                    preco = extrai_preco(preco_el.get_text() if preco_el else "")
                    e = Empreendimento(
                        nome=nome_el.get_text(strip=True),
                        construtora_raw="MRV", construtora_norm="MRV",
                        preco_min=preco, preco_max=preco,
                        unidades=None, bairro="", cidade="São Paulo",
                        lat=None, lon=None,
                        fonte="mrv_html", tipo="oferta",
                        mcmv=bool(preco and preco <= 500_000),
                    )
                    if e.preco_ok():
                        todos.append(e)
                if todos:
                    break
            except Exception as ex:
                log.warning(f"  [MRV] {url} → {ex}")
        log.info(f"[{self.nome}] {len(todos)} válidos")
        self.resultados = todos
        return todos

# ─────────────────────────────────────────────
# 6. CURY — URL CORRIGIDA
#    Domínio correto: cury.net (não construtora.cury.com.br)
# ─────────────────────────────────────────────
class CuryScraper(BaseScraper):
    nome = "Cury"
    delay = 2.0
    URLS = [
        "https://www.cury.net/imoveis/sp/sao-paulo",
        "https://www.cury.net/empreendimentos",
        "https://cury.net/imoveis",
        "https://www.cury.net/",
    ]

    def coletar(self) -> List[Empreendimento]:
        log.info(f"[{self.nome}] Iniciando coleta...")
        todos = []
        for url in self.URLS:
            try:
                resp = self._get(url)
                soup = BeautifulSoup(resp.text, "lxml")

                # __NEXT_DATA__
                nd = soup.find("script", id="__NEXT_DATA__")
                if nd:
                    try:
                        data = json.loads(nd.string)
                        emps = self._varrer(data)
                        if emps:
                            todos.extend(emps)
                            break
                    except Exception:
                        pass

                cards = soup.find_all(class_=re.compile(
                    r"card|empreend|produto|listing|imovel", re.I))
                for card in cards:
                    nome_el = card.find(["h2", "h3", "h4"])
                    if not nome_el:
                        continue
                    preco_el = card.find(class_=re.compile(r"prec|valor|price", re.I))
                    bairro_el = card.find(class_=re.compile(r"bairro|local|end", re.I))
                    preco = extrai_preco(preco_el.get_text() if preco_el else "")
                    bairro = bairro_el.get_text(strip=True) if bairro_el else ""
                    link = card.find("a")
                    url_emp = link.get("href", "") if link else ""
                    if url_emp and not url_emp.startswith("http"):
                        url_emp = urljoin("https://www.cury.net", url_emp)

                    e = Empreendimento(
                        nome=nome_el.get_text(strip=True),
                        construtora_raw="Cury", construtora_norm="Cury",
                        preco_min=preco, preco_max=preco,
                        unidades=None, bairro=bairro, cidade="São Paulo",
                        lat=None, lon=None,
                        fonte="cury_html", tipo="oferta",
                        mcmv=bool(preco and preco <= 500_000),
                        url=url_emp,
                    )
                    if e.preco_ok():
                        todos.append(e)
                if todos:
                    break
            except Exception as ex:
                log.warning(f"  [Cury] {url} → {ex}")

        log.info(f"[{self.nome}] {len(todos)} válidos")
        self.resultados = todos
        return todos

    def _varrer(self, obj, depth: int = 0) -> List[Empreendimento]:
        results = []
        if depth > 10 or not obj:
            return results
        if isinstance(obj, list):
            for item in obj:
                results.extend(self._varrer(item, depth + 1))
        elif isinstance(obj, dict):
            keys_l = {k.lower() for k in obj.keys()}
            if ("nome" in keys_l or "title" in keys_l) and ("prec" in " ".join(keys_l) or "valor" in keys_l):
                nome = obj.get("nome") or obj.get("title") or ""
                praw = obj.get("preco") or obj.get("valor") or obj.get("price")
                preco = extrai_preco(str(praw)) if praw else None
                e = Empreendimento(
                    nome=str(nome), construtora_raw="Cury", construtora_norm="Cury",
                    preco_min=preco, preco_max=preco, unidades=None,
                    bairro=str(obj.get("bairro", "")),
                    cidade=str(obj.get("cidade", "São Paulo")),
                    lat=None, lon=None, fonte="cury_json", tipo="oferta",
                    mcmv=bool(preco and preco <= 500_000),
                )
                if e.valido():
                    results.append(e)
            for v in obj.values():
                results.extend(self._varrer(v, depth + 1))
        return results

# ─────────────────────────────────────────────
# 7. TENDA — URL CORRIGIDA
#    Domínio correto: construtora.tenda.com
# ─────────────────────────────────────────────
class TendaScraper(BaseScraper):
    nome = "Tenda"
    delay = 2.0
    URLS = [
        "https://www.construtora.tenda.com/imoveis?estado=sp&cidade=sao-paulo",
        "https://www.construtora.tenda.com/imoveis",
        "https://www.construtora.tenda.com/",
        "https://www.tenda.com/imoveis/sp/sao-paulo",
        "https://www.tenda.com/",
    ]

    def coletar(self) -> List[Empreendimento]:
        log.info(f"[{self.nome}] Iniciando coleta...")
        todos = []
        for url in self.URLS:
            try:
                resp = self._get(url)
                soup = BeautifulSoup(resp.text, "lxml")

                nd = soup.find("script", id="__NEXT_DATA__")
                if nd:
                    try:
                        data = json.loads(nd.string)
                        items = (data.get("props", {})
                                     .get("pageProps", {})
                                     .get("empreendimentos")
                                 or data.get("props", {})
                                        .get("pageProps", {})
                                        .get("imoveis", []))
                        for item in items:
                            preco = extrai_preco(str(item.get("preco") or item.get("valor") or ""))
                            e = Empreendimento(
                                nome=str(item.get("nome") or item.get("titulo") or ""),
                                construtora_raw="Tenda", construtora_norm="Tenda",
                                preco_min=preco, preco_max=preco,
                                unidades=item.get("unidades"),
                                bairro=str(item.get("bairro", "")),
                                cidade=str(item.get("cidade", "São Paulo")),
                                lat=None, lon=None, fonte="tenda_next", tipo="oferta",
                                mcmv=bool(preco and preco <= 500_000),
                            )
                            if e.valido():
                                todos.append(e)
                        if todos:
                            break
                    except Exception:
                        pass

                cards = soup.find_all(class_=re.compile(
                    r"card|empreend|produto|listing", re.I))
                for card in cards:
                    nome_el = card.find(["h2", "h3", "h4"])
                    preco_el = card.find(class_=re.compile(r"prec|valor|price", re.I))
                    if not nome_el:
                        continue
                    preco = extrai_preco(preco_el.get_text() if preco_el else "")
                    e = Empreendimento(
                        nome=nome_el.get_text(strip=True),
                        construtora_raw="Tenda", construtora_norm="Tenda",
                        preco_min=preco, preco_max=preco,
                        unidades=None, bairro="", cidade="São Paulo",
                        lat=None, lon=None, fonte="tenda_html", tipo="oferta",
                        mcmv=bool(preco and preco <= 500_000),
                    )
                    if e.preco_ok():
                        todos.append(e)
                if todos:
                    break
            except Exception as ex:
                log.warning(f"  [Tenda] {url} → {ex}")

        log.info(f"[{self.nome}] {len(todos)} válidos")
        self.resultados = todos
        return todos

# ─────────────────────────────────────────────
# 8. PLANO&PLANO — SSL CORRIGIDO (verify=False)
# ─────────────────────────────────────────────
class PlanoPianoScraper(BaseScraper):
    nome = "Plano&Plano"
    delay = 2.0
    verify_ssl = False   # SSL mismatch no hostname deles
    URLS = [
        "https://planoplano.com.br/empreendimentos",   # sem www
        "https://planoplano.com.br/imoveis",
        "https://planoplano.com.br/",
        "https://www.planoplano.com.br/empreendimentos",
    ]

    def coletar(self) -> List[Empreendimento]:
        log.info(f"[{self.nome}] Iniciando coleta...")
        todos = []
        for url in self.URLS:
            try:
                resp = self._get(url)
                soup = BeautifulSoup(resp.text, "lxml")

                nd = soup.find("script", id="__NEXT_DATA__")
                if nd:
                    try:
                        data = json.loads(nd.string)
                        emps = data.get("props", {}).get("pageProps", {}).get("empreendimentos", [])
                        for item in emps:
                            preco = extrai_preco(str(item.get("preco") or item.get("valor") or ""))
                            e = Empreendimento(
                                nome=str(item.get("nome") or item.get("titulo") or ""),
                                construtora_raw="Plano&Plano", construtora_norm="Plano&Plano",
                                preco_min=preco, preco_max=preco, unidades=None,
                                bairro=str(item.get("bairro", "")),
                                cidade="São Paulo",
                                lat=None, lon=None, fonte="planoplano_next", tipo="oferta",
                                mcmv=bool(preco and preco <= 500_000),
                            )
                            if e.preco_ok():
                                todos.append(e)
                        if todos:
                            break
                    except Exception:
                        pass

                cards = soup.find_all(class_=re.compile(
                    r"card|empreend|produto|item|listing", re.I))
                for card in cards:
                    nome_el = card.find(["h2", "h3", "h4"])
                    if not nome_el:
                        continue
                    nome = nome_el.get_text(strip=True)
                    if len(nome) < 3:
                        continue
                    preco_el = card.find(class_=re.compile(r"prec|valor|price", re.I))
                    bairro_el = card.find(class_=re.compile(r"bairro|local|region", re.I))
                    preco = extrai_preco(preco_el.get_text() if preco_el else "")
                    bairro = bairro_el.get_text(strip=True) if bairro_el else ""
                    link = card.find("a")
                    url_emp = link.get("href", "") if link else ""
                    if url_emp and not url_emp.startswith("http"):
                        url_emp = urljoin("https://planoplano.com.br", url_emp)
                    e = Empreendimento(
                        nome=nome, construtora_raw="Plano&Plano", construtora_norm="Plano&Plano",
                        preco_min=preco, preco_max=preco, unidades=None,
                        bairro=bairro, cidade="São Paulo",
                        lat=None, lon=None, fonte="planoplano_html", tipo="oferta",
                        mcmv=bool(preco and preco <= 500_000), url=url_emp,
                    )
                    if e.preco_ok():
                        todos.append(e)
                if todos:
                    break
            except Exception as ex:
                log.warning(f"  [Plano&Plano] {url} → {ex}")

        log.info(f"[{self.nome}] {len(todos)} válidos")
        self.resultados = todos
        return todos

# ─────────────────────────────────────────────
# 9. SELENIUM — URLs CORRIGIDAS
# ─────────────────────────────────────────────
class SeleniumScraper(BaseScraper):
    nome = "Selenium"

    URLS_CONFIG = {
        "MRV": {
            "url": "https://www.mrv.com.br/imoveis/sp/sao-paulo",
            "espera": 5,
        },
        "Cury": {
            "url": "https://www.cury.net/imoveis/sp/sao-paulo",
            "espera": 4,
        },
        "Tenda": {
            "url": "https://www.construtora.tenda.com/imoveis",   # URL corrigida
            "espera": 5,
        },
        "Plano&Plano": {
            "url": "https://planoplano.com.br/empreendimentos",
            "espera": 4,
        },
    }

    def __init__(self, headless: bool = True):
        super().__init__()
        self.headless = headless
        self._driver = None

    def _driver_init(self):
        if self._driver:
            return self._driver
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.chrome.service import Service
            try:
                from webdriver_manager.chrome import ChromeDriverManager
                svc = Service(ChromeDriverManager().install())
            except Exception:
                svc = None

            opts = Options()
            if self.headless:
                opts.add_argument("--headless=new")
            opts.add_argument("--no-sandbox")
            opts.add_argument("--disable-dev-shm-usage")
            opts.add_argument("--ignore-certificate-errors")
            opts.add_argument("--window-size=1920,1080")
            opts.add_argument("--disable-blink-features=AutomationControlled")
            opts.add_experimental_option("excludeSwitches", ["enable-automation"])
            opts.add_argument(f"--user-agent={UA}")
            self._driver = (webdriver.Chrome(service=svc, options=opts)
                            if svc else webdriver.Chrome(options=opts))
            self._driver.execute_script(
                "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
            return self._driver
        except Exception as e:
            log.warning(f"[Selenium] Driver init falhou: {e}")
            return None

    def _scrape(self, empresa: str, config: dict) -> List[Empreendimento]:
        driver = self._driver_init()
        if not driver:
            return []
        resultados = []
        try:
            driver.get(config["url"])
            time.sleep(config.get("espera", 4))
            # Scroll para carregar lazy
            for _ in range(6):
                driver.execute_script("window.scrollBy(0,900)")
                time.sleep(1)
            soup = BeautifulSoup(driver.page_source, "lxml")

            # Tenta __NEXT_DATA__ primeiro
            nd = soup.find("script", id="__NEXT_DATA__")
            if nd:
                try:
                    data = json.loads(nd.string)
                    # Busca recursiva por listas de empreendimentos
                    emps = self._busca_lista(data)
                    for item in emps:
                        preco_raw = item.get("preco") or item.get("valor") or item.get("price")
                        preco = extrai_preco(str(preco_raw)) if preco_raw else None
                        e = Empreendimento(
                            nome=str(item.get("nome") or item.get("title") or item.get("titulo") or ""),
                            construtora_raw=empresa, construtora_norm=norm_empresa(empresa),
                            preco_min=preco, preco_max=preco, unidades=None,
                            bairro=str(item.get("bairro") or ""),
                            cidade=str(item.get("cidade") or "São Paulo"),
                            lat=None, lon=None, fonte=f"selenium_{empresa.lower()}_next",
                            tipo="oferta", mcmv=bool(preco and preco <= 500_000),
                        )
                        if e.valido():
                            resultados.append(e)
                    if resultados:
                        return resultados
                except Exception:
                    pass

            cards = soup.find_all(class_=re.compile(
                r"card|empreend|produto|listing|property|imovel", re.I))
            for card in cards:
                nome_el = card.find(["h2", "h3", "h4", "strong"])
                preco_el = card.find(class_=re.compile(r"prec|valor|price", re.I))
                bairro_el = card.find(class_=re.compile(r"bairro|local|end", re.I))
                if not nome_el:
                    continue
                preco = extrai_preco(preco_el.get_text() if preco_el else "")
                e = Empreendimento(
                    nome=nome_el.get_text(strip=True),
                    construtora_raw=empresa, construtora_norm=norm_empresa(empresa),
                    preco_min=preco, preco_max=preco, unidades=None,
                    bairro=bairro_el.get_text(strip=True) if bairro_el else "",
                    cidade="São Paulo",
                    lat=None, lon=None, fonte=f"selenium_{empresa.lower()}",
                    tipo="oferta", mcmv=bool(preco and preco <= 500_000),
                )
                if e.preco_ok():
                    resultados.append(e)
        except Exception as ex:
            log.warning(f"[Selenium] {empresa}: {ex}")
        return resultados

    def _busca_lista(self, obj, depth: int = 0) -> List[dict]:
        """Busca recursiva por lista de dicts com 'nome'/'titulo'."""
        if depth > 8 or not obj:
            return []
        if isinstance(obj, list) and len(obj) > 0:
            if isinstance(obj[0], dict) and any(
                    k in obj[0] for k in ["nome", "titulo", "title", "preco", "valor"]):
                return obj
            for item in obj:
                r = self._busca_lista(item, depth + 1)
                if r:
                    return r
        elif isinstance(obj, dict):
            for v in obj.values():
                r = self._busca_lista(v, depth + 1)
                if r:
                    return r
        return []

    def coletar(self, empresas: List[str] = None) -> List[Empreendimento]:
        todos = []
        alvo = {k: v for k, v in self.URLS_CONFIG.items()
                if not empresas or k in empresas}
        for empresa, config in alvo.items():
            emps = self._scrape(empresa, config)
            log.info(f"  [Selenium] {empresa}: {len(emps)} empreendimentos")
            todos.extend(emps)
        if self._driver:
            self._driver.quit()
            self._driver = None
        self.resultados = todos
        return todos

# ─────────────────────────────────────────────
# AGREGADOR
# ─────────────────────────────────────────────
class MarketShareAnalyzer:
    def __init__(self):
        self.todos: List[Empreendimento] = []

    def adicionar(self, emps: List[Empreendimento], fonte: str = ""):
        self.todos.extend(emps)
        log.info(f"  → +{len(emps)} de [{fonte}] | Total: {len(self.todos)}")

    def deduplicar(self):
        """
        Remove duplicatas por (construtora + nome similar).
        MENOS agressivo que v1 — usa 60 chars (era 40) e similaridade.
        """
        PRIO = {"vivareal": 1, "zapimoveis": 2, "imovelweb": 3,
                "direcional": 4, "mrv": 4, "cury": 4, "tenda": 4, "planoplano": 4,
                "selenium": 5, "google_maps": 6}

        def prio(e: Empreendimento) -> int:
            for k, v in PRIO.items():
                if k in e.fonte:
                    return v
            return 7

        grupos: Dict[str, List[Empreendimento]] = defaultdict(list)
        for e in self.todos:
            nome_norm = re.sub(r"\s+", " ", e.nome.lower().strip())
            nome_norm = re.sub(
                r"^(residencial|apto|apartamento|condomínio|cond\.?\s+)", "", nome_norm)
            chave = f"{e.construtora_norm}|{nome_norm[:60]}"
            grupos[chave].append(e)

        antes = len(self.todos)
        self.todos = [min(g, key=prio) for g in grupos.values()]
        log.info(f"Deduplicação: {antes} → {len(self.todos)} únicos")

    def market_share(self) -> Dict[str, dict]:
        contagem: Dict[str, int] = defaultdict(int)
        for e in self.todos:
            contagem[e.construtora_norm] += 1
        total = sum(contagem.values())
        if total == 0:
            return {}
        resultado = {}
        for empresa in list(EMPRESAS_ALVO.keys()) + ["Outros"]:
            n = contagem.get(empresa, 0)
            resultado[empresa] = {
                "empreendimentos": n,
                "share_pct": round(n / total * 100, 1) if total > 0 else 0,
            }
        resultado["_TOTAL"] = {"empreendimentos": total}
        return resultado

    def to_df(self) -> pd.DataFrame:
        return pd.DataFrame([{
            "nome": e.nome, "construtora": e.construtora_norm,
            "construtora_raw": e.construtora_raw,
            "preco_min": e.preco_min, "preco_max": e.preco_max,
            "preco_medio": e.preco_medio(),
            "bairro": e.bairro, "cidade": e.cidade,
            "lat": e.lat, "lon": e.lon,
            "tipo": e.tipo, "mcmv": e.mcmv,
            "fonte": e.fonte, "url": e.url,
        } for e in self.todos])

# ─────────────────────────────────────────────
# OUTPUT
# ─────────────────────────────────────────────
def imprimir(resultado: Dict[str, dict], df: pd.DataFrame):
    total = resultado.get("_TOTAL", {}).get("empreendimentos", 0)
    print("\n" + "═" * 65)
    print("  MARKET SHARE — CONSTRUTORAS SÃO PAULO CAPITAL")
    print("  Baixo/Médio Padrão | Teto R$800.000 | 2024-2025")
    print("═" * 65)
    print(f"  {'Empresa':<18} {'Empreend.':>10} {'Share (%)':>10}  Barra")
    print("─" * 65)
    for empresa in list(EMPRESAS_ALVO.keys()) + ["Outros"]:
        if empresa not in resultado:
            continue
        d = resultado[empresa]
        n, pct = d["empreendimentos"], d["share_pct"]
        barra = "█" * int(pct / 2)
        print(f"  {empresa:<18} {n:>10} {pct:>9.1f}%  {barra}")
    print("─" * 65)
    print(f"  {'TOTAL':<18} {total:>10} {'100.0':>9}%")
    print("═" * 65)

    if not df.empty:
        print("\n  FONTES DOS DADOS:")
        for fonte, cnt in df["fonte"].value_counts().items():
            print(f"    {fonte:<35}: {cnt}")
        df_p = df.dropna(subset=["preco_medio"])
        if not df_p.empty:
            print("\n  FAIXAS DE PREÇO (empreendimentos com preço conhecido):")
            faixas = [
                ("≤ R$264k  (MCMV F1-F2)", 0,        264_000),
                ("R$264-350k (MCMV F3)",   264_001,   350_000),
                ("R$350-500k (MCMV F4)",   350_001,   500_000),
                ("R$500-800k (Riva/acima)", 500_001,  800_000),
            ]
            for label, lo, hi in faixas:
                cnt = ((df_p["preco_medio"] >= lo) & (df_p["preco_medio"] <= hi)).sum()
                print(f"    {label:<30}: {cnt}")

    print("\n  ⚠  AVISO: Mede empreendimentos OFERTADOS (≠ unidades vendidas).")
    print("  ⚠  Para VGV real: SECOVI-SP · EMBRAESP · RI das empresas.")

def plotar(resultado: Dict[str, dict], total: int):
    empresas = [k for k in resultado
                if k != "_TOTAL" and resultado[k]["empreendimentos"] > 0]
    shares = [resultado[e]["share_pct"] for e in empresas]
    counts = [resultado[e]["empreendimentos"] for e in empresas]

    CORES = {"MRV": "#E63946", "Direcional": "#2196F3", "Cury": "#FF9800",
             "Tenda": "#4CAF50", "Plano&Plano": "#9C27B0", "Outros": "#9E9E9E"}
    cores = [CORES.get(e, "#607D8B") for e in empresas]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 8))
    fig.patch.set_facecolor("#0D1117")
    for ax in (ax1, ax2):
        ax.set_facecolor("#0D1117")

    wedges, _, autotexts = ax1.pie(
        shares, colors=cores, startangle=90,
        autopct=lambda p: f"{p:.1f}%" if p > 2 else "",
        pctdistance=0.75,
        wedgeprops={"edgecolor": "#0D1117", "linewidth": 2},
    )
    for at in autotexts:
        at.set(color="white", fontsize=10, fontweight="bold")
    ax1.legend(
        wedges,
        [f"{e}  ({resultado[e]['empreendimentos']} empreend. · {resultado[e]['share_pct']}%)"
         for e in empresas],
        loc="lower center", bbox_to_anchor=(0.5, -0.22),
        frameon=False, labelcolor="white", fontsize=9,
    )
    ax1.set_title(
        f"Market Share SP Capital | ≤ R$800k | 2024-2025\nBase: {total} empreendimentos",
        color="white", fontsize=11, fontweight="bold", pad=15)

    idx = sorted(range(len(empresas)), key=lambda i: shares[i], reverse=True)
    bars = ax2.barh([empresas[i] for i in idx], [shares[i] for i in idx],
                    color=[cores[i] for i in idx], height=0.6,
                    edgecolor="#0D1117")
    for bar, i in zip(bars, idx):
        ax2.text(shares[i] + 0.3, bar.get_y() + bar.get_height() / 2,
                 f"  {shares[i]:.1f}%  ({counts[i]})",
                 va="center", color="white", fontsize=9, fontweight="bold")
    ax2.set(xlabel="Market Share (%)", xlim=(0, max(shares) * 1.3 if shares else 10))
    ax2.tick_params(colors="white")
    ax2.spines[:].set_color("#333")
    ax2.invert_yaxis()
    ax2.set_title("Ranking de Participação", color="white", fontsize=11,
                  fontweight="bold", pad=15)
    ax2.xaxis.label.set_color("white")

    fig.text(0.5, -0.02,
             "Análise: Lucas Cruz · InFinance Insper · Tese DIRR3 | "
             "Dados: portais imobiliários + sites oficiais | Estimativa via oferta online",
             ha="center", fontsize=7.5, color="#777", style="italic")

    plt.tight_layout(pad=3)
    plt.savefig("market_share_sp_capital.png", dpi=180,
                bbox_inches="tight", facecolor="#0D1117")
    log.info("Gráfico salvo: market_share_sp_capital.png")
    plt.show()

# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────
def parse_args():
    p = argparse.ArgumentParser(description="Market Share Construtoras SP Capital v2")
    p.add_argument("--google-api-key", default="")
    p.add_argument("--headless", default="true")
    p.add_argument("--sem-selenium", action="store_true")
    p.add_argument("--output-csv", default="empreendimentos_sp.csv")
    p.add_argument("--sem-grafico", action="store_true")
    return p.parse_args()

def main():
    args = parse_args()
    headless = args.headless.lower() != "false"
    analyzer = MarketShareAnalyzer()

    print("\n" + "═" * 65)
    print("  MARKET SHARE SP CAPITAL — CONSTRUTORAS BAIXO/MÉDIO PADRÃO")
    print("  v2.0 | Lucas Cruz | InFinance Insper | Análise DIRR3")
    print("═" * 65 + "\n")

    # ── CAMADA 1: Portais imobiliários ──
    log.info("CAMADA 1: Portais imobiliários")
    for ScraperClass in [VivaRealScraper, ZapScraper, ImovelWebScraper]:
        sc = ScraperClass()
        dados = sc.coletar()
        analyzer.adicionar(dados, sc.nome)

    # ── CAMADA 2: Sites oficiais ──
    log.info("CAMADA 2: Sites oficiais das construtoras")
    for ScraperClass in [DirecionalScraper, MRVScraper, CuryScraper,
                          TendaScraper, PlanoPianoScraper]:
        sc = ScraperClass()
        dados = sc.coletar()
        analyzer.adicionar(dados, sc.nome)

    # ── CAMADA 3: Google Maps ──
    if args.google_api_key:
        log.info("CAMADA 3: Google Maps Places API")
        # [Google Maps scraper idêntico ao v1 — omitido por brevidade]
        # Cole o GoogleMapsScraper do v1 aqui se tiver a API key
        pass
    else:
        log.info("CAMADA 3: Google Maps — sem API key, pulado")

    # ── CAMADA 4: Selenium (só para quem ficou zerado) ──
    if not args.sem_selenium:
        contagem: Dict[str, int] = defaultdict(int)
        for e in analyzer.todos:
            contagem[e.construtora_norm] += 1
        carentes = [emp for emp in ["MRV", "Cury", "Tenda", "Plano&Plano"]
                    if contagem.get(emp, 0) < 3]
        if carentes:
            log.info(f"CAMADA 4: Selenium para {carentes}")
            sel = SeleniumScraper(headless=headless)
            dados_sel = sel.coletar(empresas=carentes)
            analyzer.adicionar(dados_sel, "Selenium")
        else:
            log.info("CAMADA 4: Selenium desnecessário (todas as empresas têm dados)")
    else:
        log.info("CAMADA 4: Selenium pulado (--sem-selenium)")

    # ── DEDUPLICAÇÃO E ANÁLISE ──
    analyzer.deduplicar()
    resultado = analyzer.market_share()
    df = analyzer.to_df()

    imprimir(resultado, df)

    if not df.empty:
        df.to_csv(args.output_csv, index=False, encoding="utf-8-sig")
        log.info(f"CSV: {args.output_csv}")

    with open("market_share_resultado.json", "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in resultado.items() if k != "_TOTAL"},
                  f, ensure_ascii=False, indent=2)
    log.info("JSON: market_share_resultado.json")

    if not args.sem_grafico:
        total = resultado.get("_TOTAL", {}).get("empreendimentos", 0)
        plotar(resultado, total)

if __name__ == "__main__":
    main()