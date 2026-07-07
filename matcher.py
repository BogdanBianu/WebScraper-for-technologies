import re
from functools import lru_cache

def as_list(x):
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def parse_pattern(raw):
    if not raw or not isinstance(raw, str):
        return "", {}
    parts = raw.split('\\;')
    return parts[0], {k: v for k, _, v in (p.partition(':') for p in parts[1:])}

@lru_cache(maxsize=None)
def compiled_regex(regex: str):
    return re.compile(regex, re.I)


def match_dict_signal(patterns: dict, signal: dict):
    found = []
    for key, raw_pattern in patterns.items():
        actual_value = next((v for k, v in signal.items() if k.lower() == key.lower()), None)
        if actual_value is None:
            continue

        for single_pattern in as_list(raw_pattern):
            regex, meta = parse_pattern(single_pattern)
            if regex == "":
                found.append({"key": key, "value": actual_value})
            else:
                m = compiled_regex(regex).search(str(actual_value))
                if m:
                    found.append({"key": key, "value": actual_value, "match": m.group(0), "version_meta": meta})
    return found


def match_list_signal(patterns, signal_list: list):
    found = []
    for raw_pattern in as_list(patterns):
        regex, meta = parse_pattern(raw_pattern)
        if regex == "":
            continue
        for value in signal_list:
            if not value:
                continue
            m = compiled_regex(regex).search(value)
            if m:
                found.append({"pattern": regex, "match": m.group(0), "source_value": value})
    return found


def match_dns_signal(patterns: dict, signal: dict):
    found = []
    for record_type, raw_pattern in patterns.items():
        actual_values = signal.get(record_type.upper(), [])
        if not actual_values:
            continue
        for single_pattern in as_list(raw_pattern):
            regex, meta = parse_pattern(single_pattern)
            if regex == "":
                found.append({"record_type": record_type, "values": actual_values})
                continue
            for value in actual_values:
                m = compiled_regex(regex).search(value)
                if m:
                    found.append({"record_type": record_type, "value": value, "match": m.group(0)})
    return found


def match_js_signal(patterns: dict, signal: dict):
    found = []
    for key, raw_pattern in patterns.items():
        if key not in signal:
            continue
        actual_value = signal[key]
        for single_pattern in as_list(raw_pattern):
            regex, meta = parse_pattern(single_pattern)
            if regex == "" or actual_value is True:
                found.append({"key": key, "value": actual_value})
            else:
                m = compiled_regex(regex).search(str(actual_value))
                if m:
                    found.append({"key": key, "value": actual_value, "match": m.group(0)})
    return found


HTML_SEARCH_LIMIT = 50_000
MAX_INLINE_SCRIPTS = 15


def match_technologies(rules: dict, page: dict):
    results = {}
    html_sample = page.get("html", "")[:HTML_SEARCH_LIMIT]

    for tech_name, tech_rules in rules.items():
        evidence = []

        if "headers" in tech_rules:
            evidence += match_dict_signal(tech_rules["headers"], page.get("headers", {}))
        if "cookies" in tech_rules:
            evidence += match_dict_signal(tech_rules["cookies"], page.get("cookies", {}))
        if "meta" in tech_rules:
            evidence += match_dict_signal(tech_rules["meta"], page.get("meta", {}))
        if "html" in tech_rules:
            evidence += match_list_signal(tech_rules["html"], [html_sample])          # FIX: string in lista, nu iterat caracter cu caracter
        if "scriptSrc" in tech_rules:
            evidence += match_list_signal(tech_rules["scriptSrc"], page.get("scriptSrc", []))
        if "scripts" in tech_rules:
            evidence += match_list_signal(tech_rules["scripts"], page.get("scripts", [])[:MAX_INLINE_SCRIPTS])
        if "dns" in tech_rules:
            evidence += match_dns_signal(tech_rules["dns"], page.get("dns", {}))
        if "js" in tech_rules:
            evidence += match_js_signal(tech_rules["js"], page.get("js", {}))

        if evidence:
            results[tech_name] = evidence

    return results


def resolve_implications(results: dict, rules: dict):
    to_add = {}
    for tech_name in list(results.keys()):
        implies = rules.get(tech_name, {}).get("implies")
        for implied in as_list(implies):
            implied_name = implied.split('\\;')[0]
            if implied_name not in results and implied_name not in to_add:
                to_add[implied_name] = [{"reason": f"implied by {tech_name}"}]

    results.update(to_add)

    for tech_name in list(results.keys()):
        excludes = rules.get(tech_name, {}).get("excludes")
        for excluded in as_list(excludes):
            excluded_name = excluded.split('\\;')[0]
            results.pop(excluded_name, None)

    return results


def clean_evidence(resolved: dict, max_length: int = 100):
    for tech_name, evidences in resolved.items():
        for ev in evidences:
            if "match" in ev and isinstance(ev["match"], str) and len(ev["match"]) > max_length:
                ev["match"] = ev["match"][:max_length] + "..."
            if "source_value" in ev and isinstance(ev["source_value"], str) and len(ev["source_value"]) > max_length:
                ev["source_value"] = ev["source_value"][:max_length] + "..."
            if "value" in ev and isinstance(ev["value"], str) and len(ev["value"]) > max_length:
                ev["value"] = ev["value"][:max_length] + "..."
    return resolved

def init_worker(rules_data):
    global _worker_rules
    _worker_rules = rules_data


def process_page_worker(page):
    raw_matches = match_technologies(_worker_rules, page)
    resolved = resolve_implications(raw_matches, _worker_rules)
    return clean_evidence(resolved)