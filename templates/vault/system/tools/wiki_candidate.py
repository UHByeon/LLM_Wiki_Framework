"""원본을 보존한 채 변경안이나 기존 문서를 사용자 검토에 올린다."""
import argparse
import json
from pathlib import Path
import sys

from wiki_store import Store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, default=Path.cwd())
    actions = parser.add_subparsers(dest="action", required=True)
    submit = actions.add_parser("propose")
    submit.add_argument("source", help="Vault 내부 raw 상대 경로")
    submit.add_argument("target", help="Vault 내부 wiki/project 상대 경로")
    submit.add_argument("title")
    submit.add_argument("--metadata", default="{}", help="추천 근거와 분류를 담은 JSON")
    migrate = actions.add_parser("migrate")
    migrate.add_argument("target")
    migrate.add_argument("title")
    actions.add_parser("status")
    args = parser.parse_args()
    try:
        store = Store(args.vault, read_only=args.action == "status")
        if args.action == "propose":
            draft = sys.stdin.read(256 * 1024 + 1)
            if len(draft) > 256 * 1024:
                raise ValueError("변경안은 256 KiB 이하여야 합니다.")
            rows = [store.submit(args.source, args.target, args.title, draft, json.loads(args.metadata))]
        elif args.action == "migrate":
            rows = [store.migrate(args.target, args.title)]
        else:
            rows = store.candidates()
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    keys = ("id", "target", "title", "status", "revision")
    print(json.dumps([{key: row[key] for key in keys} for row in rows], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
