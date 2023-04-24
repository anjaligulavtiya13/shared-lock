import argparse
import sys
import time

from examples.client import BookingLockClient, LockAPIError, LockConflict


def main() -> int:
    parser = argparse.ArgumentParser(description="Hold a booking resource temporarily")
    parser.add_argument("resource", nargs="?", default="show:42:seat:A1")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--ttl", type=int, default=30)
    parser.add_argument("--work-seconds", type=float, default=0.5)
    args = parser.parse_args()
    if not 1 <= args.ttl <= 86400:
        parser.error("--ttl must be between 1 and 86400")
    if not 0 <= args.work_seconds < args.ttl:
        parser.error("--work-seconds must be nonnegative and shorter than --ttl")

    client = BookingLockClient(args.base_url)
    try:
        with client.hold(args.resource, args.ttl) as lease:
            print(f"Holding {lease.resource} until {lease.expires_at.isoformat()}")
            # Replace this pause with the application's booking transaction.
            time.sleep(args.work_seconds)
        print("Hold released")
        return 0
    except LockConflict:
        print("The resource is held by another caller or the lease has expired", file=sys.stderr)
    except LockAPIError as error:
        print(f"Lock service error: {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
