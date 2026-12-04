Six synthetic 600 × 600 PNG gauges cover 0–300 °C. Ground truth is in
`manifest.json`: readable needles at 0, 165 and 300 °C; a 165 °C gauge blurred
with a 30-pixel Gaussian radius; a gauge without a needle; and a 210 °C gauge
rotated 37 degrees. The blur and missing-needle cases have null readings.

Regenerate with `python tests/fixtures/dials/generate.py` after installing
Pillow (generated with Pillow 13.0.0). The evaluator does not require Pillow.
Blur/no-needle expectations are human fixture labels, not model observations.
These images are synthetic checks, not evidence of accuracy on factory photos.
