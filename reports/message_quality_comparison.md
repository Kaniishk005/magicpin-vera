# Message quality comparison (development-only)

The bot provider was unavailable during this run (`VERA_LLM_ENABLED=false` and no bot key). Deterministic composition was validated for every canonical SEND case; the LLM column records the required fallback state. The judge scoring key is separate and was not used.

## T01 - `active_planning_intent`

- Deterministic message: Suresh, you asked about corporate bulk thali package. I can draft a practical outline using your existing details. Which audience and constraints should I use?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Suresh; corporate bulk thali package; Yes good idea, what would it look like
- Fallback: deterministic template.

## T02 - `active_planning_intent`

- Deterministic message: Padma, you asked about kids yoga summer camp. I can draft a practical outline using your existing details. Which audience and constraints should I use?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Padma; kids yoga summer camp; Hi I want to add a kids yoga program - what should it look like?
- Fallback: deterministic template.

## T05 - `category_seasonal`

- Deterministic message: Ramesh, the summer 2026 signal shows ORS demand +40%, sunscreen demand +38%, antifungal demand +45%, cold cough demand -60%. Want a shelf checklist based on these trends?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Ramesh; summer 2026; ORS demand +40%; sunscreen demand +38%; antifungal demand +45%; cold cough demand -60%
- Fallback: deterministic template.

## T06 - `cde_opportunity`

- Deterministic message: Meera, IDA Delhi: Digital impressions - 2026 state of the art offers 2 credits and is free for members. Source: IDA Delhi chapter calendar. Want the details?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Meera; 2; free for members; IDA Delhi: Digital impressions - 2026 state of the art; IDA Delhi chapter calendar
- Fallback: deterministic template.

## T07 - `chronic_refill_due`

- Deterministic message: Hi Mr. Sharma, your recorded refill for metformin, atorvastatin, telmisartan is due around 2026-04-28T00:00:00+05:30. Would you like Apollo Health Plus Pharmacy to prepare it?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Apollo Health Plus Pharmacy; Mr. Sharma; metformin, atorvastatin, telmisartan; 2026-04-28T00:00:00+05:30
- Fallback: deterministic template.

## T09 - `competitor_opened`

- Deterministic message: Meera, Smile Studio opened 1.3 km away. Their listed offer is Dental Cleaning @ ₹199. Want a response plan based on your active offer?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Meera; Smile Studio; 1.3 km; Dental Cleaning @ ₹199; 2026-04-08
- Fallback: deterministic template.

## T11 - `curious_ask_due`

- Deterministic message: Lakshmi, what service is customers asking for most this week?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Lakshmi; what service in demand this week
- Fallback: deterministic template.

## T12 - `curious_ask_due`

- Deterministic message: Suresh, what is the one customer question you are hearing most this week?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Suresh
- Fallback: deterministic template.

## T13 - `customer_lapsed_hard`

- Deterministic message: Hi Rashmi, it has been 57 days since your last visit. PowerHouse Fitness currently has 3 FREE Trial Classes. Would you like to return for your weight loss goal?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: PowerHouse Fitness; Rashmi; 57; weight loss; 5
- Fallback: deterministic template.

## T16 - `dormant_with_vera`

- Deterministic message: Anjali, it has been 38 days since we discussed subscription expiry. Would you like to pick that up?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Anjali; 38; subscription expiry
- Fallback: deterministic template.

## T20 - `gbp_unverified`

- Deterministic message: Vikas, your profile is still unverified. The available route is postcard or phone call, with an estimated 30% uplift after verification. Want the steps?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Vikas; postcard or phone call; 30%
- Fallback: deterministic template.

## T21 - `ipl_match_today`

- Deterministic message: Suresh, DC vs MI is at 2026-04-26T19:30:00+05:30 in Delhi. Your current offer is Buy 1 Pizza Get 1 Free (Tue-Thu). Want a match-day post that keeps the current terms unchanged?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Suresh; DC vs MI; Arun Jaitley Stadium; Delhi; 2026-04-26T19:30:00+05:30
- Fallback: deterministic template.

## T22 - `milestone_reached`

- Deterministic message: Suresh, your review count is at 145, close to 150. Want a review-request draft?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Suresh; review count; 145; 150
- Fallback: deterministic template.

## T24 - `perf_dip`

- Deterministic message: Bharat, calls changed -50% over 7d against a baseline of 12. Want a diagnostic checklist?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Bharat; calls; -50%; 7d; 12
- Fallback: deterministic template.

## T26 - `perf_spike`

- Deterministic message: Padma, calls changed 15% over 7d against a baseline of 18. The likely driver is kids yoga post. Want a repeat plan?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Padma; calls; 15%; 7d; 18
- Fallback: deterministic template.

## T28 - `recall_due`

- Deterministic message: Hi Priya, your recorded 6 month cleaning is due on 2026-11-12. The current offer is Dental Cleaning @ ₹299. Available slots are Wed 5 Nov, 6pm or Thu 6 Nov, 5pm. Which slot works?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Dr. Meera's Dental Clinic; Priya; 6 month cleaning; 2026-11-12; Wed 5 Nov, 6pm or Thu 6 Nov, 5pm
- Fallback: deterministic template.

## T30 - `regulation_change`

- Deterministic message: Meera, DCI revised radiograph dose limits effective 2026-12-15 with a deadline of 2026-12-15. Source: Dental Council of India circular 2026-11-04. Want an audit checklist?
- LLM message: unavailable; deterministic fallback selected (`no_key`/`disabled`).
- Validation result: deterministic message accepted; send decision unchanged.
- Facts used: Meera; 2026-12-15; DCI revised radiograph dose limits effective 2026-12-15; Dental Council of India circular 2026-11-04
- Fallback: deterministic template.
