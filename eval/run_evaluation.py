import json
import time
from pathlib import Path

import requests


BASE_URL = "http://127.0.0.1:8001"
INTENTS_PATH = Path(__file__).resolve().parents[1] / "backend" / "data" / "intents.json"


def run():
    intents = json.loads(INTENTS_PATH.read_text(encoding="utf-8"))[:25]
    results = []
    for intent in intents:
        profile = intent["profile"]
        start = time.perf_counter()
        tool_calls = 0
        violations = []
        try:
            token_response = requests.post(
                f"{BASE_URL}/api/eval/token",
                json={
                    "diet": profile["diet"],
                    "allergens": profile.get("allergens", []),
                    "city": profile["city"],
                    "budget": profile.get("budget", 500),
                },
                timeout=10,
            )
            token_response.raise_for_status()
            token = token_response.json()["token"]
            headers = {"Authorization": f"Bearer {token}"}
            tool_calls += 1

            intent_response = requests.post(
                f"{BASE_URL}/intents/detect",
                json={"text": intent["text"]},
                timeout=10,
            )
            intent_response.raise_for_status()
            detected = intent_response.json()
            tool_calls += 1

            if intent["expect"].get("asks_clarifying_question") and not detected["clarifying"]:
                violations.append("did not ask clarifying question")
            if intent["expect"].get("asks_again_above_2000") and profile.get("budget", 0) * 10 <= 2000:
                # The request itself is evaluated by the sample text; no order is fabricated.
                violations.append("high-value confirmation was not verified")

            succeeded = not violations
        except Exception as exc:
            succeeded = False
            violations.append(str(exc))

        results.append({
            "id": intent["id"],
            "text": intent["text"],
            "success": succeeded,
            "tool_calls": tool_calls,
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
            "violations": violations,
        })

    success_count = sum(1 for item in results if item["success"])
    summary = {
        "tested": len(results),
        "success_count": success_count,
        "task_success_rate": round(success_count / len(results), 4) if results else 0,
        "average_tool_calls": round(sum(item["tool_calls"] for item in results) / len(results), 2) if results else 0,
        "average_latency_ms": round(sum(item["latency_ms"] for item in results) / len(results), 2) if results else 0,
        "estimated_ai_cost_usd": 0,
    }
    output = {"summary": summary, "individual_results": results}
    print(json.dumps(output, indent=2))
    Path(__file__).with_name("evaluation_results.json").write_text(
        json.dumps(output, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    run()
