# Predictive insights: how they work

The Predictive Insights card on the Analytics page is free: it uses open-source Python
libraries (pandas and scikit-learn), with no paid APIs.

## Predictive insights (Analytics page)

`GET /api/v1/orgs/{org_id}/insights/predictive` — code in `backend/app/modules/insights/`.

PostgreSQL first averages the raw metrics into time buckets (5 minutes for the last 24 hours,
1 hour for the last 7 days), so Python only handles a few hundred numbers per server.

### Spotting unusual CPU / memory spikes

You can pick one of two methods on the card.

**Z-score (default).** For each server we work out its normal level (the average) and how much it
usually moves up and down (the standard deviation). The Z-score of a reading is *how many of
those "usual movements" it is above normal*:

    z = (value − average) ÷ standard deviation

If a server normally sits at 25% CPU and moves about 2% either way, a reading of 97% is
(97 − 25) ÷ 2 ≈ 36 deviations above normal. Anything 3 or more is very unlikely to be chance,
so it is reported as a spike. The badge on the card (for example `15.3σ`) is that number.

**Isolation Forest (machine learning).** The model builds 100 random "20 questions" trees:
each question splits the data at a random value ("is CPU above 61%?"). Normal points sit in a
big crowd and need many questions to be singled out. Odd points are alone and get isolated in
just a few questions. Points isolated quickly are flagged. Because it looks at CPU and memory
*together*, it can also catch combinations that are odd even if each number alone is not.
A fixed random seed means the same data always gives the same answer.

For both methods we only report spikes *upwards* (a quiet server is not a problem), group
back-to-back unusual readings into one spike, and ignore anything less than 10 percentage
points above normal, so idle servers wobbling between 1% and 4% don't raise false alarms.

### Predicting when a disk fills up

This uses **linear regression**: put time on the x-axis and disk usage on the y-axis, draw the
straight line that fits the last 7 days of points best, and follow that line into the future
until it reaches 95%.

    disk % = starting level + growth per hour × hours

Example: a disk at 72% growing 6% per day reaches 95% in about (95 − 72) ÷ 6 ≈ 4 days.

- **Full**: already at 95% or more. **< 24 h**: critical. **< 7 days**: warning. **Later**: fine for now.
- **Stable**: not growing (less than 0.05% per day), or more than a year away.
- **Not enough data**: fewer than 6 hourly points or less than 2 hours of history.
- **Confidence** is the R² score of the line (0 to 1): how well a straight line explains the
  data. Steady growth gives "high confidence"; usage that jumps around gives a "rough estimate".

Limits: a straight line can't foresee sudden events (a huge upload, a log storm), and a cleanup
job will make growth look slower for a while. Treat it as an early warning, not a promise.

## Tests

`backend/tests/test_insights.py`.
