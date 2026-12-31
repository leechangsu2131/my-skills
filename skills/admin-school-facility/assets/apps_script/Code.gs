/**
 * 학교 공간·기물 3D 현황 웹앱 (구글 시트에 연결된 Apps Script)
 * 시트 메뉴: 확장 프로그램 > Apps Script 에서 이 코드를 붙여 넣으세요.
 * 시트 이름(설정, 배치, 사용신청, 기물대장)은 관리 시트와 같아야 합니다.
 */

function doGet(e) {
  var html = HtmlService.createHtmlOutputFromFile('Index').getContent();
  var params = JSON.stringify((e && e.parameter) || {}).replace(/</g, '\\u003c');
  html = html.replace('/*__PARAMS__*/{}/*__END__*/', function () { return params; });
  return HtmlService.createHtmlOutput(html)
    .setTitle('학교 공간·기물 현황')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.ALLOWALL);
}

// 접근 코드: 스크립트 속성 ACCESS_CODE 에 값을 넣으면 코드를 아는 사람만 사용할 수 있습니다.
function auth_(code) {
  var p = PropertiesService.getScriptProperties().getProperty('ACCESS_CODE');
  if (p && String(code) !== String(p)) throw new Error('접근 코드가 올바르지 않습니다.');
}

function rows_(sheet, ncols, maxRow) {
  if (!sheet) return [];
  var last = Math.min(sheet.getLastRow(), maxRow || 100000);
  if (last < 2) return [];
  return sheet.getRange(2, 1, last - 1, ncols).getValues();
}

// 설정 시트 A열 = 사용 신청을 받는 공간. 여기에 없는 방(교무실, 교장실, 행정실 등)은 3D에는 보여도 신청할 수 없다.
function bookable_(ss) {
  return rows_(ss.getSheetByName('설정'), 1, 60)
    .map(function (r) { return String(r[0]); })
    .filter(function (s) { return s !== ''; });
}

// 고정시간표 시트 = 매주 반복되는 정규 수업(특별실 사용표): 공간, 요일(월~일), 교시, 내용
function fixed_(ss) {
  return rows_(ss.getSheetByName('고정시간표'), 4, 400)
    .filter(function (r) { return r[0] !== '' && r[1] !== '' && r[2] !== ''; })
    .map(function (r) { return { room: String(r[0]), day: String(r[1]), period: String(r[2]), label: String(r[3]) }; });
}
var DAYS_ = ['월', '화', '수', '목', '금', '토', '일'];
function dayOfDateStr_(s) { var p = String(s).split('-'); return DAYS_[(new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])).getUTCDay() + 6) % 7]; }

// 사용신청 시트 11열(A~K). K열 = 상태(승인대기/확정/반려/취소). 반려·취소된 신청은 없는 것으로 본다.
function bookingRows_(ss) {
  return rows_(ss.getSheetByName('사용신청'), 11, 500).filter(function (r) { return r[10] !== '반려' && r[10] !== '취소'; });
}
// 설정 시트 J열 = 대여 가능 분류, K열 = 관리자 승인이 필요한 공간
function colList_(ss, col, n) {
  var sh = ss.getSheetByName('설정'); if (!sh || sh.getLastRow() < 2) return [];
  return sh.getRange(2, col, Math.min(sh.getLastRow() - 1, n || 60), 1).getValues().map(function (r) { return String(r[0]).trim(); }).filter(function (s) { return s !== ''; });
}
function lendableCats_(ss) { return colList_(ss, 10); }
function approvalSpaces_(ss) { return colList_(ss, 11); }

function people_(ss) {
  var sh = ss.getSheetByName('설정');
  if (!sh || sh.getLastRow() < 2) return [];
  return sh.getRange(2, 8, Math.min(sh.getLastRow() - 1, 200), 1).getValues()
    .map(function (r) { return String(r[0]).trim(); }).filter(function (s) { return s !== ''; });
}

function norm_(s) { return String(s || '').replace(/\s+/g, ''); }

function getData(code, dateStr) {
  auth_(code);
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var tz = ss.getSpreadsheetTimeZone();

  var layout = layout_(ss);

  // 설정 시트 A열 = 사용 신청을 받는 공간
  var bookable = bookable_(ss);

  // 설정 시트 H열 = 신청자(교사) 명단. 비어 있으면 이름을 직접 입력받는다.
  var people = people_(ss);

  var periods = rows_(ss.getSheetByName('설정'), 3, 40)
    .filter(function (r) { return r[1] !== ''; })
    .map(function (r) { return { name: String(r[1]), time: String(r[2]) }; });

  var usage = bookingRows_(ss)
    .filter(function (r) {
      return r[1] instanceof Date && Utilities.formatDate(r[1], tz, 'yyyy-MM-dd') === dateStr && r[3] !== '' && r[4] !== '';
    })
    .map(function (r) { return { period: String(r[3]), space: String(r[4]), who: (r[10] === '승인대기' ? '⏳ ' : '') + String(r[5]), purpose: String(r[6]), pending: r[10] === '승인대기' }; });

  var dayName = dayOfDateStr_(dateStr), taken = {};
  usage.forEach(function (u) { taken[u.space + '|' + u.period] = 1; });
  fixed_(ss).forEach(function (f) {
    if (f.day === dayName && !taken[f.room + '|' + f.period]) usage.push({ period: f.period, space: f.room, who: f.label, purpose: '고정 일정', fixed: true });
  });

  var al = ss.getSheetByName('기물대장'), ic = photoCols_(al);     // 사진·자리 칸이 없는 예전 시트도 그대로 읽는다
  var items = rows_(al, Math.max(12, ic.spot, ic.photo), 1000)
    .filter(function (r) { return r[0] !== ''; })
    .map(function (r) {
      return { id: String(r[0]), name: String(r[1]), cat: String(r[2]), spec: String(r[3]), qty: Number(r[4]) || 0,
               acq: (r[5] instanceof Date) ? Utilities.formatDate(r[5], tz, 'yyyy-MM-dd') : String(r[5] || ''),
               first: String(r[7]), loc: String(r[8]), mgr: String(r[9]), status: String(r[10]), note: String(r[11]),
               spot: ic.spot ? String(r[ic.spot - 1]) : '', photos: ic.photo ? fileIds_(r[ic.photo - 1]).length : 0 };   // 사진 주소는 보내지 않고 장수만
    });

  return { layout: layout, bookable: bookable, approval: approvalSpaces_(ss), lendable: lendableCats_(ss), people: people, periods: periods, usage: usage, items: items,
    places: colList_(ss, 7, 240), cats: colList_(ss, 4), states: colList_(ss, 5), photoOn: !!ic.photo };
}

function submitRequest(code, p) {
  auth_(code);
  if (!p || !p.date || !p.period || !p.space || !String(p.who || '').trim()) {
    return { ok: false, msg: '날짜, 교시, 공간, 이름을 모두 입력해 주세요.' };
  }
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    return submitRequestAs_(SpreadsheetApp.getActiveSpreadsheet(), p);
  } finally {
    lock.releaseLock();
  }
}
// 잠금을 잡은 상태에서 부른다 (웹앱 submitRequest, 카톡 챗봇)
function submitRequestAs_(ss, p) {
    var tz = ss.getSpreadsheetTimeZone();
    if (!validDay_(p.date)) return { ok: false, msg: '날짜가 올바르지 않아요.' };
    if (bookable_(ss).indexOf(String(p.space)) < 0) {
      return { ok: false, msg: '"' + p.space + '"은(는) 사용 신청을 받지 않는 공간이에요. (교무실·교장실·행정실 같은 곳은 신청할 수 없어요)' };
    }
    var fx = fixed_(ss).filter(function (f) { return f.room === String(p.space) && f.day === dayOfDateStr_(p.date) && f.period === String(p.period); })[0];
    if (fx) return { ok: false, msg: '그 시간에는 ' + fx.label + ' 일정이 있어요. 다른 시간을 골라 주세요.' };
    var sh = ss.getSheetByName('사용신청');
    var N = 500;
    var vals = sh.getRange(2, 1, N - 1, 11).getValues();
    var people = people_(ss), who = String(p.who).trim();
    if (people.length && people.map(norm_).indexOf(norm_(who)) < 0) {
      return { ok: false, msg: '신청자 명단에 없는 이름입니다. 관리자에게 명단 추가를 요청해 주세요.' };
    }
    var target = -1;
    for (var i = 0; i < vals.length; i++) {
      var r = vals[i], dead = (r[10] === '반려' || r[10] === '취소');
      var sameSlot = !dead && r[1] instanceof Date && Utilities.formatDate(r[1], tz, 'yyyy-MM-dd') === p.date && String(r[3]) === p.period;
      if (sameSlot && String(r[4]) === p.space) return { ok: false, msg: '이미 신청된 시간입니다. (' + r[5] + ')' };
      if (sameSlot && norm_(r[5]) === norm_(who)) {
        return { ok: false, msg: '같은 시간(' + p.period + ')에 이미 ' + r[4] + ' 사용을 신청하셨습니다. 한 시간에는 한 곳만 신청할 수 있어요.' };
      }
      if (target < 0 && r[1] === '' && r[3] === '' && r[4] === '') target = i + 2;
    }
    if (target < 0) return { ok: false, msg: '신청 칸이 가득 찼습니다. 관리자에게 알려 주세요.' };
    var parts = p.date.split('-');
    var d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
    sh.getRange(target, 1).setValue(new Date());
    sh.getRange(target, 2).setValue(d);
    sh.getRange(target, 4, 1, 4).setValues([[p.period, p.space, String(p.who).trim(), String(p.purpose || '').trim()]]);
    var needs = approvalSpaces_(ss).indexOf(String(p.space)) >= 0;
    sh.getRange(target, 11).setValue(needs ? '승인대기' : '확정');
    return needs ? { ok: true, pending: true, msg: '관리자 승인 후에 확정돼요. 승인되면 이 시간은 다른 분이 신청할 수 없어요.' } : { ok: true };
}
// 'yyyy-MM-dd'이고 실제로 있는 날짜인지 (2/30 같은 날짜가 다른 날로 바뀌어 저장되지 않게)
function validDay_(s) {
  var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(s || '')); if (!m) return false;
  var d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  return d.getUTCFullYear() === +m[1] && d.getUTCMonth() === +m[2] - 1 && d.getUTCDate() === +m[3];
}

function layout_(ss) {
  return rows_(ss.getSheetByName('배치'), 8, 400)
    .filter(function (r) { return r[0] !== ''; })
    .map(function (r) {
      var f = Number(r[1]) || 1, fe = Number(r[2]) || f;
      return { space: String(r[0]), floor: f, floorEnd: Math.max(f, fe), x: Number(r[3]) || 0, y: Number(r[4]) || 0,
               w: Number(r[5]) || 6, d: Number(r[6]) || 6, h: Number(r[7]) || 0 };
    });
}

// ===================== 학생용: 빈 교실 찾기 · QR 사용 시작 =====================
// 학생 화면 주소: (웹앱 주소)?mode=student  /  교실 QR: (웹앱 주소)?mode=student&room=러닝허브1
// 스크립트 속성 STUDENT_CODE 를 넣으면 주소의 &c=코드 와 맞아야 열립니다(QR에 코드를 함께 넣어 인쇄).
// 학생에게는 선생님 이름·물품 정보를 주지 않고, 학급·별명은 '학생사용' 시트에만 남깁니다.

function studentAuth_(code) {
  var p = PropertiesService.getScriptProperties().getProperty('STUDENT_CODE');
  if (p && String(code) !== String(p)) throw new Error('접근 코드가 올바르지 않습니다.');
}

function hhmm_(min) { return ('0' + Math.floor(min / 60)).slice(-2) + ':' + ('0' + (min % 60)).slice(-2); }
function minOf_(d, tz) { return Number(Utilities.formatDate(d, tz, 'H')) * 60 + Number(Utilities.formatDate(d, tz, 'm')); }
function dayStr_(d, tz) { return Utilities.formatDate(d, tz, 'yyyy-MM-dd'); }

function periodsInfo_(ss) {
  var out = [];
  rows_(ss.getSheetByName('설정'), 3, 40).forEach(function (r) {
    if (r[1] === '') return;
    var m = String(r[2]).match(/(\d{1,2}):(\d{2})\s*[-~\u2013]\s*(\d{1,2}):(\d{2})/);
    out.push({ name: String(r[1]), time: String(r[2]), from: m ? Number(m[1]) * 60 + Number(m[2]) : null, to: m ? Number(m[3]) * 60 + Number(m[4]) : null });
  });
  return out;
}

// 설정 시트 I열 = 학생이 쓸 수 있는 공간(빈 교실)
function openRooms_(ss) {
  var sh = ss.getSheetByName('설정');
  if (!sh || sh.getLastRow() < 2) return [];
  return sh.getRange(2, 9, Math.min(sh.getLastRow() - 1, 100), 1).getValues()
    .map(function (r) { return String(r[0]).trim(); }).filter(function (s) { return s !== ''; });
}

function sessionSheet_(ss) {
  var sh = ss.getSheetByName('학생사용');
  if (!sh) { sh = ss.insertSheet('학생사용'); sh.appendRow(['시작', '공간', '학급·별명', '활동', '종료예정', '종료(실제)']); }
  return sh;
}

function sessions_(ss, limitRows) {
  var sh = sessionSheet_(ss), last = sh.getLastRow();
  if (last < 2) return [];
  var n = Math.min(last - 1, limitRows || 3000), start = last - n + 1;
  return sh.getRange(start, 1, n, 6).getValues().map(function (r, i) {
    return { row: start + i, start: r[0], room: String(r[1]), label: String(r[2]), activity: String(r[3]), endPlanned: r[4], endActual: r[5] };
  }).filter(function (s) { return s.start instanceof Date; });
}

function isActive_(s, now) { return !s.endActual && s.endPlanned instanceof Date && s.endPlanned.getTime() > now.getTime(); }

function bookingsFor_(ss, tz, day, periods) {
  var pm = {}; periods.forEach(function (p) { pm[p.name] = p; });
  return bookingRows_(ss)
    .filter(function (r) { return r[1] instanceof Date && dayStr_(r[1], tz) === day && r[3] !== '' && r[4] !== ''; })
    .map(function (r) { var p = pm[r[3]] || {}; return { room: String(r[4]), period: String(r[3]), from: p.from, to: p.to }; })
    .concat(fixed_(ss).filter(function (f) { return f.day === dayOfDateStr_(day); }).map(function (f) { var p = pm[f.period] || {}; return { room: f.room, period: f.period, from: p.from, to: p.to, fixed: true }; }))
    .filter(function (b) { return b.from != null && b.to != null; });
}

function getStudentData(code) {
  studentAuth_(code);
  var ss = SpreadsheetApp.getActiveSpreadsheet(), tz = ss.getSpreadsheetTimeZone();
  var now = new Date(), today = dayStr_(now, tz), nowMin = minOf_(now, tz);
  var periods = periodsInfo_(ss), open = openRooms_(ss);
  var bookings = bookingsFor_(ss, tz, today, periods), sess = sessions_(ss, 600), rooms = {};
  open.forEach(function (room) {
    var tb = bookings.filter(function (b) { return b.room === room; }).sort(function (a, b) { return a.from - b.from; });
    var segs = tb.map(function (b) { return { type: 'teacher', period: b.period, from: hhmm_(b.from), to: hhmm_(b.to) }; });
    var act = null;
    sess.forEach(function (s) {
      if (s.room !== room || dayStr_(s.start, tz) !== today) return;
      var endD = s.endActual instanceof Date ? s.endActual : s.endPlanned, on = isActive_(s, now);
      segs.push({ type: 'student', from: hhmm_(minOf_(s.start, tz)), to: hhmm_(minOf_(endD, tz)), activity: s.activity, active: on });
      if (on) act = s;
    });
    var st = { state: 'free', until: '', next: '' };
    var cur = tb.filter(function (b) { return b.from <= nowMin && nowMin < b.to; })[0];
    if (cur) { st.state = 'teacher'; st.until = hhmm_(cur.to); st.period = cur.period; }
    else if (act) { st.state = 'student'; st.until = hhmm_(minOf_(act.endPlanned, tz)); st.activity = act.activity; }
    var nx = tb.filter(function (b) { return b.from > nowMin; })[0];
    if (nx) st.next = hhmm_(nx.from);
    segs.sort(function (a, b) { return a.from < b.from ? -1 : (a.from > b.from ? 1 : 0); });
    st.today = segs; rooms[room] = st;
  });
  return { layout: layout_(ss), open: open, periods: periods.map(function (p) { return { name: p.name, time: p.time }; }), rooms: rooms, now: { date: today, time: hhmm_(nowMin) } };
}

// 요일별 이용 패턴: 이번 주 선생님 신청(월~금) + 최근 4주 학생 활동 횟수
function getRoomWeek(code, room) {
  studentAuth_(code);
  var ss = SpreadsheetApp.getActiveSpreadsheet(), tz = ss.getSpreadsheetTimeZone(), now = new Date();
  var periods = periodsInfo_(ss), names = periods.map(function (p) { return p.name; });
  var dow = Number(Utilities.formatDate(now, tz, 'u')), days = [];
  for (var d = 0; d < 5; d++) days.push(dayStr_(new Date(now.getTime() - (dow - 1 - d) * 86400000), tz));
  var teacher = periods.map(function () { return [0, 0, 0, 0, 0]; }), student = periods.map(function () { return [0, 0, 0, 0, 0]; });
  bookingRows_(ss).forEach(function (r) {
    if (String(r[4]) !== room || !(r[1] instanceof Date)) return;
    var di = days.indexOf(dayStr_(r[1], tz)), pi = names.indexOf(String(r[3]));
    if (di >= 0 && pi >= 0) teacher[pi][di] = 1;
  });
  fixed_(ss).forEach(function (f) {
    if (f.room !== room) return;
    var di = DAYS_.indexOf(f.day), pi = names.indexOf(f.period);
    if (di >= 0 && di < 5 && pi >= 0) teacher[pi][di] = 1;
  });
  var since = now.getTime() - 28 * 86400000;
  sessions_(ss, 3000).forEach(function (s) {
    if (s.room !== room || s.start.getTime() < since) return;
    var di = Number(Utilities.formatDate(s.start, tz, 'u')) - 1;
    if (di < 0 || di > 4) return;
    var m = minOf_(s.start, tz), pi = -1;
    periods.forEach(function (p, i) { if (p.from != null && m >= p.from && m < p.to) pi = i; });
    if (pi < 0) periods.forEach(function (p, i) { if (p.from != null && m >= p.from) pi = i; });
    if (pi >= 0) student[pi][di]++;
  });
  return { periods: periods.map(function (p) { return { name: p.name, time: p.time }; }), teacher: teacher, student: student, weeks: 4 };
}

function startStudentUse(code, p) {
  studentAuth_(code);
  var room = String((p && p.room) || ''), label = String((p && p.label) || '').trim();
  var act = String((p && p.activity) || '').trim().slice(0, 20), minutes = Number(p && p.minutes) || 30;
  if (!room || !label) return { ok: false, msg: '학급·번호(또는 별명)를 입력해 주세요.' };
  if (label.length > 12) return { ok: false, msg: '12글자 이하로 써 주세요. (실명 대신 학급·번호나 별명을 써요)' };
  minutes = Math.max(10, Math.min(90, minutes));
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var ss = SpreadsheetApp.getActiveSpreadsheet(), tz = ss.getSpreadsheetTimeZone();
    var now = new Date(), today = dayStr_(now, tz), nowMin = minOf_(now, tz);
    if (openRooms_(ss).indexOf(room) < 0) return { ok: false, msg: '학생이 사용할 수 있는 공간이 아니에요.' };
    var periods = periodsInfo_(ss);
    var bookings = bookingsFor_(ss, tz, today, periods).filter(function (b) { return b.room === room; });
    var cur = bookings.filter(function (b) { return b.from <= nowMin && nowMin < b.to; })[0];
    if (cur) return { ok: false, msg: '지금은 ' + (cur.fixed ? '수업·프로그램' : '선생님이 신청한') + ' 시간이에요 (' + cur.period + ', ' + hhmm_(cur.to) + '까지).' };
    var lab = norm_(label), sess = sessions_(ss, 600);
    for (var i = 0; i < sess.length; i++) {
      var s = sess[i];
      if (!isActive_(s, now)) continue;
      if (s.room === room) return { ok: false, msg: '이미 다른 모둠이 사용 중이에요 (' + hhmm_(minOf_(s.endPlanned, tz)) + ' 종료 예정).' };
      if (norm_(s.label) === lab) return { ok: false, msg: '이미 ' + s.room + ' 사용 중이에요. 먼저 "다 썼어요"를 눌러 주세요.' };
    }
    var endMin = nowMin + minutes, note = '';
    var nx = bookings.filter(function (b) { return b.from > nowMin; }).sort(function (a, b) { return a.from - b.from; })[0];
    if (nx && nx.from < endMin) { endMin = nx.from; note = (nx.fixed ? '수업·프로그램(' : '선생님 신청(') + nx.period + ') 때문에 ' + hhmm_(endMin) + '까지만 사용할 수 있어요.'; }
    if (endMin - nowMin < 5) return { ok: false, msg: '곧 선생님이 신청한 시간이라 지금은 시작할 수 없어요.' };
    var endD = new Date(now.getTime() + (endMin - nowMin) * 60000);
    var sh = sessionSheet_(ss);
    sh.appendRow([now, room, label, act, endD, '']);
    sh.getRange(sh.getLastRow(), 1, 1, 6).setNumberFormat('yyyy-mm-dd hh:mm');
    return { ok: true, until: hhmm_(endMin), note: note };
  } finally {
    lock.releaseLock();
  }
}

function endStudentUse(code, room, label) {
  studentAuth_(code);
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var ss = SpreadsheetApp.getActiveSpreadsheet(), now = new Date(), lab = norm_(label);
    var sess = sessions_(ss, 600);
    for (var i = sess.length - 1; i >= 0; i--) {
      var s = sess[i];
      if (s.room === String(room) && norm_(s.label) === lab && isActive_(s, now)) {
        var c = ss.getSheetByName('학생사용').getRange(s.row, 6);
        c.setValue(now); c.setNumberFormat('yyyy-mm-dd hh:mm');
        return { ok: true };
      }
    }
    return { ok: false, msg: '사용 중인 기록을 찾지 못했어요.' };
  } finally {
    lock.releaseLock();
  }
}

// 물건 하나의 이동·수리 이력 (기물대장의 관리번호 기준, 최신순 30건)
function getItemHistory(code, id) {
  auth_(code);
  var ss = SpreadsheetApp.getActiveSpreadsheet(), tz = ss.getSpreadsheetTimeZone();
  var hs = ss.getSheetByName('이동수리이력'), mc = moveCols_(hs);
  return rows_(hs, Math.max(7, mc.furn, mc.shelf), 1000)
    .filter(function (r) { return String(r[1]) === String(id); })
    .map(function (r) { return { date: (r[0] instanceof Date) ? Utilities.formatDate(r[0], tz, 'yyyy-MM-dd') : String(r[0]), kind: String(r[3]), to: String(r[4]), spot: mc.furn ? spotText_(r[mc.furn - 1], r[mc.shelf - 1]) : '', memo: String(r[5]), by: String(r[6]) }; })
    .sort(function (a, b) { return a.date < b.date ? 1 : (a.date > b.date ? -1 : 0); })
    .slice(0, 30);
}

// 교사용: 방 하나의 이번 주(월~금) 시간표 = 정규 수업 + 방과후·돌봄 + 그 주 교사 신청
function getRoomTimetable(code, room, dateStr) {
  auth_(code);
  var ss = SpreadsheetApp.getActiveSpreadsheet(), tz = ss.getSpreadsheetTimeZone();
  var periods = periodsInfo_(ss), names = periods.map(function (p) { return p.name; });
  var q = String(dateStr).split('-'), base = new Date(Date.UTC(+q[0], +q[1] - 1, +q[2])), dow = (base.getUTCDay() + 6) % 7, days = [];
  for (var i = 0; i < 5; i++) {
    var d = new Date(base.getTime() + (i - dow) * 86400000);
    days.push(d.getUTCFullYear() + '-' + ('0' + (d.getUTCMonth() + 1)).slice(-2) + '-' + ('0' + d.getUTCDate()).slice(-2));
  }
  var grid = names.map(function () { return [null, null, null, null, null]; });
  fixed_(ss).forEach(function (f) {
    if (f.room !== room) return;
    var di = DAYS_.indexOf(f.day), pi = names.indexOf(f.period);
    if (di < 0 || di > 4 || pi < 0) return;
    grid[pi][di] = { kind: /^방과후/.test(f.label) ? 'program' : 'regular', text: f.label.replace(/^(정규|방과후)\s*/, '').replace(/^(맞춤형|선택형)\s*/, '') };
  });
  bookingRows_(ss).forEach(function (r) {
    if (String(r[4]) !== room || !(r[1] instanceof Date)) return;
    var di = days.indexOf(dayStr_(r[1], tz)), pi = names.indexOf(String(r[3]));
    if (di >= 0 && pi >= 0) grid[pi][di] = { kind: 'booking', text: String(r[5]) + (r[6] ? ' ' + r[6] : '') };
  });
  return { periods: periods.map(function (p) { return { name: p.name, time: p.time }; }), days: days, grid: grid };
}

// ===================== 교직원 PIN · 기물 대여 · 내 신청 · 관리자 =====================
// 사람 구분: 접근 코드 + 신청자 명단(설정 H열) + 개인 PIN(4~8자리 숫자). PIN은 salt+SHA-256 해시만 '교직원PIN' 시트(숨김)에 저장한다.
// PIN이 필요한 일: 기물 대여 신청·반납·취소, 내 신청 조회, 공간 신청 취소. (공간 신청 자체는 PIN 없이 가능)
// 관리자: 스크립트 속성 ADMIN_CODE 를 설정해야 관리자 기능이 열린다. 시트에서 상태 칸을 직접 고치는 것도 같은 효과.

function sha_(s) {
  return Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, s, Utilities.Charset.UTF_8)
    .map(function (b) { return ('0' + ((b < 0 ? b + 256 : b)).toString(16)).slice(-2); }).join('');
}
function pinSheet_(ss) {
  var sh = ss.getSheetByName('교직원PIN');
  if (!sh) { sh = ss.insertSheet('교직원PIN'); sh.appendRow(['이름', 'salt', 'hash', '정한 날']); try { sh.hideSheet(); } catch (e) {} }
  return sh;
}
function pinRec_(ss, who) {
  var sh = pinSheet_(ss), last = sh.getLastRow(), n = norm_(who);
  if (last < 2) return null;
  var rows = sh.getRange(2, 1, last - 1, 3).getValues();
  for (var i = 0; i < rows.length; i++) if (norm_(rows[i][0]) === n) return { row: i + 2, salt: String(rows[i][1]), hash: String(rows[i][2]) };
  return null;
}
// 시도 제한: 같은 이름으로 10분에 5번 틀리면 잠깐 막는다
function pinCheck_(ss, who, pin) {
  var cache = CacheService.getScriptCache(), key = 'pinfail:' + norm_(who), fails = Number(cache.get(key) || 0);
  if (fails >= 5) return { ok: false, msg: 'PIN을 여러 번 틀려서 10분 동안 잠겼어요. 잠시 뒤에 다시 해 주세요.' };
  var rec = pinRec_(ss, who);
  if (!rec) return { ok: false, msg: 'PIN이 아직 없어요. 먼저 "내 신청"에서 PIN을 정해 주세요.' };
  if (sha_(rec.salt + ':' + String(pin)) !== rec.hash) { cache.put(key, String(fails + 1), 600); return { ok: false, msg: 'PIN이 맞지 않아요.' }; }
  cache.remove(key);
  return { ok: true };
}
function inPeople_(ss, who) { var pp = people_(ss); return !pp.length || pp.map(norm_).indexOf(norm_(who)) >= 0; }

function hasPin(code, who) { auth_(code); return { has: !!pinRec_(SpreadsheetApp.getActiveSpreadsheet(), who) }; }

function setPin(code, who, pin, oldPin) {
  auth_(code);
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var ss = SpreadsheetApp.getActiveSpreadsheet(); who = String(who || '').trim();
    if (!who) return { ok: false, msg: '이름을 골라 주세요.' };
    if (!inPeople_(ss, who)) return { ok: false, msg: '신청자 명단에 없는 이름이에요. 관리자에게 명단 추가를 요청해 주세요.' };
    if (!/^\d{4,8}$/.test(String(pin))) return { ok: false, msg: 'PIN은 숫자 4~8자리로 정해 주세요.' };
    var rec = pinRec_(ss, who), salt = Utilities.getUuid(), hash = sha_(salt + ':' + String(pin)), sh = pinSheet_(ss);
    if (rec) {
      var chk = pinCheck_(ss, who, oldPin); if (!chk.ok) return { ok: false, msg: chk.msg.replace('PIN이 맞지 않아요.', '기존 PIN이 맞지 않아요. 잊으셨다면 관리자에게 초기화를 요청하세요.') };
      sh.getRange(rec.row, 2, 1, 3).setValues([[salt, hash, new Date()]]);
    } else sh.appendRow([who, salt, hash, new Date()]);
    return { ok: true };
  } finally { lock.releaseLock(); }
}

// ---- 기물 대여 ----
function loanSheet_(ss) {
  var sh = ss.getSheetByName('대여신청');
  if (!sh) { sh = ss.insertSheet('대여신청'); sh.appendRow(['신청번호', '신청일시', '관리번호', '품명', '수량', '신청자', '대여일', '반납예정일', '사용 목적', '상태', '반납일', '비고']); }
  return sh;
}
function ds_(v, tz) { return (v instanceof Date) ? dayStr_(v, tz) : String(v || ''); }
function loanRows_(ss, tz) {
  var sh = loanSheet_(ss), last = sh.getLastRow(); if (last < 2) return [];
  var n = Math.min(last - 1, 3000), start = last - n + 1;
  return sh.getRange(start, 1, n, 12).getValues().map(function (r, i) {
    return { row: start + i, id: String(r[0]), item: String(r[2]), name: String(r[3]), qty: Number(r[4]) || 0, who: String(r[5]), start: ds_(r[6], tz), due: ds_(r[7], tz), purpose: String(r[8]), status: String(r[9]), returned: ds_(r[10], tz), note: String(r[11]) };
  }).filter(function (l) { return l.id !== ''; });
}
function itemOf_(ss, id) {
  var rows = rows_(ss.getSheetByName('기물대장'), 12, 1000);
  for (var i = 0; i < rows.length; i++) if (String(rows[i][0]) === String(id)) return { id: String(rows[i][0]), name: String(rows[i][1]), cat: String(rows[i][2]), qty: Number(rows[i][4]) || 0, status: String(rows[i][10]), loc: String(rows[i][8]) };
  return null;
}
function lendable_(ss, it) {
  if (it.status !== '양호') return { ok: false, why: '상태가 "' + it.status + '"이라 지금은 빌릴 수 없어요.' };
  var cats = lendableCats_(ss);
  if (cats.length && cats.indexOf(it.cat) < 0) return { ok: false, why: '"' + it.cat + '" 분류는 대여 대상이 아니에요.' };
  return { ok: true };
}
function reserved_(loans, itemId, start, due, exceptId, today) {
  var t = 0;
  loans.forEach(function (l) { if (l.item === itemId && l.id !== exceptId && (l.status === '승인대기' || l.status === '승인') && (l.status === '승인' && l.due < today || !(l.due < start || due < l.start))) t += l.qty; });
  return t;
}
function daysBetween_(a, b) { var p = a.split('-'), q = b.split('-'); return Math.round((Date.UTC(+q[0], +q[1] - 1, +q[2]) - Date.UTC(+p[0], +p[1] - 1, +p[2])) / 86400000); }

// 물건 하나의 대여 현황 (교사 화면의 물품 상세에서 사용)
function getItemLoans(code, id) {
  auth_(code);
  var ss = SpreadsheetApp.getActiveSpreadsheet(), tz = ss.getSpreadsheetTimeZone(), today = dayStr_(new Date(), tz), it = itemOf_(ss, id);
  if (!it) return { lendable: false, why: '물품을 찾을 수 없어요.', total: 0, loans: [] };
  var ld = lendable_(ss, it);
  return { lendable: ld.ok, why: ld.why || '', total: it.qty, today: today,
    loans: loanRows_(ss, tz).filter(function (l) { return l.item === it.id && (l.status === '승인대기' || l.status === '승인') && (l.due >= today || l.status === '승인'); })
      .map(function (l) { return { id: l.id, who: l.who, qty: l.qty, start: l.start, due: l.due, status: l.status, overdue: l.status === '승인' && l.due < today }; }) };
}

// 웹앱(이름+PIN)과 카톡 챗봇(연결된 카톡 계정)이 같은 규칙을 쓰도록 본인 확인과 실제 처리를 나눈다.
// 아래의 ...As_ 함수는 본인 확인이 끝난 뒤 스크립트 잠금을 잡은 상태에서만 부른다.
function requestLoan(code, p) {
  auth_(code);
  p = p || {};
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var ss = SpreadsheetApp.getActiveSpreadsheet(), who = String(p.who || '').trim();
    if (!who) return { ok: false, msg: '이름을 골라 주세요.' };
    if (!inPeople_(ss, who)) return { ok: false, msg: '신청자 명단에 없는 이름이에요.' };
    var chk = pinCheck_(ss, who, p.pin); if (!chk.ok) return chk;
    return requestLoanAs_(ss, who, p);
  } finally { lock.releaseLock(); }
}
function requestLoanAs_(ss, who, p) {
  var tz = ss.getSpreadsheetTimeZone(), today = dayStr_(new Date(), tz);
  var it = itemOf_(ss, p.id); if (!it) return { ok: false, msg: '물품을 찾을 수 없어요.' };
  var ld = lendable_(ss, it); if (!ld.ok) return { ok: false, msg: ld.why };
  var qty = Math.floor(Number(p.qty)), start = String(p.start || ''), due = String(p.due || '');
  if (!(qty >= 1)) return { ok: false, msg: '수량을 1개 이상으로 적어 주세요.' };
  if (!validDay_(start) || !validDay_(due)) return { ok: false, msg: '대여일과 반납예정일을 골라 주세요.' };
  if (start < today) return { ok: false, msg: '지난 날짜는 신청할 수 없어요.' };
  if (due < start) return { ok: false, msg: '반납예정일은 대여일 이후여야 해요.' };
  if (daysBetween_(start, due) > 30) return { ok: false, msg: '한 번에 30일까지만 빌릴 수 있어요.' };
  var loans = loanRows_(ss, tz), avail = it.qty - reserved_(loans, it.id, start, due, '', today);
  if (qty > avail) return { ok: false, msg: '그 기간에 빌릴 수 있는 수량은 ' + Math.max(0, avail) + '개예요. (전체 ' + it.qty + '개)' };
  var seq = 0; loans.forEach(function (l) { var m = /^R(\d+)$/.exec(l.id); if (m) seq = Math.max(seq, Number(m[1])); });
  var id = 'R' + ('000' + (seq + 1)).slice(-4), sh = loanSheet_(ss), s = start.split('-'), d = due.split('-');
  sh.appendRow([id, new Date(), it.id, it.name, qty, who, new Date(+s[0], +s[1] - 1, +s[2]), new Date(+d[0], +d[1] - 1, +d[2]), String(p.purpose || '').trim().slice(0, 40), '승인', '', '']);
  var r = sh.getLastRow(); sh.getRange(r, 2).setNumberFormat('yyyy-mm-dd hh:mm'); sh.getRange(r, 7, 1, 2).setNumberFormat('yyyy-mm-dd');
  return { ok: true, id: id, status: '승인', left: avail - qty, name: it.name, qty: qty, start: start, due: due };
}

function loanOfMine_(ss, tz, id, who) {
  var l = loanRows_(ss, tz).filter(function (x) { return x.id === String(id); })[0];
  if (!l) return { err: '신청 내역을 찾을 수 없어요.' };
  if (norm_(l.who) !== norm_(who)) return { err: '내 신청이 아니에요.' };
  return { loan: l };
}
function setLoan_(ss, row, status, returned) {
  var sh = loanSheet_(ss); sh.getRange(row, 10).setValue(status);
  if (returned) { sh.getRange(row, 11).setValue(returned); sh.getRange(row, 11).setNumberFormat('yyyy-mm-dd'); }
}
function returnLoan(code, id, who, pin) {
  auth_(code);
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var ss = SpreadsheetApp.getActiveSpreadsheet(), chk = pinCheck_(ss, who, pin); if (!chk.ok) return chk;
    return returnLoanAs_(ss, id, who);
  } finally { lock.releaseLock(); }
}
function returnLoanAs_(ss, id, who) {
  var m = loanOfMine_(ss, ss.getSpreadsheetTimeZone(), id, who); if (m.err) return { ok: false, msg: m.err };
  if (m.loan.status !== '승인') return { ok: false, msg: '지금 상태("' + m.loan.status + '")에서는 반납 처리를 할 수 없어요.' };
  setLoan_(ss, m.loan.row, '반납완료', new Date()); return { ok: true, loan: m.loan };
}
function cancelLoan(code, id, who, pin) {
  auth_(code);
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var ss = SpreadsheetApp.getActiveSpreadsheet(), chk = pinCheck_(ss, who, pin); if (!chk.ok) return chk;
    return cancelLoanAs_(ss, id, who);
  } finally { lock.releaseLock(); }
}
function cancelLoanAs_(ss, id, who) {
  var tz = ss.getSpreadsheetTimeZone(), today = dayStr_(new Date(), tz);
  var m = loanOfMine_(ss, tz, id, who); if (m.err) return { ok: false, msg: m.err };
  var l = m.loan;
  if (!(l.status === '승인대기' || (l.status === '승인' && l.start > today))) return { ok: false, msg: '이미 시작된 대여는 취소할 수 없어요. 반납 처리를 해 주세요.' };
  setLoan_(ss, l.row, '취소'); return { ok: true, loan: l };
}

// 내 신청 내역: 대여(진행 중 + 최근) + 앞으로의 공간 신청
function myRequests(code, who, pin) {
  auth_(code);
  var ss = SpreadsheetApp.getActiveSpreadsheet(), chk = pinCheck_(ss, who, pin);
  if (!chk.ok) return chk;
  return myRequestsAs_(ss, who);
}
function myRequestsAs_(ss, who) {
  var tz = ss.getSpreadsheetTimeZone(), today = dayStr_(new Date(), tz), n = norm_(who);
  var loans = loanRows_(ss, tz).filter(function (l) { return norm_(l.who) === n && (l.status === '승인대기' || l.status === '승인' || (l.status === '반납완료' && l.returned >= dayStr_(new Date(Date.now() - 14 * 86400000), tz))); })
    .map(function (l) { return { id: l.id, name: l.name, qty: l.qty, start: l.start, due: l.due, status: l.status, overdue: l.status === '승인' && l.due < today }; });
  var sh = ss.getSheetByName('사용신청'), spaces = [];
  if (sh && sh.getLastRow() >= 2) {
    rows_(sh, 11, 500).forEach(function (r, i) {
      if (!(r[1] instanceof Date) || norm_(r[5]) !== n || r[10] === '반려' || r[10] === '취소') return;
      var d = dayStr_(r[1], tz); if (d < today) return;
      spaces.push({ row: i + 2, date: d, period: String(r[3]), space: String(r[4]), purpose: String(r[6]), status: r[10] === '승인대기' ? '승인대기' : '확정' });
    });
  }
  return { ok: true, loans: loans, spaces: spaces };
}
function cancelMySpace(code, who, pin, row) {
  auth_(code);
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var ss = SpreadsheetApp.getActiveSpreadsheet(), chk = pinCheck_(ss, who, pin); if (!chk.ok) return chk;
    return cancelMySpaceAs_(ss, who, row);
  } finally { lock.releaseLock(); }
}
function cancelMySpaceAs_(ss, who, row) {
  var tz = ss.getSpreadsheetTimeZone(), today = dayStr_(new Date(), tz);
  row = Number(row);
  var sh = ss.getSheetByName('사용신청');
  if (!(row >= 2) || row > sh.getLastRow()) return { ok: false, msg: '신청 번호가 올바르지 않아요.' };
  var r = sh.getRange(row, 1, 1, 11).getValues()[0];
  if (!(r[1] instanceof Date) || norm_(r[5]) !== norm_(who) || r[10] === '취소' || r[10] === '반려') return { ok: false, msg: '내 신청이 아니에요.' };
  if (dayStr_(r[1], tz) < today) return { ok: false, msg: '지난 신청은 취소할 수 없어요.' };
  sh.getRange(row, 11).setValue('취소'); return { ok: true, date: dayStr_(r[1], tz), period: String(r[3]), space: String(r[4]) };
}

// ---- 관리자 ----
function adminAuth_(code) {
  var p = PropertiesService.getScriptProperties().getProperty('ADMIN_CODE');
  if (!p) throw new Error('관리자 코드가 설정되지 않았어요. (스크립트 속성 ADMIN_CODE)');
  if (String(code) !== String(p)) throw new Error('관리자 코드가 올바르지 않습니다.');
}
function adminSummary(code) {
  adminAuth_(code);
  var ss = SpreadsheetApp.getActiveSpreadsheet(), tz = ss.getSpreadsheetTimeZone(), today = dayStr_(new Date(), tz), pendingSpace = [];
  var sh = ss.getSheetByName('사용신청');
  if (sh && sh.getLastRow() >= 2) rows_(sh, 11, 500).forEach(function (r, i) {
    if (r[10] === '승인대기' && r[1] instanceof Date) pendingSpace.push({ row: i + 2, date: dayStr_(r[1], tz), period: String(r[3]), space: String(r[4]), who: String(r[5]), purpose: String(r[6]) });
  });
  var loans = loanRows_(ss, tz), brief = function (l) { return { id: l.id, name: l.name, qty: l.qty, who: l.who, start: l.start, due: l.due, status: l.status, purpose: l.purpose }; };
  var out = loans.filter(function (l) { return l.status === '승인'; });
  return { ok: true, today: today, pendingSpace: pendingSpace,
    pendingLoans: loans.filter(function (l) { return l.status === '승인대기'; }).map(brief),
    active: out.filter(function (l) { return l.start <= today; }).map(brief),
    dueToday: out.filter(function (l) { return l.due === today; }).map(brief),
    overdue: out.filter(function (l) { return l.due < today; }).map(brief),
    upcoming: out.filter(function (l) { return l.start > today; }).map(brief) };
}
function adminSetStatus(code, kind, key, status) {
  adminAuth_(code);
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var ss = SpreadsheetApp.getActiveSpreadsheet(), tz = ss.getSpreadsheetTimeZone();
    if (kind === 'space') {
      if (['확정', '반려'].indexOf(status) < 0) return { ok: false, msg: '알 수 없는 처리예요.' };
      ss.getSheetByName('사용신청').getRange(Number(key), 11).setValue(status); return { ok: true };
    }
    if (kind === 'loan') {
      if (['승인', '반려', '반납완료', '취소'].indexOf(status) < 0) return { ok: false, msg: '알 수 없는 처리예요.' };
      var l = loanRows_(ss, tz).filter(function (x) { return x.id === String(key); })[0];
      if (!l) return { ok: false, msg: '신청 내역을 찾을 수 없어요.' };
      setLoan_(ss, l.row, status, status === '반납완료' ? new Date() : null); return { ok: true };
    }
    return { ok: false, msg: '알 수 없는 종류예요.' };
  } finally { lock.releaseLock(); }
}
function adminResetPin(code, who) {
  adminAuth_(code);
  var ss = SpreadsheetApp.getActiveSpreadsheet(), rec = pinRec_(ss, who);
  if (!rec) return { ok: false, msg: '그 이름의 PIN 기록이 없어요.' };
  pinSheet_(ss).getRange(rec.row, 1, 1, 4).clearContent(); return { ok: true };
}

// ===================== 반납 알림 · 대여 통계 =====================
// 반납 알림: ① 웹앱을 열면 내 이름 기준으로 '내일까지 반납'(또는 연체) 배너를 보여 준다(dueSoon).
//           ② (선택) 설정 시트 L열에 교직원 이메일을 적어 두고 Apps Script 트리거에 sendDueReminders 를 매일 아침으로 걸면 메일로도 알려 준다.

function dueSoon(code, who) {
  auth_(code);
  var ss = SpreadsheetApp.getActiveSpreadsheet(), tz = ss.getSpreadsheetTimeZone(), n = norm_(who);
  var today = dayStr_(new Date(), tz), tomorrow = dayStr_(new Date(new Date().getTime() + 86400000), tz);
  if (!n) return { today: today, loans: [] };
  return { today: today, loans: loanRows_(ss, tz).filter(function (l) { return norm_(l.who) === n && l.status === '승인' && l.due <= tomorrow; })
    .map(function (l) { return { id: l.id, name: l.name, qty: l.qty, due: l.due, overdue: l.due < today, isToday: l.due === today }; }) };
}

// 설정 시트: H열 = 이름, L열 = 이메일(같은 줄)
function emailOf_(ss, who) {
  var sh = ss.getSheetByName('설정'); if (!sh || sh.getLastRow() < 2) return '';
  var rows = sh.getRange(2, 8, Math.min(sh.getLastRow() - 1, 200), 5).getValues(), n = norm_(who);
  for (var i = 0; i < rows.length; i++) if (norm_(rows[i][0]) === n) return String(rows[i][4] || '').trim();
  return '';
}

// 트리거용: 내일까지 반납해야 하거나 기한이 지난 대여를 사람별로 묶어 메일 한 통씩 보낸다. 이메일이 없는 사람은 건너뛴다.
function sendDueReminders() {
  var ss = SpreadsheetApp.getActiveSpreadsheet(), tz = ss.getSpreadsheetTimeZone();
  var today = dayStr_(new Date(), tz), tomorrow = dayStr_(new Date(new Date().getTime() + 86400000), tz), by = {}, sent = 0;
  loanRows_(ss, tz).forEach(function (l) { if (l.status === '승인' && l.due <= tomorrow) (by[l.who] = by[l.who] || []).push(l); });
  Object.keys(by).forEach(function (w) {
    var to = emailOf_(ss, w); if (!to) return;
    var lines = by[w].map(function (l) { return '- ' + l.name + ' ×' + l.qty + ' (반납 예정 ' + l.due + (l.due < today ? ' · 기한이 지났어요' : (l.due === today ? ' · 오늘' : ' · 내일')) + ')'; });
    MailApp.sendEmail(to, '[기물 반납 알림] 반납할 물건이 있어요', w + ' 선생님,\n\n반납해야 할 물건이 있어요.\n' + lines.join('\n') + '\n\n웹앱의 "내 신청"에서 반납 처리를 해 주세요.');
    sent++;
  });
  return sent;
}

// 관리자 통계: 최근 30일 대여·공간 신청, 월별 추이(6개월), 많이 빌린 물품·교사 TOP5
function adminStats(code) {
  adminAuth_(code);
  var ss = SpreadsheetApp.getActiveSpreadsheet(), tz = ss.getSpreadsheetTimeZone();
  var now = new Date(), today = dayStr_(now, tz), since = dayStr_(new Date(now.getTime() - 30 * 86400000), tz);
  var loans = loanRows_(ss, tz).filter(function (l) { return l.status !== '취소' && l.status !== '반려'; });
  var recent = loans.filter(function (l) { return l.start >= since; });
  var top = function (arr, key) {
    var m = {}; arr.forEach(function (l) { m[l[key]] = (m[l[key]] || 0) + 1; });
    return Object.keys(m).map(function (k) { return { name: k, n: m[k] }; }).sort(function (a, b) { return b.n - a.n; }).slice(0, 5);
  };
  var months = [], y = Number(today.slice(0, 4)), mo = Number(today.slice(5, 7));
  for (var i = 5; i >= 0; i--) {
    var yy = y, mm = mo - i; while (mm < 1) { mm += 12; yy--; }
    var key = yy + '-' + ('0' + mm).slice(-2);
    months.push({ m: key, n: loans.filter(function (l) { return l.start.slice(0, 7) === key; }).length });
  }
  var days = 0; loans.forEach(function (l) { days += Math.max(1, daysBetween_(l.start, l.due) + 1); });
  var sp = { total: 0, pending: 0, rejected: 0, cancelled: 0 }, spaceCount = {};
  var sh = ss.getSheetByName('사용신청');
  if (sh && sh.getLastRow() >= 2) rows_(sh, 11, 500).forEach(function (r) {
    if (!(r[1] instanceof Date)) return;
    var d = dayStr_(r[1], tz); if (d < since || d > today) return;
    if (r[10] === '반려') { sp.rejected++; return; } if (r[10] === '취소') { sp.cancelled++; return; }
    sp.total++; if (r[10] === '승인대기') sp.pending++; spaceCount[String(r[4])] = (spaceCount[String(r[4])] || 0) + 1;
  });
  return { ok: true, loans30: recent.length, qty30: recent.reduce(function (t, l) { return t + l.qty; }, 0),
    overdueNow: loans.filter(function (l) { return l.status === '승인' && l.due < today; }).length,
    avgDays: loans.length ? Math.round(days / loans.length * 10) / 10 : 0,
    topItems: top(recent, 'name'), topWho: top(recent, 'who'), months: months,
    spaces: { total: sp.total, pending: sp.pending, rejected: sp.rejected, cancelled: sp.cancelled, top: Object.keys(spaceCount).map(function (k) { return { name: k, n: spaceCount[k] }; }).sort(function (a, b) { return b.n - a.n; }).slice(0, 5) } };
}

// ===================== 물품 사진 · 보관 자리 =====================
// 사진은 드라이브의 비공개 폴더 '학교 물품 사진'에 두고, 기물대장 '사진' 칸에는 그 주소만 적는다.
// 웹앱은 공개 링크를 만들지 않는다. 접근 코드를 확인한 서버가 사진을 읽어 화면으로 직접 보낸다.
// 넣기·고치기·옮기기는 관리자 코드가 있어야 한다. 새 칸은 열 번호가 아니라 머리글로 찾으므로 기존 열 순서를 바꾸지 않는다.
// 쓰기 전에 한 번: Apps Script 편집기에서 setupPhotos 를 골라 ▶ 실행한다(여러 번 눌러도 괜찮다).
var PHOTO_HEAD_ = ['최초 가구', '최초 칸', '사진', '현재 자리(자동)', '이동 줄(자동)'];
var MOVE_HEAD_ = ['이동 후 가구', '이동 후 칸'];
var NONAME_ = '이름 없음', PHOTO_MAX_ = 5, LEDGER_END_ = 1000;

function headCol_(sh, title) {
  if (!sh || sh.getLastColumn() < 1) return 0;
  return sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0].map(function (v) { return String(v).trim(); }).indexOf(title) + 1;
}
function photoCols_(sh) {
  return { furn: headCol_(sh, PHOTO_HEAD_[0]), shelf: headCol_(sh, PHOTO_HEAD_[1]), photo: headCol_(sh, PHOTO_HEAD_[2]), spot: headCol_(sh, PHOTO_HEAD_[3]), move: headCol_(sh, PHOTO_HEAD_[4]) };
}
function moveCols_(sh) { return { furn: headCol_(sh, MOVE_HEAD_[0]), shelf: headCol_(sh, MOVE_HEAD_[1]) }; }
function spotText_(furn, shelf) { return [furn, shelf].map(function (v) { return String(v == null ? '' : v).trim(); }).filter(function (v) { return v; }).join(' · '); }
function fileIds_(cell) { return (String(cell || '').match(/[-\w]{25,}/g) || []).slice(0, PHOTO_MAX_); }
function fileUrl_(id) { return 'https://drive.google.com/file/d/' + id + '/view'; }
// 칸에 넣을 글: 길이를 자르고, '='로 시작하는 글이 수식이 되지 않게 한다
function text_(v, n) { var t = String(v == null ? '' : v).trim().slice(0, n || 40); return /^[=+]/.test(t) ? "'" + t : t; }
function colA1_(n) { var s = ''; while (n > 0) { var m = (n - 1) % 26; s = String.fromCharCode(65 + m) + s; n = (n - m - 1) / 26; } return s; }

// 이미 쓰는 시트에 사진·자리 칸을 더하고 사진 폴더를 만든다. 기존 칸과 수식은 고치지 않는다.
function setupPhotos() {
  var ss = SpreadsheetApp.getActiveSpreadsheet(), al = ss.getSheetByName('기물대장'), hs = ss.getSheetByName('이동수리이력');
  if (!al || !hs) throw new Error('기물대장과 이동수리이력 시트가 있어야 해요.');
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var had = function (sh, heads) {
      var n = heads.filter(function (h) { return headCol_(sh, h); }).length;
      if (n && n < heads.length) throw new Error('"' + sh.getName() + '" 시트에 ' + heads.join(', ') + ' 가운데 일부만 있어요. 머리글을 확인해 주세요.');
      return n > 0;
    };
    var hadMove = had(hs, MOVE_HEAD_), hadItem = had(al, PHOTO_HEAD_);
    if (!hadMove) addHeads_(hs, moveStart_(hs), MOVE_HEAD_);
    if (!hadItem) {
      var at = al.getLastColumn() + 1; addHeads_(al, at, PHOTO_HEAD_);
      al.getRange(2, at, LEDGER_END_ - 1, 2).setNumberFormat('@');
      var mc = moveCols_(hs), f = []; for (var r = 2; r <= LEDGER_END_; r++) f.push(spotFormulas_(r, at, mc));
      al.getRange(2, at + 3, f.length, 2).setFormulas(f);
    }
    var mv = moveCols_(hs); hs.getRange(2, mv.furn, LEDGER_END_ - 1, 1).setNumberFormat('@'); hs.getRange(2, mv.shelf, LEDGER_END_ - 1, 1).setNumberFormat('@');
    var folder = photoFolder_(true), P = PropertiesService.getScriptProperties();
    var msg = '준비됐어요. 사진 폴더: ' + folder.getName() + (P.getProperty('ACCESS_CODE') && P.getProperty('ADMIN_CODE') ? '' : ' / 스크립트 속성 ACCESS_CODE 와 ADMIN_CODE 를 정해야 사진을 쓸 수 있어요.');
    if (typeof Logger !== 'undefined') Logger.log(msg);
    return msg;
  } finally { lock.releaseLock(); }
}
// 이동수리이력은 G열까지가 표이고 I1 에 안내 글이 있다. 표 바로 옆(H·I)이 비어 있으면 안내 글을 K1 로 옮기고 거기에, 아니면 맨 뒤에 붙인다.
function moveStart_(hs) {
  var last = Math.max(hs.getLastRow(), 2), w = Math.min(2, hs.getMaxColumns() - 7);
  if (w < 1) return 8;
  var v = hs.getRange(1, 8, last, w).getValues(), note = w > 1 ? String(v[0][1]) : '';
  var empty = v[0][0] === '' && (note === '' || note.charAt(0) === '※') && v.slice(1).every(function (r) { return r.join('') === ''; });
  if (!empty) return hs.getLastColumn() + 1;
  if (note) {
    var to = Math.max(11, hs.getLastColumn() + 2); if (to > hs.getMaxColumns()) hs.insertColumnsAfter(hs.getMaxColumns(), to - hs.getMaxColumns());
    hs.getRange(1, to).setValue(note); hs.getRange(1, 9).clearContent();
  }
  return 8;
}
function addHeads_(sh, at, heads) {
  var need = at + heads.length - 1 - sh.getMaxColumns(); if (need > 0) sh.insertColumnsAfter(sh.getMaxColumns(), need);
  var rg = sh.getRange(1, at, 1, heads.length); sh.getRange(1, 1).copyTo(rg, { formatOnly: true }); rg.setValues([heads]);
}
// 현재 자리 = 마지막 이동 줄이 있으면 거기 적힌 가구·칸, 없으면 최초 가구·칸. (다른 방으로 옮기면서 가구·칸을 안 적으면 빈칸이 되어 옛 자리가 남지 않는다)
function spotFormulas_(r, at, mc) {
  var H = '이동수리이력', c = function (n) { return colA1_(n) + r; }, F = c(at), S = c(at + 1), M = c(at + 4);
  var col = function (n) { var L = colA1_(n); return H + '!$' + L + '$2:$' + L + '$1000'; };
  var join = function (a, b) { return a + '&IF(AND(' + a + '<>"",' + b + '<>"")," · ","")&' + b; };
  return ['=IF(A' + r + '="","",IF(' + M + '=0,' + join(F, S) + ',' + join('INDEX(' + col(mc.furn) + ',' + M + ')', 'INDEX(' + col(mc.shelf) + ',' + M + ')') + '))',
    '=IF(A' + r + '="","",SUMPRODUCT(MAX((' + H + '!$B$2:$B$1000=A' + r + ')*(' + H + '!$E$2:$E$1000<>"")*(ROW(' + H + '!$E$2:$E$1000)-1))))'];
}

function photoFolder_(make) {
  var P = PropertiesService.getScriptProperties(), id = P.getProperty('PHOTO_FOLDER_ID');
  if (id) { try { var f = DriveApp.getFolderById(id); if (!f.isTrashed()) return f; } catch (e) {} }
  if (!make) throw new Error('사진 폴더를 찾지 못했어요. Apps Script에서 setupPhotos 를 한 번 실행해 주세요.');
  var nf = DriveApp.createFolder('학교 물품 사진'); P.setProperty('PHOTO_FOLDER_ID', nf.getId()); return nf;   // 새 폴더는 만든 사람만 볼 수 있다
}
// 사진은 접근 코드를 정한 학교에서만 보낸다. 코드가 없으면 주소를 아는 누구나 볼 수 있게 되므로 닫아 둔다.
function photoAuth_(code) {
  if (!PropertiesService.getScriptProperties().getProperty('ACCESS_CODE')) throw new Error('사진은 접근 코드(스크립트 속성 ACCESS_CODE)를 정한 뒤에 볼 수 있어요.');
  auth_(code);
}
// 물품 사진 하나를 읽는다. 관리번호로만 찾고, 사진 폴더 안의 그림만 보낸다(시트에 다른 파일 주소가 적혀 있어도 새지 않게).
function photoFile_(fid) {
  var f; try { f = DriveApp.getFileById(fid); } catch (e) { return null; }
  if (f.isTrashed() || String(f.getMimeType()).indexOf('image/') !== 0) return null;
  var home = photoFolder_().getId(), ps = f.getParents();
  while (ps.hasNext()) if (ps.next().getId() === home) return f;
  return null;
}
function blobUri_(b) { return 'data:' + b.getContentType() + ';base64,' + Utilities.base64Encode(b.getBytes()); }
function photoIdsOf_(ss, ids) {
  var sh = ss.getSheetByName('기물대장'), c = photoCols_(sh), want = {}, out = {};
  if (!c.photo) return out;
  ids.forEach(function (i) { want[String(i)] = 1; });
  rows_(sh, c.photo, LEDGER_END_).forEach(function (r) { if (want[String(r[0])]) out[String(r[0])] = fileIds_(r[c.photo - 1]); });
  return out;
}
// 목록용 작은 사진(대표 1장씩, 한 번에 12개까지)
function getItemPhotos(code, ids) {
  photoAuth_(code);
  ids = (ids || []).slice(0, 12);
  var map = photoIdsOf_(SpreadsheetApp.getActiveSpreadsheet(), ids), cache = CacheService.getScriptCache(), out = {};
  ids.forEach(function (id) {
    var fid = (map[id] || [])[0]; out[id] = ''; if (!fid) return;
    var hit = cache.get('th:' + fid); if (hit) { out[id] = hit; return; }
    var f = photoFile_(fid); if (!f) return;
    var b = f.getThumbnail() || (f.getSize() < 600000 ? f.getBlob() : null); if (!b) return;
    out[id] = blobUri_(b); cacheThumb_(fid, out[id]);
  });
  return out;
}
function cacheThumb_(fid, uri) { if (uri.length < 95000) CacheService.getScriptCache().put('th:' + fid, uri, 21600); }
// 물품 하나의 큰 사진 (n번째)
function getItemPhoto(code, id, n) {
  photoAuth_(code);
  var fids = photoIdsOf_(SpreadsheetApp.getActiveSpreadsheet(), [id])[String(id)] || [], f = photoFile_(fids[Number(n) || 0]);
  if (!f) return { ok: false, total: fids.length, msg: '사진을 찾지 못했어요. 드라이브에서 지웠거나 옮겼을 수 있어요.' };
  var b = f.getSize() < 6000000 ? f.getBlob() : f.getThumbnail();
  return b ? { ok: true, total: fids.length, src: blobUri_(b) } : { ok: false, total: fids.length, msg: '사진이 너무 커서 열지 못했어요.' };
}

// ---- 넣기 · 고치기 · 옮기기 (관리자 코드) ----
function photoReady(code) {
  adminAuth_(code);
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  if (!photoCols_(ss.getSheetByName('기물대장')).photo || !moveCols_(ss.getSheetByName('이동수리이력')).furn) return { ok: false, msg: '시트에 사진·자리 칸이 아직 없어요. Apps Script에서 setupPhotos 를 한 번 실행해 주세요.' };
  if (!PropertiesService.getScriptProperties().getProperty('ACCESS_CODE')) return { ok: false, msg: '먼저 접근 코드(스크립트 속성 ACCESS_CODE)를 정해 주세요. 코드가 없으면 주소를 아는 누구나 사진을 볼 수 있어요.' };
  try { photoFolder_(); } catch (e) { return { ok: false, msg: e.message }; }
  return { ok: true };
}
function jpegBlob_(uri, max) {
  var m = /^data:image\/jpeg;base64,(\/9j\/[A-Za-z0-9+\/=]+)$/.exec(String(uri || ''));
  return (m && m[1].length <= max) ? Utilities.newBlob(Utilities.base64Decode(m[1]), 'image/jpeg') : null;
}
function ledgerRow_(sh, id) {
  if (!String(id || '')) return 0;
  var v = rows_(sh, 1, LEDGER_END_); for (var i = 0; i < v.length; i++) if (String(v[i][0]) === String(id)) return i + 2;
  return 0;
}
// 사진 한 장 = 물품 한 줄. p.id 가 있으면 그 물품에 사진을 더한다. p.key 는 같은 사진이 두 번 들어가지 않게 하는 표.
function addItemPhoto(code, p) {
  var rd = photoReady(code); if (!rd.ok) return rd;
  p = p || {};
  var ss = SpreadsheetApp.getActiveSpreadsheet(), sh = ss.getSheetByName('기물대장'), c = photoCols_(sh), cache = CacheService.getScriptCache();
  var key = String(p.key || '').slice(0, 60), done = key && cache.get('reg:' + key);
  if (done) return { ok: true, id: done, again: true };
  if (!p.id && colList_(ss, 7, 240).indexOf(String(p.room || '')) < 0) return { ok: false, msg: '보관 장소 목록에 없는 곳이에요. 설정 시트의 "보관 장소"에 먼저 적어 주세요.' };
  var blob = jpegBlob_(p.photo, 4000000); if (!blob) return { ok: false, msg: '사진을 읽지 못했어요. 다시 찍거나 골라 주세요.' };
  var file = photoFolder_().createFile(blob.setName('올리는 중.jpg')), keep = false, id = '', nth = 1;
  var lock = LockService.getScriptLock();
  try {
    lock.waitLock(20000);
    done = key && cache.get('reg:' + key); if (done) return { ok: true, id: done, again: true };
    if (p.id) {
      var row = ledgerRow_(sh, p.id); if (!row) return { ok: false, msg: '물품을 찾을 수 없어요.' };
      var olds = fileIds_(sh.getRange(row, c.photo).getValue()); if (olds.length >= PHOTO_MAX_) return { ok: false, msg: '사진은 물품마다 ' + PHOTO_MAX_ + '장까지예요.' };
      id = String(p.id); nth = olds.length + 1;
      sh.getRange(row, c.photo).setValue(olds.concat([file.getId()]).map(fileUrl_).join('\n'));
    } else {
      var v = sh.getRange(2, 1, LEDGER_END_ - 1, 8).getValues(), at = 0, max = 0;
      v.forEach(function (r, i) { var m = /^P-(\d+)$/.exec(String(r[0])); if (m) max = Math.max(max, Number(m[1])); if (!at && r[0] === '' && r[1] === '' && r[7] === '') at = i + 2; });
      if (!at) return { ok: false, msg: '기물대장이 가득 찼어요(1000줄).' };
      id = 'P-' + ('000' + (max + 1)).slice(-Math.max(4, String(max + 1).length));
      // 수식이 있는 칸(현재 위치·보조 열)은 건드리지 않고 입력 칸에만 쓴다
      sh.getRange(at, 1, 1, 2).setValues([[id, text_(p.name) || NONAME_]]);
      sh.getRange(at, 5).setValue(1); sh.getRange(at, 8).setValue(String(p.room)); sh.getRange(at, 11).setValue('양호');
      sh.getRange(at, c.furn).setNumberFormat('@').setValue(text_(p.furn)); sh.getRange(at, c.shelf).setNumberFormat('@').setValue(text_(p.shelf));
      sh.getRange(at, c.photo).setValue(fileUrl_(file.getId()));
      if (key) cache.put('new:' + key, id, 21600);
    }
    SpreadsheetApp.flush(); keep = true;
    if (key) cache.put('reg:' + key, id, 21600);
  } finally { lock.releaseLock(); if (!keep) file.setTrashed(true); }
  file.setName(id + (nth > 1 ? '_' + nth : '') + '.jpg');
  if (jpegBlob_(p.thumb, 90000)) cacheThumb_(file.getId(), String(p.thumb));
  return { ok: true, id: id };
}
// 방금 잘못 넣은 것 되돌리기: 이 화면에서 6시간 안에 새로 넣은 줄만. 사진은 휴지통으로 간다.
function undoAddItem(code, id, key) {
  adminAuth_(code);
  var ss = SpreadsheetApp.getActiveSpreadsheet(), sh = ss.getSheetByName('기물대장'), c = photoCols_(sh), cache = CacheService.getScriptCache();
  if (!key || cache.get('new:' + key) !== String(id)) return { ok: false, msg: '여기서 되돌릴 수 있는 시간이 지났어요. 시트에서 지워 주세요.' };
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var row = ledgerRow_(sh, id); if (!row) return { ok: false, msg: '물품을 찾을 수 없어요.' };
    var tz = ss.getSpreadsheetTimeZone();
    if (getMoves_(ss, id) || loanRows_(ss, tz).some(function (l) { return l.item === String(id); })) return { ok: false, msg: '이미 옮기거나 빌려 간 기록이 있어서 여기서는 지울 수 없어요.' };
    var fids = fileIds_(sh.getRange(row, c.photo).getValue());
    [[1, 8], [10, 3], [c.furn, 1], [c.shelf, 1], [c.photo, 1]].forEach(function (x) { sh.getRange(row, x[0], 1, x[1]).clearContent(); });
    fids.forEach(function (f) { var x = photoFile_(f); if (x) x.setTrashed(true); });
    SpreadsheetApp.flush(); cache.remove('new:' + key); cache.remove('reg:' + key);
    return { ok: true };
  } finally { lock.releaseLock(); }
}
function getMoves_(ss, id) { return rows_(ss.getSheetByName('이동수리이력'), 2, 1000).filter(function (r) { return String(r[1]) === String(id); }).length; }

function updateItem(code, id, f) {
  adminAuth_(code); f = f || {};
  var ss = SpreadsheetApp.getActiveSpreadsheet(), sh = ss.getSheetByName('기물대장'), set = [];
  if (f.name !== undefined) set.push([2, text_(f.name) || NONAME_]);
  if (f.cat !== undefined) { if (f.cat !== '' && colList_(ss, 4).indexOf(String(f.cat)) < 0) return { ok: false, msg: '설정 시트에 없는 분류예요.' }; set.push([3, String(f.cat)]); }
  if (f.qty !== undefined) { var q = Number(f.qty); if (!(q >= 1 && q <= 9999 && q === Math.floor(q))) return { ok: false, msg: '수량은 1 이상의 숫자로 적어 주세요.' }; set.push([5, q]); }
  if (f.status !== undefined) { if (colList_(ss, 5).indexOf(String(f.status)) < 0) return { ok: false, msg: '설정 시트에 없는 상태예요.' }; set.push([11, String(f.status)]); }
  if (f.note !== undefined) set.push([12, text_(f.note, 200)]);
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var row = ledgerRow_(sh, id); if (!row) return { ok: false, msg: '물품을 찾을 수 없어요.' };
    set.forEach(function (x) { sh.getRange(row, x[0]).setValue(x[1]); });
    SpreadsheetApp.flush(); return { ok: true };
  } finally { lock.releaseLock(); }
}
// 자리 옮기기: 대장을 덮어쓰지 않고 이동수리이력 맨 아래에 한 줄을 더한다(현재 위치·현재 자리는 수식이 따라온다)
function moveItem(code, id, p) {
  adminAuth_(code); p = p || {};
  var ss = SpreadsheetApp.getActiveSpreadsheet(), al = ss.getSheetByName('기물대장'), hs = ss.getSheetByName('이동수리이력'), mc = moveCols_(hs), c = photoCols_(al);
  if (!mc.furn || !c.spot) return { ok: false, msg: '시트에 자리 칸이 아직 없어요. setupPhotos 를 먼저 실행해 주세요.' };
  if (colList_(ss, 7, 240).indexOf(String(p.room || '')) < 0) return { ok: false, msg: '보관 장소 목록에 없는 곳이에요.' };
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var row = ledgerRow_(al, id); if (!row) return { ok: false, msg: '물품을 찾을 수 없어요.' };
    if (String(al.getRange(row, 9).getValue()) === String(p.room) && String(al.getRange(row, c.spot).getValue()) === spotText_(p.furn, p.shelf)) return { ok: false, msg: '지금 있는 자리와 같아요.' };
    var v = hs.getRange(2, 1, LEDGER_END_ - 1, 5).getValues(), at = 2;
    v.forEach(function (r, i) { if (r[0] !== '' || r[1] !== '' || r[4] !== '') at = i + 3; });
    if (at > LEDGER_END_) return { ok: false, msg: '이동수리이력이 가득 찼어요(1000줄).' };
    hs.getRange(at, 1, 1, 2).setValues([[new Date(), String(id)]]);
    hs.getRange(at, 4, 1, 4).setValues([['이동', String(p.room), text_(p.memo, 100), '웹앱']]);
    hs.getRange(at, mc.furn).setNumberFormat('@').setValue(text_(p.furn)); hs.getRange(at, mc.shelf).setNumberFormat('@').setValue(text_(p.shelf));
    SpreadsheetApp.flush(); return { ok: true };
  } finally { lock.releaseLock(); }
}
