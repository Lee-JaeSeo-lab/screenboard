/**
 * 스크린보드 관리 저장소 (Google Apps Script)
 *
 * 이 코드는 구글 시트에 붙어서 돈다. 관리자 페이지가 고른 내용을 시트에 저장하고,
 * 학과·학교 화면과 수집기가 그 내용을 읽어 간다.
 *
 *  - 시트 '설정' : 아이디, 비밀번호, 새 글 자동 표시 여부
 *                  (비밀번호 칸을 비우면 로그인 없이 누구나 관리자 페이지를 쓸 수 있다)
 *  - 시트 '선택' : 글마다 [글 ID | 학과 화면 | 학교 화면 | 사진 | 원래 제목 | 바꾼 시각 | 양식 | 고친 제목 | 고친 본문]
 *                  체크칸을 시트에서 직접 바꿔도 화면에 반영된다.
 *                  양식: 비우면 자동, 공지 / 사진전 / 경축 / 사진만(글자 없이 사진만)
 *                  고친 제목·고친 본문: 비우면 게시판 원래 글을 쓴다. 본문은 줄바꿈 그대로 화면에 나온다.
 *
 * 배포: 배포 > 새 배포 > 웹 앱, 실행 사용자 '나', 액세스 '모든 사용자'
 * 코드를 고친 뒤에는 배포 > 배포 관리 > 편집(연필) > 버전 '새 버전' > 배포 (주소가 그대로 유지됨)
 */

var SHEET_SET = '설정';
var SHEET_SEL = '선택';
var KEY_ID = '아이디', KEY_PW = '비밀번호';
var KEY_AUTO = {dept: '학과 새 글 자동 표시', school: '학교 새 글 자동 표시'};
var HEAD = ['글 ID', '학과 화면', '학교 화면', '사진(줄마다 하나)', '원래 제목(참고)', '바꾼 시각',
            '양식', '고친 제목', '고친 본문'];
var NCOL = HEAD.length;
var LAYOUT_KO = {note: '공지', photo: '사진전', cong: '경축', pics: '사진만'};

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
    if (req.action === 'login') return json_({ok: true, auth: !!st.pw});
    if (req.action !== 'save') return json_({ok: false, error: 'unknown action'});

    var ch = req.changes || {};
    // 1) 설정: 새 글 자동 표시
    if (ch.settings) {
      ['dept', 'school'].forEach(function (s) {
        var v = ch.settings[s];
        if (v && typeof v.auto_show === 'boolean') setSetting_(sh.set, KEY_AUTO[s], v.auto_show);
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
                 LAYOUT_KO[p.layout] || '', String(p.title || '').slice(0, 300), String(p.body || '').slice(0, 8000)];
      var r = i >= 0 ? i + 2 : (ids.push(id), ids.length + 1);
      t.getRange(r, 4, 1, 2).setNumberFormat('@');   // 글자 칸은 일반 텍스트 (=, 날짜처럼 생긴 글이 바뀌지 않게)
      t.getRange(r, 7, 1, 3).setNumberFormat('@');
      t.getRange(r, 1, 1, NCOL).setValues([row]);
    });
    del.sort(function (a, b) { return b - a; }).forEach(function (r) { t.deleteRow(r); });
    var last = t.getLastRow();
    if (last > 1) t.getRange(2, 2, last - 1, 2).insertCheckboxes();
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
    set.getRange(1, 1, 5, 2).setValues([
      [KEY_ID, 'admin'],
      [KEY_PW, 'qwer1234@'],
      [KEY_AUTO.dept, true],
      [KEY_AUTO.school, false],
      ['안내', '비밀번호 칸을 비우면 로그인 없이 누구나 관리자 페이지를 쓸 수 있습니다.']
    ]);
    set.getRange(3, 2, 2, 1).insertCheckboxes();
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
  }
  // 예전 코드로 만든 시트(열 6개)도 새 열 이름을 채워 넣는다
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
    school: bool_(m[KEY_AUTO.school], false)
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
               title: text_(r[7]).replace(/\s*\n\s*/g, ' '), body: text_(r[8]).replace(/\r\n?/g, '\n')};
  });
  return out;
}

function state_() {
  var sh = sheets_(), st = readSettings_(sh.set);
  return {
    ok: true,
    auth: !!st.pw,
    settings: {dept: {auto_show: st.dept}, school: {auto_show: st.school}},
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
