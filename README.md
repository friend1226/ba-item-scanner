# BA Item Scanner

블루 아카이브 인벤토리 스크린샷 OCR 기반 재화 수량 추적 도구

## 동작 방식

1. 실행 중인 블루 아카이브 창을 자동으로 인식
2. 인벤토리 화면에서 마우스로 아이템 슬롯을 순회하며 캡처
3. EasyOCR로 아이템명·수량 인식
4. SQLite DB에 저장 (재스캔 시 수량 갱신)
5. CSV / Excel로 내보내기 가능

## 설치

```bash
pip install -r requirements.txt
```

> EasyOCR 모델은 첫 실행 시 자동 다운로드됩니다 (약 300MB, 이후 로컬 캐시 사용).

## 사전 조건

- 블루 아카이브 PC 클라이언트 실행
- 스캔 전 인벤토리 화면을 열어둔 상태
- 인벤토리 목록을 **가장 위로 스크롤**한 상태에서 시작 권장

## 사용법

### 스캔 모드 (기본)

```bash
python main.py
```

| 키 | 동작 |
| --- | --- |
| `\` | 인벤토리 스캔 시작 |
| `Backspace` | 프로그램 종료 |

스캔은 기본 3페이지(75슬롯)를 순회합니다. `--pages` 옵션으로 조절할 수 있습니다.

### DB 내용 확인

```bash
python main.py --show
```

```text
카테고리  아이템명                                      수량  최종 업데이트
--------------------------------------------------------------------------
아이템    고급 전술 훈련 교재                          1,200  2026-03-21 14:30:00
아이템    신비한 조각                                     85  2026-03-21 14:30:00
장비      T1 목걸이                                       42  2026-03-21 14:30:00
...
총 47건
```

### 내보내기

```bash
# CSV + Excel 동시 출력 (기본)
python main.py --export both

# CSV만
python main.py --export csv

# Excel만
python main.py --export excel

# 경로 지정
python main.py --export both --out-csv my_items.csv --out-excel my_items.xlsx
```

### 전체 옵션

```text
옵션              기본값        설명
--pages N         3            스캔할 페이지 수
--db PATH         items.db     DB 파일 경로
--out-csv PATH    items.csv    CSV 출력 경로
--out-excel PATH  items.xlsx   Excel 출력 경로
--no-gpu          (없음)       GPU 자동 감지 비활성화, CPU 강제 사용
--show                         DB 조회 후 종료
--export FORMAT                내보내기 후 종료 (csv / excel / both)
```

## 파일 구조

```text
ba-item-scanner/
├── main.py              진입점 (CLI + 핫키 리스너)
├── scanner/
│   ├── capture.py       화면 캡처 + 마우스 자동화
│   ├── ocr.py           EasyOCR 래퍼 + 이미지 전처리
│   ├── matcher.py       퍼지 이름 보정 + 아이콘 템플릿 매칭
│   ├── db.py            SQLite CRUD (items.db 생성)
│   └── export.py        CSV / Excel 내보내기
├── data/
│   └── names.json       아이템·장비 이름 및 아이콘 목록
├── icons/               아이콘 이미지 (*.webp, 아이콘 매칭용)
└── requirements.txt
```

## 다른 컴퓨터에서 작업 이어가기

저장소를 clone 한 직후에는 일부 데이터/자산이 누락되어 있습니다. 아래 순서를 따르세요.

### 1. 의존성 설치

```bash
pip install -r requirements.txt
```

### 2. 자동 생성 가능한 파일

저장소에 포함되어 있지 않지만 **다른 코드/입력으로 재생성**할 수 있는 파일들입니다.

| 파일 | 생성 방법 | 비고 |
|------|-----------|------|
| `data/students_materials.json` | `python temp/extract_students.py` | `data/students.json` 와 `data/names.json` 이 필요 |
| `data/icon_cache.npz` | 스캐너 첫 실행 시 `scanner/matcher.py` 가 자동 빌드 | `data/icons_full/` 이 있어야 생성됨 |
| `items.db` | `python main.py` 로 스캔 시 자동 생성 | 사용자별 인벤토리 DB |
| `items.csv` / `items.xlsx` | `python main.py --export both` | 내보내기 산출물 |
| `debug/` | `python main.py --debug` 옵션 사용 시 생성 | 디버그용 캡처 이미지 |

### 3. 수동 복사가 필요한 파일 (재생성 불가)

이 파일들은 게임 클라이언트/외부 데이터에서 가져온 원본 자산이라 코드로 재생성할 수 없습니다.
다른 PC로 옮길 때 **직접 복사**해야 합니다.

| 경로 | 크기 | 설명 |
|------|------|------|
| `data/icons/` | ~7.8MB (954 webp) | 작은 크기 아이콘 이미지 (collectible 매칭용) |
| `data/icons_full/` | ~18MB (954 webp) | 풀사이즈 아이콘 이미지 (`config.ICONS_DIR`, 인벤토리 매칭의 핵심) |
| `data/students.json` | ~3.1MB | 블루 아카이브 학생 원본 데이터 (`students_materials.json` 재생성의 입력) |

> 💡 **권장 이전 방법**: 위 세 항목을 zip 으로 묶어 USB / 클라우드 스토리지로 옮긴 뒤,
> 새 PC 의 `data/` 폴더에 풀어주세요. `students_materials.json` 과 `icon_cache.npz` 는
> 그 다음 위 표 2번의 명령으로 재생성하면 됩니다.

### 4. 새 PC 초기 셋업 체크리스트

```bash
# (1) 저장소 clone
git clone <repo-url> ba-item-scanner
cd ba-item-scanner

# (2) 의존성
pip install -r requirements.txt

# (3) 수동 복사: data/icons/, data/icons_full/, data/students.json
#    → 기존 PC 에서 받아온 파일을 data/ 아래 배치

# (4) 파생 데이터 재생성
python temp/extract_students.py   # → data/students_materials.json

# (5) 정상 동작 확인
python main.py --once             # 1장만 캡처해 OCR 테스트 (DB 저장 없음)
```

## 주의사항

- 스캔 중 마우스를 움직이거나 다른 창을 클릭하면 오작동할 수 있습니다.
- OCR 특성상 인식 오류가 발생할 수 있습니다. `--show`로 결과를 확인 후 필요하면 DB를 직접 수정하세요.
- 인벤토리 UI가 16:9 비율 기준으로 좌표가 설정되어 있습니다. 다른 비율의 해상도에서는 좌표 조정이 필요할 수 있습니다.
