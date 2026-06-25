### Vendor Portal

Vendor portal for supplier onboarding and procurement

### Installation

You can install this app using the [bench](https://github.com/frappe/bench) CLI:

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch version-16
bench install-app vendor_portal
```

### Extending ERPNext: `override_doctype_class` vs `doc_events`

This app extends two ERPNext transaction controllers using **two different mechanisms**:

| | `override_doctype_class` (Task 1.4 — Purchase Order) | `doc_events` (Task 1.5 — Purchase Receipt) |
|---|---|---|
| **How** | Subclass the controller (`CustomPurchaseOrder(PurchaseOrder)`) and register it in `hooks.py`; ERPNext loads *your* class instead of the stock one. | Register plain functions in `hooks.py`; ERPNext calls them at the matching lifecycle event. The stock controller is untouched. |
| **Power** | Full control — override *any* method, add methods/properties, change internal behaviour. Must `super()` to keep base logic. | Additive only — run code *around* defined events (`validate`, `on_submit`, …). Cannot change the controller's internal methods. |
| **Multi-app safety** | ⚠️ Only **one** app can override a given DocType's class — two apps overriding the same DocType **conflict** (last loaded wins). | ✅ **Many** apps can hook the same event; all handlers run. No conflict. |
| **Coupling** | Tight — depends on ERPNext method names/signatures; a refactor upstream can break it. | Loose — depends only on the stable event names. |
| **Ordering** | Deterministic (normal Python MRO via `super()`). | Across apps, order is not guaranteed. |

**Preferred approach: `doc_events`** for the common case — adding validations, side-effects, and notifications. It's loosely coupled, survives ERPNext upgrades better, and lets multiple apps coexist on the same DocType without conflict.

**Reach for `override_doctype_class` only when you must** change the controller's *own* behaviour — override/extend an internal method, add class-level methods (e.g. whitelisted actions) or properties, or alter logic that ERPNext calls internally (not exposed as an event). The cost is tighter coupling and that no other app can override the same DocType.

Rule of thumb: **events to *add* behaviour, class override to *change* behaviour.** Either way, when overriding a class, always call `super()` first so ERPNext's original logic is preserved.

#### Why this app picked each

- **Purchase Order → `override_doctype_class`.** Three lifecycle hooks belong together here: `validate` blocks blacklisted / below-threshold suppliers, `on_submit` auto-creates a pricing rating, and `on_cancel` removes the linked rating logs — backed by private helpers (`_pricing_score`, `_supplier_avg_po_value`). Grouping them in one `CustomPurchaseOrder(PurchaseOrder)` class (each method calling `super()` first) keeps the logic cohesive and lets `validate` raise *before* the document is saved. The trade-off accepted: no other app may override the PO controller, and the subclass is coupled to ERPNext's method names.
- **Purchase Receipt → `doc_events`.** Here we only *add* two side-effects (flag a short delivery, create a delivery rating). There's no need to own the PR controller, so the lighter, non-invasive, upgrade-friendly event hooks are the better fit — and other apps can still hook the same events.

### Other extension points used (and why)

| Mechanism | Used for | Why not an alternative |
|---|---|---|
| **Custom Fields** (fixtures) | Supplier fields (`vendor_rating`, `is_blacklisted`, …) | Extends a stock DocType without forking it; fixtures make them reproducible on install. |
| **`doctype_js` / `app_include_js`** | PO/Supplier/Onboarding form scripts, PI banner, shared dialog | Client behaviour is additive (`frappe.ui.form.on` stacks), so no need to override anything server-side. |
| **`has_permission` + `permission_query_conditions`** | Row-level "see/edit only your own" | Dynamic, per-user rules the Role Permission Manager can't express (it only does static role × DocType + a simple *If Owner* flag). |
| **`scheduler_events`** | Daily/hourly/weekly/cron jobs | Recurring work belongs to the scheduler, not request handlers. |
| **`jinja` filter** (`rating_stars`) | Star rendering in the print format | A reusable filter beats copy-pasting rendering logic into each template. |
| **Fixtures vs standard module files** | Custom Fields / Workflow / Roles / Print Format ship as **fixtures**; Reports & the Desk Page ship as **standard module files** | Records edited in the UI travel as fixtures; code-like artifacts (reports, pages) sync as module files on `migrate`. |
| **Patches** (`patches.txt`) | One-off data back-fills (categories, rating recompute, notes→logs) | Idempotent, version-controlled migrations that run once via `bench migrate`. |

### Contributing

This app uses `pre-commit` for code formatting and linting. Please [install pre-commit](https://pre-commit.com/#installation) and enable it for this repository:

```bash
cd apps/vendor_portal
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff
- eslint
- prettier
- pyupgrade

### License

mit
