Place manual dial photos here (JPEG, PNG or WebP). Add an optional same-stem JSON
file with `reading` (degrees Celsius or null) and `legible` (boolean) for scoring.
Photos without ground truth are printed and excluded from accuracy.

Run `.venv\Scripts\python tools\witness_eval.py --dry-run` to list cases offline.
Omit `--dry-run` only for an intentional paid Vertex AI evaluation with ADC.
Synthetic fixture scores are a settings check, not real-floor accuracy evidence.
