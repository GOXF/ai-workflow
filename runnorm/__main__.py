"""Local replay only. No production port, state path or credentials are accepted."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from .demo import replay
from .store import encode


def main():
    parser = argparse.ArgumentParser(description="以临时账本和合成通道复演同一条待办")
    parser.add_argument("command", choices=["demo"])
    parser.parse_args()
    if not __debug__:
        parser.error("验收不可关闭断言")
    with TemporaryDirectory() as tmp:
        print(encode(replay(Path(tmp) / "joint.db")))


if __name__ == "__main__":
    main()
