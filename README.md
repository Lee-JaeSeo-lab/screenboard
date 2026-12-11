# 소식 스크린보드

학과·학교 게시판의 새 글을 모아 스크린보드에 슬라이드로 띄운다.

- `collector.py` : 게시판을 읽어 `docs/data/news.json`, 사진, QR을 만든다.
- `docs/index.html` : 화면. `news.json`을 5분마다 다시 읽는다.
- `config.json` : 게시판 목록, 글 개수, 캠퍼스 필터.
- `.github/workflows/collect.yml` : 15분마다 수집기를 돌리고, 바뀐 것이 있으면 GitHub Pages에 올린다.

## 설치 순서 (2026-12-07 기준)

### 1. GitHub에 올리기 (내 PC, 약 10분)

1. github.com 로그인 → 오른쪽 위 `+` → New repository
   - Repository name: `screenboard` (이 이름을 그대로 쓰면 USB 설치 때 아이디만 넣으면 된다)
   - Public 선택 → Create repository
2. 새 저장소 화면의 `uploading an existing file` 링크를 누른다.
3. zip을 푼 `screenboard` 폴더를 열고, **그 안의 내용 전부**(.github 폴더 포함)를 선택해 끌어다 놓는다 → Commit changes.
   - 올린 뒤 저장소 첫 화면에 `.github`, `docs`, `collector.py`가 보여야 한다.
   - `.github`가 안 보이면: Add file → Create new file → 이름 칸에 `.github/workflows/collect.yml` → 내용 붙여 넣기 → Commit.
4. Settings → Pages → Build and deployment → Source를 **GitHub Actions**로 바꾼다.
   - 3번 직후 Actions 탭에 빨간 X가 하나 생길 수 있다. Pages 설정 전이라 그런 것이니 무시한다.
5. Actions 탭 → 왼쪽 `소식 수집` → Run workflow → Run workflow.
6. 2~3분 뒤 초록색 체크가 뜨면 아래 주소를 내 PC 브라우저로 열어 본다.
   - 학과: `https://<아이디>.github.io/screenboard/dept`
   - 학교: `https://<아이디>.github.io/screenboard/tv`
   - 빨간 X면 실행 기록의 `게시판 읽기` 단계를 열어 `[실패]` 줄을 본다.

이후에는 15분마다 저절로 수집하고, 새 글이 있을 때만 화면 사이트를 다시 올린다.

### 2. 학과 모니터(윈도우 미니 PC): USB

`스크린보드_USB` 폴더를 USB에 담아 미니 PC 바탕화면에 복사하고 `학과화면_설치.bat`을 실행한다. GitHub 아이디를 넣으면 끝.
윈도우를 켤 때마다 크롬 전체 화면(키오스크)으로 학과 화면이 뜬다. 크롬이 없으면 Edge로 뜬다. 닫기는 Alt+F4, 없애기는 `학과화면_제거.bat`.

### 3. 학교 TV(안드로이드): USB 필요 없음

TV의 브라우저 앱에서 `https://<아이디>.github.io/screenboard/tv`를 연다. 브라우저 앱이 없으면 Play 스토어에서 설치한다.
TV 설정에서 화면 보호기·자동 꺼짐을 끈다.

## 주소 (2026-12-11 기준)

| 용도 | 주소 |
|---|---|
| 학과 화면 (미니 PC, 크롬) | `https://lee-jaeseo-lab.github.io/screenboard/dept` |
| 학교 화면 (안드로이드 TV) | `https://lee-jaeseo-lab.github.io/screenboard/tv` |
| 관리자 페이지 | `https://lee-jaeseo-lab.github.io/screenboard/admin` |

## 관리자 페이지

- 로그인: 아이디 `admin`, 비밀번호 `qwer1234@` (페이지 안에는 해시 값만 있음).
- 처음 쓰는 기기에서는 **저장 열쇠**(GitHub Fine-grained 토큰, 이 저장소만, Contents: Read and write)를 한 번 넣는다. 열쇠는 그 기기 브라우저에만 비밀번호로 암호화해 보관되고, 저장소나 사이트에는 올라가지 않는다.
- 글마다 "화면에 띄우기" 스위치와 사진 고르기. 학과는 사진 여러 장, 학교는 포스터 1장.
- 저장하면 `docs/selection.json`이 커밋되고, 그 커밋이 예약 실행을 깨워 2~4분 뒤 화면에 반영된다.
- 아직 고르지 않은 새 글은 화면별 "새 글 자동으로 띄우기" 설정을 따른다. 처음 값: 학과 켜짐(전부 표시), 학교 꺼짐(관리자가 고른 것만).
- 보안 수준: 로그인은 가벼운 문단속이다(페이지 코드를 보면 우회할 수 있음). 실제로 저장할 수 있는 힘은 저장 열쇠에만 있어서, 열쇠가 없는 사람은 로그인 화면을 넘어도 아무것도 바꿀 수 없다.
- 열쇠 기한이 끝나면 저장할 때 안내가 뜬다. 새 열쇠를 만들어 넣으면 된다.

## 학교 화면

16:9 한 화면에 왼쪽은 글 카드 8장(2열×4줄), 오른쪽은 지금 강조된 글의 포스터. 12초마다 다음 카드로 넘어가고, 8장이 넘으면 다음 쪽으로 넘어간다. 포스터를 고르지 않은 글은 오른쪽에 제목·일시·장소 같은 글 내용이 대신 나온다. 아래에는 원문 QR.

## 학과 화면의 양식

학과 화면은 `학과tv_라운지용_업데이트.pptx`의 세 가지 양식을 따른다. 글마다 자동으로 고른다.

| 양식 | 쓰는 경우 | 구성 |
|---|---|---|
| 사진전 | 학과 소식처럼 사진이 있는 글 | 사진전 머리띠, 제목 라벨 `제목 (월/일)`, 사진 최대 5장 |
| 공지 | 사진이 없는 글, 포스터만 있는 공지 | 남색 제목 상자, 노란 형광 안내(마감일이 있으면 마감일), 오른쪽 본문, QR |
| 경축 | 제목에 수상·선정·합격·우승·입상·표창·당선이 있는 글 | CONGRATS 머리띠, 본문, 사진 |

- 머리띠·배경·스티커 그림은 양식 파일에서 꺼낸 것이다(`docs/assets/`). 저장소를 Public으로 두면 이 그림도 공개된다.
- 글꼴은 PC에 나눔스퀘어·HY헤드라인M이 있으면 그것을 쓰고, 없으면 웹 글꼴(나눔스퀘어)로 대신한다.
- QR은 원래 양식에 없던 것이다. 빼려면 `index.html`의 `.d-note .how img`에 `display:none`을 넣는다.
- 경축으로 볼 낱말은 `index.html`의 `makeDept` 안 `cheer` 줄에서 바꾼다.

학교 화면 구성은 위의 "학교 화면"을 본다.

## 주소 옵션

- `sec=15` 한 장 표시 시간(초, 기본 12)
- `off=23-7` 23시~7시 화면을 검게
- 좌우 화살표 키(리모컨)로 손으로 넘길 수 있다.

## 설정 (config.json)

- `campus_allow` : 학교 게시판에서 통과시킬 캠퍼스 표시. 기본 `["강릉","ALL"]`. 비우면(`[]`) 전 캠퍼스.
- `screens.*.max_age_days` : 이 날수보다 오래된 글은 빼되, `min_items`보다 적으면 오래된 글로 채운다.
- `boards` : 게시판 추가·삭제. `link_re`는 글 주소 모양이다.

## 예비 방식 (GitHub에서 학교 사이트 접속이 막힐 때)

미니 PC에서 직접 수집한다.

```
pip install -r requirements.txt
python collector.py --debug
schtasks /Create /SC MINUTE /MO 15 /TN ScreenBoard /TR "C:\screenboard\run_collector.bat"
python -m http.server 8080 --directory docs
```

학과 화면은 `http://localhost:8080/?screen=dept`로 연다. TV는 미니 PC가 `docs/data`를 GitHub에 올리게 하거나(git push), 같은 네트워크면 `http://<미니PC 주소>:8080/?screen=school`로 연다.

## 동작 원칙

- 목록은 매번 읽고, 본문은 새 글만 읽는다. 요청 사이 1초를 쉰다.
- 게시판 하나가 실패하면 그 게시판은 직전 결과를 쓴다. 전부 실패하면 파일을 건드리지 않는다.
- 사진은 내려받아 긴 변 1600px로 줄여 저장한다. 글당 최대 4장(학과 소식은 5장).
- 사진·QR 파일은 저장소 기록에 넣지 않고 Actions 보관함(cache)에 둔다. 저장소에는 글자 파일(news.json)만 쌓이므로 용량이 거의 늘지 않는다. 보관함이 비워지면(7일 넘게 안 쓰였을 때 등) 다음 실행 때 사진을 다시 받는다.
- 저장소에 news.json이 주기적으로 커밋되므로, 공개 저장소의 "60일 무활동 시 예약 실행 정지"에 걸리지 않는다.
- 본문을 못 읽은 글은 제목만 띄우고 다음 실행 때 다시 시도한다.

## 아직 확인하지 못한 것 (2026-12-03)

- 수집기는 실제 사이트가 아니라 구조를 흉내 낸 시험 페이지로만 돌려 봤다. 첫 실행 로그를 꼭 본다.
- 본문 위치는 흔한 이름을 먼저 찾고, 없으면 글자가 가장 많은 구역을 고른다. 요약이 이상하면 `collector.py`의 `BODY_SELECTORS`에 실제 이름을 추가한다.
- GitHub 서버에서 두 사이트에 접속되는지, 예약 실행이 오래 방치된 저장소에서 꺼지는지.
- 안드로이드 TV 브라우저에서의 표시.
