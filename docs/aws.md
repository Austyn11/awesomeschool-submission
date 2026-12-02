# AWS 사용 계획

이 서비스를 AWS에 올린다면 어떻게 구성할지의 계획이다. **실제로 배포하지 않았다.** 구성은 실행해 확인한 것이 아니다.

AWS에 관한 사실은 2026-12-01에 AWS 공식 문서에서 확인했고, 문장 끝의 `[번호]`가 맨 아래 "참고한 공식 문서"의 줄을 가리킨다. 번호가 없는 문장은 이 프로젝트의 사실이거나 판단이다. 공식 문서에서 확인하지 못한 것은 그렇다고 적었다.

로컬의 구성(`compose.yaml`)을 그대로 옮기는 것을 기준으로 삼았다. 과제의 규모에 맞게 작게 잡고, 커지면 무엇을 바꿀지를 함께 적는다.

## 1. 구성

```text
                 DNS ── 인증서
                        │
                 Application Load Balancer (HTTPS)
                        │
        ┌───────────────┴────────────────┐
        │  ECS Fargate 서비스 "web"       │
        │  Nginx + Gunicorn (작업 2개)    │
        └───────┬───────────────┬────────┘
                │               │
   ECS "worker" │               │ ECS "scheduler"
   Celery 워커  │               │ Celery beat (작업 1개 고정)
   (작업 1개)   │               │
        ┌───────┴───────┬───────┴────────┐
        │               │                │
   RDS PostgreSQL   ElastiCache      Amazon SES
   (비공개 서브넷)   Redis OSS       (메일 발송)

   S3: 업로드 이미지        Secrets Manager 또는 Parameter Store: 비밀값
   CloudWatch: 로그, 지표, 알람      ECR: 이미지
```

- 리전은 서울(`ap-northeast-2`)이다. SES의 SMTP 접속 주소가 서울 리전에 있다(`email-smtp.ap-northeast-2.amazonaws.com`) [5].
- 컨테이너 이미지는 지금의 `Dockerfile` 하나로 만들고 ECR(컨테이너 이미지 저장소)에 올린다 [27]. `web`, `worker`, `scheduler`, 초기화 작업이 같은 이미지를 명령만 바꿔 쓴다. 로컬과 같다.
- DB와 Redis는 비공개 서브넷에 두고 ECS 작업의 보안 그룹에서만 접근하게 한다.

## 2. 서비스별 선택

| 로컬 | AWS | 선택한 이유 |
|---|---|---|
| `web`, `worker`, `scheduler` | ECS Fargate | 컨테이너를 그대로 올린다. Fargate는 클러스터의 용량을 직접 준비하고 늘릴 필요가 없다 [14]. 한 묶음을 여러 벌 복제하는 것이 아니라 역할마다 다른 서비스로 올려 수를 따로 정한다. `web`과 `worker`는 여러 개로 늘리고 `scheduler`는 하나만 둔다(4절). 처음부터 이 구성일 필요는 없다(아래 "가장 작게 시작하는 구성") |
| `init` | 배포 때 한 번 실행하는 ECS 작업 | ECS는 서비스에 속하지 않는 작업을 따로 실행할 수 있다 [14]. 마이그레이션을 실행하고 끝난다 |
| `db` | RDS for PostgreSQL 17 | RDS가 PostgreSQL 17을 지원한다 [19]. 자동 백업과 시점 복구를 맡긴다 [15][16] |
| `redis` | ElastiCache(Redis OSS 엔진, 노드 1개) | ElastiCache는 노드의 종류와 수를 직접 정하는 클러스터를 만들 수 있다 [25]. 아래 "Redis를 한 노드로 두는 이유" |
| `nginx` | ALB + `web` 작업 안의 Nginx | HTTPS는 ALB가 끝낸다. HTTPS 리스너에는 인증서를 올려야 한다 [24]. Nginx는 정적 파일, 요청 크기 제한, 보안 헤더를 계속 맡는다 |
| 정적 파일 볼륨 | Nginx 이미지에 넣는다 | 지금은 초기화 컨테이너가 `collectstatic`의 결과를 볼륨에 넣는다. 이미지를 만들 때 모아 담는 쪽이 단순하다. Fargate 작업에 EFS 볼륨을 붙이는 방법도 있다(플랫폼 버전 1.4.0 이상) [28] |
| 업로드 이미지 볼륨 | S3 | 교육의 대표 이미지다. 작업이 여러 개여도 같은 파일을 본다. 버전 관리를 켜면 덮어쓴 파일을 되돌릴 수 있다 [26] |
| `mailpit` | Amazon SES | 3절 |
| `.env` | Secrets Manager 또는 Parameter Store | ECS는 둘 다 컨테이너의 환경변수로 넣어 줄 수 있다 [12][13]. 작업 실행 역할에 읽을 권한이 필요하다 [12] |

### 가장 작게 시작하는 구성

아래의 ECS 구성은 커졌을 때의 그림이다. 신청이 하루 수십 건인 동안에는 그만큼이 필요하지 않고, 고정비가 먼저 든다. ALB와 NAT 게이트웨이는 요청이 없어도 켜 둔 시간만큼 요금이 붙고(9절), Fargate는 역할마다 작업이 하나씩 떠 있어야 한다.

**시작은 서버 한 대다.** EC2 인스턴스 한 대에 지금의 `compose.yaml`을 그대로 올린다. 이 프로젝트는 `docker compose up` 한 번으로 뜨고 설정을 환경변수로 받으므로 옮길 것이 적다. HTTPS는 그 서버의 Nginx가 인증서를 갖고 끝낸다. EC2의 크기와 가격은 확인하지 않았다. 가격 페이지에서 본다.

**DB만은 처음부터 RDS에 둔다.** 신청은 개인정보이고 잃으면 되돌릴 수 없다. 서버 한 대의 디스크에 두면 백업과 복구를 직접 만들어야 한다. RDS는 자동 백업과 시점 복구를 맡는다 [15][16]. Redis는 그 서버의 컨테이너로 둬도 된다. 큐를 잃어도 예약은 DB에 있다(아래 "Redis를 한 노드로 두는 이유").

한 대로 두는 동안 치르는 것은 셋이다.

- 서버가 멈추면 접수와 관리자 화면이 함께 멈춘다. 죽은 컨테이너는 Docker가 다시 띄우지만(`restart: unless-stopped`) 서버 자체가 죽으면 사람이 손봐야 한다.
- 배포할 때 잠깐 끊긴다. 컨테이너를 바꾸는 동안 요청을 받을 다른 서버가 없다.
- 운영체제의 패치, 인증서의 갱신, 디스크와 메모리의 감시를 직접 한다.

**ECS로 옮기는 신호.** 부하보다 먼저 오는 것은 대개 가용성이다.

| 신호 | 뜻 |
|---|---|
| 접수를 못 받는 몇 분이 문제가 되기 시작한다 | 서버를 둘 이상으로 두고 앞에 ALB를 둘 때다. 여기서부터가 아래의 구성이다 |
| 접수가 몰리는 날에 서버의 CPU가 계속 높고 응답이 느려진다 | 서버를 키우는 것(한 단계 큰 인스턴스)이 먼저다. 그래도 모자라면 `web`을 여러 개로 나눈다 |
| 아침 발송이 웹 요청을 느리게 한다 | 워커와 웹이 같은 CPU를 쓰고 있다. 역할을 다른 작업으로 나눌 때다 |
| 배포가 잦아져 끊김이 눈에 띈다 | 옛것과 새것이 함께 떠 있는 배포가 필요하다 |

옮길 때 고칠 것은 7절의 "배포 전에 더할 것"이다. 한 대일 때는 문제가 아니던 것(프로세스 안의 요청 수 제한, 볼륨에 있는 정적 파일과 업로드 이미지)이 `web`이 둘이 되는 순간 문제가 된다.

### 규모에 따른 크기

ECS로 옮긴 뒤의 크기다. 서비스의 규모에 따라 무엇을 얼마나 크게 잡을지의 출발점이다. **부하 시험을 하지 않았다.** AWS는 "하루 몇 건이면 이 인스턴스"라고 말해 주지 않는다. 아래 표의 크기는 이 프로젝트의 수치에서 계산한 어림이고, 실제로는 지표를 보고 조정한다. AWS의 사실은 번호를 달았고, 번호가 없는 것은 우리의 판단이다.

| | 1. 과제, 시범 운영 | 2. 한 기관의 실제 운영 | 3. 그보다 큰 규모 |
|---|---|---|---|
| 규모의 가정 | 신청 하루 수십 건, 담당자 몇 명 | 신청 하루 수백~수천 건. 접수가 몰리는 날이 있다 | 신청 하루 수만 건, 여러 기관 |
| `web`(Fargate) | 0.25 vCPU, 0.5GB × 2 | 0.5 vCPU, 1GB × 2~4. CPU 사용률로 자동 확장 | 1 vCPU, 2GB × 4 이상. 자동 확장 |
| `worker`(Fargate) | 0.25 vCPU, 0.5GB × 1 | 0.5 vCPU, 1GB × 1 | 0.5 vCPU, 1GB × 2 이상. 발송 속도를 SES의 초당 한도 아래로 묶는다 |
| `scheduler`(Fargate) | 0.25 vCPU, 0.5GB × 1 | 같다 | 같다. 늘리지 않는다(4절) |
| RDS | `db.t4g.micro`(2 vCPU, 1GiB), 가용 영역 하나 | `db.m7g.large`(2 vCPU, 8GiB), 다중 가용 영역 | `db.m7g.xlarge`(4 vCPU, 16GiB) 이상, 다중 가용 영역 |
| 저장 공간 | 20GB | 20GB에서 시작, 자동 확장을 켠다 | 사용량을 보고 정한다 |
| ElastiCache | `cache.t4g.micro`(0.5GiB), 노드 1개 | `cache.t4g.small`(1.37GiB), 노드 1개 | `cache.m7g.large`(6.38GiB), 복제 노드를 둔다 |

**AWS 문서에서 확인한 사실**

- **Fargate의 크기**: CPU와 메모리는 정해진 조합으로만 고른다. 0.25 vCPU는 0.5·1·2GB, 0.5 vCPU는 1~4GB, 1 vCPU는 2~8GB다 [10].
- **RDS 인스턴스의 사양**: `db.t4g.micro` 2 vCPU·1GiB, `db.t4g.small` 2 vCPU·2GiB, `db.t4g.medium` 2 vCPU·4GiB, `db.m7g.large` 2 vCPU·8GiB, `db.m7g.xlarge` 4 vCPU·16GiB [48].
- **T 계열(버스트형)**: 기준 성능이 있고 그 위로는 CPU 크레딧을 써서 올라간다. RDS의 `db.t4g`는 Unlimited 방식이라 24시간 기준으로 기준 성능을 넘겨 쓰면 추가 요금이 붙는다 [49]. AWS는 T 계열을 개발과 시험용 서버에만 쓰라고 권한다 [18]. 크레딧은 `CPUCreditUsage`, `CPUCreditBalance` 지표로 본다 [18].
- **연결 수의 기본값**: RDS for PostgreSQL의 `max_connections` 기본값은 `LEAST(DBInstanceClassMemory/9531392, 5000)`이다. `DBInstanceClassMemory`는 바이트이고, 운영체제와 RDS의 관리 프로세스 몫을 뺀 값이라 인스턴스 사양의 메모리보다 작다 [50].
- **다중 가용 영역**: 다른 가용 영역에 동기 복제되는 대기 인스턴스가 생긴다. 대기 인스턴스는 읽기 요청을 받지 않는다 [20].
- **저장 공간의 자동 확장**: 남은 공간이 할당한 크기의 10% 이하인 상태가 5분 이상 이어지면 RDS가 저장 공간을 늘린다. 한 번 늘린 저장 공간은 줄일 수 없다 [51].
- **ElastiCache 노드의 메모리**: `cache.t4g.micro` 0.5GiB, `cache.t4g.small` 1.37GiB, `cache.m7g.large` 6.38GiB. T 계열 노드는 크레딧이 떨어지면 성능이 기준 수준(`t4g.micro`는 vCPU당 10%, `t4g.small`은 20%)으로 내려간다 [52].
- **ECS의 자동 확장**: ECS는 서비스의 평균 CPU와 메모리 사용률을 지표로 내고, 그 지표의 목표값을 정해 작업 수를 자동으로 늘리고 줄일 수 있다 [53].

**이 프로젝트의 수치에서 계산한 어림(우리의 판단)**

*DB 연결 수.* `web` 작업 하나는 Gunicorn 워커 2 × 스레드 4로 많아야 8개의 연결을 쓴다(`docker/gunicorn.conf.py`). 연결은 60초 동안 다시 쓴다(`CONN_MAX_AGE`). 워커는 동시 실행 2라 2개, 스케줄러와 초기화 작업이 1개씩이다.

| 단계 | 계산 | 필요한 연결 | 기본 `max_connections`의 상한 |
|---|---|---|---|
| 1 | `web` 2 × 8 + 2 + 1 + 1 | 20 | `db.t4g.micro`: 1GiB ÷ 9,531,392 ≈ 112보다 작다 |
| 2 | `web` 4 × 8 + 2 + 1 + 1 | 36 | `db.m7g.large`: 8GiB ÷ 9,531,392 ≈ 901보다 작다 |
| 3 | `web` 10 × 8 + 워커 2 × 2 + 1 + 1 | 86 | `db.m7g.xlarge`: 16GiB ÷ 9,531,392 ≈ 1,802보다 작다 |

상한은 사양의 메모리를 그대로 넣은 값이고 실제 기본값은 이보다 작다 [50]. 세 단계 모두 여유가 있다. DB의 크기를 정하는 것은 연결 수가 아니라 CPU와 메모리다.

*데이터의 크기.* 신청 한 건은 이름(100자까지), 이메일(254자까지), 주소(255자까지), 날짜, 상태, 시각 셋이다. 상태 이력과 안내 기록이 건마다 한두 줄 붙고 색인이 다섯이다. 한 건을 넉넉히 2KB로 잡으면 하루 1,000건이 1년에 365,000건, 0.7GB쯤이다. 3단계의 하루 30,000건도 1년에 22GB쯤이다. 저장 공간은 당분간 문제가 되지 않고, 보유 기간이 지난 신청을 지우면(6절) 더 늘지 않는다.

*웹의 처리량.* 요청 한 건의 처리 시간을 **재지 않았다.** 요청이 하는 일은 가볍다. 접수는 트랜잭션 하나에 쿼리 몇 개이고, 목록 조회는 안내의 상태를 붙이는 하위 쿼리가 든 쿼리 하나와 건수를 세는 쿼리다. 요청 한 건이 CPU를 20~50밀리초 쓴다고 가정하면 0.25 vCPU의 작업 하나가 초당 5~12건을 처리한다.

- 1단계: 하루 수십 건의 접수와 그 수십 배의 페이지 조회는 초당 1건에도 못 미친다. 가장 작은 작업 둘로 충분하고, 둘인 이유는 처리량이 아니라 한쪽이 죽어도 서비스가 이어지게 하려는 것이다.
- 2단계: 접수가 몰리는 날을 "10분에 500건의 접수와 그 20~50배의 조회"로 잡으면 초당 20~40건이다. 0.5 vCPU 작업 2~4개가 받는 양이다. 평소에는 둘로 두고 몰릴 때 자동 확장으로 늘린다.
- 3단계: 같은 계산을 열 배로 한다. 작업의 크기를 1 vCPU로 올리고 수는 자동 확장에 맡긴다.

*아침 8시의 발송.* 워커는 메일을 한 통씩 보내고 동시 실행이 2다. 로컬(Mailpit)에서 한 통이 큐에 들어가 발송 완료로 적히기까지 0.6초였다(`docs/verification.md`). 한 통에 0.6초로 잡으면 초당 3통쯤이다.

**이 값은 SES에서 잰 것이 아니다.** 한 통을 요청하고 0.6초 뒤에 확인하니 끝나 있었다는 한 번의 관찰이고, 여러 통을 연달아 보낼 때의 처리량을 잰 것이 아니다. Mailpit은 같은 컴퓨터에서 암호화와 인증 없이 받는다. SES는 네트워크 너머에 있고 접속할 때마다 TLS와 로그인을 거치므로 한 통에 걸리는 시간이 더 길 수 있다. 아래의 시간은 이 값으로 계산한 어림이고, 운영 전에 SES에서 다시 잰다.

- 하루 100통(1단계)은 1분 안에, 1,000통(2단계)은 6분쯤, 10,000통(3단계)은 1시간쯤 걸린다.
- 발송 작업은 큐에서 10분이 지나면 버려지지만, 정기 실행이 10분마다 남은 대기 기록을 다시 넣으므로 이어서 나간다.
- **SES의 초당 한도를 넘으면 안 된다.** 시험 모드의 한도는 초당 1통이다 [1]. 운영 전환 뒤의 한도는 계정마다 다르고 콘솔에서 본다 [2]. 한도를 넘겨 SES가 거절한 요청은 이 서비스에서 실패한 시도로 세어지고, 세 번이면 실패로 굳는다. 워커의 발송 속도가 한도보다 빠르면 발송 속도를 묶어야 한다. 지금의 코드에는 속도를 묶는 설정이 없다(7절에 더할 것으로 적었다).
- 워커를 늘리는 것은 발송에 한 시간이 넘게 걸리기 시작할 때다. 그때도 SES의 한도가 먼저다.

*Redis.* 큐에는 지금 보낼 기록의 번호만 들어가고, 캐시에는 요청 수 제한의 숫자만 든다. 10,000건이 쌓여도 몇 MB다. 가장 작은 노드의 0.5GiB로 충분하다. 2단계에서 한 단계 올리는 이유는 메모리가 아니라, 요청 수 제한을 Redis에 세기 시작하면(7절) 요청마다 Redis를 부르게 되어 T 계열의 기준 성능이 낮은 `micro`가 걸리기 때문이다. 3단계에서 복제 노드를 두는 이유도 같다. 큐는 잃어도 되지만 요청 수 제한이 요청마다 실패하면 안 된다.

*RDS를 2단계에서 T 계열 밖으로 옮기는 이유.* 계산으로는 `db.t4g.small`이나 `medium`도 2단계의 부하를 받는다. 그래도 `db.m7g.large`를 적은 것은 AWS의 권고 [18]와, 접수가 몰리는 날에 크레딧 방식이 예측하기 어렵기 때문이다. 비용이 더 중요하면 `db.t4g.medium`으로 시작하고 `CPUCreditBalance`에 알람을 건다.

**다음 단계로 올리는 신호**

수준은 우리의 판단이다. 한 번 넘은 것이 아니라 며칠에 걸쳐 되풀이될 때 올린다.

| 대상 | 지표 | 올리는 신호 |
|---|---|---|
| `web` | ECS 서비스의 평균 CPU 사용률 [53] | 자동 확장이 최대 작업 수에 자주 닿는다. 평소에도 60%를 넘는다 |
| `web` | ALB의 `TargetResponseTime`, `HTTPCode_Target_5XX_Count` [37] | 응답 시간이 평소의 두 배로 늘어난 채 이어진다. 5xx가 늘어난다 |
| RDS | `CPUUtilization` [18] | 평소 50%, 몰릴 때 80%를 넘는다 |
| RDS(T 계열) | `CPUCreditBalance` [18] | 줄어들기만 하고 회복하지 못한다. T 계열을 벗어날 때다 |
| RDS | `DatabaseConnections` [18] | `max_connections`의 70%를 넘는다. `web`의 작업 수를 늘리기 전에 위의 계산을 다시 한다 |
| RDS | `FreeStorageSpace` [18] | 할당한 크기의 20% 아래. 자동 확장을 켜 뒀으면 10%에서 늘어난다 [51] |
| `worker` | 로그의 `안내 발송: … result=sent`가 찍히는 시간대 | 8시의 발송이 9시를 넘겨 이어진다 |
| ElastiCache | 노드의 CPU와 크레딧 | 요청 수 제한을 Redis로 옮긴 뒤 `web`의 응답 시간이 Redis 호출 때문에 늘어난다 |
| 가용성 | 장애의 비용 | 접수를 못 받는 몇 분이 문제가 되기 시작하면 RDS를 다중 가용 영역으로 바꾼다. 부하와 무관하다 |

ElastiCache의 지표 이름은 공식 문서에서 확인하지 않았다. 크레딧 지표가 `CPUCreditUsage`, `CPUCreditBalance`라는 것까지만 확인했다 [52].

**예상되는 병목과 찾는 법**

부하 시험을 하지 않았으므로 아래는 코드를 읽고 한 예상이다. 순서는 먼저 올 것으로 보는 순서다. 번호가 없는 것은 우리의 판단이다.

| 순서 | 예상되는 병목 | 왜 여기인가 | 무엇이 늘 때 오는가 |
|---|---|---|---|
| 1 | 관리자 목록의 쿼리 | 검색은 이름과 이메일의 부분 일치(`icontains`)라 색인을 쓰지 못하고 걸러진 행을 모두 읽는다. 이름, 이메일, 교육으로 정렬하면 한글 순서(`ko-x-icu`)로 전체를 정렬한 뒤 20건을 자른다. 행마다 안내의 상태를 붙이는 하위 쿼리가 있고, 쪽 수를 세는 쿼리가 한 번 더 돈다. 색인은 연락 가능 날짜와 접수 시각에만 있다 | 요청 수가 아니라 **쌓인 신청의 수**. 접수가 한가해도 데이터가 쌓이면 느려진다 |
| 2 | 접수가 몰리는 순간의 `web` | Gunicorn이 작업 하나에 워커 2 × 스레드 4다. 동시에 처리하는 요청이 8건이고, 그보다 많이 오면 줄을 선다. 요청 하나는 가볍다(트랜잭션 하나, 쿼리 몇 개) | **동시에 오는 요청의 수**. 모집을 여는 시각처럼 짧게 몰릴 때 |
| 3 | 아침 8시의 발송 | 워커가 한 통씩 보내고 동시 실행이 2다. 그보다 먼저 SES의 초당 한도에 닿는다 [1][2]. 한도를 넘겨 거절되면 실패한 시도로 세어진다 | **같은 날짜를 고른 신청의 수** |
| 4 | DB의 연결 수 | `web` 작업 하나가 연결을 8개까지 쓴다. 작업을 늘리면 그만큼 는다(위의 계산) | `web`의 작업 수. 2번을 풀려고 늘릴 때 따라온다 |
| 5 | Sheets 내보내기 | 요청 안에서 실행해 스레드 하나를 25초까지 잡는다. 다만 동시에 하나만 돌고 2,000행까지라 상한이 정해져 있다 | 늘지 않는다. 병목이 되기 전에 상한에 닿는다 |

1번이 2번보다 먼저인 이유는, 접수는 몰려도 요청 하나가 가볍고 `web`을 늘리면 풀리지만, 목록의 쿼리는 서버를 늘려도 풀리지 않기 때문이다. 풀려면 쿼리를 고친다. 부분 일치 검색에 맞는 색인(PostgreSQL의 `pg_trgm`)을 두거나, 목록의 기본 범위를 최근 몇 달로 좁히거나, 쪽 수를 세지 않는 방식으로 바꾼다. 어느 것이 맞는지는 실제 쿼리의 실행 계획을 보고 정한다.

**찾는 순서.** 느려졌다는 것은 사용자 쪽의 지표로 알고, 어디가 느린지는 층을 하나씩 좁혀 찾는다.

1. **느려졌는가.** ALB의 `TargetResponseTime`과 5xx의 수 [37]. 평소의 값을 알아야 하므로 처음부터 본다.
2. **어느 층인가.** 같은 시각의 지표를 나란히 본다.
   - `web`의 CPU가 높다 [53] → 요청이 많거나 요청 하나가 무겁다. 3으로 간다.
   - `web`의 CPU는 낮은데 응답이 느리다 → 기다리고 있다. RDS의 `CPUUtilization`과 `DatabaseConnections` [18]를 본다. DB가 바쁘면 쿼리다(1번 병목).
   - 둘 다 한가한데 느리다 → 바깥을 부르는 요청이다. 이 서비스에서는 Sheets 내보내기와, Redis가 멈췄을 때의 수동 발송(응답에 6초쯤 걸린다)뿐이다.
3. **어느 요청인가.** 주소별로 걸린 시간을 접근 로그에서 본다. Nginx의 로그(`docker/nginx/default.conf`)는 요청마다 전체 시간과 앱이 답하는 데 걸린 시간을 적고, Gunicorn의 로그(`docker/gunicorn.conf.py`)도 앱이 쓴 시간을 적는다. 두 로그 모두 쿼리 문자열은 남기지 않는다. 전체 시간은 긴데 앱의 시간이 짧으면 앱 앞에서 줄을 선 것이고(2번 병목), 앱의 시간이 길면 그 요청이 무거운 것이다. 목록(`/manage/`, `/api/v1/manage/applications/`)이 느리면 1번, 접수(`POST /api/v1/applications/`)가 느리면 2번이나 4번이다. ALB도 요청마다의 로그를 남길 수 있다고 알고 있지만 공식 문서에서 확인하지 않았다.
4. **어느 쿼리인가.** PostgreSQL의 `pg_stat_statements`로 시간을 많이 쓴 쿼리를 찾고, 그 쿼리를 `EXPLAIN (ANALYZE, BUFFERS)`로 본다. 전체를 읽는지(Seq Scan), 정렬이 디스크로 넘어가는지를 본다. RDS에서 이 확장을 켜는 방법과 RDS의 성능 분석 도구는 공식 문서에서 확인하지 않았다.
5. **발송은 따로 본다.** 웹의 지표에 드러나지 않는다. 워커의 로그에서 그날의 마지막 `result=sent`가 찍힌 시각을 보고, 안내 기록의 오류 종류에 SES의 거절이 쌓이는지 본다.

**운영 전에 한 번 해 볼 것.** 위의 순서는 문제가 생긴 뒤의 것이다. 미리 알려면 부하 시험을 한다. 시험 환경의 DB에 예상하는 1~2년 치의 신청을 넣고(쿼리의 병목은 데이터가 있어야 보인다), 접수와 목록 조회를 섞어 동시 요청 수를 올려 가며 응답 시간이 꺾이는 지점을 찾는다. 재야 하는 값은 셋이다. 요청 한 건의 CPU 시간(위의 "20~50밀리초"는 가정이다), 작업 하나가 받는 초당 요청 수, 신청이 몇 건일 때부터 목록이 느려지는지. 이 셋이 나오면 위 표의 크기를 어림이 아니라 잰 값으로 고칠 수 있다.

**Redis를 한 노드로 두는 이유**

- 노드가 하나인 ElastiCache 클러스터는 장애가 나면 데이터를 모두 잃는다 [25].
- 이 서비스는 그것을 견딘다. 큐에는 "지금 보낼 것"만 들어가고 예약은 DB에 있다. Redis가 비워져도 10분 뒤의 정기 실행이 대기 중인 기록을 다시 넣는다.
- 복제 노드를 두면 장애 때 복제 노드로 넘어간다 [25]. 필요해지면 그때 더한다.

**네트워크**

- Fargate 작업은 `awsvpc` 방식으로 작업마다 네트워크 인터페이스를 받는다 [10].
- 비공개 서브넷의 작업이 이미지를 받고 인터넷(Google Sheets, SES)을 부르려면 NAT 게이트웨이가 필요하다. 공개 서브넷에 두면 작업에 공인 IP를 붙여 NAT 없이 나갈 수 있다 [10][11]. ECR은 VPC 엔드포인트로 받을 수도 있다 [11].
- 시작점은 둘 중 하나다. 비용을 줄이려면 작업을 공개 서브넷에 두고 보안 그룹으로 들어오는 길을 ALB에서만 열고, 원칙대로 하려면 비공개 서브넷과 NAT 게이트웨이를 쓴다. NAT 게이트웨이는 켜 둔 시간과 지나간 데이터의 양으로 요금이 붙는다 [31].

## 3. 메일: Amazon SES

이 서비스는 운영에서 메일 발송 서비스를 쓴다고 가정하고 만들었다. 역할을 이렇게 나눈다.

| 일 | 맡는 쪽 |
|---|---|
| 언제 누구에게 보낼지, 같은 안내를 두 번 보내지 않기 | 이 서비스(안내 기록의 잠금과 확인) |
| 발송 서비스가 요청을 받지 못했을 때 다시 시도 | 이 서비스(10분 간격으로 세 번) |
| 받는 쪽 메일 서버로의 전달 | SES |
| 반송과 스팸 신고의 집계 | SES. 이 서비스에는 반영되지 않는다 |

받는 쪽 서버가 일시적으로 거절했을 때 SES가 얼마 동안 다시 시도하는지는 공식 문서에서 확인하지 못했다. 위의 표는 "SES가 요청을 받은 뒤의 전달은 SES의 일이다"까지만 뜻한다.

**연결(SMTP)**

- SES의 SMTP 접속은 모든 연결에 TLS를 요구한다. STARTTLS는 25, 587, 2587번 포트, TLS Wrapper는 465, 2465번 포트다 [3].
- SMTP 계정은 리전마다 따로 만든다. SMTP 비밀번호는 AWS의 비밀 액세스 키와 다른 값이다 [4].
- 발송 코드(`notifications/mail.py`)는 Django의 메일 기능을 쓰므로 그대로다. SMTP 계정과 TLS 사용 여부는 환경변수로 받는다(`EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`). Gmail의 SMTP 서버로 보내 실제 수신함에 도착하는 것을 확인했고 SES로는 해 보지 않았다.

**시험 모드(sandbox)와 운영 전환**

- 새 SES 계정은 시험 모드다. 인증한 주소와 도메인으로만 보낼 수 있고, 24시간에 200통, 초당 1통까지다 [1][2].
- 운영 전환을 신청하면 인증하지 않은 받는 사람에게도 보낼 수 있다. 보내는 쪽 주소(From, Return-Path)는 여전히 인증된 것이어야 한다 [1].
- 신청할 때 메일의 종류를 고른다. 이 서비스의 안내는 받는 사람마다 한 통씩, 신청이라는 행동에 따라 나가므로 "Transactional"이다 [1].
- AWS는 신청에 96시간 안에 첫 답을 준다고 적는다. 도메인을 먼저 인증해 두면 승인이 빠르다고 한다 [1].

**발송 한도**

- 한도는 둘이다. 24시간 동안 보낼 수 있는 수(지난 24시간을 계속 다시 센다)와 초당 받을 수 있는 수. 리전마다 따로다 [2].
- 한도는 메일이 아니라 받는 사람의 수로 센다 [2]. 이 서비스는 메일 한 통에 받는 사람이 하나다.
- 하루 한도를 넘는 요청은 SES가 거절한다 [2]. 이 서비스에서는 그 거절이 발송 실패로 기록되고 10분 뒤에 다시 시도된다.
- 워커는 메일을 한 통씩 보내고 동시 실행이 2다. 발송 속도는 로컬에서 잰 값으로 초당 3통쯤이다(2절. SES에서 잰 값이 아니다). 시험 모드의 한도(초당 1통)보다 빠르므로 발송 속도를 묶어야 한다(7절). 운영 전환 뒤에는 계정의 초당 한도를 확인한다. 아침 8시에 몰리는 양이 하루 한도 안인지도 확인하고, 모자라면 한도를 올려 달라고 요청한다 [2].

**도메인 인증**

- **DKIM**: 도메인에 Easy DKIM을 켜면 SES가 그 도메인에서 보내는 모든 메일에 2048비트 DKIM 서명을 붙인다. 도메인의 DNS에 레코드를 넣어야 한다 [6].
- **SPF**: 따로 설정하지 않으면 SES는 `amazonses.com`의 하위 도메인을 반송 주소(MAIL FROM)의 도메인으로 쓰고, SPF 검사는 그 도메인으로 통과한다. 자기 도메인의 하위 도메인을 쓰려면(custom MAIL FROM) 그 하위 도메인에 MX 레코드 하나와 SPF(TXT) 레코드를 넣는다 [7].
- **DMARC**: SPF나 DKIM 가운데 하나라도 보이는 발신 주소(From)의 도메인과 맞으면 통과한다 [8]. 그래서 Easy DKIM만으로도 DMARC를 통과할 수 있고, custom MAIL FROM은 SPF 쪽도 맞추고 싶을 때 더한다 [7][8].
- DMARC 정책은 도메인의 `_dmarc` TXT 레코드에 적는다. AWS는 처음에 감시만 하는 `p=none`으로 시작해 보고서를 본 뒤 올리라고 권한다 [8].

**반송과 스팸 신고**

- AWS는 SES로 메일을 보내려면 반송과 신고를 다루는 체계가 있어야 한다고 적는다. SES는 세 가지 방법으로 알려 준다: 메일, SNS 주제, 이벤트 발행 [9].
- 아무것도 설정하지 않으면 SES가 반송과 신고의 알림을 메일의 반송 주소(없으면 보낸 주소)로 전달한다 [9]. 이 서비스의 발신 주소는 `no-reply@…`이므로, 그 주소를 읽는 사람이 없으면 알림이 버려진다.
- SES는 계정의 반송률과 신고율을 본다. 반송률이 5% 이상이면 계정을 검토 대상으로 올리고, 10% 이상이면 발송을 멈출 수 있다. 신고율은 0.1% 이상이면 검토, 0.5% 이상이면 발송을 멈출 수 있다 [21].
- 이 서비스는 주소의 주인을 확인하지 않고 신청을 받으므로 틀린 주소가 섞인다. 반송 알림을 받아 기록에 반영하는 연동은 **만들지 않았다**. 운영이라면 알림을 SNS로 받아 안내 기록에 반영하고, 반송된 주소에는 다시 보내지 않게 한다.
- 그 전까지는 SES가 CloudWatch에 내는 `Reputation.BounceRate`와 `Reputation.ComplaintRate`에 알람을 건다 [22].

**한 번 더 나가는 메일**

메일이 나간 직후 결과를 적기 전에 워커가 멈추면 같은 메일이 한 번 더 나갈 수 있다. 이 한계는 `docs/spec.md` 8절에 있다. SES의 SMTP 접속에 중복 요청을 걸러 내는 기능이 있는지는 공식 문서에서 확인하지 못했다.

## 4. 스케줄러를 하나로 유지하기

스케줄러(Celery beat)가 둘이면 정기 작업이 두 번씩 만들어진다.

- `scheduler`는 원하는 작업 수(`desiredCount`)가 1인 ECS 서비스로 둔다. 자동 확장을 걸지 않는다.
- 배포할 때 새 작업이 먼저 뜨지 않게 한다. ECS의 롤링 배포는 두 값으로 순서가 정해진다 [29][30].
  - `maximumPercent`: 배포 중에 동시에 있을 수 있는 작업 수의 상한. 원하는 수에 대한 비율이고 내림한다.
  - `minimumHealthyPercent`: 배포 중에 유지해야 하는 정상 작업 수의 하한. 올림한다.
  - 기본값은 최대 200%, 최소 100%다 [30]. 작업 수가 1이면 새 작업을 먼저 띄우고 옛 작업을 내린다. 스케줄러가 잠깐 둘이 된다.
  - **최대 100%, 최소 0%로 둔다.** 작업 수가 1이면 동시에 하나만 있을 수 있으므로 옛 작업을 내린 뒤 새 작업을 띄운다 [29][30].
- 그 사이 스케줄러가 없는 시간이 생기지만 잃는 것이 없다. 정기 작업은 10분마다 돌고 "지금 보낼 기록"을 매번 다시 조회한다.
- 그래도 둘이 겹친 경우를 견딘다. 넘기기 작업이 두 번 돌면 같은 기록의 발송 작업이 두 번 큐에 들어가지만, 발송 함수가 기록의 행을 잠그고 대기 상태인지 확인하므로 메일은 한 통이다. 이것은 테스트로 확인한 동작이다.

## 5. 모니터링과 알림

이 서비스에는 정기 작업의 실행 기록이나 "멈췄다"는 화면 표시가 없다. 발송 작업이 멈추면 당일에는 화면에 드러나지 않고 다음 날 "실패"으로 보인다. 멈춘 것을 그날 잡는 일은 여기서 한다.

**로그**

- Fargate 작업의 로그 설정에 `awslogs` 드라이버를 쓰면 컨테이너의 표준 출력과 표준 오류가 CloudWatch Logs로 간다 [10][32].
- CloudWatch Logs는 기본으로 로그를 **기한 없이** 보관한다. 로그 그룹마다 보관 기간을 정해야 한다. 기간이 지난 로그가 실제로 지워지기까지는 보통 72시간까지 더 걸린다 [33].
- 이 서비스의 로그에는 신청자의 이름, 이메일, 주소가 없고 번호만 있다. 그래도 보관 기간을 정한다(예: 30일).
- 웹의 로그에는 요청 번호가 붙는다. 신청자가 오류 화면의 문의 번호를 알려 주면 그 번호로 찾는다.

**워커와 스케줄러가 멈춘 것을 잡는 방법**

워커는 넘기기 작업이 돌 때마다 `안내 발송 넘기기: queued=…`를 로그에 쓴다. 스케줄러, Redis, 워커 가운데 어느 것이 멈춰도 이 줄이 끊긴다.

1. 워커의 로그 그룹에 이 문구를 세는 지표 필터를 만든다. 지표 필터는 로그의 문구를 숫자 지표로 바꾼다 [34].
2. 그 지표의 30분 합계가 1보다 작으면 울리는 알람을 건다.
3. 알람의 "데이터가 없을 때"를 **위반(`breaching`)** 으로 둔다 [35]. 지표 필터는 그 시간에 로그가 하나도 들어오지 않으면 값을 내지 않는다 [34]. 워커가 죽으면 값이 0이 아니라 "없음"이 되므로, 없음을 위반으로 봐야 알람이 울린다.

지표 필터는 만든 뒤에 들어온 로그만 센다 [34]. 문구는 코드의 로그 문구에 기대므로, 문구를 바꾸면 필터도 바꿔야 한다.

**그 밖의 알람**

| 잡으려는 것 | 지표 |
|---|---|
| 작업이 계속 죽음 | Container Insights를 켜면 서비스별 `RunningTaskCount`가 나온다. 실행 중인 작업이 없는 서비스는 지표를 내지 않는다 [36] |
| 안내가 실패로 굳음 | 로그의 `안내 발송: … result=failed`를 세는 지표 필터 [34] |
| 발송 오류, 넘기기 오류 | 로그의 `안내 발송 오류`, `안내 발송 넘기기 오류` |
| 웹의 오류 | ALB의 `HTTPCode_Target_5XX_Count`, `TargetResponseTime`, `UnHealthyHostCount` [37] |
| 로그인 대입 | 로그의 `login refused: too many failures` |
| DB | RDS의 `CPUUtilization`, `FreeStorageSpace`, `DatabaseConnections` [18] |
| 메일 평판 | SES의 `Reputation.BounceRate`, `Reputation.ComplaintRate` [22] |

**상태 확인**

- ALB는 대상 그룹의 설정대로 각 대상에 상태 확인 요청을 보낸다. 경로를 정할 수 있고, 성공으로 보는 응답 코드의 기본값은 200이다 [23].
- 경로는 `/healthz`로 둔다. DB를 보지 않는 가벼운 확인이고 허용 호스트 검사보다 먼저 답한다. 상태 확인 요청은 서비스의 도메인이 아닌 이름으로 오므로 이 순서가 필요하다.
- 워커와 스케줄러는 요청을 받지 않는다. 위의 로그 지표로 본다.

## 6. 백업과 파기

**백업**

- RDS는 자동 백업을 보관 기간만큼 저장하고, 그 기간 안의 어느 시점으로든 복구할 수 있다 [15].
- 보관 기간은 0일에서 35일 사이로 정한다. 0은 자동 백업을 끈다. 콘솔로 만들면 기본값이 7일, API나 CLI로 만들면 1일이다 [15].
- 시점 복구는 원래 인스턴스를 고치지 않고 **새 인스턴스를 만든다** [16]. 복구한 뒤 서비스가 새 인스턴스를 보도록 접속 주소를 바꿔야 한다.
- 배포 전에 수동 스냅샷을 찍는다. 수동 스냅샷은 보관 기간의 적용을 받지 않고 만료되지 않는다 [17].
- Redis는 백업하지 않는다. 잃어도 되는 것만 들어 있다.

**지운 신청과 백업**

- 이 서비스는 신청을 삭제하면 그 자리에서 실제로 지운다. 그러나 자동 백업에는 보관 기간이 끝날 때까지 남는다. 보관 기간을 짧게 잡는 이유다.
- 수동 스냅샷은 만료되지 않으므로 [17], 찍어 둔 스냅샷에는 그 뒤에 지운 신청이 계속 남는다. 배포가 끝나면 지우는 것을 절차에 넣는다.
- 백업에서 복구하면 그 사이에 지운 신청이 되살아난다. 복구 절차에 "복구한 뒤 그 기간의 삭제 로그(`application deleted id=…`)를 보고 다시 지운다"를 넣는다.

**보유 기간이 지난 신청의 파기**

- 지금은 담당자가 지우지 않은 신청이 계속 남는다. 모집 마감일이 지나 미처리가 된 신청도 같다. 자동 파기는 만들지 않았다.
- 만든다면 `docs/spec.md` 5절 "보유 기간"의 방식이다. 보유 기간을 설정값으로 두고, 매일 한 번 도는 정기 작업이 기간이 지난 신청을 삭제 서비스로 지운다. 지금의 스케줄에 작업 하나를 더하면 된다.
- 이미 내보낸 스프레드시트는 이 서비스가 회수하지 못한다. 운영 절차로 다룬다.

## 7. 배포 전에 더할 것

**지금의 코드에 없다.** 로컬 실행에는 필요하지 않아서 넣지 않았다. 배포하려면 먼저 더한다.

| 항목 | 지금 | 더할 것 |
|---|---|---|
| HTTPS 뒤의 설정 | 없다 | ALB는 클라이언트가 쓴 프로토콜을 `X-Forwarded-Proto` 헤더로 넘긴다 [38]. Django가 이 헤더를 믿게 하고, 세션과 CSRF 쿠키를 HTTPS에서만 보내게 한다 |
| Nginx의 `X-Forwarded-Proto` | `docker/nginx/default.conf`가 이 헤더를 자기가 받은 연결의 값(`$scheme`)으로 덮어쓴다 | ALB 뒤에서는 Nginx가 받는 연결이 HTTP라서 ALB가 넘긴 `https`가 `http`로 바뀐다. ALB의 값을 그대로 넘기게 고친다 |
| 요청 수 제한의 캐시 | 프로세스 안의 메모리라 워커마다 따로 센다 | 캐시를 Redis로 바꿔 모든 작업이 함께 센다. 신청 접수와 로그인 실패의 제한이 설정값대로 된다 |
| 정적 파일 | 초기화 컨테이너가 볼륨에 모은다 | 이미지를 만들 때 모아 Nginx 이미지에 담는다 |
| 정적 파일의 캐시 | 파일 이름에 해시가 없어 브라우저가 매번 바뀌었는지 묻게 한다(`docker/nginx/default.conf`) | 모을 때 이름에 해시를 붙이고(Django의 `ManifestStaticFilesStorage`) 길게 캐시한다. 배포한 뒤 예전 스크립트가 남는 일이 없고 요청도 준다 |
| 업로드 이미지 | 로컬 볼륨 | S3에 저장하게 한다 |
| 발송 속도의 제한 | 워커가 낼 수 있는 만큼 보낸다(동시 실행 2) | SES의 초당 한도보다 빠르지 않게 발송 작업의 속도를 묶는다. 한도를 넘겨 거절된 요청이 실패한 시도로 세어지기 때문이다 [2] |
| 담당자 계정을 만드는 방법 | 샘플 데이터 명령만 계정을 만든다 | 계정을 만드는 관리 명령. 운영에서는 샘플 데이터를 넣지 않으므로 이것이 없으면 로그인할 계정이 없다 |
| Google 서비스 계정 키 | 파일의 경로를 받는다 | ECS가 넣어 주는 것은 환경변수다 [12]. 키의 내용을 환경변수로 받게 고치거나, 시작할 때 파일로 쓴다. `web`에만 준다 |

**환경변수로 바꿀 값**(코드는 이미 받는다)

| 변수 | 운영의 값 |
|---|---|
| `DJANGO_SECRET_KEY` | 임의의 긴 값. 없으면 서버가 시작을 거부한다. `compose.yaml`의 값은 저장소에 공개돼 있어 쓰지 않는다 |
| `SEED_DEMO` | 끈다. 켜면 비밀번호가 공개된 담당자 계정이 생긴다 |
| `DJANGO_DEBUG` | 0 |
| `DJANGO_ALLOWED_HOSTS` | 서비스의 도메인 |
| `CSRF_TRUSTED_ORIGINS` | `https://`로 시작하는 서비스의 주소 |
| `NUM_PROXIES` | 앞에 있는 프록시의 수. ALB는 기본으로 클라이언트의 주소를 `X-Forwarded-For`에 덧붙여 넘긴다 [38]. 그 뒤의 Nginx도 덧붙이므로 ALB와 Nginx를 함께 두면 2다. 틀리면 요청 수 제한이 신청자가 아니라 프록시의 주소를 센다 |
| `POSTGRES_*`, `REDIS_URL` | RDS와 ElastiCache의 주소 |
| `EMAIL_HOST`, `EMAIL_PORT`, `DEFAULT_FROM_EMAIL` | `email-smtp.ap-northeast-2.amazonaws.com` [5], 587 [3], SES에서 인증한 도메인의 발신 주소 [1] |
| `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | 켠다(SES의 SMTP는 TLS가 필수다 [3]), 서울 리전의 SMTP 계정과 그 비밀번호 [4]. 비밀번호는 Secrets Manager에 둔다 |

**그 밖에 정할 것**

- **PostgreSQL의 오류 로그.** `compose.yaml`은 DB가 실패한 행과 실행한 문장을 로그에 쓰지 않게 한다(`log_error_verbosity=terse`, `log_min_error_statement=panic`). RDS에서는 기본 파라미터 그룹의 값을 고칠 수 없으므로 사용자 정의 파라미터 그룹을 만들어 붙인다. 두 파라미터 모두 RDS for PostgreSQL에서 바꿀 수 있는 동적 파라미터다 [39]. 넣지 않으면 제약에 걸린 신청자의 이름, 이메일, 주소가 DB의 로그에 남는다.
- **API 문서를 닫는다.** `/api/docs/`와 `/api/schema/`는 로그인 없이 열린다. 과제에서는 평가를 위해 열어 뒀다. 운영에서는 담당자 전용으로 바꾸거나 내린다.
- **CAPTCHA와 앞단의 제한.** 요청 수 제한만으로는 주소를 바꿔 가며 보내는 자동 제출을 막지 못한다. 공개 신청 폼에 CAPTCHA를 붙인다. ALB 앞에 AWS WAF의 속도 기반 규칙을 두면 너무 빠르게 오는 요청을 묶어 제한할 수 있다 [40].
- **보유 기간과 동의 문구.** 6절.

## 8. 배포의 순서

1. 이미지를 만들어 ECR에 올린다. CI가 이미 같은 이미지를 만들어 설정을 읽어 본다.
2. 초기화 작업을 한 번 실행한다(마이그레이션). 실패하면 여기서 멈춘다.
3. `web`을 새 이미지로 바꾼다. 기본 배포 설정(최소 100%, 최대 200%)이면 새 작업이 뜬 뒤 옛 작업이 내려간다 [30].
4. `worker`와 `scheduler`를 바꾼다. 스케줄러는 옛 작업을 먼저 내린다(4절).

마이그레이션은 옛 코드가 도는 동안 적용된다. 열을 지우거나 이름을 바꾸는 변경은 두 번의 배포로 나눈다.

## 9. 비용

**서울 리전의 금액은 적지 않는다.** 2026-12-01에 가격 페이지를 열었지만 리전별 단가는 읽지 못했다(페이지가 리전을 고르면 값을 채우는 방식이다). 읽은 것은 요금이 붙는 방식과, 페이지의 예시에 쓰인 미국 리전의 단가다. 실제 견적은 아래 링크에서 서울 리전을 골라 다시 계산한다.

| 항목 | 요금이 붙는 방식 | 읽은 값(확인한 날 2026-12-01) |
|---|---|---|
| ECS Fargate | 작업이 쓴 vCPU와 메모리에 초 단위로 [41] | 예시의 미국 동부(버지니아) 단가: vCPU 초당 0.000011244달러, GB 초당 0.000001235달러 [41] |
| RDS for PostgreSQL | 인스턴스를 켜 둔 시간, 준비한 저장 공간, 백업 저장 공간 [42] | 인스턴스의 단가는 읽지 못했다 |
| ElastiCache | 노드를 켜 둔 시간 [43] | 노드의 단가는 읽지 못했다 |
| ALB | 켜 둔 시간과 사용한 용량 단위(LCU) [44] | 예시의 단가: 시간당 0.0225달러, LCU 시간당 0.008달러. 예시의 리전은 적혀 있지 않았다 [44] |
| NAT 게이트웨이 | 켜 둔 시간과 지나간 데이터의 양 [31] | 예시의 미국 동부(오하이오) 단가: 시간당 0.045달러, GB당 0.045달러 [31] |
| SES | 보낸 메일의 수 [45] | 개별 요금은 1,000통에 0.10달러, Essentials 요금제는 1,000통에 0.16달러로 적혀 있다 [45] |
| Secrets Manager | 비밀값의 수와 호출 수 [46] | 비밀값 하나에 한 달 0.40달러, 호출 10,000번에 0.05달러 [46] |
| Parameter Store | 표준 파라미터는 추가 요금이 없다 [47] | |

**계산의 예(미국 리전의 예시 단가로. 서울의 금액이 아니다)**

- Fargate 작업 하나(0.25 vCPU, 0.5GB)를 한 달(730시간) 켜 두면: vCPU가 0.25 × 0.000011244 × 3,600 × 730 ≈ 7.39달러, 메모리가 0.5 × 0.000001235 × 3,600 × 730 ≈ 1.62달러. 합해 9달러쯤이고 작업 넷이면 36달러쯤이다.
- NAT 게이트웨이 하나는 켜 둔 시간만으로 0.045 × 730 ≈ 33달러다. 작은 구성에서는 Fargate 전체와 비슷한 고정비가 된다. 2절의 "네트워크"에서 NAT 없이 시작하는 안을 적은 이유다.
- ALB는 켜 둔 시간만으로 0.0225 × 730 ≈ 16달러이고 여기에 LCU가 붙는다.
- SES는 하루 300통을 보내도 한 달 9,000통이다. 1,000통에 0.16달러로 계산해도 1.5달러가 안 된다.

커지면 먼저 늘어나는 것은 `web`의 작업 수와 RDS의 크기다(2절 "규모에 따른 크기"). 위의 계산은 1단계의 크기를 기준으로 했다.

## 참고한 공식 문서

2026-12-01에 열어 본 페이지다. "뒷받침하는 주장"은 이 문서에서 그 번호를 단 문장이다.

| # | 주제 | 뒷받침하는 주장 | 링크 |
|---|---|---|---|
| 1 | SES 운영 전환 | 시험 모드의 제한(인증한 주소만, 24시간 200통, 초당 1통), 전환 뒤에도 보내는 주소는 인증 필요, 메일 종류의 선택, 96시간 안의 첫 답 | https://docs.aws.amazon.com/ses/latest/dg/request-production-access.html |
| 2 | SES 발송 한도 | 한도의 두 종류, 리전별, 받는 사람 수로 셈, 초과 시 거절, 한도 증가 요청 | https://docs.aws.amazon.com/ses/latest/dg/manage-sending-quotas.html |
| 3 | SES SMTP 접속 | TLS 필수, STARTTLS와 TLS Wrapper의 포트 | https://docs.aws.amazon.com/ses/latest/dg/smtp-connect.html |
| 4 | SES SMTP 계정 | 리전마다 따로, 비밀 액세스 키와 다른 비밀번호 | https://docs.aws.amazon.com/ses/latest/dg/smtp-credentials.html |
| 5 | SES 엔드포인트 | 서울 리전의 SMTP 접속 주소 | https://docs.aws.amazon.com/general/latest/gr/ses.html |
| 6 | Easy DKIM | 2048비트 서명, DNS 레코드 필요 | https://docs.aws.amazon.com/ses/latest/dg/send-email-authentication-dkim-easy.html |
| 7 | custom MAIL FROM | 기본 MAIL FROM은 `amazonses.com`의 하위 도메인, 자기 도메인을 쓰려면 MX 하나와 SPF 레코드 | https://docs.aws.amazon.com/ses/latest/dg/mail-from.html |
| 8 | DMARC | SPF나 DKIM 가운데 하나가 맞으면 통과, `_dmarc` TXT 레코드, `p=none`으로 시작 | https://docs.aws.amazon.com/ses/latest/dg/send-email-authentication-dmarc.html |
| 9 | SES 알림 | 반송과 신고를 다루는 체계가 필요, 알리는 세 방법, 설정하지 않으면 반송 주소로 전달 | https://docs.aws.amazon.com/ses/latest/dg/monitor-sending-activity-using-notifications.html |
| 10 | Fargate 작업 정의 | 허용되는 CPU와 메모리의 조합, `awsvpc`, 공개·비공개 서브넷에서 이미지를 받는 조건, `awslogs` | https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-tasks-services.html |
| 11 | Fargate 네트워크 | 공인 IP, NAT 게이트웨이, ECR의 VPC 엔드포인트 | https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-task-networking.html |
| 12 | ECS와 Secrets Manager | 비밀값을 환경변수로 넣기, 작업 실행 역할의 권한 | https://docs.aws.amazon.com/AmazonECS/latest/developerguide/secrets-envvar-secrets-manager.html |
| 13 | ECS와 Parameter Store | 파라미터를 환경변수로 넣기 | https://docs.aws.amazon.com/AmazonECS/latest/developerguide/secrets-envvar-ssm-paramstore.html |
| 14 | ECS 단독 작업 | 서비스에 속하지 않는 작업의 실행, Fargate는 용량을 관리하지 않아도 됨 | https://docs.aws.amazon.com/AmazonECS/latest/developerguide/standalone-tasks.html |
| 15 | RDS 백업 | 자동 백업과 보관 기간, 기간 안의 시점 복구 / 보관 기간의 범위와 기본값 | https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.html , https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.BackupRetention.html |
| 16 | RDS 시점 복구 | 새 인스턴스를 만든다 | https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html |
| 17 | RDS 수동 스냅샷 | 보관 기간의 적용을 받지 않고 만료되지 않는다 | https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_CreateSnapshot.html |
| 18 | RDS 지표 | `CPUUtilization`, `FreeStorageSpace`, `DatabaseConnections`, T 계열은 개발과 시험용으로 권장 | https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-metrics.html |
| 19 | RDS PostgreSQL 버전 | PostgreSQL 17 지원 | https://docs.aws.amazon.com/AmazonRDS/latest/PostgreSQLReleaseNotes/postgresql-versions.html |
| 20 | RDS 다중 가용 영역 | 다른 가용 영역의 동기 복제 대기 인스턴스 | https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZSingleStandby.html |
| 21 | SES 검토 절차 | 반송률 5%와 10%, 신고율 0.1%와 0.5% | https://docs.aws.amazon.com/ses/latest/dg/faqs-enforcement.html |
| 22 | SES 평판 알람 | `Reputation.BounceRate`, `Reputation.ComplaintRate`에 CloudWatch 알람 | https://docs.aws.amazon.com/ses/latest/dg/reputationdashboard-cloudwatch-alarm.html |
| 23 | ALB 상태 확인 | 경로와 성공 코드의 설정, 기본 성공 코드 200 | https://docs.aws.amazon.com/elasticloadbalancing/latest/application/target-group-health-checks.html |
| 24 | ALB HTTPS 리스너 | 인증서가 필요하다 | https://docs.aws.amazon.com/elasticloadbalancing/latest/application/create-https-listener.html |
| 25 | ElastiCache | 지원 엔진과 노드 기반 클러스터 / 한 노드는 장애 때 데이터를 모두 잃음, 복제 노드와 장애 조치 | https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/WhatIs.html , https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/Replication.html |
| 26 | S3 버전 관리 | 한 객체의 여러 버전을 보관하고 되돌림 | https://docs.aws.amazon.com/AmazonS3/latest/userguide/Versioning.html |
| 27 | ECR | 컨테이너 이미지 저장소 | https://docs.aws.amazon.com/AmazonECR/latest/userguide/what-is-ecr.html |
| 28 | ECS와 EFS | Fargate는 플랫폼 버전 1.4.0 이상에서 EFS 지원 | https://docs.aws.amazon.com/AmazonECS/latest/developerguide/efs-volumes.html |
| 29 | ECS 롤링 배포 | `minimumHealthyPercent`와 `maximumPercent`의 뜻과 올림·내림 | https://docs.aws.amazon.com/AmazonECS/latest/developerguide/deployment-type-ecs.html |
| 30 | ECS 서비스 정의 | 두 값의 기본값(100%, 200%), `desiredCount` | https://docs.aws.amazon.com/AmazonECS/latest/developerguide/service_definition_parameters.html |
| 31 | VPC 가격 | NAT 게이트웨이의 요금 방식과 예시 단가 | https://aws.amazon.com/vpc/pricing/ |
| 32 | ECS 로그 | `awslogs`가 표준 출력과 표준 오류를 CloudWatch Logs로 보냄 | https://docs.aws.amazon.com/AmazonECS/latest/developerguide/using_awslogs.html |
| 33 | CloudWatch Logs 보관 | 기본은 기한 없음, 로그 그룹별 보관 기간, 삭제까지 72시간 | https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/Working-with-log-groups-and-streams.html |
| 34 | 지표 필터 | 로그의 문구를 지표로, 만든 뒤의 로그만, 로그가 없으면 값을 내지 않음 | https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/MonitoringLogData.html |
| 35 | 알람과 없는 데이터 | `breaching`으로 두면 없는 데이터를 위반으로 본다 | https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/alarms-and-missing-data.html |
| 36 | Container Insights | `RunningTaskCount`, 실행 중인 작업이 없으면 지표가 없음 | https://docs.aws.amazon.com/AmazonECS/latest/developerguide/cloudwatch-container-insights.html |
| 37 | ALB 지표 | `HTTPCode_Target_5XX_Count`, `TargetResponseTime`, `UnHealthyHostCount` | https://docs.aws.amazon.com/elasticloadbalancing/latest/application/load-balancer-cloudwatch-metrics.html |
| 38 | ALB의 헤더 | `X-Forwarded-For`에 클라이언트 주소를 덧붙임(기본), `X-Forwarded-Proto` | https://docs.aws.amazon.com/elasticloadbalancing/latest/application/x-forwarded-headers.html |
| 39 | RDS PostgreSQL 파라미터 | 기본 파라미터 그룹은 고칠 수 없음, `log_error_verbosity`와 `log_min_error_statement`는 동적 파라미터 | https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Appendix.PostgreSQL.CommonDBATasks.Parameters.html |
| 40 | WAF 속도 기반 규칙 | 너무 빠르게 오는 요청을 묶어 제한 | https://docs.aws.amazon.com/waf/latest/developerguide/waf-rule-statement-type-rate-based.html |
| 41 | Fargate 가격 | 요금 방식과 예시 단가 | https://aws.amazon.com/fargate/pricing/ |
| 42 | RDS for PostgreSQL 가격 | 요금 방식 | https://aws.amazon.com/rds/postgresql/pricing/ |
| 43 | ElastiCache 가격 | 요금 방식 | https://aws.amazon.com/elasticache/pricing/ |
| 44 | ELB 가격 | ALB의 요금 방식과 예시 단가 | https://aws.amazon.com/elasticloadbalancing/pricing/ |
| 45 | SES 가격 | 메일 1,000통의 단가 | https://aws.amazon.com/ses/pricing/ |
| 46 | Secrets Manager 가격 | 비밀값과 호출의 단가 | https://aws.amazon.com/secrets-manager/pricing/ |
| 47 | Systems Manager 가격 | Parameter Store 표준 파라미터는 추가 요금 없음 | https://aws.amazon.com/systems-manager/pricing/ |
| 48 | RDS 인스턴스의 사양 | `db.t4g`와 `db.m7g`의 vCPU와 메모리 | https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.DBInstanceClass.Summary.html |
| 49 | RDS 인스턴스 클래스의 종류 | 버스트형의 기준 성능, `db.t4g`의 Unlimited 방식과 추가 요금 | https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.DBInstanceClass.Types.html |
| 50 | RDS의 한도 | PostgreSQL `max_connections`의 기본 계산식, `DBInstanceClassMemory`의 뜻 | https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/CHAP_Limits.html |
| 51 | RDS 저장 공간의 자동 확장 | 늘어나는 조건(10%, 5분), 줄일 수 없음 | https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIOPS.Autoscaling.html |
| 52 | ElastiCache 노드의 종류 | 노드별 메모리, 버스트형 노드의 크레딧과 기준 성능 | https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/CacheNodes.SupportedTypes.html |
| 53 | ECS 서비스의 자동 확장 | 평균 CPU·메모리 사용률 지표, 목표값으로 작업 수 조절 | https://docs.aws.amazon.com/AmazonECS/latest/developerguide/service-auto-scaling.html |

**공식 문서에서 확인하지 못해 적지 않았거나 "확인하지 못했다"고 적은 것**

- 서울 리전의 단가 전부와 한 달 합계.
- 받는 쪽 서버가 일시적으로 거절했을 때 SES가 다시 시도하는 기간.
- SES의 SMTP 접속에 중복 요청을 걸러 내는 기능이 있는지.
- 인증서를 어느 서비스로 발급하는지. 확인한 것은 "HTTPS 리스너에 인증서가 필요하다"까지다.
- CloudWatch 알람을 담당자에게 전달하는 구체적인 방법.
- 규모별 크기를 뒷받침하는 측정값. 요청 한 건의 처리 시간과 인스턴스별 처리량은 재지 않았다. 2절의 크기는 가정에서 계산한 어림이다.
- ElastiCache 노드의 CPU 지표 이름, 운영 전환 뒤 SES 계정에 주어지는 초당 한도의 값.
