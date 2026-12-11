/**
 * 스크린보드 관리 저장소 (Google Apps Script)
 *
 * 이 코드는 구글 시트에 붙어서 돈다. 관리자 페이지가 고른 내용을 시트에 저장하고,
 * 학과·학교 화면과 수집기가 그 내용을 읽어 간다.
 *
 *  - 시트 '설정' : 아이디, 비밀번호, 새 글 자동 표시 여부, 새 글 사진만(글자 없이) 여부,
 *                  최신화 예약(관리자 페이지에서 고침), GitHub 저장소 이름(관리자 페이지가 채움)
 *                  (비밀번호 칸을 비우면 로그인 없이 누구나 관리자 페이지를 쓸 수 있다)
 *  - 최신화(수집) 실행: GitHub 의 '소식 수집' 작업을 이 코드가 대신 눌러 준다.
 *      · 관리자 페이지의 '지금 최신화' 버튼
 *      · '최신화 예약': 5분마다 도는 시계(tick)가 예약 시각이 되면 실행
 *    GitHub 토큰은 '프로젝트 설정 → 스크립트 속성'의 GITHUB_TOKEN 에만 둔다 (시트·사이트에는 없음).
 *    처음과 코드를 바꾼 뒤에는 편집기에서 setup 함수를 한 번 실행해 권한을 허용한다.
 *  - 시트 '선택' : 글마다 [글 ID | 학과 화면 | 학교 화면 | 사진 | 원래 제목 | 바꾼 시각 | 양식 | 고친 제목 | 고친 본문 | 학교 화면 글자 넣기]
 *                  체크칸을 시트에서 직접 바꿔도 화면에 반영된다.
 *                  양식: 비우면 자동, 공지 / 사진전 / 경축 / 사진만(글자 없이 사진만)
 *                  고친 제목·고친 본문: 비우면 게시판 원래 글을 쓴다. 본문은 줄바꿈 그대로 화면에 나온다.
 *                  학교 화면 글자 넣기: 체크하면 학교 화면 오른쪽 칸에 사진과 함께 제목·본문도 나온다(비우면 사진만).
 *                  (학과 화면에서 글자를 빼는 것은 '양식' 칸의 '사진만')
 *
 * 배포: 배포 > 새 배포 > 웹 앱, 실행 사용자 '나', 액세스 '모든 사용자'
 * 코드를 고친 뒤에는 배포 > 배포 관리 > 편집(연필) > 버전 '새 버전' > 배포 (주소가 그대로 유지됨)
 */

var SHEET_SET = '설정';
var SHEET_SEL = '선택';
var KEY_ID = '아이디', KEY_PW = '비밀번호';
var KEY_AUTO = {dept: '학과 새 글 자동 표시', school: '학교 새 글 자동 표시'};
var KEY_PICS = {dept: '학과 새 글 사진만', school: '학교 새 글 사진만'};
var KEY_SCHED = '최신화 예약', KEY_REPO = 'GitHub 저장소';
var WORKFLOW = 'collect.yml', TZ = 'Asia/Seoul';
var HEAD = ['글 ID', '학과 화면', '학교 화면', '사진(줄마다 하나)', '원래 제목(참고)', '바꾼 시각',
            '양식', '고친 제목', '고친 본문', '학교 화면 글자 넣기'];
var NCOL = HEAD.length;
var LAYOUT_KO = {note: '공지', photo: '사진전', cong: '경축', pics: '사진만'};
var VERSION = 4;   // 관리자 페이지가 이 값을 보고 옛 코드인지 알려 준다 (3: 학교 화면 글자 넣기, 4: 최신화·새 글 사진만)

function doGet(e) {
  try {
    return json_(state_());
  } catch (err) {
    return json_({ok: false, error: String(err)});
  }
}

function doPost(e) {
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var req = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    var sh = sheets_(), st = readSettings_(sh.set);
    if (st.pw && !(String(req.id || '') === st.id && String(req.pw || '') === st.pw)) {
      return json_({ok: false, error: 'auth'});
    }
    if (req.repo && /^[\w.-]+\/[\w.-]+$/.test(req.repo) && String(req.repo).toLowerCase() !== st.repo.toLowerCase()) {
      setSetting_(sh.set, KEY_REPO, String(req.repo)); st.repo = String(req.repo);   // 사이트가 있는 저장소 (옮기면 저절로 바뀜)
    }
    if (req.action === 'login') return json_({ok: true, auth: !!st.pw});
    if (req.action === 'collect') return json_(dispatch_('지금', st.repo));
    if (req.action === 'status') return json_(status_(st.repo));
    if (req.action === 'schedule') {
      var sc = cleanSched_(req.schedule);
      try { ensureTrigger_(sc.on); } catch (err) { return json_({ok: false, error: 'setup', detail: String(err)}); }
      setSetting_(sh.set, KEY_SCHED, JSON.stringify(sc));
      return json_(state_());
    }
    if (req.action !== 'save') return json_({ok: false, error: 'unknown action'});

    var ch = req.changes || {};
    // 1) 설정: 새 글 자동 표시
    if (ch.settings) {
      ['dept', 'school'].forEach(function (s) {
        var v = ch.settings[s];
        if (v && typeof v.auto_show === 'boolean') setSetting_(sh.set, KEY_AUTO[s], v.auto_show);
        if (v && typeof v.auto_pics === 'boolean') setSetting_(sh.set, KEY_PICS[s], v.auto_pics);
      });
    }
    // 2) 글: 바뀐 글만 고치고, null 이면 줄을 지운다
    var t = sh.sel, n = t.getLastRow();
    var ids = n > 1 ? t.getRange(2, 1, n - 1, 1).getValues().map(function (r) { return String(r[0]).trim(); }) : [];
    var now = new Date(), del = [];
    var posts = ch.posts || {};
    Object.keys(posts).forEach(function (id) {
      var p = posts[id], i = ids.indexOf(id);
      if (p === null) { if (i >= 0) del.push(i + 2); return; }
      var sc = p.screens || [];
      var row = [id, sc.indexOf('dept') >= 0, sc.indexOf('school') >= 0,
                 (p.images || []).join('\n'), String(p.ref || '').slice(0, 200), now,
                 LAYOUT_KO[p.layout] || '', String(p.title || '').slice(0, 300), String(p.body || '').slice(0, 8000),
                 p.stext === true];
      var r = i >= 0 ? i + 2 : (ids.push(id), ids.length + 1);
      t.getRange(r, 4, 1, 2).setNumberFormat('@');   // 글자 칸은 일반 텍스트 (=, 날짜처럼 생긴 글이 바뀌지 않게)
      t.getRange(r, 7, 1, 3).setNumberFormat('@');
      t.getRange(r, 1, 1, NCOL).setValues([row]);
    });
    del.sort(function (a, b) { return b - a; }).forEach(function (r) { t.deleteRow(r); });
    var last = t.getLastRow();
    if (last > 1) { t.getRange(2, 2, last - 1, 2).insertCheckboxes(); t.getRange(2, 10, last - 1, 1).insertCheckboxes(); }
    return json_(state_());
  } catch (err) {
    return json_({ok: false, error: String(err)});
  } finally {
    lock.releaseLock();
  }
}

/* 처음 실행 때 시트 두 장을 만든다 */
function sheets_() {
  var ss = SpreadsheetApp.getActive();
  var set = ss.getSheetByName(SHEET_SET);
  if (!set) {
    set = ss.insertSheet(SHEET_SET);
    set.getRange(1, 1, 7, 2).setValues([
      [KEY_ID, 'admin'],
      [KEY_PW, 'qwer1234@'],
      [KEY_AUTO.dept, true],
      [KEY_AUTO.school, false],
      [KEY_PICS.dept, false],
      [KEY_PICS.school, false],
      ['안내', '비밀번호 칸을 비우면 로그인 없이 누구나 관리자 페이지를 쓸 수 있습니다.']
    ]);
    set.getRange(3, 2, 4, 1).insertCheckboxes();
    set.setColumnWidth(1, 200);
    set.setColumnWidth(2, 420);
  }
  var sel = ss.getSheetByName(SHEET_SEL);
  if (!sel) {
    sel = ss.insertSheet(SHEET_SEL);
    sel.getRange(1, 1, 1, HEAD.length).setValues([HEAD]).setFontWeight('bold');
    sel.setFrozenRows(1);
    sel.setColumnWidth(1, 190);
    sel.setColumnWidth(4, 260);
    sel.setColumnWidth(5, 420);
    sel.setColumnWidth(8, 320);
    sel.setColumnWidth(9, 520);
    sel.setColumnWidth(10, 150);
  }
  // 예전 코드로 만든 시트(열 6개·9개)도 새 열 이름을 채워 넣는다
  var h = sel.getRange(1, 1, 1, NCOL).getValues()[0];
  if (h.join('|') !== HEAD.join('|')) sel.getRange(1, 1, 1, NCOL).setValues([HEAD]).setFontWeight('bold');
  return {set: set, sel: sel};
}

function readSettings_(set) {
  var n = Math.max(set.getLastRow(), 1), v = set.getRange(1, 1, n, 2).getValues(), m = {};
  v.forEach(function (r) { m[String(r[0]).trim()] = r[1]; });
  return {
    id: String(m[KEY_ID] == null ? '' : m[KEY_ID]).trim(),
    pw: String(m[KEY_PW] == null ? '' : m[KEY_PW]),
    dept: bool_(m[KEY_AUTO.dept], true),
    school: bool_(m[KEY_AUTO.school], false),
    picsDept: bool_(m[KEY_PICS.dept], false),
    picsSchool: bool_(m[KEY_PICS.school], false),
    sched: sched_(m[KEY_SCHED]),
    repo: String(m[KEY_REPO] == null ? '' : m[KEY_REPO]).trim()
  };
}

function setSetting_(set, key, value) {
  var n = Math.max(set.getLastRow(), 1), v = set.getRange(1, 1, n, 1).getValues();
  for (var i = 0; i < v.length; i++) {
    if (String(v[i][0]).trim() === key) { set.getRange(i + 1, 2).setValue(value); return; }
  }
  set.appendRow([key, value]);
}

function readPosts_(sel) {
  var n = sel.getLastRow(), out = {};
  if (n < 2) return out;
  sel.getRange(2, 1, n - 1, NCOL).getValues().forEach(function (r) {
    var id = String(r[0]).trim();
    if (!id) return;
    var sc = [];
    if (bool_(r[1], false)) sc.push('dept');
    if (bool_(r[2], false)) sc.push('school');
    var im = String(r[3] || '').split('\n').map(function (x) { return x.trim(); }).filter(String);
    out[id] = {screens: sc, images: im, layout: layout_(r[6]),
               title: text_(r[7]).replace(/\s*\n\s*/g, ' '), body: text_(r[8]).replace(/\r\n?/g, '\n'),
               stext: bool_(r[9], false)};
  });
  return out;
}

function state_() {
  var sh = sheets_(), st = readSettings_(sh.set);
  return {
    ok: true,
    ver: VERSION,
    auth: !!st.pw,
    settings: {dept: {auto_show: st.dept, auto_pics: st.picsDept}, school: {auto_show: st.school, auto_pics: st.picsSchool}},
    collect: {token: !!token_(), repo: st.repo, schedule: st.sched},
    posts: readPosts_(sh.sel),
    updated_at: new Date().toISOString()
  };
}

function layout_(v) {
  var s = String(v == null ? '' : v).trim();
  for (var k in LAYOUT_KO) if (LAYOUT_KO[k] === s || k === s) return k;
  return '';   // 빈칸·'자동'·모르는 값은 자동
}

function text_(v) {
  if (v == null) return '';
  if (Object.prototype.toString.call(v) === '[object Date]') return '';   // 날짜로 바뀐 칸은 무시
  return String(v).replace(/^\s+|\s+$/g, '');
}

function bool_(v, def) {
  if (v === true || v === false) return v;
  var s = String(v == null ? '' : v).trim().toUpperCase();
  if (s === 'TRUE' || s === '예' || s === 'O' || s === '1') return true;
  if (s === 'FALSE' || s === '아니오' || s === 'X' || s === '0') return false;
  return def;
}

function json_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}

/* ===================== 최신화 (GitHub '소식 수집' 실행) ===================== */

/* 편집기에서 한 번 실행: 권한 허용 + 예약 시계 맞추기 + 연결 상태를 실행 로그에 보여 준다 */
function setup() {
  var sh = sheets_(), st = readSettings_(sh.set);
  ensureTrigger_(st.sched.on);
  Logger.log('GitHub 토큰: ' + (token_() ? '있음' : '없음 → 프로젝트 설정(톱니) → 스크립트 속성 → GITHUB_TOKEN 추가'));
  Logger.log('GitHub 저장소: ' + (st.repo || '(관리자 페이지에 한 번 로그인하면 자동으로 채워짐)'));
  Logger.log('최신화 예약: ' + (st.sched.on ? '켜짐 (5분마다 확인)' : '꺼짐'));
  if (token_() && st.repo) Logger.log('GitHub 확인: ' + JSON.stringify(status_(st.repo).error || '정상'));
}

/* 5분마다 도는 시계. 지난번 확인 뒤로 예약 시각이 지났으면 수집을 실행한다 */
function tick() {
  var p = PropertiesService.getScriptProperties(), now = new Date();
  var last = Number(p.getProperty('LAST_TICK') || 0);
  p.setProperty('LAST_TICK', String(now.getTime()));
  var from = new Date(Math.max(last, now.getTime() - 20 * 60000));   // 오래 멈췄다 다시 돌면 20분 전까지만 본다
  var st = readSettings_(sheets_().set);
  if (due_(st.sched, from, now)) dispatch_('예약', st.repo);
}

function token_() { return PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN'); }
function gh_(tok) { return {Authorization: 'Bearer ' + tok, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'}; }

function dispatch_(why, repo) {
  var tok = token_();
  if (!tok) return {ok: false, error: 'no_token'};
  if (!repo) return {ok: false, error: 'no_repo'};
  var last = JSON.parse(PropertiesService.getScriptProperties().getProperty('LAST_DISPATCH') || 'null');
  if (last && Date.now() - new Date(last.at).getTime() < 60000) return {ok: true, at: last.at, again: true};   // 1분 안에 다시 누르면 한 번만
  var r = UrlFetchApp.fetch('https://api.github.com/repos/' + repo + '/actions/workflows/' + WORKFLOW + '/dispatches', {
    method: 'post', contentType: 'application/json', payload: JSON.stringify({ref: 'main'}),
    headers: gh_(tok), muteHttpExceptions: true});
  var c = r.getResponseCode();
  if (c >= 200 && c < 300) {
    var at = new Date().toISOString();
    PropertiesService.getScriptProperties().setProperty('LAST_DISPATCH', JSON.stringify({at: at, why: why}));
    return {ok: true, at: at};
  }
  return {ok: false, error: 'github', code: c, detail: String(r.getContentText()).slice(0, 300)};
}

function status_(repo) {
  var tok = token_(), p = PropertiesService.getScriptProperties();
  var out = {ok: true, token: !!tok, repo: repo, last_dispatch: JSON.parse(p.getProperty('LAST_DISPATCH') || 'null'), runs: []};
  if (!tok || !repo) return out;
  var r = UrlFetchApp.fetch('https://api.github.com/repos/' + repo + '/actions/workflows/' + WORKFLOW + '/runs?per_page=5',
                            {headers: gh_(tok), muteHttpExceptions: true});
  if (r.getResponseCode() !== 200) { out.error = 'github ' + r.getResponseCode(); return out; }
  out.runs = (JSON.parse(r.getContentText()).workflow_runs || []).map(function (x) {
    return {event: x.event, status: x.status, conclusion: x.conclusion, created_at: x.created_at, updated_at: x.updated_at, url: x.html_url};
  });
  return out;
}

/* 예약이 켜져 있으면 5분 시계를 하나 두고, 꺼지면 없앤다 */
function ensureTrigger_(on) {
  var ts = ScriptApp.getProjectTriggers().filter(function (t) { return t.getHandlerFunction() === 'tick'; });
  if (on && !ts.length) ScriptApp.newTrigger('tick').timeBased().everyMinutes(5).create();
  if (!on) ts.forEach(function (t) { ScriptApp.deleteTrigger(t); });
}

/* 예약 형식: {on, days:[1..7](월=1), mode:'every'|'times', every:분, from:'08:00', to:'20:00', times:['08:30',...]} */
function sched_(v) {
  try { return cleanSched_(JSON.parse(String(v == null ? '' : v) || '{}')); } catch (e) { return cleanSched_({}); }
}
function cleanSched_(o) {
  o = o || {};
  var hm = function (x, d) { x = String(x == null ? '' : x); return /^([01]\d|2[0-3]):[0-5]\d$/.test(x) ? x : d; };
  var days = (o.days || [1, 2, 3, 4, 5]).map(Number).filter(function (d, i, a) { return d >= 1 && d <= 7 && a.indexOf(d) === i; }).sort();
  var times = (o.times || []).map(function (t) { return hm(t, ''); }).filter(function (t, i, a) { return t && a.indexOf(t) === i; }).sort().slice(0, 24);
  var every = [15, 30, 60, 120, 180].indexOf(Number(o.every)) >= 0 ? Number(o.every) : 30;
  return {on: o.on === true, days: days, mode: o.mode === 'times' ? 'times' : 'every', every: every,
          from: hm(o.from, '08:00'), to: hm(o.to, '20:00'), times: times};
}
function moments_(sc) {   // 하루의 예약 시각 목록 'HH:mm'
  if (sc.mode === 'times') return sc.times;
  var out = [], a = mins_(sc.from), b = mins_(sc.to);
  for (var m = a; m <= b; m += sc.every) out.push(pad_(Math.floor(m / 60)) + ':' + pad_(m % 60));
  return out;
}
function due_(sc, from, to) {    // from < 예약 시각 <= to 인 것이 있나 (한국 시간 기준)
  if (!sc || !sc.on) return false;
  var ms = moments_(sc);
  for (var k = 0; k < 2; k++) {
    var d = new Date(to.getTime() - k * 86400000);
    var ds = Utilities.formatDate(d, TZ, 'yyyy-MM-dd'), wd = Number(Utilities.formatDate(d, TZ, 'u'));
    if (sc.days.indexOf(wd) < 0) continue;
    for (var i = 0; i < ms.length; i++) {
      var t = new Date(ds + 'T' + ms[i] + ':00+09:00');
      if (t > from && t <= to) return true;
    }
  }
  return false;
}
function mins_(x) { var p = String(x).split(':'); return Number(p[0]) * 60 + Number(p[1]); }
function pad_(n) { return n < 10 ? '0' + n : String(n); }
