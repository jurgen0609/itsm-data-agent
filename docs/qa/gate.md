# Gate QA: GO

Modo local, nivel completo, commit bcf3f16, con cambios sin commit, 2026-12-10 17:53 UTC.

| Capa | Estado | Detalle | Segundos |
|---|---|---|---:|
| estilo | OK | ruff check, ruff format y sqlfluff sin hallazgos; verificar.py en verde en 93 archivos | 116 |
| unitarias | OK | 155 passed in 8.70s | 10 |
| cifra_control | OK | 5 passed in 0.37s | 1 |
| semantica | OK | 72 passed in 31.35s | 33 |
| regresion | OK | 3 corridas grabadas reproducidas sin diferencias y en el umbral | 19 |
| seguridad | OK | gitleaks sin hallazgos en la historia; lista negra sin coincidencias | 1 |
| evaluacion | OK | 3 corridas en el umbral con claude-haiku-5-5 en low; la última, 2026-12-10, 0.0345 USD | 0 |
| documentacion | OK | 7 ADR con sus 4 secciones y en el índice, enlaces relativos resueltos, sin punto medio ni raya larga | 0 |
