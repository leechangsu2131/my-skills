# 라운지 설정

라운지는 Supabase Auth의 Google 로그인과 Supabase Database를 사용합니다. 로그인한 Google 계정 중 먼저 들어온 30개 계정이 참여할 수 있습니다. 앱 메시지 표에는 이메일 주소를 저장하지 않고, Google 표시 이름과 채팅 글만 저장합니다.

## Supabase Auth와 Google 설정

1. Google Cloud에서 웹 애플리케이션 OAuth 클라이언트를 준비합니다.
2. Google Cloud의 승인된 리디렉션 URI에 Supabase 대시보드의 Auth → Providers → Google 화면에 표시된 돌아올 주소(Callback URL)를 등록합니다.
3. Supabase 대시보드에서 Google 제공자를 켜고 Google 클라이언트 ID와 비밀값을 입력합니다.
4. Supabase Auth의 URL Configuration에 현재 수업 비서 주소를 허용 주소 목록(Redirect URLs)에 추가합니다. 기본 주소는 `http://127.0.0.1:5180/`이며, 설정 파일의 포트를 바꾸었다면 그 포트에 맞춥니다.

중앙 환경 파일의 `SUPABASE_URL`과 `SUPABASE_ANON_KEY` 또는 `NEXT_PUBLIC_SUPABASE_ANON_KEY`는 앱이 사용합니다. `SUPABASE_SERVICE_ROLE_KEY`는 브라우저로 보내지 않습니다. Google service account 키는 Google 사용자 로그인용 OAuth 클라이언트 키와 다르므로 이 로그인에 사용하지 않습니다.

## 채팅 표와 보관 정책

Supabase SQL Editor에서 `skills/teacherlesson-assistant/sql/teacher_lounge.sql`을 실행합니다. 이 SQL은 참여자 30명 제한, 로그인한 구성원만 메시지 읽기, Google 로그인만 참여, 500자 제한, 사용자별 2초 발송 제한, 하루 한 번 7일 지난 메시지 정리를 설정합니다. 정리 작업은 한국 시간 오전 3시에 실행됩니다. Supabase 프로젝트에서 `pg_cron`을 켤 권한이 없다는 오류가 나면 Database Integrations → Cron에서 확장을 켠 뒤 SQL을 다시 실행합니다.

앱은 라운지 탭이 열려 있고 브라우저가 보일 때만 15초마다 최근 메시지 최대 50개를 읽습니다. 첨부 파일은 보내지 않습니다. 학생 이름·성적·전화번호·주소 같은 개인정보는 채팅에 쓰지 마세요.

## 확인

Google 제공자 로그인, 허용 주소 목록, SQL 적용과 자동 정리(pg_cron) 켜기는 실제 Supabase 프로젝트 설정이 필요합니다. 저장소 시험은 가짜 응답으로 하고 실제 로그인·채팅 글 작성·원격 SQL 실행은 하지 않습니다.
