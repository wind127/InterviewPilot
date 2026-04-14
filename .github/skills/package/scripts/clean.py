from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()

    repo = Path(__file__).resolve().parents[4]
    targets = [
        repo / 'data',
        repo / 'apps' / 'api' / '.pytest_cache',
        repo / 'apps' / 'web' / 'dist',
        repo / 'apps' / 'web' / 'node_modules',
    ]

    for target in targets:
        if target.exists():
            print(f'Would remove: {target}')
            if args.execute:
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()

    print('Dry-run complete.' if not args.execute else 'Cleanup complete.')


if __name__ == '__main__':
    main()
