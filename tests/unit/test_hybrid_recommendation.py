from src.application.recommendation.hybrid import (
    evaluate_mae,
    evaluate_precision_at_k,
)


def test_evaluate_precision_at_k() -> None:
    recommended = [1, 2, 3, 4, 5]
    actual = [2, 4, 6, 8]
    assert evaluate_precision_at_k(recommended, actual, k=3) == 1 / 3


def test_evaluate_mae() -> None:
    predictions = [4.0, 3.5, 5.0]
    actuals = [4.0, 4.0, 4.5]
    assert abs(evaluate_mae(predictions, actuals) - 0.333) < 0.01
