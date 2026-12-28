// 물품 사진·보관 자리 시험 (가짜 시트·드라이브). 실행: 스킬 폴더에서 node scripts/test_photo.js
// 시험하는 것: 이미 쓰는 시트에 칸 더하기(기존 칸 보존), 사진 넣기·두 번 막기·되돌리기, 고치기·옮기기, 접근 코드, 학생 화면에 안 나가기.
// node scripts/test_photo.js --formulas  → 칸 더하기가 쓰는 수식만 찍는다(test_sheet.py 가 새 시트와 견준다)
const fs = require('fs'), crypto = require('crypto'); const code = fs.readFileSync('assets/apps_script/Code.gs', 'utf8');
class Sheet {
  constructor(name, rows, max) { this.name = name; this.rows = rows; this.max = max; this.fmt = {}; this.writes = []; }
  getName() { return this.name; } getMaxColumns() { return this.max; } insertColumnsAfter(a, n) { this.max += n; } hideSheet() {}
  filled() { return this.rows.map(r => r.reduce((m, v, j) => v !== '' && v !== undefined ? j + 1 : m, 0)); }
  getLastRow() { let n = 0; this.filled().forEach((c, i) => { if (c) n = i + 1; }); return n; } getLastColumn() { return Math.max(0, ...this.filled()); }
  appendRow(r) { this.rows[this.getLastRow()] = r.slice(); }
  getRange(r, c, nr = 1, nc = 1) {
    const s = this; if (r < 1 || c < 1 || nr < 1 || nc < 1 || c + nc - 1 > s.max) throw new Error('범위가 시트 밖이에요: ' + s.name + ' ' + [r, c, nr, nc]);   // 실제 구글 시트도 이렇게 막는다
    const put = (i, j, v) => { while (s.rows.length < r + i) s.rows.push([]); s.rows[r - 1 + i][c - 1 + j] = typeof v === 'string' && v[0] === "'" ? v.slice(1) : v; s.writes.push([r + i, c + j]); };
    const rg = { getValues: () => Array.from({ length: nr }, (_, i) => Array.from({ length: nc }, (_, j) => { const v = (s.rows[r - 1 + i] || [])[c - 1 + j]; return v === undefined ? '' : v; })), getValue: () => rg.getValues()[0][0],
      setValue: v => { put(0, 0, v); return rg; }, setValues: vs => { if (vs.length !== nr || vs[0].length !== nc) throw new Error('크기가 달라요'); vs.forEach((q, i) => q.forEach((v, j) => put(i, j, v))); return rg; },
      setFormulas: vs => rg.setValues(vs), setNumberFormat: f => { for (let j = 0; j < nc; j++) s.fmt[c + j] = f; return rg; }, copyTo() { return rg; }, clearContent: () => { for (let i = 0; i < nr; i++) for (let j = 0; j < nc; j++) put(i, j, ''); return rg; } };
    return rg;
  }
}
const pad = n => String(n).padStart(2, '0');
const L = ['관리번호', '품명', '분류', '규격', '수량', '취득일', '취득가(원)', '최초 보관 장소', '현재 위치(자동)', '담당자', '상태', '비고', '(목록용·자동)', '(점검목록·자동)', '(검색결과·자동)'];
const auto = r => { const x = Array(15).fill(''); x[12] = '=M' + r; x[13] = '=N' + r; x[14] = '=O' + r; x[8] = '=I' + r; return x; };
const set = [['공간', '교시', '시간', '분류', '상태', '이동구분', '보관 장소', '신청자', '학생 개방', '대여 가능 분류', '승인', '이메일']];
[['과학실', '1교시', '09:00-09:40', '체육용품', '양호', '이동', '과학실', '김교사', '과학실', '체육용품', '', ''], ['', '', '', '실험기구', '수리필요', '수리', '과학준비실', '', '', '', '', ''], ['', '', '', '', '분실', '', '체육창고', '', '', '', '', '']].forEach(r => set.push(r));
const old1 = auto(2); Object.assign(old1, { 0: 'A-0001', 1: '농구공', 2: '체육용품', 4: 20, 7: '체육창고', 8: '체육창고', 10: '양호' });
const ledger = [L.slice(), old1]; for (let r = 3; r <= 1000; r++) ledger.push(auto(r));
const NOTE = "※ 물건을 옮길 때만 '이동 후 장소'를 적으세요.";
const hist = [['일자', '관리번호', '품명(자동)', '구분', '이동 후 장소', '내용', '처리자', '', NOTE]]; for (let r = 2; r <= 1000; r++) hist.push(['', '', '=C' + r, '', '', '', '']);
const S = { '설정': new Sheet('설정', set, 13), '기물대장': new Sheet('기물대장', ledger, 15), '이동수리이력': new Sheet('이동수리이력', hist, 9), '사용신청': new Sheet('사용신청', [['신청일']], 13), '배치': new Sheet('배치', [['공간'], ['과학실', 3, 3, 0, 0, 8, 6, '']], 10), '고정시간표': new Sheet('고정시간표', [['공간']], 8) };
global.SpreadsheetApp = { flush() { recalc(); }, getActiveSpreadsheet: () => ({ getSpreadsheetTimeZone: () => 'Asia/Seoul', getSheetByName: n => S[n] || null, insertSheet: n => S[n] = new Sheet(n, [], 26) }) };
// 시트 수식 대신: 현재 위치(I)와 현재 자리(S)를 같은 뜻으로 계산해 둔다. 실제 수식의 값은 test_sheet.py 가 확인한다
function recalc() {
  const a = S['기물대장'], h = S['이동수리이력'].rows, c = a.rows[0].indexOf('현재 자리(자동)'); if (c < 0) return;
  const f = h[0].indexOf('이동 후 가구'), j = (x, y) => [x, y].filter(v => v !== '' && v !== undefined).join(' · ');
  a.rows.slice(1).forEach(r => { if (!r[0]) return; let m = null; h.slice(1).forEach(q => { if (q[1] === r[0] && q[4]) m = q; }); r[8] = m ? m[4] : r[7]; r[c] = m ? j(m[f], m[f + 1]) : j(r[c - 3], r[c - 2]); });
}
let props = {}, cache = {}, drive = {}, home = null, nfile = 0;
global.PropertiesService = { getScriptProperties: () => ({ getProperty: k => props[k] || null, setProperty: (k, v) => { props[k] = v; } }) };
global.CacheService = { getScriptCache: () => ({ get: k => cache[k] || null, put: (k, v) => { if (v.length > 100000) throw new Error('캐시 한도'); cache[k] = v; }, remove: k => { delete cache[k]; } }) };
let held = 0; global.LockService = { getScriptLock: () => ({ waitLock() { if (held) throw new Error('잠금 겹침'); held = 1; }, releaseLock() { held = 0; } }) };
const it = a => { let i = 0; return { hasNext: () => i < a.length, next: () => a[i++] }; };
const mkFile = (blob, parents, mime) => { const id = 'FILE' + String(++nfile).padStart(4, '0') + 'x'.repeat(25); return drive[id] = { id, blob, parents, trashed: false, name: '', shared: false, getId: () => id, getMimeType: () => mime || 'image/jpeg', getSize: () => blob.bytes.length, getBlob: () => blob, getThumbnail: () => null, isTrashed() { return this.trashed; }, setTrashed(v) { this.trashed = v; }, setName(n) { this.name = n; }, getParents: () => it(parents), setSharing() { this.shared = true; } }; };
const mkFolder = id => ({ getId: () => id, getName: () => '학교 물품 사진', isTrashed: () => false, createFile(b) { return mkFile(b, [this]); }, setSharing() { throw new Error('폴더를 공유하면 안 된다'); } });
global.DriveApp = { createFolder: () => home = mkFolder('HOME'), getFolderById: id => { if (!home || id !== 'HOME') throw new Error('없음'); return home; }, getFileById: id => { if (!drive[id]) throw new Error('없음'); return drive[id]; } };
const mkBlob = (bytes, mime) => ({ bytes, setName() { return this; }, getBytes: () => bytes, getContentType: () => mime });
global.Utilities = { formatDate: (d, tz, f) => f.replace(/yyyy|MM|dd|H|m|u/g, k => ({ yyyy: d.getFullYear(), MM: pad(d.getMonth() + 1), dd: pad(d.getDate()), H: d.getHours(), m: d.getMinutes(), u: d.getDay() || 7 })[k]), base64Decode: s => Buffer.from(s, 'base64'), base64Encode: b => Buffer.from(b).toString('base64'), newBlob: mkBlob, getUuid: () => crypto.randomUUID() };
global.HtmlService = {}; global.Logger = { log() {} };
eval(code + ';Object.assign(global,{setupPhotos,photoReady,addItemPhoto,undoAddItem,updateItem,moveItem,getItemPhotos,getItemPhoto,getData,getStudentData,getItemHistory,spotFormulas_});');
if (process.argv[2] === '--formulas') { console.log(JSON.stringify([2, 3, 1000].map(r => spotFormulas_(r, 16, { furn: 8, shelf: 9 })))); process.exit(0); }
let pass = 0, fail = 0; const ck = (n, c, x) => { c ? (pass++, console.log('  OK ', n)) : (fail++, console.log('  FAIL', n, x === undefined ? '' : JSON.stringify(x))); };
const thr = f => { try { f(); return ''; } catch (e) { return e.message; } };
const A = S['기물대장'], H = S['이동수리이력'], snap = () => JSON.stringify(A.rows.map(r => r.slice(0, 15)));
const JPG = 'data:image/jpeg;base64,' + Buffer.concat([Buffer.from([255, 216, 255, 224]), Buffer.alloc(300, 7)]).toString('base64');
const files = () => Object.values(drive).filter(f => !f.trashed).length, find = id => A.rows.find(r => r[0] === id);

console.log('칸을 더하기 전(예전 시트)');
let d = getData('', '2026-12-28'); ck('예전 시트도 그대로 열림', d.items.length === 1 && d.items[0].spot === '' && d.items[0].photos === 0 && d.photoOn === false, d.items);
props.ADMIN_CODE = '0000'; ck('준비 전에는 넣기를 거절하고 방법을 알려 줌', addItemPhoto('0000', { room: '과학실', photo: JPG }).msg.includes('setupPhotos'));
console.log('칸 더하기');
const before = snap(); let msg = setupPhotos();
ck('기존 15칸은 하나도 바뀌지 않음', snap() === before); ck('맨 뒤에 5칸', A.rows[0].slice(15).join() === '최초 가구,최초 칸,사진,현재 자리(자동),이동 줄(자동)', A.rows[0]);
ck('이동수리이력 H·I 에 가구·칸, 안내 글은 옮겨서 보존', H.rows[0][7] === '이동 후 가구' && H.rows[0][8] === '이동 후 칸' && H.rows[0].indexOf(NOTE) > 8, H.rows[0]);
ck('접근 코드가 없다고 알려 줌', msg.includes('ACCESS_CODE'), msg); ck('두 번 눌러도 같음', (() => { const a = JSON.stringify([A.rows, H.rows]); setupPhotos(); return a === JSON.stringify([A.rows, H.rows]) && nfile === 0; })());
ck('가구·칸은 글자로 저장("1-2"가 날짜가 되지 않게)', A.fmt[16] === '@' && A.fmt[17] === '@' && H.fmt[8] === '@' && H.fmt[9] === '@');
{ // 표 옆에 이미 다른 칸을 쓰는 시트
  const keepA = S['기물대장'], keepH = S['이동수리이력'], h2 = hist[0].slice(0, 7).concat(['우리 학교 메모']);
  S['기물대장'] = new Sheet('기물대장', [L.concat(['구입처']), ['A-1', '공']], 16); S['이동수리이력'] = new Sheet('이동수리이력', [h2, ['', 'A-1', '', '', '', '', '', '메모']], 8); setupPhotos();
  ck('직접 더한 칸이 있으면 그 뒤에 붙임', S['기물대장'].rows[0][15] === '구입처' && S['기물대장'].rows[0][16] === '최초 가구' && S['이동수리이력'].rows[0][7] === '우리 학교 메모' && S['이동수리이력'].rows[0][8] === '이동 후 가구' && S['이동수리이력'].rows[1][7] === '메모');
  ck('그때 수식도 옮긴 열을 가리킴', S['기물대장'].rows[1][19].includes('Q2') && S['기물대장'].rows[1][19].includes('이동수리이력!$I$2') && S['기물대장'].rows[1][19].includes('U2=0'), S['기물대장'].rows[1][19]);
  S['기물대장'] = keepA; S['이동수리이력'] = keepH;
}
console.log('접근');
ck('접근 코드를 정하기 전에는 사진을 닫아 둠', thr(() => getItemPhotos('', ['A-0001'])).includes('ACCESS_CODE') && photoReady('0000').ok === false);
props.ACCESS_CODE = 'teach'; props.STUDENT_CODE = 'stu'; ck('준비 끝', photoReady('0000').ok === true);
ck('관리자 코드가 틀리면 거절', ['addItemPhoto', 'updateItem', 'moveItem', 'undoAddItem', 'photoReady'].every(f => thr(() => global[f]('1', 'x', 'y')).includes('올바르지')));
console.log('넣기');
A.writes = []; let r = addItemPhoto('0000', { key: 'k1', room: '과학준비실', furn: '철제장 1', shelf: '2칸', photo: JPG, thumb: JPG }), row = find(r.id);
ck('첫 빈 줄에 P-0001', r.ok && r.id === 'P-0001' && A.rows.indexOf(row) === 2, r); ck('이름은 "이름 없음", 수량 1, 양호', row[1] === '이름 없음' && row[4] === 1 && row[7] === '과학준비실' && row[10] === '양호', row);
ck('수식 칸(I·M·N·O·S·T)에는 쓰지 않음', A.writes.every(w => ![9, 13, 14, 15, 19, 20].includes(w[1])), A.writes);
ck('사진은 폴더 안, 공유하지 않음, 파일 이름은 관리번호', files() === 1 && Object.values(drive)[0].parents[0] === home && !Object.values(drive)[0].shared && Object.values(drive)[0].name === 'P-0001.jpg');
r = addItemPhoto('0000', { key: 'k1', room: '과학준비실', photo: JPG }); ck('같은 사진을 다시 보내도 한 줄', r.ok && r.id === 'P-0001' && r.again && files() === 1);
ck('목록에 없는 장소 거절, 남는 파일 없음', addItemPhoto('0000', { key: 'k2', room: '없는 방', photo: JPG }).msg.includes('보관 장소') && files() === 1);
ck('사진이 아닌 것 거절', !addItemPhoto('0000', { key: 'k3', room: '과학실', photo: 'data:text/html;base64,PGI+' }).ok && !addItemPhoto('0000', { key: 'k3', room: '과학실', photo: 'data:image/jpeg;base64,PGI+' }).ok && files() === 1);
r = addItemPhoto('0000', { key: 'k4', id: 'P-0001', photo: JPG }); ck('같은 물건에 사진 더하기', r.ok && find('P-0001')[17].split('\n').length === 2);
r = addItemPhoto('0000', { key: 'k5', id: 'A-0001', photo: JPG }); ck('예전에 적어 둔 물건에도 사진', r.ok && getData('teach', '2026-12-28').items[0].photos === 1);
for (let i = 0; i < 4; i++) r = addItemPhoto('0000', { key: 'm' + i, id: 'A-0001', photo: JPG }); const n5 = files(); r = addItemPhoto('0000', { key: 'm9', id: 'A-0001', photo: JPG }); ck('5장까지, 넘친 파일은 남기지 않음', !r.ok && files() === n5, r);
ck('"="로 시작하는 이름은 글자로', (addItemPhoto('0000', { key: 'k6', name: '=1+1', room: '과학실', photo: JPG }), find('P-0002')[1] === '=1+1'));
console.log('되돌리기'); r = undoAddItem('0000', 'P-0002', 'k6'); ck('방금 넣은 것 되돌리기, 사진은 휴지통', r.ok && !find('P-0002') && files() === n5, r); ck('다른 표로는 안 지워짐', !undoAddItem('0000', 'A-0001', 'k5').ok && !undoAddItem('0000', 'P-0001', 'k4').ok && !!find('A-0001'));
console.log('고치기·옮기기');
ck('이름·분류·수량·비고', updateItem('0000', 'P-0001', { name: '콩주머니', cat: '체육용품', qty: 40, note: '오자미' }).ok && find('P-0001').slice(1, 5).join() === '콩주머니,체육용품,,40' && find('P-0001')[11] === '오자미', find('P-0001'));
ck('없는 분류·상태, 이상한 수량 거절', !updateItem('0000', 'P-0001', { cat: '없음' }).ok && !updateItem('0000', 'P-0001', { status: '좋음' }).ok && !updateItem('0000', 'P-0001', { qty: 0 }).ok && !updateItem('0000', 'P-0001', { qty: 'x' }).ok);
let g = getData('teach', '2026-12-28').items.find(i => i.id === 'P-0001'); ck('화면 자료에 자리와 사진 장수', g.loc === '과학준비실' && g.spot === '철제장 1 · 2칸' && g.photos === 2, g); ck('파일 주소는 화면으로 보내지 않음', !JSON.stringify(getData('teach', '2026-12-28')).includes('FILE'));
ck('같은 자리면 이력을 안 만듦', !moveItem('0000', 'P-0001', { room: '과학준비실', furn: '철제장 1', shelf: '2칸' }).ok);
H.writes = []; r = moveItem('0000', 'P-0001', { room: '체육창고', furn: '선반 A', shelf: '1-2' }); ck('옮기면 이력 한 줄, 품명 수식은 그대로', r.ok && H.rows[1][1] === 'P-0001' && H.rows[1][4] === '체육창고' && H.writes.every(w => w[1] !== 3), H.rows[1]);
g = getData('teach', '2026-12-28').items.find(i => i.id === 'P-0001'); ck('현재 위치·자리가 바뀌고 최초 자리는 남음', g.loc === '체육창고' && g.spot === '선반 A · 1-2' && find('P-0001')[15] === '철제장 1', g);
ck('이력에도 자리', getItemHistory('teach', 'P-0001')[0].spot === '선반 A · 1-2'); moveItem('0000', 'P-0001', { room: '과학실' }); g = getData('teach', '2026-12-28').items.find(i => i.id === 'P-0001'); ck('가구·칸 없이 옮기면 옛 자리가 남지 않음', g.loc === '과학실' && g.spot === '' && H.rows[2][4] === '과학실', g);
ck('옮긴 물건은 되돌리기로 안 지워짐', !undoAddItem('0000', 'P-0001', 'k1').ok && !!find('P-0001'));
console.log('사진 보기');
let ph = getItemPhotos('teach', ['P-0001', 'A-0001', '없음']); ck('작은 사진', ph['P-0001'].startsWith('data:image/jpeg') && ph['없음'] === '', Object.keys(ph)); ck('접근 코드가 틀리면 거절', thr(() => getItemPhotos('x', ['P-0001'])).includes('올바르지') && thr(() => getItemPhoto('x', 'P-0001', 0)).includes('올바르지'));
r = getItemPhoto('teach', 'P-0001', 1); ck('큰 사진 두 번째 장', r.ok && r.total === 2 && r.src === JPG); ck('없는 번째는 안내', getItemPhoto('teach', 'P-0001', 9).ok === false);
const secret = mkFile(mkBlob(Buffer.from('개인'), 'image/jpeg'), [mkFolder('OTHER')]), doc = mkFile(mkBlob(Buffer.from('문서'), 'application/pdf'), [home], 'application/pdf'), keep17 = find('A-0001')[17];
find('A-0001')[17] = 'https://drive.google.com/file/d/' + secret.id + '/view'; ck('폴더 밖 파일 주소가 적혀 있어도 보내지 않음', getItemPhotos('teach', ['A-0001'])['A-0001'] === '' && !getItemPhoto('teach', 'A-0001', 0).ok); find('A-0001')[17] = doc.id; ck('그림이 아닌 파일도 보내지 않음', !getItemPhoto('teach', 'A-0001', 0).ok); find('A-0001')[17] = keep17;
console.log('학생 화면'); const sd = JSON.stringify(getStudentData('stu')); ck('학생 자료에 물품·자리·사진 없음', !/콩주머니|철제장|선반|P-0001|photo/i.test(sd), sd); ck('학생 코드로는 물품도 사진도 못 봄', !!thr(() => getData('stu', '2026-12-28')) && !!thr(() => getItemPhotos('stu', ['P-0001'])) && !!thr(() => getItemPhoto('stu', 'P-0001', 0)));
ck('예전 물건 줄은 끝까지 그대로', JSON.stringify(A.rows[1].slice(0, 15)) === JSON.stringify(JSON.parse(before)[1]));
console.log('\n통과', pass, '/ 실패', fail); process.exit(fail ? 1 : 0);
