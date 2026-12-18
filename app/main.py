import argparse
from collections.abc import Sequence

from app.cli import AppPaths, run_cli
from app.services.billing_generator import SUPPORTED_BILLING_PROVIDERS


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AI-Powered Cloud Cost Optimizer")
    parser.add_argument(
        "--provider",
        choices=SUPPORTED_BILLING_PROVIDERS,
        default="cloud-agnostic",
        help="Target cloud provider mode for synthetic billing generation.",
    )
    return parser.parse_args(list(argv) if argv is not None else None)


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    run_cli(paths=AppPaths(cloud_provider=args.provider))


if __name__ == "__main__":
    main()
