"""
Prints how well Modron is doing. Run it with:  python app/health_report.py live
"""
import asyncio
import sys
from collections import Counter
from statistics import median

from chat_store import client, load_health, load_votes


def percent(part: int, whole: int) -> str:
    """
    percent(3, 4) gives "75% (3 of 4)".
    """
    return f"{part / whole:.0%} ({part} of {whole})" if whole else "no data yet"


def summarize(charts: list[dict], votes: dict) -> dict:
    """
    Turn many health charts into a few numbers.
    """
    written = [chart for chart in charts if chart["answer_attempts"] > 0]  # The Game Master wrote an answer
    first_time = [chart for chart in written if chart["outcome"] == "answered" and chart["answer_attempts"] == 1]
    voted = [votes[chart["_id"]] for chart in charts if chart["_id"] in votes]

    report = {
        "Questions": len(charts),
        "Typical time": f"{median(chart['seconds'] for chart in charts):.1f} s",
        "Slowest": f"{max(chart['seconds'] for chart in charts):.1f} s",
        "Approved first time": percent(len(first_time), len(written)),
        "Failed AI calls": percent(sum(c["failed_calls"] for c in charts), sum(c["ai_calls"] for c in charts)),
        "Typical tokens": round(median(chart["tokens"] for chart in charts)),
        "Thumbs up": percent(sum(voted), len(voted)),
    }
    for outcome, count in Counter(chart["outcome"] for chart in charts).most_common():
        report[f"Outcome: {outcome}"] = percent(count, len(charts))
    return report


def worker_times(charts: list[dict]) -> dict:
    """
    The typical seconds of each worker, slowest first.
    """
    times = {}
    for chart in charts:
        for worker, seconds in chart["worker_seconds"].items():
            times.setdefault(worker, []).append(seconds)
    typical = {worker: median(seconds) for worker, seconds in times.items()}
    return dict(sorted(typical.items(), key=lambda item: item[1], reverse=True))


async def main(app_env: str):
    """
    Load everything, then print the report.
    """
    charts, votes = await load_health(app_env), await load_votes()
    await client.close()
    if not charts:
        print(f"No {app_env} questions found.")
        return
    print(f"\n--- Modron's health ({app_env}) ---")
    for name, value in summarize(charts, votes).items():
        print(f"{name:<24}{value}")
    print("\n--- Typical seconds per worker ---")
    for worker, seconds in worker_times(charts).items():
        print(f"{worker:<24}{seconds:.2f}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "live"))