#include <Servo.h>

Servo servo;

#define trig 10
#define echo 11

// --- 설정 (중앙 0도 기준) ---
int angle = 0;         // 시작 각도 (0 = 중앙/정면)
int step = 1;          // 1도씩 정밀 이동
bool direction = true; // true: 오른쪽(+방향), false: 왼쪽(-방향)
int limit = 90;        // 좌우 가동 범위 (90도씩 = 총 180도)

void setup() {
  Serial.begin(9600);
  pinMode(trig, OUTPUT);
  pinMode(echo, INPUT);

  // 시작 시 중앙(90도)으로 부드럽게 이동 후 연결
  servo.write(90); 
  delay(1000);
  servo.attach(9);
}

void loop() {
  // 1. 논리적 각도 업데이트 (-90 ~ +90 왕복)
  if (direction) {
    angle += step;
    if (angle >= limit) direction = false;
  } else {
    angle -= step;
    if (angle <= -limit) direction = true;
  }

  // 2. 실제 서보 명령 (내 0도가 서보의 90도가 되도록 변환)
  // angle이 -90이면 -> 0도(왼쪽 끝)
  // angle이 0이면   -> 90도(중앙/정면)
  // angle이 90이면  -> 180도(오른쪽 끝)
  servo.write(angle + 90);

  // 3. 초음파 거리 측정 (변화 없음)
  digitalWrite(trig, LOW); delayMicroseconds(2);
  digitalWrite(trig, HIGH); delayMicroseconds(10);
  digitalWrite(trig, LOW);
  long duration = pulseIn(echo, HIGH, 30000); // 30ms 타임아웃 추가
  float distance = ((float)(340 * duration) / 10000) / 2;

  // 4. JSON 출력 (중앙 0도 기준 각도를 전송)
  Serial.print("{\"angle\": ");
  Serial.print(angle); 
  Serial.print(", \"dist\": ");
  Serial.print(distance);
  Serial.print(", \"detected\": ");
  Serial.print((distance < 10 && distance > 0) ? 1 : 0);
  Serial.println("}");

  // 서보 이동 및 전력 안정을 위한 지연
  delay(40); 
}