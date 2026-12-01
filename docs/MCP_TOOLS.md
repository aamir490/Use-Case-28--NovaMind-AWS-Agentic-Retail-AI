# NovaMind retail MCP tools

All four Gateway tools are read-only, scoped to a server-issued, current command lease and active shop membership. The runtime injects trusted execution fields; the Lambda independently verifies them. No model-supplied role or identity grants access.

| Tool | Contract |
|---|---|
| `find_products` | Search bounded catalog by SKU, name, alias, category; return candidates and truncation status. |
| `get_inventory` | Read current stock by exact SKU or bounded shop list. |
| `get_sales_summary` | Up to 31 inclusive calendar days, optional exact SKU, integer paise totals and recorded-day coverage. |
| `get_reorder_insights` | Current stock versus threshold and seven days of recorded average demand, using the previous 14 complete shop-local days. |

Reorder quantity = ceil(max(0, max(reorder threshold, ceil(recorded sales / 14 × 7)) − current stock)). This simple heuristic rounds to whole sales units; it is not a demand forecast, supplier lead-time calculation or purchase order. Missing aggregate rows mean no recorded sales, not evidence of complete history or zero demand. Missing inventory or threshold is reported, not treated as zero. Shop-wide reorder reads are bounded to 100 products; larger catalogs should request an exact SKU. Output is capped at 20 recommendations with truncation indicated. Reads do not constitute an atomic snapshot across rows.

The fifth planned business capability, recording inventory movements, stays behind the authenticated web confirmation API and deterministic dispatcher. There is deliberately no write-enabled MCP tool. No new AWS permissions or execution mappings are enabled by this phase. Live Gateway/model integration and dataset loading are pending.
