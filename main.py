import asyncio
import time
import json
import csv
import pandas as pd
from concurrent.futures import ProcessPoolExecutor, TimeoutError as FutureTimeoutError

import rules
import fetcher
import matcher

if __name__ == "__main__":
    df = pd.read_parquet('part-00000-66e0628d-2c7f-425a-8f5b-738bcd6bf198-c000.snappy.parquet')
    urls = df['root_domain'].tolist()

    rules = rules.technologiesRules("./technologies")
    JS_GLOBALS_TO_CHECK = list({
    key
    for tech_rules in rules.values()
    if "js" in tech_rules
    for key in tech_rules["js"].keys()
    })

    t0 = time.perf_counter()
    scraped_pages = asyncio.run(fetcher.runParallel(urls))
    t1 = time.perf_counter()
    print(f"\nScraping (httpx + DNS): {t1 - t0:.1f}s -- {len(scraped_pages)}/{len(urls)} domenii\n")

    pages_by_url = {p["url"]: p for p in scraped_pages}
    final_output = {}
    LOW_RESULT_THRESHOLD = 4

    with ProcessPoolExecutor(max_workers=4, initializer=matcher.init_worker, initargs=(rules,)) as executor:
        futures = {executor.submit(matcher.process_page_worker, page): page["url"] for page in scraped_pages}
        for future in futures:
            url = futures[future]
            try:
                final_output[url] = future.result(timeout=10)
            except FutureTimeoutError:
                print(f"SKIPPED (stuck): {url}")
                final_output[url] = {}
            except Exception as e:
                print(f"Exception in worker for {url}: {e}")
                final_output[url] = {}

    t2 = time.perf_counter()
    print(f"Matching (pass 1, httpx): {t2 - t1:.1f}s")

    weak_domains = [url for url, techs in final_output.items() if len(techs) < LOW_RESULT_THRESHOLD]
    print(f"\n{len(weak_domains)} have less than {LOW_RESULT_THRESHOLD} technologies -> try Playwright\n")

    if weak_domains:
        rendered_map = asyncio.run(fetcher.run_playwright_batch(weak_domains, JS_GLOBALS_TO_CHECK, concurrency=5))

        for url, rendered_signals in rendered_map.items():
            base_page = pages_by_url.get(url, {"url": url})
            enriched_page = {**base_page, **rendered_signals}
            raw_matches = matcher.match_technologies(rules, enriched_page)
            resolved = matcher.resolve_implications(raw_matches, rules)
            resolved = matcher.clean_evidence(resolved)
            if len(resolved) > len(final_output.get(url, {})):
                final_output[url] = resolved
            print(f"Playwright -> {url}: {len(resolved)} technologies")

    t3 = time.perf_counter()
    print(f"Playwright fallback: {t3 - t2:.1f}s")
    print(f"\nTOTAL: {t3 - t0:.1f}s\n")

    unique_technologies = set()
    for url, technologies in final_output.items():
        unique_technologies.update(technologies.keys())

    sorted_unique_technologies = sorted(unique_technologies)

    print("--- FINAL RESULTS ---")
    print(f"Total number of unique technologies found: {len(unique_technologies)}\n")
    print("Unique list of technologies found:")
    print(", ".join(sorted_unique_technologies))

    with open("results.json", "w") as f:
        json.dump(final_output, f, indent=2)

    with open("results.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["url", "technology", "evidence_sample"])
        for url, technologies in final_output.items():
            if not technologies:
                writer.writerow([url, "", ""])
            else:
                for tech, evidence in technologies.items():
                    sample = json.dumps(evidence[0]) if evidence else ""
                    writer.writerow([url, tech, sample])

    print("\nDone. Wrote results.json and results.csv") 