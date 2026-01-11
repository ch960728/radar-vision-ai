import asyncio
import aioserial
import json
from typing import Dict, Optional


class ArduinoSerialReader:
    """아두이노로부터 JSON 데이터를 비동기로 읽는 클래스"""

    def __init__(self, port: str = '/dev/ttyACM0', baudrate: int = 9600):
        self.port = port
        self.baudrate = baudrate
        self.serial_instance: Optional[aioserial.AioSerial] = None

        # 전역 상태
        self.current_angle: int = 0
        self.current_distance: float = 0.0
        self.current_detected: int = 0
        self.previous_detected: int = 0

        # Edge detection을 위한 플래그
        self.detection_edge_triggered: bool = False

        # 최근 탐지된 객체 정보
        self.last_detected_objects: list = []

        # 연결 상태
        self.is_connected: bool = False

    async def connect(self):
        """시리얼 포트 연결"""
        try:
            self.serial_instance = aioserial.AioSerial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=1
            )
            self.is_connected = True
            print(f"[Serial] Connected to {self.port} at {self.baudrate} baud")
        except Exception as e:
            self.is_connected = False
            print(f"[Serial] Connection failed: {e}")
            print(f"[Serial] Running without Arduino connection")

    async def read_loop(self):
        """아두이노로부터 데이터를 지속적으로 읽는 루프"""
        if not self.serial_instance:
            await self.connect()

        # 연결 실패 시 루프만 돌고 아무것도 안함
        if not self.is_connected:
            print("[Serial] Skipping read loop - not connected")
            while True:
                await asyncio.sleep(5)
            return

        buffer = ""

        while True:
            try:
                # 비동기로 한 바이트씩 읽기
                byte = await self.serial_instance.read_async(1)
                if byte:
                    char = byte.decode('utf-8', errors='ignore')
                    buffer += char

                    # 줄바꿈 문자를 만나면 JSON 파싱 시도
                    if char == '\n':
                        line = buffer.strip()
                        buffer = ""

                        if line:
                            await self._parse_and_update(line)

                await asyncio.sleep(0.001)  # CPU 부하 감소

            except Exception as e:
                print(f"[Serial] Read error: {e}")
                await asyncio.sleep(1)

    async def _parse_and_update(self, line: str):
        """JSON 데이터 파싱 및 상태 업데이트"""
        try:
            data = json.loads(line)

            # 이전 detected 값 저장 (Edge detection용)
            self.previous_detected = self.current_detected

            # 상태 업데이트
            self.current_angle = data.get('angle', 0)
            self.current_distance = data.get('dist', 0.0)
            self.current_detected = data.get('detected', 0)

            # Edge detection: 0 -> 1 전환 감지
            if self.previous_detected == 0 and self.current_detected == 1:
                self.detection_edge_triggered = True
                print(f"[Serial] Detection edge! Angle: {self.current_angle}°, Distance: {self.current_distance:.1f}cm")
            else:
                self.detection_edge_triggered = False

        except json.JSONDecodeError:
            # JSON 파싱 실패 시 무시
            pass

    def get_state(self) -> Dict:
        """현재 상태 반환"""
        return {
            'angle': self.current_angle,
            'distance': self.current_distance,
            'detected': self.current_detected,
            'edge_triggered': self.detection_edge_triggered,
            'last_objects': self.last_detected_objects,
            'arduino_connected': self.is_connected
        }

    def update_detected_objects(self, objects: list):
        """YOLO 분석 결과 업데이트"""
        self.last_detected_objects = objects

    def reset_edge_trigger(self):
        """Edge 트리거 플래그 리셋"""
        self.detection_edge_triggered = False

    async def close(self):
        """시리얼 연결 종료"""
        if self.serial_instance:
            self.serial_instance.close()
            print("[Serial] Connection closed")
