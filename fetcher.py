import asyncio
import httpx
import dns.resolver
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

limit = asyncio.Semaphore(20)
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
dns_resolver = dns.resolver.Resolver()
dns_resolver.timeout = 2
dns_resolver.lifetime = 2
_worker_rules = None

def extract_meta_and_scripts(html: str):
    soup = BeautifulSoup(html, "html.parser")
    meta = {}

    for tag in soup.find_all("meta"):
        key = tag.get("name") or tag.get("property") or tag.get("http-equiv")
        if key:
            # Cast la str() pentru siguranță
            meta[str(key).lower()] = str(tag.get("content", ""))

    scripts = [str(tag.get("src")) for tag in soup.find_all("script") if tag.get("src")]
    
    # Aici este fix-ul principal: str(tag.string)
    inline_scripts = [str(tag.string) for tag in soup.find_all("script") if not tag.get("src") and tag.string]

    return meta, scripts, inline_scripts

async def get_dns_records(domain: str):
    async def lookup(rtype):
        try:
            answer = await asyncio.to_thread(dns_resolver.resolve, domain, rtype)
            return rtype, [str(r) for r in answer]
        except Exception:
            return rtype, []

    # cele 4 tipuri de record rulează în paralel, nu secvențial
    results = await asyncio.gather(*[lookup(rt) for rt in ["CNAME", "MX", "TXT", "NS"]])
    return dict(results)

async def getRequest(client: httpx.AsyncClient, url: str):
    full_url = "https://" + url

    async with limit:
        try:
            response = await client.get(full_url, timeout=10, follow_redirects=True)
            print(f"{full_url} has status code : {response.status_code}")

            meta, scripts, inline_scripts = extract_meta_and_scripts(response.text)
            dns_records = await get_dns_records(url)

            return {
                "url": full_url,
                "domain": url,
                "status_code": response.status_code,
                "html": response.text[:50000],
                "headers": dict(response.headers),
                "cookies": dict(response.cookies),
                "meta": meta,
                "scriptSrc": scripts,
                "scripts": inline_scripts,
                "dns": dns_records
            }
        except Exception as e:
            print(f"Exception ocurred for {full_url}: {e}")
            return None

async def runParallel(urls: list):
    request_headers = {"User-Agent": USER_AGENT}

    async with httpx.AsyncClient(headers=request_headers, follow_redirects=True) as async_client:
        tasks = [getRequest(async_client, url) for url in urls]
        raw_results = await asyncio.gather(*tasks)

    valid_results = [result for result in raw_results if result is not None]
    return valid_results

async def get_rendered_signals(browser, url: str, js_keys: list, sem: asyncio.Semaphore):
    async with sem:
        page = await browser.new_page(user_agent=USER_AGENT)
        try:
            await page.goto(url, wait_until="networkidle", timeout=15000)
            html = await page.content()

            js_globals = await page.evaluate("""(keys) => {
                const result = {};
                for (const key of keys) {
                    try {
                        const parts = key.split('.');
                        let obj = window;
                        let exists = true;
                        for (const part of parts) {
                            if (obj == null || !(part in obj)) { exists = false; break; }
                            obj = obj[part];
                        }
                        if (exists) {
                            result[key] = (typeof obj === 'string' || typeof obj === 'number')
                                ? String(obj) : true;
                        }
                    } catch (e) {}
                }
                return result;
            }""", js_keys)

            meta, scripts, inline_scripts = extract_meta_and_scripts(html)
            return url, {
                "html": html,
                "meta": meta,
                "scriptSrc": scripts,
                "scripts": inline_scripts,
                "js": js_globals
            }
        except Exception as e:
            print(f"Playwright failed for {url}: {e}")
            return url, None
        finally:
            await page.close()

async def run_playwright_batch(domain_urls: list, js_keys: list, concurrency: int = 5):
    results = {}
    sem = asyncio.Semaphore(concurrency)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        tasks = [get_rendered_signals(browser, url, js_keys, sem) for url in domain_urls]
        pairs = await asyncio.gather(*tasks)
        await browser.close()

    for url, signals in pairs:
        if signals is not None:
            results[url] = signals
    return results