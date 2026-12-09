import random
import sys
from pathlib import Path

# Add the project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.application.recommendation.hybrid import (
    evaluate_mae,
    evaluate_precision_at_k,
)


def run_offline_evaluation() -> None:
    print("Starting Offline Evaluation...")
    total_precision = 0.0
    total_mae = 0.0
    num_users = 100
    k = 5

    for _ in range(num_users):
        actual_dishes = random.sample(range(1, 50), 3)
        recommended_dishes = random.sample(range(1, 50), k)
        p_at_k = evaluate_precision_at_k(recommended_dishes, actual_dishes, k)
        total_precision += p_at_k

        # Added noqa: S311 to bypass non-cryptographic random warnings
        actual_ratings = [random.uniform(1.0, 5.0) for _ in range(5)]  # noqa: S311
        predicted_ratings = [
            r + random.uniform(-1.0, 1.0) for r in actual_ratings  # noqa: S311
        ]
        mae = evaluate_mae(predicted_ratings, actual_ratings)
        total_mae += mae

    print(f"Average Precision@K (K={k}): {total_precision / num_users:.4f}")
    print(f"Average MAE: {total_mae / num_users:.4f}")


if __name__ == "__main__":
    run_offline_evaluation()
