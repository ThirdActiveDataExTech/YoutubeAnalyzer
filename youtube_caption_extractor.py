import os
import re
from typing import Dict, List, Optional
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from dotenv import load_dotenv

load_dotenv()

class YouTubeCaptionExtractor:
    def __init__(self):
        self.api_key = os.getenv('YOUTUBE_API_KEY')
        if not self.api_key:
            raise ValueError("YouTube API 키가 설정되지 않았습니다. .env 파일을 확인해주세요.")
        
        # YouTube API 클라이언트 생성
        self.youtube = build('youtube', 'v3', developerKey=self.api_key, cache_discovery=False)
    
    def extract_video_id(self, url: str) -> Optional[str]:
        """YouTube URL에서 비디오 ID를 추출합니다."""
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
    
    def get_available_captions(self, video_id: str) -> List[Dict]:
        """영상에서 사용 가능한 자막 목록을 가져옵니다."""
        try:
            captions_response = self.youtube.captions().list(
                part='snippet',
                videoId=video_id
            ).execute()
            
            available_captions = []
            for caption in captions_response.get('items', []):
                caption_info = {
                    'id': caption['id'],
                    'language': caption['snippet'].get('language', 'unknown'),
                    'track_kind': caption['snippet'].get('trackKind', 'unknown'),
                    'is_auto_sync': caption['snippet'].get('isAutoSynced', False),
                    'is_cc': caption['snippet'].get('isCC', False),
                    'is_draft': caption['snippet'].get('isDraft', False),
                    'is_easy_reader': caption['snippet'].get('isEasyReader', False),
                    'is_large': caption['snippet'].get('isLarge', False),
                    'is_default': caption['snippet'].get('isDefault', False)
                }
                available_captions.append(caption_info)
            
            return available_captions
            
        except HttpError as e:
            if e.resp.status == 403:
                raise ValueError("자막 목록을 가져올 권한이 없습니다. API 키를 확인해주세요.")
            elif e.resp.status == 404:
                raise ValueError("영상을 찾을 수 없습니다.")
            else:
                raise ValueError(f"YouTube API 오류: {e}")
    
    def download_caption(self, caption_id: str, language: str = 'ko') -> Optional[str]:
        """특정 자막을 다운로드합니다."""
        try:
            # 자막 다운로드 (SRT 형식)
            caption_response = self.youtube.captions().download(
                id=caption_id,
                tfmt='srt'
            ).execute()
            
            # SRT 형식 파싱하여 텍스트만 추출
            caption_text = self.parse_srt_caption(caption_response.decode('utf-8'))
            return caption_text
            
        except HttpError as e:
            if e.resp.status == 403:
                raise ValueError("자막을 다운로드할 권한이 없습니다.")
            elif e.resp.status == 404:
                raise ValueError("자막을 찾을 수 없습니다.")
            else:
                raise ValueError(f"자막 다운로드 오류: {e}")
    
    def parse_srt_caption(self, srt_content: str) -> str:
        """SRT 형식의 자막을 파싱하여 텍스트만 추출합니다."""
        lines = srt_content.strip().split('\n')
        text_lines = []
        
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            
            # 빈 줄이거나 숫자(자막 번호)인 경우 건너뛰
            if not line or line.isdigit():
                i += 1
                continue
            
            # 시간 정보인 경우 건너뛰
            if '-->' in line:
                i += 1
                continue
            
            # 텍스트 내용인 경우 추가
            if line and not line.isdigit() and '-->' not in line:
                text_lines.append(line)
            
            i += 1
        
        return ' '.join(text_lines)
    
    def get_best_caption(self, video_id: str, preferred_language: str = 'ko') -> Optional[str]:
        """가장 적합한 자막을 자동으로 선택하여 다운로드합니다."""
        try:
            # 사용 가능한 자막 목록 가져오기
            available_captions = self.get_available_captions(video_id)
            
            if not available_captions:
                return None
            
            # 선호 언어 우선, 그 다음 자동 생성 자막, 마지막으로 기본값
            best_caption = None
            
            # 1순위: 선호 언어의 수동 자막
            for caption in available_captions:
                if (caption['language'] == preferred_language and 
                    not caption['is_auto_sync'] and 
                    not caption['is_draft']):
                    best_caption = caption
                    break
            
            # 2순위: 선호 언어의 자동 자막
            if not best_caption:
                for caption in available_captions:
                    if (caption['language'] == preferred_language and 
                        caption['is_auto_sync']):
                        best_caption = caption
                        break
            
            # 3순위: 한국어 자막 (선호 언어가 한국어가 아닌 경우)
            if not best_caption and preferred_language != 'ko':
                for caption in available_captions:
                    if (caption['language'] == 'ko' and 
                        not caption['is_auto_sync']):
                        best_caption = caption
                        break
            
            # 4순위: 영어 자막
            if not best_caption:
                for caption in available_captions:
                    if (caption['language'] == 'en' and 
                        not caption['is_auto_sync']):
                        best_caption = caption
                        break
            
            # 5순위: 첫 번째 사용 가능한 자막
            if not best_caption and available_captions:
                best_caption = available_captions[0]
            
            if best_caption:
                return self.download_caption(best_caption['id'], best_caption['language'])
            
            return None
            
        except Exception as e:
            print(f"자막 추출 중 오류 발생: {e}")
            return None
    
    def extract_caption_from_url(self, url: str, preferred_language: str = 'ko') -> Dict:
        """URL에서 자막을 추출합니다."""
        video_id = self.extract_video_id(url)
        if not video_id:
            raise ValueError("유효하지 않은 YouTube URL입니다.")
        
        try:
            # 사용 가능한 자막 목록
            available_captions = self.get_available_captions(video_id)
            
            # 최적의 자막 선택 및 다운로드
            caption_text = self.get_best_caption(video_id, preferred_language)
            
            result = {
                'video_id': video_id,
                'available_captions': available_captions,
                'extracted_text': caption_text,
                'has_caption': caption_text is not None,
                'caption_count': len(available_captions)
            }
            
            return result
            
        except Exception as e:
            raise ValueError(f"자막 추출 실패: {e}")

def main():
    """테스트용 메인 함수"""
    try:
        extractor = YouTubeCaptionExtractor()
        
        # 테스트 URL
        test_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        print(f"테스트 URL: {test_url}")
        
        # 자막 추출 시도
        result = extractor.extract_caption_from_url(test_url)
        
        print(f"\n결과:")
        print(f"비디오 ID: {result['video_id']}")
        print(f"사용 가능한 자막 수: {result['caption_count']}")
        print(f"자막 추출 성공: {result['has_caption']}")
        
        if result['available_captions']:
            print(f"\n사용 가능한 자막:")
            for caption in result['available_captions']:
                print(f"- 언어: {caption['language']}, 자동생성: {caption['is_auto_sync']}")
        
        if result['extracted_text']:
            print(f"\n추출된 텍스트 (처음 200자):")
            print(result['extracted_text'][:200] + "...")
        
    except Exception as e:
        print(f"오류 발생: {e}")

if __name__ == "__main__":
    main()

