# SPDX-License-Identifier: GPL-3.0-or-later
#
# Claim timelines for the claims desk, simulated with SynthETIC
# (Avanzi, Taylor, Wang and Wong; CRAN package SynthETIC, GPL-3).
#
# This script is licensed GPL-3 to match SynthETIC. It runs as a separate step:
# the Python build writes data/staging/claims_seed.csv, this script writes
# data/staging/timelines.csv and data/staging/payments.csv, and only those CSV
# outputs feed the database. The rest of the repository is MIT.
#
# We keep the generator's claim occurrence times and sizes (from
# insurance-datasets) and use SynthETIC's later modules for what that table
# lacks: reporting delay, settlement delay, number of partial payments, their
# sizes and their timing. Time unit is one month.
#
# SynthETIC's default parameter functions are calibrated to long-tailed
# Australian auto bodily injury. Property damage settles in weeks to months, so
# notification and settlement delays are overridden below with short-tail
# assumptions; liability claims keep a longer tail. Property payment counts are
# also overridden (one or two payments for most claims). Payment size split and
# inter-payment delays use SynthETIC's defaults, scaled by ref_claim.
#
# Usage: Rscript data/synthetic/timelines.R [staging_dir]

suppressPackageStartupMessages(library(SynthETIC))

args <- commandArgs(trailingOnly = TRUE)
staging <- if (length(args) >= 1) args[[1]] else "data/staging"
seed_file <- file.path(staging, "claims_seed.csv")
if (!file.exists(seed_file)) stop("missing ", seed_file, "; run `python data/build.py seed` first")

seed <- read.csv(seed_file, stringsAsFactors = FALSE)
seed <- seed[order(seed$segment, seed$period, seed$occ_time, seed$claim_key), ]

set.seed(20261130)

# Short-tail property: report within days, settle within 1-6 months,
# larger claims slower. Liability: slower to report, settles over months to years.
segment_params <- list(
  property = list(
    ref_claim = 20000,
    notif_mean = function(size) 0.25 + 0.15 * pmin(size / 20000, 3),   # ~1-3 weeks
    notif_cv = 1.0,
    settle_mean = function(size) 1.2 + 1.6 * pmin(size / 20000, 3)^0.6, # ~1-5 months
    settle_cv = 0.6,
    # Property damage usually pays once or twice; big losses a few times.
    payment_no = function(n, claim_size) 1L + stats::rpois(n, pmin(3, 0.3 + claim_size / 15000))
  ),
  liability = list(
    ref_claim = 60000,
    notif_mean = function(size) 0.8 + 0.6 * pmin(size / 60000, 3),
    notif_cv = 1.2,
    settle_mean = function(size) 4 + 8 * pmin(size / 60000, 3)^0.6,     # ~4-20 months
    settle_cv = 0.7,
    payment_no = NULL   # SynthETIC default
  )
)

timelines <- list()
payments <- list()

for (segment in names(segment_params)) {
  p <- segment_params[[segment]]
  rows <- seed[seed$segment == segment, ]
  if (nrow(rows) == 0) next
  set_parameters(ref_claim = p$ref_claim, time_unit = 1 / 12)

  # All of a segment's claims go in one occurrence period. Our delay
  # distributions do not depend on the period, the true occurrence times are
  # kept, and SynthETIC 1.1.2's claim_payment_size() fails on any period with
  # zero claims (it loops over 1:0), which sparse monthly periods can hit.
  frequency_vector <- nrow(rows)
  claim_size_list <- list(rows$size_usd)
  occurrence_list <- list(rows$occ_time)
  keys <- rows$claim_key

  weibull_param <- function(mean_fun, cv) {
    function(claim_size, occurrence_period, ...) {
      target_mean <- mean_fun(claim_size)
      c(shape = get_Weibull_parameters(target_mean, cv)[1, ],
        scale = get_Weibull_parameters(target_mean, cv)[2, ])
    }
  }

  notification_list <- claim_notification(
    frequency_vector, claim_size_list,
    rfun = function(n, shape, scale) rweibull(n, shape, scale),
    paramfun = weibull_param(p$notif_mean, p$notif_cv)
  )
  settlement_list <- claim_closure(
    frequency_vector, claim_size_list,
    rfun = function(n, shape, scale) rweibull(n, shape, scale),
    paramfun = weibull_param(p$settle_mean, p$settle_cv)
  )
  # SynthETIC defaults: payment count grows with claim size relative to ref_claim;
  # sizes split the claim; delays spread the settlement delay across payments.
  no_payments_list <- if (is.null(p$payment_no)) {
    claim_payment_no(frequency_vector, claim_size_list)
  } else {
    claim_payment_no(frequency_vector, claim_size_list, rfun = p$payment_no)
  }
  payment_size_list <- claim_payment_size(frequency_vector, claim_size_list, no_payments_list)
  payment_delay_list <- claim_payment_delay(frequency_vector, claim_size_list, no_payments_list, settlement_list)
  payment_time_list <- claim_payment_time(frequency_vector, occurrence_list, notification_list, payment_delay_list)

  timelines[[segment]] <- data.frame(
    claim_key = keys,
    notification_delay = unlist(notification_list),
    settlement_delay = unlist(settlement_list),
    n_payments = unlist(no_payments_list)
  )

  sizes <- unlist(payment_size_list, recursive = FALSE)
  times <- unlist(payment_time_list, recursive = FALSE)
  payments[[segment]] <- do.call(rbind, lapply(seq_along(keys), function(i) {
    data.frame(claim_key = keys[[i]], payment_no = seq_along(sizes[[i]]),
               payment_time = times[[i]], amount = sizes[[i]])
  }))
}

write.csv(do.call(rbind, timelines), file.path(staging, "timelines.csv"), row.names = FALSE)
write.csv(do.call(rbind, payments), file.path(staging, "payments.csv"), row.names = FALSE)
cat("SynthETIC", as.character(packageVersion("SynthETIC")), "wrote timelines for",
    nrow(do.call(rbind, timelines)), "claims\n")
