# 실시간 레이더 스캔 및 비전 AI 분석 시스템

라즈베리 파이 4를 메인 서버로 사용하는 실시간 물체 탐지 및 AI 분석 시스템입니다.

## 시스템 구성

### 하드웨어

- **라즈베리 파이 4**: 메인 서버
- **USB 카메라**: 비전 AI 분석용
- **아두이노**: 서보모터 + 초음파 센서 제어
  - 서보모터: 9번 핀
  - 초음파 센서: Trig 10번, Echo 11번 핀
  - 시리얼: 9600 baud

### 소프트웨어

- **FastAPI**: 비동기 웹 서버
- **YOLOv8n**: 경량 객체 탐지 AI
- **OpenCV**: 카메라 제어 및 영상 처리
- **aioserial**: 비동기 시리얼 통신

## 설치 방법

### 1. 시스템 패키지 설치

```bash
sudo apt install -y libopencv-dev python3-dev
```

### 2. Python 의존성 설치

```bash
cd /path/to/Raspberry

# 빌드 도구 최신화 (필수)
pip3 install --break-system-packages --upgrade pip setuptools wheel

# 의존성 설치
pip3 install --break-system-packages -r requirements.txt
```

**또는 requirements.txt 없이 직접 설치:**

```bash
pip3 install --break-system-packages --upgrade pip setuptools wheel
pip3 install --break-system-packages "fastapi>=0.115.0" "uvicorn[standard]>=0.30.0" "aioserial>=1.3.1"
pip3 install --break-system-packages "opencv-python>=4.10.0" "ultralytics>=8.3.0" "numpy>=2.1.0"
pip3 install --break-system-packages jinja2 python-multipart
```

### 3. 시리얼 포트 권한 설정

```bash
sudo usermod -a -G dialout $USER
# 로그아웃 후 다시 로그인
```

### 4. 시리얼 포트 확인

```bash
ls /dev/ttyACM* /dev/ttyUSB*
```

시리얼 포트가 `/dev/ttyACM0`이 아닌 경우, `main.py`와 `serial_reader.py`에서 포트 경로를 수정하세요.

## 실행 방법

### 1. 서버 시작

```bash
cd /path/to/Raspberry
python3 main.py
```

### 2. 웹 대시보드 접속

브라우저에서 다음 주소로 접속:

```
http://라즈베리파이IP:8000
```

로컬에서 접속 시:

```
http://localhost:8000
```

## API 엔드포인트

### GET /

메인 대시보드 페이지

### GET /video

MJPEG 형식의 실시간 영상 스트리밍

- YOLO 분석 결과 (바운딩 박스 및 라벨)
- 현재 서보 각도 및 거리 오버레이

### GET /status

JSON 형식의 현재 시스템 상태

**응답 예시:**

```json
{
  "angle": 90,
  "distance": 15.2,
  "detected": 1,
  "yolo_processing": false,
  "last_objects": [
    {
      "class": "person",
      "confidence": 0.85,
      "bbox": [100, 150, 300, 400]
    }
  ]
}
```

## 시스템 동작 원리

### 1. 레이더 스캔

- 아두이노가 서보모터를 0~180도 구간으로 왕복 스캔
- 각 각도에서 초음파 센서로 거리 측정
- 30cm 이내 물체 감지 시 `detected: 1` 전송

### 2. Edge 트리거

- `detected` 값이 0→1로 변하는 순간만 감지
- 불필요한 YOLO 분석 최소화

### 3. YOLO 분석

- Edge 트리거 발생 시 현재 카메라 프레임 캡처
- 비동기 큐에 추가하여 순차 처리
- 분석 중에는 최신 프레임 1개만 유지 (메모리 효율)

### 4. 웹 대시보드

- 실시간 영상 피드 (MJPEG)
- 레이더 상태 시각화
- 탐지된 객체 리스트

## 파일 구조

```
Raspberry/
├── arduino.ino              # 아두이노 레이더 스캔 코드
├── main.py                  # FastAPI 메인 서버
├── serial_reader.py         # 비동기 시리얼 통신 모듈
├── yolo_processor.py        # YOLO 분석 모듈
├── requirements.txt         # Python 의존성
├── templates/
│   └── index.html          # 웹 대시보드
└── README.md               # 이 문서
```

## 주요 기능

### 비동기 처리

- 시리얼 읽기, 카메라 캡처, YOLO 분석, 웹 서버가 모두 독립적으로 동작
- CPU 효율적인 비동기 I/O 처리

### Edge Detection

- `detected: 0→1` 전환 순간만 캡처
- 중복 분석 방지

### 큐 관리

- 분석 중일 때는 최신 프레임만 유지
- 메모리 오버플로우 방지

### 실시간 오버레이

- 각도, 거리, 탐지 상태
- YOLO 바운딩 박스 및 라벨

## 문제 해결

### 카메라가 인식되지 않는 경우

```bash
# USB 카메라 확인
v4l2-ctl --list-devices

# OpenCV 테스트
python3 -c "import cv2; print(cv2.VideoCapture(0).isOpened())"
```

### 시리얼 포트 연결 오류

```bash
# 시리얼 포트 확인
ls -l /dev/ttyACM*

# 권한 확인
groups $USER  # dialout 그룹에 속해있어야 함
```

### YOLO 모델 다운로드 느림

- 첫 실행 시 YOLOv8n 모델이 자동 다운로드됩니다
- 인터넷 연결 필요 (약 6MB)

## 성능 최적화 팁

### 라즈베리 파이 4 최적화

1. **카메라 해상도 조정**: `main.py`에서 640x480 → 320x240으로 변경
2. **YOLO 신뢰도 조정**: `conf_threshold`를 0.5 → 0.6으로 상향
3. **프레임 스킵**: 분석 중에는 최신 프레임만 유지 (이미 구현됨)

### 스캔 속도 조정

`arduino.ino`의 `step` 값을 조정:

- `step = 1`: 느린 스캔 (정밀)
- `step = 5`: 빠른 스캔 (넓은 영역)

## 라이선스

MIT License

## 기여

버그 리포트 및 기능 제안은 이슈로 등록해주세요.
