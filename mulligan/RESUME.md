# Resuming the mulligan data run
Data: results/mulligan/keep7-all.jsonl (one game per line, field "i" = game index; target 4,500 games).
Resume: python -m mulligan.gen_openers --start <max i + 1> --games <4500 - that> --out results/mulligan/keep7-all.jsonl
Then: python -m mulligan.fit results/mulligan/keep7-all.jsonl --report results/mulligan/fit-report.txt
      python -m mulligan.report ; test with h2h_all.py '{"kw":{"mull":"model"}}' '{}' --games 800
