# Informe de liquidez

Implementación del alcance solicitado en demos/01-powerbi-snowflake. Fuente de solo lectura, ejecución fija y objetivo ilustrativo. Se conservan nombres técnicos por contrato. Las pestañas nativas proporcionan navegación.

## Canonical design contract

```yaml
{
  "Design Brief": {
    "generated_by": "powerbi-report-cli",
    "contract_version": 1,
    "mode": "greenfield",
    "design_identity": {
      "tone": "ALTIA: blanco, azul #184BFF, texto oscuro, Segoe UI; lectura proyectada",
      "signature": "Curva diaria dominante y trazabilidad visible"
    },
    "archetype": "Analytical",
    "navigation_model": "none",
    "color_map": [
      {
        "measure": "Forecast[Cobertura puntual]",
        "color": "#184BFF"
      },
      {
        "measure": "Forecast[Objetivo]",
        "color": "#A65E00"
      }
    ],
    "pages": [
      {
        "name": "Cobertura de liquidez",
        "role": "landing",
        "archetype": "Analytical",
        "layout_contract": {
          "canvas": {
            "width": 1920,
            "height": 1080,
            "margin": 48,
            "gutter": 24,
            "snap": 8
          },
          "grid": {
            "columns": 12,
            "rows": 12,
            "regions": {
              "header": [
                1,
                1,
                10,
                3
              ],
              "filters": [
                10,
                1,
                13,
                3
              ],
              "kpis": [
                1,
                3,
                13,
                5
              ],
              "hero": [
                1,
                5,
                13,
                12
              ],
              "footer": [
                1,
                12,
                13,
                13
              ]
            }
          },
          "placements": [
            {
              "region": "header",
              "purpose": "header"
            },
            {
              "region": "filters",
              "purpose": "filters"
            },
            {
              "region": "kpis",
              "purpose": "kpis"
            },
            {
              "region": "hero",
              "purpose": "hero"
            },
            {
              "region": "footer",
              "purpose": "footer"
            }
          ],
          "space_audit": {
            "content_cell_count": 120,
            "placed_cell_count": 120,
            "empty_cell_pct": 0,
            "unplaced_regions": [],
            "largest_region": {
              "name": "hero",
              "pct_of_content": 70
            },
            "balance_rationale": "La curva responde a la evolución diaria; la tabla requiere altura para 30 observaciones. Tarjetas compactas de 104px, no dominantes."
          }
        }
      },
      {
        "name": "Contraste y trazabilidad",
        "role": "detail",
        "archetype": "Analytical",
        "layout_contract": {
          "canvas": {
            "width": 1920,
            "height": 1080,
            "margin": 48,
            "gutter": 24,
            "snap": 8
          },
          "grid": {
            "columns": 12,
            "rows": 12,
            "regions": {
              "header": [
                1,
                1,
                10,
                3
              ],
              "filters": [
                10,
                1,
                13,
                3
              ],
              "explanation": [
                1,
                3,
                13,
                5
              ],
              "detail": [
                1,
                5,
                13,
                12
              ],
              "footer": [
                1,
                12,
                13,
                13
              ]
            }
          },
          "placements": [
            {
              "region": "header",
              "purpose": "header"
            },
            {
              "region": "filters",
              "purpose": "filters"
            },
            {
              "region": "explanation",
              "purpose": "explanation"
            },
            {
              "region": "detail",
              "purpose": "detail"
            },
            {
              "region": "footer",
              "purpose": "footer"
            }
          ],
          "space_audit": {
            "content_cell_count": 120,
            "placed_cell_count": 120,
            "empty_cell_pct": 0,
            "unplaced_regions": [],
            "largest_region": {
              "name": "detail",
              "pct_of_content": 70
            },
            "balance_rationale": "La curva responde a la evolución diaria; la tabla requiere altura para 30 observaciones. Tarjetas compactas de 104px, no dominantes."
          }
        }
      }
    ]
  }
}
```
