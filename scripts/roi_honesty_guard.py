"""정직성 가드 — 문서 간 stale·과장·통화 드리프트를 0원으로 자동 검출.

배경: 토큰비 「실측 완료」 상태변화가 5개 문서에 미전파돼 Codex v3에서 3라운드 REFUTE.
근본원인 = 실측 수치가 문서에 복제돼 상태변화 시 산발적 충돌. 자가 스캔(수동 grep)이 3번 놓침.
→ 알려진 드리프트 패턴을 코드로 고정해 **자가 정직성 레이어를 재현 가능하게** 만든다(8원칙 자기적용).

CANONICAL FACTS (2026-07-01·단일 진실):
  - 토큰비 = ✅실측 $0.02087(single·Sonnet·진단 1건). ①수익입력 = 1/6.
  - 마진/BEP = ARPA·빈도·단가·CVR·churn 미실측이라 **가정 기반 📐(확정 아님)**.
  - 수요: 앙케이트 첫 신호 N=3(2026-07-03·무판정·편의+자기선택). 검증된 수요·실 유료 트래픽 = 0(N≥10 임계·LP 게이트).
  - P3 값매김 = 오너 방향 확인이나 실 지불/규모 미실측.
  - 통화: KR 문서 ¥/￥ 금지(「N만엔」)·JP만 ¥.

실행(0원): python scripts/roi_honesty_guard.py   → 위반 시 exit 1(CI·커밋 전 게이트용).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "node_modules", "_results", "scratchpad"}
# 통화 규칙 자체를 서술하는 파일은 ¥ 검사 제외(규칙 문구는 위반 아님)
YEN_EXEMPT_FILES = {"AGENTS.md", "CLAUDE.md",
                    "verify-ai-roi-v2-suite.md", "RUN_v2suite_prompt.md"}  # 규칙/Codex 프롬프트=¥/円 규칙 서술 정당

# 가드/정직성 규칙 자체를 서술하는 라인은 전 체크 면제(패턴을 '인용'하는 메타 문구).
# 예: "stale(토큰비 미실측)·과장(마진 확정)·통화(¥) 검출" = 위반이 아니라 가드 설명.
GLOBAL_ALLOW = ["roi_honesty_guard", "정직성 가드", "CANONICAL", "드리프트 자동",
                "드리프트 반복", "가드 패턴", "가드 최종", "위반 0"]

# 각 체크: (이름, 정규식, 사유, 무해화 substring들 — 라인에 있으면 통과)
CHECKS = [
    (
        "토큰비=미실측 충돌",
        re.compile(r"토큰비.{0,12}미실측"),
        "토큰비는 2026-07-01 실측 완료($0.02087). '미실측'으로 묶으면 상태 충돌.",
        [],  # 예외 없음 — 토큰비 근처 '미실측'은 항상 stale
    ),
    (
        "stale '실행만 남음'",
        re.compile(r"실행만\s*남음|실행으로\s*분모\s*확정"),
        "토큰비 실측 전 시점 문구. 실측 완료 상태와 모순.",
        [],
    ),
    (
        "마진/분모 '확정' 과장",
        re.compile(r"(마진|분모)[^\n]{0,15}확정"),
        "마진/BEP는 ARPA 등 미실측이라 가정 📐(확정 아님). '확정' 단정 금지.",
        ["확정 아님", "확정은", "확정 후", "확정값", "가정 대체·확정"],
    ),
    (
        "KR 문서 ¥/￥/円 잔재",
        re.compile(r"[¥￥]|万?円"),
        "KR 문서는 「N만엔」 표기(¥·円 금지·한자 円/万円도 만엔으로). JP 문서·원화원천 예외만 허용.",
        ["¥금지", "¥ 금지", "¥ 잔재", "¥1≈", "¥1 ≈", "환산", "원천", "約¥", "约¥",
         "약¥", "万엔(¥", "¥/円", "¥ 기호", "ウォン", "(¥ 금지", "¥ 사용", "¥ 우선"],
    ),
]


def iter_files() -> list[Path]:
    out = []
    for pat in ("*.md", "*.html"):
        for p in ROOT.rglob(pat):
            if any(part in SKIP_DIRS for part in p.parts):
                continue
            out.append(p)
    return sorted(out)


def is_kr_doc(path: Path, text: str) -> bool:
    """¥ 검사 대상(KR 문서)인가. JP는 ¥ 정당→제외."""
    if path.suffix == ".md":
        if path.stem.endswith("_jp"):                   # JP 본문 .md(Dev.io 기사 초안 등)=¥/円 정당
            return False
        return path.name not in YEN_EXEMPT_FILES        # 규칙 서술 파일(AGENTS/CLAUDE)만 제외
    # .html: lang 속성/파일명으로 로케일 판정. JP(ja/_jp)=제외, 그 외(ko/_kr/불명)=엄격.
    head = text[:400]
    if 'lang="ja"' in head or path.stem.endswith("_jp"):
        return False
    return True


def main() -> int:
    violations = []
    files = iter_files()
    n_md = sum(1 for p in files if p.suffix == ".md")
    n_html = sum(1 for p in files if p.suffix == ".html")
    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        lines = text.splitlines()
        kr = is_kr_doc(path, text)
        for name, rx, why, allow in CHECKS:
            is_yen = name.startswith("KR")
            if is_yen and not kr:
                continue                                 # JP 문서/규칙파일=¥ 검사 제외
            if not is_yen and path.suffix != ".md":
                continue                                 # 과장/stale 체크는 .md 문서에만
            for i, line in enumerate(lines, 1):
                if any(g in line for g in GLOBAL_ALLOW):
                    continue  # 가드/규칙 메타서술 라인 — 패턴 인용이지 위반 아님
                if rx.search(line) and not any(a in line for a in allow):
                    violations.append((rel, i, name, why, line.strip()[:90]))

    print("=== 정직성 가드 (문서 드리프트 검출·0원) ===")
    print(f"스캔: {n_md} .md + {n_html} .html(KR 로케일만 ¥검사) · 체크 {len(CHECKS)}종\n")
    if not violations:
        print("✅ 위반 0 — CANONICAL FACTS와 충돌하는 stale·과장·통화 드리프트 없음.")
        return 0
    for rel, i, name, why, snippet in violations:
        print(f"🔴 [{name}] {rel}:{i}")
        print(f"     사유: {why}")
        print(f"     문구: …{snippet}…")
    print(f"\n총 {len(violations)}건 위반. 정정 후 재실행(exit 1).")
    return 1


if __name__ == "__main__":
    sys.exit(main())
