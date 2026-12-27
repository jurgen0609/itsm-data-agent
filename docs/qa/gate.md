# Gate QA: GO

Modo local, nivel completo, commit 324ab02, con cambios sin commit, 2026-12-27 13:41 UTC.

| Capa | Estado | Detalle | Segundos |
|---|---|---|---:|
| estilo | OK | ruff check, ruff format y sqlfluff sin hallazgos; linter de código en verde en 99 archivos | 60 |
| unitarias | OK | 176 passed in 5.16s | 6 |
| cifra_control | OK | 5 passed in 0.20s | 1 |
| semantica | OK | 75 passed in 19.87s | 21 |
| regresion | OK | 3 corridas grabadas reproducidas sin diferencias y en el umbral | 10 |
| seguridad | OK | gitleaks sin hallazgos en la historia; lista negra sin coincidencias | 1 |
| evaluacion | OK | 3 corridas en el umbral con claude-haiku-5-5 en low; la última, 2026-12-25, 0.0319 USD | 0 |
| documentacion | OK | 8 ADR con sus 4 secciones y en el índice, enlaces relativos resueltos, sin punto medio ni raya larga; README, galería y diccionario iguales a lo que generan la última corrida, su grabación y el catálogo | 0 |
