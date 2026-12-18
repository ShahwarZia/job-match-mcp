"""The limits of the job tools and of each BA call, in one place."""

# find_jobs' arguments. The length caps keep CV text out of BA queries, as in
# job-match-agent's search_jobs.
MAX_SEARCH_TERMS = 4
MIN_TERM_CHARS = 2
MAX_TERM_CHARS = 80
MIN_WHERE_CHARS = 2
MAX_WHERE_CHARS = 60
MIN_RADIUS_KM = 0
MAX_RADIUS_KM = 100
MAX_LIMIT = 30
# Every ad read (at most MAX_ADS, 30) comes back by default: the pre-score
# matches whole phrases, so "Vue 3" in a profile misses "Vue.js" in an ad, and
# a strong ad can rank low.
DEFAULT_LIMIT = MAX_LIMIT

# One find_jobs run.
RESULTS_PER_SEARCH = 25
MAX_ADS = 30
TIME_BUDGET_S = 45.0

# get_job.
MAX_REF_CHARS = 40
AD_TEXT_CHARS = 6_000

# Each BA call: a 10 s timeout and one retry, so one call takes at most about
# 20.5 s (two attempts and a 0.5 s backoff). The time budget is checked only
# before a call starts, so a find_jobs run ends within about 66 s.
BA_TIMEOUT_S = 10.0
BA_MAX_RETRIES = 1
