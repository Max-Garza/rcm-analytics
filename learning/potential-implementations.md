# Potential implementations

> **Spoilers.** See the [learning folder](README.md) before reading on.

Ideas to build, easiest first in each section. None is required, and there are other good answers.
**Ready** means today's data is enough. **Needs data** names what must be generated first.

## Where to start

A first project that touches most skills:

1. Clean the registration and check tables: decode the codes and set the types.
2. Join them, and measure how many insured registrations were checked.
3. Show the rate by month, facility and payer type.
4. Write three sentences for a manager: what you found, why it matters and what to do.

## Data models

| Idea | Why | Status |
|---|---|---|
| Cleaned copy of each raw table | Every later step uses the same names and types | Ready |
| Registration facts with patient, payer, provider, facility and department dimensions | A star schema answers most questions with simple joins | Ready |
| Eligibility check facts, linked to registrations | Lets you measure both steps together | Ready |
| One row per person, linking duplicate records | Gives correct patient counts | Ready |
| One row per account with a date for each step | Shows how long each step takes and where it stalls | Needs data: visits and claims |

Decide what one row means before writing any code. Most wrong totals come from joining tables
whose rows mean different things.

## Measures

| Measure | Count | Out of | Status |
|---|---|---|---|
| Financial clearance rate | Registrations with `FIN_CLR_IND` = `Y` | All registrations | Ready |
| Eligibility check rate | Insured registrations with a check | Insured registrations | Ready |
| Coverage failure rate | Checks that are inactive or not found | Checks with a final answer | Ready |
| Plan mismatch rate | Returned plan differs from the one sent | Checks that returned a plan | Ready |
| Lapse risk rate | Active checks ending before the scheduled visit | Active checks with a scheduled visit | Ready |
| No-show rate | Scheduled registrations without a visit, after the date has passed | Scheduled registrations whose date has passed | Needs data: visits |
| Denial rate | Denied claims | Claims decided | Needs data: claim responses |
| Days in accounts receivable | Money owed | Average charges per day | Needs data: charges and payments |

Write each definition down once, and have everything else use it.

## Analyses

- **How good is the duplicate score?** Find duplicates your own way, then compare them with
  `DUP_MATCH_SCORE` at several cut-offs. *Ready.*
- **Who misses financial clearance?** Compare scheduled patients with the rest before comparing
  facilities. *Ready.*
- **Are the facilities really different?** Test whether a gap is larger than chance. *Ready.*
- **Where do denials begin?** Trace each denial to the first step that went wrong. *Needs data:
  claim responses.*

## Dashboards and tools

- **Front desk quality:** clearance, check and mismatch rates by facility and month. *Ready.*
- **Coverage worklist:** upcoming visits whose coverage ends first, soonest at the top, for someone
  to call. *Ready; choose a date to treat as today.*
- **Duplicate review tool:** shows likely pairs side by side and records the decision. *Ready.*
- **Denials by cause and payer.** *Needs data: claim responses.*

## Pipelines

- **Load and test:** load the CSV files, then check keys, joins and allowed codes before anything
  uses them. *Ready.*
- **Weekly summary:** send each facility its rates and largest change. Write it to a file instead
  of sending email. *Ready.*
- **Survey results:** load patients' opinions on how clear their bill was. *Needs data: statements
  and surveys.*

## Predictions

Start with a simple rule and see whether a model beats it.

| Idea | Who would use it | Status |
|---|---|---|
| Likely duplicate pairs | Records staff | Ready. The best first model, because the data holds a real pattern |
| Coverage failure before the check | Front desk | Data exists but holds no pattern: results are random. A model should do no better than chance, which is a good lesson in honest testing |
| Gap between the estimate and the real cost | Financial counselors | Data exists but holds no pattern, for the same reason |
| No-shows | Schedulers | Needs data: visits |
| Denial before a claim is sent | Billing staff | Needs data: claims and responses |
| Appeals likely to succeed | Denial staff | Needs data: appeals |
| Underpayment against the contract | Contract managers | Needs data: payments and contracts |
| Patients who may qualify for assistance | Financial counselors | Needs data: balances and applications |

Do not use a column that is filled in after the moment you are predicting. When people are
affected, check whether the model treats groups differently.

## Questions answered by Claude

- Write down tables, joins and measure definitions so that Claude uses them instead of guessing.
- Keep a list of questions with known answers, and rerun it when something changes.
- Log questions it could not answer. They show what to document or build next. *All ready.*

## More data

Adding the next step of the revenue cycle is a project too. Prior authorization or visits come
next; [data generation](../_data-generation/README.md#change-it) explains how to add a source.
Plant a problem with a cause that can be traced to an earlier step, and describe it in
[data problems](data-problems.md).
