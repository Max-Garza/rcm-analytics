# Project proposal

## Purpose

Revenue cycle management (RCM) is everything a healthcare provider does to get paid, from booking
a patient to collecting the last dollar. This project is a place to practice RCM analytics from
end to end: modeling data, analyzing it, building dashboards and pipelines, predicting outcomes
and answering questions with Claude.

Real RCM data is private, so the project uses realistic, imperfect data that is entirely made up.
Anyone can clone the repository and start, without access to a hospital's systems.

The data is provided and documented. Everything else is yours to build.

## Who it is for

- People learning RCM who want to see how its steps connect.
- Analysts, engineers and data scientists who want a realistic project to work on.
- Teams that want to try out a way of working before using it on real data.

No RCM knowledge is assumed. The [learning folder](../learning/README.md) explains the problems
and suggests things to build.

## The revenue cycle

Each step depends on the ones before it, so an early mistake often costs money much later.

| Step | Name | What happens | Data |
|---|---|---|---|
| 1 | Patient access | Scheduling, registration, recording insurance, price estimates | Yes |
| 2 | Eligibility verification | Asking the payer whether the patient is covered | Yes |
| 3 | Prior authorization | Getting the payer's approval for care that needs it | Not yet |
| 4 | Visit | The care itself, and recording what to charge for | Not yet |
| 5 | Claim creation | Coding the care, checking the claim and sending it to the payer | Not yet |
| 6 | Claim response | The payer's decision: pay, reduce or deny | Not yet |
| 7 | Denial management | Investigating, correcting and appealing denials | Not yet |
| 8 | Insurance payment | Recording what the payer paid and the agreed discounts | Not yet |
| 9 | Patient statement | Billing the patient for their share | Not yet |
| 10 | Patient payment | Receiving money from the patient | Not yet |
| 11 | Payment plan | Paying a balance in installments | Not yet |
| 12 | Financial assistance | Reducing or forgiving bills for patients who qualify | Not yet |
| 13 | Write-off | Removing a balance that will not be collected | Not yet |

Patients, providers, payers, facilities and departments are shared by every step.

This list describes the business. It does not decide how to divide the repository into
[domains](../README.md#domains-and-ownership).

## The data

### What exists

Shared reference data and the first two steps. See
[data generation](../_data-generation/README.md) for the tables and columns.

### Where it is heading

| | Target for the full data set |
|---|---|
| History | 3 years of activity |
| Organization | 4 facilities in 3 states, about 150 providers |
| Payers | 10: commercial, Medicare, Medicaid, their managed plans, self-pay and workers' compensation |
| Patients | About 25,000 |
| Visits and claims | About 60,000 visits and 70,000 claims |

### Principles

- **Synthetic, and obviously so.** Names, addresses and contact details look invented at a glance,
  even if a table is copied out of the repository.
- **Realistic.** Columns and codes follow the US standards that payers and providers share, such
  as X12 claim messages, rather than one vendor's software.
- **Imperfect on purpose.** The data contains problems to find and explain. No column marks them.
- **Connected.** Later steps build on the records of earlier ones, so a cause in one step can be
  traced to its effect in another.
- **Repeatable.** The same seed gives the same data.

## What people should be able to do

- Start from a clean repository and build their own version of any part.
- Trace a business problem back to its cause in the data.
- Find places where a prediction would help someone act sooner.
- Regenerate or extend the data without losing their own work.

Which tools and designs to use is open.
