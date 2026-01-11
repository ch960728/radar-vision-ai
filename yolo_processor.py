import asyncio
import cv2
import numpy as np
from ultralytics import YOLO
from typing import Tuple, List, Dict
from datetime import datetime
import os


class YOLOProcessor:
    """YOLOv8n을 사용한 객체 탐지 프로세서"""

    def __init__(self, model_name: str = 'yolov8n.pt', conf_threshold: float = 0.5, save_images: bool = True):
        self.model_name = model_name
        self.conf_threshold = conf_threshold
        self.model = None
        self.save_images = save_images

        # 분석 큐 및 상태
        self.analysis_queue: asyncio.Queue = asyncio.Queue(maxsize=1)
        self.is_processing: bool = False

        # 최근 분석 결과
        self.last_result_frame = None
        self.last_detected_objects: List[Dict] = []

        # 탐지 기록 (리스트에 표시용)
        self.detection_history: List[Dict] = []

        # serial_reader 참조 (나중에 설정)
        self.serial_reader = None

    def load_model(self):
        """YOLO 모델 로드"""
        print(f"[YOLO] Loading {self.model_name}...")
        self.model = YOLO(self.model_name)
        print("[YOLO] Model loaded successfully")

    async def add_to_queue(self, frame: np.ndarray, angle: int, distance: float) -> bool:
        """
        분석 큐에 프레임 추가
        큐가 가득 차 있으면 기존 항목을 제거하고 최신 프레임으로 교체
        """
        if self.analysis_queue.full():
            try:
                # 기존 항목 제거
                self.analysis_queue.get_nowait()
            except asyncio.QueueEmpty:
                pass

        try:
            await self.analysis_queue.put((frame.copy(), angle, distance))
            return True
        except Exception as e:
            print(f"[YOLO] Queue error: {e}")
            return False

    async def process_loop(self):
        """큐에서 프레임을 가져와 YOLO 분석을 수행하는 루프"""
        if self.model is None:
            self.load_model()

        while True:
            try:
                # 큐에서 프레임 가져오기 (블로킹)
                frame, angle, distance = await self.analysis_queue.get()

                self.is_processing = True
                print(f"[YOLO] Processing frame at angle {angle}°, distance {distance:.1f}cm")

                # YOLO 분석 (CPU에서는 시간이 걸림)
                results = await asyncio.to_thread(
                    self._run_inference,
                    frame
                )

                # 결과 저장
                self.last_result_frame = results['annotated_frame']
                self.last_detected_objects = results['objects']

                print(f"[YOLO] Detected {len(self.last_detected_objects)} objects: {[obj['class'] for obj in self.last_detected_objects]}")

                # serial_reader에 탐지 결과 업데이트
                if self.serial_reader:
                    self.serial_reader.update_detected_objects(self.last_detected_objects)

                # 탐지된 객체가 있으면 이미지 저장 및 기록 추가
                if self.last_detected_objects and self.save_images:
                    await asyncio.to_thread(
                        self._save_detection,
                        frame,
                        angle,
                        distance,
                        self.last_detected_objects
                    )

                self.is_processing = False

            except Exception as e:
                print(f"[YOLO] Processing error: {e}")
                self.is_processing = False
                await asyncio.sleep(0.1)

    def _run_inference(self, frame: np.ndarray) -> Dict:
        """YOLO 추론 실행 (동기 함수)"""
        results = self.model(frame, conf=self.conf_threshold, verbose=False)

        detected_objects = []
        annotated_frame = frame.copy()

        for result in results:
            boxes = result.boxes
            for box in boxes:
                # 바운딩 박스 좌표
                x1, y1, x2, y2 = box.xyxy[0].cpu().numpy().astype(int)
                # 신뢰도 및 클래스
                confidence = float(box.conf[0])
                class_id = int(box.cls[0])
                class_name = self.model.names[class_id]

                # 객체 정보 저장
                detected_objects.append({
                    'class': class_name,
                    'confidence': confidence,
                    'bbox': [int(x1), int(y1), int(x2), int(y2)]
                })

                # 바운딩 박스 그리기
                color = (0, 255, 0)
                cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, 2)

                # 라벨 그리기
                label = f"{class_name} {confidence:.2f}"
                label_size, _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2)
                cv2.rectangle(
                    annotated_frame,
                    (x1, y1 - label_size[1] - 10),
                    (x1 + label_size[0], y1),
                    color,
                    -1
                )
                cv2.putText(
                    annotated_frame,
                    label,
                    (x1, y1 - 5),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (0, 0, 0),
                    2
                )

        return {
            'annotated_frame': annotated_frame,
            'objects': detected_objects
        }

    def _save_detection(self, frame: np.ndarray, angle: int, distance: float, objects: List[Dict]):
        """탐지된 이미지를 저장하고 기록에 추가"""
        now = datetime.now()
        timestamp_str = now.strftime("%Y-%m-%d %H:%M:%S")
        file_timestamp = now.strftime("%H-%M-%S")

        # 날짜별 폴더 구조: images/YYYY/MM/DD/
        base_dir = "images"
        date_path = os.path.join(base_dir, now.strftime("%Y"), now.strftime("%m"), now.strftime("%d"))

        # 웹에서 접근 가능한 경로 저장
        saved_paths = []

        # 각 탐지된 클래스별로 저장
        for obj in objects:
            class_name = obj['class']
            class_dir = os.path.join(date_path, class_name)

            # 디렉토리 생성
            os.makedirs(class_dir, exist_ok=True)

            # 파일명: HH-MM-SS.jpg
            filename = file_timestamp + ".jpg"
            filepath = os.path.join(class_dir, filename)

            # 이미지 저장
            cv2.imwrite(filepath, frame)
            saved_paths.append(filepath)

            print(f"[YOLO] Saved: {filepath}")

        # 탐지 기록 추가 (최대 100개 유지)
        detection_record = {
            'timestamp': timestamp_str,
            'angle': angle,
            'distance': distance,
            'objects': [{'class': obj['class'], 'confidence': obj['confidence']} for obj in objects],
            'image_path': saved_paths[0] if saved_paths else None  # 첫 번째 저장 경로
        }

        self.detection_history.insert(0, detection_record)  # 최신 항목을 앞에
        if len(self.detection_history) > 100:
            self.detection_history = self.detection_history[:100]

    def get_detection_history(self) -> List[Dict]:
        """탐지 기록 반환"""
        return self.detection_history

    def get_latest_frame(self) -> Tuple[np.ndarray, List[Dict]]:
        """최근 분석된 프레임 및 객체 정보 반환"""
        return self.last_result_frame, self.last_detected_objects

    def is_busy(self) -> bool:
        """현재 분석 중인지 여부"""
        return self.is_processing
