# Key Report — Monthly Revenue Recognition (KRR-014)

**Owner:** Revenue Accounting
**Frequency:** Monthly close (day +3)
**Source systems:** SAP-FI (billing), CRM (pipeline), Manual upload (accruals spreadsheet)

## 1. Report inputs

| # | Field | Source | Validation |
|---|-------|--------|------------|
| 1 | Invoiced revenue | SAP-FI table BKPF/BSEG | None — taken as-is |
| 2 | Deferred revenue | SAP-FI table V_FAGLFC_010 | None |
| 3 | Salesperson override | CRM `pipeline.owner` | Manual entry, no approval |
| 4 | Accrual adjustment | Email attachment (Excel) | None — pasted by junior accountant |

## 2. Calculation logic

Invoiced revenue is pulled from SAP-FI for posting period = current month.

Deferred revenue is reduced by a "release factor" computed as:
    release_factor = 1.15 * (prior_month_invoiced / current_month_invoiced)
(This factor is not documented in the accounting policy manual; it was added by a
consultant during the 2024 implementation and has not been reviewed since.)

Accrual adjustments are added to invoiced revenue when the salesperson override
flag in CRM is set to "Y". The override value comes from a free-text field in
CRM that finance does not validate.

## 3. Controls

- The report is reviewed by the Revenue Manager before publication.
- There is no formal sign-off record retained — approval is tracked by email only.
- Exception handling: if current_month_invoiced is zero, the report aborts with
  a #DIV/0 cell; no exception is logged or followed up.

## 4. Output

Published to the group reporting pack (xlsx) and emailed to the CFO distribution
list. No automated reconciliation is performed against the General Ledger control
account prior to publication.