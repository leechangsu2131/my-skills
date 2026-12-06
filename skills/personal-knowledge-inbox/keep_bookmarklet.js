/* Google Keep 내보내기 북마클릿 (personal-knowledge-inbox)
   keep.google.com 메모 목록 화면에서 누르면 '다운로드' 폴더에 keep-YYYY-MM-DD_HHMM.json 이 생긴다.
   collect.py prep 이 그 파일을 집어 새 메모만 골라 판정한다(이미 본 메모는 내용으로 알아봄).
   맨 아래까지 한 번 내린 뒤 누르면 늦게 불러오는 메모까지 담긴다.
   메모를 하나도 못 찾으면 keep-구조-…json(메모 글은 빼고 화면 뼈대만)을 받는다 — 그 파일로 이 코드를 고친다.
   한 줄로 합쳐 javascript: 주소로 쓰므로 // 주석은 쓰지 않는다(python collect.py bookmarklet). */
(function () {
  var arr = function (x) { return Array.prototype.slice.call(x || []); };
  var txt = function (el) { return el ? (el.innerText || "").trim() : ""; };
  var pad = function (n) { return (n < 10 ? "0" : "") + n; };
  var now = new Date();
  var stamp = now.getFullYear() + "-" + pad(now.getMonth() + 1) + "-" + pad(now.getDate()) + "_" + pad(now.getHours()) + pad(now.getMinutes());
  var save = function (name, data) {
    var blob = new Blob([JSON.stringify(data, null, 1)], { type: "application/json" });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  };
  if (location.hostname.indexOf("keep.google.com") < 0) {
    alert("keep.google.com 메모 목록 화면에서 눌러 주세요.");
    return;
  }
  var cardSel = [".IZ65Hb-n0tgWb", "[data-note-id]", "div[jsname][aria-label][role='button']"];
  var cards = [];
  for (var s = 0; s < cardSel.length && !cards.length; s++) {
    cards = arr(document.querySelectorAll(cardSel[s])).filter(function (c) {
      return c.offsetParent !== null && txt(c).length > 0 && !c.closest("[role='dialog']");
    });
  }
  cards = cards.filter(function (c, i, all) {
    return !all.some(function (o) { return o !== c && c.contains(o); });
  });
  var first = function (el, sels) {
    for (var i = 0; i < sels.length; i++) {
      var f = el.querySelector(sels[i]);
      if (f && txt(f)) { return txt(f); }
    }
    return "";
  };
  var notes = cards.map(function (c) {
    var title = first(c, [".IZ65Hb-r4nke", "[role='textbox'][aria-label*='제목']", "[aria-label*='Title']"]);
    var items = arr(c.querySelectorAll("[role='checkbox']")).map(function (b) {
      var row = b.closest("[role='listitem']") || b.parentElement && b.parentElement.parentElement;
      return { text: txt(row), checked: b.getAttribute("aria-checked") === "true" };
    }).filter(function (i) { return i.text; });
    var body = first(c, [".IZ65Hb-qJTHM", ".IZ65Hb-YPqjbf.h1U9Be-YPqjbf"]);
    if (!body && !items.length) {
      body = txt(c);
      if (title && body.indexOf(title) === 0) { body = body.slice(title.length).trim(); }
    }
    var labels = arr(c.querySelectorAll("a[href*='label/']")).map(txt).filter(Boolean);
    labels.forEach(function (l) { body = body.split("\n").filter(function (line) { return line.trim() !== l; }).join("\n"); });
    return { title: title, text: body, items: items, labels: labels };
  }).filter(function (n) {
    return (n.title || n.text || n.items.length) && !(!n.title && !n.items.length && /^(메모 작성|Take a note)/.test(n.text));
  });
  if (!notes.length) {
    var walk = function (el, depth) {
      if (depth > 9 || !el || !el.children) { return null; }
      var kids = arr(el.children).map(function (k) { return walk(k, depth + 1); }).filter(Boolean).slice(0, 40);
      return { tag: el.tagName, cls: (el.className && el.className.baseVal === undefined ? el.className : "").slice(0, 80),
               role: el.getAttribute("role") || "", aria: (el.getAttribute("aria-label") || "").slice(0, 30),
               jsname: el.getAttribute("jsname") || "", textLen: txt(el).length, kids: kids };
    };
    save("keep-구조-" + stamp + ".json", { url: location.href.split("#")[0], tree: walk(document.body, 0) });
    alert("메모를 못 찾았어요. 화면 뼈대 파일(keep-구조-…json, 메모 글은 없음)을 받았어요 — Claude에게 '북마클릿 고쳐줘'라고 해 주세요.");
    return;
  }
  save("keep-" + stamp + ".json", { source: "keep-web", exported: now.toISOString(), notes: notes });
  alert("Keep 메모 " + notes.length + "개를 내려받았어요. (늦게 불러오는 메모가 있으면 맨 아래까지 내린 뒤 다시 누르세요)");
})();
