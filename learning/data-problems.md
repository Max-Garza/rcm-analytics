# Data problems

> **Spoilers.** See the [learning folder](README.md) before reading on.

What is wrong in this data, why it happens in real life and how to find it. Counts are for the
committed data. Table names leave out the `raw` schema.

## Planted problems

No column marks these.

### Duplicate patient records

- **What it looks like:** 750 patients, 3% of the original 25,000, have a second `PT_ID` in
  `core__patient`. The copy differs in one field at most: last name, date of birth (by one to four
  days), street address or phone.
- **In real life:** a typo, a marriage or a move stops staff from finding the existing record.
- **How to find it:** compare records on several fields and allow one to differ. Start with
  patients who share a first name, a date of birth and the last four digits of the Social Security
  number, then find what that misses.
- **Watch out:** `DUP_MATCH_SCORE` on registrations is a hint, not the answer. It runs higher for
  duplicates, but misses some and flags patients who have no second record.
- **Check your answer:** the copies keep the original `EMAIL_ADDR`, which is otherwise unique.
  Real data is rarely that kind, so use it to score your method rather than as the method.
- **If ignored:** patient counts are too high, and `REG_TYPE_CD` calls returning patients new.

### The payer returns a different plan

- **What it looks like:** `PLAN_CD_SUB` and `PLAN_CD_RET` differ on 2,259 of the 49,995 checks that
  returned a plan (4.5%).
- **In real life:** someone misread the card, or the patient changed plan.
- **How to find it:** compare the two columns, leaving out rows where `PLAN_CD_RET` is empty.
- **Watch out:** Medicaid, Medicaid managed care and workers' compensation have a single plan here,
  so they can never differ. Compare rates within a payer type; the overall rate hides this.

### Coverage that ends soon after the check

- **What it looks like:** 6,796 checks are active (`ACT`) but have a `COV_TERM_DT` 5 to 60 days
  later. For 326 of them, it falls before the scheduled visit date.
- **In real life:** people change jobs or plans between booking and being seen.
- **How to find it:** join checks to registrations on `REG_ID` and compare `COV_TERM_DT` with
  `SCHED_VISIT_DT`.
- **Watch out:** the check was not wrong. It answered "covered today?" when the question was
  "covered on the day of the visit?".

### Registrations that were never checked

- **What it looks like:** 7,449 of the 61,842 insured registrations (12%) have no row in
  `eligibility_verification__check`.
- **In real life:** busy days, walk-ins and missed work.
- **How to find it:** a left join from registrations to checks. An inner join hides them.
- **Watch out:** self-pay registrations have no check either, and should not. Leave them out of
  the denominator.

## Traps in the columns

- **An empty column is not a zero.** `LINKED_VISIT_ID` is always empty because there is no visit
  data yet. Counting empty values as no-shows gives a 100% no-show rate, which is false.
- **Dates against timestamps.** `SCHED_VISIT_DT` is a date and `CHECK_TS` is a time. 664 checks look
  later than the visit only because they happened during that day. Compare dates with dates.
- **Guessed types.** DuckDB guesses types from the CSV files. `REC_END_DT` is text because it is
  always empty, and `ZIP_CD` and `NPI` are numbers although nobody should add them up. Set the
  types you want.
- **Codes and flags.** Columns use short codes and `Y` or `N`. Decode them once, early.
- **Walk-ins with a schedule.** `REG_CHANNEL_CD` is `WI` for 8,865 registrations that are also
  scheduled. The two columns are generated separately, so do not treat one as the other.
- **Two totals for one thing.** Registrations count events, patients count records, and neither
  counts people until duplicates are resolved.

## Limits of made-up data

Knowing these saves you from explaining patterns that are only chance:

- Payers are drawn separately for every registration, so a patient's insurance changes far more
  often than it would in real life.
- The result, method and plan of a check are random. They do not depend on the patient, facility or
  channel, and neither does whether a check was made.
- The price estimate is not related to the copay or deductible found later.
- The payer checked is always the payer recorded. Wrong insurance shows up only as a different
  plan, never as a different payer.
- An email address does not match its patient's name.

If a chart shows a difference between facilities in one of these, test whether chance explains it.
That is a useful exercise in itself.
