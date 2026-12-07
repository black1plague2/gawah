"""Built-in template #1: the production log the product started with (batch, machine, temperature, rejects).

Every factory can use it as it is or copy it into Studio and edit the copy. The limits in its rules are the Oven
Line's; a station that has its own limits (the stations in server/domain/stations.json) gets them through
`for_station`.
"""
import copy

from .template import RegisterTemplate

PRODUCTION_ID = "production"

_PRODUCTION = {
    "id": PRODUCTION_ID,
    "name_en": "Production log",
    "name_hi": "उत्पादन रजिस्टर",
    "version": 1,
    "fields": [
        {"key": "batch_no", "label_en": "Batch number", "label_hi": "बैच नंबर", "type": "number", "integer": True,
         "min": 1, "max": 9999, "spoken_aliases": ["batch", "bach", "baich", "बैच", "बॅच", "बेच"]},
        {"key": "machine", "label_en": "Machine", "label_hi": "मशीन", "type": "choice",
         "choices_from": "station_machines", "spoken_aliases": ["machine", "मशीन"]},
        {"key": "temperature_c", "label_en": "Temperature", "label_hi": "तापमान", "type": "number", "integer": True,
         "unit": "°C", "unit_hi": "डिग्री", "min": 0, "max": 400, "witness": "dial", "tolerance": 5,
         "spoken_aliases": ["temperature", "temp", "tapman", "taapmaan", "तापमान", "टेम्परेचर", "टेंपरेचर"],
         "spoken_units": ["degree", "degrees", "celsius", "centigrade", "digri", "digree", "डिग्री", "सेल्सियस"]},
        {"key": "rejects", "label_en": "Rejects", "label_hi": "रिजेक्ट", "type": "number", "integer": True,
         "min": 0, "max": 1000,
         "spoken_aliases": ["reject", "rejects", "rejected", "rejection", "rijekt", "रिजेक्ट", "रिजेक्टेड", "kharab",
                            "kharaab", "खराब"]},
    ],
    "rules": [
        {"id": "temp_out_of_limit", "field": "temperature_c", "op": "outside", "min": 170, "max": 190,
         "action": "flag", "message_en": "Temperature is outside the limit", "message_hi": "तापमान सीमा से बाहर है"},
        {"id": "rejects_over_limit", "field": "rejects", "op": "above", "max": 5,
         "action": "flag", "message_en": "Rejects are over the limit", "message_hi": "रिजेक्ट सीमा से ज़्यादा हैं"},
    ],
}

PRODUCTION = RegisterTemplate.model_validate(_PRODUCTION)
BUILTIN = {PRODUCTION_ID: PRODUCTION}


def for_station(template: RegisterTemplate, station: dict | None) -> RegisterTemplate:
    """The production template with the station's own limits, when the station has them."""
    limits = (station or {}).get("limits")
    if template.id != PRODUCTION_ID or not limits:
        return template
    data = copy.deepcopy(template.model_dump(mode="json"))
    for rule in data["rules"]:
        if rule["id"] == "temp_out_of_limit" and "temperature_c" in limits:
            rule["min"], rule["max"] = limits["temperature_c"]["min"], limits["temperature_c"]["max"]
        if rule["id"] == "rejects_over_limit" and "rejects" in limits:
            rule["max"] = limits["rejects"]["max"]
    return RegisterTemplate.model_validate(data)
