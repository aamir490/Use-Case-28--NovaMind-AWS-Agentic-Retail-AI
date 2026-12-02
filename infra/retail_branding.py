import json
from pathlib import Path

def apply_retail_branding(resource):
    data = json.loads(Path(__file__).with_name("retail_branding.json").read_text(encoding="utf-8"))
    resource.add_property_override("Settings", data["Settings"])
    resource.add_property_override("Assets", data["Assets"])
