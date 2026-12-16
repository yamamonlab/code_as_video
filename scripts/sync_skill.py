#!/usr/bin/env python3
"""スキルの正本（skills/）を、各エージェントが探す場所に写す。

  .agents/skills/  Codex、Antigravity など
  .claude/skills/  Claude Code
"""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGETS = ('.agents/skills', '.claude/skills')


def main():
    for skill in sorted((ROOT / 'skills').iterdir()):
        for t in TARGETS:
            dst = ROOT / t / skill.name
            dst.mkdir(parents=True, exist_ok=True)
            for f in skill.iterdir():
                shutil.copy(f, dst / f.name)
            print(f'OK  {dst.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
