#!/usr/bin/env bash
# usage: research/sweep.sh COMP EVERY 'json1' 'json2' ...   -> one line per config (ALL row)
comp=$1; every=$2; shift 2
for p in "$@"; do
  r=$(PARAMS="$p" .venv/bin/python research/quick_eval.py research/models/param_vol.py --comp $comp --every $every 2>/dev/null | grep ALL | sed 's/np.float64(\([0-9.]*\))/\1/g')
  echo "$comp $p => $r"
done
