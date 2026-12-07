# Benchmark 97 — synthetic (8 processos em paralelo)

Imagens: 300 · Hardware: Intel64 Family 6 Model 151 Stepping 2, GenuineIntel, 20 núcleos lógicos, 31.7 GB RAM
Tempo médio: 40.43 s · p95: 172.41 s

| Grupo | correct_high | correct_medium | wrong_high | wrong_medium | not_found | ambiguous | correct_none | acerto % |
|---|---|---|---|---|---|---|---|---|
| total | 269 | 0 | 10 | 0 | 11 | 0 | 10 | 93.0 |
| dificil | 58 | 0 | 4 | 0 | 10 | 0 | 7 | 82.3 |
| facil | 99 | 0 | 0 | 0 | 0 | 0 | 1 | 100.0 |
| medio | 112 | 0 | 6 | 0 | 1 | 0 | 2 | 94.2 |

## Leituras erradas

- 0009.jpg: esperado `9218597148673` → wrong_high
- 0033.jpg: esperado `(nenhum)` → wrong_high
- 0044.jpg: esperado `4931213486946` → wrong_high
- 0082.jpg: esperado `7895484871306` → wrong_high
- 0152.jpg: esperado `(nenhum)` → wrong_high
- 0188.jpg: esperado `935650607999` → wrong_high
- 0196.jpg: esperado `7897353772868` → wrong_high
- 0202.jpg: esperado `7898162770434` → wrong_high
- 0229.jpg: esperado `7890856761551` → wrong_high
- 0254.jpg: esperado `7892771304868` → wrong_high
