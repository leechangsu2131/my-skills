// 서버 주소. 이 PC 의 시험 서버(localhost)에서는 시험 서버를, 홈페이지에서는 Supabase 함수를 부른다.
var MT_CONFIG = (function () {
  var dev = location.hostname === 'localhost';
  var sb = 'https://erzdvlcbjneabxqwnwfy.supabase.co';
  return { dev: dev, sb: sb, fn: dev ? '/fn' : sb + '/functions/v1/meeting-board' };
})();
