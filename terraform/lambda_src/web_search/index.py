"""
Web Search Lambda (Agent B アクショングループ)

優先順位:
1. Tavily API (環境変数 TAVILY_API_KEY が設定されていればこれを使用)
2. SerpAPI (SERPAPI_API_KEY が設定されていれば使用)
3. Google Custom Search (GOOGLE_API_KEY と GOOGLE_CSE_ID が設定されていれば使用)
4. DuckDuckGo HTML / Lite / Bing スクレイピング (キー不要だが Lambda の egress IP では
   anti-bot により高確率で失敗する)

社内 KB / RAG 系の検索ロジックには一切影響しない (Agent B のアクションのみで使用)。
"""
import html
import json
import logging
import os
import re
import urllib.parse
import urllib.request
import urllib.error

logger = logging.getLogger()
logger.setLevel(logging.INFO)

DDG_HTML_URL = "https://html.duckduckgo.com/html/"
DDG_LITE_URL = "https://lite.duckduckgo.com/lite/"
BING_SEARCH_URL = "https://www.bing.com/search"
TAVILY_URL = "https://api.tavily.com/search"
SERPAPI_URL = "https://serpapi.com/search.json"
GOOGLE_CSE_URL = "https://www.googleapis.com/customsearch/v1"
# SearXNG 公開インスタンス (API キー不要のメタ検索)。先頭から順に試し、
# 1 つでも成功したら結果を返す。SEARXNG_INSTANCES 環境変数でカンマ区切り上書き可。
_DEFAULT_SEARXNG_INSTANCES = [
    "https://searx.be",
    "https://search.brave4u.com",
    "https://priv.au",
    "https://searx.tiekoetter.com",
    "https://search.disroot.org",
]
SEARXNG_INSTANCES = [
    u.strip().rstrip("/")
    for u in os.environ.get("SEARXNG_INSTANCES", ",".join(_DEFAULT_SEARXNG_INSTANCES)).split(",")
    if u.strip()
]
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
)
TIMEOUT = int(os.environ.get("WEB_SEARCH_TIMEOUT", "15"))

TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY", "").strip()
SERPAPI_API_KEY = os.environ.get("SERPAPI_API_KEY", "").strip()
GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY", "").strip()
GOOGLE_CSE_ID = os.environ.get("GOOGLE_CSE_ID", "").strip()


def lambda_handler(event, context):
    logger.info(f"Web search event: {json.dumps(event)[:500]}")

    action_group = event.get("actionGroup", "")
    api_path = event.get("apiPath", "")
    http_method = event.get("httpMethod", "POST")
    request_body = event.get("requestBody", {})

    query = ""
    max_results = 5
    if request_body:
        properties = (
            request_body.get("content", {})
            .get("application/json", {})
            .get("properties", [])
        )
        for prop in properties:
            name = prop.get("name", "")
            value = prop.get("value", "")
            if name == "query":
                query = str(value).strip()
            elif name == "max_results":
                try:
                    max_results = min(int(value), 10)
                except (ValueError, TypeError):
                    max_results = 5

    if not query:
        return _agent_response(action_group, api_path, http_method, 400, {
            "error": "検索クエリが指定されていません"
        })

    logger.info(f"Web search query: {query}, max_results={max_results}")

    results = []
    backend = "none"
    if TAVILY_API_KEY:
        results = _search_tavily(query, max_results)
        backend = "tavily"
    if not results and SERPAPI_API_KEY:
        results = _search_serpapi(query, max_results)
        backend = "serpapi"
    if not results and GOOGLE_API_KEY and GOOGLE_CSE_ID:
        results = _search_google_cse(query, max_results)
        backend = "google_cse"
    if not results:
        # API キーが無い (or API 失敗) 場合は SearXNG 公開インスタンスで検索
        results = _search_searxng(query, max_results)
        if results:
            backend = "searxng"
    if not results:
        results = _search_duckduckgo(query, max_results)
        if results:
            backend = "ddg_html"
    if not results:
        logger.warning("DDG html endpoint returned 0 results, falling back to lite")
        results = _search_duckduckgo_lite(query, max_results)
        if results:
            backend = "ddg_lite"
    if not results:
        logger.warning("DDG lite returned 0 results, falling back to Bing")
        results = _search_bing(query, max_results)
        if results:
            backend = "bing"
    if not results:
        logger.error("All search backends returned 0 results")
        results = [{
            "title": "検索結果なし",
            "url": "",
            "content": "Web 検索サービスから結果を取得できませんでした。少し時間をおいて再度お試しください。",
        }]
    else:
        logger.info(f"Web search returned {len(results)} results from backend={backend}")

    return _agent_response(action_group, api_path, http_method, 200, {"results": results})


# --- Tavily / SerpAPI / Google CSE (API key based) ----------------------------

def _search_tavily(query, max_results):
    payload = json.dumps({
        "api_key": TAVILY_API_KEY,
        "query": query,
        "max_results": int(max_results),
        "search_depth": "basic",
        "include_answer": False,
        "include_raw_content": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        TAVILY_URL,
        data=payload,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")[:300] if hasattr(e, "read") else ""
        logger.error(f"Tavily HTTP error: {e.code} {e.reason} body={body}")
        return []
    except Exception as e:
        logger.error(f"Tavily error: {e}")
        return []

    items = data.get("results", []) if isinstance(data, dict) else []
    results = []
    for it in items[:max_results]:
        url = (it.get("url") or "").strip()
        title = (it.get("title") or "").strip()
        content = (it.get("content") or "").strip()
        if not url or not title:
            continue
        results.append({
            "title": title[:200],
            "url": url,
            "content": content[:1000],
        })
    logger.info(f"Tavily returned {len(results)} results")
    return results


def _search_serpapi(query, max_results):
    qs = urllib.parse.urlencode({
        "engine": "google",
        "q": query,
        "hl": "ja",
        "gl": "jp",
        "num": int(max_results),
        "api_key": SERPAPI_API_KEY,
    })
    try:
        with urllib.request.urlopen(f"{SERPAPI_URL}?{qs}", timeout=TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception as e:
        logger.error(f"SerpAPI error: {e}")
        return []
    items = data.get("organic_results", []) if isinstance(data, dict) else []
    results = []
    for it in items[:max_results]:
        url = (it.get("link") or "").strip()
        title = (it.get("title") or "").strip()
        content = (it.get("snippet") or "").strip()
        if not url or not title:
            continue
        results.append({"title": title[:200], "url": url, "content": content[:1000]})
    logger.info(f"SerpAPI returned {len(results)} results")
    return results


def _search_google_cse(query, max_results):
    qs = urllib.parse.urlencode({
        "key": GOOGLE_API_KEY,
        "cx": GOOGLE_CSE_ID,
        "q": query,
        "num": min(int(max_results), 10),
        "hl": "ja",
        "gl": "jp",
    })
    try:
        with urllib.request.urlopen(f"{GOOGLE_CSE_URL}?{qs}", timeout=TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception as e:
        logger.error(f"Google CSE error: {e}")
        return []
    items = data.get("items", []) if isinstance(data, dict) else []
    results = []
    for it in items[:max_results]:
        url = (it.get("link") or "").strip()
        title = (it.get("title") or "").strip()
        content = (it.get("snippet") or "").strip()
        if not url or not title:
            continue
        results.append({"title": title[:200], "url": url, "content": content[:1000]})
    logger.info(f"Google CSE returned {len(results)} results")
    return results


# --- SearXNG public instances (API キー不要) ----------------------------------

def _search_searxng(query, max_results):
    """SearXNG 公開インスタンスを順番に試して JSON 結果を取得する。"""
    if not SEARXNG_INSTANCES:
        return []
    qs = urllib.parse.urlencode({
        "q": query,
        "format": "json",
        "language": "ja",
        "safesearch": "0",
    })
    last_err = None
    for base in SEARXNG_INSTANCES:
        url = f"{base}/search?{qs}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
                "Accept-Language": "ja,en;q=0.7",
            },
            method="GET",
        )
        try:
            # SearXNG は外部検索を集約するため少し長めに
            with urllib.request.urlopen(req, timeout=min(TIMEOUT, 10)) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
                status = resp.status
        except urllib.error.HTTPError as e:
            last_err = f"{base} HTTP {e.code}"
            logger.warning(f"SearXNG {base}: HTTP {e.code} {e.reason}")
            continue
        except Exception as e:
            last_err = f"{base} {e}"
            logger.warning(f"SearXNG {base}: {e}")
            continue

        try:
            data = json.loads(raw)
        except Exception as e:
            logger.warning(f"SearXNG {base}: invalid JSON ({e}) status={status} len={len(raw)}")
            continue

        items = data.get("results", []) if isinstance(data, dict) else []
        results = []
        for it in items[:max_results]:
            href = (it.get("url") or "").strip()
            title = (it.get("title") or "").strip()
            content = (it.get("content") or it.get("snippet") or "").strip()
            if not href or not title:
                continue
            results.append({
                "title": title[:200],
                "url": href,
                "content": content[:1000],
            })
        if results:
            logger.info(f"SearXNG {base} returned {len(results)} results")
            return results
        logger.warning(f"SearXNG {base}: parsed 0 results from {len(items)} items (status={status})")
    if last_err:
        logger.error(f"SearXNG all instances failed: last_err={last_err}")
    return []


# --- DuckDuckGo HTML scraping --------------------------------------------------

_RESULT_BLOCK_RE = re.compile(
    r'<a[^>]*class="result__a"[^>]*href="(?P<href>[^"]+)"[^>]*>(?P<title>.*?)</a>'
    r'(?:.*?<a[^>]*class="result__snippet"[^>]*>(?P<snippet>.*?)</a>)?',
    re.DOTALL,
)
_TAG_RE = re.compile(r"<[^>]+>")


def _search_duckduckgo(query, max_results):
    data = urllib.parse.urlencode({"q": query, "kl": "jp-jp"}).encode("utf-8")
    req = urllib.request.Request(
        DDG_HTML_URL,
        data=data,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "ja,en;q=0.7",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = resp.read().decode("utf-8", errors="ignore")
            logger.info(f"DDG html response: status={resp.status}, body_len={len(body)}")
    except urllib.error.HTTPError as e:
        logger.error(f"DDG HTTP error: {e.code} {e.reason}")
        return []
    except urllib.error.URLError as e:
        logger.error(f"DDG URL error: {e.reason}")
        return []
    except Exception as e:
        logger.error(f"DDG unexpected error: {e}", exc_info=True)
        return []

    results = []
    for m in _RESULT_BLOCK_RE.finditer(body):
        if len(results) >= max_results:
            break
        url = _normalize_ddg_url(m.group("href") or "")
        title = _strip_tags(m.group("title") or "")
        snippet = _strip_tags(m.group("snippet") or "")
        if not url or not title:
            continue
        results.append({
            "title": title[:200],
            "url": url,
            "content": snippet[:1000],
        })
    logger.info(f"DDG html parsed {len(results)} results from {len(body)} bytes")
    return results


# --- DuckDuckGo lite fallback --------------------------------------------------

_LITE_RESULT_RE = re.compile(
    r'<a[^>]*class="result-link"[^>]*href="(?P<href>[^"]+)"[^>]*>(?P<title>.*?)</a>'
    r'(?:.*?<td[^>]*class="result-snippet"[^>]*>(?P<snippet>.*?)</td>)?',
    re.DOTALL,
)


def _search_duckduckgo_lite(query, max_results):
    data = urllib.parse.urlencode({"q": query, "kl": "jp-jp"}).encode("utf-8")
    req = urllib.request.Request(
        DDG_LITE_URL,
        data=data,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "ja,en;q=0.7",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = resp.read().decode("utf-8", errors="ignore")
            logger.info(f"DDG lite response: status={resp.status}, body_len={len(body)}")
    except Exception as e:
        logger.error(f"DDG lite error: {e}")
        return []

    results = []
    # lite endpoint: rows of <a class="result-link"> ... <td class="result-snippet">
    for m in _LITE_RESULT_RE.finditer(body):
        if len(results) >= max_results:
            break
        url = _normalize_ddg_url(m.group("href") or "")
        title = _strip_tags(m.group("title") or "")
        snippet = _strip_tags(m.group("snippet") or "")
        if not url or not title:
            continue
        results.append({
            "title": title[:200],
            "url": url,
            "content": snippet[:1000],
        })
    # Fallback: simpler anchor extraction if no class match
    if not results:
        anchors = re.findall(r'<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>', body)
        for href, title in anchors:
            if "duckduckgo.com" in href:
                continue
            t = _strip_tags(title)
            if not t:
                continue
            results.append({"title": t[:200], "url": href, "content": ""})
            if len(results) >= max_results:
                break
    logger.info(f"DDG lite parsed {len(results)} results from {len(body)} bytes")
    return results


def _normalize_ddg_url(href: str) -> str:
    """DuckDuckGo のリダイレクト URL (//duckduckgo.com/l/?uddg=…) を実 URL に変換"""
    if not href:
        return ""
    if href.startswith("//"):
        href = "https:" + href
    if "duckduckgo.com/l/" in href:
        try:
            qs = urllib.parse.urlparse(href).query
            params = urllib.parse.parse_qs(qs)
            if "uddg" in params:
                return urllib.parse.unquote(params["uddg"][0])
        except Exception:
            pass
    return href


def _strip_tags(s: str) -> str:
    return html.unescape(_TAG_RE.sub("", s)).strip()


# --- Bing fallback -------------------------------------------------------------

_BING_RESULT_RE = re.compile(
    r'<li[^>]*class="[^"]*b_algo[^"]*"[^>]*>'
    r'.*?<h2[^>]*>\s*<a[^>]+href="(?P<href>[^"]+)"[^>]*>(?P<title>.*?)</a>\s*</h2>'
    r'(?:.*?<p[^>]*>(?P<snippet>.*?)</p>)?',
    re.DOTALL,
)


def _search_bing(query, max_results):
    qs = urllib.parse.urlencode({"q": query, "setlang": "ja", "cc": "JP"})
    url = f"{BING_SEARCH_URL}?{qs}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "ja,en;q=0.7",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = resp.read().decode("utf-8", errors="ignore")
            logger.info(f"Bing response: status={resp.status}, body_len={len(body)}")
    except Exception as e:
        logger.error(f"Bing error: {e}")
        return []

    results = []
    for m in _BING_RESULT_RE.finditer(body):
        if len(results) >= max_results:
            break
        href = m.group("href") or ""
        title = _strip_tags(m.group("title") or "")
        snippet = _strip_tags(m.group("snippet") or "")
        if not href or not title:
            continue
        if not href.startswith("http"):
            continue
        results.append({
            "title": title[:200],
            "url": href,
            "content": snippet[:1000],
        })
    logger.info(f"Bing parsed {len(results)} results from {len(body)} bytes")
    return results


def _agent_response(action_group, api_path, http_method, status_code, body):
    return {
        "messageVersion": "1.0",
        "response": {
            "actionGroup": action_group,
            "apiPath": api_path,
            "httpMethod": http_method,
            "httpStatusCode": status_code,
            "responseBody": {
                "application/json": {
                    "body": json.dumps(body, ensure_ascii=False),
                }
            },
        }
    }
