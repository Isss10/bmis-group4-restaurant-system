"""Validate both review ranking response shapes without treating errors as empty lists."""


def ranking_rows(body):
    if not isinstance(body, dict) or body.get("code") != 0:
        raise ValueError("Expected a successful ranking response with code 0")
    data = body.get("data")
    rows = data.get("rankings") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("Expected a list at data or data.rankings")
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or type(row.get("dish_id")) is not int:
            raise ValueError(f"Expected an integer dish_id at ranking row {index}")
    return rows


def pending_score_excluded(rows):
    """The isolated dish has no approved votes and a neutral prior of 3."""
    return all(
        row.get("review_count") == 0
        and row.get("bayesian_score") == 3.0
        and row.get("global_mean") == 3.0
        for row in rows
        if row["dish_id"] == 1
    )
