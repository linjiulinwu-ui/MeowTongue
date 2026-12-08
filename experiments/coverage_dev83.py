"""Recheck exact counts under independently verified issued scopes."""

from collections.abc import Callable

from experiments.annex_inventory import run as annex_cases
from experiments.statement_inventory import run as statement_cases


def reviewed_inventory_counts(corpus: dict, receive: Callable) -> list[dict]:
    annex = annex_cases(receive)
    if annex["sentence"] != corpus["09-03"]:
        raise ValueError("the annex exercise is no longer bound to the frozen statement")
    annex_case = {"id": "09-03", "text": corpus["09-03"]["text"], "issued_version": annex["issued_version"],
                  "statement": {"act": "assert", "claim": annex["ask"]},
                  "trials": annex["trials"]}
    return [statement_cases(corpus["04-03"], receive), annex_case]
