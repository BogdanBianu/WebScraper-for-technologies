import json
from pathlib import Path

def technologiesRules(path: str) -> dict:
    rules = {}
    for jsonFile in Path(path).glob("*.json"):
        try:
            with open(jsonFile, mode='r', encoding='utf-8') as openFile:
                content = json.load(openFile)
                rules.update(content)
        except Exception as e:
            print(f"Exception ocurred loading {jsonFile}: {e}")
    return rules
