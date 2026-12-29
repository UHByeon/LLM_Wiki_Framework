"""복습 간격을 시작일 기준 날짜로 환산하는 독립 예제."""
import sys
import re
from datetime import date, timedelta

def schedule(start, gaps):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", start):
        raise ValueError("start")
    day = date.fromisoformat(start)
    if not 1 <= len(gaps) <= 32 or any(type(n) is not int or not 1 <= n <= 3650 for n in gaps):
        raise ValueError("interval")
    if gaps != sorted(set(gaps)):
        raise ValueError("order")
    result = []
    for n in gaps:
        due = day + timedelta(days=n)
        if (due.month, due.day) == (2, 29):
            due += timedelta(days=1)
        result.append(due.isoformat())
    return result

def main(argv):
    try:
        if len(argv) < 2 or not all(re.fullmatch(r"[0-9]{1,4}", x) for x in argv[1:]):
            raise ValueError("arguments")
        dates = schedule(argv[0], [int(x) for x in argv[1:]])
    except (ValueError, OverflowError):
        print("INVALID_INPUT")
        return 2
    print(" ".join(dates))
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
