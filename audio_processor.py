import os
import re
import json
import yt_dlp
import whisper
from datetime import datetime
from typing import Dict, List, Optional, Tuple
import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.cluster import KMeans
from sklearn.metrics.pairwise import cosine_similarity
import nltk
from nltk.tokenize import sent_tokenize
import warnings
from collections import Counter

warnings.filterwarnings("ignore")

# 요약을 위한 추가 라이브러리
try:
    from transformers import pipeline, AutoTokenizer, AutoModelForSeq2SeqLM
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False
    print("Transformers를 사용할 수 없습니다. 기본 요약을 사용합니다.")

# NLTK 데이터 다운로드
try:
    nltk.data.find('tokenizers/punkt')
except LookupError:
    nltk.download('punkt', quiet=True)

# KoNLPy는 선택적 의존성으로 처리
try:
    from konlpy.tag import Okt
    KONLPY_AVAILABLE = True
except ImportError:
    KONLPY_AVAILABLE = False
    print("KoNLPy를 사용할 수 없습니다. 간단한 키워드 추출을 사용합니다.")


class AudioProcessor:
    def __init__(self):
        """오디오 처리 및 STT 클래스 초기화"""
        self.downloads_dir = "downloads"
        os.makedirs(self.downloads_dir, exist_ok=True)

        # Whisper 및 임베딩 모델 로드
        self.whisper_model = whisper.load_model("base")
        self.embedding_model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')

        # 한국어 형태소 분석기 (선택적)
        if KONLPY_AVAILABLE:
            self.okt = Okt()
            print("✅ KoNLPy 형태소 분석기 로드 완료")
        else:
            self.okt = None

        # 자연어 요약 모델 (한국어 가능 모델)
        if TRANSFORMERS_AVAILABLE:
            try:
                model_name = "gogamza/kobart-summarization"
                self.summarizer = pipeline("summarization", model=model_name)
                print(f"✅ 자연어 요약 모델 로드 완료: {model_name}")
            except Exception as e:
                self.summarizer = None
                print(f"⚠️ 요약 모델 로드 실패: {e}, 기본 요약으로 대체됩니다.")
        else:
            self.summarizer = None

    # ----------------------------------------------------------
    # 유틸리티 함수들 (원본 코드에서 복원)
    # ----------------------------------------------------------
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

    def extract_audio_from_youtube(self, url: str) -> Optional[str]:
        """YouTube 영상에서 오디오 추출"""
        try:
            # 비디오 ID 추출
            video_id = self._extract_video_id(url)
            if not video_id:
                raise ValueError("유효하지 않은 YouTube URL입니다.")
            
            # 오디오 파일 경로
            audio_file = os.path.join(self.downloads_dir, f"{video_id}.wav")
            
            # 이미 파일이 있으면 재사용
            if os.path.exists(audio_file):
                print(f"기존 오디오 파일 사용: {audio_file}")
                return audio_file
            
            # yt-dlp 옵션 설정
            ydl_opts = {
                'format': 'bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best',
                'outtmpl': audio_file.replace('.wav', '.%(ext)s'),
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'wav',
                    'preferredquality': '192',
                }],
                'quiet': True,
                'no_warnings': True,
                'extract_audio': True,
                'nocheckcertificate': True,
                'ignoreerrors': False,
                'geo_bypass': True,
                'age_limit': None,
                'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            }
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                try:
                    ydl.download([url])
                except yt_dlp.utils.DownloadError as e:
                    error_msg = str(e)
                    if 'DRM' in error_msg or 'protected' in error_msg:
                        raise ValueError("이 영상은 DRM 보호되어 있어 다운로드할 수 없습니다. 다른 영상을 시도해주세요.")
                    elif 'private' in error_msg.lower():
                        raise ValueError("이 영상은 비공개 영상입니다. 공개 영상으로 시도해주세요.")
                    elif 'unavailable' in error_msg.lower():
                        raise ValueError("이 영상을 사용할 수 없습니다. URL을 확인해주세요.")
                    else:
                        raise ValueError(f"영상 다운로드 실패: {error_msg}")
                
                # 파일 확장자 변경
                for ext in ['webm', 'mp4', 'm4a']:
                    temp_file = audio_file.replace('.wav', f'.{ext}')
                    if os.path.exists(temp_file):
                        os.rename(temp_file, audio_file)
                        break
            
            if os.path.exists(audio_file):
                return audio_file
            else:
                raise ValueError("오디오 추출 실패")
                
        except ValueError as ve:
            print(f"오디오 추출 오류: {ve}")
            raise ve
        except Exception as e:
            print(f"오디오 추출 오류: {e}")
            return None

    def transcribe_audio(self, audio_file: str, language: str = "ko") -> Dict:
        """오디오를 텍스트로 변환 (STT)"""
        try:
            # Whisper로 음성 인식
            result = self.whisper_model.transcribe(
                audio_file, 
                language=language,
                word_timestamps=True
            )
            
            # 결과 정리
            text = result["text"].strip()
            segments = result.get("segments", [])
            
            # 세그먼트별 정보 추출
            segment_data = []
            for segment in segments:
                segment_data.append({
                    "start": segment["start"],
                    "end": segment["end"],
                    "text": segment["text"].strip(),
                    "words": segment.get("words", [])
                })
            
            return {
                "text": text,
                "segments": segment_data,
                "language": result.get("language", language),
                "duration": segments[-1]["end"] if segments else 0
            }
            
        except Exception as e:
            print(f"STT 오류: {e}")
            return {"text": "", "segments": [], "language": language, "duration": 0}

    def _create_simple_timeline(self, segments: List[Dict]) -> List[Dict]:
        """간단한 타임라인 생성"""
        timeline = []
        for i, segment in enumerate(segments[::max(1, len(segments)//5)]):
            timeline.append({
                "time": f"{int(segment['start']//60):02d}:{int(segment['start']%60):02d}",
                "timestamp": segment["start"],
                "text": segment["text"].strip(),
                "is_key": i < 3
            })
        return timeline

    # ----------------------------------------------------------
    # 🎯 새 구조화 요약 함수
    # ----------------------------------------------------------
    def create_structured_summary(self, text: str, segments: List[Dict]) -> Dict:
        """전체요약(자연어) + 제목-내용 요약 + 키워드"""
        try:
            if not text.strip():
                return {"summary": "", "key_points": [], "keywords": [], "timeline": []}

            # 1️⃣ 문장 분리 및 임베딩 기반 핵심 문장 선택
            sentences = sent_tokenize(text)
            
            if len(sentences) < 3:
                return {
                    "summary": text,
                    "key_points": [text],
                    "keywords": [],
                    "timeline": self._create_simple_timeline(segments)
                }
            
            embeddings = self.embedding_model.encode(sentences, normalize_embeddings=True)
            sim_matrix = cosine_similarity(embeddings)
            centrality = sim_matrix.mean(axis=1)
            top_idx = np.argsort(centrality)[-5:]
            key_sentences = [sentences[i] for i in sorted(top_idx)]
            core_text = " ".join(key_sentences)

            # 2️⃣ 자연어 요약 (transformers 사용)
            if self.summarizer:
                try:
                    summary = self.summarizer(core_text, max_length=80, min_length=20, do_sample=False)[0]["summary_text"]
                except Exception as e:
                    print(f"요약 모델 실행 오류: {e}")
                    summary = " ".join(key_sentences[:2])
            else:
                summary = " ".join(key_sentences[:2])

            # 3️⃣ 핵심 포인트 (key_points)
            key_points = key_sentences

            # 4️⃣ 주요 키워드 추출
            if self.okt:
                # KoNLPy 형태소 분석 사용
                tokens = [w for w in self.okt.nouns(text) if len(w) > 1]
                freq = Counter(tokens)
                top_keywords = freq.most_common(15)
                keywords = [f"{k}({v})" for k, v in top_keywords]
            else:
                # 간단한 단어 빈도 기반 키워드 추출 (fallback)
                words = text.split()
                stop_words = {'이', '그', '저', '의', '가', '을', '를', '에', '와', '과', '도', '는', '은', 
                             '로', '으로', '에서', '에게', '한테', '부터', '까지', '처럼', '같이', '만', 
                             '조차', '마저', '뿐', '밖에', '외에'}
                filtered_words = [w for w in words if len(w) > 1 and w not in stop_words]
                freq = Counter(filtered_words)
                top_keywords = freq.most_common(15)
                keywords = [f"{k}({v})" for k, v in top_keywords]

            # 5️⃣ 타임라인 생성
            timeline = []
            for segment in segments[:10]:  # 최대 10개
                timeline.append({
                    "time": f"{int(segment['start']//60):02d}:{int(segment['start']%60):02d}",
                    "timestamp": segment["start"],
                    "text": segment["text"].strip(),
                    "is_key": any(segment["text"].strip() in s for s in key_sentences)
                })

            # 6️⃣ 결과 반환
            return {
                "summary": summary.strip(),
                "key_points": key_points,
                "keywords": keywords,
                "timeline": timeline
            }

        except Exception as e:
            print(f"요약 생성 오류: {e}")
            return {
                "summary": text[:200] + "..." if len(text) > 200 else text,
                "key_points": [text[:200] + "..." if len(text) > 200 else text],
                "keywords": [],
                "timeline": self._create_simple_timeline(segments)
            }

    # ----------------------------------------------------------
    # 전체 처리 함수
    # ----------------------------------------------------------
    def process_youtube_video(self, url: str, language: str = "ko") -> Dict:
        """YouTube 영상 전체 처리 (오디오 추출 + STT + 요약)"""
        try:
            # 0. 영상 정보 가져오기
            video_id = self._extract_video_id(url)
            video_title = "제목 없음"
            
            try:
                ydl_opts = {'quiet': True, 'no_warnings': True}
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                    video_title = info.get('title', '제목 없음')
            except Exception:
                pass
            
            # 1. 오디오 추출
            audio_file = self.extract_audio_from_youtube(url)
            if not audio_file:
                raise ValueError("오디오 추출 실패")

            # 2. STT
            stt_result = self.transcribe_audio(audio_file, language)
            if not stt_result["text"]:
                raise ValueError("음성 인식 실패")

            # 3. 구조화 요약 생성
            summary_result = self.create_structured_summary(
                stt_result["text"], stt_result["segments"]
            )
            
            # 4. 결과 구성
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            
            result = {
                "video_id": video_id,
                "title": video_title,
                "timestamp": timestamp,
                "audio_file": audio_file,
                "language": stt_result["language"],
                "duration": stt_result["duration"],
                "text_length": len(stt_result["text"]),
                "full_text": stt_result["text"],
                "segments": stt_result["segments"],
                "summary": summary_result["summary"],
                "key_points": summary_result["key_points"],
                "keywords": summary_result["keywords"],
                "timeline": summary_result["timeline"]
            }
            
            # 5. 파일로 저장
            transcript_file = os.path.join(self.downloads_dir, f"transcript_{video_id}.txt")
            with open(transcript_file, 'w', encoding='utf-8') as f:
                f.write(f"YouTube 음성 추출 + STT 변환 결과\n")
                f.write(f"비디오 ID: {video_id}\n")
                f.write(f"제목: {video_title}\n")
                f.write(f"길이: {int(stt_result['duration'])}초\n")
                f.write(f"감지된 언어: {stt_result['language']}\n")
                f.write(f"텍스트 길이: {len(stt_result['text'])}자\n\n")
                f.write(f"=== 변환된 텍스트 ===\n")
                f.write(stt_result["text"])
            
            # JSON 결과도 저장
            json_file = os.path.join(self.downloads_dir, f"transcript_{video_id}_{timestamp}.json")
            with open(json_file, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            
            return result

        except Exception as e:
            print(f"전체 처리 오류: {e}")
            return {
                "error": str(e),
                "video_id": self._extract_video_id(url) if url else "unknown",
                "timestamp": datetime.now().strftime("%Y%m%d_%H%M%S")
            }


# ----------------------------------------------------------
# 테스트
# ----------------------------------------------------------
def main():
    """테스트용 메인 함수"""
    processor = AudioProcessor()
    
    # 테스트 URL
    test_url = "https://www.youtube.com/watch?v=WkN_YwkCM2k"
    print(f"테스트 URL: {test_url}")
    
    # 전체 처리
    result = processor.process_youtube_video(test_url)
    
    if "error" in result:
        print(f"오류 발생: {result['error']}")
    else:
        print(f"\n결과:")
        print(f"비디오 ID: {result['video_id']}")
        print(f"길이: {result['duration']}초")
        print(f"언어: {result['language']}")
        print(f"텍스트 길이: {result['text_length']}자")
        print(f"\n요약:")
        print(result['summary'])
        print(f"\n핵심 포인트:")
        for i, point in enumerate(result['key_points'], 1):
            print(f"{i}. {point}")
        print(f"\n주요 키워드:")
        print(", ".join(result['keywords'][:10]))


if __name__ == "__main__":
    main()
