# Data science features: how they work

CloudDesk's smart features are free: they use open-source Python libraries (pandas and
scikit-learn), with no paid APIs.

1. Predictive insights: spikes and disk-full forecasts (Analytics page).
2. Smart alert correlation and noise reduction (Incidents and Analytics pages).

## 1. Predictive insights (Analytics page)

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

## 2. Smart alert correlation and noise reduction

Code in `backend/app/modules/correlation/`. The clustering logic is in `clustering.py`.

### The problem

When something breaks, it rarely breaks alone. A database slows down, and within a minute
the CPU alerts on four "payments" servers fire, then the shop's uptime check fails. Before,
each server got its own incident, so one problem looked like five.

### How alerts are grouped

Two alerts belong to the same problem when they are **close in time** and **related**.

**Close in time: a rolling 5-minute window.** An alert joins a group if it fired within 5
minutes of a related alert already in that group. Because the window rolls forward with
each alert, a storm that keeps going for 15 minutes stays one group. An alert that comes
after 5 quiet minutes starts a new one.

**Related** means any of these:

| Rule | Example |
|---|---|
| Same server or application | `db-1` CPU alert, then `db-1` memory alert |
| Servers that share a tag | `pay-1` and `pay-2`, both tagged `payments` |
| An application hosted on a server | uptime check for `https://shop.example.com`, and the server whose hostname is `shop.example.com` |
| Servers whose metrics move together | `api-1` and `worker-1` CPU both climbing in step over the last 15 minutes (correlation 0.8 or more) |

"Moving together" uses **Pearson correlation**, a number from −1 to 1. pandas lines up both
servers' per-minute CPU (or memory) readings over the last 15 minutes. 1 means they rose and
fell in step, 0 means no relation, and −1 means one went up whenever the other went down.
We need at least 5 shared minutes, and a flat line never counts.

Grouping is chained: if A is related to B and B to C, all three end up together.

**The trigger alert.** The earliest alert in a group is marked **"Trigger · probable root
cause"** on the incident page. Everything else started after it, so it is the best place to
start looking.

### Where it happens

- **Live**, as alerts fire (`find_correlated_incident`). The existing de-duplication runs
  first: an alert on a server or application that already has an open incident joins that
  incident. If there is none, correlation looks for a related open incident with an alert in
  the last 5 minutes. If it finds one, the alert joins it, and the timeline says why, for
  example `(grouped: shared tag 'payments')`. Otherwise a new incident opens. A grouped
  incident resolves itself only when every one of its alerts has recovered.
- **In reports** (`cluster_alerts`), over every alert in the period, warnings included.
  scikit-learn's **DBSCAN** first splits the timeline into bursts: it joins alerts whose start
  times are within 5 minutes of a neighbour, chaining neighbours of neighbours. Inside each
  burst, related alerts within 5 minutes of each other are linked. The burst step keeps the
  pairwise comparison small, even for thousands of alerts.

Alerts are never grouped across organisations. Every query filters by organisation.

### The Noise Reduction & Incident Efficiency widget

`GET /api/v1/orgs/{org_id}/reports/noise?from=&to=` powers the widget. It follows the
Analytics page's period.

- **Alert compression**: alerts that opened or joined incidents ÷ incidents. For example,
  `5.0 : 1` means 5 alerts became 1 incident, which is 80% less noise.
- **Alert groups**: all raw alerts, every severity, ÷ the groups that clustering finds. It
  shows how much quieter alerting could be.
- **Average resolution time**: the mean time from incident opened to resolved.
- **Top noisy services**: the 5 servers or applications with the most alerts, their share
  of all alerts, and their **flapping** alerts. Flapping alerts recovered within 5 minutes.
  They usually mean a threshold is too tight, or the rule's "for" duration is too short.

### Limits

- Tags matter. Servers that work together but share no tag can only be grouped by the
  metric correlation rule, and only for CPU and memory.
- Two problems that really are separate, but hit related servers within 5 minutes of each
  other, will share one incident. The timeline shows each alert and why it was grouped, so
  people can still tell them apart.
- Alert emails are unchanged: each alert still sends its own email.

## Tests

`backend/tests/test_insights.py` and `backend/tests/test_correlation.py`. The second one
simulates alert storms: 40 alerts in 8 minutes, unrelated alerts at the same time, two
storms 10 minutes apart, and the same tags in two organisations.
