"""
YouTube 영상 객체 분석 모듈
YOLO를 사용하여 YouTube 영상에서 객체를 인식합니다.
"""
import os
import re
import cv2
import json
from datetime import datetime
from typing import Dict, List, Optional
from collections import Counter, defaultdict
from ultralytics import YOLO
import yt_dlp


class VideoProcessor:
    """YouTube 영상 객체 인식 처리기"""
    
    def __init__(self, model_path: str = "yolov8n.pt", downloads_dir: str = "downloads"):
        """
        초기화
        
        Args:
            model_path: YOLO 모델 파일 경로
            downloads_dir: 다운로드 파일 저장 디렉토리
        """
        self.model_path = model_path
        self.downloads_dir = downloads_dir
        self.model = None
        self._load_model()
    
    def _load_model(self):
        """YOLO 모델 로드"""
        if not os.path.exists(self.model_path):
            raise FileNotFoundError(f"YOLO 모델 파일을 찾을 수 없습니다: {self.model_path}")
        
        try:
            self.model = YOLO(self.model_path)
            print(f"✅ YOLO 모델 로드 완료: {self.model_path}")
        except Exception as e:
            raise RuntimeError(f"YOLO 모델 로드 실패: {e}")
    
    def _extract_video_id(self, url: str) -> Optional[str]:
        """YouTube URL에서 비디오 ID 추출"""
        patterns = [
            r'(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([^&\n?#]+)',
            r'youtube\.com\/v\/([^&\n?#]+)',
            r'youtube\.com\/watch\?.*v=([^&\n?#]+)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        
        return None
    
    def _download_video(self, url: str) -> Optional[str]:
        """YouTube 영상 다운로드 (비디오 + 오디오)"""
        video_id = self._extract_video_id(url)
        if not video_id:
            raise ValueError("유효하지 않은 YouTube URL입니다.")
        
        # 다운로드 경로 설정
        output_path = os.path.join(self.downloads_dir, f"{video_id}.%(ext)s")
        
        ydl_opts = {
            'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
            'outtmpl': output_path,
            'quiet': True,
            'no_warnings': True,
        }
        
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                
                # 다운로드된 파일 경로 찾기
                downloaded_file = ydl.prepare_filename(info)
                if not os.path.exists(downloaded_file):
                    # 다른 확장자 시도
                    for ext in ['mp4', 'webm', 'mkv']:
                        alt_path = downloaded_file.rsplit('.', 1)[0] + f'.{ext}'
                        if os.path.exists(alt_path):
                            downloaded_file = alt_path
                            break
                
                return downloaded_file if os.path.exists(downloaded_file) else None
                
        except Exception as e:
            print(f"비디오 다운로드 실패: {e}")
            return None
    
    def _extract_frames(self, video_path: str, max_frames: int = 20) -> List[tuple]:
        """
        비디오에서 프레임 추출
        
        Args:
            video_path: 비디오 파일 경로
            max_frames: 추출할 최대 프레임 수
            
        Returns:
            [(frame_number, frame_image), ...] 리스트
        """
        frames = []
        cap = cv2.VideoCapture(video_path)
        
        if not cap.isOpened():
            return frames
        
        # 전체 프레임 수 확인
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        
        # 프레임 간격 계산
        if total_frames > max_frames:
            interval = total_frames // max_frames
        else:
            interval = 1
        
        frame_count = 0
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break
            
            if frame_count % interval == 0:
                frames.append((frame_count, frame))
                if len(frames) >= max_frames:
                    break
            
            frame_count += 1
        
        cap.release()
        return frames
    
    def _detect_objects(self, frames: List[tuple]) -> List[Dict]:
        """
        프레임에서 객체 인식
        
        Args:
            frames: [(frame_number, frame_image), ...] 리스트
            
        Returns:
            객체 인식 결과 리스트
        """
        detection_results = []
        
        for frame_num, frame in frames:
            results = self.model(frame, conf=0.5, verbose=False)
            
            detections = []
            for r in results:
                boxes = r.boxes
                for box in boxes:
                    cls = int(box.cls[0])
                    conf = float(box.conf[0])
                    class_name = self.model.names[cls]
                    
                    detections.append({
                        "class_name": class_name,
                        "confidence": conf,
                        "bbox": box.xyxy[0].tolist()
                    })
            
            detection_results.append({
                "frame": frame_num,
                "detections": detections
            })
        
        return detection_results
    
    def _analyze_results(self, detection_results: List[Dict]) -> Dict:
        """객체 인식 결과 분석"""
        all_detections = []
        class_confidences = defaultdict(list)
        
        for result in detection_results:
            all_detections.extend(result["detections"])
            for det in result["detections"]:
                class_confidences[det["class_name"]].append(det["confidence"])
        
        # 클래스별 통계
        class_stats = {}
        for class_name, confidences in class_confidences.items():
            class_stats[class_name] = {
                "count": len(confidences),
                "average_confidence": sum(confidences) / len(confidences) if confidences else 0.0
            }
        
        # 가장 많이 발견된 객체
        class_counts = Counter([det["class_name"] for det in all_detections])
        most_common = class_counts.most_common(10)
        
        return {
            "total_frames": len(detection_results),
            "total_detections": len(all_detections),
            "class_statistics": class_stats,
            "most_common_objects": [[name, count] for name, count in most_common]
        }
    
    def _draw_bbox(self, frame, bbox, class_name, confidence):
        """바운딩 박스 그리기"""
        x1, y1, x2, y2 = map(int, bbox)
        
        # 박스 그리기
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
        
        # 텍스트 배경 그리기
        label = f"{class_name} {confidence:.2f}"
        (text_width, text_height), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        cv2.rectangle(frame, (x1, y1 - text_height - baseline - 5), 
                     (x1 + text_width, y1), (0, 255, 0), -1)
        
        # 텍스트 그리기
        cv2.putText(frame, label, (x1, y1 - baseline), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)
        
        return frame
    
    def _save_representative_images(self, frames: List[tuple], detection_results: List[Dict], 
                                   video_id: str, timestamp: str) -> None:
        """대표 이미지 저장 (각 클래스별 가장 높은 신뢰도의 이미지 - 원본 + 바운딩 박스)"""
        if not os.path.exists(self.downloads_dir):
            os.makedirs(self.downloads_dir)
        
        img_dir = os.path.join(self.downloads_dir, f"representative_images_{video_id}_{timestamp}")
        if not os.path.exists(img_dir):
            os.makedirs(img_dir)
        
        # 각 클래스별 최고 신뢰도 찾기
        best_detections = {}
        for i, result in enumerate(detection_results):
            for det in result["detections"]:
                class_name = det["class_name"]
                conf = det["confidence"]
                
                if class_name not in best_detections or conf > best_detections[class_name]["confidence"]:
                    best_detections[class_name] = {
                        "confidence": conf,
                        "frame_idx": i,
                        "bbox": det["bbox"]
                    }
        
        # 이미지 저장 (원본 + 바운딩 박스)
        for class_name, info in best_detections.items():
            frame_num, frame = frames[info["frame_idx"]]
            
            # 원본 이미지 저장
            original_path = os.path.join(img_dir, f"{class_name}_{info['confidence']:.3f}_original.png")
            cv2.imwrite(original_path, frame)
            
            # 바운딩 박스가 그려진 이미지 저장
            frame_with_bbox = frame.copy()
            frame_with_bbox = self._draw_bbox(frame_with_bbox, info["bbox"], class_name, info["confidence"])
            bbox_path = os.path.join(img_dir, f"{class_name}_{info['confidence']:.3f}_detected.png")
            cv2.imwrite(bbox_path, frame_with_bbox)
    
    def process_youtube_video(self, url: str) -> Dict:
        """
        YouTube 영상 전체 처리 (다운로드 + 객체 인식)
        
        Args:
            url: YouTube 영상 URL
            
        Returns:
            객체 인식 결과 딕셔너리
        """
        try:
            # 1. 비디오 정보 가져오기
            video_id = self._extract_video_id(url)
            if not video_id:
                raise ValueError("유효하지 않은 YouTube URL입니다.")
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            
            # yt-dlp로 정보만 가져오기
            ydl_opts = {'quiet': True, 'no_warnings': True}
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                video_title = info.get('title', '제목 없음')
                video_length = info.get('duration', 0)
            
            print(f"📹 영상 정보: {video_title}")
            print(f"⏱️  길이: {video_length}초")
            
            # 2. 비디오 다운로드
            print("⬇️  비디오 다운로드 중...")
            video_path = self._download_video(url)
            if not video_path:
                raise ValueError("비디오 다운로드 실패")
            
            print(f"✅ 비디오 다운로드 완료: {video_path}")
            
            # 3. 프레임 추출
            print("🎬 프레임 추출 중...")
            frames = self._extract_frames(video_path, max_frames=20)
            print(f"✅ {len(frames)}개 프레임 추출 완료")
            
            # 4. 객체 인식
            print("🔍 객체 인식 중...")
            detection_results = self._detect_objects(frames)
            print(f"✅ 객체 인식 완료")
            
            # 5. 결과 분석
            analysis = self._analyze_results(detection_results)
            
            # 6. 대표 이미지 저장
            print("💾 대표 이미지 저장 중...")
            self._save_representative_images(frames, detection_results, video_id, timestamp)
            print("✅ 대표 이미지 저장 완료")
            
            # 7. 결과 구성
            result = {
                "video_info": {
                    "video_id": video_id,
                    "title": video_title,
                    "length": video_length,
                    "timestamp": timestamp
                },
                "detection_results": detection_results,
                "analysis": analysis
            }
            
            # 8. TXT 파일로 저장 (JSON 파일 생성하지 않음)
            txt_path = os.path.join(self.downloads_dir, f"object_detection_report_{video_id}_{timestamp}.txt")
            self._save_txt_report(result, txt_path)
            
            # 9. 비디오 파일 삭제 (용량 절약)
            try:
                if os.path.exists(video_path):
                    os.remove(video_path)
                    print(f"🗑️  임시 비디오 파일 삭제: {video_path}")
            except Exception as e:
                print(f"⚠️  비디오 파일 삭제 실패: {e}")
            
            print("✅ 모든 처리 완료!")
            
            return result
            
        except Exception as e:
            print(f"❌ 처리 오류: {e}")
            return {
                "error": str(e),
                "video_id": self._extract_video_id(url) if url else "unknown",
                "timestamp": datetime.now().strftime("%Y%m%d_%H%M%S")
            }
    
    def _save_txt_report(self, result: Dict, output_path: str) -> None:
        """TXT 형식의 리포트 저장"""
        video_info = result["video_info"]
        analysis = result["analysis"]
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("YouTube 영상 객체인식 결과 리포트\n")
            f.write(f"제목: {video_info.get('title', 'N/A')}\n")
            f.write(f"비디오 ID: {video_info.get('video_id', 'N/A')}\n")
            f.write(f"길이: {video_info.get('length', 0)}초\n")
            f.write(f"분석 시간: {video_info.get('timestamp', 'N/A')}\n\n")
            
            f.write("=== 분석 요약 ===\n")
            f.write(f"총 프레임 수: {analysis['total_frames']}\n")
            f.write(f"총 객체 발견: {analysis['total_detections']}\n")
            f.write(f"발견된 클래스 수: {len(analysis['class_statistics'])}\n\n")
            
            f.write("=== 가장 많이 발견된 객체 ===\n")
            for i, (obj_name, count) in enumerate(analysis['most_common_objects'][:10], 1):
                f.write(f"{i}. {obj_name}: {count}회\n")
            
            f.write("\n=== 클래스별 상세 통계 ===\n\n")
            for class_name, stats in sorted(analysis['class_statistics'].items(), 
                                            key=lambda x: x[1]['count'], reverse=True):
                f.write(f"{class_name}:\n")
                f.write(f"  - 발견 횟수: {stats['count']}\n")
                f.write(f"  - 평균 신뢰도: {stats['average_confidence']:.3f}\n\n")


def main():
    """테스트용 메인 함수"""
    processor = VideoProcessor()
    
    # 테스트 URL
    test_url = "https://www.youtube.com/watch?v=WkN_YwkCM2k"
    
    print("YouTube 영상 객체 분석 시작")
    print(f"URL: {test_url}\n")
    
    result = processor.process_youtube_video(test_url)
    
    print("\n=== 분석 결과 ===")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

