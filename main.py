import asyncio
import cv2
import numpy as np
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse, JSONResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from serial_reader import ArduinoSerialReader
from yolo_processor import YOLOProcessor
import os


# 전역 인스턴스
serial_reader = None
yolo_processor = None
camera = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """애플리케이션 시작 및 종료 시 실행되는 컨텍스트"""
    global serial_reader, yolo_processor, camera

    # 시작 시
    print("[System] Initializing...")

    # 아두이노 시리얼 리더 초기화
    serial_reader = ArduinoSerialReader(port='/dev/ttyACM0', baudrate=9600)
    await serial_reader.connect()

    # YOLO 프로세서 초기화
    yolo_processor = YOLOProcessor(model_name='yolov8n.pt', conf_threshold=0.5)
    yolo_processor.load_model()
    yolo_processor.serial_reader = serial_reader  # serial_reader 참조 설정

    # USB 카메라 초기화
    camera = cv2.VideoCapture(0)
    if not camera.isOpened():
        print("[Camera] Warning: Could not open camera")
    else:
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        camera.set(cv2.CAP_PROP_FPS, 30)
        print("[Camera] Initialized")

    # 백그라운드 태스크 시작
    asyncio.create_task(serial_reader.read_loop())
    asyncio.create_task(yolo_processor.process_loop())
    asyncio.create_task(detection_trigger_loop())

    print("[System] All systems ready!")

    yield

    # 종료 시
    print("[System] Shutting down...")
    await serial_reader.close()
    if camera:
        camera.release()


app = FastAPI(lifespan=lifespan)
templates = Jinja2Templates(directory="templates")

# 이미지 폴더를 정적 파일로 서빙
os.makedirs("images", exist_ok=True)
app.mount("/images", StaticFiles(directory="images"), name="images")


async def detection_trigger_loop():
    """
    Edge detection 감지 시 YOLO 분석 트리거
    detected: 0 -> 1 전환 순간에만 카메라 프레임 캡처 및 분석 큐에 추가
    """
    global serial_reader, yolo_processor, camera

    while True:
        try:
            state = serial_reader.get_state()

            # Edge 트리거 발생 시
            if state['edge_triggered']:
                print(f"[Trigger] Edge detected at {state['angle']}°, {state['distance']:.1f}cm")

                # 카메라 프레임 캡처
                if camera and camera.isOpened():
                    ret, frame = camera.read()
                    if ret:
                        # YOLO 분석 큐에 추가
                        await yolo_processor.add_to_queue(
                            frame,
                            state['angle'],
                            state['distance']
                        )

                # Edge 플래그 리셋
                serial_reader.reset_edge_trigger()

            await asyncio.sleep(0.05)  # 50ms 체크 주기

        except Exception as e:
            print(f"[Trigger] Error: {e}")
            await asyncio.sleep(1)


def generate_video_feed():
    """
    실시간 비디오 피드 생성 (MJPEG 스트리밍)
    YOLO 분석 없이 순수 카메라 영상만 표시
    """
    global camera, serial_reader

    while True:
        if camera and camera.isOpened():
            ret, frame = camera.read()
            if not ret:
                continue

            # 원본 프레임 사용 (YOLO 분석 없음)
            display_frame = frame.copy()

            # 현재 레이더 상태 오버레이
            state = serial_reader.get_state()
            angle = state['angle']
            distance = state['distance']
            detected = state['detected']

            # 상태 정보 텍스트
            status_color = (0, 0, 255) if detected == 1 else (0, 255, 0)
            cv2.putText(
                display_frame,
                f"Angle: {angle}",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                status_color,
                2
            )
            cv2.putText(
                display_frame,
                f"Distance: {distance:.1f}cm",
                (10, 60),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                status_color,
                2
            )
            cv2.putText(
                display_frame,
                f"Detected: {'YES' if detected == 1 else 'NO'}",
                (10, 90),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                status_color,
                2
            )

            # YOLO 분석 중 표시
            if yolo_processor.is_busy():
                cv2.putText(
                    display_frame,
                    "ANALYZING...",
                    (10, 120),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 255, 255),
                    2
                )

            # 최근 탐지된 객체 정보 표시
            last_objects = serial_reader.last_detected_objects
            if last_objects:
                y_offset = 150
                cv2.putText(
                    display_frame,
                    f"Last Detection: {', '.join([obj['class'] for obj in last_objects])}",
                    (10, y_offset),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 0),
                    2
                )

            # JPEG 인코딩
            ret, buffer = cv2.imencode('.jpg', display_frame)
            if ret:
                frame_bytes = buffer.tobytes()
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """대시보드 페이지"""
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/video")
async def video_feed():
    """MJPEG 비디오 스트리밍"""
    return StreamingResponse(
        generate_video_feed(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )


@app.get("/status")
async def get_status():
    """현재 시스템 상태 JSON 반환"""
    state = serial_reader.get_state()

    return JSONResponse({
        'angle': state['angle'],
        'distance': state['distance'],
        'detected': state['detected'],
        'yolo_processing': yolo_processor.is_busy(),
        'last_objects': state['last_objects'],
        'arduino_connected': state['arduino_connected']
    })


@app.get("/detections")
async def get_detections():
    """탐지 기록 반환"""
    history = yolo_processor.get_detection_history()
    return JSONResponse({'detections': history})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=False
    )
